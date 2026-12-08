"""Colour scales for 2D images (stitched panoramas, q-maps), chosen from the data.

Detector images of weak scatterers are sparse: most pixels hold 0 or 1 count, a few near the
beam hold 10^4. A fixed or whole-image percentile scale then spends the colours on the beam
core and shows the rest as noise. Here:

* ``auto_bin``: if most valid cells are 0, average n x n cells (n as small as gives fewer than
  30 % zeros, at most 4: coarser hides the detail), so a ring of 0.2 counts per pixel shows as a ring;
* ``auto_limits``: the scale is set on the image without its brightest core (the inner 2 % of
  the covered area round the beam, when the radius is known), from the 2nd to the 99.5th
  percentile of the non-zero cells, and at most 4 decades;
* ``render``: log colour scale, 0 counts drawn black (below the scale), no data (masked
  pixels, outside the panorama) left blank, values above the scale (the beam core) at the top colour; the colour bar says so.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np


def auto_bin(img: np.ndarray, max_zero_fraction: float = 0.3, choices=(1, 2, 3, 4)) -> tuple[np.ndarray, int]:
    """Average n x n blocks (masked cells ignored) for the smallest n that leaves fewer than
    ``max_zero_fraction`` of the valid cells at 0. Returns (image, n)."""
    img = np.asarray(img, float)
    best = (img, 1)
    for n in choices:
        if n == 1:
            b = img
        else:
            h, w = (img.shape[0] // n) * n, (img.shape[1] // n) * n
            blk = img[:h, :w].reshape(h // n, n, w // n, n)
            with np.errstate(invalid="ignore"):
                cnt = np.isfinite(blk).sum(axis=(1, 3))
                b = np.where(cnt > 0, np.nansum(blk, axis=(1, 3)) / np.maximum(cnt, 1), np.nan)
        v = b[np.isfinite(b)]
        best = (b, n)
        if v.size == 0 or np.mean(v == 0) < max_zero_fraction:
            break
    return best


def auto_limits(img: np.ndarray, radius: np.ndarray | None = None, core_fraction: float = 0.02,
                lo_pct: float = 2.0, hi_pct: float = 99.5, max_decades: float = 4.0) -> tuple[float, float]:
    """(vmin, vmax) for a log scale from the data, leaving out the bright core round the beam."""
    img = np.asarray(img, float)
    ok = np.isfinite(img) & (img > 0)
    if radius is not None and ok.any():
        r = np.asarray(radius, float)
        rc = np.percentile(r[np.isfinite(img)], 100 * core_fraction)
        sel = ok & (r > rc)
        if sel.sum() > 50:
            ok = sel
    v = img[ok]
    if v.size == 0:
        return 0.1, 1.0
    vmax = float(np.percentile(v, hi_pct))
    vmin = float(np.percentile(v, lo_pct))
    vmax = max(vmax, vmin * 1.5)
    vmin = max(vmin, vmax / 10 ** max_decades)
    return vmin, vmax


def radius_grid(shape, extent, origin: str = "lower") -> np.ndarray:
    """Distance of every cell from (0, 0) for an image drawn with ``extent`` (x0, x1, y0, y1)."""
    ny, nx = shape
    x = np.linspace(extent[0], extent[1], nx)
    y = np.linspace(extent[2], extent[3], ny) if origin == "lower" else np.linspace(extent[3], extent[2], ny)
    return np.hypot(*np.meshgrid(x, y))


def render(ax, img: np.ndarray, extent=None, *, origin: str = "lower", label: str = "counts per pixel",
           bin_sparse: bool = True, cmap: str = "magma"):
    """Draw ``img`` on ``ax`` with a data-driven log scale. Returns (image artist, info)."""
    import copy                                                        # noqa: PLC0415
    import matplotlib.pyplot as plt                                    # noqa: PLC0415
    from matplotlib.colors import LogNorm                              # noqa: PLC0415
    n = 1
    if bin_sparse:
        img, n = auto_bin(img)
    radius = radius_grid(img.shape, extent, origin) if extent is not None else None
    vmin, vmax = auto_limits(img, radius)
    cm = copy.copy(plt.get_cmap(cmap))
    cm.set_under("black")
    cm.set_bad((1, 1, 1, 0))                                           # no data: blank (the page shows through)
    cm.set_over(cm(1.0))
    show = np.where(img == 0, vmin * 0.1, img)                         # 0 counts: below the scale, black
    art = ax.imshow(show, origin=origin, extent=extent, norm=LogNorm(vmin, vmax), cmap=cm, interpolation="nearest")
    lab = label + (f" (mean of {n} x {n} cells)" if n > 1 else "") + "\nblack: 0 counts · white: no data"
    return art, {"vmin": vmin, "vmax": vmax, "bin": n, "label": lab}


def save_png(img: np.ndarray, path: Path, extent=None, *, title: str = "", label: str = "counts per pixel",
             xlabel: str = "x (mm)", ylabel: str = "y (mm)", origin: str = "lower") -> dict:
    """One image with its colour bar, using the platform's matplotlib lock."""
    import matplotlib                                                  # noqa: PLC0415
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt                                    # noqa: PLC0415
    try:
        from src.plot_lock import MPL_LOCK as lock                     # noqa: PLC0415
    except Exception:                                                  # noqa: BLE001
        import threading                                               # noqa: PLC0415
        lock = threading.Lock()
    with lock:
        fig, ax = plt.subplots(figsize=(7, 6))
        art, info = render(ax, img, extent, origin=origin, label=label)
        fig.colorbar(art, ax=ax, fraction=0.046, extend="both", label=info["label"])
        if extent is not None:
            ax.set_xlabel(xlabel); ax.set_ylabel(ylabel)
        else:
            ax.set_axis_off()
        if title:
            ax.set_title(title, fontsize=10)
        fig.savefig(path, dpi=100, bbox_inches="tight")
        plt.close(fig)
    return info
