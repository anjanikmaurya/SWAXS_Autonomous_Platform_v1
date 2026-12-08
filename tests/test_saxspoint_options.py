"""SAXSpoint options from mockup v23 that the backend implements (one test each)."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from saxspoint_fixture import write_h5z  # noqa: E402

from src.reduction.saxspoint import read_measurement  # noqa: E402
from src.reduction.saxspoint.correct import FrameOptions, MaskOptions, combine_frames, parse_frames  # noqa: E402
from src.reduction.saxspoint.geometry import CAL_FILE, Calibration, CalibrationTable  # noqa: E402
from src.reduction.saxspoint.integrate import Curve, IntegrationOptions, reduce_measurement  # noqa: E402
from src.reduction.saxspoint.merge import MergeOptions, Part, merge_sample  # noqa: E402
from src.reduction.saxspoint.pipeline import PipelineSettings, SaxspointPipeline  # noqa: E402
from src.reduction.saxspoint.rebin import rebin_log, rebin_n  # noqa: E402
from src.reduction.saxspoint.settings import load_settings, save_settings, settings_from_dict  # noqa: E402

NO = MaskOptions(beamstop=False, shadow="off")
FN = "20261029_Exp_Cu_BSNi3mm_SDD100mm_frames.h5z"
CAL = Calibration(100, "Cu", distance_m=0.10)


def _m(tmp_path, **kw):
    return read_measurement(write_h5z(tmp_path / FN, beam_rc=(60.0, 50.0), **kw))


def test_rebin_averages_and_lowers_sigma():
    q = np.linspace(0.1, 1, 30); I = np.ones(30); s = np.full(30, 0.3)
    q2, I2, s2 = rebin_n(q, I, s, 3)
    assert len(q2) == 10 and np.allclose(I2, 1) and np.allclose(s2, 0.3 / np.sqrt(3))
    ql, Il, sl = rebin_log(np.logspace(-1, 1, 2000), np.ones(2000), np.full(2000, 1.0), points=50)
    assert 45 <= len(ql) <= 50 and np.all(np.diff(np.log10(ql)) > 0) and np.allclose(Il, 1)


def test_selected_frames_and_parse():
    assert parse_frames("1-3, 5") == [0, 1, 2, 4]
    f = np.stack([np.full((120, 100), v, np.int32) for v in (10, 20, 30, 40)])
    m = read_measurement(write_h5z(Path(os.environ.get("TMPDIR", "/tmp")) / f"sel_{time.time_ns()}" / FN,
                                   frames=f, bad_pixel=None))
    c = combine_frames(m, FrameOptions(mode="frames", frames_text="2-3", reject_outliers=False))
    assert c.used == [1, 2] and np.allclose(c.image, 25)


def test_normalisation_terms_can_be_switched_off(tmp_path):
    m = _m(tmp_path, i0=2.0e7, T=0.5)
    full = reduce_measurement([m], CAL, masks=NO, opts=IntegrationOptions(detector_efficiency=False, self_absorption=False))
    no_t = reduce_measurement([m], CAL, masks=NO, opts=IntegrationOptions(detector_efficiency=False, self_absorption=False,
                                                                          divide_transmission=False))
    assert np.median(no_t.I / np.interp(no_t.q, full.q, full.I)) == pytest.approx(0.5, rel=1e-3)
    assert "T" not in no_t.meta["corrections"]


def test_bin_width_and_unit(tmp_path):
    m = _m(tmp_path)
    a = reduce_measurement([m], CAL, masks=NO, opts=IntegrationOptions(npt_mode="width", bin_width=4, bin_width_unit="px"))
    b = reduce_measurement([m], CAL, masks=NO, opts=IntegrationOptions(npt_mode="width", bin_width=1, bin_width_unit="px"))
    assert a.meta["npt"] < b.meta["npt"]
    t = reduce_measurement([m], CAL, masks=NO, opts=IntegrationOptions(unit="2th_deg"))
    assert t.meta["unit"] == "2th_deg" and t.q.max() > 2                         # degrees, not nm^-1


def test_sectors_azimuthal_and_cake(tmp_path):
    c = reduce_measurement([_m(tmp_path)], CAL, masks=NO,
                           opts=IntegrationOptions(sectors=True, azimuthal=True, cake=True, cake_bins=(100, 72)))
    assert {"sector0", "sector90", "azimuthal", "cake"} <= set(c.extra)
    x, I, s = c.extra["sector0"]
    assert len(x) > 10 and np.all(np.isfinite(I))
    assert c.extra["cake"][3].shape == (72, 100)


def test_manual_beam_centre(tmp_path):
    m = _m(tmp_path)
    good = reduce_measurement([m], CAL, masks=NO, opts=IntegrationOptions(centre="manual", manual_centre_rc=(60.0, 50.0)))
    bad = reduce_measurement([m], CAL, masks=NO, opts=IntegrationOptions(centre="manual", manual_centre_rc=(60.0, 40.0)))
    pk = lambda c: c.q[c.q > 0.3][np.argmax(c.I[c.q > 0.3])]
    assert pk(good) == pytest.approx(1.076, rel=0.02) and good.meta["geometry"]["centre_from"] == "manual"
    assert np.max(good.I[good.q > 0.3]) > np.max(bad.I[bad.q > 0.3])                 # off-centre smears the ring


def test_direct_beam_drop_and_threshold_off(tmp_path):
    a = read_measurement(write_h5z(tmp_path / "a" / FN, beam_rc=(60.0, 50.0)))
    b = read_measurement(write_h5z(tmp_path / "b" / FN, beam_rc=(60.0, 101.0), seed=3))   # beam just off its edge
    keep = reduce_measurement([a, b], CAL, masks=MaskOptions(beamstop=False, shadow="off", direct_beam="mask"))
    drop = reduce_measurement([a, b], CAL, masks=MaskOptions(beamstop=False, shadow="off", direct_beam="drop"))
    assert keep.meta["mask"]["direct_beam_masked_tiles"] == [1] and drop.meta["mask"]["masked_fraction"][1] == 1.0


def test_interpolated_calibration():
    t = CalibrationTable([Calibration(478, "Cu", offset_m=0.010), Calibration(59, "Cu", offset_m=0.012)])
    assert t.interpolate(268, "Cu").offset_m == pytest.approx(0.011, abs=1e-4)
    assert t.interpolate(1598, "Cu").offset_m == pytest.approx(0.010)                 # beyond: nearest
    assert t.interpolate(59, "Mo") is None


def test_merge_modes_ranges_source_sdd():
    mk = lambda q0, q1, cfg, src, sdd: Part(cfg, src, Curve(np.linspace(q0, q1, 200), np.ones(200), np.full(200, .1)),
                                            {"sdd_stored_mm": sdd})
    parts = [mk(0.05, 5, "SAXS", "Cu", 1598), mk(0.15, 15, "WAXS", "Cu", 478), mk(2, 90, "ExtremeWAXS", "Mo", 59)]
    r = merge_sample(parts, MergeOptions(mode="ranges", q_bounds=(2, 7)))
    assert {"q0_SAXS", "q1_SAXS", "q2_WAXS", "Mo_WAXS"} == set(r)
    assert set(merge_sample(parts, MergeOptions(mode="source"))) == {"Cu", "Mo"}
    assert set(merge_sample(parts, MergeOptions(mode="sdd"))) == {"1598mm", "478mm", "59mm"}


def _pipe(tmp_path, **kw):
    data = tmp_path / "frames"
    p = write_h5z(data / "S" / "S_000_SAXS_CuSource" / FN, dist_m=0.10, **{k: v for k, v in kw.items() if k in ("i0", "T")})
    t = time.time() - 60
    os.utime(p, (t, t))
    proj = tmp_path / "proj"
    (proj / "poni").mkdir(parents=True)
    CalibrationTable([CAL]).save(proj / "poni" / CAL_FILE)
    rest = {k: v for k, v in kw.items() if k not in ("i0", "T")}
    rest.setdefault("masks", NO)
    s = PipelineSettings(data_directory=str(data), project_root=str(proj), **rest)
    return SaxspointPipeline(s), proj


def test_typed_i0_and_T_when_the_file_has_none(tmp_path):
    pipe, proj = _pipe(tmp_path, i0=float("nan"), missing="manual", manual_i0=5e7, manual_T=0.5)
    s = pipe.run_once()
    assert len(s["reduced"]) == 1


def test_transmission_failure_can_stop_the_file(tmp_path):
    pipe, proj = _pipe(tmp_path, T=1.05, t_fail="stop")
    s = pipe.run_once()
    assert s["reduced"] == [] and "T = 1.0500" in s["refused"][0]
    assert not (proj / "1D" / "SAXS" / "Reduction" / "S_0001_SAXS.dat").exists()


def test_fit_copy_and_extra_types_are_written(tmp_path):
    pipe, proj = _pipe(tmp_path, integration=IntegrationOptions(sectors=True, cake=True, cake_bins=(80, 36)))
    pipe.run_once()
    ex = proj / "1D" / "SAXS" / "Reduction" / "extra"
    names = sorted(p.name for p in ex.iterdir())
    assert "S_0001_SAXS_log.dat" in names
    assert any(n.endswith("_sector0.dat") for n in names) and any(n.endswith("_cake.txt") for n in names)


def test_mask_file_per_distance(tmp_path):
    pipe, proj = _pipe(tmp_path, masks=MaskOptions(beamstop=False, shadow="off", source="file", files={"100": "m100.npy"}))
    mk = np.zeros((120, 100), bool); mk[:, :50] = True
    np.save(proj / "poni" / "m100.npy", mk)
    pipe.run_once()
    rec = pipe.state["parts"]['["S", 1]']["SAXS_Cu"]["meta"]["mask"]
    assert rec["user_mask"] and rec["masked_fraction"][0] >= 0.5


def test_absolute_units_are_carried_not_applied(tmp_path):
    pipe, proj = _pipe(tmp_path, normalise_to="volume", thickness_by_name={"S": 1.5})
    pipe.run_once()
    assert pipe._sample_units("S") == {"normalise_to": "volume", "thickness_mm": 1.5, "composition": "",
                                       "applied": False, "note": "to be applied after background subtraction"}


def test_settings_roundtrip_with_every_new_field(tmp_path):
    d = {"data_directory": "/x", "geometry_source": "offset", "interpolate": True, "t_fail": "stop",
         "integration": {"sectors": True, "sector_centres_deg": [0, 45], "cake_bins": [10, 20], "unit": "q_A^-1",
                         "manual_centre_rc": [5, 6]},
         "merge": {"mode": "ranges", "q_bounds": [1, 2]}, "masks": {"source": "file", "files": {"59": "a.edf"}}}
    s = settings_from_dict(d, str(tmp_path))
    save_settings(s)
    s2 = load_settings(str(tmp_path))
    assert s2.integration.sector_centres_deg == (0, 45) and s2.merge.q_bounds == (1, 2)
    assert s2.masks.files == {"59": "a.edf"} and s2.geometry_source == "offset" and s2.t_fail == "stop"
