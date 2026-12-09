"""Masks, frame combination, error bars and the angle-dependent corrections
for SAXSpoint 700 images (all on 2D, before integration).

Beamstop: on the SAXSpoint the stop moves with the detector (checked on the reference
panoramas: the shadow sits on the same pixels in every tile), so its mask is one set of
detector pixels: a disc where the beam meets the detector in the centre tile, plus the arm
to the detector edge. A tile whose beam falls near or on the detector beside the stop gets
a disc masked round the direct beam.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .reader import Measurement

ARM_DIRECTIONS = ("up", "down", "left", "right")


# ── masks ─────────────────────────────────────────────────────────────────────
@dataclass
class MaskOptions:
    beamstop: bool = True
    beamstop_radius_mm: float | None = None    # None: half the stop in the file + margin
    margin_mm: float = 0.3
    arm: str = "auto"                           # auto / up / down / left / right / none
    threshold_on: bool = True
    threshold: tuple[float, float] = (0.0, 1e100)   # keep min <= I <= max (zero counts are data)
    # drop (leave the tile out; default since December 2026) / mask (a disc of direct_beam_radius_mm) /
    # keep (diagnostics). In the tile beside the stop the beam is not behind the beamstop (it moves with
    # the detector): on the empty-holder Blank that tile read 1.3-3.4x the centre tile at every q it
    # shares with it (SAXS q 0.5-2, i.e. 20-80 mm from the beam), so a disc is not enough; it made the
    # steps in the Blank's curve (median deviation from the centre tile 22 % with a 20 mm disc, 6 %
    # without the tile). The centre tile and the others measure the same q.
    direct_beam: str = "drop"
    direct_beam_radius_mm: float = 20.0         # disc round the direct beam in a tile beside the stop (December
    # 2026). In that tile (Pano21: the beam 6 px off its edge, not behind the beamstop, which moves with the
    # detector) the unblocked beam's tails add counts: on the empty-holder Blank it reads 9-23x the centre
    # tile at 2-8 mm from the beam, 3.5x at 8-12 mm, 1.4x at 12-16 mm (SAXS, WAXS) and 1.06x at 16-22 mm
    # (Extreme WAXS); on samples less (FAU: 1.13x at 8-12 mm). The centre tile measures the same q there.
    source: str = "auto"                        # auto / file (mask files per distance, added to the automatic one)
    files: dict = field(default_factory=dict)   # {"1598": "mask_1598.edf", ...} in the PONI directory
    user_mask: np.ndarray | None = None         # True = masked, same shape as the detector (set by the pipeline)
    shadow: str = "auto"                        # auto (isotropic samples) / off: configurations not listed below
    # per configuration (December 2026). SAXS never reaches the 10 deg where the search starts.
    shadow_by_config: dict = field(default_factory=lambda: {"SAXS": "off", "WAXS": "auto", "ExtremeWAXS": "bright"})
    # "bright" (Extreme WAXS, December 2026): as auto, and above bright_from_deg only the directions
    # within bright_ratio of each ring's bright end are kept. At 59 mm the sample sits in the holder's
    # countersunk hole: from 2theta ~ 20-25 deg the ring loses 10-30 % smoothly with direction (left and
    # upper side most; the same on every sample and the Blank), which "auto" does not catch.
    bright_from_deg: float = 20.0
    bright_ratio: float = 0.95
    shadow_ratio: float = 0.8                   # masked where < this x the bright end of the ring
    shadow_smooth_px: int = 31
    shadow_cut_fraction: float = 0.75           # cut above the 2theta where this much of the ring is shadow


def detect_arm(image: np.ndarray, stop_rc, radius_px: float) -> str:
    """The direction in which a strip as wide as the stop is darkest, if clearly dark."""
    rows, cols = image.shape
    r0, c0 = int(round(stop_rc[0])), int(round(stop_rc[1]))
    w = int(np.ceil(radius_px))
    span = int(4 * radius_px)
    strips = {
        "up": image[max(0, r0 - span - w):max(0, r0 - w), max(0, c0 - w // 2):c0 + w // 2],
        "down": image[r0 + w:r0 + w + span, max(0, c0 - w // 2):c0 + w // 2],
        "left": image[max(0, r0 - w // 2):r0 + w // 2, max(0, c0 - span - w):max(0, c0 - w)],
        "right": image[max(0, r0 - w // 2):r0 + w // 2, c0 + w:c0 + w + span],
    }
    ring = image[max(0, r0 - 3 * w):r0 + 3 * w, max(0, c0 - 3 * w):c0 + 3 * w]
    ref = np.nanmedian(ring) if ring.size else np.nan
    med = {k: (np.nanmedian(v) if v.size and np.isfinite(v).any() else np.inf) for k, v in strips.items()}
    best = min(med, key=med.get)
    return best if np.isfinite(ref) and ref > 0 and med[best] < 0.2 * ref else "none"


def beamstop_mask(shape, stop_rc, radius_px: float, arm: str) -> np.ndarray:
    R, C = np.indices(shape)
    m = np.hypot(R - stop_rc[0], C - stop_rc[1]) <= radius_px
    r0, c0 = stop_rc
    if arm == "up":
        m |= (R <= r0) & (np.abs(C - c0) <= radius_px)
    elif arm == "down":
        m |= (R >= r0) & (np.abs(C - c0) <= radius_px)
    elif arm == "left":
        m |= (C <= c0) & (np.abs(R - r0) <= radius_px)
    elif arm == "right":
        m |= (C >= c0) & (np.abs(R - r0) <= radius_px)
    return m


def build_masks(tiles, geoms, opt: MaskOptions) -> tuple[list[np.ndarray], dict]:
    """One mask per tile (True = masked) and what was masked."""
    ref_i = min(range(len(tiles)), key=lambda i: _off(geoms[i].beam_rc, tiles[i].shape))
    ref, g = tiles[ref_i], geoms[ref_i]
    py = ref.pixel_size_m[0]
    r_mm = opt.beamstop_radius_mm if opt.beamstop_radius_mm is not None else \
        (ref.beamstop_size_m * 1e3 / 2 if ref.beamstop_size_m > 0 else 1.5) + opt.margin_mm
    r_px = r_mm * 1e-3 / py
    stop_rc = g.beam_rc                       # the stop sits on the beam at the centre position
    arm = opt.arm
    if opt.beamstop and arm == "auto":
        arm = detect_arm(np.nanmean(ref.frames, axis=0), stop_rc, r_px)
    stop = beamstop_mask(ref.shape, stop_rc, r_px, arm) if opt.beamstop else np.zeros(ref.shape, bool)
    db_px = opt.direct_beam_radius_mm * 1e-3 / py
    masks, beside = [], []
    R, C = np.indices(ref.shape)
    for i, (m, gt) in enumerate(zip(tiles, geoms)):
        mk = m.pixel_mask.copy() | stop
        if opt.user_mask is not None:
            mk |= opt.user_mask.astype(bool)
        mean = np.nanmean(m.frames, axis=0)
        if opt.threshold_on:
            lo, hi = opt.threshold
            mk |= ~((mean >= lo) & (mean <= hi))
        mk |= ~np.isfinite(mean)
        if i != ref_i and _off(gt.beam_rc, m.shape) <= db_px:
            if opt.direct_beam == "drop":
                mk[:] = True                          # the tile is left out
            elif opt.direct_beam == "mask":
                mk |= np.hypot(R - gt.beam_rc[0], C - gt.beam_rc[1]) <= db_px
            beside.append(i)
        masks.append(mk)
    info = {"beamstop_radius_mm": round(r_mm, 3), "arm": arm, "direct_beam_masked_tiles": beside,
            "direct_beam": opt.direct_beam, "user_mask": opt.user_mask is not None}
    shadow = shadow_for(opt, tiles[0])
    info["shadow"] = shadow
    if shadow in ("auto", "bright"):
        imgs = [np.nanmean(m.frames, axis=0) for m in tiles]
        sh, sinfo = shadow_masks(imgs, [g.two_theta() for g in geoms], masks, n_frames=tiles[0].frames.shape[0],
                                 ratio=opt.shadow_ratio, smooth_px=opt.shadow_smooth_px)
        masks = [m | s for m, s in zip(masks, sh)]
        info.update(sinfo)
        cut = shadow_cutoff([g.two_theta() for g in geoms], masks, sh, opt.shadow_cut_fraction)
        if cut is not None:
            masks = [m | (np.degrees(g.two_theta()) >= cut) for m, g in zip(masks, geoms)]
            info["two_theta_max_deg"] = cut
            info["two_theta_max_reason"] = (f"holder shadow covers >= {opt.shadow_cut_fraction:.0%} of the ring "
                                            f"from 2theta = {cut} deg: nothing left to trust beyond it")
        if shadow == "bright":
            # above bright_from_deg keep only the brightest directions of each ring: a graded holder
            # shadow (10-30 %, smooth in direction) is too mild for the search above, and averaging it
            # in reads the ring low; shadows can only take intensity away, so the bright end is the truth
            br, binfo = bright_masks(imgs, geoms, masks, ratio=opt.bright_ratio, from_deg=opt.bright_from_deg,
                                     smooth_px=opt.shadow_smooth_px)
            masks = [m | b for m, b in zip(masks, br)]
            info["bright_only_from_deg"] = opt.bright_from_deg
            info["bright_ratio"] = opt.bright_ratio
            info["bright_masked_fraction"] = binfo.get("shadow_fraction")
    info["masked_fraction"] = [round(float(x.mean()), 4) for x in masks]
    return masks, info


def shadow_for(opt: MaskOptions, m) -> str:
    """The holder-shadow setting for this measurement's configuration (from its folder name)."""
    by = opt.shadow_by_config or {}
    if by:
        from .naming import parse_path                                   # noqa: PLC0415
        fi = parse_path(getattr(m, "path", "") or "")
        if fi is not None and fi.config in by:
            return by[fi.config]
    return opt.shadow


def bright_masks(images, geoms, masks, *, ratio: float = 0.95, from_deg: float = 20.0, bin_deg: float = 0.5,
                 chi_deg: float = 10.0, min_px: int = 50, smooth_px: int = 31, fine_deg: float = 0.05):
    """Keep only the brightest directions of each ring above ``from_deg`` (masks the rest).

    The image is divided by its mean round each ring (fine 2theta bins, so Bragg rings cancel) and
    smoothed; in each 2theta bin the reference is the brightest direction: the largest mean over
    ``chi_deg`` wedges with at least ``min_px`` pixels (a pixel percentile would sit inside the
    shadowed tiles when they hold most of the ring). Pixels below ``ratio`` x that are masked."""
    from scipy.ndimage import uniform_filter                          # noqa: PLC0415
    tth = [np.degrees(g.two_theta()) for g in geoms]
    chis = []
    for g, im in zip(geoms, images):
        py, px = g.measurement.pixel_size_m
        R, C = np.indices(im.shape)
        chis.append(np.degrees(np.arctan2(-(R - g.beam_rc[0]) * py, (C - g.beam_rc[1]) * px)))
    okall = [(~m & np.isfinite(im)) for im, m in zip(images, masks)]
    t_ok = np.concatenate([t[o] for t, o in zip(tth, okall)])
    if t_ok.size == 0:
        return [np.zeros_like(m) for m in masks], {"shadow_fraction": 0.0}
    v_ok = np.concatenate([im[o] for im, o in zip(images, okall)])
    fine = np.arange(np.floor(t_ok.min()), np.ceil(t_ok.max()) + fine_deg, fine_deg)
    fi = np.clip(np.digitize(t_ok, fine) - 1, 0, len(fine) - 2)
    cnt = np.bincount(fi, minlength=len(fine) - 1)
    prof = np.where(cnt > 0, np.bincount(fi, weights=v_ok, minlength=len(fine) - 1) / np.maximum(cnt, 1), np.nan)
    sm = []
    for im, t, o in zip(images, tth, okall):
        pr = prof[np.clip(np.digitize(t, fine) - 1, 0, len(fine) - 2)]
        with np.errstate(invalid="ignore", divide="ignore"):
            rat = np.where(o & (pr > 0), im / pr, np.nan)
        ok = np.isfinite(rat).astype(float)
        num = uniform_filter(np.where(ok > 0, rat, 0.0), size=smooth_px, mode="constant")
        den = uniform_filter(ok, size=smooth_px, mode="constant")
        sm.append(np.where((den > 0.3) & (ok > 0), num / np.maximum(den, 1e-12), np.nan))
    edges = np.arange(from_deg, max(from_deg + bin_deg, float(np.nanmax(t_ok))) + bin_deg, bin_deg)
    nb, nc = len(edges) - 1, int(round(360 / chi_deg))
    S = np.zeros((nb, nc)); N = np.zeros((nb, nc))
    for v, t, c in zip(sm, tth, chis):
        k = np.isfinite(v) & (t >= from_deg)
        if not k.any():
            continue
        bi = np.clip(np.digitize(t[k], edges) - 1, 0, nb - 1)
        ci = np.clip(((c[k] + 180) / chi_deg).astype(int), 0, nc - 1)
        np.add.at(S, (bi, ci), v[k]); np.add.at(N, (bi, ci), 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        M = np.where(N >= min_px, S / N, np.nan)
    ref = np.nanmax(np.where(np.isfinite(M), M, -np.inf), axis=1)
    ref = np.where(np.isfinite(ref) & (ref > 0), ref, np.nan)
    out, n_sh, n_ok = [], 0, 0
    for v, t, m in zip(sm, tth, masks):
        bi = np.clip(np.digitize(t, edges) - 1, 0, nb - 1)
        r = ref[bi]
        b = np.isfinite(v) & np.isfinite(r) & (t >= from_deg) & (v < ratio * r)
        out.append(b)
        n_sh += int(b.sum()); n_ok += int((~m).sum())
    return out, {"shadow_fraction": round(n_sh / max(n_ok, 1), 4)}


def shadow_masks(images, two_thetas, masks, *, ratio: float = 0.8, bin_deg: float = 0.5,
                 smooth_px: int = 31, percentile: float = 90.0, n_frames: int = 1,
                 min_2theta_deg: float = 10.0, fine_deg: float = 0.05, nsig: float = 3.0) -> tuple[list[np.ndarray], dict]:
    """Shadows of the sample holder or cell: regions darker than the bright part of their ring.

    At one 2theta every pixel of a flat detector normal to the beam has the same solid angle,
    so for an isotropic sample the counts are the same round the ring. A shadow is graded
    and can cover most of a ring at high angles (the reference Extreme WAXS panoramas lose
    up to 98 % above 2theta ~ 35 deg in the upper tiles), so the reference is the bright end
    of the ring (``percentile`` of the smoothed image), not its median. Smoothing is a mean
    over ``smooth_px`` so few counts per pixel still give a stable value. Masked where
    smoothed < ``ratio`` x reference by more than 3 sigma of counting noise, and only above
    ``min_2theta_deg`` (10 deg: no holder shadow was seen below it, and at small angles the
    noise of weak high-q SAXS data would otherwise be masked). Not for oriented samples."""
    from scipy.ndimage import uniform_filter                      # noqa: PLC0415
    tth = [np.degrees(t) for t in two_thetas]
    # 1. divide out the radial profile first (mean round the ring in fine 2theta bins), so a sharp
    #    ring (a Bragg peak) cannot make the pixels beside it look like a shadow once smoothed: the
    #    smoothing box spans ~2 deg of 2theta at 59 mm. Shadows are what is left: azimuthal.
    okall = [(~m & np.isfinite(im)) for im, m in zip(images, masks)]
    t_ok = np.concatenate([t[o] for t, o in zip(tth, okall)])
    v_ok = np.concatenate([im[o] for im, o in zip(images, okall)])
    if t_ok.size == 0:
        return [np.zeros_like(m) for m in masks], {"shadow_fraction": 0.0}
    fine = np.arange(np.floor(t_ok.min()), np.ceil(t_ok.max()) + fine_deg, fine_deg)
    fi = np.clip(np.digitize(t_ok, fine) - 1, 0, len(fine) - 2)
    cnt = np.bincount(fi, minlength=len(fine) - 1)
    prof = np.bincount(fi, weights=v_ok, minlength=len(fine) - 1) / np.maximum(cnt, 1)
    prof = np.where(cnt > 0, prof, np.nan)
    sm, sg = [], []
    for im, m, t, o in zip(images, masks, tth, okall):
        pr = prof[np.clip(np.digitize(t, fine) - 1, 0, len(fine) - 2)]
        with np.errstate(invalid="ignore", divide="ignore"):
            rat = np.where(o & (pr > 0), im / pr, np.nan)
        ok = np.isfinite(rat).astype(float)
        num = uniform_filter(np.where(ok > 0, rat, 0.0), size=smooth_px, mode="constant")
        cts = uniform_filter(np.where(ok > 0, im, 0.0), size=smooth_px, mode="constant")
        den = uniform_filter(ok, size=smooth_px, mode="constant")
        good = (den > 0.3) & (ok > 0)
        v = np.where(good, num / np.maximum(den, 1e-12), np.nan)
        n = den * smooth_px ** 2
        c = np.where(good, cts / np.maximum(den, 1e-12), np.nan)          # mean counts in the box
        with np.errstate(invalid="ignore", divide="ignore"):
            sg.append(np.where(good, np.sqrt(np.clip(c, 0, None) / np.maximum(n * max(n_frames, 1), 1)) / pr * 1.0, np.nan))
        sm.append(v)
    # 2. the bright end of the (now flat) ratio in coarse 2theta bins is the reference
    allt = np.concatenate([t[np.isfinite(v)] for t, v in zip(tth, sm)])
    allv = np.concatenate([v[np.isfinite(v)] for v in sm])
    if allt.size == 0:
        return [np.zeros_like(m) for m in masks], {"shadow_fraction": 0.0}
    edges = np.arange(np.floor(allt.min()), np.ceil(allt.max()) + bin_deg, bin_deg)
    idx = np.clip(np.digitize(allt, edges) - 1, 0, len(edges) - 2)
    ref = np.full(len(edges) - 1, np.nan)
    for b in np.unique(idx):
        v = allv[idx == b]
        if v.size >= 50:
            ref[b] = np.percentile(v, percentile)
    out, n_sh, n_ok = [], 0, 0
    for v, s_, t, m in zip(sm, sg, tth, masks):
        b = np.clip(np.digitize(t, edges) - 1, 0, len(edges) - 2)
        r = ref[b]
        sh = np.isfinite(v) & np.isfinite(r) & (r > 0) & (v + nsig * s_ < ratio * r) & (t >= min_2theta_deg)
        out.append(sh)
        n_sh += int(sh.sum()); n_ok += int((~m).sum())
    return out, {"shadow_fraction": round(n_sh / max(n_ok, 1), 4), "shadow_ratio": ratio}


def shadow_cutoff(two_thetas, masks_with_shadow, shadows, fraction: float = 0.75,
                  step_deg: float = 2.0) -> float | None:
    """The lowest 2theta (deg) from which the shadow covers ``fraction`` of the ring.
    Beyond it the bright reference itself is likely shadowed (the shadowed fraction then
    falls again because nothing bright is left), so the data are cut there. On the FAU
    Extreme WAXS Cu panorama: 47 % at 30-34 deg, 80 % at 46-50 deg, the curve wrong by
    > 40 % from ~52 deg on (checked against Mo at the same q)."""
    tt = np.concatenate([np.degrees(t).ravel() for t in two_thetas])
    sh = np.concatenate([s.ravel() for s in shadows])
    usable = np.concatenate([(~m | s).ravel() for m, s in zip(masks_with_shadow, shadows)])
    for lo in np.arange(10.0, np.nanmax(tt), step_deg):
        sel = usable & (tt >= lo) & (tt < lo + step_deg)
        if sel.sum() >= 1000 and sh[sel].mean() >= fraction:
            return float(lo)
    return None


def _off(rc, shape) -> float:
    r, c = rc
    rows, cols = shape
    return float(np.hypot(max(0.0, -r, r - (rows - 1)), max(0.0, -c, c - (cols - 1))))


# ── frames and error bars ─────────────────────────────────────────────────────
@dataclass
class FrameOptions:
    mode: str = "average"            # average / median / frames
    frames: list[int] | None = None  # 0-based indices for mode 'frames'
    frames_text: str = ""            # the same as typed, 1-based: "1-5, 8"
    median_n: int = 0                # mode 'median': median over groups of N frames, then their mean (0 = all frames)
    each_frame: bool = False         # also one .dat per frame (time series), in extra/frames/
    per_file: bool = False           # also one .dat per input file (tile), in extra/
    reject_outliers: bool = True
    mad_limit: float = 5.0
    error: str = "max"               # max / poisson / spread
    min_frames_for_spread: int = 5


@dataclass
class Combined:
    image: np.ndarray                # counts per frame (mean frame)
    variance: np.ndarray             # variance of that mean
    count_time: float                # s per frame
    used: list[int] = field(default_factory=list)
    rejected: list[int] = field(default_factory=list)
    error_from: str = "poisson"


def combine_frames(m: Measurement, opt: FrameOptions = FrameOptions()) -> Combined:
    f = m.frames
    n = f.shape[0]
    sel_frames = opt.frames or parse_frames(opt.frames_text)
    idx = list(range(n)) if opt.mode != "frames" or not sel_frames else [i for i in sel_frames if 0 <= i < n]
    if not idx:
        idx = list(range(n))
    rejected = []
    if opt.reject_outliers and len(idx) >= 3:
        tot = np.array([np.nansum(f[i]) for i in idx])
        med = np.median(tot)
        mad = 1.4826 * np.median(np.abs(tot - med))
        if mad > 0:
            keep = np.abs(tot - med) <= opt.mad_limit * mad
            rejected = [i for i, k in zip(idx, keep) if not k]
            idx = [i for i, k in zip(idx, keep) if k]
    sel = f[idx]
    k = len(idx)
    if opt.mode == "median" and 1 < int(opt.median_n or 0) < k:
        n_ = int(opt.median_n)
        groups = [sel[i:i + n_] for i in range(0, k - k % n_ or k, n_)]
        img = np.nanmean([np.nanmedian(g, axis=0) for g in groups], axis=0)
    else:
        img = np.nanmedian(sel, axis=0) if opt.mode == "median" else np.nanmean(sel, axis=0)
    var_p = np.clip(np.nansum(sel, axis=0), 0, None) / k ** 2           # Poisson: var of the mean
    error_from = "poisson"
    var = var_p
    if opt.error in ("max", "spread") and k >= opt.min_frames_for_spread:
        var_s = np.nanvar(sel, axis=0, ddof=1) / k
        var = np.maximum(var_p, var_s) if opt.error == "max" else var_s
        error_from = "max(poisson, spread)" if opt.error == "max" else "spread"
    if opt.mode == "median":
        var = var * (np.pi / 2)                                             # median of k is noisier
    ct = float(np.nanmean(m.count_time[idx])) if m.count_time.size >= n else float(np.nanmean(m.count_time))
    return Combined(img, var, ct, idx, rejected, error_from)


def parse_frames(text: str) -> list[int]:
    """'1-5, 8' (1-based, as typed) -> [0, 1, 2, 3, 4, 7]."""
    out = []
    for part in (text or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out += list(range(int(a) - 1, int(b)))
        else:
            out.append(int(part) - 1)
    return sorted(set(i for i in out if i >= 0))


# ── angle-dependent corrections ───────────────────────────────────────────────
def detector_efficiency(two_theta: np.ndarray, m: Measurement) -> np.ndarray:
    """Absorbed fraction in the sensor at each pixel, relative to the forward direction.
    I0 is measured with the same detector at 2theta = 0, so the forward efficiency cancels:
    Cu ~1 everywhere; Mo 0.50 at 0 deg -> 0.87 at 70 deg, i.e. up to x1.74."""
    import xraydb                                                    # noqa: PLC0415
    energy_eV = 12398.42 / (m.wavelength_m * 1e10)
    mat = m.sensor_material or "Si"
    mu = xraydb.material_mu(mat, energy_eV, density=xraydb.get_material(mat)[1]
                            if xraydb.get_material(mat) else 2.33)      # 1/cm
    d_cm = (m.sensor_thickness_m or 0.00045) * 100
    eff = 1 - np.exp(-mu * d_cm / np.cos(two_theta))
    return eff / (1 - np.exp(-mu * d_cm))


def self_absorption_flat(two_theta: np.ndarray, T: float) -> np.ndarray:
    """Flat sample normal to the beam: path-length change with angle, relative to 2theta = 0
    (already divided out through T). 1 at 2theta = 0; < 1 at large angles for T < 1."""
    if not (0 < T < 1):
        return np.ones_like(two_theta)
    x = -np.log(T)
    c = 1.0 / np.cos(two_theta)
    with np.errstate(invalid="ignore", divide="ignore"):
        f = (np.exp(-x * c) - np.exp(-x)) / (x * (1 - c)) / np.exp(-x)
    return np.where(np.abs(c - 1) < 1e-9, 1.0, f)


# ── image alignment (line-shaped beam) ───────────────────────────────────────
def beam_angle(m: Measurement) -> float | None:
    """Angle (deg) of the long axis of the direct beam, from its second moments."""
    b = m.direct_beam
    if b is None:
        return None
    w = np.clip(np.nan_to_num(b) - np.nanmedian(b), 0, None)
    if w.sum() <= 0:
        return None
    R, C = np.indices(b.shape)
    r0, c0 = (w * R).sum() / w.sum(), (w * C).sum() / w.sum()
    mrr = (w * (R - r0) ** 2).sum(); mcc = (w * (C - c0) ** 2).sum(); mrc = (w * (R - r0) * (C - c0)).sum()
    return float(np.degrees(0.5 * np.arctan2(2 * mrc, mcc - mrr)))


def rotate_about(img: np.ndarray, angle_deg: float, centre_rc, order: int = 1, cval=np.nan) -> np.ndarray:
    """Rotate an image by angle_deg about centre_rc (pixel indices), same shape."""
    from scipy.ndimage import affine_transform                           # noqa: PLC0415
    a = np.radians(angle_deg)
    rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    c = np.asarray(centre_rc, float)
    offset = c - rot @ c
    return affine_transform(img, rot, offset=offset, order=order, cval=cval, mode="constant")


def align_tiles(tiles, angle_deg: float, centres) -> None:
    """Rotate every tile's frames and mask in place so a line-shaped beam is horizontal."""
    if not angle_deg:
        return
    for m, rc in zip(tiles, centres):
        m.frames = np.stack([rotate_about(f, angle_deg, rc) for f in m.frames])
        m.pixel_mask = rotate_about(m.pixel_mask.astype(float), angle_deg, rc, order=0, cval=1.0) > 0.5
