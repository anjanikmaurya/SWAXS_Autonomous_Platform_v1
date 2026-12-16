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


def frame_lines(exp, det: str, c: dict, raw_name: str, ai, raw_path=None, metadata: dict | None = None) -> list[str]:
    """Header lines (without '#') for one reduced frame: the same eight numbered sections as the SAXSpoint 700
    files (src/reduction/saxspoint/report_header.py), the corrections in section [3]."""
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
    return _sections(exp, det, c, raw_name, ai, out, raw_path, metadata or {})


def _scan_info(exp, det, raw_name):
    try:
        from . import scans as bl15_scans                              # noqa: PLC0415
        n = bl15_scans.parse_frame(raw_name, exp.saxs_prefix if det == "saxs" else exp.waxs_prefix,
                                   getattr(exp, "data_format", ".raw"))
        return n
    except Exception:                                                  # noqa: BLE001
        return None


def _sections(exp, det, c, raw_name, ai, corr, raw_path, md) -> list[str]:
    import datetime as _dt                                             # noqa: PLC0415
    D = det.upper()
    bl = exp.bl or {}
    units = c.get("intensity_units") or ""
    ab = "absolute" in exp.normalization
    K = float(c.get("calibration_factor") or 1.0)
    n = _scan_info(exp, det, raw_name)
    sample = getattr(n, "sample", "") if n else ""
    when = ""
    try:
        when = _dt.datetime.fromtimestamp(raw_path.stat().st_mtime).isoformat(timespec="seconds") if raw_path else ""
    except OSError:
        pass
    E_keV = 12.398419843 / (ai.wavelength * 1e10)
    det_name = getattr(getattr(ai, "detector", None), "name", "") or ""
    px = getattr(getattr(ai, "detector", None), "pixel1", None)
    ctemp = md.get("CTEMP", md.get("TEMP"))
    press = md.get("PRESS")
    dd = c.get("diode_dark") or {}
    eb = c.get("empty_beam") or {}
    roles = bl.get("roles") or {}
    h = ["===== REDUCTION REPORT (BL 1-5, src/reduction/bl15/report.py) =====",
         "[1] FILE",
         f"  one frame, {D} detector: sample {sample or '-'}" + (f", scan {getattr(n, 'scan', '')}, frame {getattr(n, 'index', '')}" if n else ""),
         f"  raw file: {raw_path if raw_path else raw_name} (+ its .pdi / CSV row for the counters)",
         "  combined, background-subtracted and SAXS + WAXS files: 1D/<det>/Combined/, Subtracted/, SAXS/Combined/ (steps 7-9, when on)",
         "[2] COLUMNS AND UNITS",
         f"  column 1: q in {exp.unit}",
         f"  column 2: I {units}",
         "  scale: " + (f"absolute (x K = {K:g} from water / glassy carbon)" if ab and K != 1.0 else
                        "relative: the i0 / bstop diodes are not photon counters, so absolute units need K from water or glassy carbon"),
         f"  column 3: sigma = 1 standard deviation of I: {exp.error_model} counting statistics per pixel, propagated through every factor in [3] and the azimuthal average",
         "[3] CORRECTIONS, in the order applied (Pauw et al. 2017 step codes; pyFAI applies the per-pixel divisions "
         "(dark, flat, efficiency, self-absorption, polarisation, solid angle, normalisation) together in one pass)",
         *corr,
         "  Background [BG], per mass / volume and K: step 8 (Combined / Subtracted files), after these.",
         "[4] SAMPLE AMOUNT",
         (f"  thickness d = {_f((c.get('thickness_m') or 0) * 1e3, '.4g')} mm" + (" from T (Beer-Lambert with " + str(exp.compound) +
          f", {exp.density_g_cm3} g/cm^3)" if getattr(exp, "thickness", None) is None else " (given)")) if ab else
         f"  not used in this file; T = {_f(c.get('transmission'), '.5f')} (section 3); per mass / volume in step 8 (Subtracted files)",
         "[5] DETECTOR",
         f"  {det_name or 'Pilatus'} ({D}), pixel {_f(px * 1e6 if px else None, 'g')} um, sensor Si "
         f"{_f((bl.get('sensor_um') or {}).get(det, 450.0), 'g')} um, distance {ai.dist * 1e3:.2f} mm, {E_keV:.3f} keV",
         "  energy threshold: not recorded in the raw file",
         "[6] MEASUREMENT CONDITIONS",
         "  SSRL beamline 1-5; count time " + _f(c.get('count_time_s'), 'g') + " s"
         + (f"; position {', '.join(f'{k} {v:g}' for k, v in sorted(n.position.items()))}" if n and getattr(n, 'position', None) else ""),
         f"  temperature (CTEMP): " + (f"{_f(ctemp, 'g')} C" if ctemp is not None and float(ctemp) != -1 else "not recorded (no sensor)"),
         f"  pressure (PRESS): " + (f"{_f(press, 'g')}" if press not in (None, 0, 0.0) else "not recorded in the raw file")
         + "; cell / holder and sealing: not recorded in the raw file",
         f"  time: {when or '-'} (the raw file's modification time; the .pdi holds no date)",
         "[7] MERGING",
         "  one frame, one detector: not merged (SAXS + WAXS merge is step 9, in SAXS/Combined/)",
         "[8] BLANKS AND STANDARDS",
         f"  diode dark: {dd.get('from') or 'offsets'}; empty beam (T reference): {eb.get('scan') or 'none (T is the raw bstop/i0 ratio)'}",
         f"  background for step 8 (role names): {roles.get('background', '-')}; empty beam: {roles.get('empty', '-')}",
         f"  q calibration: {getattr(ai, 'poni_file', '') or (exp.poni_files or {}).get(det, '-')} ; q standards: {roles.get('q_standards', '-')}",
         f"  absolute standard: {'K = ' + format(K, 'g') + ' applied' if ab and K != 1.0 else 'none applied'} ({roles.get('absolute', 'water / glassy carbon')})",
         "===== END OF REPORT ====="]
    return h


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
    """Header lines of a steps 7-9 file, in the same eight numbered sections as every other data file."""
    kind = {"comb": "frames of one measurement combined", "sub": "combined, minus the background",
            "merge": "SAXS + WAXS merged", "merge_sub": "SAXS + WAXS merged, after background"}[step]
    u = d.get("sc") or {}
    out = ["===== REDUCTION REPORT (BL 1-5 steps 7-9, src/reduction/bl15/report.py) =====",
           "[1] FILE", f"  {kind}: sample {d.get('sample', '-')}" + (f", {d['detector']}" if d.get("detector") else ""),
           f"  frames used: {d.get('files') or 'see section 3'}",
           "[2] COLUMNS AND UNITS", f"  column 1: q in {d.get('unit', 'q_nm^-1')}",
           f"  column 2: I {d.get('units') or 'relative'} (per sr, per transmitted beam" + (", minus the background" if step in ("sub", "merge_sub") else "") + ")",
           "  scale: " + ("absolute (x K)" if u.get("K") else "relative (absolute needs K from water or glassy carbon)"),
           "  column 3: sigma = 1 standard deviation: the frames' errors combined (sqrt(sum sigma^2) / n, or the frame spread with error 'max')"
           + ("; the background's added in quadrature" if step in ("sub", "merge_sub") else ""),
           "[3] CORRECTIONS, in the order applied"]
    out.append("  1-14. per frame: listed in each frame's .dat header in Reduction/ (Pauw et al. 2017 order)")
    out.append(f"  15. Combine (step 7): on; {d.get('frames')} frame(s), left out {d.get('frames_left_out')}; positions {d.get('positions')}, "
               f"left out {d.get('positions_left_out')}; outliers beyond k x MAD of the median curve (level and shape)")
    if step in ("sub", "merge_sub"):
        out.append(f"  16. [BG] Background (step 8): on; {d.get('background')} at scale 1, both in counts per transmitted photon; "
                   f"T_sample = T / T_background = {d.get('T_sample') or '-'}; sigma added in quadrature")
        out.append(f"  17. [TH/AU] Per mass / volume and K (step 8): units {d.get('units')}" + (f"; {d['note']}" if d.get("note") else ""))
    out.append("[4] SAMPLE AMOUNT")
    if u.get("areal_mass_g_cm2"):
        out.append(f"  Beer-Lambert from T_s = {_f(u.get('T_s'), '.5f')}: composition {u.get('composition')}, mu/rho {_f(u.get('mu_rho_cm2_g'), '.4g')} cm^2/g, "
                   f"mass per area {_f(u.get('areal_mass_g_cm2'), '.5g')}" + (f" +- {_f(u.get('areal_mass_err'), '.2g')}" if u.get("areal_mass_err") else "") + " g/cm^2"
                   + (f", thickness {_f(u['thickness_cm'] * 10, '.4g')} mm" if u.get("thickness_cm") else ""))
    elif u.get("thickness_cm"):
        out.append(f"  thickness {_f(u['thickness_cm'] * 10, '.4g')} mm (given)")
    else:
        out.append(f"  not used (units {d.get('units') or 'relative'}" + (f"; {d['note']}" if d.get("note") else "") + ")")
    out += ["[5] DETECTOR", f"  {d.get('detector_info') or 'Pilatus, see each frame header'}; energy threshold: not recorded in the raw file",
            "[6] MEASUREMENT CONDITIONS", f"  {d.get('conditions') or 'per frame: see each frame header'}; transmission {d.get('transmission') or '-'}",
            "[7] MERGING"]
    out.append(f"  {d.get('join')}" if step in ("merge", "merge_sub") and d.get("join") else
               "  not merged (one detector)" if step in ("comb", "sub") else "  SAXS to its reliable end, then WAXS (see the join line)")
    out += ["[8] BLANKS AND STANDARDS",
            f"  background: {d.get('background') or 'none (this file is not subtracted)'}; T_sample = T / T_background = {d.get('T_sample') or '-'}",
            "  diode dark and empty beam: per frame (each frame header, section 8); absolute standard: "
            + (f"K = {u['K']:g}" if u.get("K") else "none applied"),
            "===== END OF REPORT ====="]
    return out
