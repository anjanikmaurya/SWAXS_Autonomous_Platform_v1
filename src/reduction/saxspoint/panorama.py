"""Panorama extras (step 7): the stitched 2D image and the seam check between tiles.

The 1D curve never uses the stitched image: every tile keeps its own geometry. The image is
for looking (and drawing masks): tiles placed by their detector translations on one grid of
one pixel pitch (or a chosen grid), summed or averaged where they overlap, with a coverage map.
"""
from __future__ import annotations

import numpy as np


def stitch(tiles, geoms, masks, comb, *, average: bool = True, bins: tuple[int, int] | None = None,
           overlap: str = "one") -> dict:
    """Mosaic in the lab frame: image, sigma, coverage (tiles per cell), and its extent in mm.

    ``overlap``: where tiles overlap (the strip between panorama rows, y = 0.5 to 4.2 mm on the
    reference data), "one" takes each cell from one tile, the one whose pixels there lie farthest
    from its detector edge (default: an averaged strip has twice the counts and shows as a line in
    a sparse image; edge pixels next to the direct beam also read high); "average" averages them.
    ``average``: within one tile, average the pixels falling in a cell (else sum)."""
    pitch = tiles[0].pixel_size_m[1] * 1e3
    same_pitch = all(abs(m.pixel_size_m[0] - tiles[0].pixel_size_m[0]) < 1e-12 and
                     abs(m.pixel_size_m[1] - tiles[0].pixel_size_m[1]) < 1e-12 for m in tiles)
    if bins is None and same_pitch:
        return _stitch_by_offset(tiles, geoms, masks, comb, average, overlap)
    per = []
    for m, g, mk, c in zip(tiles, geoms, masks, comb):
        py, px = m.pixel_size_m
        R, C = np.indices(m.shape)
        ok = ~mk & np.isfinite(c.image)
        edge = np.minimum(np.minimum(R, m.shape[0] - 1 - R), np.minimum(C, m.shape[1] - 1 - C))
        per.append((((C - g.beam_rc[1]) * px * 1e3)[ok], (-(R - g.beam_rc[0]) * py * 1e3)[ok],
                    c.image[ok], c.variance[ok], edge[ok].astype(float)))
        del R, C, edge
    per = [t for t in per if t[0].size]                             # a tile masked out entirely (shadow cut)
    if not per:
        return {"image": np.full((1, 1), np.nan), "sigma": np.full((1, 1), np.nan), "coverage": np.zeros((1, 1)),
                "extent_mm": [0.0, 0.0, 0.0, 0.0], "overlap": overlap}
    xmin = min(t[0].min() for t in per); xmax = max(t[0].max() for t in per)
    ymin = min(t[1].min() for t in per); ymax = max(t[1].max() for t in per)
    nx = bins[0] if bins else max(1, int(np.ceil((xmax - xmin) / pitch)) + 1)
    ny = bins[1] if bins else max(1, int(np.ceil((ymax - ymin) / pitch)) + 1)
    ex, ey = np.linspace(xmin, xmax, nx + 1), np.linspace(ymin, ymax, ny + 1)
    S = np.zeros((ny, nx)); V = np.zeros((ny, nx)); N = np.zeros((ny, nx)); cov = np.zeros((ny, nx))
    best = np.full((ny, nx), -1.0)
    for x, y, v, w, e in per:
        s_, _, _ = np.histogram2d(y, x, bins=[ey, ex], weights=v)
        v_, _, _ = np.histogram2d(y, x, bins=[ey, ex], weights=w)
        n_, _, _ = np.histogram2d(y, x, bins=[ey, ex])
        cov += n_ > 0
        if overlap == "average":
            S += s_; V += v_; N += n_
            continue
        e_, _, _ = np.histogram2d(y, x, bins=[ey, ex], weights=e)
        with np.errstate(invalid="ignore", divide="ignore"):
            score = np.where(n_ > 0, e_ / n_, -1.0)
        take = score > best
        S[take], V[take], N[take], best[take] = s_[take], v_[take], n_[take], score[take]
    with np.errstate(invalid="ignore", divide="ignore"):
        img = S / N if average else np.where(N > 0, S, np.nan)
        sig = np.sqrt(V) / N if average else np.where(N > 0, np.sqrt(V), np.nan)
    return {"image": img[::-1], "sigma": sig[::-1], "coverage": cov[::-1],
            "extent_mm": [float(ex[0]), float(ex[-1]), float(ey[0]), float(ey[-1])], "overlap": overlap}


def _stitch_by_offset(tiles, geoms, masks, comb, average: bool, overlap: str) -> dict:
    """stitch() at the pixel pitch, by placing each tile at its offset from the beam (rounded to a
    pixel): the tiles are translated copies of one detector, so no binning is needed. Same rules as
    the binned path (one tile per cell, the one farthest from its edge, or the average), in float32:
    a 9-tile panorama takes ~0.1 GB and well under a second, against ~0.9 GB and a second binned."""
    py, px = tiles[0].pixel_size_m
    offs = [(-int(round(g.beam_rc[0])), -int(round(g.beam_rc[1]))) for g in geoms]   # tile row/col of the beam -> 0
    r0 = min(o[0] for o in offs); c0 = min(o[1] for o in offs)
    r1 = max(o[0] + m.shape[0] for o, m in zip(offs, tiles)); c1 = max(o[1] + m.shape[1] for o, m in zip(offs, tiles))
    ny, nx = r1 - r0, c1 - c0
    S = np.zeros((ny, nx), np.float32); V = np.zeros((ny, nx), np.float32)
    N = np.zeros((ny, nx), np.float32); cov = np.zeros((ny, nx), np.float32); best = np.full((ny, nx), -1.0, np.float32)
    for (ro, co), m, mk, c in zip(offs, tiles, masks, comb):
        R, C = np.indices(m.shape, dtype=np.int32)
        edge = np.minimum(np.minimum(R, m.shape[0] - 1 - R), np.minimum(C, m.shape[1] - 1 - C)).astype(np.float32)
        del R, C
        ok = ~mk & np.isfinite(c.image)
        sl = (slice(ro - r0, ro - r0 + m.shape[0]), slice(co - c0, co - c0 + m.shape[1]))
        img = np.where(ok, c.image, 0).astype(np.float32); var = np.where(ok, c.variance, 0).astype(np.float32)
        cov[sl] += ok
        if overlap == "average":
            S[sl] += img; V[sl] += var; N[sl] += ok
        else:
            sc = np.where(ok, edge, -1.0)
            take = sc > best[sl]
            S[sl][take], V[sl][take], N[sl][take], best[sl][take] = img[take], var[take], 1.0, sc[take]
        del edge, ok, img, var
    with np.errstate(invalid="ignore", divide="ignore"):
        if average:
            img = np.where(N > 0, S / N, np.nan); sig = np.where(N > 0, np.sqrt(V) / N, np.nan)
        else:
            img = np.where(N > 0, S, np.nan); sig = np.where(N > 0, np.sqrt(V), np.nan)
    # row index grows downwards = y decreasing (y = -(R - beam_r) py): already 'upper' orientation
    extent = [c0 * px * 1e3, c1 * px * 1e3, -r1 * py * 1e3, -r0 * py * 1e3]
    if not (N > 0).any():
        return {"image": np.full((1, 1), np.nan), "sigma": np.full((1, 1), np.nan), "coverage": np.zeros((1, 1)),
                "extent_mm": [0.0, 0.0, 0.0, 0.0], "overlap": overlap}
    return {"image": img, "sigma": sig, "coverage": cov, "extent_mm": [float(v) for v in extent], "overlap": overlap}


def seam_check(tiles, geoms, masks, comb, flats, norms, limit_sigma: float = 3.0, nbins: int = 60,
               min_pixels: int = 20) -> dict:
    """Tiles that see the same q must agree: for each overlapping pair, the median of
    |I_a - I_b| / sqrt(s_a^2 + s_b^2) over the shared q range, against the limit."""
    from .pixels import bin1d, pixel_set                                # noqa: PLC0415
    per = []                       # per tile: (q range, binned curve on a fine log grid): small, not the pixels
    for i in range(len(tiles)):
        ps = pixel_set([tiles[i]], [geoms[i]], [masks[i]], [comb[i]], [flats[i]], [norms[i]])
        if ps.q.size <= 50:
            per.append(None)
            continue
        lo, hi = float(ps.q.min()), float(ps.q.max())
        e = np.linspace(lo, hi, 4 * nbins + 1)
        per.append((lo, hi, bin1d(ps.q, ps.v, ps.var, e)))
        del ps
    pairs = []
    for i in range(len(per)):
        for j in range(i + 1, len(per)):
            if per[i] is None or per[j] is None:
                continue
            (la, ha, (qa, Ia, sa, na)), (lb, hb, (qb, Ib, sb, nb)) = per[i], per[j]
            lo, hi = max(la, lb), min(ha, hb)
            if hi <= lo * 1.05:
                continue
            k = (qa >= lo) & (qa <= hi)
            qa, Ia, sa = qa[k], Ia[k], sa[k]
            if len(qa) < 5 or len(qb) < 5:
                continue
            Ib_ = np.interp(qa, qb, Ib)
            nb_ = np.interp(qa, qb, nb)
            # bins both tiles really see (a tile almost all behind the holder shadow keeps a few pixels)
            ok = np.isfinite(Ia) & np.isfinite(Ib_) & (Ia > 0) & (Ib_ > 0) & (sa > 0) & \
                (na[k] >= min_pixels) & (nb_ >= min_pixels)
            if ok.sum() < 5:                         # one tile empty there (behind the holder shadow): nothing to compare
                continue
            z = np.abs(Ib_[ok] - Ia[ok]) / np.sqrt(sa[ok] ** 2 + np.interp(qa[ok], qb, sb) ** 2)
            pairs.append({"tiles": [i, j], "median_sigma": float(np.nanmedian(z)),
                          "ratio": float(np.nanmedian(Ia[ok] / Ib_[ok]))})
    bad = [p for p in pairs if p["median_sigma"] > limit_sigma]
    return {"pairs": pairs, "flagged": bad, "limit_sigma": limit_sigma}
