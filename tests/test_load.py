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
