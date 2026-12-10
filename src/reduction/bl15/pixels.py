"""BL 1-5 per-pixel masks and factors (steps 2 and 5), from the pyFAI geometry of each detector.

* gap mask: every pixel below 0 (Pilatus module gaps -1, bad pixels -2), read from each frame, so a
  new dead module is masked without a new mask file;
* hot pixels (optional): pixels far above the median of their 3 x 3 neighbourhood;
* sensor efficiency: absorbed fraction 1 - exp(-mu d / cos a) at the incidence angle a of each pixel,
  relative to normal incidence (the tilted WAXS detector sees a up to tens of degrees);
* self-absorption of a flat sample normal to the beam (the SAXSpoint function, same physics).

Factors are cached per detector geometry and energy; self-absorption depends on each frame's T.
"""
from __future__ import annotations

import numpy as np

from ..saxspoint.correct import self_absorption_flat   # noqa: F401  (re-exported for core)

_CACHE: dict = {}


def gap_mask(img: np.ndarray) -> np.ndarray:
    return np.asarray(img) < 0


def hot_pixels(img: np.ndarray, factor: float) -> np.ndarray:
    """Pixels above ``factor`` x (median of their 3 x 3 neighbourhood + 1). Off when factor <= 0."""
    if not factor or factor <= 0:
        return np.zeros(img.shape, bool)
    from scipy.ndimage import median_filter                            # noqa: PLC0415
    a = np.where(img < 0, 0, img).astype(np.float32)
    return a > factor * (median_filter(a, size=3) + 1.0)


def _key(ai, shape, extra=()):
    return (id(ai), ai.dist, ai.poni1, ai.poni2, ai.rot1, ai.rot2, ai.rot3, ai.wavelength, tuple(shape)) + tuple(extra)


def two_theta(ai, shape) -> np.ndarray:
    k = _key(ai, shape, ("tth",))
    if k not in _CACHE:
        _CACHE[k] = np.asarray(ai.twoThetaArray(tuple(shape)), np.float32)
    return _CACHE[k]


def cos_incidence(ai, shape) -> np.ndarray:
    """cos of the angle between the ray and the detector normal, from pyFAI's solid angle (cos^3)."""
    k = _key(ai, shape, ("cos",))
    if k not in _CACHE:
        sa = np.asarray(ai.solidAngleArray(tuple(shape), absolute=False), np.float64)
        _CACHE[k] = np.clip(np.cbrt(sa), 1e-3, 1.0).astype(np.float32)   # relative to the PONI = cos^3 a
    return _CACHE[k]


def sensor_efficiency(ai, shape, sensor_um: float = 450.0, material: str = "Si") -> np.ndarray:
    """Absorbed fraction in the sensor relative to normal incidence (>= 1 at oblique incidence)."""
    k = _key(ai, shape, ("eff", float(sensor_um), material))
    if k not in _CACHE:
        import xraydb                                                  # noqa: PLC0415
        e_eV = 12398.42 / (ai.wavelength * 1e10)
        mu = xraydb.material_mu(material, e_eV, density=2.33 if material == "Si" else None)   # 1/cm
        d = float(sensor_um) * 1e-4
        c = cos_incidence(ai, shape).astype(np.float64)
        _CACHE[k] = ((1 - np.exp(-mu * d / c)) / (1 - np.exp(-mu * d))).astype(np.float32)
        if len(_CACHE) > 64:                                           # a long run with many geometries
            _CACHE.pop(next(iter(_CACHE)))
    return _CACHE[k]


def lab_mm(ai, shape) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(x, y, z) of every pixel centre in mm in the lab frame (z along the beam, x horizontal, y up),
    from the pyFAI geometry, so a tilted detector off the beam is right too."""
    k = _key(ai, shape, ("lab",))
    if k not in _CACHE:
        p = np.asarray(ai.position_array(shape=tuple(shape), corners=False), np.float64) * 1e3   # (z, y, x) m
        _CACHE[k] = (p[..., 2].astype(np.float32), p[..., 1].astype(np.float32), p[..., 0].astype(np.float32))
    return _CACHE[k]


AIR = "N1.562O0.42Ar0.0093C0.0003"      # dry air by atoms per molecule of air (N2 78 %, O2 21 %, Ar 0.93 %, CO2)


def air_path_rel(ai, shape, air_mm: float) -> np.ndarray:
    """Transmission of an air gap of ``air_mm`` (along the detector normal, in front of it) at each pixel,
    relative to the path along the normal: exp(-mu d (1 / cos a - 1)). For a detector outside vacuum."""
    k = _key(ai, shape, ("air", float(air_mm)))
    if k not in _CACHE:
        import xraydb                                                  # noqa: PLC0415
        e_eV = 12398.42 / (ai.wavelength * 1e10)
        mu_mm = xraydb.material_mu(AIR, e_eV, density=1.205e-3) / 10.0  # 1/mm at 20 C, 1 atm
        c = cos_incidence(ai, shape).astype(np.float64)
        _CACHE[k] = np.exp(-mu_mm * float(air_mm) * (1.0 / c - 1.0)).astype(np.float32)
    return _CACHE[k]


def capillary_rel(ai, shape, T: float) -> np.ndarray:
    """Self-absorption of a vertical capillary, the beam through its centre (saxspoint.extras), relative
    to the forward direction, from the lab position of every pixel."""
    from ..saxspoint.extras import capillary_absorption               # noqa: PLC0415
    x, y, z = lab_mm(ai, shape)
    return capillary_absorption(x.astype(np.float64), y.astype(np.float64), z.astype(np.float64), float(T), n=32)


def factors(ai, shape, T: float | None, *, efficiency: bool, sensor_um: float, self_absorption: bool,
            self_absorption_min_deg: float = 0.0, user_flat: np.ndarray | None = None,
            geometry: str = "flat", air_mm: float = 0.0) -> np.ndarray | None:
    """The per-pixel divisor handed to pyFAI as ``flat`` (None when there is none): sensor efficiency x
    self-absorption (flat plate or vertical capillary) x air path x the flat-field file."""
    f = None
    if efficiency:
        f = sensor_efficiency(ai, shape, sensor_um)
    if air_mm and air_mm > 0:
        a = air_path_rel(ai, shape, air_mm)
        f = a if f is None else f * a
    if self_absorption and T is not None and 0 < T < 1:
        tth = two_theta(ai, shape).astype(np.float64)
        sa = capillary_rel(ai, shape, T) if geometry == "cap" else self_absorption_flat(tth, float(T))
        if self_absorption_min_deg > 0:
            sa = np.where(np.degrees(tth) >= self_absorption_min_deg, sa, 1.0)
        f = sa.astype(np.float32) if f is None else f * sa.astype(np.float32)
    if user_flat is not None:
        f = user_flat.astype(np.float32) if f is None else f * user_flat.astype(np.float32)
    return f


def auto_points(ai, shape, divisor: float = 2.0) -> int:
    """Radial pixels the detector spans (beam to the farthest corner; for a detector off the beam, nearest
    to farthest) / divisor: more points than pixels add nothing."""
    py, px = ai.pixel1, ai.pixel2
    try:
        f2d = ai.getFit2D()
        cy, cx = f2d["centerY"], f2d["centerX"]
    except Exception:                                                  # noqa: BLE001
        cy, cx = ai.poni1 / py, ai.poni2 / px
    ny, nx = shape
    yy, xx = np.meshgrid(np.linspace(0, ny, 64), np.linspace(0, nx, 64), indexing="ij")
    r = np.hypot(yy - cy, xx - cx)
    span = r.max() - (0.0 if (0 <= cy <= ny and 0 <= cx <= nx) else r.min())   # a detector off the beam: its own span
    return int(np.clip(round(span / max(divisor, 1.0)), 50, 4000))
