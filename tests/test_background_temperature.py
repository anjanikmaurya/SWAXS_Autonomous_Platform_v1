"""Every background is measured at the temperature of the sample it pairs with
(Nov 2026).

Before: the reactor cooled to room temperature (temperature.cooldown_c) the
moment a synthesis ended, so the flush, and the background taken in it, ran at
~25 °C while the sample had been measured at e.g. 240 °C.

Now:
  * background_when "before": at the end of a run the reactor RAMPS to the next
    condition's T during the flush that doubles as its blank;
  * background_when "after": the finished condition's T is held for its
    background;
  * the background fires only once the setpoint and the reading agree (the
    temperature-arming gate), in either arm mode; the flush keeps running while
    it ramps; after temperature.timeout it fires anyway, with a warning;
  * cooldown_c is used only when no condition follows.
"""
from __future__ import annotations

import copy
import time

from src.reactor import load_config, ReactorController
from src.reactor.recipe import Recipe


def _ctl(when="before", **over):
    cfg = copy.deepcopy(load_config())
    cfg.setdefault("spec", {})["simulator"] = {"enabled": False}
    cfg["spec"]["background_when"] = when
    cfg.setdefault("temperature", {})["cooldown_c"] = 25.0
    for k, v in over.items():
        cfg["temperature"][k] = v
    logs = []
    c = ReactorController(cfg, backend="mock", log_cb=lambda m, t="info": logs.append((t, m)))
    c._alive = False
    time.sleep(0.25)                       # the loop thread exits; tests drive it
    c._spec_enabled = True
    c.auto_run = True
    c.logs = logs
    c._fired = []
    c._fire_spec_collection = lambda rid, kind, *a, **k: c._fired.append((rid, kind))
    c._manifest = lambda *a, **k: None
    c._feedback = lambda *a, **k: None
    c._event = lambda *a, **k: None
    return c


def _rec(rid, T):
    return Recipe(T_reac=T, F_tot=80, x_ODE=0.2, x_TOP=0.1, x_oley=0.1, recipe_id=rid)


def _running(c, rid="r001", T=240):
    c.current = _rec(rid, T)
    c.setpoints = {}
    c._run_started = time.time() - 30
    c._run_deadline = time.time() + 1
    c.state = "running"
    c.temp.set_temperature(T)


def _said(c, needle):
    return any(needle.lower() in m.lower() for _t, m in c.logs)


def test_before_mode_ramps_to_the_next_condition_not_to_room_temperature():
    c = _ctl("before")
    try:
        _running(c, "r001", 240)
        c.queue.append((_rec("r002", 280), {}))
        c._end_run(flush=True)
        assert c.state == "flushing" and c._flush_kind == "blank"
        assert c._bkg_recipe_id == "r002"
        assert c.temp.target == 280, "the flush must ramp to the next condition's T"
        assert c._bkg_T == 280
        assert not _said(c, "cooling to")
    finally:
        c.shutdown()


def test_after_mode_holds_the_finished_conditions_temperature_for_its_background():
    c = _ctl("after")
    try:
        _running(c, "r001", 240)
        c._end_run(flush=True)
        assert c.state == "flushing" and c._bkg_recipe_id == "r001"
        assert c.temp.target == 240 and c._bkg_T == 240
        assert not _said(c, "cooling to")
        # flush done, nothing queued: NOW it cools
        c._bkg_fired = True
        c._end_flush()
        assert c.temp.target == 25.0 and _said(c, "cooling to 25")
    finally:
        c.shutdown()


def test_nothing_queued_in_before_mode_cools_at_the_end_of_the_run():
    c = _ctl("before")
    try:
        _running(c, "r001", 240)
        c._end_run(flush=True)
        assert c._flush_kind == "flush" and c._bkg_recipe_id == ""
        assert c.temp.target == 25.0
    finally:
        c.shutdown()


def test_first_blank_ramps_to_its_own_condition():
    c = _ctl("before")
    try:
        c.queue.append((_rec("r001", 260), {}))
        c._begin_next()
        assert c._flush_kind == "blank" and c.temp.target == 260 and c._bkg_T == 260
    finally:
        c.shutdown()


def test_background_waits_for_the_temperature_and_the_flush_keeps_running(monkeypatch):
    c = _ctl("before")
    try:
        _running(c, "r001", 240)
        c.queue.append((_rec("r002", 280), {}))
        c._end_run(flush=True)
        c._flush_deadline = time.time() - 1          # the planned firing time has passed
        stable = {"v": False}
        monkeypatch.setattr(c.temp, "is_stable", lambda: stable["v"])
        c._tick_once()
        assert c._fired == [], "no background while it is still ramping"
        assert c.state == "flushing", "the flush must not end before its background"
        assert c.status()["ramping"] is True and c.status()["bkg_target_T"] == 280
        assert _said(c, "RAMPING")
        stable["v"] = True
        c._tick_once()
        time.sleep(0.05)
        assert c._fired == [("r002", "background")]
        assert c.state == "flushing", "keeps flushing for the collection (lead time)"
        assert c._flush_deadline >= time.time() + c._spec_lead - 1
        assert c.status()["ramping"] is False
    finally:
        c.shutdown()


def test_background_fires_anyway_after_the_temperature_timeout(monkeypatch):
    c = _ctl("before", timeout=60.0)
    try:
        _running(c, "r001", 240)
        c.queue.append((_rec("r002", 280), {}))
        c._end_run(flush=True)
        monkeypatch.setattr(c.temp, "is_stable", lambda: False)
        now = time.time()
        assert c._bkg_temperature_ready(now) is False
        c._bkg_wait_since = now - 61
        assert c._bkg_temperature_ready(now) is True
        assert _said(c, "NOT at the sample temperature")
    finally:
        c.shutdown()


def test_unwired_temperature_cannot_be_checked_and_does_not_block(monkeypatch):
    c = _ctl("before")
    try:
        _running(c, "r001", 240)
        c.queue.append((_rec("r002", 280), {}))
        c._end_run(flush=True)
        monkeypatch.setattr(type(c.temp), "source", property(lambda s: "unwired"))
        assert c._bkg_temperature_ready(time.time()) is True
        assert _said(c, "no temperature source is wired")
    finally:
        c.shutdown()


def test_no_background_means_no_temperature_condition():
    c = _ctl("before")
    try:
        c._spec_enabled = False
        _running(c, "r001", 240)
        c._end_run(flush=True)
        assert c._bkg_T is None and c._bkg_temperature_ready(time.time()) is True
    finally:
        c.shutdown()


def test_after_mode_uses_each_conditions_own_temperature(monkeypatch):
    """Audit RQ1: the first condition's T was kept for every later flush."""
    c = _ctl("after")
    try:
        _running(c, "r001", 240)
        c.queue.append((_rec("r002", 280), {}))
        c._end_run(flush=True)
        assert c._bkg_T == 240
        c._bkg_fired = True
        c._end_flush()                                   # advances to r002
        _running(c, "r002", 280)
        c._end_run(flush=True)
        assert c._bkg_T == 280, "r002's background must be measured at 280 °C"
        monkeypatch.setattr(c.temp, "is_stable", lambda: True)
        assert c._bkg_temperature_ready(time.time()) is True
    finally:
        c.shutdown()


def test_stop_during_a_ramping_flush_cools_the_reactor():
    """Audit RQ2: Stop left the heater at the next condition's T, idle."""
    c = _ctl("before")
    try:
        _running(c, "r001", 240)
        c.queue.append((_rec("r002", 280), {}))
        c._end_run(flush=True)
        assert c.temp.target == 280
        ok, _msg = c.abort()
        assert ok and c.state == "idle"
        assert c.temp.target == 25.0 and c._bkg_T is None
        assert c.status()["bkg_target_T"] is None
    finally:
        c.shutdown()


def test_estop_still_leaves_the_temperature_alone():
    c = _ctl("before")
    try:
        _running(c, "r001", 240)
        c.queue.append((_rec("r002", 280), {}))
        c._end_run(flush=True)
        c.estop()
        assert c.temp.target == 280
    finally:
        c.shutdown()


def test_temperature_timeout_alerts_the_watchdog(monkeypatch):
    """Audit RQ4: a heater that never reaches the target was only logged."""
    c = _ctl("before", timeout=60.0)
    try:
        ev = []
        c._event = lambda t, d=None: ev.append((t, d))
        _running(c, "r001", 240)
        c.queue.append((_rec("r002", 280), {}))
        c._end_run(flush=True)
        monkeypatch.setattr(c.temp, "is_stable", lambda: False)
        now = time.time()
        c._bkg_temperature_ready(now)
        c._bkg_wait_since = now - 61
        assert c._bkg_temperature_ready(now) is True
        assert any(t == "reactor.safety" and d["check"] == "temperature not reached" for t, d in ev)
    finally:
        c.shutdown()


def test_old_background_target_not_shown_outside_a_flush():
    c = _ctl("before")
    try:
        _running(c, "r001", 240)
        c.queue.append((_rec("r002", 280), {}))
        c._end_run(flush=True)
        c.estop()
        assert c.status()["bkg_target_T"] is None
    finally:
        c.shutdown()


def test_nan_flush_duration_is_refused():
    """Audit RQ3: a NaN duration made a flush that never ends."""
    c = _ctl("before")
    try:
        c.set_run_settings({"flush_duration": "nan", "flush_rate": "inf"})
        assert c.live_flush_duration is None and c.live_flush_rate is None
        c._enter_flush(rate=float("nan"), duration=float("inf"))
        import math
        assert math.isfinite(c._flush_deadline)
    finally:
        c.shutdown()


def test_flush_route_refuses_non_numbers_before_touching_pumps(tmp_path, monkeypatch):
    """Audit RQ3: /api/flush took "nan" (endless flush) and "abc" (500)."""
    import importlib.util
    import json
    from pathlib import Path
    monkeypatch.setenv("SWAXS_PROJECT", str(tmp_path))
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location("reactor_app_flush", root / "reactor/app.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    try:
        called = []
        monkeypatch.setattr(m._ctrl, "flush_now", lambda *a, **k: called.append(a) or True)
        cl = m.app.test_client()
        for body in ({"duration": "nan"}, {"rate": "inf"}, {"duration": "abc"}, {"rate": -5}):
            assert cl.post("/api/flush", json=body).status_code == 400, body
        assert called == [], "the pumps must not be touched for a refused value"
        assert cl.post("/api/flush", json={"duration": "30"}).status_code == 200
        assert called == [(None, 30.0)]
        s2 = m._finite({"a": float("nan"), "b": [float("inf"), 1.0]})
        assert s2 == {"a": None, "b": [None, 1.0]}
        json.dumps(s2, allow_nan=False)
    finally:
        try:
            m._ctrl.shutdown()
        except Exception:
            pass
