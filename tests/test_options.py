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

OPTIONAL = ("remote_control_entity", "info_entities", "notify_service")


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
