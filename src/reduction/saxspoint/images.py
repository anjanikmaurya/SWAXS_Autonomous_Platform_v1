"""2D images of one measurement for the eye: the detector image (all tiles stitched, mm from the
beam) and the q-map (q_x, q_y, transmission geometry), in counts per pixel summed over the frames used,
and the cake: q against the azimuthal angle chi, each q column divided by its mean round the ring, so
any change of intensity with direction (orientation, texture, the holder shadow) stands out as colour.

* Every measured pixel is shown: only bad pixels, module gaps, beamstop and direct beam are
  masked (the holder shadow and the 2theta cut belong to the 1D curves; seeing the shadow here is
  the check of that cut).
* Where tiles overlap each cell comes from one tile, the one whose pixels lie farthest from its
  edge (panorama.stitch); the q-map does the same.
* Colour scale from the data (display.py). Figures in any of png, jpg, tif, pdf, svg; the arrays
  optionally as npz (with the axes), 32-bit tif or edf (image only).

Written by the pipeline to ``<out>/<images_2d_folder>`` (default 1D/SAXS/Reduction/2D) as
``<sample>_<config>_<source>_<index>_detector.<ext>``, ``..._qmap.<ext>`` and ``..._cake.<ext>``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

FIGURE_FORMATS = ("png", "jpg", "tif", "pdf", "svg")
DATA_FORMATS = ("npz", "tif", "edf")


def _counts(comb, tiles):
    """Total counts per pixel over the frames used (the combined image is the mean frame)."""
    out = []
    for c, m in zip(comb, tiles):
        n = len(c.used) if c.used else m.frames.shape[0]
        out.append(np.asarray(c.image, float) * n)
    return out


def detector_image(tiles, geoms, masks, comb) -> dict:
    """The stitched detector image: counts per pixel, extent (mm from the beam), origin 'upper'."""
    from .correct import Combined                                      # noqa: PLC0415
    from .panorama import stitch                                       # noqa: PLC0415
    cc = [Combined(image=i, variance=i.copy(), count_time=c.count_time) for i, c in zip(_counts(comb, tiles), comb)]
    st = stitch(tiles, geoms, masks, cc)
    return {"image": st["image"], "extent": st["extent_mm"], "origin": "upper",
            "xlabel": "x (mm, from the beam)", "ylabel": "y (mm)"}


def qmap_image(tiles, geoms, masks, comb, cells: int | None = None) -> dict:
    """I(q_x, q_y): q_x = q cos(chi), q_y = q sin(chi); counts per pixel, one tile per cell."""
    per = []
    for m, g, mk, cnt in zip(tiles, geoms, masks, _counts(comb, tiles)):
        py, px = m.pixel_size_m
        R, C = np.indices(m.shape)
        x = (C - g.beam_rc[1]) * px
        y = -(R - g.beam_rc[0]) * py
        tth = np.arctan2(np.hypot(x, y), g.distance_m) if not (g.rot1 or g.rot2) else g.two_theta()
        q = 4 * np.pi / (m.wavelength_m * 1e9) * np.sin(tth / 2)
        chi = np.arctan2(y, x)
        ok = ~mk & np.isfinite(cnt)
        if not ok.any():
            continue
        edge = np.minimum(np.minimum(R, m.shape[0] - 1 - R), np.minimum(C, m.shape[1] - 1 - C))
        per.append(((q * np.cos(chi))[ok], (q * np.sin(chi))[ok], cnt[ok], edge[ok].astype(float)))
        del R, C, x, y, tth, q, chi, edge
    if not per:
        return {"image": np.full((1, 1), np.nan), "extent": [0, 1, 0, 1], "origin": "lower",
                "xlabel": "$q_x$ (nm$^{-1}$)", "ylabel": "$q_y$ (nm$^{-1}$)"}
    qx0 = min(p[0].min() for p in per); qx1 = max(p[0].max() for p in per)
    qy0 = min(p[1].min() for p in per); qy1 = max(p[1].max() for p in per)
    if cells is None:                         # about one cell per pixel across the panorama
        cells = int(np.clip(np.sqrt(sum(p[0].size for p in per)) * 1.1, 200, 1600))
    nx = cells
    ny = max(1, int(round(cells * (qy1 - qy0) / max(qx1 - qx0, 1e-12))))
    ex, ey = np.linspace(qx0, qx1, nx + 1), np.linspace(qy0, qy1, ny + 1)
    S = np.zeros((ny, nx)); N = np.zeros((ny, nx)); best = np.full((ny, nx), -1.0)
    for qx, qy, v, e in per:
        s_, _, _ = np.histogram2d(qy, qx, bins=[ey, ex], weights=v)
        n_, _, _ = np.histogram2d(qy, qx, bins=[ey, ex])
        e_, _, _ = np.histogram2d(qy, qx, bins=[ey, ex], weights=e)
        with np.errstate(invalid="ignore", divide="ignore"):
            sc = np.where(n_ > 0, e_ / n_, -1.0)
        t = sc > best
        S[t], N[t], best[t] = s_[t], n_[t], sc[t]
    with np.errstate(invalid="ignore", divide="ignore"):
        img = np.where(N > 0, S / N, np.nan)
    return {"image": img, "extent": [float(ex[0]), float(ex[-1]), float(ey[0]), float(ey[-1])], "origin": "lower",
            "xlabel": "$q_x$ (nm$^{-1}$)", "ylabel": "$q_y$ (nm$^{-1}$)",
            "qx": 0.5 * (ex[1:] + ex[:-1]), "qy": 0.5 * (ey[1:] + ey[:-1])}


def _q_chi(m, g):
    py, px = m.pixel_size_m
    R, C = np.indices(m.shape)
    x = (C - g.beam_rc[1]) * px
    y = -(R - g.beam_rc[0]) * py
    tth = np.arctan2(np.hypot(x, y), g.distance_m) if not (g.rot1 or g.rot2) else g.two_theta()
    q = 4 * np.pi / (m.wavelength_m * 1e9) * np.sin(tth / 2)
    edge = np.minimum(np.minimum(R, m.shape[0] - 1 - R), np.minimum(C, m.shape[1] - 1 - C))
    return q, np.degrees(np.arctan2(y, x)), edge


def cake_image(tiles, geoms, masks, comb, nq: int = 400, nchi: int = 180) -> dict:
    """I(q, chi) / <I>_chi(q): q (nm^-1) across, chi (deg; 0 = right, 90 = up, seen from the sample)
    up. Counts per pixel, one tile per cell where tiles overlap, then each q column divided by its
    mean over the directions measured; 1 = the ring average. No data: blank."""
    per = []
    for m, g, mk, cnt in zip(tiles, geoms, masks, _counts(comb, tiles)):
        q, chi, edge = _q_chi(m, g)
        ok = ~mk & np.isfinite(cnt) & (q > 0)
        if ok.any():
            per.append((q[ok], chi[ok], cnt[ok], edge[ok].astype(float)))
        del q, chi, edge
    if not per:
        return {"image": np.full((1, 1), np.nan), "extent": [0, 1, -180, 180], "origin": "lower", "kind": "ratio",
                "xlabel": "q (nm$^{-1}$)", "ylabel": "χ (°)"}
    q0 = min(p[0].min() for p in per); q1 = max(p[0].max() for p in per)
    eq, ec = np.linspace(q0, q1, nq + 1), np.linspace(-180, 180, nchi + 1)
    S = np.zeros((nchi, nq)); N = np.zeros((nchi, nq)); best = np.full((nchi, nq), -1.0)
    for q, chi, v, e in per:
        s_, _, _ = np.histogram2d(chi, q, bins=[ec, eq], weights=v)
        n_, _, _ = np.histogram2d(chi, q, bins=[ec, eq])
        e_, _, _ = np.histogram2d(chi, q, bins=[ec, eq], weights=e)
        with np.errstate(invalid="ignore", divide="ignore"):
            sc = np.where(n_ > 0, e_ / n_, -1.0)
        t = sc > best
        S[t], N[t], best[t] = s_[t], n_[t], sc[t]
    # merge neighbouring q columns where the counts are low, so a cell's Poisson noise (1/sqrt(counts))
    # stays near 5 % and a real change with direction is not lost in noise (up to 8 columns)
    med = float(np.nanmedian(S[N > 0])) if (N > 0).any() else 0.0
    k = int(np.clip(np.ceil(400.0 / med), 1, 8)) if med > 0 else 1
    if k > 1:
        n = (nq // k) * k
        S = S[:, :n].reshape(nchi, -1, k).sum(axis=2)
        N = N[:, :n].reshape(nchi, -1, k).sum(axis=2)
        eq = eq[: n + 1: k]
    with np.errstate(invalid="ignore", divide="ignore"):
        img = np.where(N > 0, S / N, np.nan)
        ring = np.nanmean(img, axis=0)
        rel = img / np.where(ring > 0, ring, np.nan)[None, :]
        noise = np.where(S > 0, 1 / np.sqrt(S), np.inf)           # relative Poisson error of each cell
    return {"image": rel, "extent": [float(eq[0]), float(eq[-1]), -180.0, 180.0], "origin": "lower", "kind": "ratio",
            "xlabel": "q (nm$^{-1}$)", "ylabel": "χ (°)  0 = right, 90 = up",
            "q": 0.5 * (eq[1:] + eq[:-1]), "chi": 0.5 * (ec[1:] + ec[:-1]), "ring_mean": ring, "noise": noise,
            "intensity": img,
            "q_merged": k}


def _render_ratio(ax, img, extent, noise=None):
    """Intensity / ring mean on a LOG colour scale centred at 1 (a ratio: half and double are equally
    far from 1). The range, 1/f to f, is set by the cells whose counting noise is below 5 % (10 % if
    too few), so the noisiest cells at high q do not set it: f = the 98th percentile of max(r, 1/r)
    there, rounded up to 1.05, 1.1, 1.2, 1.5, 2, 3, 5 or 10. Cells beyond the range take the end colours."""
    import copy                                                        # noqa: PLC0415
    import matplotlib.pyplot as plt                                    # noqa: PLC0415
    from matplotlib.colors import LogNorm                              # noqa: PLC0415
    fin = np.isfinite(img) & (img > 0)
    ok = fin
    if noise is not None:
        for lim in (0.05, 0.10):
            sel = fin & (noise < lim)
            if sel.sum() >= max(50, 0.1 * fin.sum()):
                ok = sel
                break
    r = img[ok]
    f = float(np.percentile(np.maximum(r, 1 / r), 98)) if r.size else 2.0
    steps = np.array([1.05, 1.1, 1.2, 1.5, 2.0, 3.0, 5.0, 10.0])
    f = float(steps[min(np.searchsorted(steps, f), steps.size - 1)])
    cm = copy.copy(plt.get_cmap("RdBu_r"))
    cm.set_bad((1, 1, 1, 0))
    show = np.where(np.isfinite(img) & (img <= 0), 1e-9, img)          # zero counts: the darkest blue
    art = ax.imshow(show, origin="lower", extent=extent, cmap=cm, norm=LogNorm(1 / f, f),
                    interpolation="nearest", aspect="auto")
    return art, {"label": "I / mean round the ring", "factor": f}


def write(im: dict, base: Path, *, title: str, formats=("png",), data=(), dpi: int = 120) -> list[str]:
    """Figures (one render, saved in each format) and optionally the array itself."""
    import matplotlib                                                  # noqa: PLC0415
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt                                    # noqa: PLC0415
    from .display import render                                        # noqa: PLC0415
    try:
        from src.plot_lock import MPL_LOCK as lock                     # noqa: PLC0415
    except Exception:                                                  # noqa: BLE001
        import threading                                               # noqa: PLC0415
        lock = threading.Lock()
    base.parent.mkdir(parents=True, exist_ok=True)
    written = []
    fmts = [f.lower().lstrip(".") for f in formats if f and f.lower().lstrip(".") in FIGURE_FORMATS]
    if fmts:
        with lock:
            if im.get("kind") == "ratio":                               # cake: intensity on top, I / ring mean below
                fig, (axi, ax) = plt.subplots(2, 1, figsize=(7.2, 10.0), sharex=True)
                from matplotlib.colors import LogNorm                   # noqa: PLC0415
                import copy                                             # noqa: PLC0415
                inten = im.get("intensity", im["image"])
                pos = inten[np.isfinite(inten) & (inten > 0)]
                lo, hi = (np.percentile(pos, [1, 99.5]) if pos.size else (1, 10))
                lo = max(lo, hi / 1e5)
                cmi = copy.copy(plt.get_cmap("magma")); cmi.set_bad((1, 1, 1, 0)); cmi.set_under("black")
                ai = axi.imshow(np.where(inten == 0, lo * 0.1, inten), origin="lower", extent=im["extent"], cmap=cmi,
                                norm=LogNorm(lo, hi), interpolation="nearest", aspect="auto")
                axi.set_yticks(range(-180, 181, 45)); axi.set_ylabel(im["ylabel"])
                fig.colorbar(ai, ax=axi, fraction=0.046, pad=0.03, extend="both", label="counts per pixel (all frames)")
                axi.set_title(title + "\nintensity", fontsize=10)
                art, info = _render_ratio(ax, im["image"], im["extent"], im.get("noise"))
                ax.set_title("the same divided by its mean round each ring (1 = no change with direction)", fontsize=9.5)
                ax.set_yticks(range(-180, 181, 45))
                f = info["factor"]
                cb = fig.colorbar(art, ax=ax, fraction=0.046, pad=0.03, extend="both")
                tk = [1 / f, 1 / np.sqrt(f), 1.0, np.sqrt(f), f]
                cb.set_ticks(tk); cb.minorticks_off()
                cb.set_ticklabels([("ring mean" if abs(t - 1) < 1e-9 else f"x {t:.3g}  ({100 * (t - 1):+.0f} %)") for t in tk])
                cb.set_label("I / mean round the ring" + (f"  (q bins merged {im['q_merged']}x)" if im.get("q_merged", 1) > 1 else ""))
                ax.text(1.0, -0.13, "white: no data", transform=ax.transAxes, ha="right", fontsize=8, color="0.4")
                ax.set_xlabel(im["xlabel"]); ax.set_ylabel(im["ylabel"])
            else:
                fig, ax = plt.subplots(figsize=(7.2, 6.4))
                art, info = render(ax, im["image"], im["extent"], origin=im["origin"], label="counts per pixel (all frames)")
                ax.set_aspect("equal")
                fig.colorbar(art, ax=ax, fraction=0.046, extend="both", label=info["label"])
            if im.get("kind") != "ratio":
                ax.set_xlabel(im["xlabel"]); ax.set_ylabel(im["ylabel"])
                ax.set_title(title, fontsize=10)
            for f in fmts:
                p = base.with_name(base.name + "." + f)
                kw = {"pil_kwargs": {"compression": "tiff_lzw"}} if f == "tif" else {}
                fig.savefig(p, dpi=dpi, bbox_inches="tight", **kw)
                written.append(str(p))
            plt.close(fig)
    arr = np.asarray(im["image"], np.float32)
    for f in (d.lower().lstrip(".") for d in data or ()):
        if f == "npz":
            p = base.with_name(base.name + "_data.npz")
            extra = {k: im[k] for k in ("qx", "qy", "q", "chi", "ring_mean") if k in im}
            key = "intensity_over_ring_mean" if im.get("kind") == "ratio" else "counts_per_pixel"
            np.savez_compressed(p, **{key: arr}, extent=np.asarray(im["extent"]), origin=im["origin"], **extra)
        elif f == "tif":
            from PIL import Image                                       # noqa: PLC0415
            p = base.with_name(base.name + "_data.tif")
            a = arr if im["origin"] == "upper" else arr[::-1]           # first row at the top, as displayed
            Image.fromarray(a, mode="F").save(p)
        elif f == "edf":
            import fabio.edfimage                                       # noqa: PLC0415
            p = base.with_name(base.name + "_data.edf")
            a = arr if im["origin"] == "upper" else arr[::-1]
            fabio.edfimage.EdfImage(data=a, header={"extent": " ".join(f"{v:.6g}" for v in im["extent"]),
                                                   "units": "I / ring mean" if im.get("kind") == "ratio" else "counts per pixel", "x": im["xlabel"], "y": im["ylabel"]}).write(str(p))
        else:
            continue
        written.append(str(p))
    return written
