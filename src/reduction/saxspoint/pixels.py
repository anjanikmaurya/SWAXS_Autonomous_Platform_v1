"""Per-pixel integration: what pyFAI's split-pixel integrator does not offer.

Every unmasked pixel of every tile becomes one corrected value, on the same scale as the
radial curve:  v = counts / (t I0 T * flat * dOmega_abs * P),  with its variance and its
coordinates (q, chi, qx, qy; and for grazing incidence q_y, q_z). Then:

* ``bin1d``: mean, median (percentile) or sigma-clipped mean per bin, on any edges (log too);
* ``qmap``: I(qx, qy) on a regular grid (SAXSanalysis 2D ASCII export);
* ``line_cuts``: strips through the beam, horizontal / vertical, as I(q signed);
* ``gisaxs``: the grazing-incidence transformation and the two standard cuts;
* ``block``: an n x n coarser grid, for the 2D outputs only.

No pixel splitting here: a pixel goes whole into the bin of its centre. That is why the
default radial curve still comes from pyFAI with split pixels; this path is used when a
statistic other than the mean, direct log bins, or a 2D / cut output is asked for.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class PixelSet:
    """float32 throughout (a 9-tile panorama is ~10 M pixels)."""
    q: np.ndarray        # nm^-1
    chi: np.ndarray      # deg
    v: np.ndarray        # corrected intensity
    var: np.ndarray      # its variance
    x_mm: np.ndarray     # lab position on the detector plane relative to the beam (horizontal)
    y_mm: np.ndarray     # (vertical, up positive)
    dist_m: float
    wl_nm: float

    @property
    def qx(self):        # nm^-1, horizontal
        return self.q * np.cos(np.radians(self.chi))

    @property
    def qy(self):        # nm^-1, vertical (up positive)
        return self.q * np.sin(np.radians(self.chi))


def pixel_set(tiles, geoms, masks, comb, flats, norms, *, counts=False, solid_angle=True, polarization=0.0) -> PixelSet:
    parts = {k: [] for k in ("q", "chi", "v", "var", "x", "y")}
    f32 = np.float32
    for m, g, mk, c, f, nf in zip(tiles, geoms, masks, comb, flats, norms):
        ai = g.integrator()
        py, px = m.pixel_size_m
        R, C = np.indices(m.shape)
        x = (C - g.beam_rc[1]) * px * 1e3
        y = -(R - g.beam_rc[0]) * py * 1e3
        L = g.distance_m * 1e3
        rr = np.hypot(x, y)
        tth = np.arctan2(rr, L)
        k = 4 * np.pi / (m.wavelength_m * 1e9)
        if g.rot1 or g.rot2:                                          # tilted calibration: pyFAI's exact 2theta
            tth = np.asarray(ai.twoThetaArray(m.shape))
        q = k * np.sin(tth / 2)
        chi = np.degrees(np.arctan2(y, x))
        corr = np.ones(m.shape) if counts else float(nf) * (f if f is not None else 1.0)
        if not counts and solid_angle:
            corr = corr * (px * py / g.distance_m ** 2) * np.cos(tth) ** 3
        if not counts and polarization is not None:
            corr = corr * ai.polarization(shape=m.shape, factor=polarization)
        ok = ~mk & np.isfinite(c.image)
        def sel(a, ok=ok):
            return np.asarray(a)[ok].astype(f32)
        parts["q"].append(sel(q)); parts["chi"].append(sel(chi))
        parts["v"].append(sel(c.image / corr)); parts["var"].append(sel(c.variance / corr ** 2))
        parts["x"].append(sel(x)); parts["y"].append(sel(y))
        del R, C, x, y, rr, tth, q, chi, corr, ok
    cat = {k: np.concatenate(v) if v else np.array([], f32) for k, v in parts.items()}
    parts.clear()
    return PixelSet(cat["q"], cat["chi"], cat["v"], cat["var"], cat["x"], cat["y"],
                    float(geoms[0].distance_m), float(tiles[0].wavelength_m * 1e9))


def bin1d(x, v, var, edges, stat: str = "mean", clip_sigma: float = 3.0, clip_iter: int = 5, percentile: float = 50.0):
    """(centres, I, sigma, n) per bin. 'mean', 'median' (percentile) or 'clip' (sigma-clipped mean)."""
    idx = np.digitize(x, edges) - 1
    nb = len(edges) - 1
    good = (idx >= 0) & (idx < nb) & np.isfinite(v)
    idx, v, var, x = idx[good], v[good], var[good], x[good]
    order = np.argsort(idx, kind="stable")
    idx, v, var, x = idx[order], v[order], var[order], x[order]
    bounds = np.searchsorted(idx, np.arange(nb + 1))
    cen, I, s, n = [], [], [], []
    for b in range(nb):
        a, e = bounds[b], bounds[b + 1]
        if e - a < 1:
            continue
        vv, ww, xx = v[a:e], var[a:e], x[a:e]
        if stat == "clip":
            keep = np.ones(vv.size, bool)
            for _ in range(max(1, int(clip_iter))):
                mu, sd = vv[keep].mean(), vv[keep].std()
                new = np.abs(vv - mu) <= clip_sigma * sd if sd > 0 else keep
                if new.sum() == keep.sum():
                    break
                keep = new
            vv, ww, xx = vv[keep], ww[keep], xx[keep]
            val = vv.mean()
            err = np.sqrt(ww.sum()) / vv.size
        elif stat == "median":
            val = np.percentile(vv, percentile)
            err = 1.2533 * np.sqrt(ww.sum()) / vv.size
        else:
            val = vv.mean()
            err = np.sqrt(ww.sum()) / vv.size
        cen.append(xx.mean()); I.append(val); s.append(err); n.append(vv.size)
    return np.array(cen), np.array(I), np.array(s), np.array(n)


def block(ps: PixelSet, n: int) -> PixelSet:
    """An n x n coarser grid for the 2D outputs: pixels are grouped on a grid of n pixel pitches
    in the lab frame and averaged (the 1D curve never uses this)."""
    if n <= 1 or ps.v.size == 0:
        return ps
    pitch = 0.075 * n
    gx = np.floor(ps.x_mm / pitch).astype(np.int64); gy = np.floor(ps.y_mm / pitch).astype(np.int64)
    key = (gx - gx.min()) * (gy.max() - gy.min() + 1) + (gy - gy.min())
    uk, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    avg = lambda a: np.bincount(inv, weights=a) / cnt
    return PixelSet(avg(ps.q), avg(ps.chi), avg(ps.v), np.bincount(inv, weights=ps.var) / cnt ** 2,
                    avg(ps.x_mm), avg(ps.y_mm), ps.dist_m, ps.wl_nm)


def qmap(ps: PixelSet, nx: int = 500, ny: int = 500):
    """I(qx, qy): mean per cell; empty cells NaN."""
    qx, qy = ps.qx, ps.qy
    ex = np.linspace(qx.min(), qx.max(), nx + 1); ey = np.linspace(qy.min(), qy.max(), ny + 1)
    S, _, _ = np.histogram2d(qy, qx, bins=[ey, ex], weights=ps.v)
    V, _, _ = np.histogram2d(qy, qx, bins=[ey, ex], weights=ps.var)
    N, _, _ = np.histogram2d(qy, qx, bins=[ey, ex])
    with np.errstate(invalid="ignore", divide="ignore"):
        return 0.5 * (ex[1:] + ex[:-1]), 0.5 * (ey[1:] + ey[:-1]), S / N, V / N ** 2


def cake(ps: PixelSet, nq: int, nchi: int):
    eq = np.linspace(ps.q.min(), ps.q.max(), nq + 1); ec = np.linspace(-180, 180, nchi + 1)
    S, _, _ = np.histogram2d(ps.chi, ps.q, bins=[ec, eq], weights=ps.v)
    N, _, _ = np.histogram2d(ps.chi, ps.q, bins=[ec, eq])
    with np.errstate(invalid="ignore", divide="ignore"):
        return 0.5 * (eq[1:] + eq[:-1]), 0.5 * (ec[1:] + ec[:-1]), S / N


def line_cuts(ps: PixelSet, which: str = "b", width_px: float = 5, offset_px: float = 0, npt: int = 500) -> dict:
    """Strips through the beam: 'h' horizontal (I vs signed qx), 'v' vertical (I vs signed qy), 'b' both."""
    w, off = width_px * 0.075 / 2, offset_px * 0.075
    out = {}
    for name, sel, coord in (("cut_h", np.abs(ps.y_mm - off) <= w, ps.q * np.sign(ps.x_mm)),
                             ("cut_v", np.abs(ps.x_mm - off) <= w, ps.q * np.sign(ps.y_mm))):
        if which not in ("b", name[-1]) or sel.sum() < 10:
            continue
        c = coord[sel]
        edges = np.linspace(c.min(), c.max(), npt + 1)
        x, I, s, _ = bin1d(c, ps.v[sel], ps.var[sel], edges)
        out[name] = (x, I, s)
    return out


def gisaxs(ps: PixelSet, alpha_i_deg: float, yoneda_qz: float | None = None, width: float = 0.05, npt: int = 500) -> dict:
    """Grazing incidence: q_y (in the sample plane, across the beam) and q_z (normal to the sample)
    from the exit angles, k = 2 pi / lambda:
        alpha_f = atan(y / L) - alpha_i,  2theta_f = atan(x / sqrt(L^2 + y^2))
        q_y = k cos(alpha_f) sin(2theta_f),  q_z = k (sin(alpha_f) + sin(alpha_i))
    The direct beam is the origin of x, y (the beam centre). Cuts: I(q_y) along the Yoneda band
    (q_z = yoneda_qz +- width, default: the band at the critical angle is not known here, so the
    q_z of maximum intensity off the specular is used) and I(q_z) at q_y = 0 (+- width)."""
    ai = np.radians(alpha_i_deg)
    L = ps.dist_m * 1e3
    k = 2 * np.pi / ps.wl_nm
    af = np.arctan2(ps.y_mm, L) - ai
    tf = np.arctan2(ps.x_mm, np.hypot(L, ps.y_mm))
    qy = k * np.cos(af) * np.sin(tf)
    qz = k * (np.sin(af) + np.sin(ai))
    out = {"qy": qy, "qz": qz}
    if yoneda_qz is None:
        sel = (np.abs(qy) > 3 * width) & (qz > 0)
        if sel.sum() > 50:
            edges = np.linspace(qz[sel].min(), qz[sel].max(), 200)
            xc, Iz, _, _ = bin1d(qz[sel], ps.v[sel], ps.var[sel], edges)
            yoneda_qz = float(xc[np.nanargmax(Iz)]) if xc.size else None
    if yoneda_qz is not None:
        band = np.abs(qz - yoneda_qz) <= width
        if band.sum() > 10:
            out["gi_qy"] = bin1d(qy[band], ps.v[band], ps.var[band], np.linspace(qy[band].min(), qy[band].max(), npt + 1))[:3]
    spec = np.abs(qy) <= width
    if spec.sum() > 10:
        out["gi_qz"] = bin1d(qz[spec], ps.v[spec], ps.var[spec], np.linspace(qz[spec].min(), qz[spec].max(), npt + 1))[:3]
    out["yoneda_qz"] = yoneda_qz
    return out
