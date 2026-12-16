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


def test_absolute_units_are_not_applied_before_background(tmp_path):
    """Step 8 scales only the subtracted curves; the Reduction files stay relative (step 8 tests:
    test_saxspoint_absolute.py)."""
    pipe, proj = _pipe(tmp_path, normalise_to="volume", thickness_by_name={"S": 1.5})
    pipe.run_once()
    assert pipe._sample_units("S") == {"normalise_to": "volume", "applied": False, "per_configuration": {},
                                       "units": "partial absolute"}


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


# ── batch 2: per-pixel path ──────────────────────────────────────────────────
def test_median_and_clipped_mean_reject_a_hot_spot(tmp_path):
    rng = np.random.default_rng(5)
    f = rng.poisson(100, size=(2, 120, 100)).astype(np.int32)
    f[:, 80, 60] = 100000                                             # one hot pixel
    m = read_measurement(write_h5z(tmp_path / FN, frames=f, beam_rc=(60.0, 50.0), bad_pixel=None))
    o = dict(detector_efficiency=False, self_absorption=False, polarization_factor=None)
    mean = reduce_measurement([m], CAL, masks=MaskOptions(beamstop=False, shadow="off", threshold_on=False), opts=IntegrationOptions(**o))
    med = reduce_measurement([m], CAL, masks=MaskOptions(beamstop=False, shadow="off", threshold_on=False), opts=IntegrationOptions(statistic="median", **o))
    clip = reduce_measurement([m], CAL, masks=MaskOptions(beamstop=False, shadow="off", threshold_on=False), opts=IntegrationOptions(statistic="clip", **o))
    spread = lambda c: np.nanmax(c.I) / np.nanmedian(c.I)
    assert spread(mean) > 5 and spread(med) < 1.5 and spread(clip) < 1.5


def test_direct_log_bins(tmp_path):
    c = reduce_measurement([_m(tmp_path)], CAL, masks=NO, opts=IntegrationOptions(npt_mode="log", log_points=60))
    d = np.diff(np.log10(c.q))
    assert 30 < len(c.q) <= 60 and np.all(d > 0) and np.std(d[5:-5]) / np.mean(d[5:-5]) < 0.5


def test_qmap_cuts_gisaxs_and_coarse_cake(tmp_path):
    c = reduce_measurement([_m(tmp_path)], CAL, masks=NO,
                           opts=IntegrationOptions(qmap=True, qmap_bins=(40, 40), cuts=True, gisaxs=True, alpha_i_deg=0.2,
                                                   cake=True, cake_bins=(50, 36), coarse_2d=2))
    assert c.extra["qmap"][3].shape == (40, 40)
    assert {"cut_h", "cut_v", "gi_qz", "cake"} <= set(c.extra)
    x, I, s = c.extra["cut_h"]
    assert x.min() < 0 < x.max()                                      # signed q through the beam


def test_spread_within_each_ring_error_model(tmp_path):
    c = reduce_measurement([_m(tmp_path)], CAL, masks=NO, frames=FrameOptions(error="azim"))
    assert c.meta["error_model"] == "azimuthal" and np.all(np.isfinite(c.sigma))


def test_resampled_copy_is_marked_and_kept_apart(tmp_path):
    pipe, proj = _pipe(tmp_path, integration=IntegrationOptions(rebin="res", resample_points=100))
    pipe.run_once()
    f = proj / "1D" / "SAXS" / "Reduction" / "extra" / "S_SAXS_Cu_0001_SAXS_resampled.dat"
    assert f.is_file() and "never for fitting" in f.read_text()


# ── batch 3: frames and panorama ─────────────────────────────────────────────
def test_median_over_groups_of_n_frames(tmp_path):
    f = np.stack([np.full((120, 100), v, np.int32) for v in (10, 10, 1000, 20, 20, 20)])
    m = read_measurement(write_h5z(tmp_path / FN, frames=f, bad_pixel=None))
    c = combine_frames(m, FrameOptions(mode="median", median_n=3, reject_outliers=False))
    assert np.allclose(c.image, 15)                     # medians 10 and 20 of the two groups, then their mean


def test_each_frame_and_each_file_outputs(tmp_path):
    from src.reduction.saxspoint.correct import FrameOptions as FO
    data = tmp_path / "frames" / "S" / "S_000_SAXS_CuSource"
    for t, rc in (("11", (60.0, 50.0)), ("12", (60.0, 140.0))):
        p = write_h5z(data / FN.replace("_frames", f"_Pano{t}_frames"), beam_rc=rc, dist_m=0.10, n=3, seed=int(t))
        os.utime(p, (time.time() - 60, time.time() - 60))
    proj = tmp_path / "proj"; (proj / "poni").mkdir(parents=True)
    CalibrationTable([CAL]).save(proj / "poni" / CAL_FILE)
    import dataclasses  # noqa: PLC0415
    s = PipelineSettings(data_directory=str(tmp_path / "frames"), project_root=str(proj),
                         masks=dataclasses.replace(NO, direct_beam_radius_mm=1.0), tiles_expected=2,   # 20 mm > this 9 mm tile
                         frames=FO(each_frame=True, per_file=True), stitch=True, seam_check=True)
    SaxspointPipeline(s).run_once()
    ex = proj / "1D" / "SAXS" / "Reduction" / "extra"
    assert sorted(p.name for p in (ex / "frames").iterdir()) == [f"S_SAXS_Cu_0001_SAXS_f000{i}.dat" for i in (1, 2, 3)]
    assert (ex / "S_SAXS_Cu_0001_SAXS_tile11.dat").is_file() and (ex / "S_SAXS_Cu_0001_SAXS_tile12.dat").is_file()
    st = np.load(ex / "S_SAXS_Cu_0001_SAXS_stitched.npz")
    assert st["coverage"].max() >= 1 and st["image"].shape[1] > 100             # two tiles side by side
    assert not (ex / "S_SAXS_Cu_0001_SAXS_stitched.png").exists()          # the picture is step 8's detector image
    assert (ex.parent / ".." / ".." / "SAXS" / "Reduction" / "2D" / "S_SAXS_Cu_0001_detector.png").resolve().is_file() or \
        any(ex.parents[2].rglob("S_SAXS_Cu_0001_detector.png"))


def test_seam_check_flags_a_tile_on_another_scale(tmp_path):
    from src.reduction.saxspoint.geometry import tile_geometries
    from src.reduction.saxspoint.correct import build_masks
    from src.reduction.saxspoint.panorama import seam_check
    rng = np.random.default_rng(2)
    from saxspoint_fixture import ring_image
    def tile(rc, scale, sub):
        lam = ring_image(rc, 0.1, 1.5418e-10, amp=0, bg=200) * scale
        return read_measurement(write_h5z(tmp_path / sub / FN, frames=rng.poisson(np.stack([lam] * 2)).astype(np.int32), beam_rc=rc))
    a, b = tile((60.0, 50.0), 1.0, "a"), tile((60.0, 70.0), 1.0, "b")
    c = tile((60.0, 70.0), 1.5, "c")
    for pair, flagged in (((a, b), False), ((a, c), True)):
        g, _ = tile_geometries(list(pair), CAL, centre="file")
        import dataclasses  # noqa: PLC0415
        mk, _ = build_masks(list(pair), g, dataclasses.replace(NO, direct_beam="mask", direct_beam_radius_mm=1.0))   # tiny tiles
        comb = [combine_frames(t) for t in pair]
        r = seam_check(list(pair), g, mk, comb, [None, None], [1.0, 1.0])
        assert bool(r["flagged"]) is flagged, r


def test_alignment_angle_from_a_line_beam():
    from src.reduction.saxspoint.correct import beam_angle
    class M: pass
    m = M()
    b = np.zeros((101, 101)); R, C = np.indices(b.shape)
    a = np.radians(20)
    u = (C - 50) * np.cos(a) - (R - 50) * np.sin(a)
    v = (C - 50) * np.sin(a) + (R - 50) * np.cos(a)
    b[(np.abs(u) < 30) & (np.abs(v) < 2)] = 100.0
    m.direct_beam = b
    assert abs(abs(beam_angle(m)) - 20) < 1.5


def test_alignment_runs_in_the_integration(tmp_path):
    c = reduce_measurement([_m(tmp_path)], CAL, masks=NO, opts=IntegrationOptions(align=True, align_mode="man", align_angle_deg=10))
    assert c.meta["geometry"]["aligned_deg"] == 10 and c.q.size > 20


# ── batch 4 ──────────────────────────────────────────────────────────────────
def test_exports_write_every_format(tmp_path):
    from src.reduction.saxspoint.export import ExportOptions, export_curve
    q = np.linspace(0.1, 5, 50); I = np.exp(-q); s = I * 0.01
    out = export_curve(tmp_path, "FAU_C1_0001_SAXS", q, I, s, {"wavelength_nm": 0.15418, "sdd_stored_mm": 1598},
                       ExportOptions(ascii=True, pdh=True, atsas=True, nexus=True, parts=("sample", "sdd"), prefix="x_"))
    names = sorted(Path(p).name for p in out)
    assert names == ["x_FAU_C1_0001_SAXS_1598mm.dat", "x_FAU_C1_0001_SAXS_1598mm.dat", "x_FAU_C1_0001_SAXS_1598mm.h5z",
                     "x_FAU_C1_0001_SAXS_1598mm.pdh"]
    pdh = (tmp_path / "exports" / "pdh" / "x_FAU_C1_0001_SAXS_1598mm.pdh").read_text().splitlines()
    assert int(pdh[2].split()[0]) == 50 and len(pdh) == 5 + 50
    a = np.loadtxt(tmp_path / "exports" / "ascii" / "x_FAU_C1_0001_SAXS_1598mm.dat", delimiter=",", comments="#")
    assert a.shape == (50, 3)
    import zipfile, io, h5py
    z = zipfile.ZipFile(tmp_path / "exports" / "nexus" / "x_FAU_C1_0001_SAXS_1598mm.h5z")
    with h5py.File(io.BytesIO(z.read(z.namelist()[0])), "r") as h:
        assert h["sasentry01/definition"][()] == b"NXcanSAS" and h["sasentry01/sasdata01/Q"].shape == (50,)


def test_compare_with_a_saxsanalysis_export(tmp_path):
    from src.reduction.saxspoint.export import compare_with_export, find_saxsanalysis_export
    q = np.linspace(0.1, 5, 200); I = q ** -3
    f = tmp_path / "FAU_SAXS_1D_SelectedFiles_merge_1D.dat"
    np.savetxt(f, np.c_[q, 40 * I, I * 0.01], delimiter=",", header="1D Dataset")
    (tmp_path / "FAU_Extreme_WAXS_Mo_1D_x_merge_1D.dat").write_text("# x\n")
    assert find_saxsanalysis_export(tmp_path, "FAU_C1", "SAXS", "Cu", "*_1D_*merge_1D.dat") == f
    assert find_saxsanalysis_export(tmp_path, "FAU_C1", "ExtremeWAXS", "Mo", "*_1D_*merge_1D.dat").name.startswith("FAU_Extreme_WAXS_Mo")
    r = compare_with_export(q, I, f)
    assert r["pass"] and abs(r["ratio_median"] - 1 / 40) < 1e-6


def test_protocol_names_and_planned_distances(tmp_path):
    from src.reduction.saxspoint.protocol import read_protocol
    (tmp_path / "Samples.xml").write_text('<?xml version="1.0"?><AutomaticExperimentDataSerializable><SequencesItem>'
        '<SddListItem><SddValue><Value>1.5979</Value></SddValue></SddListItem>'
        '<SamplePositions><Position>C1</Position><CustomName>FAU</CustomName></SamplePositions></SequencesItem>'
        '</AutomaticExperimentDataSerializable>')
    (tmp_path / "frames").mkdir()
    p = read_protocol(tmp_path / "frames")
    assert p.name_for("C1") == "FAU" and p.sdd_mm == [1598]


def test_sample_names_from_the_protocol_and_wait_for_its_distances(tmp_path):
    (tmp_path / "Samples.xml").write_text('<?xml version="1.0"?><AutomaticExperimentDataSerializable><SequencesItem>'
        '<SddListItem><SddValue><Value>0.100</Value></SddValue></SddListItem><SddListItem><SddValue><Value>0.030</Value></SddValue></SddListItem>'
        '<SamplePositions><Position>C1</Position><CustomName>Zeolite Y</CustomName></SamplePositions></SequencesItem>'
        '</AutomaticExperimentDataSerializable>')
    data = tmp_path / "frames"
    p = write_h5z(data / "FAU_C1" / "FAU_C1_000_SAXS_CuSource" / FN, dist_m=0.10)
    os.utime(p, (time.time() - 60, time.time() - 60))
    proj = tmp_path / "proj"; (proj / "poni").mkdir(parents=True)
    CalibrationTable([CAL]).save(proj / "poni" / CAL_FILE)
    s = PipelineSettings(data_directory=str(data), project_root=str(proj), masks=NO, sample_name="prot",
                         merge=MergeOptions(late="wait", wait_configs_s=3600))
    r = SaxspointPipeline(s).run_once()
    assert r["reduced"] == ["Zeolite_Y_C1 SAXS Cu (1 tiles, " + r["reduced"][0].split("tiles, ")[1]]
    assert "waiting for the protocol's distances [30] mm" in r["waiting"][0]
    assert not (proj / "1D" / "SAXS" / "Reduction" / "Zeolite_Y_C1_0001_SAXS.dat").exists()
    later = SaxspointPipeline(s, now=lambda: time.time() + 7200).run_once()
    assert (proj / "1D" / "SAXS" / "Reduction" / "Zeolite_Y_C1_0001_SAXS.dat").is_file()


def test_distance_range_merge():
    mk = lambda sdd: Part("X", "Cu", Curve(np.linspace(0.1, 5, 50), np.ones(50), np.full(50, .1)), {"sdd_stored_mm": sdd})
    r = merge_sample([mk(1598), mk(478), mk(59)], MergeOptions(mode="sddr", sdd_ranges=((1000, 2000), (50, 600))))
    assert set(r) == {"sdd1000-2000", "sdd50-600"}


def test_drawn_masks():
    from src.reduction.saxspoint.extras import rasterize
    m = rasterize((100, 100), [{"type": "rect", "r0": 10, "c0": 10, "r1": 19, "c1": 29},
                               {"type": "poly", "points": [[50, 50], [50, 60], [60, 55]]},
                               {"type": "pie", "r": 80, "c": 80, "r_out": 5, "a0": 0, "a1": 90}])
    assert m[15, 20] and not m[25, 20] and m[53, 55] and m[78, 82] and not m[82, 78]
    arc = rasterize((100, 100), [{"type": "arc", "r": 50, "c": 50, "r_in": 10, "r_out": 20, "a0": 0, "a1": 360}])
    assert arc[50, 65] and not arc[50, 55] and not arc[50, 75]


def test_capillary_absorption_limits():
    from src.reduction.saxspoint.extras import capillary_absorption
    A = capillary_absorption(np.array([0.0, 30.0, 0.0]), np.array([0.0, 0.0, 30.0]), 100.0, np.exp(-1.0))
    assert A[0] == pytest.approx(1.0, abs=0.02)            # forward: what T already divides out
    assert A[1] == pytest.approx(1.0, abs=0.03)            # in the horizontal plane: a circle, nearly the same path
    assert A[2] < A[0] - 0.01                              # out of the plane: 1/cos(17°) longer exit path, ~2 %
    assert np.allclose(capillary_absorption(np.array([10.0]), np.array([0.0]), 100.0, 1.0), 1.0)


def test_lake_desmearing_recovers_the_pinhole_curve():
    from src.reduction.saxspoint.extras import lake_desmear, slit_smear
    q = np.linspace(0.05, 3, 400)
    true = np.exp(-(q * 2.0) ** 2 / 3) + 1e-3
    smeared = slit_smear(q, true, 0.8)
    back = lake_desmear(q, smeared, 0.8, iterations=40)
    s = q < 1.5
    assert np.max(np.abs(back[s] / true[s] - 1)) < 0.05 < np.max(np.abs(smeared[s] / true[s] - 1))


def test_absolute_factor_from_water():
    from src.reduction.saxspoint.extras import absolute_factor
    q = np.linspace(0.5, 4, 100)
    K_true, d = 250.0, 1.0                                   # mm
    water = 0.01632 * (d / 10) / K_true + 0.002 + 0 * q
    empty = 0.002 + 0 * q
    r = absolute_factor(q, water, q, empty, d, 20.0)
    assert r["K"] == pytest.approx(K_true, rel=1e-6)


def test_fit_now_finds_the_distance(tmp_path):
    from src.reduction.saxspoint.calib_fit import fit_from_tiles
    from saxspoint_fixture import ring_image
    lam = sum(ring_image((60.0, 50.0), 0.10, 1.5418e-10, q_ring=qr, width=5e6, amp=800, bg=5) for qr in (1.0763e9, 2.1526e9, 3.2289e9))
    f = np.random.default_rng(1).poisson(np.stack([lam] * 2)).astype(np.int32)
    m = read_measurement(write_h5z(tmp_path / FN, frames=f, beam_rc=(60.0, 50.0), dist_m=0.09))   # stored 90 mm, true 100
    r = fit_from_tiles([m], "agbeh", L_guess_mm=96.0, masks=NO)
    assert r["distance_mm"] == pytest.approx(100.0, rel=0.01) and r["n_rings"] >= 2


# ── merge first, then split at q (December 2026) ─────────────────────────────
def test_merge_first_then_split_cuts_one_merged_curve():
    from src.reduction.saxspoint.merge import combine
    mk = lambda q0, q1, n, v, cfg: Part(cfg, "Cu", Curve(np.linspace(q0, q1, n), np.full(n, v), np.full(n, 0.1)), {})
    parts = [mk(0.05, 5, 400, 1.0, "SAXS"), mk(0.15, 15, 300, 1.1, "WAXS"), mk(1, 40, 300, 0.9, "ExtremeWAXS")]
    opt = MergeOptions(mode="msplit", split_bounds=(7.0,), overlap="weighted", weights="iv")
    out = merge_sample(parts, opt)
    assert set(out) == {"SAXS", "WAXS", "full"}
    full = combine(parts, weights="iv", overlap="weighted", end_trim=opt.end_trim)[0]
    s, w = out["SAXS"][0], out["WAXS"][0]
    assert s.q.max() < 7 <= w.q.min()
    assert np.allclose(np.r_[s.q, w.q], full.q) and np.allclose(np.r_[s.I, w.I], full.I)   # exactly the merged curve, cut
    # with the point-by-point merge used here, cutting first gives the same numbers (each merged
    # point depends only on the configurations at that q); merging first makes the order explicit
    split = merge_sample(parts, MergeOptions(mode="split", q_split=7.0, overlap="weighted", weights="iv"))
    assert np.allclose(split["SAXS"][0].I, s.I) and np.allclose(split["WAXS"][0].I, w.I)
    many = merge_sample(parts, MergeOptions(mode="msplit", split_bounds=(2, 7, 20), keep_full=False))
    assert set(many) == {"q0_SAXS", "q1_SAXS", "q2_WAXS", "q3_WAXS"}


def test_merge_first_then_split_files(tmp_path):
    pipe, proj = _pipe(tmp_path, merge=MergeOptions(mode="msplit", split_bounds=(1.0,)))
    pipe.run_once()
    red = proj / "1D"
    s, w = red / "SAXS" / "Reduction" / "S_0001_SAXS.dat", red / "WAXS" / "Reduction" / "S_0001_WAXS.dat"
    assert s.is_file() and w.is_file() and (red / "SAXS" / "Reduction" / "extra" / "S_0001_merged.dat").is_file()
    assert "Merged first, then cut at q = -inf to 1.0 nm^-1" in s.read_text()
    qs = np.loadtxt(s, comments="#")[:, 0]; qw = np.loadtxt(w, comments="#")[:, 0]
    assert qs.max() < 1.0 <= qw.min()


# ── December 2026: the last options (desmear profiles, T spread, name parts) ─
def test_desmear_with_measured_profiles(tmp_path):
    from src.reduction.saxspoint.extras import (lake_desmear, mm_to_q, prepare_profile,  # noqa: PLC0415
                                                read_beam_profile, slit_smear)
    q = np.linspace(0.05, 3.0, 400)
    I0 = np.exp(-(q * 3.0) ** 2 / 3) + 1e-4
    # a trapezoid length profile and a narrow Gaussian width, written as a text profile in mm
    x = np.linspace(-20, 20, 401)
    wl = np.clip((20 - np.abs(x)) / 5, 0, 1)
    ww = np.exp(-0.5 * (x / 0.3) ** 2)
    np.savetxt(tmp_path / "beam.txt", np.c_[x + 0.7, wl, ww], header="x_mm length width")   # off centre: centring fixes it
    xl, L, W = read_beam_profile(tmp_path / "beam.txt")
    xp, wp = prepare_profile(xl, L, smooth=1, points=120)
    assert abs((xp * wp).sum()) < 1e-6                                  # centred
    lp = (mm_to_q(xp, 300.0, 0.15418), wp)
    xw, wwp = prepare_profile(W[0], W[1], smooth=1, points=21)
    wp_ = (mm_to_q(xw, 300.0, 0.15418), wwp)
    sm = slit_smear(q, I0, length=lp, width=wp_)
    back = lake_desmear(q, sm, iterations=40, length=lp, width=wp_)
    sel = (q > 0.1) & (q < 1.2)
    assert np.max(np.abs(back[sel] / I0[sel] - 1)) < 0.05
    assert np.max(np.abs(sm[sel] / I0[sel] - 1)) > 0.2                   # smearing was real


def test_desmear_lw_in_the_integration(tmp_path):
    from src.reduction.saxspoint.integrate import _desmear  # noqa: PLC0415
    m = read_measurement(write_h5z(tmp_path / FN, beam_rc=(60.0, 50.0), dist_m=0.10))
    q = np.linspace(0.05, 2, 200); I = np.exp(-q ** 2)
    o = IntegrationOptions(desmear="lw")
    assert _desmear(q, I, o, m, 0.1)[1].startswith("not desmeared")     # lw needs a profile file
    x = np.linspace(-3, 3, 61)
    np.savetxt(tmp_path / "p.txt", np.c_[x, np.clip(3 - np.abs(x), 0, None)])            # no width column
    o.desmear_profile = str(tmp_path / "p.txt")
    assert "no width profile" in _desmear(q, I, o, m, 0.1)[1]
    o.desmear = "len"
    I2, note = _desmear(q, I, o, m, 0.1)
    assert "length profile from p.txt" in note and np.all(I2 >= 0)
    o.unit = "2th_deg"
    assert _desmear(q, I, o, m, 0.1)[1].startswith("not desmeared: needs a q unit")


def test_export_name_parts_xy_frame_temperature():
    from src.reduction.saxspoint.export import ExportOptions, export_name  # noqa: PLC0415
    meta = {"sample": "FAU", "sample_x_mm": 1.234, "sample_y_mm": -5.0, "temperature_C": 22.3, "frame": 7}
    o = ExportOptions(parts=("sample", "frame", "xy", "temperature"))
    assert export_name("b", meta, o) == "FAU_f0007_x1.23_y-5.00_22.3C"
    assert export_name("b", {"sample": "FAU"}, o) == "FAU"               # parts without a value are left out


def test_reader_sample_position(tmp_path):
    m = read_measurement(write_h5z(tmp_path / FN))
    assert np.isnan(m.sample_x_m) and m.holder_position == ""            # the fixture has none: optional


def test_stitch_takes_the_overlap_strip_from_one_tile(tmp_path):
    """Two tiles overlapping in a strip: by default each cell comes from one tile (the counts there
    are those of a single tile, not an average); 'average' averages them."""
    from src.reduction.saxspoint.correct import Combined  # noqa: PLC0415
    from src.reduction.saxspoint.geometry import TileGeometry  # noqa: PLC0415
    from src.reduction.saxspoint.panorama import stitch  # noqa: PLC0415
    m = read_measurement(write_h5z(tmp_path / FN, beam_rc=(60.0, 50.0), dist_m=0.10, bad_pixel=None))
    sh = m.shape
    a = np.full(sh, 1.0); b = np.full(sh, 3.0)
    ga = TileGeometry(m, (60.0, 50.0), 0.1); gb = TileGeometry(m, (60.0 + sh[0] - 20, 50.0), 0.1)   # 20 rows shared
    comb = [Combined(image=a, variance=a.copy(), count_time=1.0), Combined(image=b, variance=b.copy(), count_time=1.0)]
    mk = [np.zeros(sh, bool)] * 2
    one = stitch([m, m], [ga, gb], mk, comb)
    avg = stitch([m, m], [ga, gb], mk, comb, overlap="average")
    over = one["coverage"] == 2
    assert over.any()
    assert set(np.unique(one["image"][over])) <= {1.0, 3.0}             # one tile per cell
    assert np.allclose(avg["image"][avg["coverage"] == 2], 2.0)          # the old average
    assert np.nanmean(one["image"][one["coverage"] == 1]) > 0


def test_holder_shadow_is_set_per_configuration(tmp_path):
    from src.reduction.saxspoint.correct import shadow_for  # noqa: PLC0415
    w = read_measurement(write_h5z(tmp_path / "S" / "S_000_WAXS_CuSource" / FN))
    e = read_measurement(write_h5z(tmp_path / "S" / "S_000_ExtremeWAXS_CuSource" / FN))
    x = read_measurement(write_h5z(tmp_path / "loose" / FN))                 # no configuration folder
    o = MaskOptions()
    assert (shadow_for(o, w), shadow_for(o, e), shadow_for(o, x)) == ("auto", "bright", "auto")
    assert shadow_for(MaskOptions(shadow_by_config={"WAXS": "off"}), w) == "off"
    o = MaskOptions(shadow="off", shadow_by_config={"WAXS": "auto"})
    assert (shadow_for(o, w), shadow_for(o, e), shadow_for(o, x)) == ("auto", "off", "off")


def test_stitch_skips_a_tile_masked_out_entirely(tmp_path):
    from src.reduction.saxspoint.correct import Combined  # noqa: PLC0415
    from src.reduction.saxspoint.geometry import TileGeometry  # noqa: PLC0415
    from src.reduction.saxspoint.panorama import stitch  # noqa: PLC0415
    m = read_measurement(write_h5z(tmp_path / FN, bad_pixel=None))
    a = np.ones(m.shape)
    st = stitch([m, m], [TileGeometry(m, (60.0, 50.0), 0.1)] * 2, [np.zeros(m.shape, bool), np.ones(m.shape, bool)],
                [Combined(a, a, 1.0)] * 2)
    assert np.nanmax(st["image"]) == 1.0


def test_saxsanalysis_export_matching_does_not_take_an_extreme_waxs_file_for_waxs(tmp_path):
    from src.reduction.saxspoint.export import find_saxsanalysis_export  # noqa: PLC0415
    for n in ("1wtNiMFI_Ext_WAXS_Mo_1D_x_merge_1D.dat", "1wtNiMFI_Extreme_WAXS_Cu_1D_x_merge_1D.dat"):
        (tmp_path / n).write_text("1,1,1\n")
    assert find_saxsanalysis_export(tmp_path, "1wtNiMFI_B3", "WAXS", "Cu", "*_1D_*merge_1D.dat") is None
    (tmp_path / "1wtNiMFI_WAXS_1D_x_merge_1D.dat").write_text("1,1,1\n")
    assert find_saxsanalysis_export(tmp_path, "1wtNiMFI_B3", "WAXS", "Cu", "*_1D_*merge_1D.dat").name.startswith("1wtNiMFI_WAXS_")


def test_a_page_never_overwrites_a_change_made_outside_it(tmp_path):
    """The Setup page saves from the version it loaded: another change to the file is merged; the same setting
    changed in both places is refused (conflict) until the user chooses; force lets the page win."""
    import yaml
    from src.reduction.saxspoint.settings import (file_version, load_settings, remember, save_checked,
                                                  save_settings, settings_to_dict)
    root = str(tmp_path)
    save_settings(load_settings(root))
    v0, page = remember(root)                                          # the page opens
    f = tmp_path / "SAXSpoint700_config.yml"
    d = yaml.safe_load(f.read_text()); d["integration"]["npt_mode"] = "n"
    f.write_text(yaml.safe_dump(d, sort_keys=False))                  # changed outside the page
    page["merge"]["join_q"] = [4.75, 15.0, 33.0]                      # the page changes something else
    r = save_checked(root, page, v0)
    s = load_settings(root)
    assert r["ok"] and "integration.npt_mode" in r["outside"]
    assert s.integration.npt_mode == "n" and tuple(s.merge.join_q) == (4.75, 15.0, 33.0)   # both kept
    v1 = r["version"]
    d = yaml.safe_load(f.read_text()); d["integration"]["npt"] = 800
    f.write_text(yaml.safe_dump(d, sort_keys=False))
    page = r["settings"]; page["integration"]["npt"] = 1200            # the same setting on both sides
    r2 = save_checked(root, page, v1)
    assert r2.get("conflict") and "integration.npt" in r2["both"] and load_settings(root).integration.npt == 800
    r3 = save_checked(root, page, v1, force=True)                      # the user keeps the page's value
    assert r3["ok"] and load_settings(root).integration.npt == 1200 and r3["version"] == file_version(root)


def test_a_page_that_does_not_send_its_version_cannot_overwrite(tmp_path):
    """An older page (opened before the update) sends no version: it must not reset the file."""
    from src.reduction.saxspoint.settings import load_settings, remember, save_checked, save_settings
    root = str(tmp_path)
    save_settings(load_settings(root))
    _, page = remember(root)
    page["geometry_source"] = "offset"
    r = save_checked(root, page, None)
    assert r.get("conflict") and "geometry_source" in r["both"] and load_settings(root).geometry_source == "table"
    _, page = remember(root)
    assert save_checked(root, page, None)["ok"]                        # nothing different: harmless
