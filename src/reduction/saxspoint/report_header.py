"""The header of every SAXSpoint 700 data file: what a reader needs to use the numbers without asking.

Eight numbered sections, the same in every file (December 2026, from the users' list):

1. File: which measurement setting it holds (or that it is merged), and the other files of the sample.
2. Columns and units: q in nm^-1, the intensity unit and whether the scale is relative or absolute,
   what the error column holds; for a merged file the setting code of each point.
3. Corrections, numbered in the order applied: on / off, the value used, how. Polarisation with its
   convention, self-absorption with its formula and value.
4. Sample amount: transmission, composition, mu/rho, mass per area.
5. Detector: model, sensor, energy threshold (as recorded, else "not recorded in the raw file").
6. Measurement conditions: chamber, holder / cell, times of each measurement.
7. Merging: where each setting starts and stops and the level factors (a mismatch is reported).
8. Blanks and standards.

Lines that other code reads (Sample:, Overlaps:, Overlap rule ... used:, Level at each join:, Units:, Flags:)
keep their exact start. Nothing here changes a number in the file: it only describes it.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from .absolute import SCALE_NOTE

# setting code of each point in a merged file (column 4)
SETTING_CODES = {"SAXS Cu": 1, "WAXS Cu": 2, "ExtremeWAXS Cu": 3, "ExtremeWAXS Mo": 4}
NAMES = {"ExtremeWAXS": "extended WAXS (ExtremeWAXS)"}
NOT_RECORDED = "not recorded in the raw file"


def setting_code(name: str, extra: dict) -> int:
    """1-4 for the usual four settings; any other one gets 5, 6 ... in order of appearance."""
    if name in SETTING_CODES:
        return SETTING_CODES[name]
    if name not in extra:
        extra[name] = 5 + len(extra)
    return extra[name]


def _f(x, fmt=".4g", none="-"):
    try:
        return format(float(x), fmt) if x is not None and np.isfinite(float(x)) else none
    except (TypeError, ValueError):
        return none


def _sensor_mu(meta: dict) -> float | None:
    """Linear attenuation (1/cm) of the Si sensor at the file's energy, for the efficiency line."""
    try:
        import xraydb                                                  # noqa: PLC0415
        return float(xraydb.material_mu("Si", 1239.842 / float(meta["wavelength_nm"]), density=2.33))
    except Exception:                                                  # noqa: BLE001
        return None


def _two_theta_max(meta: dict, q_max: float) -> float | None:
    try:
        x = float(q_max) * float(meta["wavelength_nm"]) / (4 * np.pi)
        return float(np.degrees(2 * np.arcsin(min(x, 1.0))))
    except Exception:                                                  # noqa: BLE001
        return None


def holder_from_experiment(path: Path, stop: Path | None = None) -> str:
    """The sample holder SAXSdrive lists in the *.Experiment.xml next to (or above) the data, e.g.
    'Powder/Paste Holder 4x5'; '' when there is none."""
    try:
        d = Path(path).parent
        for _ in range(6):
            for x in sorted(d.glob("*.Experiment.xml")):
                s = x.read_text(encoding="utf-8-sig", errors="replace")
                for m in re.finditer(r"<DeviceInfosItem>(.*?)</DeviceInfosItem>", s, re.S):
                    g = re.search(r"<DeviceGroup>([^<]*)", m.group(1))
                    n = re.search(r"<Name>([^<]*)", m.group(1))
                    if g and n and g.group(1).strip().lower() == "sample holder":
                        return n.group(1).strip()
            if stop is not None and d.resolve() == Path(stop).resolve():
                break
            if d.parent == d:
                break
            d = d.parent
    except Exception:                                                  # noqa: BLE001
        pass
    return ""


def raw_info(m, tiles, data_dir: str) -> dict:
    """What the raw files say, for sections 1, 5 and 6 (stored with the configuration's curve)."""
    t0 = tiles[0]

    def rel(p):
        try:
            return Path(p).resolve().relative_to(Path(data_dir).resolve()).as_posix()
        except (ValueError, OSError):
            return str(p)
    times = sorted(t.file_time for t in tiles if t.file_time)
    clock = [c for t in tiles for c in (t.frame_clock_s or ())]
    return {
        "data_directory": str(data_dir),
        "files": [rel(f.path) for f in m.files],
        "ambient_status": t0.ambient_status or "",
        "file_time_first": times[0] if times else "", "file_time_last": times[-1] if times else "",
        "frames_per_tile": int(t0.frames.shape[0]) if getattr(t0, "frames", None) is not None and t0.frames.ndim == 3 else len(t0.frame_clock_s or ()),
        "frame_clock_max_s": max(clock) if clock else None,
        "detector": t0.detector, "detector_number": t0.detector_number, "sensor": f"{t0.sensor_material} {t0.sensor_thickness_m * 1e6:.0f} um",
        "pixel_um": round(t0.pixel_size_m[1] * 1e6, 2) if t0.pixel_size_m and t0.pixel_size_m[1] else None,
        "threshold_keV": t0.threshold_keV,
        "detector_corrections": dict(t0.corrections_applied or {}),
        "source_name": t0.source_name, "source_kV": t0.source_kV, "source_mA": t0.source_mA,
        "collimation": t0.collimation, "holder_position": t0.holder_position,
        "holder_type": holder_from_experiment(m.files[0].path, data_dir),
        "absorber": t0.absorber_attenuation,
        "sample_thickness_file_m": t0.sample_thickness_m,
    }


# ── sections ───────────────────────────────────────────────────────────────────────────────────────
def _units(s, kind: str, units: dict | None) -> tuple[str, str]:
    """(intensity unit, scale) for column 2."""
    if kind == "reduced":
        return ("1/sr, per incident photon of the transmitted beam: counts / (t · I0 · T · dOmega); not yet per mass "
                "(the _sub.dat files are)", "partial absolute: absolute per photon and steradian, still x the sample amount "
                "(SAXSanalysis 8.1.1; no calibrant needed: I0 and T are counted by the same photon-counting detector); "
                "between measurement settings within about +-10 %")
    u = units or {}
    if not u.get("divide"):
        return (f"1/sr, per incident photon of the transmitted beam, minus the Blank; not per mass ({u.get('note') or 'per-mass scale off'})",
                "partial absolute (still x the sample amount)")
    if u.get("areal_mass_g_cm2") and not u.get("thickness_cm"):
        unit = "cm^2 g^-1 sr^-1 (per gram: I / areal mass)"
    else:
        unit = "cm^-1 sr^-1 (per volume: I / thickness)"
    return unit, (SCALE_NOTE + (f"; x K = {u['K']:g} from the standard check" if u.get("K") else "; no standard applied (none needed)")
                  + "; between measurement settings the levels agree within about +-10 % (each setting sees its own spot "
                  "of the sample; the measured ratios are in section 7)")


def _error_text(meta: dict, kind: str, merged: bool = False) -> str:
    e = (meta.get("frames") or [{}])[0].get("error") or meta.get("error_model") or "poisson"
    how = {"max(poisson, spread)": "the larger of the Poisson counting error and the spread between frames",
           "poisson": "Poisson counting statistics", "spread": "the standard error of the spread between frames",
           "azimuthal": "the spread over the azimuth of the ring"}.get(e, e)
    t = f"1 standard deviation of I: {how}, propagated through the corrections and the azimuthal average"
    if kind == "subtracted":
        t += "; the Blank's error added in quadrature; scaled with I (the areal-mass error is NOT included, see section 4)"
    if merged:
        t += "; each point keeps the error of the setting it comes from (times its level factor)"
    return t


def _corrections(s, meta: dict, kind: str, units: dict | None, q_max: float | None) -> list[str]:
    o = s.integration
    raw = meta.get("raw") or {}
    dc = raw.get("detector_corrections") or {}
    fr = meta.get("frames") or [{}]
    tb = meta.get("t_blank") or {}
    T = meta.get("transmittance")
    out = []

    def add(name, on, value="", how=""):
        out.append(f"  {len(out) + 1}. {name}: {'on' if on else 'off'}" + (f"; {value}" if value else "") + (f"; {how}" if how else ""))
    add("Detector count-rate, flat-field and pixel-mask corrections", all(dc.values()) if dc else True,
        ", ".join(f"{k}={v}" for k, v in dc.items()) or "as flagged in the file", "done by the EIGER2 / SAXSdrive before saving")
    add("Frame combination", True,
        f"{raw.get('frames_per_tile') or '?'} frames x {_f(meta.get('count_time_s'), 'g')} s per tile, used {fr[0].get('used')}, "
        f"rejected {fr[0].get('rejected') or 'none'}", f"{s.frames.mode} of the frames; with 3 or more frames, outliers beyond {s.frames.mad_limit:g} x MAD dropped"
        if s.frames.reject_outliers else f"{s.frames.mode} of the frames")
    mk = meta.get("mask") or {}
    add("Masks", True, f"beamstop radius {mk.get('beamstop_radius_mm')} mm (arm {mk.get('arm')}), holder shadow '{mk.get('shadow')}'"
        + (f", tiles left out {sorted(meta['tiles_out'])}" if meta.get("tiles_out") else ""),
        "detector bad pixels and gaps from the file, beamstop and holder shadow from the images")
    g = meta.get("geometry") or {}
    add("Geometry (q of each pixel)", True, f"distance {_f((g.get('distance_m') or np.nan) * 1e3, '.2f')} mm ({g.get('calibration', '')}), "
        f"beam centre {g.get('centre_from', '')}, shift {g.get('centre_shift_px')} px",
        f"pyFAI, wavelength {_f(meta.get('wavelength_nm'), '.5f')} nm ({meta.get('source', '')})")
    add("Exposure time t", o.divide_time, f"{_f(meta.get('count_time_s'), 'g')} s per frame", "I / t")
    add("Incident flux I0", o.divide_i0, f"I0 = {_f(meta.get('i0'), '.6g')} counts (flux_entering_sample)",
        f"I / I0; the direct-beam image is taken through the low absorber (x{_f(raw.get('absorber'), 'g')}), that factor is NOT applied "
        "(both checks of the absolute scale agreed without it)")
    add("Transmission T", o.divide_transmission,
        (f"T = {_f(T, '.5f')} = T_file {_f(tb.get('T_file'), '.5f')} / T_Blank {_f(tb.get('T_blank'), '.5f')} ({tb.get('blank')})"
         if tb else f"T = {_f(T, '.5f')} (from the file, flux_exiting / flux_entering)"), "I / T")
    add("Solid angle", o.solid_angle, "absolute: dOmega = pixel area x cos^3(2theta) / L^2 (sr)", "I per steradian")
    mu = _sensor_mu(meta)
    add("Detector (sensor) efficiency", o.detector_efficiency,
        f"{raw.get('sensor') or 'Si 450 um'}, mu = {_f(mu, '.4g')} 1/cm at {_f(1239.842 / meta['wavelength_nm'] / 1e3 if meta.get('wavelength_nm') else None, '.3f')} keV",
        "eff(2theta) = [1 - exp(-mu d / cos 2theta)] / [1 - exp(-mu d)], relative to the forward direction (I0 is measured there)")
    p = o.polarization_factor
    add("Polarisation", p is not None,
        (f"factor p = {p:g} (pyFAI convention: P = (1 + cos^2 2theta)/2 - p/2 · cos(2 chi) · sin^2 2theta, chi from the horizontal); "
         + ("p = 0: unpolarised laboratory source, P = (1 + cos^2 2theta)/2" if p == 0 else "") if p is not None else ""),
        "I / P")
    if o.self_absorption and T and 0 < float(T) < 1:
        x = -np.log(float(T))
        tt = _two_theta_max(meta, q_max) if q_max else None
        a = None
        if tt:
            c = 1 / np.cos(np.radians(tt))
            a = (np.exp(-x * c) - np.exp(-x)) / (x * (1 - c)) / np.exp(-x) if abs(c - 1) > 1e-9 else 1.0
        add("Self-absorption", True, f"flat sample normal to the beam, T = {_f(T, '.5f')}, x = -ln T = {_f(x, '.5f')}"
            + (f"; A = {_f(a, '.4f')} at the largest angle of this file (2theta = {_f(tt, '.1f')} deg)" if a is not None else "")
            + (f"; applied above 2theta = {o.self_absorption_min_deg:g} deg" if o.self_absorption_min_deg else ""),
            "A(2theta) = [exp(-x/cos 2theta) - exp(-x)] / [x (1 - 1/cos 2theta)] / exp(-x), x = -ln T; I / A (A = 1 at 2theta = 0)")
    else:
        add("Self-absorption", False, f"T = {_f(T, '.5f')}" if T else "", "needs 0 < T < 1" if o.self_absorption else "")
    add("Azimuthal integration", True, f"{meta.get('npt')} points, statistic '{meta.get('statistic')}', rebin '{meta.get('rebin')}'",
        f"pyFAI MultiGeometry over {meta.get('tiles')} tile(s), pixel splitting {o.method[0] if o.method else ''}; each tile keeps its own geometry")
    add("Desmearing", bool(meta.get("desmeared")), meta.get("desmear") or "", "")
    fl = meta.get("fluorescence")

    def add_fluor():
        if not fl:
            return
        if fl.get("applied"):
            add("X-ray fluorescence background", True,
                f"flat {fl['offset']:.4g} subtracted ({100 * fl['offset'] / fl['level_mo']:.0f} % of the level at q "
                f"{fl['q_lo']:.3g}-{fl['q_hi']:.3g}), +- {fl['err']:.2g}" + (f"; {', '.join(fl['elements'])}" if fl.get("elements") else ""),
                "median of I(this source) - I(Cu, same distance) over the upper overlap, peaks left out, scale kept 1; "
                "the fluorescence is isotropic and flat in q, the Blank does not hold it, and the detector threshold "
                "is not recorded")
        else:
            add("X-ray fluorescence background", False, fl.get("why", ""), f"Setup step 8: {fl.get('mode', 'auto')}")
    if kind != "subtracted":
        add_fluor()
    if kind == "subtracted":
        u = units or {}
        add("Blank subtraction", True, f"Blank {meta.get('blank') or u.get('blank') or '?'} (same setting and source), scale 1",
            "I - I_Blank, the Blank interpolated onto this q grid, never extrapolated")
        add("Per-mass / per-volume scale", bool(u.get("divide")),
            (f"divided by the areal mass {_f(u.get('areal_mass_g_cm2'), '.5g')} g/cm^2 (section 4)" if u.get("areal_mass_g_cm2") and not u.get("thickness_cm")
             else f"divided by the thickness {_f((u.get('thickness_cm') or np.nan) * 10, '.4g')} mm" if u.get("thickness_cm") else u.get("note", "")), "")
        add_fluor()
        add("Absolute scale", True, SCALE_NOTE + (f"; x K = {u['K']:g} from the water / glassy-carbon check" if u.get("K") else "; K not applied"),
            "the standard is only a cross-check here")
    return out


def _amount(s, kind: str, parts_units: list[tuple[str, dict]]) -> list[str]:
    if kind == "reduced":
        return ["  per mass only in the background-subtracted files (_sub.dat); transmission of this file in section 3"]
    if s.normalise_to not in ("mass", "volume"):
        return ["  not used: per mass / per volume is off (Setup, step 8); intensities are partial absolute"]
    out = [f"  method: Beer-Lambert from the sample's own transmission, T_s = T / T_Blank (same setting and source); "
           f"m = -ln(T_s) / (mu/rho) in g/cm^2; mu/rho from the composition with xraydb at the energy of each source"]
    for name, u in parts_units:
        if not u:
            continue
        if not u.get("divide"):
            out.append(f"  {name}: not per mass ({u.get('note') or 'not scaled'})")
            continue
        out.append(f"  {name}: T_s {_f(u.get('T_s'), '.5f')}, composition {u.get('composition')}, mu/rho {_f(u.get('mu_rho_cm2_g'), '.4g')} cm^2/g "
                   f"at {_f((u.get('energy_eV') or np.nan) / 1e3, '.3f')} keV, mass per area {_f(u.get('areal_mass_g_cm2'), '.5g')}"
                   + (f" +- {_f(u.get('areal_mass_err'), '.2g')}" if u.get("areal_mass_err") else "") + " g/cm^2"
                   + (f", density {_f(u.get('density_g_cm3'), 'g')} g/cm^3, thickness {_f(u['thickness_cm'] * 10, '.4g')} mm" if u.get("thickness_cm") else "")
                   + (f" (composition from {u['table']})" if u.get("table") else ""))
    return out


def _detector(meta: dict) -> list[str]:
    r = meta.get("raw") or {}
    thr = r.get("threshold_keV")
    return [f"  {r.get('detector') or 'EIGER2'} (serial {r.get('detector_number') or NOT_RECORDED}), sensor {r.get('sensor') or '-'}, pixel {r.get('pixel_um') or '-'} um",
            f"  energy threshold ({meta.get('source', '')}): " + (f"{thr:g} keV" if thr else NOT_RECORDED),
            f"  source: {r.get('source_name') or '-'} ({meta.get('source', '')}), {_f(r.get('source_kV'), 'g')} kV, {_f(r.get('source_mA'), 'g')} mA; "
            f"collimation {r.get('collimation') or '-'}"]


def _conditions(meta: dict, name: str = "") -> list[str]:
    r = meta.get("raw") or {}
    pre = f"{name}: " if name else ""
    return [f"  {pre}chamber: {r.get('ambient_status') or NOT_RECORDED}; pressure: {NOT_RECORDED}",
            f"  {pre}holder / cell: {r.get('holder_type') or NOT_RECORDED}, position {r.get('holder_position') or '-'}; sealed: {NOT_RECORDED}",
            f"  {pre}times: file_time of the first tile {r.get('file_time_first') or NOT_RECORDED}, of the last {r.get('file_time_last') or '-'} "
            f"(SAXSdrive's file_time; the file does not say whether it marks the start or the end of the tile); "
            f"each tile {r.get('frames_per_tile') or '?'} x {_f(meta.get('count_time_s'), 'g')} s, frame clock up to {_f(r.get('frame_clock_max_s'), '.0f')} s",
            f"  {pre}temperature {_f(meta.get('temperature_C'), '.2f')} C; sample stage x {_f(meta.get('sample_x_mm'), '.3f')} mm, y {_f(meta.get('sample_y_mm'), '.3f')} mm"]


def _files_line(meta: dict, name: str = "") -> list[str]:
    r = meta.get("raw") or {}
    fs = r.get("files") or []
    return [f"  {name + ': ' if name else ''}{len(fs)} raw file(s) in {r.get('data_directory', '-')}:"] + [f"    {f}" for f in fs]


def _standards(s, metas: list[tuple[str, dict]], blanks: list[str]) -> list[str]:
    out = [f"  Blank (empty holder, subtracted per setting at scale 1): {', '.join(sorted(set(blanks))) or 'none used in this file'}"]
    for name, m in metas:
        g = m.get("geometry") or {}
        tb = m.get("t_blank") or {}
        out.append(f"  {name}: q calibration '{g.get('calibration', '-')}'"
                   + (f"; T relative to {tb.get('blank')} (T_Blank {_f(tb.get('T_blank'), '.5f')})" if tb else ""))
        if m.get("blank_files"):
            out.append(f"    Blank {m.get('blank')} raw files: " + "; ".join(m["blank_files"]))
    out.append(f"  absolute scale: primary-beam method, no calibrant needed; water / glassy-carbon K: "
               + (f"{s.absolute_factor:g} applied" if s.absolute_factor else "none applied"))
    out.append(f"  standards never scaled per mass: {', '.join(s.units_skip) or '-'}")
    return out


# ── whole headers ─────────────────────────────────────────────────────────────────────────────────
def setting_header(s, sample: str, idx: int, config: str, source: str, meta: dict, *, kind: str = "reduced",
                   units: dict | None = None, q_max: float | None = None, used: dict | None = None,
                   siblings: list[str] | None = None, legacy: list[str] | None = None) -> list[str]:
    """Header of a file holding one measurement setting. kind: reduced (Reduction/extra) / subtracted."""
    name = f"{config} {source}"
    unit, scale = _units(s, kind, units)
    h = list(legacy or [])
    h += ["(the lines above are the short summary the platform reads; the full report follows)" if legacy else "",
          f"===== REDUCTION REPORT: {sample} {idx:04d}, {NAMES.get(config, config)} {source} =====",
          "[1] FILE",
          f"  one measurement setting: {name}, stored distance {_f(meta.get('sdd_stored_mm'), '.0f')} mm"
          + ("; background subtracted" if kind == "subtracted" else "; before background subtraction"),
          *(["  other files of this sample: " + "; ".join(siblings)] if siblings else []),
          *_files_line(meta),
          "[2] COLUMNS AND UNITS",
          "  column 1: q in nm^-1 (q = 4 pi sin(theta) / lambda)",
          f"  column 2: I in {unit}",
          f"  scale: {scale}",
          f"  column 3: sigma = {_error_text(meta, kind)}",
          "[3] CORRECTIONS, in the order applied",
          *_corrections(s, meta, kind, units, q_max),
          "[4] SAMPLE AMOUNT",
          *_amount(s, kind, [(name, units or {})]),
          "[5] DETECTOR",
          *_detector(meta),
          "[6] MEASUREMENT CONDITIONS",
          *_conditions(meta),
          "[7] MERGING",
          (f"  in the merged file this setting is used from q {used['q_from']:g} to {used['q_to']:g} nm^-1" if used
           else "  this file is one setting, not merged; its whole q range is here (the merged file says where each setting is used)"),
          "[8] BLANKS AND STANDARDS",
          *_standards(s, [(name, meta)], [meta.get("blank") or (units or {}).get("blank") or ""] if kind == "subtracted" else []),
          "===== END OF REPORT ====="]
    return h


def merged_header(s, sample: str, idx: int, tag: str, info: dict, parts, *, after_background: bool,
                  legacy: list[str], codes: dict[str, int], siblings: list[str] | None = None,
                  q_max: float | None = None) -> list[str]:
    """Header of a merged file: the legacy lines first (read by Inspect), then the report."""
    kind = "subtracted" if after_background else "reduced"
    _x: dict = {}
    parts = sorted(parts, key=lambda p: setting_code(f"{p.config} {p.source}", _x))
    u0 = next((p.meta.get("units") for p in parts if (p.meta.get("units") or {}).get("divide")), None) if after_background else None
    unit, scale = _units(s, kind, u0 if u0 else (parts[0].meta.get("units") if after_background and parts else None))
    jn = {(j["to"]): j for j in info.get("joins") or []}
    h = list(legacy)
    h += ["(the lines above are the short summary the platform reads; the full report follows)",
          f"===== REDUCTION REPORT: {sample} {idx:04d}, merged ({tag}) =====",
          "[1] FILE",
          f"  merged curve of the settings {', '.join(info.get('parts', []))}"
          + ("; background subtracted per setting before the merge" if after_background else "; before background subtraction"),
          "  every setting is also in its own file (use those to choose the q range yourself): "
          + ("; ".join(siblings) if siblings else "1D/<det>/Reduction/extra/ and, after background, 1D/<det>/Subtracted/extra/"),
          "[2] COLUMNS AND UNITS",
          "  column 1: q in nm^-1 (q = 4 pi sin(theta) / lambda)",
          f"  column 2: I in {unit}",
          f"  scale: {scale}",
          "  column 3: sigma = " + ("; ".join(f"{p.config} {p.source}: {_error_text(p.meta, kind, merged=True)}" for p in parts)
                                    if len({_error_text(p.meta, kind) for p in parts}) > 1 else _error_text(parts[0].meta if parts else {}, kind, merged=True)),
          "  column 4: setting each point comes from: " + ", ".join(f"{c} = {n}" for n, c in sorted(codes.items(), key=lambda x: x[1])),
          "[3] CORRECTIONS, in the order applied (per setting; the same steps for each, values differ)"]
    for p in parts:
        name = f"{p.config} {p.source}"
        h.append(f"  -- {name} --")
        h += ["  " + x for x in _corrections(s, p.meta, kind, p.meta.get("units"),
                                              float(p.curve.q.max()) if getattr(p, "curve", None) is not None and p.curve.q.size else None)]
    h.append(f"  {len(_corrections(s, parts[0].meta, kind, None, None)) + 1 if parts else 1}. Merge: section 7")
    h += ["[4] SAMPLE AMOUNT", *_amount(s, kind, [(f"{p.config} {p.source}", p.meta.get("units") or {}) for p in parts])]
    h += ["[5] DETECTOR"]
    seen = set()
    for p in parts:
        k = (p.meta.get("raw") or {}).get("detector_number"), p.source
        if k in seen:
            continue
        seen.add(k)
        h += _detector(p.meta)
    h += ["[6] MEASUREMENT CONDITIONS"]
    for p in parts:
        h += _conditions(p.meta, f"{p.config} {p.source}")
    h += ["[7] MERGING",
          f"  rule: {info.get('overlap', '')}; each point from one setting (column 4); joins "
          + (f"typed by the operator at q {', '.join(f'{x:g}' for x in info.get('joins_given'))} nm^-1" if info.get("joins_given") else "automatic (valley before a peak)")]
    for u in info.get("used", []):
        j = jn.get(u["part"])
        h.append(f"  {u['part']}: q {u['q_from']:g} to {u['q_to']:g} nm^-1"
                 + (f"; level vs {j['from']} at q {j['q_join']:g}: x {j['scale']:.4f} ({j['how']})"
                    + (f", overlap {j['overlap'][0]:g}-{j['overlap'][1]:g} nm^-1" if j.get("overlap") else "") if j else "; reference level (x 1)"))
    sc = info.get("scaled") or {}
    h.append("  level factors applied: " + (", ".join(f"{k} x {v:g}" for k, v in sc.items()) if sc
                                             else "none (each setting at its own absolute level; mismatches are reported, not hidden)"))
    for o in info.get("overlaps", []):
        h.append(f"  overlap ratio {o['a']} / {o['b']} = {o['ratio']:.3f}")
    blanks = [p.meta.get("blank") or "" for p in parts] if after_background else []
    h += ["[8] BLANKS AND STANDARDS", *_standards(s, [(f"{p.config} {p.source}", p.meta) for p in parts], blanks),
          "===== END OF REPORT ====="]
    return h
