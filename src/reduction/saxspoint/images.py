"""2D images of one measurement for the eye: the detector image (all tiles stitched, mm from the
beam) and the q-map (q_x, q_y, transmission geometry), in counts per pixel summed over the frames used,
and the cake: the same counts against q and the azimuthal angle chi (2 deg bins).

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
    """I(q, chi): counts per pixel against q (nm^-1, across, nq linear bins) and the azimuthal angle chi
    (deg; 0 = right, 90 = up, seen from the sample; nchi bins, 2 deg by default), the frames used summed.
    Where tiles overlap, a cell takes the tile whose pixels lie farthest from its edge (as the q-map)."""
    per = []
    for m, g, mk, cnt in zip(tiles, geoms, masks, _counts(comb, tiles)):
        q, chi, edge = _q_chi(m, g)
        ok = ~mk & np.isfinite(cnt) & (q > 0)
        if ok.any():
            per.append((q[ok], chi[ok], cnt[ok], edge[ok].astype(float)))
        del q, chi, edge
    if not per:
        return {"image": np.full((1, 1), np.nan), "extent": [0, 1, -180, 180], "origin": "lower", "kind": "cake",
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
    with np.errstate(invalid="ignore", divide="ignore"):
        img = np.where(N > 0, S / N, np.nan)
    return {"image": img, "extent": [float(eq[0]), float(eq[-1]), -180.0, 180.0], "origin": "lower", "kind": "cake",
            "xlabel": "q (nm$^{-1}$)", "ylabel": "χ (°)  0 = right, 90 = up",
            "q": 0.5 * (eq[1:] + eq[:-1]), "chi": 0.5 * (ec[1:] + ec[:-1]), "pixels": N}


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
            if im.get("kind") == "cake":                                # q across, chi up, log counts per pixel
                from matplotlib.colors import LogNorm                   # noqa: PLC0415
                import copy                                             # noqa: PLC0415
                fig, ax = plt.subplots(figsize=(7.6, 6.0))
                inten = im["image"]
                pos = inten[np.isfinite(inten) & (inten > 0)]
                lo, hi = (np.percentile(pos, [1, 99.5]) if pos.size else (1, 10))
                lo = max(lo, hi / 1e5)
                cmi = copy.copy(plt.get_cmap("magma")); cmi.set_bad((1, 1, 1, 0)); cmi.set_under("black")
                art = ax.imshow(np.where(inten == 0, lo * 0.1, inten), origin="lower", extent=im["extent"], cmap=cmi,
                                norm=LogNorm(lo, hi), interpolation="nearest", aspect="auto")
                ax.set_yticks(range(-180, 181, 45))
                fig.colorbar(art, ax=ax, fraction=0.046, pad=0.03, extend="both", label="counts per pixel (all frames)")
                ny, nx = inten.shape
                ax.text(1.0, -0.12, f"{nx} q bins x {ny} χ bins ({360 / ny:g}°); black: 0 counts · white: no data",
                        transform=ax.transAxes, ha="right", fontsize=8, color="0.4")
                ax.set_xlabel(im["xlabel"]); ax.set_ylabel(im["ylabel"]); ax.set_title(title, fontsize=10)
            else:
                fig, ax = plt.subplots(figsize=(7.2, 6.4))
                art, info = render(ax, im["image"], im["extent"], origin=im["origin"], label="counts per pixel (all frames)")
                ax.set_aspect("equal")
                fig.colorbar(art, ax=ax, fraction=0.046, extend="both", label=info["label"])
            if im.get("kind") != "cake":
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
            extra = {k: im[k] for k in ("qx", "qy", "q", "chi", "pixels") if k in im}
            key = "counts_per_pixel"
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
                                                   "units": "counts per pixel", "x": im["xlabel"], "y": im["ylabel"]}).write(str(p))
        else:
            continue
        written.append(str(p))
    return written
