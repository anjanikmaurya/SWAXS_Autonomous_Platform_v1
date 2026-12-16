"""Step 8: absolute (or per-mass) scale of the subtracted curves, per configuration and source.

Done after each configuration's own Blank is subtracted and before the merge (Pauw 2017; SAXSanalysis
7.3.4): every configuration sees its own spot of the sample (its own T) and every source its own
mass attenuation, so the areal mass is per configuration, not one for the merged curve.

Beer-Lambert with the sample's own transmission T_s = T / T_Blank (same configuration and source):

* mass:   m = rho * t = -ln T_s / (mu/rho)   [g/cm^2]  ->  I / m  in cm^2/g      (powders: no density)
* volume: t = -ln T_s / ((mu/rho) * rho)     [cm], or a thickness given  ->  I / t  in cm^-1

mu/rho from the composition (a chemical formula, xraydb) at the energy of each file. The result is ABSOLUTE
without any standard (December 2026): the EIGER2 counts photons, and I0 (the direct beam) and T are measured
with the same detector, so I = counts / (t I0 T dOmega) is already per incident photon per steradian
(SAXSanalysis' primary-beam method, manual 6.2.9 and 8.1.2: "no measurement of a calibrant is needed"); per mass
it is cm^2 g^-1 sr^-1. Checked on fumed SiO2 (Porod surface, independent-atom scattering) within about 10 %.
K (water or glassy carbon) is an optional cross-check: when given, it multiplies the result. Optional per sample: samples without a
composition (or thickness / density) stay partial absolute (not per mass); so do the Blank and samples with T_s >= 0.99 (-ln T
too small to trust). The areal mass error from the T error is reported, not added to the point errors
(it scales the whole curve).
"""
from __future__ import annotations

import numpy as np

PARTIAL = "partial absolute"   # per incident photon and steradian, still x the sample amount (SAXSanalysis 8.1.1)
SCALE_NOTE = ("absolute: primary-beam method (I0 and T counted by the same photon-counting detector, "
              "no calibrant needed; SAXSanalysis manual 6.2.9, 8.1.2)")
T_LIMIT = 0.99           # T_s at or above this: -ln T_s too uncertain, the curve stays partial absolute


def mu_rho(formula: str, energy_eV: float) -> float:
    """Mass attenuation coefficient (cm^2/g) of a compound at one energy."""
    import xraydb                                                      # noqa: PLC0415
    return float(xraydb.material_mu(formula, energy_eV, density=1.0))   # with rho = 1 g/cm^3: mu/rho


def by_name(sample: str, one, table: dict | None):
    """The value for a sample: the longest pattern of ``table`` its name contains (so "NiFAU" beats
    "FAU" for NiFAU_D1), else ``one``."""
    low = sample.lower()                                               # any case: "fau" finds FAU_C1
    hits = [(len(pat.strip()), v) for pat, v in (table or {}).items()
            if pat and pat.strip() and pat.strip().lower() in low and v not in (None, "")]
    if hits:
        return max(hits, key=lambda h: h[0])[1]
    return one if one not in (None, "") else None


def skipped(s, sample: str) -> str:
    """Why a sample is never put on the mass / volume scale ('' when it is): the Blank and the standards."""
    low = sample.lower()
    if s.merge.blank and s.merge.blank.lower() in low:
        return "the Blank"
    for pat in getattr(s, "units_skip", ()) or ():
        if pat and pat.lower() in low:
            return f"a standard ({pat})"
    return ""


def scale_for(s, sample: str, T_s: float, T_s_var: float, wavelength_nm: float,
              file_thickness_mm: float | None = None) -> dict:
    """How to put one subtracted configuration of ``sample`` on the absolute / mass scale.
    Returns {"divide": factor or None, "units": ..., and what was used}."""
    mode = s.normalise_to
    out = {"mode": mode, "units": PARTIAL, "divide": None}
    if mode not in ("mass", "volume"):
        return out
    why = skipped(s, sample)
    if why:
        return {**out, "note": f"{why}: partial absolute"}
    K = s.absolute_factor or None
    comp = by_name(sample, s.composition, s.composition_by_name)
    d_mm = by_name(sample, s.thickness_mm, s.thickness_by_name)
    if getattr(s, "thickness_source", "") == "file" and file_thickness_mm:
        d_mm = file_thickness_mm
    rho = by_name(sample, getattr(s, "density_g_cm3", None), getattr(s, "density_by_name", {}))
    try:                                                               # a typed "1,0" or "" never stops a run
        d_mm = float(str(d_mm).replace(",", ".")) if d_mm not in (None, "") else None
        rho = float(str(rho).replace(",", ".")) if rho not in (None, "") else None
    except ValueError:
        return {**out, "note": f"thickness {d_mm!r} or density {rho!r} is not a number: partial absolute"}
    if d_mm is not None and not (np.isfinite(d_mm) and d_mm > 0):
        d_mm = None
    if rho is not None and not (np.isfinite(rho) and rho > 0):
        rho = None
    E = 1239.842 / wavelength_nm if wavelength_nm else None
    if mode == "volume" and d_mm:                                        # a thickness given: no T needed
        t_cm = float(d_mm) / 10.0
        return {**out, "units": "cm^-1", "divide": t_cm / (K or 1.0),
                "thickness_cm": t_cm, "from": "thickness given", "K": K}
    if not comp:
        return {**out, "note": "no composition given: partial absolute"}
    if not (np.isfinite(T_s) and 0 < T_s < T_LIMIT):
        return {**out, "note": f"T / T_Blank = {T_s:.4f}: too close to 1 for Beer-Lambert, partial absolute"}
    try:
        mr = mu_rho(str(comp), E)
    except Exception as e:                                             # noqa: BLE001
        return {**out, "note": f"composition {comp!r} not understood ({e}): partial absolute"}
    lnT = -np.log(T_s)
    m = lnT / mr                                                       # g/cm^2
    sm = (np.sqrt(max(T_s_var, 0.0)) / T_s) / mr if T_s_var else None   # from the T error
    info = {"composition": comp, "mu_rho_cm2_g": mr, "energy_eV": E, "T_s": T_s, "K": K}
    if mode == "mass":
        return {**out, **info, "units": "cm^2/g", "divide": m / (K or 1.0),
                "areal_mass_g_cm2": m, "areal_mass_err": sm}
    if not rho:
        return {**out, **info, "note": "volume units need a density or a thickness: partial absolute"}
    t = m / float(rho)
    return {**out, **info, "units": "cm^-1", "divide": t / (K or 1.0),
            "areal_mass_g_cm2": m, "areal_mass_err": sm, "density_g_cm3": float(rho), "thickness_cm": t, "thickness_err": sm / float(rho) if sm else None,
            "from": "Beer-Lambert with the density"}


def check_sources(scales: dict) -> list[str]:
    """Areal mass from each source at one distance should agree (the same spot, the same sample):
    a test of the composition. ``scales``: (config, source, sdd) -> scale_for result."""
    flags = []
    by = {}
    for (cfg, src, sdd), sc in scales.items():
        if sc.get("areal_mass_g_cm2"):
            sd = round(float(sdd)) if sdd not in (None, "") and np.isfinite(float(sdd)) else sdd   # Cu and Mo stored a few 0.1 mm apart
            by.setdefault((cfg, sd), {})[src] = sc["areal_mass_g_cm2"]
    for (cfg, sdd), d in by.items():
        if len(d) > 1:
            vals = sorted(d.items())
            ref = vals[0][1]
            for src, v in vals[1:]:
                if abs(v / ref - 1) > 0.05:
                    flags.append(f"mass per area at {sdd} mm: {vals[0][0]} {ref:.4g}, {src} {v:.4g} g/cm² "
                                 f"({100 * (v / ref - 1):+.0f} %): check the composition in the sample table, "
                                 "or the two sources saw different spots")
    return flags
