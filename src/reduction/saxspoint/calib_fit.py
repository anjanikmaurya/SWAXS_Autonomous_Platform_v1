"""Calibration from a standard: fit the sample-detector distance to its rings ("Fit now",
SAXSanalysis Beamline Parameter Fit §6.2.7), and the q check of a reduced standard.

Ring positions (q in nm^-1, from d-spacings):
* AgBeh, silver behenate: lamellar d001 = 5.8380 nm, orders 1-12 (Huang et al. 1993).
* LaB6: cubic, a = 0.41569 nm (NIST SRM 660 series), all hkl with h >= k >= l.
* Si: diamond cubic, a = 0.5431020 nm (NIST SRM 640), allowed hkl only.
* Al2O3, corundum (NIST SRM 676a): the strong lines 012, 104, 110, 113, 024, 116, 214, 300.

The fit works on I(r), the radius on the detector in mm (independent of the distance), so a
wrong distance cannot bias where the peaks are found; then L minimises sum (r_pred - r_obs)^2
with r_pred = L tan(2 asin(q lambda / 4 pi)), over the rings matched within a tolerance.
"""
from __future__ import annotations

import itertools

import numpy as np

A_AGBEH, A_LAB6, A_SI = 5.8380, 0.41569, 0.5431020
AL2O3_D = [0.34797, 0.25508, 0.23795, 0.20853, 0.17398, 0.16015, 0.14045, 0.13737]   # nm
STANDARDS = {"agbeh": "Silver behenate (AgBeh)", "lab6": "LaB6", "si": "Silicon (Si)", "al2o3": "Corundum (Al2O3)"}


def _cubic(a: float, rule) -> list[float]:
    s = set()
    for h, k, l in itertools.product(range(0, 9), repeat=3):
        if h >= k >= l and h + k + l > 0 and rule(h, k, l):
            s.add(h * h + k * k + l * l)
    return sorted(2 * np.pi * np.sqrt(n) / a for n in s)


def _diamond(h, k, l):
    if len({h % 2, k % 2, l % 2}) != 1:            # mixed parity: forbidden
        return False
    if h % 2 == 1:
        return True                                 # all odd
    return (h + k + l) % 4 == 0                     # all even


def ring_q(standard: str, q_max: float = 1e9) -> list[float]:
    std = standard.lower()
    if std == "agbeh":
        q = [2 * np.pi * n / A_AGBEH for n in range(1, 13)]
    elif std == "lab6":
        q = _cubic(A_LAB6, lambda h, k, l: True)
    elif std == "si":
        q = _cubic(A_SI, _diamond)
    elif std == "al2o3":
        q = sorted(2 * np.pi / d for d in AL2O3_D)
    else:
        raise ValueError(f"unknown standard {standard!r}: {', '.join(STANDARDS)}")
    return [x for x in q if x <= q_max]


def _peaks(x, y, min_sep: float):
    from scipy.signal import find_peaks                               # noqa: PLC0415
    ok = np.isfinite(y) & (y > 0)
    x, y = x[ok], y[ok]
    if x.size < 20:
        return np.array([])
    ly = np.log(y)
    w = max(5, int(len(x) // 40) | 1)
    bg = np.convolve(ly, np.ones(w) / w, mode="same")
    d = ly - bg
    step = np.median(np.diff(x))
    idx, prop = find_peaks(d, prominence=max(0.05, 3 * np.nanstd(d[d < np.nanpercentile(d, 70)])),
                           distance=max(1, int(min_sep / step)))
    out = []
    for i in idx:                                                     # parabola through the top 3 points
        if 0 < i < len(x) - 1:
            y0, y1, y2 = d[i - 1], d[i], d[i + 1]
            den = y0 - 2 * y1 + y2
            out.append(x[i] + (0.5 * (y0 - y2) / den * step if den else 0.0))
    return np.array(out)


def r_of_q(q, L_mm, wl_nm):
    return L_mm * np.tan(2 * np.arcsin(np.clip(np.asarray(q) * wl_nm / (4 * np.pi), -1, 1)))


def fit_distance(r_mm: np.ndarray, I: np.ndarray, standard: str, wl_nm: float, L_guess_mm: float,
                 search: float = 0.3, tol_mm: float = 0.4) -> dict:
    """Distance (mm) that puts the standard's rings on the peaks of I(r)."""
    from scipy.optimize import least_squares                          # noqa: PLC0415
    obs = _peaks(np.asarray(r_mm), np.asarray(I), min_sep=0.3)
    if obs.size == 0:
        raise ValueError("no ring found in the image")
    qs = ring_q(standard)
    rmax = float(np.nanmax(r_mm))

    def match(L):
        pred = r_of_q(qs, L, wl_nm)
        pairs = []
        for q, rp in zip(qs, pred):
            if rp > rmax or not np.isfinite(rp):
                continue
            j = np.argmin(np.abs(obs - rp))
            if abs(obs[j] - rp) <= tol_mm:
                pairs.append((q, obs[j]))
        return pairs

    grid = np.linspace(L_guess_mm * (1 - search), L_guess_mm * (1 + search), 1201)
    score = [(len(match(L)), -np.mean([abs(r - r_of_q(q, L, wl_nm)) for q, r in match(L)]) if match(L) else -9e9, L)
             for L in grid]
    best = max(score)
    if best[0] == 0:
        raise ValueError(f"no {STANDARDS.get(standard, standard)} ring matched near {L_guess_mm:.1f} mm")
    pairs = match(best[2])
    qq = np.array([p[0] for p in pairs]); rr = np.array([p[1] for p in pairs])
    res = least_squares(lambda L: r_of_q(qq, L[0], wl_nm) - rr, x0=[best[2]])
    L = float(res.x[0])
    q_obs = 4 * np.pi / wl_nm * np.sin(0.5 * np.arctan(rr / L))
    err = (q_obs - qq) / qq * 100
    return {"distance_mm": L, "rings": [{"q_expected": float(a), "r_mm": float(b), "q_found": float(c), "error_pct": float(e)}
                                        for a, b, c, e in zip(qq, rr, q_obs, err)],
            "n_rings": int(len(pairs)), "max_error_pct": float(np.max(np.abs(err))), "standard": standard}


def q_check(q: np.ndarray, I: np.ndarray, standard: str, limit_pct: float = 0.5) -> dict:
    """Ring positions of a reduced standard vs their known q (the q check, step 4)."""
    obs = _peaks(np.asarray(q), np.asarray(I), min_sep=0.02)
    rows = []
    for qe in ring_q(standard, q_max=float(np.nanmax(q))):
        if qe < np.nanmin(q) or obs.size == 0:
            continue
        j = np.argmin(np.abs(obs - qe))
        if abs(obs[j] - qe) / qe < 0.05:
            rows.append({"q_expected": qe, "q_found": float(obs[j]), "error_pct": float((obs[j] - qe) / qe * 100)})
    worst = max((abs(r["error_pct"]) for r in rows), default=None)
    return {"standard": standard, "rings": rows, "max_error_pct": worst, "limit_pct": limit_pct,
            "pass": worst is not None and worst <= limit_pct}


def fit_from_tiles(tiles, standard: str, L_guess_mm: float | None = None, masks=None, centre: str = "beam_image") -> dict:
    """Fit the distance on one measurement of a standard (all its tiles)."""
    from .correct import MaskOptions                                   # noqa: PLC0415
    from .geometry import Calibration                                  # noqa: PLC0415
    from .integrate import IntegrationOptions, reduce_measurement      # noqa: PLC0415
    m0 = tiles[0]
    L0 = L_guess_mm or (m0.distance_m * 1e3 + 11.8)
    opts = IntegrationOptions(mode="counts", unit="r_mm", centre=centre, k_pixels_per_point=1.0, fit_copy=False)
    c = reduce_measurement(tiles, Calibration(0, m0.source, distance_m=L0 / 1e3), masks=masks or MaskOptions(shadow="off"),
                           opts=opts)
    out = fit_distance(c.q, c.I, standard, m0.wavelength_m * 1e9, L0)
    out.update({"stored_mm": m0.distance_m * 1e3, "offset_mm": out["distance_mm"] - m0.distance_m * 1e3,
                "source": m0.source, "centre": c.meta["geometry"]})
    return out
