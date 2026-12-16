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
from pathlib import Path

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
    # I0 = flux_entering_sample as stored, NOT x low_absorber_attenuation (57 Cu, 55 Mo): with the factor the
    # intensities came out 57x below absolute cm^2/g, on two independent checks of fumed SiO2 (Porod law with
    # its 395 m^2/g, and the independent-atom scattering at q = 40-60 nm^-1); without it both agree within
    # about 10 % (December 2026). The i0_absorber switch was removed; an old settings file that still has it loads
    # (unknown keys are skipped by settings._sub).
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
    # per-pixel path (pixels.py): statistics other than the mean, direct log bins, maps and cuts
    statistic: str = "mean"           # mean / clip (sigma-clipped mean) / median
    clip_sigma: float = 3.0
    clip_iter: int = 5
    percentile: float = 50.0
    log_points: int = 300             # for npt_mode 'log' (integrated directly onto log-spaced bins)
    qmap: bool = False
    qmap_bins: tuple[int, int] = (500, 500)
    cuts: bool = False
    cut_dir: str = "b"                # h / v / b
    cut_width_px: float = 5.0
    cut_offset_px: float = 0.0
    gisaxs: bool = False
    alpha_i_deg: float = 0.2
    yoneda_qz: float | None = None
    gi_width: float = 0.05
    coarse_2d: int = 1                # n x n coarser grid for the 2D outputs (cake, q-map) only
    coarse_sum: bool = False          # sum the n x n pixels (as SAXSanalysis' "sum"), else average
    resample_points: int = 500        # rebin 'res': a resampled copy, display only
    self_absorption_geometry: str = "flat"   # flat (plate normal to the beam) / cap (vertical capillary)
    desmear: str = "off"              # off / len (slit length) / lw (length + width profile): Lake, line collimation
    desmear_length_q: float = 0.0     # half slit length in q units (nm^-1), when there is no profile file
    desmear_iterations: int = 30
    desmear_profile: str = ""         # beam profile file (text x_mm, weights; or a SAXSdrive .h5z of the beam)
    desmear_centre_range: list | None = None   # [min, max] offsets (mm) used to centre the profile; None = all
    desmear_smooth: int = 5
    desmear_points: int = 100
    align: bool = False               # rotate the images so a line-shaped beam is horizontal (SAXSanalysis 6.2.1)
    align_mode: str = "fit"           # fit (from the direct-beam image) / man
    align_angle_deg: float = 0.0
    resample_grid: str = "lin"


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


def _prepare(tiles, cal, frames, masks, opts, light: bool = False):
    """Geometry, masks, combined frames and (unless ``light``: the 2D images need only those three)
    the per-pixel corrections and normalisation of every tile."""
    geoms, ginfo = tile_geometries(tiles, cal, centre=opts.centre, box_mm=opts.centre_box_mm,
                                   manual_rc=opts.manual_centre_rc)
    mlist, minfo = build_masks(tiles, geoms, masks)
    comb: list[Combined] = [combine_frames(m, frames) for m in tiles]
    if opts.align:
        from .correct import beam_angle, rotate_about                    # noqa: PLC0415
        ref = min(range(len(tiles)), key=lambda i: abs(tiles[i].x_translation_m) + abs(tiles[i].height_m))
        ang = (beam_angle(tiles[ref]) or 0.0) if opts.align_mode == "fit" else float(opts.align_angle_deg)
        for i, (g, c) in enumerate(zip(geoms, comb)):
            c.image = rotate_about(c.image, -ang, g.beam_rc)
            c.variance = rotate_about(c.variance, -ang, g.beam_rc)
            mlist[i] = (rotate_about(mlist[i].astype(float), -ang, g.beam_rc, order=0, cval=1.0) > 0.5) | ~np.isfinite(c.image)
        ginfo["aligned_deg"] = round(float(ang), 3)
    data, var, flats, norms = [], [], [], []
    if light:
        return geoms, ginfo, mlist, minfo, comb, data, var, flats, norms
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
        if opts.self_absorption and opts.self_absorption_geometry == "cap":
            from .extras import capillary_absorption                     # noqa: PLC0415
            py, px = m.pixel_size_m
            R, C = np.indices(m.shape)
            sa = capillary_absorption((C - g.beam_rc[1]) * px * 1e3, -(R - g.beam_rc[0]) * py * 1e3,
                                      g.distance_m * 1e3, m.transmittance)
            f = f * np.where(np.degrees(tth) >= opts.self_absorption_min_deg, sa, 1.0)
        elif opts.self_absorption:
            sa = self_absorption_flat(tth, m.transmittance)
            f = f * np.where(np.degrees(tth) >= opts.self_absorption_min_deg, sa, 1.0)
        flats.append(np.asarray(f, np.float32) if np.ndim(f) else f)   # float32: half the memory, ample precision
        i0 = m.i0                                                   # as stored, never x the absorber factor (see above)
        norms.append((c.count_time if opts.divide_time else 1.0) * (i0 if opts.divide_i0 else 1.0)
                     * (m.transmittance if opts.divide_transmission else 1.0))
    return geoms, ginfo, mlist, minfo, comb, data, var, flats, norms


_PROFILE_CACHE: dict = {}


def _desmear(q, I, opts: IntegrationOptions, m: Measurement, distance_m: float):
    """Lake desmearing in the curve's q unit; profiles (mm on the detector) are converted with
    this measurement's distance and wavelength. Returns (I, note)."""
    from .extras import lake_desmear, mm_to_q, prepare_profile, read_beam_profile   # noqa: PLC0415
    scale = {"q_nm^-1": 1.0, "q_A^-1": 0.1}.get(opts.unit)
    if scale is None:
        return I, f"not desmeared: needs a q unit (not {opts.unit})"
    length = width = None
    if opts.desmear_profile:
        p = Path(opts.desmear_profile)
        key = (str(p), p.stat().st_mtime if p.exists() else 0)
        if key not in _PROFILE_CACHE:
            _PROFILE_CACHE.clear(); _PROFILE_CACHE[key] = read_beam_profile(p)
        xl, wl_, wd = _PROFILE_CACHE[key]
        wl_nm, L = m.wavelength_m * 1e9, distance_m * 1e3
        kw = dict(centre_range=opts.desmear_centre_range, smooth=opts.desmear_smooth, points=opts.desmear_points)
        x, w = prepare_profile(xl, wl_, **kw)
        length = (mm_to_q(x, L, wl_nm) * scale, w)
        if opts.desmear == "lw":
            if wd is None:
                return I, f"not desmeared: {p.name} has no width profile (third column)"
            xw, ww = prepare_profile(wd[0], wd[1], **{**kw, "points": min(int(opts.desmear_points), 31)})
            width = (mm_to_q(xw, L, wl_nm) * scale, ww)
        note = f"Lake, {'length + width' if width else 'length'} profile from {p.name}"
    elif opts.desmear == "lw":
        return I, "not desmeared: length + width needs a beam profile file"
    elif opts.desmear_length_q > 0:
        note = f"Lake, rectangular slit half length {opts.desmear_length_q} nm^-1"
        length = (np.linspace(-1, 1, 200) * opts.desmear_length_q * scale, np.ones(200))
    else:
        return I, "not desmeared: no slit length and no profile file"
    return lake_desmear(q, I, iterations=opts.desmear_iterations, length=length, width=width), \
        note + f", {opts.desmear_iterations} iterations"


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
    azim_err = frames.error == "azim"
    if azim_err:                                      # spread within each ring (pyFAI 'azimuthal' model)
        kw = {**kw, "lst_variance": None, "error_model": "azimuthal"}
    need_px = (opts.statistic != "mean" or opts.npt_mode == "log" or opts.qmap or opts.cuts or opts.gisaxs
               or (opts.cake and opts.coarse_2d > 1))
    ps = None
    if need_px:
        from .pixels import pixel_set                                   # noqa: PLC0415
        ps = pixel_set(tiles, geoms, mlist, comb, flats, norms, counts=counts,
                       solid_angle=opts.solid_angle, polarization=None if counts else opts.polarization_factor)
    res = mg.integrate1d(data, npt, **kw)
    q, I = np.asarray(res.radial), np.asarray(res.intensity)
    s = np.asarray(res.sigma) if res.sigma is not None else np.full_like(I, np.nan)
    if ps is not None and (opts.statistic != "mean" or opts.npt_mode == "log") and opts.unit == "q_nm^-1":
        from .pixels import bin1d                                       # noqa: PLC0415
        lo, hi = float(np.nanmin(ps.q[ps.q > 0])), float(np.nanmax(ps.q))
        edges = (np.logspace(np.log10(lo), np.log10(hi), int(opts.log_points) + 1) if opts.npt_mode == "log"
                 else np.linspace(lo, hi, npt + 1))
        q, I, s, n_ = bin1d(ps.q, ps.v, ps.var, edges, stat=opts.statistic, clip_sigma=opts.clip_sigma,
                            clip_iter=opts.clip_iter, percentile=opts.percentile)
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

    desmear_note = ""
    if opts.desmear in ("len", "lw") and q.size > 5:
        I, desmear_note = _desmear(q, I, opts, tiles[0], geoms[0].distance_m)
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
    if ps is not None:
        from .pixels import block, cake as pcake, gisaxs as pgi, line_cuts, qmap as pqmap   # noqa: PLC0415
        p2 = block(ps, int(opts.coarse_2d))
        if opts.coarse_sum and opts.coarse_2d > 1:
            p2.v = p2.v * opts.coarse_2d ** 2
            p2.var = p2.var * opts.coarse_2d ** 4
        if opts.qmap:
            qx, qy, M, V = pqmap(p2, int(opts.qmap_bins[0]), int(opts.qmap_bins[1]))
            extra["qmap"] = ("map", qx, qy, M, V)
        if opts.cuts:
            extra.update(line_cuts(ps, opts.cut_dir, opts.cut_width_px, opts.cut_offset_px, npt=min(npt, 1000)))
        if opts.gisaxs:
            gi = pgi(ps, opts.alpha_i_deg, opts.yoneda_qz, opts.gi_width, npt=min(npt, 1000))
            for kname in ("gi_qy", "gi_qz"):
                if kname in gi:
                    extra[kname] = gi[kname]
        if opts.cake and opts.coarse_2d > 1:
            cq, cchi, cI = pcake(p2, int(opts.cake_bins[0]), int(opts.cake_bins[1]))
            extra["cake"] = ("cake", cq, cchi, cI)
    if (opts.cake and "cake" not in extra) or opts.azimuthal:
        nq, nchi = (int(opts.cake_bins[0]), int(opts.cake_bins[1])) if opts.cake else (npt, int(opts.azimuthal_bins))
        mg2 = MultiGeometry(ais, unit=opts.unit, azimuth_range=(-180, 180), empty=np.nan,
                            radial_range=(float(q.min()), float(q.max())) if q.size else None)
        r2 = mg2.integrate2d(data, nq, nchi, correctSolidAngle=kw["correctSolidAngle"],
                             polarization_factor=kw["polarization_factor"], normalization_factor=norms,
                             lst_mask=mlist, lst_flat=kw["lst_flat"], method=("full", "histogram", "cython"))
        cq, cchi, cI = np.asarray(r2.radial), np.asarray(r2.azimuthal), np.asarray(r2.intensity)
        if opts.cake and "cake" not in extra:
            extra["cake"] = ("cake", cq, cchi, cI)
        if opts.azimuthal:
            band = (cq >= opts.azimuthal_q[0]) & (cq <= opts.azimuthal_q[1])
            with np.errstate(invalid="ignore"):
                Ichi = np.nanmean(np.where(cI[:, band] > 0, cI[:, band], np.nan), axis=1)
                nb = np.sum(np.isfinite(np.where(cI[:, band] > 0, cI[:, band], np.nan)), axis=1)
            good = np.isfinite(Ichi)
            extra["azimuthal"] = (cchi[good], Ichi[good], Ichi[good] / np.sqrt(np.maximum(nb[good], 1)))

    for ai in ais:                                     # pyFAI caches an engine per range: free them
        try:
            ai.reset()
        except Exception:                                  # noqa: BLE001
            pass
    del ps
    m0 = tiles[0]
    meta = {
        "mode": opts.mode, "tiles": len(tiles), "npt": npt, "radial_extent_px": round(float(extent), 1),
        "unit": opts.unit, "geometry": ginfo, "mask": minfo,
        "frames": [{"used": c.used, "rejected": c.rejected, "error": c.error_from} for c in comb],
        "count_time_s": comb[0].count_time, "i0": m0.i0, "i_exit": m0.i_exit, "transmittance": m0.transmittance, "transmittance_var": m0.transmittance_var,
        "wavelength_nm": m0.wavelength_m * 1e9, "source": m0.source, "sdd_stored_mm": m0.distance_m * 1e3,
        "sample_thickness_m": m0.sample_thickness_m, "desmeared": opts.desmear != "off" and not desmear_note.startswith("not"),
        "desmear": desmear_note,
        "temperature_C": (m0.sample_temperature_K - 273.15) if np.isfinite(m0.sample_temperature_K) else None,
        "sample_x_mm": m0.sample_x_m * 1e3 if np.isfinite(m0.sample_x_m) else None,
        "sample_y_mm": m0.sample_y_m * 1e3 if np.isfinite(m0.sample_y_m) else None,
        "rebin": opts.rebin, "statistic": opts.statistic, "error_model": "azimuthal" if azim_err else frames.error,
        "corrections": [] if counts else
        ([n for n, on in (("t", opts.divide_time),
                          ("I0", opts.divide_i0),
                          ("T", opts.divide_transmission),
                          ("solid angle (absolute)", opts.solid_angle)) if on])
        + (["detector efficiency"] if opts.detector_efficiency else [])
        + (["self-absorption (flat)"] if opts.self_absorption else [])
        + ([f"polarisation p={opts.polarization_factor}"] if opts.polarization_factor is not None else []),
    }
    return Curve(q, I, s, meta, npix=npix, extra=extra)
