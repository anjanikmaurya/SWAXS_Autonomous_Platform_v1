"""The SAXSpoint 700, trigger only (src/beamline/saxspoint.py), against the
simulated SAXSdrive Command Interface. Everything on localhost; no instrument.

Each test names the manual page it checks (SAXSdrive Command Interface
Description, Rev. 04, in manuals/SAXSpoint700/vendor_docs/).
"""
from __future__ import annotations

import json
import socket
import time

import pytest

from src.beamline.saxspoint import (ALLOWED_SEND, JsonStream, SaxsdriveSim, SaxspointDriver,
                                    SaxspointError, SaxspointRefused, SaxspointTimeout, message)


@pytest.fixture
def sim(tmp_path):
    s = SaxsdriveSim(measure_s=0.2, data_dir=tmp_path / "saxsdrive")
    yield s
    s.close()


def _driver(sim, **over):
    cfg = {"saxspoint": {"host": "127.0.0.1", "port": sim.port, "connect_timeout_s": 1.0,
                         "expected_measure_s": 1.0, "measure_margin_s": 2.0, **over}}
    return SaxspointDriver(cfg)


def _wait(pred, t=3.0):
    t0 = time.time()
    while time.time() - t0 < t:
        if pred():
            return True
        time.sleep(0.02)
    return False


# ── the message format (p. 2) ────────────────────────────────────────────────
def test_message_is_the_manuals_json():
    m = json.loads(message("start", "Run4_r013"))
    assert m == {"NexusFilePostfix": "Run4_r013", "Value": "start", "ExceptionText": ""}


def test_stream_splits_back_to_back_messages_without_delimiters():
    js = JsonStream()
    a, b = message("pong", "x"), message("finished", "y{}")
    got = js.feed(a + b[:10]) + js.feed(b[10:])
    assert [g["Value"] for g in got] == ["pong", "finished"]
    assert got[1]["NexusFilePostfix"] == "y{}"


# ── connecting needs the operator (p. 3, 5, 7) ──────────────────────────────
def test_no_connection_until_the_operator_starts_the_experiment(sim):
    d = SaxspointDriver({"saxspoint": {"host": "127.0.0.1", "port": _free_port(),
                                       "connect_timeout_s": 0.5}})
    assert d.ping() is False
    with pytest.raises(SaxspointError, match="operator must start the Automatic Experiment"):
        d.collect(recipe_id="Run4_r001", role="sample")
    assert d.sent == []


def test_ping_pong(sim):
    sim.operator_start_experiment()
    d = _driver(sim)
    assert d.ping() is True
    assert d.sent == ["ping"] and sim.received[-1]["Value"] == "ping"


# ── a measurement (p. 2 to 3) ────────────────────────────────────────────────
def test_trigger_runs_the_measurement_and_names_the_file(sim, tmp_path):
    sim.operator_start_experiment()
    d = _driver(sim)
    d.collect(recipe_id="Run4_r013", role="sample")
    assert d.last_result["Value"] == "finished"
    assert d.last_result["NexusFilePostfix"] == "Run4_r013_sample"
    assert d.sent == ["start"]
    m = sim.measurements[-1]
    assert m["file"].endswith("_Run4_r013_sample.sim.json")
    assert sim.state == "waiting_trigger", "back in the Trigger sequence for the next one"
    d.collect(recipe_id="Run4_r013", role="background")     # same connection, next trigger
    assert d.last_result["NexusFilePostfix"] == "Run4_r013_bkg"


def test_failed_is_raised_and_the_experiment_ends(sim):
    sim.operator_start_experiment()
    sim.inject_failure("detector not ready")
    d = _driver(sim)
    with pytest.raises(SaxspointError, match="failed .*detector not ready"):
        d.collect(recipe_id="Run4_r002", role="sample")
    assert sim.state == "stopped"


def test_operator_stop_button_is_reported_as_canceled(sim):
    sim.measure_s = 1.0
    sim.operator_start_experiment()
    d = _driver(sim)
    import threading
    err = []
    t = threading.Thread(target=lambda: _catch(err, d.collect, recipe_id="Run4_r003", role="sample"))
    t.start()
    assert _wait(lambda: sim.state == "measuring")
    sim.operator_stop()
    t.join(3)
    assert err and "canceled" in str(err[0])


def test_our_own_timeout_fires_when_saxsdrive_goes_quiet(sim):
    sim.measure_s = 5.0
    sim.operator_start_experiment()
    d = _driver(sim, expected_measure_s=0.2, measure_margin_s=0.3)
    t0 = time.time()
    with pytest.raises(SaxspointTimeout):
        d.collect(recipe_id="Run4_r004", role="sample")
    assert time.time() - t0 < 2.0
    assert d.sent == ["start"], "a timeout never sends anything else on its own"


def test_trigger_during_a_measurement_runs_right_after(sim):
    """p. 3 note: a trigger received during the loop is not lost."""
    sim.measure_s = 0.4
    sim.operator_start_experiment()
    c = socket.create_connection(("127.0.0.1", sim.port))
    c.sendall(message("start", "a") + message("start", "b"))
    assert _wait(lambda: len(sim.measurements) == 2 and sim.measurements[1]["ended"], 3)
    assert [m["postfix"] for m in sim.measurements] == ["a", "b"]
    c.close()


def test_stop_finishes_the_measurement_then_closes_without_a_message(sim):
    """p. 2 and 7: after stop no status message can be received."""
    sim.measure_s = 0.3
    sim.operator_start_experiment()
    c = socket.create_connection(("127.0.0.1", sim.port))
    c.sendall(message("start", "a"))
    assert _wait(lambda: sim.state == "measuring")
    c.sendall(message("stop"))
    assert _wait(lambda: sim.state == "stopped", 3)
    assert sim.measurements[-1]["file"], "the running measurement completed"
    c.settimeout(1)
    assert c.recv(4096) == b"", "closed, with no finished message"
    c.close()


def test_trigger_timeout_does_not_stop_the_experiment(sim):
    """p. 7 known issue, reproduced: why the platform keeps its own timeout."""
    sim.trigger_timeout_s = 0.2
    sim.operator_start_experiment()
    assert _wait(lambda: sim.timeout_expired, 2)
    assert sim.state == "waiting_trigger"


# ── safety: only three values, never a temperature ──────────────────────────
def test_only_the_allow_list_can_be_sent(sim):
    sim.operator_start_experiment()
    d = _driver(sim)
    d._connect()
    for bad in ("move_detector", "set_temperature", "xray_off", "START", ""):
        with pytest.raises(SaxspointRefused):
            d._send(bad)
    assert d.sent == [] and ALLOWED_SEND == ("ping", "start", "stop")


def test_bad_postfix_is_refused_before_anything_is_sent(sim):
    sim.operator_start_experiment()
    d = _driver(sim)
    with pytest.raises(SaxspointRefused):
        d.collect(recipe_id="Run4 r005/../x", role="sample")
    assert d.sent == []


def test_set_temperature_is_refused_loudly(sim):
    d = _driver(sim)
    with pytest.raises(SaxspointRefused, match="separate heater"):
        d.set_temperature(240)


def test_close_never_sends_stop(sim):
    sim.operator_start_experiment()
    d = _driver(sim)
    assert d.ping()
    d.close()
    assert "stop" not in d.sent and sim.state == "waiting_trigger"


# ── helpers ──────────────────────────────────────────────────────────────────
def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _catch(box, fn, **kw):
    try:
        fn(**kw)
    except Exception as exc:          # noqa: BLE001
        box.append(exc)
