"""Synthesis app deep audit, November 2026 (docs/audits/SYNTHESIS_DEEP_AUDIT_2026_11.md).
One test (or more) per fixed item; mock backend, simulated SAXSdrive, no hardware."""
from __future__ import annotations

import copy
import time
from pathlib import Path

import pytest
import yaml

from src.beamline.saxspoint import SaxsdriveSim, SaxspointDriver
from src.beamline.saxspoint_transfer import DataTransfer, matches
from src.reactor.controller import ReactorController


def _wait(pred, t=15.0):
    t0 = time.time()
    while time.time() - t0 < t:
        if pred():
            return True
        time.sleep(0.05)
    return False


def _cfg(tmp_path, **spec):
    cfg = yaml.safe_load(open("reactor/config.yml"))
    cfg["spec"]["simulator"]["enabled"] = False
    cfg["spec"].update(data_dir=str(tmp_path / "proj"), **spec)
    cfg["project_root"] = str(tmp_path / "proj")
    (tmp_path / "proj").mkdir(exist_ok=True)
    return cfg


def _ctl(tmp_path, cfg=None, **kw):
    logs, events = [], []
    c = ReactorController(cfg or _cfg(tmp_path), backend="mock",
                          log_cb=lambda m, t="info": logs.append((t, m)),
                          event_cb=lambda t, d=None: events.append((t, d)), **kw)
    c.logs, c.events = logs, events
    return c


RECIPE = {"T_reac": 240, "F_tot": 80, "x_ODE": 0.2, "x_TOP": 0.1, "x_oley": 0.1}


# ── RC1 / RX3: reagents never start, and a phase never ends, while a shot runs ──
def test_reagents_wait_for_the_background_shot_to_finish(tmp_path):
    cfg = _cfg(tmp_path, mock_collect_s=3.0, mock_ramp_c_per_s=1e6, spec_lead_s=5.0,
               exposure_s=2.0, frames=1)
    cfg["flush"]["blank_rinse_s"] = 0.5
    cfg["temperature"].update(stable_hold=0.0, mock_ramp=1e6, read_interval_s=0.05)
    c = _ctl(tmp_path, cfg)
    try:
        c.set_run_settings({"arm_mode": "temperature", "run_duration": 30})
        c._line_clean = True
        c.submit({**RECIPE, "recipe_id": "r001"})
        assert c.start()
        bad = []
        t0 = time.time()
        while time.time() - t0 < 12 and c.state != "running":
            if c.state in ("arming", "running") and c.shots_in_flight():
                bad.append(c.state)
            time.sleep(0.02)
        assert c.state == "running", c.logs[-5:]
        assert not bad, "a recipe armed or ran while its background was being measured"
        assert any("flush end held" in m for _t, m in c.logs)
    finally:
        c.shutdown()


def test_a_short_beamline_lead_holds_the_run_instead_of_cutting_the_shot(tmp_path):
    cfg = _cfg(tmp_path, mock_collect_s=1.5, spec_lead_s=0.2, exposure_s=1.0, frames=1)
    cfg["spec"]["enabled"] = True
    c = _ctl(tmp_path, cfg)
    try:
        c._spec_enabled = True
        c.background_when = "after"
        c.set_run_settings({"arm_mode": "timed", "arm_wait_s": 0, "run_duration": 0.5})
        c.submit({**RECIPE, "recipe_id": "r002"})
        assert c.start()
        assert _wait(lambda: len(c.history) == 1, 15)
        assert any("shorter than the shot" in m for _t, m in c.logs)
        assert any("run end held" in m for _t, m in c.logs)
        assert c.history[-1]["duration_s"] >= 1.2, "the run was held until the shot finished"
    finally:
        c.shutdown()


# ── RX1: an earlier shot's late answer never closes this one ────────────────
def test_a_late_answer_for_another_postfix_is_ignored(tmp_path):
    sim = SaxsdriveSim(measure_s=1.0)
    sim.operator_start_experiment()
    try:
        d = SaxspointDriver({"saxspoint": {"host": "127.0.0.1", "port": sim.port,
                                           "expected_measure_s": 0.2, "measure_margin_s": 0.2}})
        with pytest.raises(Exception):
            d.collect(postfix="A_sample")          # times out, A still measuring
        assert d.ping()
        time.sleep(1.2)                            # A's "finished" now waits on the new link
        d.sp["expected_measure_s"] = 3.0
        t0 = time.time()
        d.collect(postfix="B_sample")
        assert d.last_result["NexusFilePostfix"] == "B_sample"
        assert time.time() - t0 > 0.5, "B must wait for its own answer"
        d.close()
    finally:
        sim.close()


# ── RX2: only a file new since the shot is its data ─────────────────────────
def test_old_files_are_never_taken_for_a_new_shot(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    old = src / "AutoRun_001_r01_bkg.h5"
    old.write_bytes(b"OLD")
    t = DataTransfer({"mode": "local", "source_dir": str(src), "dest_dir": str(dst),
                      "settle_s": 0.05, "poll_s": 0.02, "arrive_timeout_s": 0.4})
    t.snapshot()
    with pytest.raises(Exception, match="no file"):
        t.wait_for("r01_bkg")                     # only the old one exists
    t.snapshot()
    new = src / "AutoRun_002_r01_bkg.h5"
    new.write_bytes(b"NEW")
    assert [p.read_bytes() for p in t.wait_for("r01_bkg")] == [b"NEW"]


def test_same_name_different_data_is_kept_not_skipped(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    f = src / "X_r01_sample.h5"
    f.write_bytes(b"AAA")
    t = DataTransfer({"mode": "local", "source_dir": str(src), "dest_dir": str(dst),
                      "settle_s": 0.05, "poll_s": 0.02, "arrive_timeout_s": 1.0})
    t.snapshot()
    time.sleep(0.01)
    f.write_bytes(b"BBB")                          # same name, same size, new data
    import os
    os.utime(f, (time.time() + 5, time.time() + 5))
    got = t.wait_for("r01_sample")
    assert got[0].read_bytes() == b"BBB"
    t.snapshot()
    f.write_bytes(b"CCC")
    os.utime(f, (time.time() + 10, time.time() + 10))
    got2 = t.wait_for("r01_sample")
    assert got2[0].name == "X_r01_sample__2.h5" and got2[0].read_bytes() == b"CCC"
    assert (dst / "X_r01_sample.h5").read_bytes() == b"BBB", "the earlier data is kept"


def test_matching_needs_a_boundary_on_both_sides():
    assert matches("Run_c11_sample.h5", "c11_sample")
    assert not matches("Run_c11_sample.h5", "1_sample")
    assert not matches("xr01_bkg.h5", "r01_bkg")


# ── RA1: no cross-site POST moves the rig ────────────────────────────────────
def _app(tmp_path, monkeypatch, tag):
    import importlib.util as iu
    monkeypatch.setenv("SWAXS_PROJECT", str(tmp_path))
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    monkeypatch.setenv("SWAXS_NO_WATCH", "1")
    monkeypatch.setenv("SWAXS_NO_BUS", "1")
    spec = iu.spec_from_file_location(f"reactor_app_{tag}", Path("reactor/app.py").resolve())
    m = iu.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_cross_site_posts_are_refused(tmp_path, monkeypatch):
    m = _app(tmp_path, monkeypatch, "xs")
    try:
        cl = m.app.test_client()
        evil = {"Origin": "https://evil.example"}
        for path, body in (("/api/auto_run", {"on": True}), ("/api/start", {}), ("/api/estop", {}),
                           ("/api/recipe", RECIPE), ("/api/shutdown", {})):
            assert cl.post(path, json=body, headers=evil).status_code == 403, path
        assert m._ctrl.auto_run is False and not m._ctrl.queue
        ok = cl.post("/api/auto_run", json={"on": False}, headers={"Origin": "http://localhost:5108"})
        assert ok.status_code == 200
    finally:
        m._ctrl.shutdown()


# ── RA2: ids and folders cannot carry commands or paths ─────────────────────
@pytest.mark.parametrize("rid", ["r9; umv samx 99", "../../escape", "a b", "x" * 65, "Cu_water_01", "r1_sample"])
def test_bad_recipe_ids_are_refused(tmp_path, rid):
    from src.reactor.recipe import RecipeError
    c = _ctl(tmp_path)
    try:
        with pytest.raises(RecipeError):
            c.submit({**RECIPE, "recipe_id": rid})
        assert not c.queue
    finally:
        c.shutdown()


def test_a_save_folder_with_command_characters_is_refused(tmp_path):
    c = _ctl(tmp_path)
    try:
        ok, why = c.set_spec_settings({"data_dir": "/x; umv samx 99"})
        assert not ok and c._spec_data_dir != "/x; umv samx 99"
        c.set_data_dir("/y\nsopen")
        assert "sopen" not in c._spec_data_dir
    finally:
        c.shutdown()


# ── RA3: never dosed twice ───────────────────────────────────────────────────
def test_the_same_condition_is_not_queued_twice(tmp_path):
    from src.reactor.recipe import DuplicateRecipe
    c = _ctl(tmp_path)
    try:
        c.submit({**RECIPE, "recipe_id": "r001"})
        with pytest.raises(DuplicateRecipe):
            c.submit({**RECIPE, "recipe_id": "r001"})
        assert [r.recipe_id for r, _ in c.queue] == ["r001"]
    finally:
        c.shutdown()


# ── RA4: an E-stopped run is closed on the record ────────────────────────────
def test_an_estop_during_a_run_writes_a_record_and_feedback(tmp_path):
    fb = []
    c = _ctl(tmp_path, feedback_cb=lambda rid, p: fb.append((rid, p)))
    try:
        c.set_run_settings({"arm_mode": "timed", "arm_wait_s": 0, "run_duration": 60})
        c._spec_enabled = False
        c.submit({**RECIPE, "recipe_id": "r200"})
        assert c.start()
        assert _wait(lambda: c.state == "running", 5)
        c.estop()
        assert c.state == "estop"
        assert fb and fb[-1][0] == "r200" and fb[-1][1]["status"] == "estopped"
        assert c.history[-1]["status"] == "estopped"
        assert any(t == "reactor.run_abandoned" for t, _ in c.events)
    finally:
        c.shutdown()


# ── RC2: a blocked start cools down and stops autonomous mode ───────────────
def test_a_blocked_start_cools_and_turns_autonomous_off(tmp_path):
    c = _ctl(tmp_path)
    try:
        assert c.set_instruments(heater="separate")[0]
        c.submit({**RECIPE, "recipe_id": "r300"})
        ok, why = c.set_auto_run(True)
        assert not ok and "Test the heater" in why and c.auto_run is False
        c.auto_run = True                          # as if it was on before the check failed
        c.temp.set_temperature(240)
        with c._lock:
            c._begin_next()
        assert c.auto_run is False and c.temp.target == c.cooldown_c and c.current is None
    finally:
        c.shutdown()


# ── RC3: a swap never leaves the old heater hot; E-stop stays latched ───────
def test_changing_the_heater_cools_the_old_one_and_estop_stays(tmp_path, monkeypatch):
    c = _ctl(tmp_path)
    try:
        assert c.set_instruments(heater="separate")[0]
        old = c.temp.heater
        c.temp.set_temperature(240)
        c.estop()
        assert c.set_instruments(heater="none")[0]
        assert old.setpoint == c.cooldown_c, "the old heater was left hot"
        import src.reactor.controller as C
        real_pb = C.PumpBank
        monkeypatch.setattr(C, "PumpBank", lambda cfg, backend="mock": real_pb(cfg, backend="mock"))
        assert c.switch_backend("real")[0]
        assert c.state == "estop", "the E-stop latch survives a backend switch"
    finally:
        c.shutdown()
