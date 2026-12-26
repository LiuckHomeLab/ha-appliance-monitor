"""Test v0.5.0: offline, manutenzioni a intervallo, costo ciclo.

Logica pura (monitoring.py + DecisionLog in load.py), senza HA.
"""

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


monitoring = _load_module("monitoring")
load = _load_module("load")

OfflineTracker = monitoring.OfflineTracker
MaintenanceTaskTracker = monitoring.MaintenanceTaskTracker
DAY = 86400.0


# -- allarme sensore offline -------------------------------------------

def test_offline_state_detection():
    assert monitoring.is_offline_state(None) is True
    assert monitoring.is_offline_state("unavailable") is True
    assert monitoring.is_offline_state("unknown") is True
    assert monitoring.is_offline_state("") is True
    assert monitoring.is_offline_state("on") is False
    assert monitoring.is_offline_state("4.5") is False


def test_offline_alarm_only_after_delay_and_recovery():
    tracker = OfflineTracker()
    delay = 15 * 60
    # Offline da subito (startup): niente allarme prima del ritardo.
    assert tracker.update("sensor.pompa", True, 1000, delay) is None
    assert tracker.update("sensor.pompa", True, 1000 + delay - 1, delay) is None
    assert tracker.alarm_entity_ids == []
    # Scaduto il ritardo: un solo allarme per episodio.
    assert tracker.update("sensor.pompa", True, 1000 + delay, delay) == "alarm"
    assert tracker.update("sensor.pompa", True, 1000 + delay + 600, delay) is None
    assert tracker.alarm_entity_ids == ["sensor.pompa"]
    # Rientro segnalato una volta.
    assert tracker.update("sensor.pompa", False, 3000, delay) == "recovered"
    assert tracker.update("sensor.pompa", False, 3100, delay) is None
    assert tracker.alarm_entity_ids == []


def test_offline_brief_glitch_no_notifications():
    tracker = OfflineTracker()
    assert tracker.update("sensor.frigo", False, 0, 900) is None
    assert tracker.update("sensor.frigo", True, 100, 900) is None
    assert tracker.update("sensor.frigo", False, 200, 900) is None


def test_offline_persisted_episode_no_duplicate_after_restart():
    tracker = OfflineTracker()
    tracker.update("sensor.pompa", True, 0, 900)
    assert tracker.update("sensor.pompa", True, 900, 900) == "alarm"
    restored = OfflineTracker.from_dict(tracker.to_dict())
    # Ancora offline dopo riavvio: niente seconda notifica.
    assert restored.update("sensor.pompa", True, 5000, 900) is None
    # Rientrato mentre HA era spento: rientro segnalato.
    assert restored.update("sensor.pompa", False, 5100, 900) == "recovered"


def test_offline_delay_precedence():
    # Per-elettrodomestico > globale Casa > default; 0 = immediato.
    assert monitoring.effective_offline_delay_s(5, 30, 15) == 300
    assert monitoring.effective_offline_delay_s(None, 30, 15) == 1800
    assert monitoring.effective_offline_delay_s(None, None, 15) == 900
    assert monitoring.effective_offline_delay_s(0, 30, 15) == 0


# -- manutenzioni a intervallo ------------------------------------------

def test_parse_maintenance_tasks():
    cfg = {
        "maintenance_task_1_name": "Brillantante",
        "maintenance_task_1_interval_days": 30,
        "maintenance_task_2_name": "  ",
        "maintenance_task_2_interval_days": 90,
        "maintenance_task_3_name": "Filtri",
        "maintenance_task_3_interval_days": None,
        "maintenance_task_4_name": "Pulizia lavatrice",
        "maintenance_task_4_interval_days": "60",
    }
    tasks = monitoring.parse_maintenance_tasks(cfg)
    assert [(t.slot, t.name, t.interval_days) for t in tasks] == [
        (1, "Brillantante", 30.0),
        (4, "Pulizia lavatrice", 60.0),
    ]


def test_maintenance_due_reminder_and_mark_done():
    task = monitoring.MaintenanceTask(1, "Brillantante", 30)
    tracker = MaintenanceTaskTracker()
    # Prima configurazione: base da ora, niente scadenza immediata.
    assert tracker.evaluate(task, 0) is False
    assert tracker.days_left(task, 0) == 30.0
    assert tracker.evaluate(task, 29 * DAY) is False
    # Scadenza: notifica una volta, promemoria dopo 24h.
    assert tracker.evaluate(task, 30 * DAY) is True
    assert tracker.is_due(task, 30 * DAY) is True
    assert tracker.days_left(task, 31 * DAY) == -1.0
    assert tracker.evaluate(task, 30 * DAY + 3600) is False
    assert tracker.evaluate(task, 31 * DAY) is True
    # Segna fatta: riparte l'intervallo, niente notifiche.
    tracker.mark_done(1, 31 * DAY)
    assert tracker.last_done(1) == 31 * DAY
    assert tracker.is_due(task, 31 * DAY) is False
    assert tracker.evaluate(task, 60 * DAY) is False
    assert tracker.evaluate(task, 61 * DAY) is True


def test_maintenance_persistence_roundtrip():
    task = monitoring.MaintenanceTask(2, "Sale", 90)
    tracker = MaintenanceTaskTracker()
    tracker.evaluate(task, 0)
    tracker.mark_done(2, 10 * DAY)
    restored = MaintenanceTaskTracker.from_dict(tracker.to_dict())
    assert restored.last_done(2) == 10 * DAY
    assert restored.due_at(task, 10 * DAY) == 100 * DAY


# -- costo per ciclo ------------------------------------------------------

def test_cycle_cost():
    assert monitoring.cycle_cost_eur(1.5, 0.15) == 0.225
    assert monitoring.cycle_cost_eur(0.5, 0.1496) == 0.075
    assert monitoring.cycle_cost_eur(0, 0.15) == 0.0
    # Energia o tariffa ignote: costo omesso, mai inventato.
    assert monitoring.cycle_cost_eur(None, 0.15) is None
    assert monitoring.cycle_cost_eur(1.5, None) is None
    assert monitoring.cycle_cost_eur(-1, 0.15) is None
    assert monitoring.cycle_cost_eur(1.5, -0.1) is None


def test_effective_price_precedence_and_clear():
    assert monitoring.effective_price_eur_kwh(0.20, 0.15) == 0.20
    assert monitoring.effective_price_eur_kwh(None, 0.15) == 0.15
    assert monitoring.effective_price_eur_kwh(None, None) is None
    assert monitoring.effective_price_eur_kwh("", "") is None


# -- storico decisioni gestione carichi -----------------------------------

def test_decision_log_records_reasons_and_caps():
    log = load.DecisionLog(max_size=3)
    log.record(load.DECISION_PAUSE, load.REASON_OVER_THRESHOLD, 100,
               entry_id="w", name="Lavatrice", power_w=3200.4,
               threshold_w=2700, estimated_draw_w=1500,
               estimate_source="typical", priority=10)
    log.record(load.DECISION_STOP, load.REASON_STOP_LAST_RESORT, 200,
               entry_id="d", name="Lavastoviglie", power_w=3300,
               threshold_w=2700, priority=100)
    log.record(load.DECISION_RESUME, load.REASON_UNDER_THRESHOLD, 300,
               entry_id="w", name="Lavatrice", power_w=1000,
               threshold_w=2700, estimated_draw_w=1500,
               estimate_source="typical", priority=10)
    log.record(load.DECISION_OVERRIDE, load.REASON_MANUAL_RESTART, 400,
               entry_id="c", name="Clima", power_w=900, threshold_w=2700)
    entries = log.to_list()
    # Cap a N: resta solo le ultime 3, in ordine cronologico.
    assert [e["action"] for e in entries] == ["stop", "resume",
                                               "manual_override"]
    assert entries[0]["reason"] == "over_threshold_last_resort_no_resume"
    assert log.last["action"] == "manual_override"


def test_decision_log_persistence_roundtrip():
    log = load.DecisionLog(max_size=50)
    log.record("pause", "over_threshold", 100, name="Lavatrice",
               power_w=3200, threshold_w=2700)
    restored = load.DecisionLog.from_dict(log.to_dict(), max_size=50)
    assert restored.to_list() == log.to_list()
    # Formato assente/vecchio: log vuoto, nessun errore.
    assert load.DecisionLog.from_dict(None).to_list() == []
    assert load.DecisionLog.from_dict({}).last is None


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"OK   {name}")
            except AssertionError as exc:
                failures += 1
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failures else 0)


# -- fine stimata in notifica --------------------------------------------

def test_estimated_finish_iso_utc_shown_as_local_time():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    now = datetime(2026, 12, 26, 1, 4, tzinfo=ZoneInfo("Europe/Rome"))
    # Regressione screenshot Luca: mai ISO/UTC in notifica.
    assert monitoring.format_estimated_finish(
        "2026-12-26T03:03:00+00:00", now
    ) == "04:03"


def test_estimated_finish_other_day_has_short_date():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    now = datetime(2026, 12, 26, 23, 30, tzinfo=ZoneInfo("Europe/Rome"))
    assert monitoring.format_estimated_finish(
        "2026-12-27T00:15:00+01:00", now
    ) == "domani 00:15"
    assert monitoring.format_estimated_finish(
        "2026-12-28T00:15:00+01:00", now
    ) == "28/12 00:15"


def test_estimated_finish_non_date_and_unavailable():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    now = datetime(2026, 12, 26, 1, 4, tzinfo=ZoneInfo("Europe/Rome"))
    assert monitoring.format_estimated_finish("1:23", now) == "1:23"
    assert monitoring.format_estimated_finish("unknown", now) is None
    assert monitoring.format_estimated_finish(None, now) is None
