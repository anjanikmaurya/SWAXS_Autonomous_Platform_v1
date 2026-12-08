"""Detector tilt: geometry fit on ring points, and a tilted calibration in the integrator."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from saxspoint_fixture import COLS, PX, ROWS, write_h5z  # noqa: E402,F401

from src.reduction.saxspoint.calib_fit import fit_geometry_from_tiles, ring_q  # noqa: E402
from src.reduction.saxspoint.correct import MaskOptions  # noqa: E402
from src.reduction.saxspoint.geometry import Calibration, CalibrationTable, tile_geometries  # noqa: E402
from src.reduction.saxspoint.reader import read_measurement  # noqa: E402

FN = "20261029_X_Cu_BSNi3mm_SDD50mm_frames.h5z"
WL = 1.5418e-10
BEAM = (60.0, 50.0)


def _tilted_ai(dist_mm=50.0, tilt_deg=0.4, plane_deg=30.0, beam=BEAM):
    try:
        from pyFAI.integrator.azimuthal import AzimuthalIntegrator          # noqa: PLC0415
    except ImportError:
        from pyFAI.azimuthalIntegrator import AzimuthalIntegrator           # noqa: PLC0415
    from pyFAI.detectors import Detector                                    # noqa: PLC0415
    ai = AzimuthalIntegrator(detector=Detector(PX, PX), wavelength=WL)
    ai.setFit2D(dist_mm, beam[1] + 0.5, beam[0] + 0.5, tilt=tilt_deg, tiltPlanRotation=plane_deg)
    return ai


def _standard(tmp_path, ai):
    q = ai.qArray((ROWS, COLS))                                            # nm^-1
    lam = 20.0 + sum(800.0 * np.exp(-0.5 * ((q - qr) / 0.08) ** 2) for qr in ring_q("agbeh"))
    frames = np.random.default_rng(1).poisson(lam, size=(2, ROWS, COLS))
    return read_measurement(write_h5z(tmp_path / FN, frames=frames, beam_rc=BEAM, dist_m=0.05, bad_pixel=None))


@pytest.mark.parametrize("tilt_deg,plane_deg", [(0.5, 30.0), (1.0, -60.0)])
def test_fit_recovers_tilt(tmp_path, monkeypatch, tilt_deg, plane_deg):
    """Wide angles (LaB6 at 20 mm, beam near the edge, like the WAXS position) show the tilt."""
    import saxspoint_fixture as F                                          # noqa: PLC0415
    monkeypatch.setattr(F, "ROWS", 400); monkeypatch.setattr(F, "COLS", 400)
    beam = (200.0, 30.0)
    ai = _tilted_ai(20.0, tilt_deg, plane_deg, beam=beam)
    q = ai.qArray((400, 400))
    qs = ring_q("lab6", q_max=float(q.max()))
    lam = 20.0 + sum(800.0 * np.exp(-0.5 * ((q - qr) / 0.08) ** 2) for qr in qs)
    m = read_measurement(F.write_h5z(tmp_path / FN, frames=np.random.default_rng(1).poisson(lam, (2, 400, 400)),
                                     beam_rc=beam, dist_m=0.02, bad_pixel=None))
    r = fit_geometry_from_tiles([m], "lab6", 20.0, qs[:6], masks=MaskOptions(beamstop=False, shadow="off"),
                                centre="file")
    assert r["n_points"] > 300
    assert r["direct_distance_mm"] == pytest.approx(20.0, abs=0.05)
    assert r["tilt_mrad"] == pytest.approx(np.radians(tilt_deg) * 1e3, rel=0.12)
    assert r["tilt_plane_deg"] == pytest.approx(plane_deg, abs=3)
    assert r["rms_deg"] < 0.5 * r["rms_no_tilt_deg"]
    assert np.allclose(r["beam_rc"], beam, atol=0.3)


def test_arc_limits_points(tmp_path):
    m = _standard(tmp_path, _tilted_ai(tilt_deg=0.0))
    qs = [x for x in ring_q("agbeh") if x < 4.0]
    kw = dict(masks=MaskOptions(beamstop=False, shadow="off"), centre="file", tilt=False, points_per_q=40)
    full = fit_geometry_from_tiles([m], "agbeh", 50.0, qs, **kw)
    part = fit_geometry_from_tiles([m], "agbeh", 50.0, qs, arc_deg=90, **kw)
    assert part["n_points"] < full["n_points"]
    assert full["direct_distance_mm"] == pytest.approx(50.0, abs=0.3)


def test_tilted_calibration_matches_pyfai(tmp_path):
    """A calibration with rot1/rot2 gives the integrator the tilted geometry, and survives saving."""
    ai = _tilted_ai(tilt_deg=1.0)
    m = _standard(tmp_path, ai)
    f2 = ai.getFit2D()
    cal = Calibration(50, m.source, distance_m=ai.dist, rot1=ai.rot1, rot2=ai.rot2,
                      poni_offset_m=(ai.poni1 - f2["centerY"] * PX, ai.poni2 - f2["centerX"] * PX))
    t = CalibrationTable(); t.add(cal); t.save(tmp_path / "c.json")
    cal2 = CalibrationTable.load(tmp_path / "c.json").get(50, m.source)
    g, _ = tile_geometries([m], cal2, centre="file")
    tth = g[0].two_theta()
    assert np.allclose(tth, ai.twoThetaArray((ROWS, COLS)), atol=1e-6)


def test_poni_with_tilt(tmp_path):
    from src.reduction.saxspoint.geometry import calibration_from_poni                   # noqa: PLC0415
    ai = _tilted_ai(tilt_deg=1.0)
    m = _standard(tmp_path, ai)
    ai.write(str(tmp_path / "t.poni"))
    cal = calibration_from_poni(tmp_path / "t.poni", m, 50, m.source)
    g, _ = tile_geometries([m], cal, centre="calibration")
    assert np.allclose(g[0].beam_rc, BEAM, atol=1e-6)
    assert np.allclose(g[0].two_theta(), ai.twoThetaArray((ROWS, COLS)), atol=1e-6)


def test_insignificant_tilt_is_reported(tmp_path):
    ai = _tilted_ai(tilt_deg=0.0)
    m = _standard(tmp_path, ai)
    qs = [x for x in ring_q("agbeh") if x < 4.0]
    r = fit_geometry_from_tiles([m], "agbeh", 50.0, qs, masks=MaskOptions(beamstop=False, shadow="off"),
                                centre="file", points_per_q=40)
    assert r["tilt_significant"] is False
    assert r["no_tilt"]["distance_m"] == pytest.approx(0.05, abs=3e-4)
