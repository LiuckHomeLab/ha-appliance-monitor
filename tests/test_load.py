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
