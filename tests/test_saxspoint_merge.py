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
    assert any("+11 %" in f and "not corrected" in f for f in out["SWAXS"][1]["flags"])     # reported, not changed
    out = merge_sample([a, b], MergeOptions(mode="single", scale="match"))
    c, info = out["SWAXS"]
    assert info["scaled"]["ExtremeWAXS Cu"] == pytest.approx(1 / 0.9, rel=1e-3)
    assert np.allclose(c.I * c.q, 1.0, rtol=1e-3)
    assert any("+11 %" in f and "corrected by scale to match" in f for f in info["flags"])
    assert not any(f.startswith("overlap ") for f in info["flags"])      # pair ratios: header only


def test_one_range_per_configuration_in_order_of_distance_then_source():
    """Bragg peaks: the finer configuration has the lower error on the peaks, the coarser between
    them. Still one switch per pair, in order SAXS -> WAXS -> Extreme WAXS Cu -> Extreme WAXS Mo."""
    def peaks(q):
        return 0.1 + sum(np.exp(-0.5 * ((q - c) / 0.05) ** 2) for c in (5.6, 6.3, 7.0))
    q1 = np.linspace(0.05, 5.0, 1500); q2 = np.linspace(0.3, 12, 1500); q3 = np.linspace(1, 30, 500); q4 = np.linspace(2, 60, 400)
    saxs = Part("SAXS", "Cu", Curve(q1, 1 / q1, 0.01 / q1 * np.exp(q1 / 2)), {"sdd_stored_mm": 1598})
    # WAXS: good, except in two narrow windows between the peaks where it is 4x noisier than
    # Extreme WAXS (point by point the old rule switched there); its error grows past q = 10
    rel = 0.005 * np.ones_like(q2)
    rel[((q2 > 5.8) & (q2 < 6.1)) | ((q2 > 6.5) & (q2 < 6.8))] = 0.02
    rel[q2 > 10] = 0.05
    waxs = Part("WAXS", "Cu", Curve(q2, peaks(q2), rel * peaks(q2)), {"sdd_stored_mm": 478})
    ext = Part("ExtremeWAXS", "Cu", Curve(q3, peaks(q3), 0.003 * peaks(q3)), {"sdd_stored_mm": 59})
    mo = Part("ExtremeWAXS", "Mo", Curve(q4, peaks(q4), 0.002 * np.ones_like(q4)), {"sdd_stored_mm": 59})
    c, info = combine([mo, ext, waxs, saxs])                         # any order in
    names = [u["part"] for u in info["used"]]
    assert names == ["SAXS Cu", "WAXS Cu", "ExtremeWAXS Cu", "ExtremeWAXS Mo"]
    assert np.all(np.diff(c.q) > 0)
    w = next(u for u in info["used"] if u["part"] == "WAXS Cu")
    assert w["q_from"] < 5.6 and w["q_to"] > 7.0                      # every peak from WAXS alone


def test_a_gap_is_still_filled_inside_the_range():
    q = np.linspace(1, 10, 1800)
    keep = (q < 4) | (q > 5)
    waxs = Part("WAXS", "Cu", Curve(q[keep], 1 / q[keep], 0.001 / q[keep]), {"sdd_stored_mm": 478})
    ext = Part("ExtremeWAXS", "Cu", Curve(np.linspace(0.5, 30, 600), 1 / np.linspace(0.5, 30, 600), 0.02 / np.linspace(0.5, 30, 600)),
               {"sdd_stored_mm": 59})
    c, info = combine([waxs, ext])
    names = [u["part"] for u in info["used"]]
    # below q = 1 only Extreme WAXS has data; then WAXS, Extreme WAXS in its gap only, WAXS again
    assert names[:4] == ["ExtremeWAXS Cu", "WAXS Cu", "ExtremeWAXS Cu", "WAXS Cu"]
    gap = info["used"][2]
    assert gap["q_from"] > 3.9 and gap["q_to"] < 5.1
    assert ((c.q > 4.05) & (c.q < 4.95)).sum() > 5


def test_any_second_source_gets_its_own_file():
    q = np.linspace(0.1, 10, 300)
    cu = Part("WAXS", "Cu", Curve(q, 1 / q, 0.01 / q), {"sdd_stored_mm": 478})
    ag = Part("ExtremeWAXS", "Ag", Curve(q * 3, 1 / q, 0.01 / q), {"sdd_stored_mm": 59})
    out = merge_sample([cu, ag], MergeOptions(mode="single"))
    assert set(out) == {"SWAXS", "Ag_WAXS"}
    only_ag = merge_sample([ag], MergeOptions(mode="single"))             # no Cu: the measured source is the main one
    assert set(only_ag) == {"SWAXS"}


def test_scale_match_is_local_at_the_hand_over_so_there_is_no_step():
    """The ratio of two configurations changes with q (here 0.75 at low q to 0.9 at the join): one
    median over the whole overlap leaves a step at the join; the factor taken at the join does not."""
    from src.reduction.saxspoint.merge import MergeOptions, Part, merge_sample   # noqa: PLC0415
    from src.reduction.saxspoint.integrate import Curve                          # noqa: PLC0415
    qa = np.linspace(0.2, 15, 1500); qb = np.linspace(2, 90, 1500)
    f = lambda q: 1 / (1 + q) + 0.05                                              # noqa: E731
    ratio = lambda q: 0.75 + 0.15 * np.clip((q - 2) / 13, 0, 1)                  # noqa: E731
    a = Part("WAXS", "Cu", Curve(qa, f(qa), 0.002 * f(qa)), {"sdd_stored_mm": 478})
    b = Part("ExtremeWAXS", "Mo", Curve(qb, f(qb) / ratio(qb), 0.004 * f(qb)), {"sdd_stored_mm": 59})
    c, info = merge_sample([a, b], MergeOptions(mode="single", mo="merge", scale="match"))["SWAXS"]
    j = info["used"][1]["q_from"]
    left, right = c.I[(c.q < j)][-5:].mean(), c.I[(c.q >= j)][:5].mean()
    assert abs(right / left - 1) < 0.02, (j, left, right, info["scaled"])


def test_the_outer_end_of_a_configuration_is_left_to_the_next_one():
    from src.reduction.saxspoint.merge import MergeOptions, Part, merge_sample   # noqa: PLC0415
    from src.reduction.saxspoint.integrate import Curve                          # noqa: PLC0415
    qa = np.linspace(0.2, 15, 1500); qb = np.linspace(2, 90, 1500)
    Ia = 1 / (1 + qa); Ia[qa > 14.6] *= 1.3                                       # corner pixels reading high
    a = Part("WAXS", "Cu", Curve(qa, Ia, 0.001 * Ia), {"sdd_stored_mm": 478})
    b = Part("ExtremeWAXS", "Cu", Curve(qb, 1 / (1 + qb), 0.01 / (1 + qb)), {"sdd_stored_mm": 59})
    c, info = merge_sample([a, b], MergeOptions(mode="single"))["SWAXS"]
    assert info["used"][0]["q_to"] <= 15 * 0.97 + 1e-6
    assert np.allclose(c.I[(c.q > 14.6) & (c.q < 15)], 1 / (1 + c.q[(c.q > 14.6) & (c.q < 15)]), rtol=1e-6)


def test_waxs_is_used_to_its_end_before_extreme_waxs():
    from src.reduction.saxspoint.merge import MergeOptions, Part, merge_sample   # noqa: PLC0415
    from src.reduction.saxspoint.integrate import Curve                          # noqa: PLC0415
    qa = np.linspace(0.2, 15, 1500); qb = np.linspace(2, 90, 1500)
    a = Part("WAXS", "Cu", Curve(qa, 1 / (1 + qa), 0.05 / (1 + qa)), {"sdd_stored_mm": 478})   # noisier
    b = Part("ExtremeWAXS", "Cu", Curve(qb, 1 / (1 + qb), 0.001 / (1 + qb)), {"sdd_stored_mm": 59})
    used = merge_sample([a, b], MergeOptions(mode="single"))["SWAXS"][1]["used"]
    assert used[0]["part"] == "WAXS Cu" and used[0]["q_to"] >= 15 * 0.97 - 0.02
    used = merge_sample([a, b], MergeOptions(mode="single", use_to_end=()))["SWAXS"][1]["used"]
    assert used[0]["q_to"] < 10                                       # by error alone the quieter one takes over early


def _p(cfg, src, q0, q1, sdd, f=lambda q: 1 / (1 + q), rel=0.01, n=1500):
    from src.reduction.saxspoint.merge import Part                      # noqa: PLC0415
    from src.reduction.saxspoint.integrate import Curve                 # noqa: PLC0415
    q = np.linspace(q0, q1, n)
    return Part(cfg, src, Curve(q, f(q), rel * f(q)), {"sdd_stored_mm": sdd})


def test_long_to_short_distance_cu_before_mo_each_to_its_reliable_end_no_steps():
    from src.reduction.saxspoint.merge import MergeOptions, merge_sample  # noqa: PLC0415
    cut = lambda q: 1 / (1 + q) * np.where(q > 35, 0.4, 1.0)          # noqa: E731  (Cu falls at its holder edge)
    parts = [_p("SAXS", "Cu", 0.06, 4.8, 1597.87), _p("WAXS", "Cu", 0.2, 15.1, 478.34),
             _p("ExtremeWAXS", "Cu", 1.2, 44.5, 58.83999, f=cut), _p("ExtremeWAXS", "Mo", 2.6, 96.3, 58.84001)]
    c, info = merge_sample(parts, MergeOptions(mode="single", mo="merge", scale="match"))["SWAXS"]
    names = [u["part"] for u in info["used"]]
    assert names == ["SAXS Cu", "WAXS Cu", "ExtremeWAXS Cu", "ExtremeWAXS Mo"], names
    ew = info["used"][2]
    assert ew["q_from"] > 14 and 30 < ew["q_to"] <= 35.5            # Cu to its reliable end, before its fall
    for u in info["used"][1:]:
        j = u["q_from"]
        a, b = c.I[c.q < j][-3:].mean() * (1 + c.q[c.q < j][-3:].mean()), c.I[c.q >= j][:3].mean() * (1 + c.q[c.q >= j][:3].mean())
        assert abs(b / a - 1) < 0.02, (u, a, b)


def test_the_noisy_tail_of_the_last_configuration_is_left_out():
    from src.reduction.saxspoint.merge import MergeOptions, merge_sample  # noqa: PLC0415
    a = _p("WAXS", "Cu", 0.2, 15.1, 478)
    b = _p("ExtremeWAXS", "Mo", 2.6, 96.3, 59)
    b.curve.sigma[b.curve.q > 82] = 2 * b.curve.I[b.curve.q > 82]        # 200 % errors at the top
    c, _ = merge_sample([a, b], MergeOptions(mode="single", mo="merge"))["SWAXS"]
    assert 80 < c.q.max() <= 83


def test_join_never_on_a_peak():
    """A Bragg peak at the end of the finer configuration goes whole to the next one: the join moves to the
    valley before it (FAU 14.6 nm^-1 was cut at its top: sharp WAXS left, broad Extreme WAXS right)."""
    import numpy as np
    from src.reduction.saxspoint.integrate import Curve
    from src.reduction.saxspoint.merge import Part, combine
    qa = np.linspace(2, 10.15, 700)
    qb = np.linspace(5, 30, 600)
    sharp = lambda q: 1 / q ** 2 + 0.05 * np.exp(-0.5 * ((q - 10.0) / 0.05) ** 2) + 0.03 * np.exp(-0.5 * ((q - 8.0) / 0.05) ** 2)
    broad = lambda q: 1 / q ** 2 + 0.05 * 0.05 / 0.15 * np.exp(-0.5 * ((q - 10.0) / 0.15) ** 2) + 0.03 / 3 * np.exp(-0.5 * ((q - 8.0) / 0.15) ** 2)
    rng = np.random.default_rng(0)
    Ia, Ib = sharp(qa), broad(qb)
    A = Part("WAXS", "Cu", Curve(qa, Ia * (1 + 0.003 * rng.standard_normal(qa.size)), Ia * 0.003, {}), {"sdd_stored_mm": 478})
    B = Part("ExtremeWAXS", "Cu", Curve(qb, Ib * (1 + 0.003 * rng.standard_normal(qb.size)), Ib * 0.003, {}), {"sdd_stored_mm": 59})
    c, info = combine([A, B], use_to_end=("*",))
    join = info["used"][0]["q_to"]
    assert 8.2 < join < 9.85, join                    # in the valley between the 8 and 10 peaks, not on the 10 one
    assert info["used"][1]["part"] == "ExtremeWAXS Cu"


def test_join_at_the_operators_q_without_a_step():
    """merge.join_q: the hand-over is at the q the operator gives (the finer one used up to it, past its automatic
    end), and with scale match the level is matched at that join (6 % window): no step."""
    import numpy as np
    from src.reduction.saxspoint.integrate import Curve
    from src.reduction.saxspoint.merge import Part, combine
    qa = np.linspace(2, 16, 800)
    qb = np.linspace(5, 40, 700)
    Ia = 1 / qa ** 2
    Ib = 1.3 / qb ** 2 * (1 + 0.02 * (qb - 15))       # another level and a slightly other shape (Extreme WAXS)
    A = Part("WAXS", "Cu", Curve(qa, Ia, Ia * 0.002, {}), {"sdd_stored_mm": 478})
    B = Part("ExtremeWAXS", "Cu", Curve(qb, Ib, Ib * 0.002, {}), {"sdd_stored_mm": 59})
    c, info = combine([A, B], use_to_end=("*",), end_trim=0.03, reliable_rel=0.15, scale="match", join_q=(15.0,))
    assert info["used"][0]["q_to"] <= 15.0 < info["used"][1]["q_from"] and info["used"][0]["q_to"] > 14.9
    assert info["joins_given"] == [15.0]
    j = np.searchsorted(c.q, 15.0)
    step = c.I[j] / c.I[j - 1] / ((c.q[j - 1] / c.q[j]) ** 2)
    assert abs(step - 1) < 0.01, step                  # matched at the join


def _pair(scale=1.0, offset=0.0, qb0=5.0):
    qa = np.linspace(2, 16, 800)
    qb = np.linspace(qb0, 40, 700)
    Ia = 1 / qa ** 2 + 0.001
    Ib = (1 / qb ** 2 + 0.001 - offset) / scale         # the next configuration: a ≈ scale·b + offset
    A = Part("WAXS", "Cu", Curve(qa, Ia, Ia * 0.002, {}), {"sdd_stored_mm": 478})
    B = Part("ExtremeWAXS", "Cu", Curve(qb, Ib, Ib * 0.002, {}), {"sdd_stored_mm": 59})
    return A, B


def test_fit_over_the_overlap_finds_scale_and_background():
    """match_over "fit" (Irena / NIST): weighted least squares over the overlap; with fit_background a flat offset too."""
    A, B = _pair(scale=1.25, offset=0.002)
    _, info = combine([A, B], use_to_end=("*",), end_trim=0.03, reliable_rel=0.15, scale="match",
                      match_over="fit", fit_background=True)
    j = info["joins"][0]
    assert abs(j["scale"] - 1.25) < 0.01 and abs(j["offset"] - 0.002) < 2e-4, j
    assert j["how"].startswith("fit") and j["width"] > 5
    _, info = combine([A, B], use_to_end=("*",), end_trim=0.03, reliable_rel=0.15, scale="match", match_over="fit")
    assert info["joins"][0]["offset"] == 0.0 and "offsets" in info and not info["offsets"]


def test_absolute_scale_kept_but_factor_reported_and_flagged():
    """scale "none" (keep the absolute scale): nothing rescaled, the factor still measured, and a level difference
    over overlap_limit or an overlap narrower than min_overlap flagged."""
    A, B = _pair(scale=1.3, qb0=15.0)
    opt = MergeOptions(mode="single", scale="none", match_over="fit", min_overlap=1.0)
    c, info = merge_sample([A, B], opt)["SWAXS"]
    j = info["joins"][0]
    assert abs(j["scale"] - 1.3) < 0.02 and "not applied" in j["how"]
    assert not info["scaled"]
    assert any("levels differ by +30 %" in f for f in info["flags"]), info["flags"]
    assert any("overlap only" in f for f in info["flags"]), info["flags"]


def test_old_overlap_setting_reads_as_fit():
    assert MergeOptions(match_over="overlap").match_over == "fit"


def test_fit_width_limits_the_fit_to_round_the_join():
    """fit_width: the fit only within ± that fraction of q round the join (0 = the whole overlap), so a level that
    changes across the overlap is matched where the curves meet."""
    qa = np.linspace(2, 16, 800)
    qb = np.linspace(5, 40, 700)
    Ia = 1 / qa ** 2
    Ib = 1 / qb ** 2 / (1 + 0.03 * (qb - 15))          # the ratio drifts across the overlap: 1 at q = 15
    A = Part("WAXS", "Cu", Curve(qa, Ia, Ia * 0.002, {}), {"sdd_stored_mm": 478})
    B = Part("ExtremeWAXS", "Cu", Curve(qb, Ib, Ib * 0.002, {}), {"sdd_stored_mm": 59})
    kw = dict(use_to_end=("*",), end_trim=0.0, reliable_rel=0.0, scale="match", match_over="fit", join_q=(15.0,))
    near = combine([A, B], fit_width=0.05, **kw)[1]["joins"][0]
    whole = combine([A, B], fit_width=0.0, **kw)[1]["joins"][0]
    assert abs(near["scale"] - 1) < abs(whole["scale"] - 1), (near, whole)
    assert "±5 %" in near["how"] and "whole overlap" in whole["how"]
    assert MergeOptions().fit_width == 0.20
