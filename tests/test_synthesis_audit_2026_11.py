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


# ── RA5: an anonymous signal never ends a campaign run ──────────────────────
def test_a_signal_without_recipe_id_does_not_end_a_campaign_run(tmp_path):
    c = _ctl(tmp_path)
    try:
        c._spec_enabled = False
        c.set_run_settings({"arm_mode": "timed", "arm_wait_s": 0, "run_duration": 60})
        c.submit({**RECIPE, "recipe_id": "r100"}, source="folder:r100.txt")
        assert c.start() and _wait(lambda: c.state == "running", 5)
        c.signal_measurement_complete("glassy_carbon_Average.dat", recipe_id="")
        time.sleep(0.4)
        assert c.state == "running"
        c.signal_measurement_complete("r100_sample_Average.dat", recipe_id="r100")
        assert _wait(lambda: c.state != "running", 5)
    finally:
        c.shutdown()


# ── RA6: the lead is a finite number ≥ 0 ────────────────────────────────────
@pytest.mark.parametrize("v", ["nan", "inf", "-1", "abc"])
def test_bad_trigger_lead_is_refused(tmp_path, v):
    c = _ctl(tmp_path)
    try:
        before = c._spec_lead
        ok, _ = c.set_spec_settings({"spec_lead_s": v})
        assert not ok and c._spec_lead == before
    finally:
        c.shutdown()


# ── RA7 / RA8 / RA9 / RA10: the app layer ───────────────────────────────────
def test_app_layer_project_switch_shutdown_run_settings_bodies(tmp_path, monkeypatch):
    a, b = tmp_path / "A", tmp_path / "B"
    a.mkdir(); b.mkdir()
    m = _app(a, monkeypatch, "app")
    try:
        cl = m.app.test_client()
        # RA10: a body that is not an object is a 400, not a 500
        for path in ("/api/set_project", "/api/auto_run", "/api/pumps", "/api/tare", "/api/run_settings"):
            assert cl.post(path, data="null", content_type="application/json").status_code == 400, path
        # RA9: refused run settings are reported and not saved
        r = cl.post("/api/run_settings", json={"run_duration": -5, "flush_rate": "abc", "arm_wait_s": 3})
        assert r.status_code == 400 and set(r.get_json()["refused"]) == {"run_duration", "flush_rate"}
        # RA7: the new project starts from the config defaults, not A's limits
        pump = next(iter(m._ctrl.pump_limits()))
        cl.post("/api/pumps", json={"limits": {pump: {"sensor_min": 1, "max_flow": 33}}})
        assert cl.post("/api/set_project", json={"path": str(b)}).status_code == 200
        assert m._ctrl.pump_limits()[pump]["max_flow"] != 33
        # RA8: after shutdown nothing can start
        assert cl.post("/api/shutdown").status_code in (200, 403)
        m._shutdown_done.set()
        assert cl.post("/api/start").status_code == 503
    finally:
        m._ctrl.shutdown()


# ── RC4: an unchanged setpoint is not sent again ────────────────────────────
def test_an_unchanged_setpoint_is_not_sent_again(tmp_path):
    c = _ctl(tmp_path)
    try:
        assert c.set_instruments(heater="separate")[0]
        c.temp.set_temperature(240)
        c.temp.set_temperature(240)
        assert c.temp.heater.commands == [240.0]
    finally:
        c.shutdown()


# ── RC5: a hot reactor during an E-stop is reported ─────────────────────────
def test_temperature_is_watched_during_an_estop(tmp_path):
    c = _ctl(tmp_path)
    try:
        c.estop()
        c.temp.current = c.T_max + 10
        with c._lock:
            c._safety_check()
        assert any(t == "reactor.safety" and d.get("check") == "temperature during E-stop"
                   for t, d in c.events)
        assert c.state == "estop"
    finally:
        c.shutdown()


# ── RC6: a ping during a settings change does not mark the new link ok ──────
def test_a_shot_before_the_fault_does_not_clear_it(tmp_path):
    c = _ctl(tmp_path)
    try:
        assert c.set_instruments("saxspoint", "none")[0]
        assert c.saxspoint_ping()[0]
        c._sp_fault, c._sp_fault_at = "stop was sent", time.time() + 100   # raised "after" any shot
        c._fire_spec_collection("Run1_r001", "sample", c.backend, c.beamline)
        assert c._sp_fault == "stop was sent"
    finally:
        c.shutdown()


# ── RX4: a SPEC wait that times out is a failure ────────────────────────────
def test_a_spec_wait_timeout_fails_the_collection(tmp_path):
    from src.beamline.driver import SpecBeamline
    pytest.importorskip("requests")
    bl = SpecBeamline({"macro_file": "", "collect_mode": "named", "newfile_cmd": "newfile {path}",
                       "collect_cmd": "ct {exposure}"})
    sent = []
    bl._cmd = lambda c: sent.append(c)
    bl._sis = lambda *a, **k: None
    bl._do_take_control = lambda: None
    bl._do_is_busy = lambda: True
    bl._wait = lambda timeout=600.0: False
    with pytest.raises(RuntimeError, match="still busy"):
        bl._do_collect(path="/d/x", exposure=1, frames=1)


# ── RX6: ping never waits for a measurement ─────────────────────────────────
def test_ping_does_not_block_while_a_measurement_holds_the_link(tmp_path):
    import threading
    sim = SaxsdriveSim(measure_s=2.0)
    sim.operator_start_experiment()
    try:
        d = SaxspointDriver({"saxspoint": {"host": "127.0.0.1", "port": sim.port,
                                           "expected_measure_s": 3, "measure_margin_s": 3}})
        t = threading.Thread(target=lambda: d.collect(postfix="P_sample"))
        t.start()
        time.sleep(0.4)
        t0 = time.time()
        assert d.ping(busy_ok=True) is None and time.time() - t0 < 1.0
        t.join(6)
        d.close()
    finally:
        sim.close()


# ── RU2 / RU5 (server side) ─────────────────────────────────────────────────
def test_saving_blank_saxspoint_fields_keeps_the_saved_ones_and_sim_never_leaks(tmp_path):
    c = _ctl(tmp_path)
    try:
        assert c.set_instruments("saxspoint", "none")[0]
        assert c.set_instruments(saxspoint={"host": "192.168.100.1", "transfer": {
            "mode": "sftp", "source_dir": "/D:/SAXSdrive/Data", "host": "spc", "username": "u"}})[0]
        assert c.set_instruments(saxspoint={"transfer": {"source_dir": "", "host": "", "username": ""}})[0]
        tr = c.cfg["saxspoint"]["transfer"]
        assert (tr["source_dir"], tr["host"], tr["username"]) == ("/D:/SAXSdrive/Data", "spc", "u")
        shown = c.instrument_status()["saxspoint"]["settings"]
        assert shown["host"] == "192.168.100.1", "the page must show the real address, not the simulator's"
        assert shown["source_dir"] == "/D:/SAXSdrive/Data"
    finally:
        c.shutdown()


def test_no_heater_with_temperature_arming_is_flagged(tmp_path):
    c = _ctl(tmp_path)
    try:
        assert c.set_instruments(heater="none")[0]
        c.set_run_settings({"arm_mode": "temperature"})
        assert any("fixed wait" in w for w in c.readiness())
        c.set_run_settings({"arm_mode": "timed"})
        assert not any("fixed wait" in w for w in c.readiness())
    finally:
        c.shutdown()
