"""Step 8 for BL 1-5: K, the factor from the reduction's scale (per sr per transmitted beam) to cm^-1, from a
primary standard measured in the run, as on the SAXSpoint 700 (``saxspoint.extras``):

* water: K = dSigma/dOmega(water) / [(I_water - I_empty capillary) / d] over a flat q range (Orthaber 2000:
  0.01632 cm^-1 at 20 C, scaled with T and the compressibility);
* glassy carbon (NIST SRM 3600): K = median of certified / [(I_GC - I_empty beam) / d] over the q both cover.

Each measurement is combined as steps 7-9 would (frames and positions, outliers, frames left out by hand), on the
SAXS detector (the q of both standards); thanks to the per-steradian scale (step 5) the same K holds for WAXS.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import inspect as bl15_inspect
from . import post


def measurement_curve(exp, project_root: Path, sample: str, det: str = "SAXS"):
    """(q, I, sigma) of one measurement, combined as in steps 7-9."""
    by = bl15_inspect._groups(exp).get(sample) or {}
    items = by.get(det) or []
    if not items:
        raise ValueError(f"{sample}: no reduced {det} frames (Run & monitor first)")
    opt = post.settings(exp.bl)
    out = set((post.load_exclusions(Path(project_root)).get(sample) or {}).get("frames") or [])
    m = post.Measurement(sample, det)
    for f, sc in items:
        if post.frame_stem(f, det) in out:
            continue
        q, I, s = post.read_dat(f)
        m.frames.append(post.Frame(f, q, I, s, None, sc.name.position_key))
    if not m.frames:
        raise ValueError(f"{sample}: every frame is left out")
    post.combine(m, float(opt["outlier_k"]), float(opt["outlier_min"]), bool(opt["positions"]))
    ok = np.isfinite(m.I)
    return m.q[ok], m.I[ok], m.s[ok]


def k_from_standard(exp, project_root: Path, kind: str, standard: str, empty: str, thickness_mm: float,
                    temp_C: float = 20.0, certified: str = "", q_range=(1.0, 2.4), expected: float | None = None) -> dict:
    from ..saxspoint.extras import absolute_factor, glassy_carbon_factor   # noqa: PLC0415
    if not thickness_mm or thickness_mm <= 0:
        raise ValueError("give the thickness (capillary inner diameter, or the plate thickness) in mm")
    to_nm = {"q_nm^-1": 1.0, "q_A^-1": 10.0}.get(exp.unit)
    if to_nm is None:
        raise ValueError("the absolute-scale check needs q units (step 6, Unit)")
    qs, Is, _ = measurement_curve(exp, project_root, standard)
    qe, Ie, _ = measurement_curve(exp, project_root, empty)
    qs, qe = qs * to_nm, qe * to_nm
    if kind == "water":
        r = absolute_factor(qs, Is, qe, Ie, float(thickness_mm), float(temp_C), tuple(q_range))
        if expected and r.get("plateau_rel_per_cm"):
            r["expected_cm-1"] = float(expected)
            r["K"] = r["expected_cm-1"] / r["plateau_rel_per_cm"]
        r["warn"] = (r.get("flatness") or 0) > 0.05
    elif kind == "gc":
        if not certified or not Path(certified).is_file():
            raise ValueError("give the certified glassy-carbon curve (.csv: q in nm^-1, dSigma/dOmega in cm^-1)")
        net = Is - np.interp(qs, qe, Ie, left=np.nan, right=np.nan)
        ok = np.isfinite(net) & (net > 0)
        r = glassy_carbon_factor(qs[ok], net[ok] / (float(thickness_mm) / 10.0), certified)
        r["warn"] = (r.get("spread") or 0) > 0.05
    else:
        raise ValueError(f"unknown standard {kind!r}: water or gc")
    r.update({"standard": standard, "empty": empty, "kind": kind, "thickness_mm": float(thickness_mm)})
    return r
