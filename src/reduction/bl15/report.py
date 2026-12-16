"""BL 1-5: every correction of a frame, numbered in the order applied, in the .dat header (December 2026).

Order and names follow the modular correction sequence of Pauw et al. 2017 (J. Appl. Cryst. 50, 1800;
step codes in brackets) and Pauw 2013 (J. Phys.: Condens. Matter 25, 383201): read [DS], mask [MK], dead time
[DT], dark [DC], flat field [FL], time and flux [TI, FX], transmission [TR], self-absorption [SA], detector
efficiency [DE], polarisation [PO], solid angle [SO], thickness [TH], absolute scale [AU]; the background [BG]
is subtracted in step 8, after these, on counts per transmitted photon, then per mass or volume and K.
Each line: on / off, the value used, how. Nothing here changes a number.
"""
from __future__ import annotations

import numpy as np


def _f(x, fmt=".4g", none="-"):
    try:
        return format(float(x), fmt) if x is not None and np.isfinite(float(x)) else none
    except (TypeError, ValueError):
        return none


def frame_lines(exp, det: str, c: dict, raw_name: str, ai) -> list[str]:
    """Header lines (without '#') for one reduced frame."""
    bl = exp.bl or {}
    D = det.upper()
    out = []

    def add(code, name, on, value="", how=""):
        out.append(f"  {len(out) + 1}. [{code}] {name}: {'on' if on else 'off'}" + (f"; {value}" if value else "")
                   + (f"; {how}" if how else ""))
    mask_file = (exp.mask_files or {}).get(det) if hasattr(exp, "mask_files") else None
    E_keV = 12.398419843 / (ai.wavelength * 1e10)
    add("DS", "Read", True, f"{raw_name}, {D} detector, {exp.detector_shapes.get(det)} pixels, {E_keV:.3f} keV",
        f"geometry {getattr(ai, 'poni_file', '') or 'from the .poni'}: distance {ai.dist * 1e3:.2f} mm")
    add("MK", "Mask", True, f"{c.get('masked_pixels', 0)} pixels masked"
        + (f"; mask file {mask_file}" if mask_file else "; no mask file"),
        "mask file | detector gaps (negative pixels)" + (" | hot pixels" if float(bl.get('hot_pixel_factor') or 0) > 0 else ""))
    lim = float(bl.get("count_rate_limit") or 0)
    add("DT", "Dead time / count rate (check)", bool(lim),
        f"highest pixel rate {_f(c.get('max_count_rate'), '.3g')} counts/s, limit {lim:.0g}" if lim else "",
        "rate correction done by the Pilatus itself; frames above the linear range are flagged, not corrected")
    dd = c.get("diode_dark") or {}
    dark_img = bool(getattr(exp, f"{det}_dark", None) is not None)
    add("DC", "Dark current", True,
        ("diodes: i0 " + _f(dd.get('i0_per_s'), '.4g') + "/s, bstop " + _f(dd.get('bstop_per_s'), '.4g') + f"/s ({dd.get('from')})"
         if dd.get("from") and dd.get("from") != "offsets" else
         f"diode offsets i0 {_f(dd.get('i0'), 'g')}, bstop {_f(dd.get('bstop'), 'g')}")
        + ("; detector dark image subtracted" if dark_img else "; no detector dark image (the Pilatus has no dark current)"),
        "diode counts minus their dark rate x count time")
    flat_file = bool(getattr(exp, f"{det}_flat", None) is not None)
    add("FL", "Flat field", flat_file, "flat-field file applied" if flat_file else "the detector's own flat field (in the camera)")
    norm = "+".join(exp.normalization) or "none"
    add("TI/FX", "Time and incident flux", bool(exp.normalization),
        f"normalisation '{norm}': i0 {_f(c.get('i0_corrected'), '.6g')}, bstop {_f(c.get('bstop_corrected'), '.6g')}, "
        f"count time {_f(c.get('count_time_s'), 'g')} s",
        "divided by the diode counts, which scale with flux x time (so no separate time division); "
        "bstop = transmitted beam, i0 = incident beam")
    eb = c.get("empty_beam") or {}
    add("TR", "Transmission", "bstop" in exp.normalization or "absolute" in exp.normalization,
        f"T = {_f(c.get('transmission'), '.5f')}"
        + (f" = (bstop/i0) / (bstop/i0 of the empty beam {eb.get('scan')})" if eb else
           " (true T from i0_air / bstop_air)" if c.get("transmission_is_true") else
           f" is only the raw bstop/i0 ratio {_f(c.get('transmission_raw'), '.5f')} (no empty beam)"),
        "the bstop normalisation divides by I0 x T")
    T = c.get("transmission") if c.get("transmission_is_true") else None
    sa_on = bool(bl.get("self_absorption", True)) and T is not None and 0 < float(T) < 1
    geom = str(bl.get("self_absorption_geometry") or "flat")
    if sa_on:
        x = -np.log(float(T))
        add("SA", "Self-absorption", True,
            f"{'vertical capillary, beam through its centre' if geom == 'cap' else 'flat sample normal to the beam'}, "
            f"T = {float(T):.5f}, x = -ln T = {x:.5f}"
            + (f", applied above 2theta = {float(bl.get('self_absorption_min_deg')):g} deg" if bl.get("self_absorption_min_deg") else ""),
            ("path lengths through a circular cross-section, numerically (32 points)" if geom == "cap" else
             "A(2theta) = [exp(-x/cos 2theta) - exp(-x)] / [x (1 - 1/cos 2theta)] / exp(-x); I / A (A = 1 at 2theta = 0)"))
    else:
        add("SA", "Self-absorption", False, "needs a true T (an empty-beam scan or i0_air / bstop_air)"
            if bl.get("self_absorption", True) else "switched off")
    air = float((bl.get("air_path_mm") or {}).get(det) or 0.0)
    if air:
        add("AB", "Air path absorption", True, f"{air:g} mm of air", "relative to the forward direction")
    sensor = float((bl.get("sensor_um") or {}).get(det, 450.0) or 450.0)
    add("DE", "Detector (sensor) efficiency", bool(bl.get("sensor_efficiency", True)),
        f"Si {sensor:g} um at {E_keV:.3f} keV",
        "eff = [1 - exp(-mu d / cos a)] / [1 - exp(-mu d)], a = incidence angle on the sensor; I / eff")
    p = exp.polarization_factor
    add("PO", "Polarisation", p is not None,
        (f"factor p = {p:g} (pyFAI: P = (1 + cos^2 2theta)/2 - p/2 cos(2 chi) sin^2 2theta; synchrotron, horizontal "
         "polarisation, p about 0.95-0.99)" if p is not None else "not applied (polarization_factor: null)"), "I / P" if p is not None else "")
    sr = exp.correct_solid_angle and bl.get("solid_angle_absolute", True)
    add("SO", "Solid angle", bool(exp.correct_solid_angle),
        (f"absolute: per steradian, Omega0 = pixel area / L^2 = {_f(c.get('solid_angle_sr'), '.4g')} sr, x cos^3 2theta per pixel"
         if sr else "relative to the PONI pixel (cos^3 2theta) only") if exp.correct_solid_angle else "",
        "same scale for SAXS and WAXS" if sr else "")
    ab = "absolute" in exp.normalization
    add("TH", "Thickness", ab, f"d = {_f((c.get('thickness_m') or 0) * 1e3, '.4g')} mm"
        + (" (from T, Beer-Lambert with the compound)" if getattr(exp, "thickness", None) is None else " (given)") if ab else
        "per mass or volume is step 8, after the background",
        "I / d; note: the literature subtracts the background BEFORE dividing by d (Pauw 2017); for subtracted data "
        "prefer normalisation 'bstop' and per mass / volume in step 8" if ab else "")
    add("AU", "Absolute scale K", ab and float(c.get("calibration_factor") or 1.0) != 1.0,
        f"K = {_f(c.get('calibration_factor'), 'g')}" if ab else "relative units (absolute needs K from water or glassy carbon; "
        "the diodes are not photon counters)", "I x K" if ab else "")
    add("AI", "Azimuthal integration", True, f"{c.get('npt')} points in {exp.unit}, error model '{exp.error_model}'",
        "pyFAI integrate1d; sigma: Poisson counts propagated through all the factors above")
    units = c.get("intensity_units") or ""
    head = ["===== REDUCTION STEPS (BL 1-5, src/reduction/bl15/report.py) =====",
            f"Columns: q in {exp.unit}, I {units}, sigma = 1 standard deviation of I",
            "Corrections in the order applied (Pauw et al. 2017 step codes); pyFAI applies the per-pixel divisions "
            "(dark, flat, efficiency, self-absorption, polarisation, solid angle, normalisation) together in one pass:"]
    tail = ["Background [BG], per mass / volume and K: step 8 (Combined / Subtracted files), after these.",
            "===== END OF STEPS ====="]
    return head + out + tail


def insert_into_dat(path, lines: list[str]) -> None:
    """Put the lines (as '#' comments) at the end of the header of a .dat (before the first data row)."""
    from pathlib import Path                                           # noqa: PLC0415
    p = Path(path)
    txt = p.read_text(encoding="utf-8").splitlines(True)
    k = 0
    while k < len(txt) and txt[k].lstrip().startswith("#"):
        k += 1
    # keep the column-name line (pyFAI's last header line) right above the data
    j = k - 1 if k > 0 and ("q_" in txt[k - 1] or "2th" in txt[k - 1]) else k
    new = txt[:j] + [f"# {x}\n" for x in lines] + txt[j:]
    p.write_text("".join(new), encoding="utf-8")


def post_lines(step: str, d: dict) -> list[str]:
    """Header lines of a steps 7-9 file: what was done on top of the frames' own corrections."""
    out = ["===== STEPS 7-9 (BL 1-5) ====="]
    out.append("  per-frame corrections: see the header of each frame's .dat in Reduction/ (numbered, Pauw et al. 2017 order)")
    out.append(f"  7. Combine: on; {d.get('frames')} frame(s), left out {d.get('frames_left_out')}; positions {d.get('positions')}, "
               f"left out {d.get('positions_left_out')}; outliers beyond k x MAD of the median curve (level and shape)")
    if step in ("sub", "merge_sub"):
        out.append(f"  8a. [BG] Background: on; {d.get('background')} at scale 1, both in counts per transmitted photon; "
                   f"T_sample = T / T_background = {d.get('T_sample') or '-'}; sigma added in quadrature")
        out.append(f"  8b. [TH/AU] Per mass / volume and K: units {d.get('units')}" + (f"; {d['note']}" if d.get("note") else ""))
    if step in ("merge", "merge_sub"):
        out.append(f"  9. Merge SAXS + WAXS: {d.get('join') or 'see the join line below'}")
    out.append("===== END OF STEPS =====")
    return out
