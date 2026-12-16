"""Ni fluorescence in the Mo data, and the join level when peaks sit at the join (December 2026)."""
from __future__ import annotations

import numpy as np

from src.reduction.saxspoint.integrate import Curve
from src.reduction.saxspoint.merge import MergeOptions, Part, join_window_ok, merge_sample


def _curve(q, I, rel=0.01):
    return Curve(q, I, rel * np.abs(I) + 1e-6, {})


def test_elements_mo_excites_and_cu_does_not():
    from src.reduction.saxspoint.fluorescence import excited_elements
    assert any(e.startswith("Ni") for e in excited_elements("NiO0.1Si15AlO38"))
    assert excited_elements("Si15AlO37.93H12.86") == []                       # FAU: nothing
    assert excited_elements("SiO2") == []
    assert excited_elements("not a formula ###") == []


def test_flat_offset_is_found_and_subtracted_by_the_pipeline(tmp_path):
    from src.reduction.saxspoint.fluorescence import flat_offset
    from src.reduction.saxspoint.pipeline import PipelineSettings, SaxspointPipeline
    q = np.linspace(1.5, 38, 1500); qm = np.linspace(2.6, 80, 1500)
    f = lambda x: 5 / (1 + x ** 2) + 0.05                                   # noqa: E731
    cu = _curve(q, f(q)); mo = _curve(qm, f(qm) + 0.02)                    # Mo: a flat extra level of 0.02
    r = flat_offset(cu, mo, q_hi=33.0)
    assert abs(r["offset"] - 0.02) < 0.002 and r["q_lo"] >= 0.6 * 33 - 1e-6
    s = PipelineSettings(data_directory=str(tmp_path), project_root=str(tmp_path), composition="NiO0.1Si15AlO38",
                         merge=MergeOptions(join_q=(33.0,)))
    pipe = SaxspointPipeline(s)
    parts = [Part("ExtremeWAXS", "Cu", cu, {"sdd_stored_mm": 59}), Part("ExtremeWAXS", "Mo", mo, {"sdd_stored_mm": 59})]
    out = pipe._fluorescence("NiFAU_D1", parts)
    m = next(p for p in out if p.source == "Mo")
    assert m.meta["fluorescence"]["applied"] and abs(np.median(m.curve.I - f(qm)) ) < 0.003
    s.fluorescence = "off"
    assert not next(p for p in pipe._fluorescence("NiFAU_D1", parts) if p.source == "Mo").meta["fluorescence"]["applied"]
    s.fluorescence = "auto"; s.composition = "SiO2"                        # nothing Mo excites: left alone
    assert not next(p for p in pipe._fluorescence("SiO2_D3", parts) if p.source == "Mo").meta["fluorescence"]["applied"]


def test_peaks_or_a_cut_window_at_the_join_are_not_used_for_the_level():
    q = np.linspace(2, 16, 1400); qb = np.linspace(5, 40, 1400)
    peaks = lambda x, w: sum(np.exp(-0.5 * ((x - c) / w) ** 2) for c in (13.4, 14.0, 14.6, 15.2, 15.8))   # noqa: E731
    base = lambda x: 1 / x ** 2                                               # noqa: E731
    a = Part("WAXS", "Cu", _curve(q, base(q) * (1 + 3 * peaks(q, 0.03))), {"sdd_stored_mm": 478})       # sharp
    b = Part("ExtremeWAXS", "Cu", _curve(qb, base(qb) * (1 + 3 * peaks(qb, 0.12)) / 0.9), {"sdd_stored_mm": 59})  # broad, x 1/0.9
    ok, why = join_window_ok(a.curve, b.curve, 15.0)
    assert not ok and why
    c, info = merge_sample([a, b], MergeOptions(mode="single", scale="match", join_q=(15.0,), reliable_rel=0.15,
                                                end_trim=0.03))["SWAXS"]
    j = info["joins"][0]
    assert abs(j["scale"] - 0.9) < 0.06, j                                  # not the peak flank's value
    assert not j["how"].startswith("ratio round the join"), j
