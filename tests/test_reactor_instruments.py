"""The X-ray instrument and heater choice in the real reactor (Nov 2026):
src/reactor/instruments.py, src/reactor/heater.py, the controller's
set_instruments / test_heater / readiness, and a full simulated cycle on the
SAXSpoint (simulated SAXSdrive + simulated separate heater). No hardware."""
from __future__ import annotations

import copy
import time
from pathlib import Path

import pytest
import yaml

from src.reactor.controller import ReactorController
from src.reactor.heater import HeaterError, SimHeater, make_heater
from src.reactor.instruments import check_pair, two_d_saxs
from src.reactor.recipe import RecipeError

RECIPE = {"T_reac": 240, "F_tot": 80, "x_ODE": 0.2, "x_TOP": 0.1, "x_oley": 0.1}


def _cfg(tmp_path, fast=False, **over):
    cfg = yaml.safe_load(open("reactor/config.yml"))
    cfg["spec"]["simulator"]["enabled"] = False
    cfg["spec"]["data_dir"] = str(tmp_path / "proj")
    cfg["project_root"] = str(tmp_path / "proj")
    (tmp_path / "proj").mkdir(exist_ok=True)
    if fast:
        cfg["spec"].update(exposure_s=0.05, frames=1, spec_lead_s=0.5)
        cfg["flush"]["duration"] = 0.6
        cfg["flush"]["blank_rinse_s"] = 0.6
        cfg["arming"] = {**cfg.get("arming", {}), "default_mode": "timed", "default_wait_s": 0.05}
        cfg["temperature"].update(mock_ramp=1e6, stable_hold=0.0, read_interval_s=0.05)
        cfg["spec"]["mock_ramp_c_per_s"] = 1e6
        cfg["heater"] = {**cfg.get("heater", {}), "sim_ramp_c_per_s": 1e6}
        cfg["saxspoint"].update(sim_measure_s=0.2, measure_margin_s=5.0)
        cfg["saxspoint"]["transfer"].update(settle_s=0.05, arrive_timeout_s=5.0, poll_s=0.02)
    for k, v in over.items():
        cfg[k] = v
    return cfg


def _ctl(tmp_path, fast=False, **over):
    events = []
    c = ReactorController(_cfg(tmp_path, fast, **over), backend="mock",
                          event_cb=lambda t, d=None: events.append((t, d)))
    c.events = events
    return c


def _wait(pred, t=10.0):
    t0 = time.time()
    while time.time() - t0 < t:
        if pred():
            return True
        time.sleep(0.05)
    return False


# ── the rules ────────────────────────────────────────────────────────────────
def test_pairs():
    assert check_pair("beamline", "instrument") == ""
    assert check_pair("saxspoint", "separate") == "" and check_pair("saxspoint", "none") == ""
    assert "trigger-only" in check_pair("saxspoint", "instrument")
    assert check_pair("xray", "none") and check_pair("beamline", "gas")
    assert two_d_saxs("/p") == "/p/2D/SAXS" and two_d_saxs("/p/2D") == "/p/2D/SAXS"


def test_default_is_exactly_as_before(tmp_path):
    c = _ctl(tmp_path)
    try:
        st = c.status()["instrument"]
        assert (st["measure"], st["heater"], st["via"]) == ("beamline", "instrument", "beamline")
        assert st["ready"] == [], "the defaults add no new gate"
    finally:
        c.shutdown()


def test_sim_heater_refuses_above_its_limit_and_has_no_real_driver_yet():
    h = SimHeater({"safety": {"T_max": 300}, "heater": {"sim_ramp_c_per_s": 1e6}})
    with pytest.raises(HeaterError):
        h.set_temperature(301)
    with pytest.raises(HeaterError):
        h.set_temperature(float("nan"))
    h.set_temperature(240)
    time.sleep(0.01)
    assert h.read_state()["temperature"] == 240
    with pytest.raises(HeaterError, match="no driver"):
        make_heater({}, "real")


# ── changing instruments ─────────────────────────────────────────────────────
def test_switch_is_refused_while_anything_is_queued_or_autonomous(tmp_path):
    c = _ctl(tmp_path)
    try:
        c.submit(RECIPE)
        ok, why = c.set_instruments("saxspoint", "none")
        assert not ok and "queue must be empty" in why
        c.clear_queue()
        c.set_auto_run(True)
        ok, why = c.set_instruments("saxspoint", "none")
        assert not ok and "autonomous" in why
        c.set_auto_run(False)
        assert c.set_instruments("saxspoint", "none")[0]
        assert c.measure == "saxspoint"
        ok, why = c.set_instruments("saxspoint", "instrument")
        assert not ok and "trigger-only" in why
    finally:
        c.shutdown()


def test_no_heater_refuses_heated_recipes_and_never_commands(tmp_path):
    cfg_b = {"T_reac": [20, 300], "F_tot": [40, 120], "x_each": [0, 0.3], "x_sum_max": 0.9}
    c = _ctl(tmp_path, bounds=cfg_b)
    try:
        assert c.set_instruments(heater="none")[0]
        with pytest.raises(RecipeError, match="needs a heater"):
            c.submit(RECIPE)
        c.submit({**RECIPE, "T_reac": 25})                 # room temperature is fine
        tgt = c.beamline._target
        c.temp.set_temperature(240)
        assert c.beamline._target == tgt, "heater None: no setpoint is ever sent"
    finally:
        c.shutdown()


def test_separate_heater_must_pass_its_test_before_start(tmp_path):
    c = _ctl(tmp_path)
    try:
        assert c.set_instruments(heater="separate")[0]
        assert c.temp.via == "heater"
        c.submit(RECIPE)
        assert c.start() is False and c.state == "idle"
        assert any("Test the heater" in w for w in c.readiness())
        assert _wait(lambda: c.test_heater()[0], 5)
        assert c.readiness() == []
        assert c.start() is True
    finally:
        c.shutdown()


def test_separate_heater_keeps_bstop_and_i0_from_the_beamline(tmp_path):
    c = _ctl(tmp_path)
    try:
        assert c.set_instruments(heater="separate")[0]
        assert _wait(lambda: c.temp.bstop is not None and c.temp.i0 is not None, 5)
    finally:
        c.shutdown()


# ── the SAXSpoint, end to end in Simulation ──────────────────────────────────
def _saxspoint_ready(c):
    assert c.set_instruments("saxspoint", "separate")[0]
    c.set_project_root(c._project_root)
    assert c.saxspoint_ping()[0]
    assert _wait(lambda: c.test_heater()[0], 5)
    assert c.readiness() == [], c.readiness()


def test_saxspoint_needs_a_ping_and_a_lead_long_enough(tmp_path):
    c = _ctl(tmp_path, fast=True)
    try:
        assert c.set_instruments("saxspoint", "separate")[0]
        assert any("Ping must answer" in w for w in c.readiness())
        c._spec_lead = 0.1                                   # shorter than the measurement
        assert c.saxspoint_ping()[0]
        assert any("at least the measurement time" in w for w in c.readiness())
    finally:
        c.shutdown()


def test_a_full_simulated_saxspoint_cycle(tmp_path):
    c = _ctl(tmp_path, fast=True)
    try:
        _saxspoint_ready(c)
        c.submit({**RECIPE, "run_duration": 1.2})
        assert c.start()
        assert _wait(lambda: len(c.history) == 1 and c.state in ("idle", "ready"), 20)
        rec = c.history[-1]
        assert (rec["instrument"], rec["heater"]) == ("saxspoint", "separate")
        dest = Path(c._project_root) / "2D" / "SAXS"
        assert _wait(lambda: len(list(dest.glob("*_sample.sim.json"))) == 1, 10)
        names = sorted(p.name for p in dest.glob("*.sim.json"))
        rid = rec["recipe_id"]
        assert any(n.endswith(f"_{rid}_bkg.sim.json") for n in names), names
        assert any(n.endswith(f"_{rid}_sample.sim.json") for n in names), names
        assert c.beamline.sent.count("start") == 2 and "stop" not in c.beamline.sent
        assert not any(t == "reactor.safety" for t, _ in c.events)
    finally:
        c.shutdown()


def test_a_saxsdrive_failure_pauses_the_loop_before_any_synthesis(tmp_path):
    c = _ctl(tmp_path, fast=True)
    try:
        _saxspoint_ready(c)
        c.beamline.sim.inject_failure("detector not ready")
        c.submit(RECIPE)
        c.submit(RECIPE)
        c.set_auto_run(True)
        assert _wait(lambda: bool(c._sp_fault), 10)
        assert _wait(lambda: c.state in ("ready", "idle") and c._pending is None, 10)
        assert c.auto_run is False, "autonomous mode is paused"
        assert len(c.queue) == 2 and len(c.history) == 0, "no synthesis ran"
        assert any(t == "reactor.safety" and d.get("check") == "SAXSpoint measurement failed"
                   for t, d in c.events)
        assert c.start() is False, "nothing starts until the operator re-checks"
        assert any("measurement failed" in w for w in c.readiness())
    finally:
        c.shutdown()


def test_saxspoint_settings_are_validated_and_the_password_is_not_saved(tmp_path):
    c = _ctl(tmp_path)
    try:
        assert c.set_instruments("saxspoint", "none")[0]
        ok, why = c.set_instruments(saxspoint={"expected_measure_s": "nan"})
        assert not ok
        ok, why = c.set_instruments(saxspoint={"transfer": {"mode": "ftp"}})
        assert not ok
        ok, _ = c.set_instruments(saxspoint={"expected_measure_s": 240,
                                             "transfer": {"mode": "sftp", "source_dir": "/D:/x",
                                                          "host": "h", "username": "u", "password": "pw"}})
        assert ok
        assert "password" not in c.cfg["saxspoint"]["transfer"]
        assert c._sp_secret == {"password": "pw"}
        assert c.cfg["saxspoint"]["expected_measure_s"] == 240
    finally:
        c.shutdown()

