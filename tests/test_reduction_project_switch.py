"""Reduction: project switch stops the BL 1-5 monitor (O10); a blank output folder means the hub project's 1D
(stale config.yml); images rendered one at a time (N14)."""
from __future__ import annotations

import threading
import time
from pathlib import Path


def _app(monkeypatch, root):
    monkeypatch.setenv("SWAXS_PROJECT", str(root))
    monkeypatch.setenv("SWAXS_NO_WATCH", "1")
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    import reduction.app as ra
    return ra


def test_blank_output_goes_to_the_hub_project_and_outside_paths_are_said(tmp_path, monkeypatch):
    ra = _app(monkeypatch, tmp_path / "proj")
    said = []
    monkeypatch.setattr(ra, "_emit", lambda m, t="info": said.append(m))
    ra._outside_noted.clear()
    cfg = ra._with_project_output({"data_directory": str(tmp_path / "other_project" / "2D"), "output_directory": ""})
    assert cfg["output_directory"] == str(tmp_path / "proj" / "1D")           # not other_project/1D
    assert any("outside the hub project" in m for m in said)
    said.clear()
    ra._with_project_output({"data_directory": str(tmp_path / "other_project" / "2D"), "output_directory": ""})
    assert not said                                                         # said once
    inside = ra._with_project_output({"data_directory": str(tmp_path / "proj" / "2D"), "output_directory": ""})
    assert inside["output_directory"] == str(tmp_path / "proj" / "1D")
    assert ra._bl_project().resolve() == (tmp_path / "proj").resolve()


def test_switching_project_stops_the_bl15_monitor(tmp_path, monkeypatch):
    ra = _app(monkeypatch, tmp_path / "a")
    said = []
    monkeypatch.setattr(ra, "_emit", lambda m, t="info": said.append(m))
    stop = threading.Event()
    t = threading.Thread(target=stop.wait, daemon=True); t.start()
    monkeypatch.setattr(ra, "_monitor_thread", t)
    monkeypatch.setattr(ra, "_monitoring", True)
    ev = threading.Event()
    monkeypatch.setattr(ra, "_monitor_stop_event", ev)
    ra._monitor_project[0] = str(tmp_path / "a")
    c = ra.app.test_client()
    c.post("/api/set_project", json={"path": str(tmp_path / "a")})          # same project: keeps running
    assert ra._monitoring and not ev.is_set()
    c.post("/api/set_project", json={"path": str(tmp_path / "b")})          # another project: stopped
    assert not ra._monitoring and ev.is_set() and any("BL 1-5 monitor stopped" in m for m in said)
    stop.set()


def test_images_are_rendered_one_at_a_time():
    from src.plot_lock import locked
    active, peak = [0], [0]

    @locked
    def render():
        active[0] += 1
        peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        active[0] -= 1
    ts = [threading.Thread(target=render) for _ in range(4)]
    [x.start() for x in ts]; [x.join() for x in ts]
    assert peak[0] == 1
