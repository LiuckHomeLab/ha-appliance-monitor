"""Test v0.6.0: apprendimento, anomalie, previsione, manutenzioni
a cicli, costo mensile. Logica pura, senza Home Assistant."""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_module(name):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / f"custom_components/appliance_monitor/{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


learning = _load_module("learning")
monitoring = _load_module("monitoring")
options = _load_module("options")

CycleStatsTracker = learning.CycleStatsTracker
MonthlyEnergyTracker = learning.MonthlyEnergyTracker
DAY = 86400.0


def _tracker_with_cycles(program="Eco 40", n=6, duration=3600.0, energy=0.8):
    tracker = CycleStatsTracker()
    for i in range(n):
        tracker.note_current_program(program)
        tracker.record_cycle(duration, energy, now=1000.0 + i)
    return tracker


# -- 1) apprendimento per programma ---------------------------------------

def test_learning_per_program_and_default():
    tracker = CycleStatsTracker()
    tracker.note_current_program("Eco 40")
    tracker.record_cycle(3600, 0.8, now=1)
    tracker.note_current_program("Rapido 30")
    tracker.record_cycle(1800, 0.4, now=2)
    tracker.note_current_program(None)  # non distinguibile
    tracker.record_cycle(3000, None, now=3)
    profiles = {p["program_key"]: p for p in tracker.all_profiles_status()}
    assert profiles["eco_40"]["typical_duration_min"] == 60
    assert profiles["eco_40"]["typical_energy_kwh"] == 0.8
    assert profiles["rapido_30"]["typical_duration_min"] == 30
    assert profiles["default"]["duration_samples"] == 1
    assert profiles["default"]["energy_samples"] == 0
    # Campioni/confidenza dichiarati.
    conf = profiles["eco_40"]["duration_confidence"]
    assert conf["samples"] == 1 and conf["level"] == "low"


def test_learning_persistence_and_confidence_grows():
    tracker = _tracker_with_cycles(n=10)
    restored = CycleStatsTracker.from_dict(tracker.to_dict())
    status = restored.profile_status("eco_40")
    assert status["duration_samples"] == 10
    assert status["duration_confidence"]["level"] == "high"
    assert status["typical_duration_s"] == 3600


def test_current_program_survives_restart_and_unknown_keeps_it():
    tracker = CycleStatsTracker()
    tracker.note_current_program("Eco 40")
    restored = CycleStatsTracker.from_dict(tracker.to_dict())
    assert restored.current_program_label == "Eco 40"
    # Fine ciclo la macchina smette di riportare il programma:
    # quello noto non viene cancellato.
    assert restored.note_current_program("unknown") is False
    assert restored.current_program_label == "Eco 40"


# -- 2) anomalie ------------------------------------------------------------

def test_anomaly_outside_learned_band():
    tracker = _tracker_with_cycles(n=6)
    tracker.note_current_program("Eco 40")
    result = tracker.record_cycle(7200, 0.8, now=2000)  # durata doppia
    assert result["anomaly"] is True
    anomaly = result["anomalies"][0]
    assert anomaly["kind"] == "duration"
    assert anomaly["direction"] == "high"
    assert anomaly["typical"] == 3600
    assert anomaly["samples"] == 6
    # Il campione anomalo entra nel profilo solo dopo il confronto.
    assert tracker.profile_status("eco_40")["duration_samples"] == 7


def test_anomaly_energy_low_and_tolerance_configurable():
    tracker = _tracker_with_cycles(n=6)
    tracker.note_current_program("Eco 40")
    result = tracker.record_cycle(3600, 0.2, now=2000)
    assert [a["kind"] for a in result["anomalies"]] == ["energy"]
    assert result["anomalies"][0]["direction"] == "low"
    # Tolleranza larghissima: nessuna anomalia.
    tracker.note_current_program("Eco 40")
    result = tracker.record_cycle(
        7200, 3.0, now=2001,
        duration_tolerance_pct=200, energy_tolerance_pct=500,
    )
    assert result["anomaly"] is False


def test_no_anomaly_with_insufficient_samples():
    tracker = _tracker_with_cycles(n=3)
    tracker.note_current_program("Eco 40")
    result = tracker.record_cycle(20000, 9.9, now=2000, min_samples=5)
    assert result["anomaly"] is False
    assert result["anomalies"] == []


def test_normal_cycle_clears_anomaly_flag():
    tracker = _tracker_with_cycles(n=6)
    tracker.note_current_program("Eco 40")
    tracker.record_cycle(7200, 0.8, now=2000)
    assert tracker.last_result["anomaly"] is True
    tracker.note_current_program("Eco 40")
    tracker.record_cycle(3600, 0.8, now=2001)
    assert tracker.last_result["anomaly"] is False


# -- 4) previsione fine ------------------------------------------------------

def test_predicted_finish_from_learned_duration():
    tracker = _tracker_with_cycles(n=4)
    tracker.note_current_program("Eco 40")
    prediction = tracker.predicted_finish(started_at=10_000.0)
    assert prediction["finish_at"] == 10_000.0 + 3600
    assert prediction["source"] == "learned_program"
    assert prediction["samples"] == 4


def test_predicted_finish_fallback_overall_and_none():
    tracker = _tracker_with_cycles(program="Eco 40", n=4)
    tracker.note_current_program("Programma nuovo")
    prediction = tracker.predicted_finish(started_at=0.0)
    assert prediction["source"] == "learned_overall"
    empty = CycleStatsTracker()
    assert empty.predicted_finish(started_at=0.0) is None
    assert tracker.predicted_finish(started_at=None) is None


# -- 3) manutenzioni per cicli ----------------------------------------------

def test_maintenance_cycles_only():
    tasks = monitoring.parse_maintenance_tasks({
        "maintenance_task_1_name": "Pulizia cestello",
        "maintenance_task_1_interval_cycles": 30,
    })
    assert len(tasks) == 1 and tasks[0].interval_days == 0
    tracker = monitoring.MaintenanceTaskTracker()
    task = tasks[0]
    # Baseline alla prima valutazione: storico esistente non scade.
    assert tracker.is_due(task, now=1000, total_cycles=120) is False
    assert tracker.cycles_left(task, 1000, 120) == 30
    assert tracker.is_due(task, now=1000, total_cycles=149) is False
    assert tracker.due_reason(task, 1000, 150) == "cycles"
    assert tracker.evaluate(task, 1000, 150) is True
    assert tracker.evaluate(task, 1000, 150) is False  # anti-spam
    # Segna fatta azzera il conto cicli.
    tracker.mark_done(task.slot, now=2000, total_cycles=150)
    assert tracker.is_due(task, now=2000, total_cycles=150) is False
    assert tracker.cycles_since(task, 2000, 155) == 5


def test_maintenance_days_or_cycles_first_wins_and_reset_both():
    tasks = monitoring.parse_maintenance_tasks({
        "maintenance_task_1_name": "Filtro",
        "maintenance_task_1_interval_days": 90,
        "maintenance_task_1_interval_cycles": 10,
    })
    tracker = monitoring.MaintenanceTaskTracker()
    task = tasks[0]
    start = 1_000_000.0
    assert tracker.evaluate(task, start, total_cycles=0) is False
    # Scade per cicli molto prima dei 90 giorni.
    assert tracker.due_reason(task, start + DAY, 10) == "cycles"
    # Segna fatta: ripartono entrambi i conti.
    tracker.mark_done(task.slot, now=start + DAY, total_cycles=10)
    assert tracker.is_due(task, start + DAY, 10) is False
    assert tracker.days_left(task, start + DAY) == 90.0
    assert tracker.due_reason(task, start + 92 * DAY, 12) == "days"
    # Persistenza baseline cicli.
    restored = monitoring.MaintenanceTaskTracker.from_dict(
        tracker.to_dict()
    )
    assert restored.cycles_since(task, start + DAY, 13) == 3


def test_maintenance_old_storage_without_cycles_baseline():
    tracker = monitoring.MaintenanceTaskTracker.from_dict({
        "states": {"1": {"last_done": 500.0, "first_seen": 0.0,
                         "last_notified": None}}
    })
    task = monitoring.MaintenanceTask(1, "Filtro", 0, 10)
    # Baseline fissata alla prima valutazione, niente scadenza subito.
    assert tracker.is_due(task, now=1000, total_cycles=999) is False
    assert tracker.is_due(task, now=1000, total_cycles=1009) is True


# -- 5) energia/costo mensile ------------------------------------------------

def test_monthly_energy_deltas_and_previous_month():
    tracker = MonthlyEnergyTracker()
    # Prima lettura: solo baseline, non conta.
    assert tracker.update(100.0, now=10, month_key="2026-12") is True
    assert tracker.month_status("2026-12")["energy_kwh"] == 0.0
    tracker.update(100.8, now=20, month_key="2026-12")
    tracker.update(101.0, now=30, month_key="2026-12")
    tracker.update(101.5, now=40, month_key="2027-01")
    status = tracker.status("2027-01")
    assert status["current"]["energy_kwh"] == 0.5
    assert status["previous"]["month"] == "2026-12"
    assert status["previous"]["energy_kwh"] == 1.0
    # Denominatore dichiarato.
    assert status["tracking_since"] == 10
    assert status["current"]["deltas"] == 1
    assert "baseline" in status["basis"]


def test_monthly_energy_counter_reset_and_persistence():
    tracker = MonthlyEnergyTracker()
    tracker.update(500.0, now=10, month_key="2026-12")
    tracker.update(0.3, now=20, month_key="2026-12")  # reset contatore
    assert tracker.month_status("2026-12")["energy_kwh"] == 0.3
    restored = MonthlyEnergyTracker.from_dict(tracker.to_dict())
    assert restored.month_status("2026-12")["energy_kwh"] == 0.3
    assert restored.last_reading_kwh == 0.3
    # Lettura identica: nessuno stato cambiato.
    assert restored.update(0.3, now=30, month_key="2026-12") is False
    assert learning.previous_month_key("2026-01") == "2025-12"


def test_monthly_cost_uses_existing_tariff_logic():
    price = monitoring.effective_price_eur_kwh(None, 0.25)
    assert monitoring.cycle_cost_eur(40.0, price) == 10.0
    assert monitoring.cycle_cost_eur(40.0, None) is None


# -- opzioni: svuotare programma/intervallo cicli li cancella ----------------

def test_clearing_program_and_cycle_interval():
    existing = {
        "program_entity": "sensor.lavatrice_programma",
        "maintenance_task_1_interval_cycles": 30,
        "name": "Lavatrice",
    }
    saved = options.build_options(
        {"name": "Lavatrice"},
        ("program_entity", "maintenance_task_1_interval_cycles"),
        existing,
    )
    assert saved["program_entity"] is None
    assert saved["maintenance_task_1_interval_cycles"] is None
