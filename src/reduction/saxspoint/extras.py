"""The remaining SAXSanalysis-type tools:

* ``rasterize``: masks drawn on the Test image (rectangle, polygon, pie, arc), saved per distance;
* ``capillary_absorption``: self-absorption of a vertical capillary (step 5, "capillary");
* ``lake_desmear``: Lake's iterative desmearing for line collimation (Lake 1967; Advanced), with a
  rectangular slit length or measured length / width profiles (``read_beam_profile``);
* ``absolute_factor`` / ``glassy_carbon_factor``: the absolute-scale check (water, NIST SRM 3600);
* ``read_sast``: settings from a SAXSanalysis template (.sast).
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np


# ── drawn masks ──────────────────────────────────────────────────────────────
def rasterize(shape, shapes: list[dict]) -> np.ndarray:
    """True inside any shape. Coordinates are pixel (row, col) of the detector image.
    rect: r0, c0, r1, c1 · poly: points [[r, c], ...] · pie / arc: r, c (centre), r_in, r_out,
    a0, a1 (deg, counter-clockwise from +col, rows up)."""
    rows, cols = shape
    R, C = np.indices(shape)
    m = np.zeros(shape, bool)
    for s in shapes:
        k = s.get("type")
        if k == "rect":
            r0, r1 = sorted((s["r0"], s["r1"])); c0, c1 = sorted((s["c0"], s["c1"]))
            m |= (R >= r0) & (R <= r1) & (C >= c0) & (C <= c1)
        elif k == "poly":
            from matplotlib.path import Path as MPath                     # noqa: PLC0415
            pts = np.asarray(s["points"], float)
            if len(pts) >= 3:
                inside = MPath(pts[:, ::-1]).contains_points(np.c_[C.ravel(), R.ravel()]).reshape(shape)
                m |= inside
        elif k in ("pie", "arc"):
            dr, dc = -(R - s["r"]), C - s["c"]
            rad = np.hypot(dr, dc)
            ang = np.degrees(np.arctan2(dr, dc)) % 360
            a0, a1 = s.get("a0", 0) % 360, s.get("a1", 360) % 360 or 360
            in_ang = (ang >= a0) & (ang <= a1) if a0 < a1 else (ang >= a0) | (ang <= a1)
            r_in = s.get("r_in", 0.0) if k == "arc" else 0.0
            m |= in_ang & (rad >= r_in) & (rad <= s.get("r_out", 1e9))
    return m


# ── capillary self-absorption ────────────────────────────────────────────────
def capillary_absorption(x_mm, y_mm, L_mm, T: float, n: int = 64) -> np.ndarray:
    """Self-absorption factor (relative to the forward direction, which T already divides out)
    of a vertical capillary filled with the sample, the beam through its centre. With mu R from
    T = exp(-2 mu R), a scattering point at depth z on the beam path sees the paths
        in = z + R,   out = (-z cos phi + sqrt(R^2 - z^2 sin^2 phi)) / cos psi
    with phi the horizontal and psi the vertical exit angle; A = <exp(-mu (in + out))> / T."""
    if not (0 < T < 1):
        return np.ones(np.shape(x_mm))
    muR = -np.log(T) / 2.0
    phi = np.arctan2(np.asarray(x_mm), L_mm)
    psi = np.arctan2(np.asarray(y_mm), np.hypot(x_mm, L_mm))
    z = (np.arange(n) + 0.5) / n * 2 - 1                                 # in units of R
    cphi, sphi = np.cos(phi)[..., None], np.sin(phi)[..., None]
    out = (-z * cphi + np.sqrt(np.clip(1 - (z * sphi) ** 2, 0, None))) / np.cos(psi)[..., None]
    A = np.exp(-muR * ((z + 1) + out)).mean(axis=-1)
    return A / T


# ── desmearing (line collimation) ────────────────────────────────────────────
def slit_smear(q, I, length_q: float = 0.0, n: int = 200, *, length=None, width=None):
    """Line-collimation smearing. Rectangular slit length of half length ``length_q``:
    I_s(q) = (1 / 2L) int_{-L}^{L} I(sqrt(q^2 + u^2)) du; or measured profiles, each a pair
    (offsets in q, weights): ``length`` along the slit, ``width`` across it:
    I_s(q) = sum_t sum_u W(t) P(u) I(sqrt((q + t)^2 + u^2))."""
    q = np.asarray(q, float)
    I = np.asarray(I, float)
    if length is None:
        u, wu = np.linspace(-length_q, length_q, n), np.full(n, 1.0 / n)
    else:
        u, wu = np.asarray(length[0], float), np.asarray(length[1], float) / np.sum(length[1])
    t, wt = (np.array([0.0]), np.array([1.0])) if width is None else \
        (np.asarray(width[0], float), np.asarray(width[1], float) / np.sum(width[1]))
    out = np.zeros_like(q)
    for tj, wj in zip(t, wt):
        qq = np.sqrt((q[:, None] + tj) ** 2 + u[None, :] ** 2)
        out += wj * (np.interp(qq, q, I, right=I[-1]) @ wu)
    return out


def lake_desmear(q, I_exp, length_q: float = 0.0, iterations: int = 30, *, length=None, width=None):
    """Lake (1967): I_{n+1} = I_n * I_exp / smear(I_n), starting from I_0 = I_exp."""
    I = np.asarray(I_exp, float).copy()
    for _ in range(int(iterations)):
        s = slit_smear(q, I, length_q, length=length, width=width)
        with np.errstate(divide="ignore", invalid="ignore"):
            I = np.where(s > 0, I * I_exp / s, I)
    return I


def read_beam_profile(path: str | Path):
    """A measured beam profile: (x_mm, length weights, width weights or None).

    * text (.txt / .dat / .csv): columns x (mm on the detector), weight along the slit, and
      optionally a third column, weight across it; '#' lines are comments.
    * a SAXSdrive .h5z of the beam (read like any measurement): its direct-beam image (else
      the summed frames), projected onto the rows (length, horizontal line) and the columns
      (width), offsets from the brightest pixel."""
    p = Path(path)
    if p.suffix.lower() in (".h5z", ".h5"):
        from .reader import read_measurement                            # noqa: PLC0415
        m = read_measurement(p)
        img = m.direct_beam if m.direct_beam is not None else np.nansum(m.frames, axis=0)
        img = np.nan_to_num(np.asarray(img, float))
        img = np.clip(img - np.median(img), 0, None)
        r0, c0 = np.unravel_index(np.argmax(img), img.shape)
        py, px = m.pixel_size_m
        L = img.sum(axis=0)                                            # along the line (columns)
        W = img.sum(axis=1)                                            # across it (rows)
        xl = (np.arange(img.shape[1]) - c0) * px * 1e3
        xw = (np.arange(img.shape[0]) - r0) * py * 1e3
        return xl, L, (xw, W)
    a = np.loadtxt(p, comments="#", delimiter="," if p.suffix.lower() == ".csv" else None, ndmin=2)
    if a.shape[1] < 2:
        raise ValueError(f"{p.name}: need columns x (mm) and weight")
    return a[:, 0], a[:, 1], ((a[:, 0], a[:, 2]) if a.shape[1] > 2 else None)


def prepare_profile(x, w, *, centre_range=None, smooth: int = 5, points: int = 100):
    """Centre (weighted mean of x within ``centre_range``, else over all), smooth (moving
    average of ``smooth`` points), drop the negative wings, and resample to ``points``."""
    x, w = np.asarray(x, float), np.clip(np.asarray(w, float), 0, None)
    o = np.argsort(x); x, w = x[o], w[o]
    lo, hi = (list(centre_range or []) + [None, None])[:2]
    sel = (x >= (-np.inf if lo is None else float(lo))) & (x <= (np.inf if hi is None else float(hi)))
    if w[sel].sum() > 0:
        x = x - (x[sel] * w[sel]).sum() / w[sel].sum()
    if smooth and smooth > 1:
        w = np.convolve(w, np.ones(int(smooth)) / int(smooth), mode="same")
    keep = w > 1e-3 * w.max() if w.max() > 0 else np.ones_like(w, bool)
    x, w = x[keep], w[keep]
    if points and len(x) > 1:
        xn = np.linspace(x[0], x[-1], int(points))
        w, x = np.interp(xn, x, w), xn
    return x, w / w.sum()


def mm_to_q(x_mm, distance_mm: float, wl_nm: float):
    """Offsets on the detector (mm) to offsets in q (nm^-1), with their sign."""
    x = np.asarray(x_mm, float)
    return np.sign(x) * 4 * np.pi / wl_nm * np.sin(0.5 * np.arctan(np.abs(x) / distance_mm))


# ── absolute-scale check ─────────────────────────────────────────────────────
WATER_20C = 0.01632       # cm^-1 at 20 °C (Orthaber et al. 2000)


def water_expected(temp_C: float = 20.0) -> float:
    """dSigma/dOmega of water, cm^-1, scaled by the isothermal compressibility and T
    (Orthaber 2000: 0.01632 cm^-1 at 20 °C; about 0.0164 at 25 °C)."""
    # kappa_T (1e-11 1/Pa): 45.9 at 20 °C, 45.2 at 25 °C, 44.4 at 30 °C (CRC); I ~ kB T kappa_T
    temps = np.array([10, 20, 25, 30, 40]); kap = np.array([47.8, 45.9, 45.2, 44.4, 44.3])
    k = np.interp(temp_C, temps, kap)
    return WATER_20C * ((temp_C + 273.15) * k) / (293.15 * 45.9)


def absolute_factor(q_w, I_water, q_e, I_empty, thickness_mm: float, temp_C: float = 20.0,
                    q_range=(1.0, 3.0)) -> dict:
    """K so that K * (I_water - I_empty) / d = the water plateau (relative units -> cm^-1)."""
    sel = (q_w >= q_range[0]) & (q_w <= q_range[1])
    net = I_water[sel] - np.interp(q_w[sel], q_e, I_empty)
    plateau = float(np.median(net)) / (thickness_mm / 10.0)
    expected = water_expected(temp_C)
    return {"K": expected / plateau if plateau > 0 else None, "plateau_rel_per_cm": plateau,
            "expected_cm-1": expected, "q_range": list(q_range), "flatness": float(np.std(net) / np.mean(net)) if net.size else None}


def glassy_carbon_factor(q, I_gc_per_cm, certified_csv: str | Path) -> dict:
    """K from glassy carbon (NIST SRM 3600): median of certified / measured over the shared q."""
    a = np.loadtxt(certified_csv, delimiter=",", comments="#", ndmin=2)
    qc, Ic = a[:, 0], a[:, 1]
    lo, hi = max(q.min(), qc.min()), min(q.max(), qc.max())
    sel = (q >= lo) & (q <= hi)
    r = np.interp(q[sel], qc, Ic) / I_gc_per_cm[sel]
    return {"K": float(np.median(r)), "spread": float(np.std(r) / np.median(r)), "q_range": [float(lo), float(hi)]}


# ── SAXSanalysis template (.sast) ────────────────────────────────────────────
def read_sast(path: str | Path) -> dict:
    """The settings a SAXSanalysis template sets, as a partial settings dict, plus the
    calibration .xml files it applies. Tools read: Frame Averager (MedianFrames), Binning 2D
    combiner (Average), Zero Point By Moments (box, recalculate), Beamline Parameter Fit Applier
    (path), Masking (MinVal, MaxVal), Data Reduction (NumBins, AutoBinning, mode)."""
    t = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    g = lambda tag: (re.search(fr"<{tag}>([^<]*)</{tag}>", t) or [None, None])[1]        # noqa: E731
    out: dict = {"frames": {}, "masks": {}, "integration": {}}
    mf = g("MedianFrames")
    if mf and mf.strip() not in ("0", ""):
        out["frames"].update({"mode": "median", "median_n": int(mf)})
    if g("Average") is not None:
        out["stitch_average"] = g("Average").strip().lower() == "true"
    xm = re.search(r"Zero Point By Moments 2D.*?<XMax>([^<]+)</XMax>", t, re.S)
    if xm:
        out["integration"]["centre"] = "beam_image"
        out["integration"]["centre_box_mm"] = round(abs(float(xm.group(1))) * 1e3, 2)
    lo, hi = g("MinVal"), g("MaxVal")
    if lo is not None and hi is not None:
        out["masks"].update({"threshold_on": True, "threshold": [float(lo), float(hi)]})
    nb, auto = g("NumBinsName"), g("AutoBinningName")
    if nb and (auto or "").strip().lower() == "false":
        out["integration"].update({"npt_mode": "n", "npt": int(nb)})
    xmls = re.findall(r"<Path>([^<]*Calibration[^<]*\.xml)</Path>", t)
    return {"settings": out, "calibration_xml": [Path(x.replace("\\", "/")).name for x in xmls]}
