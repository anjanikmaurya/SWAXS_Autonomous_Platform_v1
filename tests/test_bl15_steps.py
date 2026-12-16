"""BL 1-5 reduction steps (src/reduction/bl15/): the parts that need no detector images.

Scan names and roles (step 1), frame checks (step 3), ring finding (step 4), outliers and
combining (step 7), and the settings merge. The steps on real frames (dark scans left out, the
empty-beam transmission, self-absorption only with a true T, steps 7-9 on the fixture) are in
tests/test_demo_pipeline_regression.py, which has the real pyFAI.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.reduction.bl15 import post, qcheck, scans  # noqa: E402


# ── step 1 ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name,role", [
    ("Run1_Air", "empty"), ("Run1_Air_dark", "dark"), ("Standards_02_Lab6_60s_dark", "dark"),
    ("Standards_02_Lab6_60s", "q_standard"), ("Si_powder", "q_standard"), ("Silica", "sample"),
    ("basic_sample", "sample"), ("chair", "sample"), ("Run1_GC", "absolute"), ("empty cell", "background"), ("Run1_Empty_capi", "background"), ("Run2_air", "empty"),
    ("Run1_empty_beam", "empty"),
    ("Run1_12CE_TMC_013_c_PES_support", "sample"),
])
def test_roles_are_whole_words(name, role):
    assert scans.role_of(name, scans.DEFAULT_ROLES) == role


def test_strip_dark_pairs_a_dark_scan_with_its_sample():
    assert scans.strip_dark("Run1_Air_dark", scans.DEFAULT_ROLES) == "Run1_Air"
    assert scans.strip_dark("Standards_02_Lab6_60s_dark", scans.DEFAULT_ROLES) == "Standards_02_Lab6_60s"
    assert scans.strip_dark("darkness_test", scans.DEFAULT_ROLES) == "darkness_test"


def test_parse_frame_sample_position_scan_index():
    n = scans.parse_frame("sone_Run1_FAU_x-12.3_y4.5_dy0_ctr0_scan1_0003.raw", "sone_")
    assert n.sample == "Run1_FAU" and n.index == 3 and n.scan
    assert n.position.get("x") == pytest.approx(-12.3) and n.position.get("y") == pytest.approx(4.5)


def test_column_map_returns_the_key_as_stored():
    cols = [" Seconds", "IO", "Bstop "]
    assert scans.column(cols, "time", scans.DEFAULT_COLUMNS) == " Seconds"
    assert scans.column(cols, "bstop", scans.DEFAULT_COLUMNS) == "Bstop "
    assert scans.column(cols, "i0", {"i0": "IO"}) == "IO"
    assert scans.column(cols, "i0", scans.DEFAULT_COLUMNS) is None


def test_settings_merge_keeps_nested_defaults():
    from src.reduction.core import bl15_settings
    s = bl15_settings({"bl15": {"columns": {"i0": "IC0"}, "beam_off_frac": 0.4}})
    assert s["columns"]["i0"] == "IC0" and s["columns"]["bstop"] == "bstop"
    assert s["beam_off_frac"] == 0.4 and s["diode_dark"] == "scan"
    assert bl15_settings({})["npt_mode"] == "fixed"          # a config from before the steps


# ── step 3 ───────────────────────────────────────────────────────────────────

def _scan(i0, bstop, t=30.0):
    n = len(i0)
    return scans.Scan(Path("x.csv"), scans.parse_frame("S_scan1.csv", "", ".csv"), "sample", 0.0,
                      np.asarray(i0, float), np.asarray(bstop, float), np.full(n, t), None)


def test_beam_off_frame_is_rejected_and_a_ramp_flagged():
    i0 = [20.0, 20.1, 19.9, 20.0, 15.0, 0.06]            # frame 5: dark-level i0 (beam off)
    bs = [9.0, 9.05, 8.95, 9.0, 6.75, 0.004]
    sc = _scan(i0, bs)
    rej, _ = scans.frame_checks(sc, 5, 0.002, 0.0001, {"beam_off_frac": 0.5})
    assert rej
    rej, flags = scans.frame_checks(sc, 4, 0.002, 0.0001, {"beam_off_frac": 0.5, "ramp": 0.05})
    assert not rej and any("ramp" in f for f in flags)
    rej, flags = scans.frame_checks(sc, 1, 0.002, 0.0001, {"beam_off_frac": 0.5, "ramp": 0.05, "jump": 0.02})
    assert not rej and not flags


# ── step 4 ───────────────────────────────────────────────────────────────────

def test_find_rings_beside_a_strong_beamstop_edge():
    from src.reduction.saxspoint import calib_fit
    q = np.linspace(0.05, 2.5, 800)
    I = 1e3 * np.exp(-q / 0.03) + 0.1                    # the direct beam: far above the rings
    shift = 1.002
    for qr in calib_fit.ring_q("agbeh", 2.5):
        I += 0.5 * np.exp(-0.5 * ((q - qr * shift) / 0.004) ** 2)
    r = qcheck.find_rings(q, I, "agbeh", limit_pct=0.5)
    assert len(r["rings"]) == 2 and r["pass"]
    assert all(x["error_pct"] == pytest.approx(0.2, abs=0.05) for x in r["rings"])
    assert not qcheck.find_rings(q, I, "agbeh", limit_pct=0.1)["pass"]


def test_standard_of_a_scan_name():
    assert qcheck.standard_of("Standards_03_Lab6_60s") == "lab6"
    assert qcheck.standard_of("Run1_AgBeh") == "agbeh"
    assert qcheck.standard_of("Silica_np") is None


# ── step 7 ───────────────────────────────────────────────────────────────────

def _frames(n, rng, scale=None):
    q = np.linspace(0.1, 2, 200)
    I0 = 100 * q ** -2
    s = np.sqrt(I0) * 0.1
    I = np.vstack([I0 + rng.normal(0, s) for _ in range(n)])
    if scale:
        for i, f in scale.items():
            I[i] *= f
    return q, I, np.vstack([s] * n)


def test_frames_within_noise_are_all_kept():
    rng = np.random.default_rng(1)
    _, I, s = _frames(10, rng, {3: 1.01})                  # 1 %: diode noise, kept
    bad, _ = post.outliers(I, s, 5.0, 0.03)
    assert not bad.any()


def test_a_frame_off_in_level_or_shape_is_left_out():
    rng = np.random.default_rng(2)
    q, I, s = _frames(10, rng, {4: 1.15})
    I[7, 50:60] *= 3.0                                     # a spike (a bubble, a cosmic)
    bad, why = post.outliers(I, s, 5.0, 0.03)
    assert bad[4] and "level" in why[4]
    assert bad[7] and "shape" in why[7]
    assert bad.sum() == 2


def test_combine_averages_kept_frames_with_errors():
    rng = np.random.default_rng(3)
    q, I, s = _frames(4, rng)
    m = post.Measurement("S", "SAXS")
    for k in range(4):
        m.frames.append(post.Frame(Path(f"f{k}.dat"), q, I[k], s[k], 0.8, ""))
    post.combine(m, 5.0, 0.03)
    np.testing.assert_allclose(m.I, I.mean(axis=0))
    np.testing.assert_allclose(m.s, s[0] / 2.0)            # sqrt(4 sigma^2) / 4
    assert m.T == pytest.approx(0.8) and m.positions == 1


def test_error_max_takes_the_frame_spread_when_larger():
    rng = np.random.default_rng(4)
    q, I, s = _frames(6, rng)
    I = I * (1 + 0.02 * np.arange(6))[:, None]             # a 2 % drift per frame: spread >> counting error
    for err, bigger in (("poisson", False), ("max", True)):
        m = post.Measurement("S", "SAXS")
        for k in range(6):
            m.frames.append(post.Frame(Path(f"f{k}.dat"), q, I[k], s[k], None, ""))
        post.combine(m, 50.0, 0.5, error=err)
        assert bool(np.median(m.s / (s[0] / np.sqrt(6))) > 1.5) == bigger


def test_geometry_rows_and_export_names():
    from src.reduction.bl15 import extras
    ex = extras.export_options({"ascii": True, "parts": ["sample", "index"], "prefix": "p_"})
    from src.reduction.saxspoint.export import export_name
    assert export_name("x", {"sample": "Run1_FAU", "index": 3}, ex) == "p_Run1_FAU_0003"
    assert extras.any_export({"pdh": True}) and not extras.any_export({})


def _pdi(path, i0, bstop, t=30.0):
    path.write_text("# Relavant Info for Pilatus Scans\n# LAMBDA = 1.03319\n\n# All Counters\n"
                    f"     Seconds = {t}\n          i0 = {i0}\n       bstop = {bstop}\n         mon = 0.13\n\n# Motors\nX = 1\n")


def test_pdi_scan_index_groups_frames_and_finds_partners(tmp_path):
    """.pdi runs (no scan CSVs): the frames of a scan from their .pdi files, dark and empty-beam partners."""
    d = tmp_path / "SAXS"
    d.mkdir()
    for k in range(3):
        _pdi(d / f"sone_Run1_S_x1_y2_ctr0_scan1_{k:04d}.raw.pdi", 21.6, 8.9 - 0.01 * k)
        _pdi(d / f"sone_Run1_S_dark_x1_y2_ctr0_scan1_{k:04d}.raw.pdi", 1.9, 0.11)
        _pdi(d / f"sone_Run1_air_x5_y2_ctr0_scan1_{k:04d}.raw.pdi", 21.7, 9.5)
        _pdi(d / f"sone_Run1_Empty_capi_x9_y2_ctr0_scan1_{k:04d}.raw.pdi", 21.7, 9.3)
    idx = scans.PdiScanIndex(d, scans.DEFAULT_ROLES, scans.DEFAULT_COLUMNS, prefixes=("sone_",))
    roles = {sc.name.sample: sc.role for sc in idx.scans()}
    assert roles == {"Run1_S": "sample", "Run1_S_dark": "dark", "Run1_air": "empty", "Run1_Empty_capi": "background"}
    sc = idx.scan_of("sone_Run1_S_x1_y2_ctr0_scan1")
    assert sc is not None and list(sc.i0) == [21.6] * 3 and sc.t[0] == 30.0
    dk = idx.dark_for(sc)
    assert dk[2] == "Run1_S_dark_x1_y2_ctr0_scan1" and dk[0] == pytest.approx(1.9 / 30)
    e = idx.empty_for(sc)
    assert e[1].startswith("Run1_air")                                    # the empty beam, not the empty capillary
    _pdi(d / "sone_Run1_S_x1_y2_ctr0_scan1_0003.raw.pdi", 21.6, 8.8)       # a new frame: the scan grows
    idx._listed = -1e18
    assert len(idx.scan_of("sone_Run1_S_x1_y2_ctr0_scan1").i0) == 4


def test_detector_prefixes_found_from_the_files(tmp_path):
    from src.reduction import core
    for d, pre in (("SAXS", "sone_"), ("WAXS", "b_tassone_")):
        (tmp_path / d).mkdir()
        for k in range(2):
            (tmp_path / d / f"{pre}Run1_PVP50_x1_y2_ctr0_scan1_{k:04d}.raw").write_bytes(b"")
    assert core.detect_prefixes(tmp_path) == ("sone_", "b_tassone_")
    assert core.effective_prefixes({"data_directory": str(tmp_path)}) == ("sone_", "b_tassone_")
    assert core.effective_prefixes({"data_directory": str(tmp_path), "saxs_filename_prefix": "x_"}) == ("x_", "")


def test_absolute_scale_check_water_and_glassy_carbon(tmp_path, monkeypatch):
    """Step 8: K from water (plateau over q 1-2.4 nm^-1) and from glassy carbon (certified / measured)."""
    from types import SimpleNamespace
    from src.reduction.bl15 import abscheck
    q = np.linspace(0.05, 2.5, 300)
    curves = {"Run1_water": (q, np.full_like(q, 3.0), q * 0), "Run1_empty_capi": (q, np.full_like(q, 1.0), q * 0),
              "Run1_GC": (q, 50.0 * q ** -2 + 1.0, q * 0), "Run1_air": (q, np.full_like(q, 1.0), q * 0)}
    monkeypatch.setattr(abscheck, "measurement_curve", lambda exp, root, s, det="SAXS": curves[s])
    exp = SimpleNamespace(unit="q_nm^-1")
    r = abscheck.k_from_standard(exp, tmp_path, "water", "Run1_water", "Run1_empty_capi", 1.0, 20.0)
    assert r["K"] == pytest.approx(0.01632 / (2.0 / 0.1), rel=1e-3) and not r["warn"]   # net 2 over d = 0.1 cm
    cert = tmp_path / "srm3600.csv"
    np.savetxt(cert, np.c_[q, 2 * 50.0 * q ** -2 / 0.1], delimiter=",")              # twice the measured, per cm
    r = abscheck.k_from_standard(exp, tmp_path, "gc", "Run1_GC", "Run1_air", 1.0, certified=str(cert))
    assert r["K"] == pytest.approx(2.0, rel=1e-6) and r["spread"] < 1e-6
    with pytest.raises(ValueError):
        abscheck.k_from_standard(exp, tmp_path, "water", "Run1_water", "Run1_empty_capi", 0)


def test_frame_header_lists_every_correction_in_the_literature_order():
    """BL 1-5 .dat header: the corrections numbered in the order applied (Pauw 2017 codes), with values."""
    from types import SimpleNamespace
    from src.reduction.bl15.report import frame_lines, insert_into_dat, post_lines
    ai = SimpleNamespace(wavelength=1.0332e-10, dist=2.9, poni_file="saxs.poni")
    exp = SimpleNamespace(bl={"self_absorption": True, "sensor_efficiency": True, "count_rate_limit": 1e6},
                          mask_files={"saxs": "m.edf"}, detector_shapes={"saxs": [10, 10]}, normalization=["bstop"],
                          polarization_factor=0.95, correct_solid_angle=True, thickness=None, unit="q_nm^-1",
                          error_model="poisson", saxs_dark=None, saxs_flat=None)
    c = {"masked_pixels": 5, "max_count_rate": 1e4, "diode_dark": {"i0": 0, "bstop": 0, "from": "offsets"},
         "i0_corrected": 10.0, "bstop_corrected": 8.0, "count_time_s": 30, "transmission": 0.8, "transmission_is_true": True,
         "empty_beam": {"scan": "Air_scan1"}, "solid_angle_sr": 3e-9, "npt": 500, "intensity_units": "per sr, per transmitted beam (bstop)"}
    lines = frame_lines(exp, "saxs", c, "S_0001.raw", ai)
    codes = [l.split("[")[1].split("]")[0] for l in lines if l.strip()[:1].isdigit()]
    assert codes == ["DS", "MK", "DT", "DC", "FL", "TI/FX", "TR", "SA", "DE", "PO", "SO", "TH", "AU", "AI"]
    t = "\n".join(lines)
    assert "x = -ln T = 0.22314" in t and "p = 0.95" in t and "Air_scan1" in t and "relative units" in t
    for k in range(1, 9):                                              # the same eight sections as the SAXSpoint 700 files
        assert f"[{k}] " in t, k
    assert "energy threshold: not recorded in the raw file" in t
    import tempfile, pathlib
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "a.dat"
        f.write_text("# pyFAI header\n#       q_nm^-1   I   sigma\n  1 2 3\n")
        insert_into_dat(f, lines)
        txt = f.read_text().splitlines()
        assert txt[-2].startswith("#") and "q_nm^-1" in txt[-2] and "REDUCTION REPORT" in txt[1]
    pt = "\n".join(post_lines("sub", {"background": "empty_cap", "units": "relative", "sample": "S"}))
    assert "[BG] Background" in pt and all(f"[{k}] " in pt for k in range(1, 9))


def test_bl15_per_mass_is_relative_without_k(tmp_path):
    """BL 1-5 diodes are not photon counters: per mass without K is relative (unlike the SAXSpoint 700)."""
    from types import SimpleNamespace
    from src.reduction.bl15.post import DEFAULTS, _units
    exp = SimpleNamespace(ai_saxs=SimpleNamespace(wavelength=1.0332e-10), ai_waxs=None)
    opt = {**DEFAULTS, "units": "mass", "composition": "SiO2"}
    assert _units(exp, opt, "S1", 0.5, 0, "SAXS", tmp_path)["units"] == "per g/cm^2 (relative: no K)"
    assert _units(exp, {**opt, "absolute_factor": 2.0}, "S1", 0.5, 0, "SAXS", tmp_path)["units"] == "cm^2/g"


def test_report_headers_do_not_confuse_the_readers_of_other_apps(tmp_path):
    """The long report blocks (BL 1-5 and SAXSpoint 700) must not change what the other apps read: same rows,
    q unit nm^-1 (the analysis / analyzer / assistant unit checks), and the footer still parsed."""
    import numpy as np
    from types import SimpleNamespace
    from src.reduction.bl15.report import frame_lines, insert_into_dat, post_lines
    from src.utils.read_dat_metadata import read_dat_data_metadata, q_unit_from_header
    from src.ai.assistant import _q_is_angstrom
    ai = SimpleNamespace(wavelength=1.0332e-10, dist=2.9, poni_file="saxs.poni")
    exp = SimpleNamespace(bl={}, mask_files={}, detector_shapes={"saxs": [10, 10]}, normalization=["bstop"],
                          polarization_factor=0.95, correct_solid_angle=True, thickness=None, unit="q_nm^-1",
                          error_model="poisson", saxs_dark=None, saxs_flat=None, compound="C2H4", density_g_cm3=0.92)
    c = {"transmission": 0.8, "transmission_is_true": True, "npt": 3, "intensity_units": "per sr"}
    f = tmp_path / "a.dat"
    f.write_text("# pyFAI\n#       q_nm^-1   I   sigma\n  1 2 0.1\n  2 3 0.1\n\n# METADATA INFORMATION (YML FORMAT)\n# i0: 5\n")
    insert_into_dat(f, frame_lines(exp, "saxs", c, "S_0001.raw", ai) + post_lines("sub", {"sample": "S"}))
    hdr, q, I, s, meta = read_dat_data_metadata(f)
    assert list(q) == [1, 2] and meta == {"i0": 5.0}
    assert q_unit_from_header(hdr) == "nm^-1" and not _q_is_angstrom(hdr)
