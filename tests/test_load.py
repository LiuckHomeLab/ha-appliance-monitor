"""Test logica gestione carichi (load.py, senza Home Assistant)."""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "load", ROOT / "custom_components/appliance_monitor/load.py"
)
load = importlib.util.module_from_spec(spec)
sys.modules["load"] = load
spec.loader.exec_module(load)

LoadCandidate = load.LoadCandidate
LoadManager = load.LoadManager


def cand(entry_id, name, priority, **kw):
    defaults = dict(running=True, pausable=True, remote_ok=True,
                    has_pause_command=True, has_resume_command=True)
    defaults.update(kw)
    return LoadCandidate(entry_id=entry_id, name=name, priority=priority, **defaults)


def manager(**kw):
    defaults = dict(max_power_w=4500, threshold_pct=90,
                    over_minutes=2, under_minutes=5)
    defaults.update(kw)
    return LoadManager(**defaults)


def test_threshold():
    assert manager().threshold_w == 4050
    assert manager(max_power_w=3000).threshold_w == 2700
    assert manager(max_power_w=6000, threshold_pct=100).threshold_w == 6000


def test_pause_lowest_priority_first():
    loads = [cand("a", "Lavatrice", 10), cand("b", "Asciugatrice", 50),
             cand("c", "Lavastoviglie", 30)]
    assert load.pick_pause(loads, set()).entry_id == "b"
    assert load.pick_pause(loads, {"b"}).entry_id == "c"


def test_pause_skips_not_running_not_pausable_remote_off_no_command():
    loads = [
        cand("a", "A", 90, running=False),
        cand("b", "B", 80, pausable=False),
        cand("c", "C", 70, remote_ok=False),
        cand("d", "D", 60, has_pause_command=False),
        cand("e", "E", 10),
    ]
    assert load.pick_pause(loads, set()).entry_id == "e"
    assert load.pick_pause(loads[:4], set()) is None


def test_resume_reverse_order():
    loads = [cand("a", "Lavatrice", 10), cand("b", "Asciugatrice", 50),
             cand("c", "Lavastoviglie", 30)]
    assert load.pick_resume(loads, {"a", "b", "c"}).entry_id == "a"
    assert load.pick_resume(loads, {"b", "c"}).entry_id == "c"


def test_hysteresis_pause_after_over_minutes():
    m = manager()
    loads = [cand("b", "Asciugatrice", 50)]
    assert m.update(5000, 0, loads) is None       # sopra soglia, timer parte
    assert m.update(5000, 60, loads) is None      # 1 min < 2
    action = m.update(5000, 121, loads)
    assert action[0] == "pause" and action[1].entry_id == "b"
    # Niente spam: subito dopo nessuna seconda pausa.
    assert m.update(5000, 130, loads) is None


def test_brief_spike_no_pause():
    m = manager()
    loads = [cand("b", "Asciugatrice", 50)]
    assert m.update(6000, 0, loads) is None
    assert m.update(1000, 30, loads) is None      # rientra: timer azzerato
    assert m.update(6000, 40, loads) is None
    assert m.update(6000, 100, loads) is None     # solo 60s sopra


def test_second_pause_after_another_full_interval():
    m = manager()
    loads = [cand("b", "Asciugatrice", 50), cand("c", "Lavastoviglie", 30)]
    m.update(5000, 0, loads)
    assert m.update(5000, 121, loads)[1].entry_id == "b"
    assert m.update(5000, 200, loads) is None
    assert m.update(5000, 242, loads)[1].entry_id == "c"


def test_resume_after_under_minutes_one_at_a_time():
    m = manager()
    loads = [cand("a", "Lavatrice", 10), cand("b", "Asciugatrice", 50)]
    m.paused = {"a", "b"}
    assert m.update(1000, 0, loads) is None
    assert m.update(1000, 299, loads) is None
    action = m.update(1000, 301, loads)
    assert action[0] == "resume" and action[1].entry_id == "a"
    assert m.update(1000, 400, loads) is None     # uno alla volta
    assert m.update(1000, 602, loads)[1].entry_id == "b"
    assert m.paused == set()


def test_no_power_no_action_and_timers_reset():
    m = manager()
    loads = [cand("b", "Asciugatrice", 50)]
    m.update(5000, 0, loads)
    assert m.update(None, 200, loads) is None
    assert m.update(5000, 210, loads) is None     # timer ripartito
    assert m.update(5000, 300, loads) is None


def test_persistence_roundtrip():
    m = manager()
    m.paused = {"a", "b"}
    restored = LoadManager.from_dict(m.to_dict(), max_power_w=3000)
    assert restored.paused == {"a", "b"}
    assert restored.max_power_w == 3000


def test_forget_missing():
    m = manager()
    m.paused = {"a", "gone"}
    m.forget_missing({"a"})
    assert m.paused == {"a"}


def test_resume_headroom_fit_and_no_fit():
    # Soglia 2700: lavatrice stimata 800W riprende solo sotto 1900.
    loads = [cand("a", "Lavatrice", 10, typical_power_w=800)]
    m = manager(max_power_w=3000, under_minutes=1)
    m.paused = {"a": {"estimated_draw_w": 800, "paused_at": 0,
                      "estimate_source": "typical"}}
    assert m.update(2000, 0, loads) is None
    assert m.update(2000, 61, loads) is None      # 2000+800 > 2700
    assert m.paused == {"a"}
    action = m.update(1800, 70, loads)            # 1800+800 < 2700
    assert action[0] == "resume" and m.paused == set()


def test_resume_picks_highest_priority_that_fits():
    loads = [cand("a", "Lavatrice", 10, typical_power_w=2000),
             cand("b", "Asciugatrice", 50, typical_power_w=500)]
    paused = {"a": load.PausedInfo(estimated_draw_w=2000),
              "b": load.PausedInfo(estimated_draw_w=500)}
    # 1500+2000 non rientra, 1500+500 si': riprende b.
    assert load.pick_resume(loads, {"a", "b"}, power_w=1500,
                            threshold_w=2700, estimates=paused).entry_id == "b"
    assert load.pick_resume(loads, {"a", "b"}, power_w=500,
                            threshold_w=2700, estimates=paused).entry_id == "a"


def test_resume_unknown_estimate_fallback():
    loads = [cand("a", "Lavatrice", 10)]
    m = manager(max_power_w=3000, under_minutes=1)
    m.paused = {"a"}
    m.update(2600, 0, loads)
    action = m.update(2600, 61, loads)  # stima ignota: come prima
    assert action[0] == "resume"


def test_pause_records_typical_and_drop_estimation():
    loads = [cand("a", "Lavatrice", 10, typical_power_w=800),
             cand("b", "Asciugatrice", 50)]
    m = manager(max_power_w=3000, over_minutes=1)
    m.update(3200, 0, loads)
    assert m.update(3200, 61, loads)[1].entry_id == "b"  # priorita' bassa
    info = m.paused_info["b"]
    assert info.estimated_draw_w is None and info.power_before_w == 3200
    m.update(2300, 61 + 45, loads)  # calo 900W dopo 45s
    assert m.paused_info["b"].estimated_draw_w == 900
    assert m.paused_info["b"].estimate_source == "drop"
    # Stima tipica registrata subito.
    m2 = manager(max_power_w=3000, over_minutes=1)
    m2.update(3200, 0, [loads[0]])
    m2.update(3200, 61, [loads[0]])
    assert m2.paused_info["a"].estimated_draw_w == 800
    assert m2.paused_info["a"].estimate_source == "typical"


def test_estimate_from_drop_sanity():
    assert load.estimate_from_drop(3200, 2300, 3000) == 900
    assert load.estimate_from_drop(3200, 3180, 3000) is None   # rumore
    assert load.estimate_from_drop(3200, 3300, 3000) is None   # salita
    assert load.estimate_from_drop(None, 2300, 3000) is None


def test_persistence_migration_old_list_format():
    restored = LoadManager.from_dict({"paused": ["a", "b"]})
    assert restored.paused == {"a", "b"}
    assert restored.paused_info["a"].estimated_draw_w is None
    m = manager()
    m.paused = {"a": {"estimated_draw_w": 800, "paused_at": 123,
                      "power_before_w": 3200, "estimate_source": "drop"}}
    again = LoadManager.from_dict(m.to_dict())
    assert again.paused_info["a"].estimated_draw_w == 800
    assert again.paused_info["a"].estimate_source == "drop"


def test_normalize_power_w_units_and_invalid():
    assert load.normalize_power_w("820", "W") == 820
    assert load.normalize_power_w("0.82", "kW") == 820
    assert load.normalize_power_w(1.5, "kilowatt") == 1500
    assert load.normalize_power_w("unavailable", "W") is None
    assert load.normalize_power_w("unknown", "W") is None
    assert load.normalize_power_w(None, "W") is None
    assert load.normalize_power_w("0", "W") is None
    assert load.normalize_power_w("-50", "W") is None
    assert load.normalize_power_w("99999", "W") is None  # assurdo


def test_pause_records_sensor_over_typical():
    # Sensore consumo configurato: misura vera, niente stima.
    loads = [cand("a", "Lavatrice", 10, typical_power_w=1500,
                  power_entity="sensor.lavatrice_potenza",
                  current_draw_w=load.normalize_power_w("0.82", "kW"))]
    m = manager(max_power_w=3000, over_minutes=1)
    m.update(3200, 0, loads)
    assert m.update(3200, 61, loads)[1].entry_id == "a"
    info = m.paused_info["a"]
    assert info.estimated_draw_w == 820
    assert info.estimate_source == "sensore"
    # Ripresa solo se attuale + 820 < 2700, come con la stima.
    m2 = manager(max_power_w=3000, under_minutes=1)
    m2.paused = m.paused_info
    assert m2.update(2000, 0, loads) is None
    assert m2.update(2000, 61, loads) is None
    assert m2.update(1800, 70, loads)[0] == "resume"


def test_pause_invalid_sensor_falls_back_to_typical_then_drop():
    # Lettura sensore invalida (unavailable -> None): tipica.
    loads = [cand("a", "Lavatrice", 10, typical_power_w=800,
                  power_entity="sensor.lavatrice_potenza",
                  current_draw_w=load.normalize_power_w("unavailable", "W"))]
    m = manager(max_power_w=3000, over_minutes=1)
    m.update(3200, 0, loads)
    m.update(3200, 61, loads)
    assert m.paused_info["a"].estimated_draw_w == 800
    assert m.paused_info["a"].estimate_source == "typical"
    # Senza tipica e sensore a zero: stima dal calo dopo la pausa.
    loads = [cand("b", "Asciugatrice", 50,
                  power_entity="sensor.asciugatrice_potenza",
                  current_draw_w=load.normalize_power_w("0", "W"))]
    m = manager(max_power_w=3000, over_minutes=1)
    m.update(3200, 0, loads)
    m.update(3200, 61, loads)
    assert m.paused_info["b"].estimated_draw_w is None
    m.update(2300, 61 + 45, loads)
    assert m.paused_info["b"].estimated_draw_w == 900
    assert m.paused_info["b"].estimate_source == "drop"


def clima(entry_id="climate:climate.clima_piano_terra", name="Clima PT",
          priority=20, **kw):
    defaults = dict(kind="climate", entity_id="climate.clima_piano_terra",
                    min_off_minutes=3, min_on_minutes=5,
                    drop_if_running_while_paused=True,
                    typical_power_w=1200)
    defaults.update(kw)
    return cand(entry_id, name, priority, **defaults)


def test_climate_slots_add_remove_defaults():
    cfg = {
        "climate_1_entity": "climate.clima_piano_terra",
        "climate_1_enabled": True,
        "climate_1_priority": 20,
        "climate_1_typical_power_w": 1200,
        "climate_2_entity": "climate.clima_primo_piano",
        "climate_2_enabled": False,          # disabilitato: fuori
        "climate_3_entity": None,            # svuotato nelle opzioni
        "climate_4_entity": "",
    }
    slots = load.build_climate_load_configs(cfg)
    assert len(slots) == 1
    assert slots[0]["entry_id"] == "climate:climate.clima_piano_terra"
    assert slots[0]["priority"] == 20
    assert slots[0]["typical_power_w"] == 1200
    # Default priorita'/tipica se non impostati.
    slots = load.build_climate_load_configs(
        {"climate_1_entity": "climate.x"})
    assert slots[0]["priority"] == 30
    assert slots[0]["typical_power_w"] == 1200
    assert load.build_climate_load_configs({}) == []


def test_climate_running_and_saved_state_restore():
    assert load.is_climate_running("cool")
    assert load.is_climate_running("heat")
    assert not load.is_climate_running("off")
    assert not load.is_climate_running("unavailable")
    assert not load.is_climate_running(None)
    saved = load.climate_saved_state("cool", {
        "temperature": 24, "preset_mode": "comfort",
        "fan_mode": "auto", "swing_mode": "off", "current_temperature": 26,
    })
    assert saved == {"hvac_mode": "cool", "temperature": 24,
                     "preset_mode": "comfort", "fan_mode": "auto",
                     "swing_mode": "off"}
    calls = load.climate_restore_calls(saved)
    assert calls[0] == ("set_hvac_mode", {"hvac_mode": "cool"})
    assert ("set_temperature", {"temperature": 24, "hvac_mode": "cool"}) in calls
    assert ("set_preset_mode", {"preset_mode": "comfort"}) in calls
    assert ("set_fan_mode", {"fan_mode": "auto"}) in calls
    # Senza stato salvato o modo off: non riaccendere a caso.
    assert load.climate_restore_calls(None) == []
    assert load.climate_restore_calls({"hvac_mode": "off"}) == []


def test_climate_interleaved_priority_and_headroom():
    loads = [cand("a", "Lavatrice", 10, typical_power_w=1500),
             clima(priority=20),
             cand("b", "Asciugatrice", 50, typical_power_w=1000)]
    # Sacrificio: asciugatrice (50), poi clima (20), poi lavatrice (10).
    assert load.pick_pause(loads, set()).entry_id == "b"
    assert load.pick_pause(loads, {"b"}).entry_id.startswith("climate:")
    # Clima spento: mai candidato.
    off = clima(running=False)
    assert load.pick_pause([off], set()) is None
    # Ripresa con margine: 1600 + 1200 > 2700 no; 1400 + 1200 < 2700 si'.
    m = manager(max_power_w=3000, under_minutes=1)
    cid = loads[1].entry_id
    m.paused = {cid: {"estimated_draw_w": 1200, "paused_at": 0,
                      "estimate_source": "typical",
                      "saved_state": {"hvac_mode": "cool", "temperature": 24}}}
    assert m.update(1600, 1000, loads) is None
    assert m.update(1600, 1061, loads) is None
    action = m.update(1400, 1070, loads)
    assert action[0] == "resume" and action[1].entry_id == cid


def test_climate_anti_short_cycle():
    c = clima()
    m = manager(max_power_w=3000, over_minutes=1, under_minutes=1)
    # Pausa a t=61.
    m.update(3200, 0, [c])
    assert m.update(3200, 61, [c])[0] == "pause"
    # Sotto soglia subito: niente ripresa prima di 3 min di off,
    # anche se il ritardo sotto soglia (1 min) e' passato.
    assert m.update(1000, 70, [c]) is None
    assert m.update(1000, 61 + 150, [c]) is None   # 2.5 min < 3
    assert m.update(1000, 61 + 181, [c])[0] == "resume"
    # Ripreso a t=242: nuova pausa non prima di 5 min di on.
    resumed_at = 61 + 181
    m.update(3200, resumed_at + 10, [c])
    assert m.update(3200, resumed_at + 71, [c]) is None   # vincolo on
    m.update(3200, resumed_at + 200, [c])
    assert m.update(3200, resumed_at + 301, [c])[0] == "pause"
    # Con altro carico disponibile, si pausa quello durante il vincolo.
    other = cand("b", "Asciugatrice", 50)
    assert load.pick_pause(
        [c, other], set(), now=resumed_at + 60,
        resumed_at={c.entry_id: resumed_at}).entry_id == "b"


def test_climate_manual_override_drop():
    c = clima()
    m = manager(max_power_w=3000, over_minutes=1)
    m.paused = {c.entry_id: {"estimated_draw_w": 1200, "paused_at": 1000,
                             "saved_state": {"hvac_mode": "cool"}}}
    # Grazia 60s: ancora acceso subito dopo lo spegnimento, non drop.
    assert m.forget_manual_overrides([c], now=1030) == []
    assert c.entry_id in m.paused
    # Riacceso a mano dopo la grazia: dimenticato, anti short-cycle armato.
    assert m.forget_manual_overrides([c], now=1200) == [c.entry_id]
    assert m.paused == set()
    # Spento (pausa regolare): resta nel set.
    m.paused = {c.entry_id: {"paused_at": 1000}}
    assert m.forget_manual_overrides([clima(running=False)], now=2000) == []
    assert c.entry_id in m.paused


def test_climate_paused_state_persistence():
    m = manager()
    cid = "climate:climate.clima_piano_terra"
    m.paused = {cid: {"estimated_draw_w": 1200, "paused_at": 5,
                      "saved_state": {"hvac_mode": "heat",
                                      "temperature": 21,
                                      "preset_mode": "none"}}}
    m._resumed_at = {"altro": 99}
    restored = LoadManager.from_dict(m.to_dict())
    assert restored.paused_info[cid].saved_state["hvac_mode"] == "heat"
    assert restored.paused_info[cid].saved_state["temperature"] == 21
    assert restored._resumed_at == {"altro": 99}


def test_climate_entry_config():
    cfg = {"climate_entity": "climate.clima_piano_terra",
           "load_priority": 20, "typical_power_w": 1200,
           "power_entity": "sensor.clima_potenza", "load_pausable": True}
    c = load.climate_entry_config(cfg, "entry123", "Clima piano terra")
    assert c["entry_id"] == "entry123"  # chiave = entry propria, non slot
    assert c["entity_id"] == "climate.clima_piano_terra"
    assert c["priority"] == 20 and c["pausable"] is True
    # Default e disabilitato: resta visibile ma non pausabile.
    c2 = load.climate_entry_config(
        {"climate_entity": "climate.x", "load_pausable": False}, "e2", "X")
    assert c2["priority"] == 30 and c2["typical_power_w"] == 1200.0
    assert c2["pausable"] is False and c2["power_entity"] is None
    assert load.climate_entry_config({}, "e3", "Senza") is None
    assert load.climate_entry_config(
        {"climate_entity": None}, "e3", "Svuotato") is None


def test_climate_migration_plan_and_duplicate_suppression():
    casa = {
        "climate_1_entity": "climate.clima_piano_terra",
        "climate_1_enabled": True, "climate_1_priority": 20,
        "climate_1_typical_power_w": 1200,
        "climate_2_entity": "climate.clima_primo_piano",
        "climate_2_enabled": False, "climate_2_priority": 25,
        "climate_2_typical_power_w": 1200,
        "climate_2_power_entity": "sensor.clima_pp_potenza",
        "climate_3_entity": None,
    }
    # Nessuna entry clima: entrambi gli slot da importare, lo slot
    # disabilitato diventa pausable=False (scelta non persa).
    plan = load.climate_migration_plan(casa, set())
    assert [p["entity_id"] for p in plan] == [
        "climate.clima_piano_terra", "climate.clima_primo_piano"]
    assert plan[0]["pausable"] is True and plan[0]["priority"] == 20
    assert plan[1]["pausable"] is False
    assert plan[1]["power_entity"] == "sensor.clima_pp_potenza"
    # Entry gia' esistente per piano terra: niente doppione.
    plan2 = load.climate_migration_plan(
        casa, {"climate.clima_piano_terra"})
    assert [p["entity_id"] for p in plan2] == ["climate.clima_primo_piano"]
    # Slot legacy onorati solo se senza entry propria.
    slots = load.build_climate_load_configs(
        casa, exclude_entity_ids={"climate.clima_piano_terra"})
    assert slots == []  # primo piano disabilitato, piano terra escluso
    slots = load.build_climate_load_configs(casa)
    assert [s["entity_id"] for s in slots] == ["climate.clima_piano_terra"]


def test_climate_paused_remap_legacy_key():
    m = manager()
    old = "climate:climate.clima_piano_terra"
    m.paused = {old: {"estimated_draw_w": 1200, "paused_at": 5,
                      "saved_state": {"hvac_mode": "heat",
                                      "temperature": 21}}}
    m._resumed_at = {old: 1}
    assert m.remap_paused({old: "entry123"}) is True
    assert m.paused == {"entry123"}
    assert m.paused_info["entry123"].saved_state["temperature"] == 21
    assert m._resumed_at == {"entry123": 1}
    # Idempotente / nessun conflitto se nuova chiave gia' presente.
    assert m.remap_paused({old: "entry123"}) is False


def test_scheduled_appliance_not_load_candidate():
    # Partenza ritardata: armata ma non in funzione, mai pausata.
    washer = cand("w", "Lavatrice", 10, running=False, scheduled=True)
    dryer = cand("d", "Asciugatrice", 50)
    assert washer.can_pause is False
    assert load.pick_pause([washer], set()) is None
    assert load.pick_pause([washer, dryer], set()).entry_id == "d"
