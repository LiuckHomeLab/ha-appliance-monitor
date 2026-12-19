"""Test salvataggio opzioni (options.py, senza Home Assistant).

Regressione 14/12/2026: svuotare un campo opzionale nelle opzioni
(es. remote_control_entity) non lo cancellava, perche' il valore
originale in entry.data riemergeva nel merge {**data, **options}.
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "options", ROOT / "custom_components/appliance_monitor/options.py"
)
options = importlib.util.module_from_spec(spec)
sys.modules["options"] = options
spec.loader.exec_module(options)

build_options = options.build_options

OPTIONAL = ("remote_control_entity", "info_entities", "notify_service",
            "power_entity", "typical_power_w")


def test_cleared_optional_cancels_original():
    entry_data = {
        "name": "Asciugatrice",
        "remote_control_entity": "binary_sensor.smart_control",
        "info_entities": ["sensor.tempo"],
    }
    # Form salvato con remote_control_entity svuotato: la chiave
    # sparisce dall'input, come fa Home Assistant.
    user_input = {"name": "Asciugatrice", "info_entities": ["sensor.tempo"]}
    saved = build_options(user_input, OPTIONAL)
    merged = {**entry_data, **saved}
    assert merged["remote_control_entity"] is None
    assert merged["info_entities"] == ["sensor.tempo"]
    assert merged["name"] == "Asciugatrice"


def test_empty_values_become_none():
    saved = build_options(
        {"remote_control_entity": "", "info_entities": [],
         "notify_service": None},
        OPTIONAL,
    )
    assert saved == {
        "remote_control_entity": None,
        "info_entities": None,
        "notify_service": None,
        "power_entity": None,
        "typical_power_w": None,
    }


def test_set_values_pass_through():
    saved = build_options(
        {"remote_control_entity": "switch.alimentazione",
         "notify_start": False, "load_priority": 50},
        OPTIONAL,
    )
    assert saved["remote_control_entity"] == "switch.alimentazione"
    # False e 0 sono valori veri, non vuoti: restano.
    assert saved["notify_start"] is False
    assert saved["load_priority"] == 50


def test_partial_save_preserves_threshold():
    # Salvataggio parziale opzioni Casa (solo slot clima via REST):
    # threshold_pct esistente non deve sparire dalle opzioni.
    existing = {"name": "Casa", "threshold_pct": 90.0,
                "max_power_w": 3000, "home_power_entity": "sensor.p"}
    saved = build_options({"name": "Casa"}, ("home_power_entity",), existing)
    assert saved["threshold_pct"] == 90.0
    assert saved["max_power_w"] == 3000
    assert saved["home_power_entity"] is None  # opzionale svuotato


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


def test_power_entity_set_clear_reload():
    # Sensore consumo: impostato nelle opzioni, poi svuotato: il
    # valore originale in entry.data non deve riemergere nel merge.
    entry_data = {"name": "Lavatrice",
                  "power_entity": "sensor.lavatrice_potenza"}
    saved = build_options(
        {"name": "Lavatrice", "power_entity": "sensor.presa_potenza"},
        OPTIONAL)
    assert {**entry_data, **saved}["power_entity"] == "sensor.presa_potenza"
    saved = build_options({"name": "Lavatrice"}, OPTIONAL)  # svuotato
    merged = {**entry_data, **saved}
    assert merged["power_entity"] is None
    # Reload: riaprire le opzioni con merged come default e salvare
    # senza toccare il campo lo lascia cancellato.
    saved = build_options({"name": "Lavatrice"}, OPTIONAL)
    assert {**entry_data, **saved}["power_entity"] is None


def test_climate_slot_clear_removes_it():
    # Slot clima svuotato nelle opzioni: None esplicito, il valore
    # originale in entry.data non riemerge nel merge.
    optional = OPTIONAL + ("climate_1_entity", "climate_1_power_entity")
    entry_data = {"name": "Casa",
                  "climate_1_entity": "climate.clima_piano_terra",
                  "climate_1_power_entity": "sensor.clima_potenza"}
    saved = build_options({"name": "Casa"}, optional)
    merged = {**entry_data, **saved}
    assert merged["climate_1_entity"] is None
    assert merged["climate_1_power_entity"] is None


def test_climate_entry_power_entity_clear():
    # Entry climatizzatore: svuotare il sensore consumo nelle opzioni
    # lo cancella davvero (niente riemersione da entry.data).
    entry_data = {"name": "Clima piano terra",
                  "climate_entity": "climate.clima_piano_terra",
                  "power_entity": "sensor.clima_potenza"}
    saved = build_options(
        {"name": "Clima piano terra",
         "climate_entity": "climate.clima_piano_terra"},
        ("power_entity",))
    merged = {**entry_data, **saved}
    assert merged["power_entity"] is None
    assert merged["climate_entity"] == "climate.clima_piano_terra"


def test_cold_alarm_options_partial_save():
    # Le nuove chiavi allarme frigo/congelatore non sono opzionali:
    # un salvataggio parziale le conserva, un valore esplicito le
    # aggiorna, e svuotare temperatura/porta resta None (non
    # riemerge il valore originale da entry.data).
    optional = OPTIONAL + ("temperature_entity", "door_entity")
    entry_data = {"name": "Congelatore",
                  "temperature_entity": "sensor.congelatore_temperatura",
                  "door_entity": "binary_sensor.congelatore_porta",
                  "temp_alarm_c": -12.0}
    existing = {**entry_data, "temp_alarm_delay_minutes": 45.0,
                "door_alarm_delay_minutes": 3.0,
                "notify_cold_alarm": True}
    saved = build_options({"name": "Congelatore"}, optional, existing)
    assert saved["temp_alarm_delay_minutes"] == 45.0
    assert saved["door_alarm_delay_minutes"] == 3.0
    assert saved["notify_cold_alarm"] is True
    assert saved["temp_alarm_c"] == -12.0
    merged = {**entry_data, **saved}
    assert merged["temperature_entity"] is None
    assert merged["door_entity"] is None
    # Toggle spento e ritardo 0 sono valori veri: restano salvati.
    saved = build_options(
        {"name": "Congelatore", "notify_cold_alarm": False,
         "door_alarm_delay_minutes": 0.0},
        optional, existing)
    assert saved["notify_cold_alarm"] is False
    assert saved["door_alarm_delay_minutes"] == 0.0


def test_v050_optional_fields_set_clear_reload():
    # v0.5.0: ritardo offline, entita' offline, tariffa e compiti
    # manutenzione sono opzionali: impostati, poi svuotati, il valore
    # originale in entry.data non deve riemergere (ritardo/tariffa
    # tornano a globale/default, compito sparisce).
    optional = OPTIONAL + (
        "offline_delay_minutes", "offline_entities",
        "energy_price_eur_kwh",
        "maintenance_task_1_name", "maintenance_task_1_interval_days",
    )
    entry_data = {
        "name": "Lavastoviglie",
        "offline_delay_minutes": 5.0,
        "offline_entities": ["sensor.lavastoviglie_potenza"],
        "energy_price_eur_kwh": 0.20,
        "maintenance_task_1_name": "Brillantante",
        "maintenance_task_1_interval_days": 30.0,
    }
    # Set: nuovi valori passano.
    saved = build_options(
        {"name": "Lavastoviglie", "offline_delay_minutes": 10.0,
         "energy_price_eur_kwh": 0.15,
         "maintenance_task_1_name": "Sale",
         "maintenance_task_1_interval_days": 90.0},
        optional)
    merged = {**entry_data, **saved}
    assert merged["offline_delay_minutes"] == 10.0
    assert merged["energy_price_eur_kwh"] == 0.15
    assert merged["maintenance_task_1_name"] == "Sale"
    # Clear: chiavi assenti dall'input -> None esplicito.
    saved = build_options({"name": "Lavastoviglie"}, optional)
    merged = {**entry_data, **saved}
    assert merged["offline_delay_minutes"] is None
    assert merged["offline_entities"] is None
    assert merged["energy_price_eur_kwh"] is None
    assert merged["maintenance_task_1_name"] is None
    assert merged["maintenance_task_1_interval_days"] is None
    # Reload: salvare di nuovo senza toccarli li lascia cancellati.
    saved = build_options({"name": "Lavastoviglie"}, optional, merged)
    merged = {**entry_data, **saved}
    assert merged["energy_price_eur_kwh"] is None
    assert merged["maintenance_task_1_name"] is None


def test_v050_home_global_fields_clear():
    # Voce Casa: ritardo offline e tariffa globali svuotabili;
    # load_log_size (non opzionale) sopravvive a salvataggio parziale.
    optional = ("home_power_entity", "notify_service",
                "offline_default_delay_minutes", "energy_price_eur_kwh")
    entry_data = {"name": "Casa", "offline_default_delay_minutes": 20.0,
                  "energy_price_eur_kwh": 0.15, "load_log_size": 50.0}
    existing = dict(entry_data)
    saved = build_options({"name": "Casa"}, optional, existing)
    merged = {**entry_data, **saved}
    assert merged["offline_default_delay_minutes"] is None
    assert merged["energy_price_eur_kwh"] is None
    assert merged["load_log_size"] == 50.0
