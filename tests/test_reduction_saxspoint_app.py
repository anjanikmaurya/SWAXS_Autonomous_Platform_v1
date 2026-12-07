"""Reduction app, SAXSpoint 700 routes (thin shell over src/reduction/saxspoint)."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from saxspoint_fixture import write_h5z  # noqa: E402

FN = "20261029_Exp_Cu_BSNi3mm_SDD100mm_frames.h5z"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SWAXS_PROJECT", str(tmp_path / "proj"))
    monkeypatch.setenv("SWAXS_NO_WATCH", "1")
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    (tmp_path / "proj").mkdir()
    import reduction.app as ra
    yield ra.app.test_client(), ra, tmp_path
    ra._sp_watcher.stop()


def _data(tmp_path):
    p = write_h5z(tmp_path / "frames" / "S" / "S_000_SAXS_CuSource" / FN, dist_m=0.10)
    t = time.time() - 60
    os.utime(p, (t, t))
    return tmp_path / "frames"


def test_page_has_the_instrument_choice_and_the_saxspoint_panel(client):
    c, _, _ = client
    html = c.get("/").data
    assert b'data-inst="saxspoint"' in html and b'id="tab-sp-setup"' in html and b"spSetInstrument" in html


def test_instrument_choice_is_remembered(client):
    c, _, _ = client
    assert c.get("/api/instrument").get_json()["instrument"] == "bl15"
    c.post("/api/instrument", json={"instrument": "saxspoint"})
    assert c.get("/api/instrument").get_json()["instrument"] == "saxspoint"
    assert c.post("/api/instrument", json={"instrument": "x"}).status_code == 400


def test_settings_calibration_scan_test_run(client):
    c, ra, tmp = client
    data = _data(tmp)
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(data)
    s["masks"]["beamstop"] = False
    s["masks"]["shadow"] = "off"
    assert c.post("/api/saxspoint/settings", json=s).get_json()["ok"]
    assert (tmp / "proj" / "saxspoint.yml").is_file()
    sc = c.get("/api/saxspoint/scan").get_json()
    assert sc["missing_calibrations"] == [{"sdd_mm": 100, "source": "Cu"}]
    assert c.post("/api/saxspoint/calibration", json={"sdd_mm": 100, "source": "Cu"}).status_code == 400
    cal = c.post("/api/saxspoint/calibration", json={"sdd_mm": 100, "source": "Cu", "distance_m": 0.1}).get_json()
    assert cal["calibrations"][0]["distance_m"] == 0.1
    assert c.get("/api/saxspoint/scan").get_json()["missing_calibrations"] == []
    t = c.post("/api/saxspoint/test", json={}).get_json()
    assert t["ok"] and len(t["q"]) > 20 and not (tmp / "proj" / "1D").exists()     # a test writes nothing
    r = c.post("/api/saxspoint/run").get_json()
    assert r["ok"] and len(r["summary"]["reduced"]) == 1
    assert (tmp / "proj" / "1D" / "SAXS" / "Reduction" / "S_0001_SAXS.dat").is_file()
    assert any("S_0001_SAXS.dat" in x["msg"] for x in list(ra._log_buffer))         # in the live log


def test_only_one_watcher_at_a_time(client):
    c, ra, tmp = client
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(_data(tmp))
    c.post("/api/saxspoint/settings", json=s)
    assert c.post("/api/saxspoint/monitor/start", json={"interval": 60}).get_json()["ok"]
    assert c.get("/api/saxspoint/monitor/status").get_json()["monitoring"]
    bl = c.post("/api/monitor/start", json={"config": {"data_directory": str(tmp)}, "interval": 5}).get_json()
    assert not bl["ok"] and "SAXSpoint" in bl["error"]
    assert not c.post("/api/saxspoint/run").get_json()["ok"]
    c.post("/api/saxspoint/monitor/stop")
    assert not c.get("/api/saxspoint/monitor/status").get_json()["monitoring"]
