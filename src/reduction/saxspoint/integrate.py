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


@dataclass
class IntegrationOptions:
    mode: str = "relative"            # relative / counts
    k_pixels_per_point: float = 2.0
    npt: int | None = None            # fixed number of points instead of the automatic one
    unit: str = "q_nm^-1"
    method: tuple = ("full", "histogram", "cython")   # pixel splitting
    detector_efficiency: bool = True
    self_absorption: bool = True
    polarization_factor: float | None = 0.0
    centre: str = "beam_image"
    q_range: tuple[float, float] | None = None
    min_pixels_per_bin: int = 10
    min_pixel_fraction: float = 0.05     # of the median pixels per bin


@dataclass
class Curve:
    q: np.ndarray
    I: np.ndarray
    sigma: np.ndarray
    meta: dict = field(default_factory=dict)


def reduce_measurement(tiles: list[Measurement], cal: Calibration, *,
                       frames: FrameOptions = FrameOptions(), masks: MaskOptions = MaskOptions(),
                       opts: IntegrationOptions = IntegrationOptions()) -> Curve:
    from pyFAI.multi_geometry import MultiGeometry                    # noqa: PLC0415
    if not tiles:
        raise ValueError("no tiles")
    geoms, ginfo = tile_geometries(tiles, cal, centre=opts.centre)
    mlist, minfo = build_masks(tiles, geoms, masks)
    comb: list[Combined] = [combine_frames(m, frames) for m in tiles]

    data, var, flats, norms = [], [], [], []
    for m, g, c in zip(tiles, geoms, comb):
        data.append(c.image)
        var.append(c.variance)
        if opts.mode == "counts":
            flats.append(None)
            norms.append(1.0)
            continue
        tth = g.two_theta()
        f = np.ones(m.shape)
        if opts.detector_efficiency:
            f = f * detector_efficiency(tth, m)
        if opts.self_absorption:
            f = f * self_absorption_flat(tth, m.transmittance)
        flats.append(f)
        norms.append(c.count_time * m.i0 * m.transmittance)

    ais = [g.integrator() for g in geoms]
    # automatic number of points: the radial extent covered, in pixels, / k
    r_px = []
    for g, mk in zip(geoms, mlist):
        R, C = np.indices(mk.shape)
        rr = np.hypot(R - g.beam_rc[0], C - g.beam_rc[1])[~mk]
        if rr.size:
            r_px += [rr.min(), rr.max()]
    extent = (max(r_px) - min(r_px)) if r_px else 1000
    npt = int(opts.npt or max(50, np.ceil(extent / opts.k_pixels_per_point)))

    mg = MultiGeometry(ais, unit=opts.unit, radial_range=opts.q_range, azimuth_range=(-180, 180), empty=np.nan)
    counts = opts.mode == "counts"
    res = mg.integrate1d(data, npt, correctSolidAngle=not counts, lst_variance=var,
                         polarization_factor=None if counts else opts.polarization_factor,
                         normalization_factor=norms, lst_mask=mlist,
                         lst_flat=None if counts else flats, method=opts.method)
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
    m0 = tiles[0]
    meta = {
        "mode": opts.mode, "tiles": len(tiles), "npt": npt, "radial_extent_px": round(float(extent), 1),
        "geometry": ginfo, "mask": minfo,
        "frames": [{"used": c.used, "rejected": c.rejected, "error": c.error_from} for c in comb],
        "count_time_s": comb[0].count_time, "i0": m0.i0, "i_exit": m0.i_exit, "transmittance": m0.transmittance,
        "wavelength_nm": m0.wavelength_m * 1e9, "source": m0.source, "sdd_stored_mm": m0.distance_m * 1e3,
        "corrections": [] if counts else
        ["t", "I0", "T", "solid angle (absolute)"]
        + (["detector efficiency"] if opts.detector_efficiency else [])
        + (["self-absorption (flat)"] if opts.self_absorption else [])
        + ([f"polarisation p={opts.polarization_factor}"] if opts.polarization_factor is not None else []),
    }
    return Curve(q[ok], I[ok], s[ok], meta)
