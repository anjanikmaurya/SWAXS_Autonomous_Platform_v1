"""SAXSpoint geometry, corrections and integration on synthetic tiles with known answers."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from saxspoint_fixture import write_h5z, ring_image  # noqa: E402

from src.reduction.saxspoint import read_measurement  # noqa: E402
from src.reduction.saxspoint.correct import (FrameOptions, MaskOptions, beamstop_mask, combine_frames,  # noqa: E402
                                             detect_arm, detector_efficiency, self_absorption_flat,
                                             shadow_masks)
from src.reduction.saxspoint.geometry import (Calibration, CalibrationTable, CalibrationError,  # noqa: E402
                                              beam_centre_from_image, calibration_from_saxsanalysis_xml,
                                              tile_geometries)
from src.reduction.saxspoint.integrate import IntegrationOptions, reduce_measurement  # noqa: E402

NO_STOP = MaskOptions(beamstop=False, shadow="off")
FN = "20261029_X_Cu_BSNi3mm_SDD100mm_frames.h5z"


def _peak(c):
    s = c.q > 0.3
    return c.q[s][np.argmax(c.I[s])]


def test_ring_comes_out_at_its_q(tmp_path):
    m = read_measurement(write_h5z(tmp_path / FN, beam_rc=(60.0, 50.0), dist_m=0.10))
    c = reduce_measurement([m], Calibration(100, "Cu", distance_m=0.10), masks=NO_STOP)
    assert _peak(c) == pytest.approx(1.076, rel=0.01)


def test_wrong_distance_moves_the_ring(tmp_path):
    m = read_measurement(write_h5z(tmp_path / FN, beam_rc=(60.0, 50.0), dist_m=0.10))
    c = reduce_measurement([m], Calibration(100, "Cu", distance_m=0.09), masks=NO_STOP)
    assert _peak(c) > 1.076 * 1.05


def test_relative_units_do_not_depend_on_distance(tmp_path):
    """Same scattering seen at two distances: dOmega must be absolute (pyFAI MultiGeometry
    applies pixel area / L^2; applying it twice gave a (L1/L2)^2 error)."""
    curves = []
    for L in (0.10, 0.20):
        rng = np.random.default_rng(1)
        lam = ring_image((60.0, 50.0), L, 1.5418e-10, amp=0.0, bg=1.0) * 4000 * (0.1 / L) ** 2
        frames = rng.poisson(np.stack([lam] * 2)).astype(np.int32)
        m = read_measurement(write_h5z(tmp_path / f"d{L}" / FN, frames=frames, beam_rc=(60.0, 50.0), dist_m=L))
        curves.append(reduce_measurement([m], Calibration(100, "Cu", distance_m=L), masks=NO_STOP,
                                         opts=IntegrationOptions(detector_efficiency=False, self_absorption=False,
                                                                 polarization_factor=None)))
    a, b = curves
    q = np.linspace(max(a.q.min(), b.q.min()) + 0.05, min(a.q.max(), b.q.max()) - 0.05, 20)
    r = np.interp(q, a.q, a.I) / np.interp(q, b.q, b.I)
    assert np.median(r) == pytest.approx(1.0, rel=0.05)


def test_tiles_keep_their_own_geometry(tmp_path):
    """Two tiles of one panorama (detector shifted) give the ring at the same q."""
    a = read_measurement(write_h5z(tmp_path / "a" / FN, beam_rc=(60.0, 50.0)))
    b = read_measurement(write_h5z(tmp_path / "b" / FN, beam_rc=(60.0, 140.0), seed=2))
    c = reduce_measurement([a, b], Calibration(100, "Cu", distance_m=0.10), masks=NO_STOP,
                           opts=IntegrationOptions(npt=600))
    assert _peak(c) == pytest.approx(1.076, rel=0.01)
    assert c.meta["tiles"] == 2


def test_beam_centre_from_the_beam_image(tmp_path):
    m = read_measurement(write_h5z(tmp_path / FN, beam_rc=(30.0, 40.0)))
    r, c = beam_centre_from_image(m)
    assert (r, c) == pytest.approx((30.0, 40.0), abs=0.6)


def test_beamstop_disc_and_arm():
    m = beamstop_mask((100, 100), (50, 50), 5, "up")
    assert m[50, 50] and m[0, 50] and not m[99, 50] and not m[50, 60]
    img = np.ones((100, 100)) * 100.0
    img[beamstop_mask((100, 100), (50, 50), 5, "up")] = 0
    assert detect_arm(img, (50, 50), 5) == "up"
    assert detect_arm(np.ones((100, 100)), (50, 50), 5) == "none"


def test_outlier_frame_rejected_only_with_three_or_more(tmp_path):
    rng = np.random.default_rng(0)
    base = rng.poisson(50, size=(4, 120, 100)).astype(np.int32)
    base[2] *= 3                                                      # a bad frame
    m = read_measurement(write_h5z(tmp_path / FN, frames=base))
    c = combine_frames(m, FrameOptions())
    assert c.rejected == [2] and c.used == [0, 1, 3]
    m2 = read_measurement(write_h5z(tmp_path / "two" / FN, frames=base[1:3]))
    assert combine_frames(m2, FrameOptions()).rejected == []          # 2 frames: cannot tell


def test_poisson_error_of_the_mean(tmp_path):
    frames = np.full((4, 120, 100), 100, np.int32)
    m = read_measurement(write_h5z(tmp_path / FN, frames=frames, bad_pixel=None))
    c = combine_frames(m, FrameOptions(error="poisson"))
    assert np.allclose(c.variance, 100 / 4)                           # var of a mean of 4 Poisson(100)


def test_detector_efficiency_matters_for_mo_only(tmp_path):
    cu = read_measurement(write_h5z(tmp_path / "cu" / FN))
    mo = read_measurement(write_h5z(tmp_path / "mo" / FN.replace("_Cu_", "_Mo_"), wl_m=0.7107e-10))
    tth = np.radians(np.array([0.0, 60.0, 70.0]))
    assert detector_efficiency(tth, cu) == pytest.approx([1, 1, 1], abs=0.002)
    assert detector_efficiency(tth, mo) == pytest.approx([1.0, 1.50, 1.74], abs=0.02)


def test_self_absorption_flat_sample():
    tth = np.radians(np.array([0.0, 30.0, 60.0]))
    f = self_absorption_flat(tth, np.exp(-1.0))
    assert f[0] == pytest.approx(1.0) and f[1] < 1 and f[2] == pytest.approx(0.632, abs=0.002)
    assert np.allclose(self_absorption_flat(tth, 1.0), 1.0)


def test_holder_shadow_is_found_and_noise_is_not():
    rng = np.random.default_rng(3)
    R, C = np.indices((200, 200))
    tth = np.arctan2(np.hypot(R - 100, C - 100) * 75e-6, 0.02)           # up to ~40 deg
    img = rng.poisson(40, size=(200, 200)).astype(float)
    img[:60] *= 0.1                                                      # shadow on the top part
    sh, info = shadow_masks([img], [tth], [np.zeros((200, 200), bool)], smooth_px=11)
    shadowed = sh[0] & (np.degrees(tth) > 12)
    assert shadowed[:50].mean() > 0.8 and shadowed[80:].mean() < 0.01
    flat = rng.poisson(40, size=(200, 200)).astype(float)
    assert shadow_masks([flat], [tth], [np.zeros((200, 200), bool)], smooth_px=11)[0][0].mean() < 0.005


def test_calibration_table_refuses_missing_and_reads_saxsanalysis_xml(tmp_path):
    t = CalibrationTable([Calibration(478, "Cu", offset_m=0.01176)])
    assert t.get(478, "Cu").offset_m == 0.01176
    with pytest.raises(CalibrationError):
        t.get(1598, "Cu")
    with pytest.raises(CalibrationError):
        t.get(478, "Mo")
    assert t.missing([(478, "Cu"), (59, "Mo")]) == [(59, "Mo")]
    t.save(tmp_path / "cal.json")
    assert CalibrationTable.load(tmp_path / "cal.json").get(479, "Cu").offset_m == 0.01176
    xml = tmp_path / "LaB6_WAXS.xml"
    xml.write_text('<?xml version="1.0"?><B><InterpolationCurveParameters><InterpolationCurveParameters>'
                   '<TransformationName>distance</TransformationName><DataPoints><Point><X>0.47834</X>'
                   '<Y>0.4901</Y></Point></DataPoints></InterpolationCurveParameters></InterpolationCurveParameters></B>')
    assert calibration_from_saxsanalysis_xml(xml, 478, "Cu").offset_m == pytest.approx(0.01176)


def test_centre_shift_carries_to_every_tile(tmp_path):
    a = read_measurement(write_h5z(tmp_path / "a" / FN, beam_rc=(30.0, 40.0)))
    b = read_measurement(write_h5z(tmp_path / "b" / FN, beam_rc=(30.0, 140.0)))
    a.height_m += 2 * 75e-6                      # the file centre is 2 px off; the beam image is right
    b.height_m += 2 * 75e-6
    g, info = tile_geometries([a, b], Calibration(100, "Cu", distance_m=0.1))
    assert g[0].beam_rc == pytest.approx((30.0, 40.0), abs=0.6)
    assert g[1].beam_rc[0] == pytest.approx(30.0, abs=0.6)
    assert info["centre_from"].startswith("beam image")


def test_a_sharp_ring_is_not_taken_for_a_holder_shadow():
    """An isotropic image with a narrow bright ring above 2theta = 10 deg: the smoothing box spans
    the ring, but nothing is a shadow, because the search runs on the image divided by its ring mean."""
    from src.reduction.saxspoint.correct import shadow_masks  # noqa: PLC0415
    n = 400
    R, C = np.indices((n, n))
    r = np.hypot(R - 200, C - 200) * 75e-6
    tth = np.arctan2(r, 0.07)
    t_deg = np.degrees(tth)
    img = 50 + 400 * np.exp(-0.5 * ((t_deg - 14.0) / 0.15) ** 2)
    img = np.random.default_rng(3).poisson(img).astype(float)
    sh, info = shadow_masks([img], [tth], [np.zeros((n, n), bool)])
    assert info["shadow_fraction"] < 0.001
    img2 = img.copy(); img2[:120, :] *= 0.3                                 # a real shadow over the top
    sh2, info2 = shadow_masks([img2], [tth], [np.zeros((n, n), bool)])
    covered = (t_deg > 11) & (R < 110)
    assert sh2[0][covered].mean() > 0.9 and sh2[0][(t_deg > 11) & (R > 140)].mean() < 0.01


def test_i0_is_used_as_stored_not_times_the_absorber(tmp_path):
    from src.reduction.saxspoint.correct import FrameOptions  # noqa: PLC0415
    from src.reduction.saxspoint.integrate import _prepare  # noqa: PLC0415
    m = read_measurement(write_h5z(tmp_path / FN, beam_rc=(60.0, 50.0), dist_m=0.10))
    cal = Calibration(100, m.source, distance_m=0.10)
    a = _prepare([m], cal, FrameOptions(), NO_STOP, IntegrationOptions())[-1][0]
    assert a == pytest.approx(float(m.count_time[0]) * m.i0 * m.transmittance)  # t . I0 . T, I0 as stored, not x 57
    assert m.absorber_attenuation == 57.0
    assert not hasattr(IntegrationOptions(), "i0_absorber")                      # the switch is gone
    from src.reduction.saxspoint.settings import settings_from_dict              # noqa: PLC0415
    s = settings_from_dict({"data_directory": str(tmp_path), "integration": {"i0_absorber": True}}, str(tmp_path))
    assert s.integration.divide_i0                                               # an old file with it still loads
    c = reduce_measurement([m], cal, masks=NO_STOP)
    assert "I0" in c.meta["corrections"] and not any("absorber" in x for x in c.meta["corrections"])


def test_brightest_directions_only_removes_a_graded_shadow():
    """A ring 20 % weaker over one side (too mild for the shadow search): 'bright' keeps the bright side."""
    from src.reduction.saxspoint.correct import bright_masks, shadow_masks  # noqa: PLC0415
    from src.reduction.saxspoint.geometry import TileGeometry  # noqa: PLC0415

    class M:                                                                # the bits bright_masks reads
        pixel_size_m = (75e-6, 75e-6)
    n = 500
    R, C = np.indices((n, n))
    g = TileGeometry.__new__(TileGeometry)
    g.measurement, g.beam_rc, g.distance_m, g.rot1, g.rot2, g.poni_offset_m = M(), (250.0, 250.0), 0.03, 0.0, 0.0, (0.0, 0.0)
    tth = np.arctan2(np.hypot(R - 250, C - 250) * 75e-6, 0.03)
    g.two_theta = lambda: tth
    img = np.full((n, n), 400.0)
    img[:, :200] *= 0.8                                                     # the left side, 20 % low
    img = np.random.default_rng(4).poisson(img).astype(float)
    mk = [np.zeros((n, n), bool)]
    sh, _ = shadow_masks([img], [tth], mk)
    assert sh[0].mean() < 0.01                                              # the search does not see it
    br, info = bright_masks([img], [g], mk, from_deg=20.0)
    t = np.degrees(tth)
    left, right = (t > 25) & (C < 180), (t > 25) & (C > 300)
    assert br[0][left].mean() > 0.95 and br[0][right].mean() < 0.05
    assert not br[0][t < 19].any()                                          # below from_deg nothing is touched
