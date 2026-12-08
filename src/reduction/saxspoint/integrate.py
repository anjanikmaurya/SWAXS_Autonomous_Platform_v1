"""One measurement (all tiles of one panorama, or one image) to a radial I(q).

    I = counts / (t * I0 * T * dOmega_abs * eff_rel * A_self * P)

* dOmega_abs = pixel area * cos^3(2theta) / L^2. pyFAI's per-pixel solid angle is relative
  (cos^3); MultiGeometry multiplies by pixel area / L^2 itself when correctSolidAngle is on
  (pyFAI 2025.1, multi_geometry.integrate1d), so it is NOT added to the normalisation here.
* eff_rel: sensor absorption relative to the forward direction (correct.detector_efficiency).
* A_self: flat-sample self-absorption (correct.self_absorption_flat).
* P: polarisation, unpolarised source (pyFAI polarization_factor = 0).
* The tiles keep their own geometry (pyFAI MultiGeometry): nothing is stitched for the 1D.
* Number of points: radial extent in pixels / k (k = 2), over the q range all tiles cover.

``mode='counts'`` gives the mean counts per pixel per frame, without any correction, to
compare like for like with a SAXSanalysis export in counts.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .correct import (Combined, FrameOptions, MaskOptions, build_masks, combine_frames,
                      detector_efficiency, self_absorption_flat)
from .geometry import Calibration, tile_geometries
from .reader import Measurement
from .rebin import rebin_log, rebin_n


@dataclass
class IntegrationOptions:
    mode: str = "relative"            # relative / counts
    # normalisation terms (each can be switched off for tests; mockup step 5)
    divide_time: bool = True
    divide_i0: bool = True
    divide_transmission: bool = True
    solid_angle: bool = True
    detector_efficiency: bool = True
    self_absorption: bool = True
    self_absorption_min_deg: float = 0.0   # applied above this 2theta (the factor is ~1 below anyway)
    polarization_factor: float | None = 0.0
    centre: str = "beam_image"        # beam_image / file / calibration / manual
    centre_box_mm: float = 3.0
    manual_centre_rc: tuple[float, float] | None = None   # (row, col) of the centre tile, for 'manual'
    # number of points (mockup step 6)
    npt_mode: str = "auto"            # auto (radial px / k) / width / n
    k_pixels_per_point: float = 2.0
    bin_width: float = 2.0
    bin_width_unit: str = "px"        # px / q
    npt: int | None = None            # for npt_mode 'n'
    unit: str = "q_nm^-1"             # q_nm^-1 / q_A^-1 / 2th_deg / r_mm (the platform reads nm^-1)
    method: tuple = ("full", "histogram", "cython")   # pixel splitting: full / bbox / no
    q_range: tuple[float, float] | None = None
    azimuth_range: tuple[float, float] | None = None
    min_pixels_per_bin: int = 10
    min_pixel_fraction: float = 0.05     # of the median pixels per bin
    rebin: str = "no"                 # no / bin (every n bins) / log (n per decade)
    rebin_n: int = 3
    rebin_per_decade: int = 60
    fit_copy: bool = True             # extra/<name>_log.dat, log-spaced, for fitting
    fit_copy_points: int = 250
    # extra integration types, written to extra/ (mockup step 6); radial is always on
    sectors: bool = False
    sector_centres_deg: tuple = (0.0, 90.0)
    sector_half_width_deg: float = 15.0
    azimuthal: bool = False
    azimuthal_q: tuple[float, float] = (0.5, 0.8)
    azimuthal_bins: int = 360
    cake: bool = False
    cake_bins: tuple[int, int] = (500, 360)


@dataclass
class Curve:
    q: np.ndarray
    I: np.ndarray
    sigma: np.ndarray
    meta: dict = field(default_factory=dict)
    npix: np.ndarray | None = None
    extra: dict = field(default_factory=dict)   # name -> (x, I, sigma) or ("cake", q, chi, I)


METHODS = {"full": ("full", "histogram", "cython"), "bbox": ("bbox", "histogram", "cython"),
           "no": ("no", "histogram", "cython")}


def _prepare(tiles, cal, frames, masks, opts):
    geoms, ginfo = tile_geometries(tiles, cal, centre=opts.centre, box_mm=opts.centre_box_mm,
                                   manual_rc=opts.manual_centre_rc)
    mlist, minfo = build_masks(tiles, geoms, masks)
    comb: list[Combined] = [combine_frames(m, frames) for m in tiles]
    data, var, flats, norms = [], [], [], []
    counts = opts.mode == "counts"
    for m, g, c in zip(tiles, geoms, comb):
        data.append(c.image)
        var.append(c.variance)
        if counts:
            flats.append(None)
            norms.append(1.0)
            continue
        tth = g.two_theta()
        f = np.ones(m.shape)
        if opts.detector_efficiency:
            f = f * detector_efficiency(tth, m)
        if opts.self_absorption:
            sa = self_absorption_flat(tth, m.transmittance)
            f = f * np.where(np.degrees(tth) >= opts.self_absorption_min_deg, sa, 1.0)
        flats.append(f)
        norms.append((c.count_time if opts.divide_time else 1.0) * (m.i0 if opts.divide_i0 else 1.0)
                     * (m.transmittance if opts.divide_transmission else 1.0))
    return geoms, ginfo, mlist, minfo, comb, data, var, flats, norms


def reduce_measurement(tiles: list[Measurement], cal: Calibration, *,
                       frames: FrameOptions = FrameOptions(), masks: MaskOptions = MaskOptions(),
                       opts: IntegrationOptions = IntegrationOptions()) -> Curve:
    from pyFAI.multi_geometry import MultiGeometry                    # noqa: PLC0415
    if not tiles:
        raise ValueError("no tiles")
    geoms, ginfo, mlist, minfo, comb, data, var, flats, norms = _prepare(tiles, cal, frames, masks, opts)
    counts = opts.mode == "counts"
    method = METHODS.get(opts.method if isinstance(opts.method, str) else opts.method[0], METHODS["full"])
    ais = [g.integrator() for g in geoms]
    # number of points: automatic = the radial extent covered, in pixels, / k
    r_px = []
    for g, mk in zip(geoms, mlist):
        R, C = np.indices(mk.shape)
        rr = np.hypot(R - g.beam_rc[0], C - g.beam_rc[1])[~mk]
        if rr.size:
            r_px += [rr.min(), rr.max()]
    extent = (max(r_px) - min(r_px)) if r_px else 1000
    if opts.npt and opts.npt_mode in ("n", "auto"):        # a fixed number, when given, wins
        npt = int(opts.npt)
    elif opts.npt_mode == "width" and opts.bin_width_unit == "px":
        npt = int(max(50, np.ceil(extent / max(opts.bin_width, 0.1))))
    elif opts.npt_mode == "width":
        qq = [ai.array_from_unit(shape=mk.shape, typ="center", unit=opts.unit, scale=True)[~mk]
              for ai, mk in zip(ais, mlist)]
        span = max(float(x.max()) for x in qq if x.size) - min(float(x.min()) for x in qq if x.size)
        npt = int(max(50, np.ceil(span / max(opts.bin_width, 1e-6))))
    else:
        npt = int(max(50, np.ceil(extent / opts.k_pixels_per_point)))

    az = tuple(opts.azimuth_range) if opts.azimuth_range else (-180, 180)
    mg = MultiGeometry(ais, unit=opts.unit, radial_range=tuple(opts.q_range) if opts.q_range else None,
                       azimuth_range=az, empty=np.nan)
    kw = dict(correctSolidAngle=(not counts) and opts.solid_angle, lst_variance=var,
              polarization_factor=None if counts else opts.polarization_factor,
              normalization_factor=norms, lst_mask=mlist, lst_flat=None if counts else flats, method=method)
    res = mg.integrate1d(data, npt, **kw)
    q, I = np.asarray(res.radial), np.asarray(res.intensity)
    s = np.asarray(res.sigma) if res.sigma is not None else np.full_like(I, np.nan)
    ok = np.isfinite(I) & (I != 0) | (np.isfinite(I) & np.isfinite(s) & (s > 0))
    # pixels per bin: a bin fed by a few corner pixels is not a measurement (the curve ends)
    edges = np.concatenate([[q[0] - (q[1] - q[0]) / 2], (q[1:] + q[:-1]) / 2, [q[-1] + (q[-1] - q[-2]) / 2]])
    npix = np.zeros(q.size)
    for ai, mk in zip(ais, mlist):
        qq = ai.array_from_unit(shape=mk.shape, typ="center", unit=opts.unit, scale=True)
        npix += np.histogram(qq[~mk], bins=edges)[0]
    med = np.median(npix[npix > 0]) if (npix > 0).any() else 0
    ok &= npix >= max(opts.min_pixels_per_bin, opts.min_pixel_fraction * med)
    q, I, s, npix = q[ok], I[ok], s[ok], npix[ok]
    if opts.rebin == "bin" and opts.rebin_n > 1:
        q, I, s = rebin_n(q, I, s, opts.rebin_n, npix)
        npix = None
    elif opts.rebin == "log":
        q, I, s = rebin_log(q, I, s, per_decade=opts.rebin_per_decade, npix=npix)
        npix = None

    extra = {}
    if opts.sectors:
        for c0 in opts.sector_centres_deg:
            parts = []
            for c in (c0, c0 + 180.0):
                lo, hi = c - opts.sector_half_width_deg, c + opts.sector_half_width_deg
                lo, hi = ((lo + 180) % 360) - 180, ((hi + 180) % 360) - 180
                rngs = [(lo, hi)] if lo < hi else [(lo, 180.0), (-180.0, hi)]
                for a, b in rngs:
                    m2 = MultiGeometry(ais, unit=opts.unit, azimuth_range=(a, b), empty=np.nan,
                                       radial_range=(float(q.min()), float(q.max())) if q.size else None)
                    r2 = m2.integrate1d(data, npt, **kw)
                    parts.append((np.asarray(r2.radial), np.asarray(r2.intensity), np.asarray(r2.sigma)))
            xs = parts[0][0]
            Is = np.array([np.interp(xs, x, i) for x, i, _ in parts])
            ss = np.array([np.interp(xs, x, e) for x, _, e in parts])
            w = np.where(np.isfinite(ss) & (ss > 0) & np.isfinite(Is), 1 / ss ** 2, 0)
            den = w.sum(0)
            good = den > 0
            extra[f"sector{int(round(c0))}"] = (xs[good], (w * np.nan_to_num(Is)).sum(0)[good] / den[good],
                                               1 / np.sqrt(den[good]))
    if opts.cake or opts.azimuthal:
        nq, nchi = (int(opts.cake_bins[0]), int(opts.cake_bins[1])) if opts.cake else (npt, int(opts.azimuthal_bins))
        mg2 = MultiGeometry(ais, unit=opts.unit, azimuth_range=(-180, 180), empty=np.nan,
                            radial_range=(float(q.min()), float(q.max())) if q.size else None)
        r2 = mg2.integrate2d(data, nq, nchi, correctSolidAngle=kw["correctSolidAngle"],
                             polarization_factor=kw["polarization_factor"], normalization_factor=norms,
                             lst_mask=mlist, lst_flat=kw["lst_flat"], method=("full", "histogram", "cython"))
        cq, cchi, cI = np.asarray(r2.radial), np.asarray(r2.azimuthal), np.asarray(r2.intensity)
        if opts.cake:
            extra["cake"] = ("cake", cq, cchi, cI)
        if opts.azimuthal:
            band = (cq >= opts.azimuthal_q[0]) & (cq <= opts.azimuthal_q[1])
            with np.errstate(invalid="ignore"):
                Ichi = np.nanmean(np.where(cI[:, band] > 0, cI[:, band], np.nan), axis=1)
                nb = np.sum(np.isfinite(np.where(cI[:, band] > 0, cI[:, band], np.nan)), axis=1)
            good = np.isfinite(Ichi)
            extra["azimuthal"] = (cchi[good], Ichi[good], Ichi[good] / np.sqrt(np.maximum(nb[good], 1)))

    m0 = tiles[0]
    meta = {
        "mode": opts.mode, "tiles": len(tiles), "npt": npt, "radial_extent_px": round(float(extent), 1),
        "unit": opts.unit, "geometry": ginfo, "mask": minfo,
        "frames": [{"used": c.used, "rejected": c.rejected, "error": c.error_from} for c in comb],
        "count_time_s": comb[0].count_time, "i0": m0.i0, "i_exit": m0.i_exit, "transmittance": m0.transmittance,
        "wavelength_nm": m0.wavelength_m * 1e9, "source": m0.source, "sdd_stored_mm": m0.distance_m * 1e3,
        "rebin": opts.rebin,
        "corrections": [] if counts else
        ([n for n, on in (("t", opts.divide_time), ("I0", opts.divide_i0), ("T", opts.divide_transmission),
                          ("solid angle (absolute)", opts.solid_angle)) if on])
        + (["detector efficiency"] if opts.detector_efficiency else [])
        + (["self-absorption (flat)"] if opts.self_absorption else [])
        + ([f"polarisation p={opts.polarization_factor}"] if opts.polarization_factor is not None else []),
    }
    return Curve(q, I, s, meta, npix=npix, extra=extra)
