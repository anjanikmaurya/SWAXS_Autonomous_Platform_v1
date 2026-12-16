"""Merge the configurations of one sample (distances, sources) and split the q range.

Default (mockup v23, step 8): SAXS and WAXS split at q = 7 nm^-1; Mo kept as its own file.

Overlaps (``overlap``), decided point by point on each configuration's own q points:

* ``crossover`` (default, December 2026): the configurations in order of distance (longest first),
  then source (Cu before Mo), each over one contiguous q range: the hand-over from one to the next is
  the single split of their shared range with the lowest total error (relative error per unit q,
  sigma / I x sqrt(bin width), smoothed along the curve), so a configuration is never used again after
  the next one took over (point by point it switched back and forth at Bragg peaks, mixing
  resolutions on one peak). The finer one is preferred by ``prefer_finer``; a finer one (longer distance) is kept while
  its error is within ``prefer_finer`` x the best. Each point comes from one measurement, so Bragg
  peaks keep their resolution, the noisy end of a configuration (corner bins, beamstop edge) is
  replaced by the next one, and the joins are at the crossovers, which are logged.
  A join is never on a peak (December 2026): two configurations resolve a Bragg peak differently, so a
  join on its top or a flank would draw half of it at each resolution. When the hand-over falls on a peak of
  the finer configuration (seen on its whole curve, also beyond its cut end), or just before one, it moves
  back up to that peak's top and down to the valley before it (at most 30 % in q): every peak comes whole from
  one configuration. FAU's 14.6 nm^-1 peak was cut at its top; MFI, MOR, NiFAU joins moved too.
  At one distance (Cu then Mo) Cu ends where it departs from Mo by more than 12 % (its holder edge; 30 %
  between distances): the Cu / Mo joins of BEA, SiO2, NiMOR had a step.
* ``finest``: the finest configuration wherever it has data (before December 2026 the default).
* ``weighted``: SAXSanalysis 8.4, a point-by-point average with weights F (= I / sigma^2 for
  counting errors) or 1 / sigma^2; with ``weighted_smooth_only`` only where the curve is smooth,
  and the crossover choice on peaks (averaging two resolutions blurs them).

A configuration covers a q only where it has points nearby: inside its own gaps (detector module
gaps, a masked holder shadow) the next configuration is used, never a straight line across the
gap. For finest and weighted, points noisier than ``trim`` x the best other configuration at that
q are dropped. On the reference zeolites the configurations do not see the same thing in their
overlaps (Extreme WAXS a thinner spot: T 0.46 vs 0.37 for FAU); a scale mismatch in an overlap
is reported, never corrected.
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
    overlap: str = "crossover"     # crossover (lowest error wins) / finest / weighted
    prefer_finer: float = 1.5      # crossover: keep the finer configuration while its error is within this x the best
    trim: float = 2.0              # finest / weighted: drop points noisier than this x the best other configuration
    weighted_smooth_only: bool = True   # weighted: average only where the curve is smooth; crossover on peaks
    fill_holes: bool = True        # inside a configuration's gaps, use the next one (else leave the gap)
    scale: str = "none"            # none (report the overlap ratios) / match (scale each to the finer ones)
    use_to_end: tuple = ("*",)     # configurations used to the end of their RELIABLE q range before the next one
                                   #   takes over, whatever the errors ("*" = every one): longest distance first,
                                   #   Cu before Mo at one distance (December 2026; was WAXS only)
    reliable_rel: float = 0.15     # a configuration's reliable range ends where its running relative error
                                   #   (median over 31 points) passes max(this, 3 x its own median), above its
                                   #   median q: the noisy tail (SAXS above ~4.5, Extreme WAXS Cu above ~38 nm^-1)
    end_trim: float = 0.03         # leave out the outer 3 % in q of a configuration where a later one covers it:
                                   #   the panorama corners there have few pixels and read high (WAXS above about 14.7 nm^-1, December 2026)
    when: str = "after"            # after (default since December 2026: each configuration minus its own Blank,
                                   # then merged; also the usual Reduction files) / before (the Background app
                                   # subtracts the merged curve). Without a Blank nothing is subtracted.
    blank: str = "Blank"           # after: the Blank sample's name contains this
    weights: str = "F"             # for weighted: F (= I/sigma^2) / iv (1/sigma^2)
    overlap_limit: float = 0.10    # flag when the median overlap ratio is off by more
    match_over: str = "join"       # scale match, how each factor is found: "fit" = weighted least-squares fit over the whole
                                   #   reliable overlap (Irena "Optimize Overlap", NIST auto-scale; peaks left out);
                                   #   "join" = the ratio over 6 % in q just round each join. "overlap" (before December
                                   #   2026, an integrated ratio) is read as "fit"
    fit_background: bool = False   # fit: also a flat background (offset) of the next configuration, as Irena does: for a
                                   #   leftover constant (air, fluorescence) a scale alone cannot remove
    fit_width: float = 0.20        # fit: only within ± this fraction of q round each join (0.20 = ±20 %, default); 0 = the
                                   #   whole reliable overlap. Widened (x1.5, up to 3 times) when too few points. On
                                   #   Ozge_Anjani ±20 % gave 5.4 / 5.9 / 5.6 % median steps, the whole overlap 6.7 / 8.3 / 8.4 %
    min_overlap: float = 1.0       # warn when two configurations share less than this q range (nm^-1; 0.1 A^-1, the
                                   #   usual minimum for a reliable match)
    join_q: tuple = ()             # the operator's joins (nm^-1), in q order, up to 5 (e.g. 4.5, 15, 35): each replaces the
                                   #   automatic hand-over between the two configurations that both cover it; the finer one
                                   #   is used up to it (also past its automatic end), the next from it. Blank: automatic

    def __post_init__(self):
        if self.match_over == "overlap":                               # before December 2026: now the fit
            self.match_over = "fit"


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


def _rolling_median(x: np.ndarray, n: int) -> np.ndarray:
    if x.size < 3 or n < 3:
        return x
    n = min(n | 1, (x.size // 2) * 2 - 1 if x.size % 2 == 0 else x.size)
    h = n // 2
    xp = np.pad(x, h, mode="edge")
    from numpy.lib.stride_tricks import sliding_window_view               # noqa: PLC0415
    return np.median(sliding_window_view(xp, n), axis=1)


def _qwindow_median(q: np.ndarray, x: np.ndarray, frac: float) -> np.ndarray:
    """Median of x over q +- frac * q: the same q window for every configuration, whatever its bin width."""
    lo = np.searchsorted(q, q * (1 - frac)); hi = np.searchsorted(q, q * (1 + frac), side="right")
    out = np.empty_like(x)
    for i, (a, b) in enumerate(zip(lo, hi)):
        v = x[a:max(b, a + 1)]
        v = v[np.isfinite(v)]
        out[i] = np.median(v) if v.size else np.inf
    return out


class _Cover:
    """Where one curve has data (pointwise), and its smoothed relative error."""

    def __init__(self, c: Curve, gap: float = 2.5, smooth_frac: float = 0.03):
        self.q, self.I, self.s = c.q, c.I, c.sigma
        d = np.diff(self.q)
        self.step = _rolling_median(d, 9) if d.size else d
        # relative error per unit q: sigma / I x sqrt(bin width). Per bin, a coarse configuration
        # always looks better (its bins hold more pixels), so bins of different widths are compared
        # as if both were binned alike (sigma of n merged bins goes as 1 / sqrt(n)).
        w = np.gradient(self.q) if self.q.size > 1 else np.ones_like(self.q)
        with np.errstate(divide="ignore", invalid="ignore"):
            rel = np.where((np.abs(self.I) > 0) & (self.s > 0), self.s / np.abs(self.I) * np.sqrt(np.abs(w)), np.inf)
        self.rel = _qwindow_median(self.q, rel, smooth_frac) if rel.size else rel
        self.gap = gap

    def valid(self, g: np.ndarray) -> np.ndarray:
        if self.q.size < 2:
            return np.zeros(g.shape, bool)
        k = np.clip(np.searchsorted(self.q, g), 1, self.q.size - 1)
        span = self.q[k] - self.q[k - 1]
        exact = np.isclose(self.q[k], g, rtol=0, atol=1e-12) | np.isclose(self.q[k - 1], g, rtol=0, atol=1e-12)
        return ((g >= self.q[0]) & (g <= self.q[-1]) & ((span <= self.gap * self.step[k - 1]) | exact))

    def rel_at(self, g: np.ndarray) -> np.ndarray:
        return np.interp(g, self.q, self.rel)


def _features(q: np.ndarray, I: np.ndarray, rel: np.ndarray, width: int = 21, nsig: float = 3.0,
              dilate: int | None = None) -> np.ndarray:
    """Points on a peak or a sharp feature: log I off its running median by more than nsig x the
    relative error (dilated by ``dilate`` points, the window by default), where averaging two resolutions
    would change the curve."""
    if q.size < width:
        return np.zeros(q.shape, bool)
    with np.errstate(divide="ignore", invalid="ignore"):
        l = np.log(np.where(I > 0, I, np.nan))
    l = np.where(np.isfinite(l), l, np.nanmedian(l))
    dev = np.abs(l - _rolling_median(l, width))
    f = dev > nsig * np.where(np.isfinite(rel), rel, np.inf)
    return np.convolve(f.astype(float), np.ones(width if dilate is None else max(1, int(dilate))), mode="same") > 0


def _steady(chosen: np.ndarray, V: np.ndarray, has: np.ndarray, min_run: int, g=None,
            min_span: float = 0.02) -> np.ndarray:
    """No flicker near a crossover, where two errors are equal within the noise: a run of fewer
    than ``min_run`` candidate points, or narrower than ``min_span`` x its q, goes to the run
    before it when that part has data there (a run filling a hole of the part before stays)."""
    c = chosen.copy()
    idx = np.flatnonzero(has)
    if idx.size < 2:
        return c
    for _ in range(3):
        cc = c[idx]
        starts = np.r_[0, np.flatnonzero(np.diff(cc)) + 1]
        ends = np.r_[starts[1:], cc.size]
        changed = False
        for a, e in zip(starts[1:], ends[1:]):
            cc = c[idx]
            pts = idx[a:e]
            short = e - a < min_run or (g is not None and (g[pts[-1]] - g[pts[0]]) < min_span * g[pts[0]])
            if short:                                                  # to a neighbour run, the finer one first
                nb = [cc[a - 1]] + ([cc[e]] if e < cc.size else [])
                for k in sorted(set(int(x) for x in nb)):
                    if k != cc[a] and V[k, pts].all():
                        c[pts] = k; changed = True
                        break
        if not changed:
            break
    return c


_SRC_RANK = {"Cu": 0, "Mo": 1}


def _order_key(p: Part):
    sdd = (p.meta or {}).get("sdd_stored_mm") or (p.curve.meta or {}).get("sdd_stored_mm")
    # the distance rounded to 1 mm: Cu and Mo at one position are stored a few um apart (58.83999 vs
    # 58.84000 mm), which put Mo before Cu (December 2026)
    return (-round(float(sdd)) if sdd else 0.0, _SRC_RANK.get(p.source, 2), p.step)


def _segments(g: np.ndarray, V: np.ndarray, R: np.ndarray, prefer_finer: float, fill_holes: bool,
              to_end=None, feat=None, level=None, forced=None) -> np.ndarray:
    """Configuration chosen at each candidate q: part k (in order) is used from where part k-1 ends
    to its own crossover with part k+1, never again after it (December 2026: before, the lowest
    error point by point switched back and forth at Bragg peaks, mixing resolutions on one peak).
    The crossover is the single split of the shared q range with the lowest total error
    (variance per unit q; the finer one's counted / prefer_finer^2). A gap of the chosen part is
    filled from the nearest part in order that has data there (fill_holes)."""
    n, m = V.shape
    Rf = np.where(np.isfinite(R) & V, R, np.nan)
    dq = np.gradient(g) if g.size > 1 else np.ones_like(g)
    dq = np.where(dq > 0, dq, np.nanmedian(dq[dq > 0]) if np.any(dq > 0) else 1.0)
    edges = []                                                         # q where part k hands over to k+1
    start = -np.inf
    for k in range(n - 1):
        if forced and k in forced:                                     # the operator's join
            edges.append(max(float(forced[k]), start))
            start = edges[-1]
            continue
        a, b = V[k], V[k + 1]
        lo = max(start, g[b].min() if b.any() else np.inf, g[a].min() if a.any() else np.inf)
        hi = g[a].max() if a.any() else -np.inf
        if not (hi > lo):                                              # no shared range: k runs to its end
            edges.append(hi if np.isfinite(hi) else start)
            start = edges[-1]
            continue
        sel = (g >= lo) & (g <= hi)
        ra, rb = (Rf[k][sel] / prefer_finer) ** 2 * dq[sel], Rf[k + 1][sel] ** 2 * dq[sel]
        # where one of the two has no data (its gap: filled from the other anyway) the split does not care
        ca = np.where(np.isfinite(ra), ra, np.where(np.isfinite(rb), rb, 0.0))
        cb = np.where(np.isfinite(rb), rb, ca)
        # split after index i: part k up to i, part k+1 from i+1
        cost = np.concatenate([[0.0], np.cumsum(ca)]) + np.concatenate([[cb.sum()], cb.sum() - np.cumsum(cb)])
        i = int(np.argmin(cost))
        if to_end is not None and to_end[k]:                           # this one is used to the end of its range
            i = int(np.flatnonzero(np.isfinite(ra))[-1]) + 1 if np.isfinite(ra).any() else i
            if feat is not None and i > 0:                             # ... never on a peak: the whole peak from one
                gs_ = g[sel]                                           #   configuration, so one resolution draws it
                j = i - 1                                              #   (December 2026: FAU's 14.6 nm^-1 peak was cut
                fa, fb = feat[k][sel], feat[k + 1][sel]                #   at its top, sharp WAXS left, broad Extreme right)
                jg = np.flatnonzero(sel)[j]                            # a peak of the finer one starting just after
                ahead = feat[k][jg: jg + 8]                            #   (beyond its cut end too) counts as on it:
                if not fa[j] and ahead.any():                          #   hand over at the valley before that peak
                    fa = fa.copy(); fa[j] = True
                kk = k if fa[j] else k + 1                             # the peak as the finer one sees it (the coarser
                fs = fa if fa[j] else fb                               #   one's broad peaks run into each other)
                if fs[j]:
                    lim = gs_[i - 1] / 1.3                             # at most 30 % back in q
                    L = level[kk][sel] if level is not None else None
                    if L is not None and np.isfinite(L[j]):            # up to this peak's top (on its falling flank),
                        while j > 0 and np.isfinite(L[j - 1]) and L[j - 1] > L[j] and gs_[j - 1] >= lim:
                            j -= 1                                     #   then down to the valley before it
                        while j > 0 and np.isfinite(L[j - 1]) and L[j - 1] <= L[j] and gs_[j - 1] >= lim:
                            j -= 1
                        if gs_[j] >= lim:
                            i = j + 1
                    else:                                              # no level: back to where the peak flag starts
                        while j > 0 and fs[j]:
                            j -= 1
                        if not fs[j] and gs_[j] >= lim:
                            i = j + 1
        gs = g[sel]
        edge = lo if i == 0 else (gs[i - 1] if i < gs.size else hi)
        edges.append(max(edge, start))
        start = edges[-1]
    edges = np.array(edges + [np.inf])
    seg = np.searchsorted(edges, g, side="left")                       # part whose range holds q
    seg = np.clip(seg, 0, n - 1)
    chosen = seg.copy()
    bad = ~V[seg, np.arange(m)]
    if fill_holes and bad.any():
        for j in np.flatnonzero(bad):                                  # nearest part in order with data there
            k0 = seg[j]
            for d in range(1, n):
                for k in (k0 + d, k0 - d):
                    if 0 <= k < n and V[k, j]:
                        chosen[j] = k
                        break
                else:
                    continue
                break
    return chosen


def _reliable_end(c: Curve, limit: float, width: int = 31) -> float:
    """q where the curve's noisy tail starts: above its median q, the first point whose running relative
    error (median of |sigma / I| over ``width`` points) passes max(limit, 3 x the curve's own median
    relative error). The whole range when it never does."""
    if c.q.size < width or limit <= 0:
        return float(c.q.max()) if c.q.size else np.inf
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = np.abs(c.sigma / np.where(c.I != 0, c.I, np.nan))
    rel = np.where(np.isfinite(rel), rel, 10.0)
    rr = _rolling_median(rel, width)
    thr = max(limit, 3.0 * float(np.median(rel)))
    above = (c.q > np.median(c.q)) & (rr > thr)
    return float(c.q[np.argmax(above)]) if above.any() else float(c.q.max())


def _agreement_end(a: Curve, b: Curve, limit: float = 0.3, f: float = 1.1) -> float:
    """Where curve a stops agreeing with the next one, b, at its high-q end: the ratio of their integrated
    intensities in windows 10 % wide in q, against its median over the overlap; the run of windows at
    a's top end that are all off by more than ``limit`` is cut (December 2026: Extreme WAXS Cu falls by
    half beyond q ~ 35 nm^-1, where the holder edge and the 2theta cut take most of each ring; its noise
    alone does not show it). Peaks broadened differently move single windows by up to ~30 %, so only a
    run reaching the end counts. a's own top when there is no such run."""
    lo, hi = max(a.q.min(), b.q.min()), min(a.q.max(), b.q.max())
    if not hi > lo * f * f:
        return float(a.q.max())
    trap = getattr(np, "trapezoid", None) or np.trapz
    e = np.exp(np.arange(np.log(lo), np.log(hi) + 1e-12, np.log(f)))
    rows = []
    for x0, x1 in zip(e[:-1], e[1:]):
        if ((a.q >= x0) & (a.q <= x1)).sum() < 4 or ((b.q >= x0) & (b.q <= x1)).sum() < 4:
            continue
        g = np.linspace(x0, x1, 40)
        ia, ib = trap(np.interp(g, a.q, a.I), g), trap(np.interp(g, b.q, b.I), g)
        if ia > 0 and ib > 0:
            rows.append((x0, ia / ib))
    if len(rows) < 4:
        return float(a.q.max())
    med = float(np.median([r for _, r in rows]))
    end = float(a.q.max())
    for x0, r in reversed(rows):
        if abs(r / med - 1) > limit:
            end = x0
        else:
            break
    return end


def join_window_ok(a: Curve, b: Curve, q_join: float, span: float = 1.06, a_whole: Curve | None = None,
                   b_whole: Curve | None = None, min_cover: float = 0.75, max_peak: float = 0.5) -> tuple[bool, str]:
    """Can the level be measured just round this join? Not when the finer curve (a, measured on its reliable
    range) covers less than ``min_cover`` of the half-window below the join (its reliable range ends before an
    operator's join: FAU at 15 nm^-1, where the window was cut to 14.2-14.6, the flank of its 14.6 peak, and gave
    0.75 instead of about 0.9), nor when more than ``max_peak`` of the measured window is on peaks of either curve
    (December 2026). An automatic join sits at the end of the finer curve, so its lower half-window is covered."""
    lo0, hi0 = q_join / span, q_join * span
    lo, hi = max(lo0, a.q.min(), b.q.min()), min(hi0, a.q.max(), b.q.max())
    cover = max(min(q_join, a.q.max()) - lo, 0.0) / (q_join - lo0)
    if cover < min_cover or hi <= lo:
        return False, f"the finer curve covers only {100 * cover:.0f} % of the window below the join"
    g = np.linspace(lo, hi, 200)
    pk = np.zeros(g.size, bool)
    for c in (a_whole or a, b_whole or b):
        with np.errstate(divide="ignore", invalid="ignore"):
            fk = _features(c.q, c.I, c.sigma / np.abs(c.I), dilate=3)
        if fk.any():
            pk |= fk[np.clip(np.searchsorted(c.q, g), 0, c.q.size - 1)] & (g >= c.q[0]) & (g <= c.q[-1])
    if pk.mean() > max_peak:
        return False, f"{100 * pk.mean():.0f} % of the window round the join is on peaks"
    return True, ""


def _local_ratio(a: Curve, b: Curve, q_join: float, span: float = 1.06, min_pts: int = 8) -> float | None:
    """a / b where a hands over to b at q_join: the ratio of their INTEGRATED intensities over the q
    range both cover within [q_join / span, q_join * span]. An integral does not change when a peak is
    smeared by a coarser resolution (its area is kept), so Bragg peaks near the join, sharp in one curve
    and broad in the other, do not bias the factor as a point-by-point median does. Widened up to 3
    times when too few points; None without overlap. 6 % (was 15 %, December 2026): where the two differ in shape
    (Extreme WAXS against WAXS) a wider window gives the level away from the join, and a step at it."""
    for k in range(4):
        sp = span ** (k + 1)
        lo, hi = max(q_join / sp, a.q.min(), b.q.min()), min(q_join * sp, a.q.max(), b.q.max())
        if hi <= lo:
            continue
        sa = (a.q >= lo) & (a.q <= hi) & np.isfinite(a.I)
        sb = (b.q >= lo) & (b.q <= hi) & np.isfinite(b.I)
        if sa.sum() < min_pts or sb.sum() < min_pts:
            continue
        grid = np.linspace(lo, hi, 400)
        trap = getattr(np, "trapezoid", None) or np.trapz              # numpy 2 renamed it
        ia = trap(np.interp(grid, a.q[sa], a.I[sa]), grid)
        ib = trap(np.interp(grid, b.q[sb], b.I[sb]), grid)
        # error of each integral (bins independent): a signal at the noise level gives no factor
        ea = np.sqrt(np.sum((a.sigma[sa] * np.gradient(a.q[sa])) ** 2)) if sa.sum() > 1 else np.inf
        eb = np.sqrt(np.sum((b.sigma[sb] * np.gradient(b.q[sb])) ** 2)) if sb.sum() > 1 else np.inf
        if ia > 5 * ea and ib > 5 * eb:
            r = float(ia / ib)
            return r if 0.2 <= r <= 5 else None                        # beyond that: not a level difference
    return None


def _overlap_integral_ratio(a: Curve, b: Curve, min_pts: int = 8) -> float | None:
    """a / b from their integrated intensities over the whole q range both cover (their reliable ranges:
    noisy ends cut). Peaks broadened differently keep their area, so they do not bias it."""
    lo, hi = max(a.q.min(), b.q.min()), min(a.q.max(), b.q.max())
    if hi <= lo:
        return None
    sa = (a.q >= lo) & (a.q <= hi) & np.isfinite(a.I)
    sb = (b.q >= lo) & (b.q <= hi) & np.isfinite(b.I)
    if sa.sum() < min_pts or sb.sum() < min_pts:
        return None
    grid = np.linspace(lo, hi, 800)
    trap = getattr(np, "trapezoid", None) or np.trapz
    ia, ib = trap(np.interp(grid, a.q[sa], a.I[sa]), grid), trap(np.interp(grid, b.q[sb], b.I[sb]), grid)
    if not (ia > 0 and ib > 0):
        return None
    r = float(ia / ib)
    return r if 0.2 <= r <= 5 else None


def _overlap_fit(a: Curve, b: Curve, background: bool = False, min_pts: int = 8,
                 a_whole: Curve | None = None, b_whole: Curve | None = None,
                 q_join: float | None = None, width: float = 0.0) -> dict | None:
    """Least-squares fit of a ≈ s·b (+ c) over the q range both cover, weighted by both errors
    (w = 1 / (σa² + s²σb²), refitted twice): Irena's "Optimize Overlap" (scale of one curve, a flat
    background) and NIST's auto-scale. Fitted on b's points, a interpolated onto them. Points on a peak of
    either curve are left out when enough remain (two resolutions draw a peak differently; a pointwise fit
    would follow the shape, not the level). a_whole / b_whole: the uncut curves, for the peak flags.
    Returns {s, c, q_lo, q_hi, width, n, chi2} or None (no overlap, too few points, s outside 0.2-5)."""
    lo0, hi0 = max(a.q.min(), b.q.min()), min(a.q.max(), b.q.max())
    if hi0 <= lo0:
        return None
    lo, hi = lo0, hi0
    tries = [width * 1.5 ** k for k in range(4)] if (width and width > 0 and q_join) else [0.0]
    for w_ in tries:                                                   # ± width round the join, widened when too few points
        if w_:
            lo, hi = max(lo0, q_join / (1 + w_)), min(hi0, q_join * (1 + w_))
        sb = (b.q >= lo) & (b.q <= hi) & np.isfinite(b.I) & (b.sigma > 0)
        if hi > lo and sb.sum() >= min_pts and ((a.q >= lo) & (a.q <= hi)).sum() >= min_pts:
            break
    else:
        return None
    q = b.q[sb]
    yb, eb = b.I[sb], b.sigma[sb]
    ya = np.interp(q, a.q, a.I)
    ea = np.interp(q, a.q, a.sigma)
    peak = np.zeros(q.size, bool)
    for c in (a_whole or a, b_whole or b):
        with np.errstate(divide="ignore", invalid="ignore"):
            fk = _features(c.q, c.I, c.sigma / np.abs(c.I), dilate=3)
        if fk.any():
            peak |= fk[np.clip(np.searchsorted(c.q, q), 0, c.q.size - 1)]
    keep = np.isfinite(ya) & np.isfinite(ea) & (ea > 0)
    if (keep & ~peak).sum() >= min_pts:
        keep &= ~peak
    q, ya, ea, yb, eb = q[keep], ya[keep], ea[keep], yb[keep], eb[keep]
    if q.size < min_pts:
        return None
    s, c = float(np.sum(ya * yb) / np.sum(yb * yb)) if np.any(yb) else 1.0, 0.0
    for _ in range(3):
        w = 1.0 / (ea ** 2 + (s * eb) ** 2)
        if background:
            A = np.vstack([yb, np.ones_like(yb)]).T * np.sqrt(w)[:, None]
            sol, *_ = np.linalg.lstsq(A, ya * np.sqrt(w), rcond=None)
            s, c = float(sol[0]), float(sol[1])
        else:
            s = float(np.sum(w * ya * yb) / np.sum(w * yb * yb))
    if not (np.isfinite(s) and 0.2 <= s <= 5):
        return None
    w = 1.0 / (ea ** 2 + (s * eb) ** 2)
    chi2 = float(np.sum(w * (ya - s * yb - c) ** 2) / max(q.size - (2 if background else 1), 1))
    return {"s": s, "c": c, "q_lo": float(lo), "q_hi": float(hi), "width": float(hi0 - lo0), "n": int(q.size), "chi2": chi2}


def _join_factors(parts: list[Part], chosen: np.ndarray, g: np.ndarray, ref: list[Part] | None = None,
                  mode: str = "join", background: bool = False, whole: list[Part] | None = None,
                  report: list | None = None, fit_width: float = 0.0) -> dict[int, tuple[float, float]]:
    """scale: match. The first configuration used keeps its level; each next one is matched to the one
    before it at its hand-over, chained. mode "fit" (December 2026, the literature's way: Irena, NIST): a
    weighted least-squares fit of the scale (and with ``background`` a flat offset) over the whole reliable
    overlap. mode "join": the ratio of integrated intensities just round the join (_local_ratio, no step
    there whatever the shape of the ratio elsewhere). A part used only to fill a gap takes the factor of its
    first hand-over. Returns part -> (scale, offset): its intensities become scale × I + offset. Each match
    is added to ``report`` (from, to, scale, offset, overlap range and width, how)."""
    f = {}
    if not chosen.size:
        return f
    runs = np.r_[0, np.flatnonzero(np.diff(chosen)) + 1]
    lens = np.diff(np.r_[runs, chosen.size])
    order = [int(chosen[i]) for i in runs]
    main = {}                                                          # each part's longest run: its real hand-over
    for i, k in enumerate(order):
        if k not in main or lens[i] > lens[main[k]]:
            main[k] = i
    f[order[0]] = (1.0, 0.0)
    if mode == "overlap":                                              # before December 2026: integrated ratio, now the fit
        mode = "fit"
    rc = ref or parts
    for i in sorted(main.values()):
        k = order[i]
        if k in f or i == 0:
            continue
        k_prev = order[i - 1]
        qj = float(g[runs[i]])
        r, c, how, fit = None, 0.0, "", None
        if mode == "fit":                                              # over the whole reliable overlap
            fit = _overlap_fit(rc[k_prev].curve, rc[k].curve, background=background,
                               a_whole=(whole or rc)[k_prev].curve, b_whole=(whole or rc)[k].curve,
                               q_join=qj, width=fit_width)
            if fit:
                r, c = fit["s"], fit["c"]
                how = (f"fit over q {fit['q_lo']:.3g}-{fit['q_hi']:.3g}" + (f" (±{100 * fit_width:.0f} % round the join)" if fit_width else " (whole overlap)")
                       + (", scale + flat background" if background else ""))
        if r is None:                                                  # at the join (or no overlap to fit on)
            # on the finer one's reliable range: its noisy end (corner bins) never sets the level, also when the
            # operator's join uses it
            # an operator's join beyond the finer curve's reliable end: measure just below that end instead (a
            # window cut to the last few points sat on FAU's 14.6 peak and gave 0.75 instead of about 0.9)
            a_end = float(rc[k_prev].curve.q.max())
            q_ref = qj if qj <= a_end else a_end / 1.06
            ok, why = join_window_ok(rc[k_prev].curve, parts[k].curve, q_ref,
                                     a_whole=(whole or rc)[k_prev].curve, b_whole=(whole or rc)[k].curve)
            if ok:
                r = _local_ratio(rc[k_prev].curve, parts[k].curve, q_ref)
                how = ("ratio round the join" if q_ref == qj else
                       f"ratio just below the finer curve's reliable end (q {q_ref / 1.06:.3g}-{a_end:.3g})") if r is not None else ""
            else:                                                      # peaks or a cut-short window at the join
                r = _overlap_integral_ratio(rc[k_prev].curve, rc[k].curve)
                how = f"whole-overlap ratio ({why})" if r is not None else ""
        if r is None:
            r = overlap_ratio(parts[k_prev].curve, parts[k].curve)
            how = "median ratio in the overlap" if r is not None else ""
        if not (r and np.isfinite(r) and 0.2 <= r <= 5):
            r, c, how = 1.0, 0.0, "no overlap to match on: not scaled"
        sp, cp = f.get(k_prev, (1.0, 0.0))
        f[k] = (sp * r, sp * c + cp)                                   # prev' = sp·prev + cp, prev ≈ r·this + c
        if report is not None:
            a, b = rc[k_prev].curve, rc[k].curve
            lo, hi = max(a.q.min(), b.q.min()), min(a.q.max(), b.q.max())
            report.append({"from": f"{parts[k_prev].config} {parts[k_prev].source}", "to": f"{parts[k].config} {parts[k].source}",
                           "q_join": round(qj, 4), "scale": round(float(r), 4), "offset": float(f"{c:.4g}"),
                           "overlap": [round(float(lo), 4), round(float(hi), 4)] if hi > lo else None,
                           "width": round(float(max(hi - lo, 0.0)), 4), "how": how,
                           **({"chi2": round(fit["chi2"], 2), "n": fit["n"]} if fit and how.startswith("fit") else {})})
    for k in set(order) - set(f):
        f[k] = (1.0, 0.0)
    return f


def combine(parts: list[Part], q_lo: float = -np.inf, q_hi: float = np.inf, weights: str = "F",
            overlap: str = "crossover", prefer_finer: float = 1.5, trim: float = 2.0,
            smooth_only: bool = True, min_run: int = 12, fill_holes: bool = True,
            scale: str = "none", end_trim: float = 0.0, use_to_end=(), reliable_rel: float = 0.0,
            join_q=(), match_over: str = "join", fit_background: bool = False, fit_width: float = 0.0) -> tuple[Curve, dict]:
    """Combine curves over [q_lo, q_hi), point by point (see the module notes). Every output point
    is a point of the configuration chosen there (no point is invented); with ``weighted`` the
    other configurations covering it are interpolated onto it and averaged."""
    parts = [p for p in parts if p.curve.q.size and p.curve.q.max() >= q_lo and p.curve.q.min() < q_hi]
    if not parts:
        return Curve(np.array([]), np.array([]), np.array([]), {}), {"parts": []}
    # in order of distance (longest first), then source (Cu before Mo); without a distance, the
    # finest q step first
    parts = sorted(parts, key=_order_key)
    whole = list(parts)                     # before the ends are cut: a peak at the cut end is seen whole
    if (end_trim > 0 or reliable_rel > 0) and len(parts) > 1:
        # the outer end_trim of each configuration's q range, and its noisy tail beyond the reliable end, go
        # where a later configuration covers them
        cut = []
        for k, p in enumerate(parts):
            q1 = p.curve.q.max()
            qe = min(q1 * (1 - end_trim), _reliable_end(p.curve, reliable_rel)) if reliable_rel > 0 else q1 * (1 - end_trim)
            nxt = [x for x in parts[k + 1:] if x.curve.q.max() > q1 * (1 - end_trim) and x.curve.q.min() < q1]
            if nxt and reliable_rel > 0:                                # its level departs from the next one's
                # at one distance (Cu then Mo) the two see the same spot through the same holder: a fall of Cu
                # by more than 12 % at its top end is its holder edge, not the sample (BEA, SiO2, NiMOR: a step at
                # the Cu / Mo join, December 2026); between distances 30 % (another spot, other broadening)
                same = _order_key(p)[0] == _order_key(nxt[0])[0] and _order_key(p)[0] != 0.0
                qe = min(qe, _agreement_end(p.curve, nxt[0].curve, limit=0.12 if same else 0.3))
            later = [x for x in parts[k + 1:] if x.curve.q.max() > qe and x.curve.q.min() < qe]
            if later:
                m = p.curve.q <= qe
                if m.sum() >= 5:
                    p = Part(p.config, p.source, Curve(p.curve.q[m], p.curve.I[m], p.curve.sigma[m], p.curve.meta), p.meta)
            cut.append(p)
        parts = cut
    if reliable_rel > 0 and parts:                  # the last configuration: its noisy tail goes, nothing covers it
        p = parts[-1]                               #   (the full curve stays in Reduction/extra/)
        qe = _reliable_end(p.curve, reliable_rel)
        m = p.curve.q <= qe
        if qe < p.curve.q.max() and m.sum() >= 5:
            parts[-1] = Part(p.config, p.source, Curve(p.curve.q[m], p.curve.I[m], p.curve.sigma[m], p.curve.meta), p.meta)
    reliable = list(parts)                  # each configuration's reliable range: what the scale is measured on
    forced = {}                             # the operator's joins: hand-over k -> q
    if join_q and len(parts) > 1:
        k0 = 0
        for qj in sorted(float(x) for x in join_q if x is not None and np.isfinite(float(x)) and float(x) > 0):
            for k in range(k0, len(parts) - 1):
                a, b = whole[k].curve.q, whole[k + 1].curve.q
                if a[0] < qj <= a[-1] and b[0] < qj <= b[-1]:
                    forced[k] = qj
                    # the finer one up to the join (its whole curve: the operator's choice wins over its automatic end);
                    # the next one keeps its points below the join, so the scale at the join is measured on both
                    ma = a <= qj
                    wa = whole[k]
                    parts[k] = Part(wa.config, wa.source, Curve(a[ma], wa.curve.I[ma], wa.curve.sigma[ma], wa.curve.meta), wa.meta)
                    k0 = k + 1
                    break
    factors, offsets = {}, {}
    if scale == "match" and len(parts) > 1 and overlap == "weighted":   # weighted: whole-overlap factors first
        # each configuration to the finer ones before it, by the median ratio in the overlap
        # (a correction of a real difference, e.g. another illuminated spot: off by default)
        scaled = [parts[0]]
        for p in parts[1:]:
            f = None
            for ref in reversed(scaled):                               # the nearest finer one first
                r = overlap_ratio(ref.curve, p.curve)
                if r is not None:
                    f = r
                    break
            if f is not None and np.isfinite(f) and f > 0:
                p = Part(p.config, p.source, Curve(p.curve.q, p.curve.I * f, p.curve.sigma * f, p.curve.meta), p.meta)
                factors[f"{p.config} {p.source}"] = round(float(f), 4)
            scaled.append(p)
        parts = scaled
    cov = [_Cover(p.curve) for p in parts]
    # candidate points: every part's own points in the range, with where they come from
    gq, gsrc = [], []
    for k, p in enumerate(parts):
        q = p.curve.q[(p.curve.q >= q_lo) & (p.curve.q < q_hi)]
        gq.append(q); gsrc.append(np.full(q.size, k))
    g, src = np.concatenate(gq), np.concatenate(gsrc)
    o = np.lexsort((src, g)); g, src = g[o], src[o]
    V = np.array([c.valid(g) for c in cov])                            # (parts, points)
    if not fill_holes:                       # a gap inside a finer part's q range stays a gap
        for k in range(len(parts)):
            for j in range(k):
                V[k] &= ~((g >= parts[j].curve.q[0]) & (g <= parts[j].curve.q[-1]))
    R = np.array([np.where(V[k], c.rel_at(g), np.inf) for k, c in enumerate(cov)])
    best = R.min(axis=0)
    if overlap in ("finest", "weighted") and len(parts) > 1:          # drop points much noisier than another
        for k in range(len(parts)):
            others = np.delete(R, k, axis=0).min(axis=0)
            V[k] &= ~(R[k] > trim * others)
        R = np.where(V, R, np.inf)
        best = R.min(axis=0)
    if overlap == "finest":
        chosen = np.argmax(V, axis=0)                                  # the first (finest) valid part
    else:                                   # crossover: one contiguous q range per configuration, in order
        te = [("*" in (use_to_end or ())) or p.config in (use_to_end or ()) for p in parts]
        feat = None
        if any(te):                                                    # peaks of each part, on the candidate grid
            feat = np.zeros(V.shape, bool)
            for k, p in enumerate(whole):
                with np.errstate(divide="ignore", invalid="ignore"):
                    fk = _features(p.curve.q, p.curve.I, p.curve.sigma / np.abs(p.curve.I), dilate=5)
                if fk.any():
                    idx = np.clip(np.searchsorted(p.curve.q, g), 0, p.curve.q.size - 1)
                    feat[k] = fk[idx] & (g >= p.curve.q[0]) & (g <= p.curve.q[-1])   # over the whole curve, cut end too
        level = None
        if feat is not None:                                           # smoothed log I of each part on the grid
            level = np.full(V.shape, np.nan)
            for k, p in enumerate(whole):
                with np.errstate(divide="ignore", invalid="ignore"):
                    l = np.log(np.where(p.curve.I > 0, p.curve.I, np.nan))
                ok = np.isfinite(l)
                if ok.sum() > 7:
                    ls = _rolling_median(np.interp(np.arange(l.size), np.flatnonzero(ok), l[ok]), 7)
                    level[k] = np.where(V[k], np.interp(g, p.curve.q, ls), np.nan)
        chosen = _segments(g, V, R, prefer_finer, fill_holes, to_end=te, feat=feat, level=level, forced=forced)
    has = V.any(axis=0)
    if overlap == "weighted":
        chosen = _steady(chosen, V, has, min_run, g)
    keep = has & (chosen == src)                                       # a point of the chosen part
    g, chosen = g[keep], chosen[keep]
    outI = np.empty(g.size); outS = np.empty(g.size)
    for k, p in enumerate(parts):
        m = chosen == k
        if m.any():
            idx = np.searchsorted(p.curve.q, g[m])
            idx = np.clip(idx, 0, p.curve.q.size - 1)
            outI[m] = p.curve.I[idx]; outS[m] = p.curve.sigma[idx]
    report = []                              # each join: the match measured (applied only with scale "match")
    if len(parts) > 1 and overlap != "weighted" and g.size:
        f_of = _join_factors(parts, chosen, g, ref=reliable, mode=match_over, background=fit_background,
                             whole=whole, report=report, fit_width=fit_width)              # at each hand-over, chained
        if scale == "match":
            for k, (f, c) in f_of.items():
                m = chosen == k
                outI[m] = outI[m] * f + c; outS[m] *= f
                if abs(f - 1) > 1e-9 or c:
                    factors[f"{parts[k].config} {parts[k].source}"] = round(float(f), 4)
                if c:
                    offsets[f"{parts[k].config} {parts[k].source}"] = float(f"{c:.4g}")
        else:
            for j in report:
                j["how"] = "measured, not applied (absolute scale kept)"
    if overlap == "weighted" and len(parts) > 1 and g.size:
        Vg = np.array([c.valid(g) for c in cov]) & np.array([V[k][keep] for k in range(len(parts))])
        avg = Vg.sum(axis=0) > 1
        if smooth_only:
            with np.errstate(divide="ignore", invalid="ignore"):
                avg &= ~_features(g, outI, outS / np.abs(outI))
        if avg.any():
            num = np.zeros(g.size); den = np.zeros(g.size); var = np.zeros(g.size)
            for k, p in enumerate(parts):
                Ik = np.interp(g, p.curve.q, p.curve.I); sk = np.interp(g, p.curve.q, p.curve.sigma)
                w = np.where(Vg[k] & avg & (sk > 0) & np.isfinite(sk), _weights(Ik, sk, weights), 0.0)
                num += w * Ik; den += w; var += (w * sk) ** 2
            a = avg & (den > 0)
            outI[a] = num[a] / den[a]; outS[a] = np.sqrt(var[a]) / den[a]
    out = Curve(g, outI, outS, {"part": np.array([f"{parts[k].config} {parts[k].source}" for k in chosen], dtype=object)})
    # which configuration was used where (the joins)
    used = []
    for k in chosen:
        name = f"{parts[k].config} {parts[k].source}"
        if not used or used[-1]["part"] != name:
            used.append({"part": name, "n": 0})
        used[-1]["n"] += 1
    pos = 0
    for u in used:
        u["q_from"], u["q_to"] = round(float(g[pos]), 4), round(float(g[pos + u["n"] - 1]), 4)
        pos += u["n"]
    ratios = []
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            r = overlap_ratio(parts[i].curve, parts[j].curve)
            if r is not None:
                ratios.append({"a": f"{parts[i].config} {parts[i].source}", "b": f"{parts[j].config} {parts[j].source}",
                               "ratio": round(r, 4)})
    return out, {"parts": [f"{p.config} {p.source}" for p in parts], "overlaps": ratios, "joins_given": sorted(forced.values()),
                 "used": [u for u in used if u["n"] >= 3] or used, "overlap": overlap, "scaled": factors,
                 "offsets": offsets, "joins": report}


def merge_sample(parts: list[Part], opt: MergeOptions = MergeOptions()) -> dict[str, tuple[Curve, dict]]:
    """Output name tag -> (curve, info). Tags: SAXS, WAXS, <source>_WAXS (Mo_WAXS: a second source in
    its own file), SWAXS, or one per part. The main source is Cu when measured, else the source of the
    longest distance; every other source (Mo, Ag ...) is its own file unless ``mo`` is "merge"."""
    srcs = {p.source for p in parts}
    main = "Cu" if "Cu" in srcs else (max(parts, key=lambda p: (p.meta or {}).get("sdd_stored_mm") or 0).source if parts else "Cu")
    cu = [p for p in parts if p.source == main or opt.mo == "merge"]
    mo = [p for p in parts if p.source != main and opt.mo == "own"]
    out: dict[str, tuple[Curve, dict]] = {}

    def combine(ps, **k):                     # every combine here with the options of this merge
        return _combine(ps, weights=opt.weights, overlap=opt.overlap, prefer_finer=opt.prefer_finer, trim=opt.trim,
                        smooth_only=opt.weighted_smooth_only, fill_holes=opt.fill_holes, scale=opt.scale,
                        end_trim=opt.end_trim, use_to_end=opt.use_to_end, reliable_rel=opt.reliable_rel,
                        join_q=tuple(getattr(opt, "join_q", ()) or ()), match_over=getattr(opt, "match_over", "join"),
                        fit_background=bool(getattr(opt, "fit_background", False)),
                        fit_width=float(getattr(opt, "fit_width", 0) or 0), **k)

    def own_files():                          # one file per other source
        for src in sorted({p.source for p in mo}):
            out[f"{src}_WAXS"] = combine([p for p in mo if p.source == src])
    if opt.mode == "separate":
        for p in parts:
            out[f"{p.config}_{p.source}"] = (p.curve, {"parts": [f"{p.config} {p.source}"], "overlaps": []})
        return out
    if opt.mode == "sdd":
        by = {}
        for p in parts:
            by.setdefault(p.meta.get("sdd_stored_mm") and int(round(p.meta["sdd_stored_mm"])) or p.config, []).append(p)
        for d, ps in by.items():
            out[f"{d}mm" if isinstance(d, int) else str(d)] = combine(ps)
        return _flag(out, opt)
    if opt.mode == "sddr":
        for lo, hi in opt.sdd_ranges:
            ps = [p for p in parts if lo <= (p.meta.get("sdd_stored_mm") or 0) <= hi]
            if ps:
                out[f"sdd{int(lo)}-{int(hi)}"] = combine(ps)
        return _flag(out, opt)
    if opt.mode == "source":
        for src in sorted(srcs):
            ps = [p for p in parts if p.source == src]
            if ps:
                out[src] = combine(ps)
        return _flag(out, opt)
    if opt.mode == "ranges":
        edges = [-np.inf] + sorted(float(b) for b in opt.q_bounds) + [np.inf]
        for i in range(len(edges) - 1):
            c = combine(cu, q_lo=edges[i], q_hi=edges[i + 1])
            if c[0].q.size:
                det = "SAXS" if edges[i + 1] <= opt.q_split else "WAXS"
                out[f"q{i}_{det}"] = c
        if mo:
            own_files()
        return _flag(out, opt)
    if opt.mode == "msplit":
        # merge first: one curve over the whole q range, then cut that curve at the given q values.
        # A point belongs to [edge_i, edge_i+1); with one edge the files are the usual SAXS / WAXS
        # pair. With the point-by-point merge in combine() the numbers equal 'split' / 'ranges'
        # (a merged point depends only on the configurations at that q); this mode fixes the order
        # and keeps the merged curve, so a future range-dependent step cannot change it.
        if cu:
            full, info = combine(cu)
            edges = [-np.inf] + sorted(float(b) for b in opt.split_bounds) + [np.inf]
            n = len(edges) - 1
            for i in range(n):
                sel = (full.q >= edges[i]) & (full.q < edges[i + 1])
                if not sel.any():
                    continue
                det = "SAXS" if edges[i + 1] <= opt.q_split or (n == 2 and i == 0) else "WAXS"
                tag = det if n == 2 else f"q{i}_{det}"
                out[tag] = (Curve(full.q[sel], full.I[sel], full.sigma[sel], _cut_meta(full.meta, sel)),
                            {**info, "cut": [None if np.isinf(edges[i]) else edges[i],
                                             None if np.isinf(edges[i + 1]) else edges[i + 1]]})
            if opt.keep_full:
                out["full"] = (full, {**info, "cut": None})
        if mo:
            own_files()
        return _flag(out, opt)
    if opt.mode == "single":
        if cu:
            out["SWAXS"] = combine(cu)
    else:
        if cu and opt.scale == "match":                 # one merge, then cut: the factors of one chain (a split
            full, info = combine(cu)                    #   merge worked them out per file: a step at q_split)
            lo, hi = full.q < opt.q_split, full.q >= opt.q_split
            s = (Curve(full.q[lo], full.I[lo], full.sigma[lo], _cut_meta(full.meta, lo)), {**info, "cut": [None, opt.q_split]})
            w = (Curve(full.q[hi], full.I[hi], full.sigma[hi], _cut_meta(full.meta, hi)), {**info, "cut": [opt.q_split, None]})
        elif cu:
            s = combine(cu, q_hi=opt.q_split)
            w = combine(cu, q_lo=opt.q_split)
            if s[0].q.size:
                out["SAXS"] = s
            if w[0].q.size:
                out["WAXS"] = w
    if mo:
        own_files()
    return _flag(out, opt)


def _cut_meta(meta: dict, sel) -> dict:
    """A cut of a merged curve: its per-point setting names cut the same way."""
    m = dict(meta or {})
    if isinstance(m.get("part"), np.ndarray):
        m["part"] = m["part"][sel]
    return m


def _flag(out, opt):
    """What goes to the log, the Flags line and the manifest: the level at each join (more than overlap_limit off)
    and a too narrow overlap. The ratios of every pair of configurations over their whole shared range stay in the
    header ("Overlaps:", section 7) but are no longer flags: between settings of different resolution (SAXS against
    Extreme WAXS Mo) they are not a level error, and they buried the joins that matter (December 2026). Without a
    join report (weighted average) the pair ratios are flagged as before."""
    for tag, (c, info) in out.items():
        lim, mino = opt.overlap_limit, float(getattr(opt, "min_overlap", 0) or 0)
        joins = info.get("joins") or []
        if not joins:
            info["flags"] = [f"overlap {o['a']} / {o['b']} = {o['ratio']:.3f}" for o in info.get("overlaps", [])
                             if abs(o["ratio"] - 1) > lim]
            info["flags"] += [f"{k} scaled x {f:.3f} to match the finer configurations" for k, f in (info.get("scaled") or {}).items()
                              if abs(f - 1) > lim]
            continue
        info["flags"] = []
        applied = bool(info.get("scaled"))
        for j in joins:
            pair = f"{j['from']} → {j['to']}"
            if abs(j["scale"] - 1) > lim:
                info["flags"].append(f"{pair}: levels differ by {100 * (j['scale'] - 1):+.0f} % at the join (more than "
                                     f"{100 * lim:.0f} %; " + ("corrected by scale to match" if applied else "not corrected")
                                     + "); check T, thickness and the Blank of these settings")
            if mino and j.get("width") is not None and j["width"] < mino:
                info["flags"].append(f"{pair}: overlap only {j['width']:.2f} nm⁻¹ (less than {mino:g}): the match is uncertain")
    return out


_combine = combine
