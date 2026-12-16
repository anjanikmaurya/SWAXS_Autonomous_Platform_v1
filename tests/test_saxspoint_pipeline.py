"""SAXSpoint merge and pipeline: files, names, footer, manifest, waiting, rewrites."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from saxspoint_fixture import write_h5z  # noqa: E402

from src.reduction.saxspoint.geometry import CAL_FILE, Calibration, CalibrationTable  # noqa: E402
from src.reduction.saxspoint.integrate import Curve  # noqa: E402
from src.reduction.saxspoint.merge import MergeOptions, Part, combine, merge_sample  # noqa: E402
from src.reduction.saxspoint.pipeline import PipelineSettings, SaxspointPipeline  # noqa: E402
from src.reduction.saxspoint.correct import MaskOptions  # noqa: E402
from src.utils.read_dat_metadata import read_dat_data_metadata  # noqa: E402
from src.plot_reduction import keyword_and_index  # noqa: E402
from src.quality.core import detector_of  # noqa: E402


def _c(q0, q1, n, val=1.0, sig=0.1):
    q = np.linspace(q0, q1, n)
    return Curve(q, np.full(n, val), np.full(n, sig))


# ── merge ────────────────────────────────────────────────────────────────────
def test_split_at_7_and_finest_wins_in_overlaps():
    saxs = Part("SAXS", "Cu", _c(0.05, 5, 800, 1.0))
    waxs = Part("WAXS", "Cu", _c(0.15, 15, 400, 1.2))
    out = merge_sample([saxs, waxs], MergeOptions())
    s, _ = out["SAXS"]
    w, _ = out["WAXS"]
    assert s.q.max() < 7 and w.q.min() >= 7
    assert np.allclose(s.I[s.q <= 5 * 0.97], 1.0)          # the finer SAXS curve, not an average (its outer 3 % left to WAXS)
    assert np.allclose(s.I[s.q > 5 * 0.97 + 0.01], 1.2)    # WAXS beyond SAXS
    assert any("SAXS Cu → WAXS Cu" in f and "levels differ" in f for f in out["SAXS"][1]["flags"])    # 20 % mismatch reported at the join


def test_weighted_overlap_averages_and_never_rescales():
    a = Part("SAXS", "Cu", _c(0.05, 5, 500, 1.0, 0.1))
    b = Part("WAXS", "Cu", _c(0.15, 15, 500, 1.0, 0.1))
    c, info = combine([a, b], weights="iv", overlap="weighted")
    mid = (c.q > 1) & (c.q < 4)
    assert np.allclose(c.I[mid], 1.0) and np.all(c.sigma[mid] < 0.1)   # two measurements: smaller error
    assert info["overlaps"][0]["ratio"] == pytest.approx(1.0)


def test_mo_is_its_own_file_by_default():
    out = merge_sample([Part("WAXS", "Cu", _c(0.2, 15, 100)), Part("ExtremeWAXS", "Mo", _c(2, 90, 100))])
    assert set(out) == {"SAXS", "WAXS", "Mo_WAXS"}
    assert "Mo_WAXS" not in merge_sample([Part("WAXS", "Cu", _c(0.2, 15, 100)), Part("ExtremeWAXS", "Mo", _c(2, 90, 100))],
                                         MergeOptions(mo="merge"))


# ── pipeline ─────────────────────────────────────────────────────────────────
def _fn(sdd, tile=None, src="Cu"):
    t = f"_Pano{tile}" if tile else ""
    return f"20261029_Exp_{src}_BSNi3mm_SDD{sdd}mm{t}_frames.h5z"


def _project(tmp_path, cal=True):
    proj = tmp_path / "proj"
    (proj / "poni").mkdir(parents=True)
    if cal:
        CalibrationTable([Calibration(100, "Cu", distance_m=0.10), Calibration(30, "Cu", distance_m=0.03)]).save(
            proj / "poni" / CAL_FILE)
    return proj


def _old(p: Path, age=60):
    t = time.time() - age
    os.utime(p, (t, t))
    return p


def _settings(data, proj, **kw):
    return PipelineSettings(data_directory=str(data), project_root=str(proj),
                            masks=MaskOptions(beamstop=False, shadow="off"), **kw)


def test_writes_platform_files_that_downstream_apps_read(tmp_path, monkeypatch):
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_SAXS_CuSource" / _fn(100), dist_m=0.10, T=0.37))
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_WAXS_CuSource" / _fn(30), dist_m=0.03, T=0.37))
    proj = _project(tmp_path)
    s = SaxspointPipeline(_settings(data, proj)).run_once()
    assert len(s["reduced"]) == 2 and not s["refused"]
    saxs = proj / "1D" / "SAXS" / "Reduction" / "FAU_C1_0001_SAXS.dat"
    waxs = proj / "1D" / "WAXS" / "Reduction" / "FAU_C1_0001_WAXS.dat"
    assert saxs.is_file() and waxs.is_file()
    assert (proj / "1D" / "SAXS" / "Reduction" / "extra" / "FAU_C1_SAXS_Cu_0001_SAXS.dat").is_file()
    _, q, I, sig, md = read_dat_data_metadata(saxs)
    assert len(q) > 50 and md["i0"] > 0 and md["bstop"] / md["i0"] == pytest.approx(0.37) and md["source"] == 1
    assert keyword_and_index(saxs.name) == ("FAU_C1", 1)
    assert detector_of(saxs) == "saxs" and detector_of(waxs) == "waxs"
    man = json.loads((proj / "manifest.json").read_text())
    rec = man["files"][str(saxs.resolve())]
    assert rec["stage"] == "reduced" and rec["metadata"]["instrument"] == "saxspoint700"
    assert (proj / "1D" / "reports" / "FAU_C1_0001_reduction.json").is_file()
    assert SaxspointPipeline(_settings(data, proj)).run_once()["reduced"] == []      # nothing new: no work


def test_a_later_configuration_rewrites_and_keeps_the_old_file(tmp_path):
    data = tmp_path / "frames"
    _old(write_h5z(data / "S" / "S_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    proj = _project(tmp_path)
    SaxspointPipeline(_settings(data, proj)).run_once()
    out = proj / "1D" / "SAXS" / "Reduction" / "S_0001_SAXS.dat"
    first = out.read_text()
    _old(write_h5z(data / "S" / "S_000_WAXS_CuSource" / _fn(30), dist_m=0.03, seed=5))
    s = SaxspointPipeline(_settings(data, proj)).run_once()
    assert len(s["reduced"]) == 1
    assert out.read_text() != first
    assert list((out.parent / "superseded").glob("S_0001_SAXS_*.dat"))


def test_missing_calibration_is_refused_not_guessed(tmp_path):
    data = tmp_path / "frames"
    _old(write_h5z(data / "S" / "S_000_SAXS_CuSource" / _fn(1598), dist_m=1.6))
    proj = _project(tmp_path)
    s = SaxspointPipeline(_settings(data, proj)).run_once()
    assert s["reduced"] == [] and "no calibration for 1598 mm" in s["refused"][0]
    assert not (proj / "1D" / "SAXS" / "Reduction").exists() or not list((proj / "1D" / "SAXS" / "Reduction").glob("*.dat"))


def test_partial_panorama_waits_then_is_reduced_and_flagged(tmp_path):
    data = tmp_path / "frames"
    d = data / "S" / "S_000_SAXS_CuSource"
    for t in ("11", "12"):
        _old(write_h5z(d / _fn(100, t), dist_m=0.10), age=100)
    proj = _project(tmp_path)
    s = SaxspointPipeline(_settings(data, proj, wait_tiles_s=1800, tiles_expected=9)).run_once()
    assert s["reduced"] == [] and "waiting for tiles (2 of 9)" in s["waiting"][0]
    later = SaxspointPipeline(_settings(data, proj, wait_tiles_s=1800, tiles_expected=9), now=lambda: time.time() + 3600)
    s2 = later.run_once()
    assert len(s2["reduced"]) == 1
    hdr = (proj / "1D" / "SAXS" / "Reduction" / "extra" / "S_SAXS_Cu_0001_SAXS.dat").read_text()
    assert "Tiles: 2" in hdr


def test_file_still_being_written_is_not_read(tmp_path):
    data = tmp_path / "frames"
    write_h5z(data / "S" / "S_000_SAXS_CuSource" / _fn(100), dist_m=0.10)      # just now
    proj = _project(tmp_path)
    s = SaxspointPipeline(_settings(data, proj)).run_once()
    assert s["reduced"] == [] and "still being written" in s["waiting"][0]


def test_repeat_in_a_subfolder_gets_index_2_and_standards_are_skipped(tmp_path):
    data = tmp_path / "frames"
    _old(write_h5z(data / "B" / "B_0011_SAXS_CuSource" / _fn(100), dist_m=0.10))
    _old(write_h5z(data / "B" / "B_0011_SAXS_CuSource" / "2nd measurement" / _fn(100), dist_m=0.10, seed=4))
    _old(write_h5z(data / "Lab6" / "20261104_Lab6_Cu_BSNi3mm_SDD100mm_frames.h5z", dist_m=0.10))
    proj = _project(tmp_path)
    s = SaxspointPipeline(_settings(data, proj)).run_once()
    names = sorted(p.name for p in (proj / "1D" / "SAXS" / "Reduction").glob("*.dat"))
    assert names == ["B_0001_SAXS.dat", "B_0002_SAXS.dat"]
    assert s["skipped"]["standards"] == 1


def test_no_i0_or_t_is_refused(tmp_path):
    data = tmp_path / "frames"
    _old(write_h5z(data / "S" / "S_000_SAXS_CuSource" / _fn(100), dist_m=0.10, i0=float("nan")))
    s = SaxspointPipeline(_settings(data, _project(tmp_path))).run_once()
    assert "no I0 or T" in s["refused"][0]


def test_a_second_pass_reports_what_it_skipped_and_reprocess_redoes_it(tmp_path):
    data = tmp_path / "frames"
    _old(write_h5z(data / "S" / "S_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    proj = _project(tmp_path)
    s1 = SaxspointPipeline(_settings(data, proj)).run_once()
    assert s1["found"] == 1 and len(s1["reduced"]) == 1 and s1["data_directory_exists"]
    s2 = SaxspointPipeline(_settings(data, proj)).run_once()
    assert s2["reduced"] == [] and s2["unchanged"] == 1 and s2["older_settings"] == 0
    changed = _settings(data, proj)
    changed.integration.k_pixels_per_point = 3.0                    # a setting that changes the result
    s3 = SaxspointPipeline(changed).run_once()
    assert s3["reduced"] == [] and s3["older_settings"] == 1        # told, not silently redone
    s4 = SaxspointPipeline(changed).run_once(reprocess=True)
    assert len(s4["reduced"]) == 1
    assert list((proj / "1D" / "SAXS" / "Reduction" / "superseded").glob("S_0001_SAXS_*.dat"))
    assert SaxspointPipeline(changed).run_once()["older_settings"] == 0


def test_a_missing_data_directory_is_reported(tmp_path):
    s = SaxspointPipeline(_settings(tmp_path / "nowhere", _project(tmp_path))).run_once()
    assert s["found"] == 0 and not s["data_directory_exists"]


def test_a_moved_project_is_not_reduced_again(tmp_path):
    import shutil
    a = tmp_path / "A"
    data = a / "2D"
    _old(write_h5z(data / "S" / "S_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    (a / "poni").mkdir(parents=True)
    CalibrationTable([Calibration(100, "Cu", distance_m=0.10)]).save(a / "poni" / CAL_FILE)
    assert len(SaxspointPipeline(_settings(data, a)).run_once()["reduced"]) == 1
    b = tmp_path / "B"
    shutil.move(str(a), str(b))                                     # mtimes are kept by a move
    s = SaxspointPipeline(_settings(b / "2D", b)).run_once()
    assert s["reduced"] == [] and s["unchanged"] == 1


def test_old_absolute_records_are_converted(tmp_path):
    data = tmp_path / "proj" / "2D"
    _old(write_h5z(data / "S" / "S_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    proj = _project(tmp_path)
    pipe = SaxspointPipeline(_settings(data, proj))
    pipe.run_once()
    st = json.loads(pipe.state_path.read_text())                    # rewrite as an old Mac record
    k, v = next(iter(st["done"].items()))
    kk = json.loads(k); kk[-1] = "/Users/someone/Desktop/X/2D/" + kk[-1]
    v["signature"] = [["/Users/someone/Desktop/X/2D/" + a, b, c] for a, b, c in v["signature"]]
    st["done"] = {json.dumps(kk): v}
    pipe.state_path.write_text(json.dumps(st))
    s = SaxspointPipeline(_settings(data, proj)).run_once()
    assert s["reduced"] == [] and s["unchanged"] == 1


# ── graceful stop (December 2026) ────────────────────────────────────────────
def _three(tmp_path):
    data = tmp_path / "frames"
    for s in ("A", "B", "C"):
        _old(write_h5z(data / s / f"{s}_000_SAXS_CuSource" / _fn(100), dist_m=0.10, seed=ord(s)))
    return data, _project(tmp_path)


def test_a_stop_ends_the_pass_after_the_current_measurement_and_keeps_its_work(tmp_path):
    data, proj = _three(tmp_path)
    pipe = SaxspointPipeline(_settings(data, proj))
    asked = {"n": 0}

    def stop():                                                     # asked before each measurement
        asked["n"] += 1
        return asked["n"] > 1                                       # stop after the first one
    s = pipe.run_once(stop=stop)
    assert s["stopped"] and len(s["reduced"]) == 1 and s["to_do"] == 2
    assert len(s["written"]) >= 1                                   # the finished sample is merged too
    s2 = SaxspointPipeline(_settings(data, proj)).run_once()
    assert len(s2["reduced"]) == 2 and s2["unchanged"] == 1         # the rest, not the finished one again


def test_work_done_before_the_app_is_killed_is_not_redone_and_is_merged_later(tmp_path):
    data, proj = _three(tmp_path)
    pipe = SaxspointPipeline(_settings(data, proj))
    orig = pipe._merge_and_write
    pipe._merge_and_write = lambda *a: (_ for _ in ()).throw(KeyboardInterrupt())   # dies at the merge
    with pytest.raises(KeyboardInterrupt):
        pipe.run_once()
    st = SaxspointPipeline(_settings(data, proj)).state                # the saved state + its journal
    assert len(st["done"]) == 3 and len(st["to_merge"]) == 3          # recorded as it went
    s = SaxspointPipeline(_settings(data, proj)).run_once()
    assert s["reduced"] == [] and s["unchanged"] == 3 and len(s["written"]) == 3   # merged now, not reduced again
    assert json.loads(pipe.state_path.read_text())["to_merge"] == []


def test_t_spread_check_is_opt_in(tmp_path, monkeypatch):
    """The T spread over the beam core is checked only when a limit is set; with t_fail=stop a
    spread above it keeps the file from being written."""
    import src.reduction.saxspoint.preview as pv                          # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    monkeypatch.setattr(pv, "transmission_checks", lambda m, box_px=12: {"spread": 0.30, "spot_min": 0.30, "spot_max": 0.40})
    data = tmp_path / "frames"
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    proj = _project(tmp_path)
    assert len(SaxspointPipeline(_settings(data, proj)).run_once()["reduced"]) == 1      # off by default
    s = SaxspointPipeline(_settings(data, proj, t_spread_tol=0.05, t_fail="stop")).run_once(reprocess=True)
    assert not s["reduced"] and "beam core varies 30.0 %" in s["refused"][0]


def test_per_frame_exports_carry_the_frame_number(tmp_path, monkeypatch):
    from src.reduction.saxspoint.correct import FrameOptions                # noqa: PLC0415
    from src.reduction.saxspoint.export import ExportOptions                # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_SAXS_CuSource" / _fn(100), dist_m=0.10, n=3))
    proj = _project(tmp_path)
    SaxspointPipeline(_settings(data, proj, frames=FrameOptions(each_frame=True),
                                exports=ExportOptions(atsas=True, parts=("sample", "frame")))).run_once()
    names = sorted(p.name for p in (proj / "1D" / "exports" / "atsas").glob("*.dat"))
    assert names == ["FAU_C1.dat", "FAU_C1_f0001.dat", "FAU_C1_f0002.dat", "FAU_C1_f0003.dat"]


def test_merge_after_background_subtracts_each_configuration_first(tmp_path, monkeypatch):
    from src.reduction.saxspoint.merge import MergeOptions                 # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    for name, T in (("FAU_C1", 0.37), ("Blank_C4", 0.9)):
        _old(write_h5z(data / name / f"{name}_000_SAXS_CuSource" / _fn(100), dist_m=0.10, T=T))
        _old(write_h5z(data / name / f"{name}_000_WAXS_CuSource" / _fn(30), dist_m=0.03, T=T))
    proj = _project(tmp_path)
    s = SaxspointPipeline(_settings(data, proj, merge=MergeOptions(mode="msplit", when="after"))).run_once()
    sub = proj / "1D" / "SAXS" / "Subtracted" / "FAU_C1_0001_SAXS_sub.dat"
    red = proj / "1D" / "SAXS" / "Reduction" / "FAU_C1_0001_SAXS.dat"
    assert sub.is_file() and red.is_file()                                  # both: merged here and after background
    assert not (proj / "1D" / "SAXS" / "Subtracted" / "Blank_C4_0001_SAXS_sub.dat").exists()
    _, q, I, sg, _ = read_dat_data_metadata(sub)
    _, q0, I0, _, _ = read_dat_data_metadata(red)
    _, qb, Ib, _, _ = read_dat_data_metadata(proj / "1D" / "SAXS" / "Reduction" / "Blank_C4_0001_SAXS.dat")
    i = len(q) // 2
    assert I[i] == pytest.approx(np.interp(q[i], q0, I0) - np.interp(q[i], qb, Ib), rel=0.05, abs=1e-9)
    assert "Merged after background" in sub.read_text()
    assert any(str(sub) == w for w in s["written"])


def test_after_background_waits_for_the_blank_and_redoes_samples_when_it_arrives(tmp_path, monkeypatch):
    from src.reduction.saxspoint.merge import MergeOptions                 # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    proj = _project(tmp_path)
    st = lambda: _settings(data, proj, merge=MergeOptions(when="after"))   # noqa: E731
    SaxspointPipeline(st()).run_once()
    assert not (proj / "1D" / "SAXS" / "Subtracted").exists()             # no Blank yet: nothing subtracted
    _old(write_h5z(data / "Blank_C4" / "Blank_C4_000_SAXS_CuSource" / _fn(100), dist_m=0.10, T=0.9))
    SaxspointPipeline(st()).run_once()
    assert (proj / "1D" / "SAXS" / "Subtracted" / "FAU_C1_0001_SAXS_sub.dat").is_file()


def test_2d_images_are_written_to_the_reduction_2d_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    proj = _project(tmp_path)
    SaxspointPipeline(_settings(data, proj, images_2d_formats=("png", "pdf", "svg", "jpg", "tif"),
                                images_2d_data=("npz", "tif", "edf"))).run_once()
    d = proj / "1D" / "SAXS" / "Reduction" / "2D"
    names = sorted(p.name for p in d.iterdir())
    for k in ("detector", "qmap"):
        for ext in ("png", "pdf", "svg", "jpg", "tif"):
            assert f"FAU_C1_SAXS_Cu_0001_{k}.{ext}" in names
        for ext in ("npz", "tif", "edf"):
            assert f"FAU_C1_SAXS_Cu_0001_{k}_data.{ext}" in names
    z = np.load(d / "FAU_C1_SAXS_Cu_0001_qmap_data.npz")
    assert z["counts_per_pixel"].ndim == 2 and z["qx"].size == z["counts_per_pixel"].shape[1]
    assert np.nanmax(z["counts_per_pixel"]) > 0


def test_2d_images_can_be_switched_off(tmp_path, monkeypatch):
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    proj = _project(tmp_path)
    SaxspointPipeline(_settings(data, proj, images_2d=())).run_once()
    assert not (proj / "1D" / "SAXS" / "Reduction" / "2D").exists()


def test_t_is_taken_relative_to_the_blank_where_the_blank_reads_off_one(tmp_path, monkeypatch):
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_ExtremeWAXS_CuSource" / _fn(30), dist_m=0.03, T=0.40))
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_WAXS_CuSource" / _fn(100), dist_m=0.10, T=0.37))
    _old(write_h5z(data / "Blank_C4" / "Blank_C4_000_ExtremeWAXS_CuSource" / _fn(30), dist_m=0.03, T=1.026))
    _old(write_h5z(data / "Blank_C4" / "Blank_C4_000_WAXS_CuSource" / _fn(100), dist_m=0.10, T=1.002))
    proj = _project(tmp_path)
    p = SaxspointPipeline(_settings(data, proj, merge=MergeOptions(mode="separate")))
    p.run_once()
    T = {k: rec["meta"]["transmittance"] for recs in p.state["parts"].values() for k, rec in recs.items()}
    parts = p.state["parts"]
    fau = parts[json.dumps(["FAU_C1", 1])]
    assert fau["ExtremeWAXS_Cu"]["meta"]["transmittance"] == pytest.approx(0.40 / 1.026, rel=1e-4)   # corrected
    assert fau["WAXS_Cu"]["meta"]["transmittance"] == pytest.approx(0.37, rel=1e-4)                  # 1.002: within 0.5 %
    head = (proj / "1D" / "WAXS" / "Reduction" / "extra" / "FAU_C1_ExtremeWAXS_Cu_0001_WAXS.dat").read_text()
    assert "T relative to the Blank: 0.4000 / 1.0260" in head
    p2 = SaxspointPipeline(_settings(data, proj, t_blank="off", merge=MergeOptions(mode="separate")))
    assert p2._t_blank_for(type("M", (), {"config": "ExtremeWAXS", "source": "Cu"})(), p2._blank_transmissions(p2.measurements()[0])) is None
    assert T


def test_tiles_left_out_by_rule_or_for_one_measurement(tmp_path, monkeypatch):
    from src.reduction.saxspoint.tiles import tiles_out                    # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    d = data / "S" / "S_000_SAXS_CuSource"
    for t in ("11", "12", "10"):
        _old(write_h5z(d / _fn(100, t), dist_m=0.10), age=100)
    proj = _project(tmp_path)
    kw = dict(tiles_expected=3)

    def _settings(data, proj, **k):                                         # direct beam kept: the fixture tiles are tiny
        return PipelineSettings(data_directory=str(data), project_root=str(proj),
                                masks=MaskOptions(beamstop=False, shadow="off", direct_beam="keep"), **k)
    p = SaxspointPipeline(_settings(data, proj, **kw))
    assert len(p.run_once()["reduced"]) == 1
    hdr = proj / "1D" / "SAXS" / "Reduction" / "extra" / "S_SAXS_Cu_0001_SAXS.dat"
    assert "Tiles: 3" in hdr.read_text() and "Tiles left out" not in hdr.read_text()
    # one measurement: tile 12 out -> reduced again on the next pass, header says so, no "2 of 3 tiles" flag
    s = _settings(data, proj, tile_exclusions={"S 0001 SAXS Cu": {"tiles": ["12"], "reason": "test"}}, **kw)
    r = SaxspointPipeline(s).run_once()
    assert len(r["reduced"]) == 1
    h = hdr.read_text()
    assert "Tiles: 2" in h and "Tiles left out: 12 (this measurement: test)" in h and "of 3 tiles" not in h
    assert SaxspointPipeline(s).run_once()["reduced"] == []                  # unchanged: not redone
    # a rule for the configuration, and the centre tile can never be left out
    s2 = _settings(data, proj, tiles_excluded={"SAXS_Cu": ["10", "11"]}, **kw)
    assert tiles_out(s2, "S", 1, "SAXS", "Cu") == {"10": "rule for SAXS Cu"}
    s3 = _settings(data, proj, tiles_excluded={"SAXS_Cu_100mm": ["12"], "SAXS_Cu_478mm": ["10"]}, **kw)
    assert tiles_out(s3, "S", 1, "SAXS", "Cu", 100) == {"12": "rule for SAXS Cu 100 mm"}   # per distance
    assert len(SaxspointPipeline(s2).run_once()["reduced"]) == 1
    assert "Tiles left out: 10 (rule for SAXS Cu 100 mm)" in hdr.read_text()


def test_tiles_per_panorama_are_found_from_the_data(tmp_path, monkeypatch):
    """No fixed 3 x 3: a 2-tile panorama is complete when every measurement of its kind has 2 tiles,
    and one that is still arriving (newest tile younger than tile_gap_s) waits."""
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    for smp in ("A", "B"):
        for t in ("11", "12"):
            _old(write_h5z(data / smp / f"{smp}_000_SAXS_CuSource" / _fn(100, t), dist_m=0.10), age=1000)
    proj = _project(tmp_path)
    p = SaxspointPipeline(_settings(data, proj))
    ms, _ = p.measurements()
    assert {p.expected_tiles(m) for m in ms} == {2}
    assert len(p.run_once()["reduced"]) == 2 and not any("of 2 tiles" in str(x) for x in p.state["done"].values())
    _old(write_h5z(data / "C" / "C_000_SAXS_CuSource" / _fn(100, "11"), dist_m=0.10), age=30)   # still arriving
    s = SaxspointPipeline(_settings(data, proj)).run_once()
    assert s["reduced"] == [] and "more may come" in s["waiting"][0]
    by = SaxspointPipeline(_settings(data, proj, tiles_expected_by_config={"SAXS_Cu": 4}))
    ms, _ = by.measurements()
    assert {by.expected_tiles(m) for m in ms} == {4}



def test_one_bad_measurement_does_not_stop_the_pass_and_is_retried_three_times(tmp_path, monkeypatch):
    import src.reduction.saxspoint.pipeline as P                         # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    _old(write_h5z(data / "A" / "A_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    _old(write_h5z(data / "B" / "B_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    proj = _project(tmp_path)
    real = P.reduce_measurement

    def flaky(tiles, *a, **k):
        if "/A/" in str(tiles[0].path):
            raise ValueError("broken file")
        return real(tiles, *a, **k)
    monkeypatch.setattr(P, "reduce_measurement", flaky)
    for n in (1, 2, 3):
        s = SaxspointPipeline(_settings(data, proj)).run_once()
        assert any("broken file" in r for r in s["refused"])                # A fails, the pass goes on
    assert (proj / "1D" / "SAXS" / "Reduction" / "B_0001_SAXS.dat").is_file()
    s = SaxspointPipeline(_settings(data, proj)).run_once()
    assert any("failed 3 times" in r for r in s["refused"])                 # then left alone until it changes
    assert s.get("memory_mb") is None or s["memory_mb"] > 0


def test_cake_image_is_counts_against_q_and_chi(tmp_path, monkeypatch):
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    _old(write_h5z(data / "FAU_C1" / "FAU_C1_000_SAXS_CuSource" / _fn(100), dist_m=0.10))
    proj = _project(tmp_path)
    SaxspointPipeline(_settings(data, proj, images_2d=("cake",), images_2d_data=("npz",))).run_once()
    d = proj / "1D" / "SAXS" / "Reduction" / "2D"
    assert (d / "FAU_C1_SAXS_Cu_0001_cake.png").is_file() and not (d / "FAU_C1_SAXS_Cu_0001_qmap.png").exists()
    z = np.load(d / "FAU_C1_SAXS_Cu_0001_cake_data.npz")
    c = z["counts_per_pixel"]
    assert c.shape == (180, 400) and z["chi"].min() < -170 and z["chi"].max() > 170 and np.nanmax(c) > 0


def test_data_files_carry_the_full_report_and_each_setting_on_its_own(tmp_path, monkeypatch):
    """Every data file has the eight numbered report sections; after background each setting is also written
    on its own (Subtracted/extra/), and the merged file has a 4th column with the setting of each point."""
    from src.reduction.saxspoint.merge import MergeOptions                 # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    for name, T in (("FAU_C1", 0.37), ("Blank_C4", 0.9)):
        _old(write_h5z(data / name / f"{name}_000_SAXS_CuSource" / _fn(100), dist_m=0.10, T=T))
        _old(write_h5z(data / name / f"{name}_000_WAXS_CuSource" / _fn(30), dist_m=0.03, T=T))
    proj = _project(tmp_path)
    SaxspointPipeline(_settings(data, proj, merge=MergeOptions(mode="single", when="after"))).run_once()
    root = proj / "1D"
    merged = root / "SAXS" / "Subtracted" / "FAU_C1_0001_SAXS_sub.dat"
    own = sorted((root).glob("*/Subtracted/extra/FAU_C1_*_Cu_0001_*_sub.dat"))
    red = sorted((root).glob("*/Reduction/extra/FAU_C1_*_Cu_0001_*.dat"))
    assert merged.is_file() and len(own) == 2 and len(red) >= 2
    for f in [merged, *own, *red]:
        t = f.read_text()
        for k in range(1, 9):
            assert f"# [{k}] " in t, (f.name, k)
        assert "Polarisation" in t and "Self-absorption" in t and "q in nm^-1" in t
    t = merged.read_text()
    assert "column 4: setting each point comes from: 1 = SAXS Cu, 2 = WAXS Cu" in t
    a = np.loadtxt(merged, comments="#", ndmin=2)
    assert a.shape[1] == 4 and set(np.unique(a[:, 3]).astype(int)) == {1, 2}
    assert np.all(np.diff(a[:, 3]) >= 0)                                   # SAXS first, then WAXS
    _, q, I, sg, _ = read_dat_data_metadata(merged)                       # downstream readers ignore column 4
    assert len(q) == a.shape[0]
    o = own[0].read_text()
    assert "Blank subtraction: on" in o and "in the merged file this setting is used from q" in o
    assert "energy threshold" in o and "pressure: not recorded in the raw file" in o


def test_the_log_says_which_step_and_which_file(tmp_path, monkeypatch):
    """Readable log: a header per step, a line naming the file being reduced, one ✓ line per result, warnings
    on their own indented lines, and the time and warning count in the summary."""
    from src.reduction.saxspoint.merge import MergeOptions                 # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    for name, T in (("FAU_C1", 0.37), ("Blank_C4", 0.9)):
        _old(write_h5z(data / name / f"{name}_000_SAXS_CuSource" / _fn(100), dist_m=0.10, T=T))
    proj = _project(tmp_path)
    lines = []
    s = SaxspointPipeline(_settings(data, proj, merge=MergeOptions(when="after")),
                          log=lambda m, t="info": lines.append((t, m))).run_once()
    text = [m for _, m in lines]
    assert any(m.startswith("── Step 1 of 3") for m in text) and any(m.startswith("── Step 3 of 3") for m in text)
    assert any(m.startswith("… 1/") and ".h5z" in m for m in text)              # which file is being reduced
    assert any(m.startswith("✓ FAU_C1 · SAXS Cu") and " points · " in m for m in text)
    assert any(m.startswith("✓ FAU_C1 → ") and "Subtracted" in m for m in text)
    assert all(not m.startswith("→ ") for m in text)
    assert "seconds" in s and "warnings" in s
