"""Test della logica di ciclo senza Home Assistant.

Esecuzione: python3 -m pytest tests/  oppure  python3 tests/test_cycle.py
"""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(__file__), "..", "custom_components", "appliance_monitor"
    ),
)

from cycle import (  # noqa: E402
    COLD_ALARM_DOOR,
    COLD_ALARM_TEMPERATURE,
    COLD_EVENT_ALARM,
    COLD_EVENT_RECOVERED,
    EVENT_FINISHED,
    EVENT_STARTED,
    ColdAlarmTracker,
    CycleTracker,
    ProductAlarmTracker,
    build_display_config,
    combine_signals,
    is_paused_state,
    is_scheduled_state,
    scheduled_candidate_entity_ids,
    maintenance_alarm_state,
    product_alarm_state,
    signal_from_binary,
    signal_from_power,
    signal_from_text,
    temperature_alarm_state,
    temperature_to_celsius,
    salt_alarm_state,
    prune_starts,
)

RUNNING = ["run", "wash", "dry", "rinse", "spin", "pause"]


def make_tracker():
    return CycleTracker(finish_delay_s=120, min_cycle_s=60)


def test_binary_priority_over_power():
    # Il caso di Luca: niente potenza, basta il binary in esecuzione.
    assert combine_signals(signal_from_binary("on"), None, None) is True
    assert combine_signals(None, signal_from_text("run", RUNNING), None) is True
    assert combine_signals(None, None, signal_from_power(500, 10, 3)) is True
    assert combine_signals(None, None, None) is None


def test_text_mapping_smartthings():
    assert signal_from_text("run", RUNNING) is True
    assert signal_from_text("pause", RUNNING) is True
    assert signal_from_text("finished", RUNNING) is False
    assert signal_from_text("off", RUNNING) is False
    assert signal_from_text("unavailable", RUNNING) is None


def test_power_hysteresis():
    assert signal_from_power(2000, 10, 3) is True
    assert signal_from_power(1, 10, 3) is False
    assert signal_from_power(5, 10, 3) is None
    assert signal_from_power(None, 10, 3) is None


def test_full_cycle_with_energy():
    tracker = make_tracker()
    assert tracker.state == "off"
    events = tracker.update(True, now=1000, energy_kwh=100.0)
    assert events == [EVENT_STARTED]
    assert tracker.state == "running"
    # Energia ciclo in corso
    tracker.update(True, now=2000, energy_kwh=100.4)
    assert tracker.current_cycle_energy_kwh == 0.4
    # Fine segnalata: debounce di 120 s
    assert tracker.update(False, now=4600, energy_kwh=100.8) == []
    assert tracker.state == "running"
    assert tracker.tick(now=4700, energy_kwh=100.8) == []
    events = tracker.tick(now=4721, energy_kwh=100.8)
    assert events == [EVENT_FINISHED]
    assert tracker.state == "finished"
    assert tracker.total_cycles == 1
    assert tracker.last_cycle_duration_s == 3600
    assert tracker.last_cycle_energy_kwh == 0.8
    # Svuotato -> off
    assert tracker.mark_emptied() is True
    assert tracker.state == "off"
    assert tracker.mark_emptied() is False


def test_finish_debounce_cancelled_by_restart():
    tracker = make_tracker()
    tracker.update(True, now=0)
    tracker.update(False, now=3600)  # pausa lunga / fine apparente
    tracker.update(True, now=3650)  # riparte prima del debounce
    assert tracker.tick(now=4000) == []
    assert tracker.state == "running"
    assert tracker.total_cycles == 0


def test_short_cycle_ignored():
    tracker = make_tracker()
    tracker.update(True, now=0, energy_kwh=10.0)
    tracker.update(False, now=30, energy_kwh=10.01)
    events = tracker.tick(now=200, energy_kwh=10.01)
    assert events == []
    assert tracker.state == "off"
    assert tracker.total_cycles == 0


def test_cycle_without_energy():
    tracker = make_tracker()
    tracker.update(True, now=0)
    tracker.update(False, now=1800)
    assert tracker.tick(now=2000) == [EVENT_FINISHED]
    assert tracker.last_cycle_energy_kwh is None
    assert tracker.last_cycle_duration_s == 1800


def test_energy_counter_reset():
    tracker = make_tracker()
    tracker.update(True, now=0, energy_kwh=999.0)
    tracker.update(False, now=3600, energy_kwh=0.5)  # contatore azzerato
    tracker.tick(now=3800, energy_kwh=0.5)
    assert tracker.last_cycle_energy_kwh == 0.5


def test_persistence_roundtrip():
    tracker = make_tracker()
    tracker.update(True, now=100, energy_kwh=50.0)
    tracker.update(False, now=3700, energy_kwh=50.9)
    tracker.tick(now=3900, energy_kwh=50.9)
    restored = CycleTracker.from_dict(tracker.to_dict())
    assert restored.state == "finished"
    assert restored.total_cycles == 1
    assert restored.last_cycle_energy_kwh == 0.9
    assert restored.last_cycle_duration_s == 3600


def test_product_alarm_binary():
    # Detersivo/ammorbidente Samsung: binary_sensor on = aggiungere.
    assert product_alarm_state("on", "binary_sensor") is True
    assert product_alarm_state("off", "binary_sensor") is False
    assert product_alarm_state("unavailable", "binary_sensor") is None
    assert product_alarm_state(None, "binary_sensor") is None


def test_product_alarm_text_and_numeric():
    # Sale/brillantante: testuale o numerico.
    assert product_alarm_state("low", "sensor") is True
    assert product_alarm_state("Aggiungi", "sensor") is True
    assert product_alarm_state("aggiungi_detersivo", "sensor") is True
    assert product_alarm_state("vuoto", "sensor") is True
    assert product_alarm_state("ok", "sensor") is False
    assert product_alarm_state("pieno", "sensor") is False
    assert product_alarm_state("buono", "sensor") is False  # "on" non scatta
    assert product_alarm_state("0", "sensor") is True
    assert product_alarm_state("2", "sensor") is False
    assert product_alarm_state("unknown", "sensor") is None
    # Valori personalizzati sostituiscono i predefiniti.
    assert product_alarm_state("refill_now", "sensor", ["refill"]) is True
    assert product_alarm_state("low", "sensor", ["refill"]) is False


def test_product_alarm_transitions_antispam():
    tracker = ProductAlarmTracker(reminder_s=100)
    # Allarme gia' presente al seed: nessuna notifica.
    assert tracker.update("a", True, now=0, seed=True) is False
    assert tracker.update("a", True, now=10) is False  # persiste: silenzio
    assert tracker.update("a", None, now=15) is False  # ignoto: niente
    assert tracker.update("a", False, now=20) is False  # rabboccato
    assert tracker.update("a", True, now=30) is True  # nuova transizione
    assert tracker.update("a", True, now=40) is False
    # Promemoria solo dopo l'intervallo, poi riparte il timer.
    assert tracker.reminders_due(now=100) == []
    assert tracker.reminders_due(now=131) == ["a"]
    assert tracker.reminders_due(now=200) == []
    assert tracker.reminders_due(now=232) == ["a"]
    # Rabbocco azzera promemoria.
    tracker.update("a", False, now=300)
    assert tracker.reminders_due(now=1000) == []


def test_product_alarm_persistence():
    tracker = ProductAlarmTracker()
    tracker.update("a", True, now=50)
    restored = ProductAlarmTracker.from_dict(tracker.to_dict())
    assert restored.states == {"a": True}
    assert restored.update("a", True, now=60) is False  # niente doppione


def test_maintenance_alarm_countdown():
    # Pulizia cestello: cicli rimanenti, allarme a soglia o sotto.
    assert maintenance_alarm_state("0", "sensor") is True
    assert maintenance_alarm_state("5", "sensor") is False
    assert maintenance_alarm_state("5", "sensor", threshold=5) is True
    assert maintenance_alarm_state("2", "sensor", threshold=5) is True
    assert maintenance_alarm_state("unavailable", "sensor") is None


def test_maintenance_alarm_text_and_binary():
    # Machine care Home Connect e simili.
    assert maintenance_alarm_state("on", "binary_sensor") is True
    assert maintenance_alarm_state("off", "binary_sensor") is False
    assert maintenance_alarm_state("due", "sensor") is True
    assert maintenance_alarm_state("machine_care_required", "sensor") is True
    assert maintenance_alarm_state("necessaria", "sensor") is True
    assert maintenance_alarm_state("ok", "sensor") is False
    assert maintenance_alarm_state("off", "sensor") is False
    # Valori personalizzati sostituiscono i predefiniti.
    assert maintenance_alarm_state("due", "sensor", 0, ["xyz"]) is False


def test_display_config_info_entities():
    # info_entities negli attributi per la card, liste normalizzate.
    cfg = {
        "progress_entity": "sensor.lavastoviglie_avanzamento",
        "image_url": "  ",
        "info_entities": [
            "sensor.cucina_lavastoviglie_programma_attivo",
            "binary_sensor.cucina_lavastoviglie_porta",
            "sensor.cucina_lavastoviglie_programma_attivo",
            "",
        ],
        "product_entities": "sensor.cucina_lavastoviglie_sale",
        "maintenance_entities": [
            "sensor.cucina_lavastoviglie_promemoria_cura_lavastoviglie"
        ],
    }
    display = build_display_config(cfg)
    assert display["progress_entity"] == "sensor.lavastoviglie_avanzamento"
    assert "image_url" not in display
    assert display["info_entities"] == [
        "sensor.cucina_lavastoviglie_programma_attivo",
        "binary_sensor.cucina_lavastoviglie_porta",
    ]
    assert display["product_entities"] == ["sensor.cucina_lavastoviglie_sale"]
    assert display["maintenance_entities"] == [
        "sensor.cucina_lavastoviglie_promemoria_cura_lavastoviglie"
    ]


def test_display_config_empty_lists():
    # Senza configurazione le liste ci sono comunque, vuote.
    display = build_display_config({})
    assert display["info_entities"] == []
    assert display["product_entities"] == []
    assert display["maintenance_entities"] == []


def test_alarm_states_for_card_chips():
    # Stati che alimentano le chip ok/allarme (notifiche a parte).
    assert product_alarm_state("full", "sensor") is False
    assert product_alarm_state("nearly_empty", "sensor") is True
    assert product_alarm_state("on", "binary_sensor") is True
    assert product_alarm_state("off", "binary_sensor") is False
    assert maintenance_alarm_state("27", "sensor") is False
    assert maintenance_alarm_state("0", "sensor") is True


def test_paused_detection():
    assert is_paused_state("pause") is True
    assert is_paused_state("Paused") is True
    assert is_paused_state("in_pausa") is True
    assert is_paused_state("run") is False
    assert is_paused_state("unavailable") is False
    assert is_paused_state(None) is False


def test_pause_resume_no_events():
    # Caso Luca 15/12/2026: pausa da card, poi ripresa: nessuna
    # notifica di avvio/fine, ciclo e durata conservati.
    tracker = make_tracker()
    assert tracker.update(True, now=1000, energy_kwh=10.0) == [EVENT_STARTED]
    assert tracker.update(True, now=2000, paused=True) == []
    assert tracker.state == "paused"
    # Segnale binary caduto in pausa: il ciclo resta attivo.
    assert tracker.update(False, now=2500, paused=True) == []
    assert tracker.state == "paused"
    assert tracker.tick(now=2900) == []
    assert tracker.update(True, now=3000, paused=False) == []
    assert tracker.state == "running"
    assert tracker.cycle_started_at == 1000
    assert tracker.total_cycles == 0
    # Fine vera dopo la ripresa.
    assert tracker.update(False, now=4600, energy_kwh=10.8) == []
    assert tracker.tick(now=4721, energy_kwh=10.8) == [EVENT_FINISHED]
    assert tracker.last_cycle_duration_s == 3600


def test_stop_while_paused_finishes():
    tracker = make_tracker()
    tracker.update(True, now=0)
    tracker.update(True, now=1800, paused=True)
    assert tracker.state == "paused"
    assert tracker.update(False, now=2000, paused=False) == []
    assert tracker.tick(now=2121) == [EVENT_FINISHED]
    assert tracker.state == "finished"


def test_paused_persistence():
    tracker = make_tracker()
    tracker.update(True, now=100)
    tracker.update(True, now=200, paused=True)
    restored = CycleTracker.from_dict(tracker.to_dict())
    assert restored.state == "paused"
    assert restored.cycle_started_at == 100
    assert restored.update(True, now=300) == []
    assert restored.state == "running"


def test_scheduled_detection_values():
    # Samsung lavatrice/asciugatrice, Home Connect lavastoviglie.
    assert is_scheduled_state("delaywash") is True
    assert is_scheduled_state("delaydry") is True
    assert is_scheduled_state("delayedstart") is True
    assert is_scheduled_state("DelayedStart") is True
    assert is_scheduled_state("delayed_start") is True
    assert is_scheduled_state("scheduled") is True
    assert is_scheduled_state("partenza ritardata") is True
    assert is_scheduled_state("in_attesa") is True
    assert is_scheduled_state("drying") is False
    assert is_scheduled_state("wash") is False
    assert is_scheduled_state("ready") is False
    assert is_scheduled_state("43") is False
    assert is_scheduled_state("unavailable") is False
    assert is_scheduled_state(None) is False


def test_scheduled_candidate_entities():
    # progress configurata = percentuale; delaywash sta nella sorella.
    ids = scheduled_candidate_entity_ids(
        "sensor.lavatrice_stato_macchina",
        "sensor.lavatrice_avanzamento_percentuale",
    )
    assert "sensor.lavatrice_avanzamento_2" in ids
    ids = scheduled_candidate_entity_ids(
        "sensor.cucina_lavastoviglie_stato_funzionamento_2",
        "sensor.cucina_lavastoviglie_avanzamento_programma",
    )
    assert "sensor.cucina_lavastoviglie_fase_programma" in ids
    assert "sensor.cucina_lavastoviglie_stato_funzionamento" in ids


def test_scheduled_then_running_then_finished():
    # Caso Luca: partenza ritardata, binary on ma ciclo non partito.
    tracker = make_tracker()
    assert tracker.update(True, now=1000, energy_kwh=50.0, scheduled=True) == []
    assert tracker.state == "scheduled"
    assert tracker.cycle_started_at is None
    assert tracker.update(True, now=2000, energy_kwh=50.0, scheduled=True) == []
    assert tracker.tick(now=3000) == []
    assert tracker.state == "scheduled"
    # Partenza vera: evento started solo ora, tempi da qui.
    assert tracker.update(True, now=10000, energy_kwh=50.1) == [EVENT_STARTED]
    assert tracker.state == "running"
    assert tracker.cycle_started_at == 10000
    assert tracker.update(False, now=13600, energy_kwh=50.9) == []
    assert tracker.tick(now=13721, energy_kwh=50.9) == [EVENT_FINISHED]
    assert tracker.last_cycle_duration_s == 3600
    assert tracker.last_cycle_energy_kwh == 0.8
    assert tracker.total_cycles == 1


def test_scheduled_cancel_no_events():
    tracker = make_tracker()
    tracker.update(True, now=1000, scheduled=True)
    assert tracker.state == "scheduled"
    # Annullo: segnale cade, niente finished ne' conteggio.
    assert tracker.update(False, now=2000) == []
    assert tracker.state == "off"
    assert tracker.tick(now=3000) == []
    assert tracker.total_cycles == 0


def test_scheduled_clears_false_running():
    # Primo avvio dopo aggiornamento: stato persistito running ma
    # in realta' partenza ritardata.
    tracker = make_tracker()
    tracker.update(True, now=1000, energy_kwh=50.0)
    assert tracker.state == "running"
    assert tracker.update(True, now=1100, scheduled=True) == []
    assert tracker.state == "scheduled"
    assert tracker.cycle_started_at is None
    assert tracker.update(True, now=5000, energy_kwh=50.0) == [EVENT_STARTED]


def test_scheduled_persistence():
    tracker = make_tracker()
    tracker.update(True, now=1000, scheduled=True)
    restored = CycleTracker.from_dict(tracker.to_dict())
    assert restored.state == "scheduled"
    assert restored.update(True, now=2000) == [EVENT_STARTED]


def test_restart_running_keeps_baseline_and_duration():
    tracker = make_tracker()
    tracker.update(True, now=1000, energy_kwh=515.0)
    restored = CycleTracker.from_dict(
        tracker.to_dict(),
        finish_delay_s=tracker.finish_delay_s,
        min_cycle_s=tracker.min_cycle_s,
    )
    restored.update(True, now=2000, energy_kwh=515.4)
    restored.update(False, now=4600, energy_kwh=516.1)
    assert restored.tick(now=4800, energy_kwh=516.1) == [EVENT_FINISHED]
    assert restored.last_cycle_duration_s == 3600
    assert restored.last_cycle_energy_kwh == 1.1


def test_restart_scheduled_started_while_ha_down():
    # Partenza ritardata, HA riavviato a ciclo gia' partito:
    # energia dalla baseline registrata in scheduled, durata ignota.
    tracker = make_tracker()
    tracker.update(True, now=1000, energy_kwh=515.0, scheduled=True)
    restored = CycleTracker.from_dict(
        tracker.to_dict(),
        finish_delay_s=tracker.finish_delay_s,
        min_cycle_s=tracker.min_cycle_s,
    )
    assert restored.update(True, now=5000, energy_kwh=515.6) == [EVENT_STARTED]
    restored.update(False, now=6000, energy_kwh=516.1)
    assert restored.tick(now=6200, energy_kwh=516.1) == [EVENT_FINISHED]
    assert restored.last_cycle_energy_kwh == 1.1
    assert restored.last_cycle_duration_s is None


def test_first_install_mid_cycle_omits_energy_and_duration():
    tracker = make_tracker()
    tracker.last_cycle_energy_kwh = 0.9
    restored = CycleTracker.from_dict(
        tracker.to_dict(),
        finish_delay_s=tracker.finish_delay_s,
        min_cycle_s=tracker.min_cycle_s,
    )
    restored.update(True, now=5000, energy_kwh=516.0)
    restored.update(False, now=6000, energy_kwh=516.1)
    assert restored.tick(now=6200, energy_kwh=516.1) == [EVENT_FINISHED]
    assert restored.last_cycle_energy_kwh is None
    assert restored.last_cycle_duration_s is None



# -- allarmi frigo/congelatore (v0.4.29) ---------------------------------

def test_temperature_alarm_state_and_units():
    assert temperature_alarm_state(-10.0, -12.0) is True
    assert temperature_alarm_state(-12.0, -12.0) is False  # soglia esclusa
    assert temperature_alarm_state(-18.0, -12.0) is False
    assert temperature_alarm_state(None, -12.0) is None
    assert temperature_to_celsius(-18.0, "°C") == -18.0
    assert temperature_to_celsius(32.0, "°F") == 0.0
    assert temperature_to_celsius(273.15, "K") == 0.0
    assert temperature_to_celsius(None, "°F") is None
    assert temperature_to_celsius(4.0, None) == 4.0


def test_cold_alarm_waits_delay_then_notifies_once():
    tracker = ColdAlarmTracker()
    delay = 30 * 60
    # Primo campione sopra soglia: niente notifica immediata.
    assert tracker.update(COLD_ALARM_TEMPERATURE, True, 0, delay) is None
    assert tracker.update(COLD_ALARM_TEMPERATURE, True, 29 * 60, delay) is None
    assert tracker.update(
        COLD_ALARM_TEMPERATURE, True, 30 * 60, delay) == COLD_EVENT_ALARM
    # Anti-spam: stesso episodio, nessuna seconda notifica.
    assert tracker.update(COLD_ALARM_TEMPERATURE, True, 60 * 60, delay) is None
    assert tracker.update(COLD_ALARM_TEMPERATURE, True, 24 * 3600, delay) is None


def test_cold_alarm_brief_excursion_no_notification_no_recovery():
    tracker = ColdAlarmTracker()
    delay = 30 * 60
    # Apertura porta/sbrinamento: sopra soglia 10 min, poi rientra.
    assert tracker.update(COLD_ALARM_TEMPERATURE, True, 0, delay) is None
    assert tracker.update(COLD_ALARM_TEMPERATURE, False, 600, delay) is None
    # Nuova escursione: il ritardo riparte da zero.
    assert tracker.update(COLD_ALARM_TEMPERATURE, True, 700, delay) is None
    assert tracker.update(
        COLD_ALARM_TEMPERATURE, True, 700 + delay - 1, delay) is None
    assert tracker.update(
        COLD_ALARM_TEMPERATURE, True, 700 + delay, delay) == COLD_EVENT_ALARM


def test_cold_alarm_recovery_only_after_notified_alarm():
    tracker = ColdAlarmTracker()
    delay = 5 * 60
    assert tracker.update(COLD_ALARM_DOOR, True, 0, delay) is None
    assert tracker.update(COLD_ALARM_DOOR, True, delay, delay) == COLD_EVENT_ALARM
    assert tracker.update(
        COLD_ALARM_DOOR, False, delay + 60, delay) == COLD_EVENT_RECOVERED
    # Porta gia' chiusa: niente rientri duplicati.
    assert tracker.update(COLD_ALARM_DOOR, False, delay + 120, delay) is None
    # Nuovo episodio completo: allarme e rientro di nuovo.
    assert tracker.update(COLD_ALARM_DOOR, True, 10000, delay) is None
    assert tracker.update(
        COLD_ALARM_DOOR, True, 10000 + delay, delay) == COLD_EVENT_ALARM
    assert tracker.update(
        COLD_ALARM_DOOR, False, 20000, delay) == COLD_EVENT_RECOVERED


def test_cold_alarm_zero_delay_immediate():
    tracker = ColdAlarmTracker()
    assert tracker.update(
        COLD_ALARM_DOOR, True, 100, 0) == COLD_EVENT_ALARM


def test_cold_alarm_unknown_freezes_timer():
    tracker = ColdAlarmTracker()
    delay = 30 * 60
    assert tracker.update(COLD_ALARM_TEMPERATURE, True, 0, delay) is None
    # Sensore unavailable: non resetta, non rientra, non allarma.
    assert tracker.update(COLD_ALARM_TEMPERATURE, None, 3600, delay) is None
    assert tracker.update(
        COLD_ALARM_TEMPERATURE, True, 3601, delay) == COLD_EVENT_ALARM
    assert tracker.update(COLD_ALARM_TEMPERATURE, None, 3700, delay) is None
    assert tracker.update(
        COLD_ALARM_TEMPERATURE, False, 3800, delay) == COLD_EVENT_RECOVERED


def test_cold_alarm_persistence_no_duplicate_after_restart():
    tracker = ColdAlarmTracker()
    delay = 30 * 60
    tracker.update(COLD_ALARM_TEMPERATURE, True, 1000, delay)
    # to_dict e' una copia: il coordinator lo usa per rilevare i
    # cambiamenti da persistere.
    snapshot = tracker.to_dict()
    tracker.states[COLD_ALARM_TEMPERATURE]["notified"] = True
    assert snapshot != tracker.to_dict()
    tracker.states[COLD_ALARM_TEMPERATURE]["notified"] = False
    # Riavvio HA a meta' ritardo: il timer non riparte da zero.
    restored = ColdAlarmTracker.from_dict(tracker.to_dict())
    assert restored.update(
        COLD_ALARM_TEMPERATURE, True, 1000 + delay, delay) == COLD_EVENT_ALARM
    # Riavvio dopo la notifica: niente duplicato, rientro ancora dovuto.
    restored2 = ColdAlarmTracker.from_dict(restored.to_dict())
    assert restored2.update(
        COLD_ALARM_TEMPERATURE, True, 99999, delay) is None
    assert restored2.update(
        COLD_ALARM_TEMPERATURE, False, 100000, delay) == COLD_EVENT_RECOVERED


def test_cold_alarm_kinds_independent_and_reset():
    tracker = ColdAlarmTracker()
    assert tracker.update(COLD_ALARM_DOOR, True, 0, 300) is None
    assert tracker.update(COLD_ALARM_TEMPERATURE, True, 0, 1800) is None
    assert tracker.update(COLD_ALARM_DOOR, True, 300, 300) == COLD_EVENT_ALARM
    assert tracker.update(COLD_ALARM_TEMPERATURE, True, 300, 1800) is None
    # Sensore porta rimosso/toggle spento: episodio dimenticato in
    # silenzio, la temperatura resta tracciata.
    tracker.reset(COLD_ALARM_DOOR)
    assert tracker.update(COLD_ALARM_DOOR, False, 400, 300) is None
    assert tracker.update(
        COLD_ALARM_TEMPERATURE, True, 1800, 1800) == COLD_EVENT_ALARM



def test_salt_and_pump_helpers():
    assert salt_alarm_state(20, 20) is True
    assert salt_alarm_state(68, 20) is False
    assert salt_alarm_state(None, 20) is None
    assert prune_starts([0, 101, 3700], 3700) == [101, 3700]
    display = build_display_config({
        "salt_level_entity": "sensor.sale",
        "salt_alarm_pct": 20,
        "pump_long_run_minutes": 10,
        "pump_max_starts_hour": 6,
    })
    assert display["salt_level_entity"] == "sensor.sale"
    assert display["pump_long_run_minutes"] == 10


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
