"""Merge the configurations of one sample (distances, sources) and split the q range.

Default (mockup v23, step 8): SAXS and WAXS split at q = 7 nm^-1; Mo kept as its own file.

Overlaps: by default the finest configuration (longest distance, smallest q step) is used
wherever it has data, and a coarser one only beyond it ("finest"). On the reference zeolites
the configurations do not see the same thing in their overlaps: Bragg peaks at a different
resolution, and Extreme WAXS a thinner spot of the sample (T 0.46 vs 0.37 for FAU), so
averaging them would blur the peaks and mix two thicknesses. The SAXSanalysis way
(SAXSanalysis 8.4), a point-by-point average with weights proportional to the normalisation
factor (= I / sigma^2 for counting errors) or 1 / sigma^2, is ``overlap="weighted"``.
Either way a scale mismatch in an overlap is reported, never corrected.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .integrate import Curve


@dataclass
class MergeOptions:
    mode: str = "split"            # split / ranges / msplit / single / sdd / source / separate
    split_bounds: tuple = (7.0,)   # for 'msplit': q edges (nm^-1) where the ONE merged curve is cut
    keep_full: bool = True         # for 'msplit': also keep the merged curve itself (in Reduction/extra/)
    q_bounds: tuple = (2.0, 7.0, 20.0)   # for 'ranges': edges between the output files
    sdd_ranges: tuple = ((1000, 2000), (300, 600), (50, 120))   # for 'sddr' (mm): merged within each range
    late: str = "rewrite"          # rewrite (when a later configuration arrives) / wait (for the protocol's distances)
    wait_configs_s: float = 7200.0
    q_split: float = 7.0           # nm^-1
    mo: str = "own"                # own / merge (with Cu)
    overlap: str = "finest"        # finest / weighted
    weights: str = "F"             # for weighted: F (= I/sigma^2) / iv (1/sigma^2)
    overlap_limit: float = 0.10    # flag when the median overlap ratio is off by more


@dataclass
class Part:
    """One configuration's curve, with what it is."""
    config: str                    # SAXS / WAXS / ExtremeWAXS
    source: str                    # Cu / Mo
    curve: Curve
    meta: dict = field(default_factory=dict)

    @property
    def step(self) -> float:
        d = np.diff(self.curve.q)
        return float(np.median(d)) if d.size else np.inf


def _weights(I, s, how):
    with np.errstate(divide="ignore", invalid="ignore"):
        w = (np.abs(I) / s ** 2) if how == "F" else (1.0 / s ** 2)
    return np.where(np.isfinite(w) & (s > 0), w, 0.0)


def overlap_ratio(a: Curve, b: Curve) -> float | None:
    """Median of a / b over the q range both cover (None without overlap)."""
    lo, hi = max(a.q.min(), b.q.min()), min(a.q.max(), b.q.max())
    if hi <= lo:
        return None
    sel = (a.q >= lo) & (a.q <= hi)
    if sel.sum() < 5:
        return None
    r = a.I[sel] / np.interp(a.q[sel], b.q, b.I)
    r = r[np.isfinite(r) & (r > 0)]
    return float(np.median(r)) if r.size else None


def combine(parts: list[Part], q_lo: float = -np.inf, q_hi: float = np.inf, weights: str = "F",
            overlap: str = "finest") -> tuple[Curve, dict]:
    """Combine curves over [q_lo, q_hi). The grid is each curve's own points where it is the
    finest curve present (the longest distance first), so no point is invented where a finer
    measurement exists; overlapping curves are interpolated onto that grid and weighted."""
    parts = [p for p in parts if p.curve.q.size and p.curve.q.max() >= q_lo and p.curve.q.min() < q_hi]
    if not parts:
        return Curve(np.array([]), np.array([]), np.array([]), {}), {"parts": []}
    parts = sorted(parts, key=lambda p: p.step)
    grid, covered = [], []
    for p in parts:
        q = p.curve.q[(p.curve.q >= q_lo) & (p.curve.q < q_hi)]
        for lo, hi in covered:
            q = q[(q < lo) | (q > hi)]
        if q.size:
            grid.append(q)
            covered.append((p.curve.q.min(), p.curve.q.max()))
    g = np.unique(np.concatenate(grid)) if grid else np.array([])
    num = np.zeros_like(g); den = np.zeros_like(g); var = np.zeros_like(g)
    for p in parts:
        c = p.curve
        inside = (g >= c.q.min()) & (g <= c.q.max())
        if overlap == "finest":
            inside &= ~(den > 0)          # parts are finest first: keep what a finer one gave
        I = np.interp(g, c.q, c.I); s = np.interp(g, c.q, c.sigma)
        w = np.where(inside, _weights(I, s, weights) if overlap == "weighted" else 1.0, 0.0)
        w = np.where(inside & (s > 0) & np.isfinite(s), w, 0.0)
        num += w * I; den += w; var += (w * s) ** 2
    ok = den > 0
    out = Curve(g[ok], num[ok] / den[ok], np.sqrt(var[ok]) / den[ok], {})
    ratios = []
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            r = overlap_ratio(parts[i].curve, parts[j].curve)
            if r is not None:
                ratios.append({"a": f"{parts[i].config} {parts[i].source}", "b": f"{parts[j].config} {parts[j].source}",
                               "ratio": round(r, 4)})
    return out, {"parts": [f"{p.config} {p.source}" for p in parts], "overlaps": ratios}


def merge_sample(parts: list[Part], opt: MergeOptions = MergeOptions()) -> dict[str, tuple[Curve, dict]]:
    """Output name tag -> (curve, info). Tags: SAXS, WAXS, Mo_WAXS, SWAXS, or one per part."""
    cu = [p for p in parts if p.source == "Cu" or opt.mo == "merge"]
    mo = [p for p in parts if p.source == "Mo" and opt.mo == "own"]
    out: dict[str, tuple[Curve, dict]] = {}
    if opt.mode == "separate":
        for p in parts:
            out[f"{p.config}_{p.source}"] = (p.curve, {"parts": [f"{p.config} {p.source}"], "overlaps": []})
        return out
    if opt.mode == "sdd":
        by = {}
        for p in parts:
            by.setdefault(p.meta.get("sdd_stored_mm") and int(round(p.meta["sdd_stored_mm"])) or p.config, []).append(p)
        for d, ps in by.items():
            out[f"{d}mm" if isinstance(d, int) else str(d)] = combine(ps, weights=opt.weights, overlap=opt.overlap)
        return _flag(out, opt)
    if opt.mode == "sddr":
        for lo, hi in opt.sdd_ranges:
            ps = [p for p in parts if lo <= (p.meta.get("sdd_stored_mm") or 0) <= hi]
            if ps:
                out[f"sdd{int(lo)}-{int(hi)}"] = combine(ps, weights=opt.weights, overlap=opt.overlap)
        return _flag(out, opt)
    if opt.mode == "source":
        for src in ("Cu", "Mo"):
            ps = [p for p in parts if p.source == src]
            if ps:
                out[src] = combine(ps, weights=opt.weights, overlap=opt.overlap)
        return _flag(out, opt)
    if opt.mode == "ranges":
        edges = [-np.inf] + sorted(float(b) for b in opt.q_bounds) + [np.inf]
        for i in range(len(edges) - 1):
            c = combine(cu, q_lo=edges[i], q_hi=edges[i + 1], weights=opt.weights, overlap=opt.overlap)
            if c[0].q.size:
                det = "SAXS" if edges[i + 1] <= opt.q_split else "WAXS"
                out[f"q{i}_{det}"] = c
        if mo:
            out["Mo_WAXS"] = combine(mo, weights=opt.weights, overlap=opt.overlap)
        return _flag(out, opt)
    if opt.mode == "msplit":
        # merge first: one curve over the whole q range, then cut that curve at the given q values.
        # A point belongs to [edge_i, edge_i+1); with one edge the files are the usual SAXS / WAXS
        # pair. With the point-by-point merge in combine() the numbers equal 'split' / 'ranges'
        # (a merged point depends only on the configurations at that q); this mode fixes the order
        # and keeps the merged curve, so a future range-dependent step cannot change it.
        if cu:
            full, info = combine(cu, weights=opt.weights, overlap=opt.overlap)
            edges = [-np.inf] + sorted(float(b) for b in opt.split_bounds) + [np.inf]
            n = len(edges) - 1
            for i in range(n):
                sel = (full.q >= edges[i]) & (full.q < edges[i + 1])
                if not sel.any():
                    continue
                det = "SAXS" if edges[i + 1] <= opt.q_split or (n == 2 and i == 0) else "WAXS"
                tag = det if n == 2 else f"q{i}_{det}"
                out[tag] = (Curve(full.q[sel], full.I[sel], full.sigma[sel], {}),
                            {**info, "cut": [None if np.isinf(edges[i]) else edges[i],
                                             None if np.isinf(edges[i + 1]) else edges[i + 1]]})
            if opt.keep_full:
                out["full"] = (full, {**info, "cut": None})
        if mo:
            out["Mo_WAXS"] = combine(mo, weights=opt.weights, overlap=opt.overlap)
        return _flag(out, opt)
    if opt.mode == "single":
        if cu:
            out["SWAXS"] = combine(cu, weights=opt.weights, overlap=opt.overlap)
    else:
        if cu:
            s = combine(cu, q_hi=opt.q_split, weights=opt.weights, overlap=opt.overlap)
            w = combine(cu, q_lo=opt.q_split, weights=opt.weights, overlap=opt.overlap)
            if s[0].q.size:
                out["SAXS"] = s
            if w[0].q.size:
                out["WAXS"] = w
    if mo:
        out["Mo_WAXS"] = combine(mo, weights=opt.weights, overlap=opt.overlap)
    return _flag(out, opt)


def _flag(out, opt):
    for tag, (c, info) in out.items():
        info["flags"] = [f"overlap {o['a']} / {o['b']} = {o['ratio']:.3f}" for o in info.get("overlaps", [])
                         if abs(o["ratio"] - 1) > opt.overlap_limit]
    return out
