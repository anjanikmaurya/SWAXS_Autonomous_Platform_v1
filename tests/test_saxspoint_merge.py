"""Merging configurations (December 2026): lowest error per unit q wins, gaps are filled from the
next configuration, never bridged by a straight line, and weighted averaging spares the peaks."""
from __future__ import annotations

import numpy as np
import pytest

from src.reduction.saxspoint.integrate import Curve
from src.reduction.saxspoint.merge import MergeOptions, Part, combine, merge_sample


def _curve(q0, q1, n, rel, val=lambda q: 1.0 / q):
    q = np.linspace(q0, q1, n)
    I = np.asarray(val(q), float) * np.ones_like(q)
    r = rel(q) if callable(rel) else np.full(n, rel)
    return Curve(q, I, I * r)


def test_noisy_end_of_the_finer_configuration_is_replaced():
    # SAXS fine bins, error rising steeply at its high-q end; WAXS coarser, steady error
    saxs = Part("SAXS", "Cu", _curve(0.05, 5, 2000, lambda q: 0.01 * np.exp(q)))
    waxs = Part("WAXS", "Cu", _curve(0.3, 15, 500, 0.02))
    c, info = combine([saxs, waxs])
    names = [u["part"] for u in info["used"]]
    assert names == ["SAXS Cu", "WAXS Cu"]                     # one join
    qx = info["used"][1]["q_from"]
    # per unit q: SAXS bins are 4x... narrower; the join is where the two errors per unit q meet (x1.5 finer kept)
    assert 1.0 < qx < 3.5
    assert c.q.max() == pytest.approx(15)


def test_coarser_bins_do_not_win_just_by_being_wide():
    # same information per unit q: 10x wider bins have sqrt(10) lower error per bin
    fine = Part("SAXS", "Cu", _curve(1, 10, 3000, 0.0316))
    coarse = Part("WAXS", "Cu", _curve(1, 10, 300, 0.01))
    c, info = combine([fine, coarse])
    assert [u["part"] for u in info["used"]] == ["SAXS Cu"]   # equal per unit q: the finer one stays


def test_a_gap_is_filled_from_the_next_configuration_and_never_bridged():
    q = np.linspace(1, 10, 1800)
    keep = (q < 4) | (q > 5)                                   # a module gap in WAXS
    waxs = Part("WAXS", "Cu", Curve(q[keep], 1 / q[keep], 0.01 / q[keep]))
    ext = Part("ExtremeWAXS", "Cu", _curve(0.5, 30, 600, 0.02))
    c, info = combine([waxs, ext])
    inside = (c.q > 4.05) & (c.q < 4.95)
    assert inside.sum() > 10                                    # the gap has points ...
    assert np.allclose(c.q[inside], np.intersect1d(c.q[inside], ext.curve.q))   # ... of the other configuration
    c2, _ = combine([waxs, ext], fill_holes=False)
    assert not ((c2.q > 4.05) & (c2.q < 4.95)).any()          # left as a gap: no invented points
    alone, _ = combine([waxs])
    assert not ((alone.q > 4.05) & (alone.q < 4.95)).any()     # one configuration: no straight line across


def test_every_point_is_a_measured_point_in_crossover():
    a = Part("SAXS", "Cu", _curve(0.05, 5, 800, lambda q: 0.01 * (1 + q ** 2)))
    b = Part("WAXS", "Cu", _curve(0.2, 15, 400, 0.03))
    c, _ = combine([a, b])
    for qq, ii in zip(c.q, c.I):
        src = a.curve if np.isin(qq, a.curve.q) else b.curve
        assert np.isin(qq, src.q) and ii == pytest.approx(src.I[np.searchsorted(src.q, qq)])


def test_no_flicker_at_the_crossover():
    rng = np.random.default_rng(0)
    a = Part("SAXS", "Cu", _curve(0.5, 6, 3000, lambda q: 0.02 * (1 + 0.3 * rng.standard_normal(q.size)) ** 2))
    b = Part("WAXS", "Cu", _curve(0.5, 6, 1000, lambda q: 0.0346 * (1 + 0.3 * rng.standard_normal(q.size)) ** 2))
    _, info = combine([a, b], prefer_finer=1.0)
    assert len(info["used"]) <= 3


def test_weighted_spares_peaks_and_averages_smooth_parts():
    q1, q2 = np.linspace(1, 10, 1500), np.linspace(1, 10, 1500)
    peak = lambda q: 1 / q + 5 * np.exp(-0.5 * ((q - 5) / 0.03) ** 2)
    a = Part("SAXS", "Cu", Curve(q1, peak(q1), 0.01 * peak(q1)))
    blur = lambda q: 1 / q + 5 * 0.03 / 0.1 * np.exp(-0.5 * ((q - 5) / 0.1) ** 2)    # same area, wider
    b = Part("WAXS", "Cu", Curve(q2 + 1e-4, blur(q2), 0.01 * blur(q2)))
    c, _ = combine([a, b], overlap="weighted")
    top = np.argmin(abs(c.q - 5))
    assert c.I[top] == pytest.approx(peak(5.0), rel=0.02)     # the peak is not averaged with the blurred one
    c_all, _ = combine([a, b], overlap="weighted", smooth_only=False)
    assert c_all.I[np.argmin(abs(c_all.q - 5))] < 0.8 * peak(5.0)   # without the guard it would be


def test_scale_match_is_opt_in_and_reported():
    a = Part("WAXS", "Cu", _curve(1, 10, 1000, 0.01))
    b = Part("ExtremeWAXS", "Cu", _curve(2, 30, 400, 0.01, val=lambda q: 0.9 / q))
    out = merge_sample([a, b], MergeOptions(mode="single"))
    assert any("0.900" in f or "1.111" in f for f in out["SWAXS"][1]["flags"])     # reported, not changed
    out = merge_sample([a, b], MergeOptions(mode="single", scale="match"))
    c, info = out["SWAXS"]
    assert info["scaled"]["ExtremeWAXS Cu"] == pytest.approx(1 / 0.9, rel=1e-3)
    assert np.allclose(c.I * c.q, 1.0, rtol=1e-3)
    assert any("scaled x 1.111" in f for f in info["flags"])
