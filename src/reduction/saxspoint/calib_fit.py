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


TILT_GAIN = 0.9          # a fitted tilt is applied only if the ring rms drops below 0.9 x the rms without it


def ring_points(image, mask, beam_rc, pixel_m, distance_mm, wl_nm, rings_q, *, points_per_q: float = 20.0,
                arc_deg: float = 360.0, half_width_mm: float = 0.5, min_fill: float = 0.8) -> np.ndarray:
    """Points on the standard's rings for a geometry fit: rows of (row, col, ring index).

    Each ring is cut into azimuthal sectors (``points_per_q`` x q of them per full turn, q in
    nm^-1, so outer rings get more); in each sector the ring position is the intensity-weighted
    centre of the brightest pixels within ``half_width_mm`` of where the ring is expected.
    ``arc_deg`` limits the part of the ring used, centred where the ring is on the detector.
    The point is placed at that radius along the sector's mean azimuth."""
    py, px = pixel_m
    R, C = np.indices(image.shape)
    dr, dc = (R - beam_rc[0]) * py * 1e3, (C - beam_rc[1]) * px * 1e3
    rr = np.hypot(dr, dc)
    chi = np.degrees(np.arctan2(-dr, dc))
    good = np.isfinite(image) & ~np.asarray(mask, bool)
    out = []
    for k, q in enumerate(rings_q):
        rp = float(r_of_q(q, distance_mm, wl_nm))
        ann = good & (np.abs(rr - rp) < half_width_mm)
        if ann.sum() < 10:
            continue
        rads, vs, ch = rr[ann], image[ann].astype(float), chi[ann]
        a = np.radians(ch)                                           # middle of the visible arc
        mid = np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean()))
        d = (ch - mid + 180.0) % 360.0 - 180.0                       # azimuth from the arc middle
        n = max(4, int(round(points_per_q * q)))
        sector = np.floor((d + 180.0) / (360.0 / n)).astype(int)
        centre_deg = (sector + 0.5) * (360.0 / n) - 180.0
        keep = np.abs(centre_deg) <= arc_deg / 2
        # a sector cut by the detector edge or a mask would pull the ring inward or outward:
        # use it only when most of its annulus is there
        full = 2 * half_width_mm * rp * np.radians(360.0 / n) / (py * px * 1e6)
        for j in np.unique(sector[keep]):
            sel = sector == j
            if sel.sum() < max(5, min_fill * full):
                continue
            v = vs[sel]
            w = v - np.percentile(v, 20)
            if w.max() <= 0:
                continue
            top = w > 0.5 * w.max()
            if top.sum() < 2:
                continue
            ww = w[top]
            # radius and azimuth separately (a 2D centroid of an arc lies inside the ring)
            r_c = float((rads[sel][top] * ww).sum() / ww.sum())
            az = np.radians(ch[sel][top])
            az = float(np.arctan2((np.sin(az) * ww).sum(), (np.cos(az) * ww).sum()))
            out.append([beam_rc[0] - r_c * np.sin(az) / (py * 1e3), beam_rc[1] + r_c * np.cos(az) / (px * 1e3), k])
    return np.array(out, float).reshape(-1, 3)


def refine_geometry(points: np.ndarray, rings_q, *, distance_m: float, beam_rc, pixel_m, wavelength_m: float,
                    tilt: bool = True) -> dict:
    """Distance, beam centre and (with ``tilt``) detector tilt from ring points, by pyFAI's
    geometry refinement (least squares on 2theta). Returns pyFAI parameters + the beam centre."""
    from pyFAI.calibrant import Calibrant                              # noqa: PLC0415
    from pyFAI.detectors import Detector                               # noqa: PLC0415
    from pyFAI.geometryRefinement import GeometryRefinement            # noqa: PLC0415
    if len(points) < 6:
        raise ValueError(f"only {len(points)} ring points found: too few for a geometry fit")
    py, px = pixel_m
    cal = Calibrant(dSpacing=[2 * np.pi / q * 10 for q in rings_q], wavelength=wavelength_m)   # d in Angstrom
    gr = GeometryRefinement(data=np.asarray(points, float), calibrant=cal, dist=distance_m,
                            poni1=(beam_rc[0] + 0.5) * py, poni2=(beam_rc[1] + 0.5) * px,
                            rot1=0.0, rot2=0.0, rot3=0.0, detector=Detector(py, px), wavelength=wavelength_m)
    fix = ["wavelength", "rot3"] + ([] if tilt else ["rot1", "rot2"])
    gr.refine2(fix=fix)
    if tilt:
        # rot1 / rot2 correlate with the PONI: a second pass from the first result settles them
        gr.refine2(fix=fix)
    tth = gr.tth(points[:, 0], points[:, 1])
    tth_ring = np.array([cal.get_2th()[int(k)] for k in points[:, 2]])
    resid = np.degrees(tth - tth_ring)
    f2 = gr.getFit2D()
    return {"distance_m": float(gr.dist), "poni1": float(gr.poni1), "poni2": float(gr.poni2),
            "rot1": float(gr.rot1), "rot2": float(gr.rot2), "beam_rc": (float(f2["centerY"]) - 0.5, float(f2["centerX"]) - 0.5),
            "tilt_mrad": float(np.radians(f2["tilt"]) * 1e3), "tilt_plane_deg": float(f2["tiltPlanRotation"]),
            "direct_distance_mm": float(f2["directDist"]), "rms_deg": float(np.sqrt(np.mean(resid ** 2))),
            "n_points": int(len(points)), "n_rings": int(len(set(points[:, 2].astype(int))))}


def fit_geometry_from_tiles(tiles, standard: str, distance_mm: float, rings_q, *, masks=None,
                            centre: str = "beam_image", tilt: bool = True, points_per_q: float = 20.0,
                            arc_deg: float = 360.0) -> dict:
    """Refine the geometry on the centre tile of a standard (the detector is rigid, so the tilt
    found there holds for every tile). ``rings_q``: the rings the distance fit matched."""
    from .correct import FrameOptions, MaskOptions                     # noqa: PLC0415
    from .geometry import Calibration, _beam_offset                    # noqa: PLC0415
    from .integrate import IntegrationOptions, _prepare                # noqa: PLC0415
    m0 = tiles[0]
    cal = Calibration(0, m0.source, distance_m=distance_mm / 1e3)
    geoms, ginfo, mlist, _, comb, data, *_ = _prepare(tiles, cal, FrameOptions(), masks or MaskOptions(shadow="off"),
                                                     IntegrationOptions(mode="counts", centre=centre))
    i = min(range(len(tiles)), key=lambda j: _beam_offset(tiles[j]))
    m, g = tiles[i], geoms[i]
    wl = m.wavelength_m
    pts = ring_points(data[i], mlist[i], g.beam_rc, m.pixel_size_m, distance_mm, wl * 1e9, rings_q,
                      points_per_q=points_per_q, arc_deg=arc_deg)
    r = refine_geometry(pts, rings_q, distance_m=distance_mm / 1e3, beam_rc=g.beam_rc, pixel_m=m.pixel_size_m,
                        wavelength_m=wl, tilt=tilt)
    nt = None
    if tilt:                                                          # what the tilt bought: rms without it
        nt = refine_geometry(pts, rings_q, distance_m=distance_mm / 1e3, beam_rc=g.beam_rc,
                             pixel_m=m.pixel_size_m, wavelength_m=wl, tilt=False)
        r["rms_no_tilt_deg"] = nt["rms_deg"]
        # a tilt is kept only when it explains the rings clearly better (10 % lower rms)
        r["tilt_significant"] = bool(r["rms_deg"] < TILT_GAIN * nt["rms_deg"])
    py, px = m.pixel_size_m
    r0, c0 = m.beam_centre_px
    r.update({"tile": i, "centre_shift_px": (r["beam_rc"][0] - r0, r["beam_rc"][1] - c0),
              "poni_offset_m": (r["poni1"] - (r["beam_rc"][0] + 0.5) * py, r["poni2"] - (r["beam_rc"][1] + 0.5) * px),
              "file_tilt_mrad": float(m.tilt_rad * 1e3), "tilt_fitted": bool(tilt)})
    if nt is not None:
        r["no_tilt"] = {"distance_m": nt["distance_m"],
                        "centre_shift_px": (nt["beam_rc"][0] - r0, nt["beam_rc"][1] - c0)}
    return r


def best_calibration(tiles, standard: str, sdd_mm: int, distance_fit: dict, geometry: dict | None, *,
                     masks=None, centre: str = "beam_image") -> dict:
    """Which calibration puts the standard's rings closest to their known q: the distance fit with
    the beam-image centre, the ring fit (distance + centre), or the ring fit with tilt. Each is
    tried by reducing the standard and running the q check; the one with the smallest worst ring
    error wins (a tilt only when it was significant)."""
    import dataclasses                                                 # noqa: PLC0415
    from .correct import MaskOptions                                   # noqa: PLC0415
    from .geometry import Calibration                                  # noqa: PLC0415
    from .integrate import IntegrationOptions, reduce_measurement      # noqa: PLC0415
    m0 = tiles[0]
    cands = [("distance fit, beam-image centre",
              Calibration(sdd_mm, m0.source, distance_m=distance_fit["distance_mm"] / 1e3))]
    if geometry:
        nt = geometry.get("no_tilt") or geometry
        cands.append(("ring fit: distance + centre",
                      Calibration(sdd_mm, m0.source, distance_m=nt["distance_m"],
                                  centre_shift_px=tuple(nt["centre_shift_px"]), centre_fixed=True)))
        if geometry.get("tilt_fitted") and geometry.get("tilt_significant"):
            cands.append(("ring fit: distance + centre + tilt",
                          Calibration(sdd_mm, m0.source, distance_m=geometry["distance_m"],
                                      centre_shift_px=tuple(geometry["centre_shift_px"]), rot1=geometry["rot1"],
                                      rot2=geometry["rot2"], poni_offset_m=tuple(geometry["poni_offset_m"]),
                                      centre_fixed=True)))
    opts = IntegrationOptions(mode="counts", centre=centre, fit_copy=False)
    out = []
    for name, cal in cands:
        c = reduce_measurement(tiles, cal, masks=masks or MaskOptions(shadow="off"), opts=opts)
        qc = q_check(c.q, c.I, standard)
        out.append({"name": name, "calibration": cal, "worst_pct": qc["max_error_pct"],
                    "rings": [round(r["error_pct"], 3) for r in qc["rings"]]})
    ok = [o for o in out if o["worst_pct"] is not None]
    best = min(ok, key=lambda o: o["worst_pct"]) if ok else out[0]
    return {"best": best, "candidates": out}
