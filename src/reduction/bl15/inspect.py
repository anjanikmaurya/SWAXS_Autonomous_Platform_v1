"""The BL 1-5 Inspect tab: everything about one measurement (sample name), to check its reduction.

As the SAXSpoint 700 Inspect tab, for every detector (SAXS, WAXS): what was used (geometry, energy,
diode darks and the empty beam, transmission, masks, corrections, points, units, flags), every frame
with its diodes and how far it sits from the others (the BL 1-5 counterpart of the panorama tiles:
frames can be left out by hand), the frame curves, the combined curve (computed here, as steps 7-9
would), the Combined / Subtracted / SWAXS files when written, and the 2D images. Reads what the
reduction wrote and the scan CSVs; writes nothing except the exclusions (``post.save_exclusions``).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import post
from . import scans as bl15_scans

DETS = ("SAXS", "WAXS")


def _thin(q, I, sg, n: int = 700):
    q, I, sg = (np.asarray(a, float) for a in (q, I, sg))
    if q.size > n:
        k = np.unique(np.round(np.linspace(0, q.size - 1, n)).astype(int))
        q, I, sg = q[k], I[k], sg[k]
    clean = lambda a: [None if not np.isfinite(v) else float(v) for v in a]   # noqa: E731
    return {"q": clean(q), "I": clean(I), "sigma": clean(sg)}


def _f(v):
    try:
        v = float(v)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _groups(exp) -> dict:
    """{sample: {det: [(dat file, scan)]}} from the reduced frames."""
    out: dict = {}
    idx = exp.scan_index
    for det in DETS:
        folder = Path(exp.output_dir_1d) / det / "Reduction"
        for f in (sorted(folder.glob("*.dat")) if folder.is_dir() else []):
            sc = idx.scan_of(post.frame_stem(f, det))
            if sc is None or sc.role == "dark":
                continue
            out.setdefault(sc.name.sample, {}).setdefault(det, []).append((f, sc))
    return out


def index(exp) -> list[dict]:
    """Every measurement with reduced frames: name, role, frames per detector, positions."""
    if exp.scan_index is None:
        raise ValueError("the Inspect tab reads the scan CSVs (step 1, metadata: scan CSV)")
    rows = []
    for sample, by in _groups(exp).items():
        role = next(iter(by.values()))[0][1].role
        pos = {sc.name.position_key for items in by.values() for _, sc in items}
        rows.append({"sample": sample, "role": role, "frames": {d: len(v) for d, v in by.items()}, "positions": len(pos)})
    order = {"sample": 0, "background": 1, "empty": 2, "absolute": 3, "q_standard": 4, "skip": 5}
    rows.sort(key=lambda r: (order.get(r["role"], 9), r["sample"].lower()))
    return rows


def _poni_info(exp, det: str) -> dict:
    ai = getattr(exp, f"ai_{det.lower()}", None)
    if ai is None:
        return {}
    f2 = ai.getFit2D()
    return {"poni": (exp.poni_files or {}).get(det.lower()), "distance_mm": float(ai.dist) * 1e3,
            "wavelength_nm": float(ai.wavelength) * 1e9, "energy_keV": 1.239842 / (float(ai.wavelength) * 1e9),
            "pixel_um": float(ai.detector.pixel1) * 1e6, "beam_centre_px": [f2.get("centerX"), f2.get("centerY")],
            "tilt_deg": f2.get("tilt"), "solid_angle_sr": float(ai.detector.pixel1 * ai.detector.pixel2 / ai.dist ** 2)}


def _corrections_used(exp, det: str) -> list[str]:
    bl = exp.bl or {}
    out = []
    if exp.correct_solid_angle:
        out.append("solid angle" + (" (per sr)" if bl.get("solid_angle_absolute", True) else " (relative)"))
    if exp.polarization_factor is not None:
        out.append(f"polarisation p = {exp.polarization_factor}")
    if bl.get("sensor_efficiency", True):
        out.append(f"sensor efficiency ({(bl.get('sensor_um') or {}).get(det.lower(), 450):g} µm Si)")
    if bl.get("self_absorption", True):
        out.append("self-absorption (" + ("capillary" if bl.get("self_absorption_geometry") == "cap" else "flat") + ", with a true T)")
    air = float((bl.get("air_path_mm") or {}).get(det.lower()) or 0)
    if air:
        out.append(f"air path {air:g} mm")
    if bl.get("mask_negative", True):
        out.append("gap mask (pixels < 0)")
    if float(bl.get("hot_pixel_factor") or 0) > 0:
        out.append(f"hot pixels > {bl['hot_pixel_factor']:g} x the neighbours")
    if getattr(exp, f"{det.lower()}_flat", None) is not None:
        out.append("flat-field file")
    if getattr(exp, f"{det.lower()}_dark", None) is not None:
        out.append("2D dark file")
    return out


def _rate(exp, raw: Path, det: str, c: dict):
    """The highest counts per second in an unmasked pixel of one frame."""
    from .. import read_raw_file                                       # noqa: PLC0415
    try:
        img = read_raw_file.read_detector_image(raw, exp.detector_shapes[det.lower()])
        mk = getattr(exp, f"{det.lower()}_mask")
        good = img[~np.asarray(mk, bool)] if mk is not None and np.shape(mk) == img.shape else img
        t = _f(c.get("count_time_s"))
        return _f(float(good.max()) / t) if t and good.size else None
    except Exception:                                                  # noqa: BLE001
        return None


def _read(path: Path):
    try:
        return post.read_dat(path)
    except (OSError, ValueError):
        return None


def _footer(path: Path) -> dict:
    out = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("# ") and ": " in line:
                k, v = line[2:].split(": ", 1)
                out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def sample_view(exp, project_root: Path, sample: str, points: int = 700, frame_curves: int = 40,
                exclude: list | None = None) -> dict:
    """What the Inspect tab shows for one measurement. ``exclude``: a preview without these frames
    (instead of the saved exclusions); nothing is saved."""
    by = _groups(exp).get(sample)
    if not by:
        raise ValueError(f"{sample}: no reduced frames yet (Run & monitor)")
    opt = post.settings(exp.bl)
    excl = post.load_exclusions(Path(project_root)).get(sample) or {}
    out_set = set(excl.get("frames") or []) if exclude is None else set(exclude)
    raws = post._raw_files(exp)
    out_root = Path(exp.output_dir_1d)
    dets = []
    frames_rows: dict = {}
    for det in DETS:
        items = sorted(by.get(det, []), key=lambda x: (x[1].name.stem, x[0].name))
        if not items:
            continue
        m = post.Measurement(sample, det)
        frames = []
        for f, sc in items:
            st = post.frame_stem(f, det)
            raw = raws.get((det, f.name))
            c = exp.frame_corrections(raw, det) if raw is not None else None
            d = _read(f)
            row = frames_rows.setdefault(st, {"frame": st, "scan": sc.name.stem, "position": sc.name.position_key,
                                              "index": bl15_scans.parse_frame(st + ".dat", "", ".dat").index, "excluded": st in out_set})
            if c and det == "SAXS" or (c and "T" not in row):
                t = _f(c.get("count_time_s"))
                row.update({"count_time_s": t, "i0_per_s": _f(c["i0_corrected"] / t) if t else None,
                            "bstop_per_s": _f(c["bstop_corrected"] / t) if t else None,
                            "T": _f(c.get("transmission")), "T_true": bool(c.get("transmission_is_true")),
                            "flags": list(c.get("flags") or []), "dark": (c.get("diode_dark") or {}).get("from"),
                            "empty": (c.get("empty_beam") or {}).get("scan")})
            if raw is not None and row.get("index") in (0, None) and c:     # count rate: the first frame of each scan
                row.setdefault("rate", {})[det] = _rate(exp, raw, det, c)
            if d is None:
                continue
            frames.append((st, f, d, c, sc))
            if st not in out_set:
                m.frames.append(post.Frame(f, d[0], d[1], d[2], _f((c or {}).get("transmission")) if (c or {}).get("transmission_is_true") else None,
                                           sc.name.position_key))
        # step 7 preview: the same combination as post.run, with the same settings and exclusions
        levels = {}
        if m.frames:
            post.combine(m, float(opt["outlier_k"]), float(opt["outlier_min"]), bool(opt["positions"]), str(opt.get("error", "poisson")))
            med = np.nanmedian(np.vstack([post._on_grid(m.q, fr.q, fr.I, fr.s)[0] for fr in m.frames]), axis=0)
            for fr in m.frames:
                Ig = post._on_grid(m.q, fr.q, fr.I, fr.s)[0]
                with np.errstate(all="ignore"):
                    levels[post.frame_stem(fr.path, det)] = _f(np.nanmedian(Ig / med))
        left = {post.frame_stem(Path(n), det): why for n, why in m.left_out}
        for st, *_ in frames:
            r = frames_rows[st]
            r.setdefault("level", {})[det] = levels.get(st)
            r.setdefault("auto_out", {})[det] = left.get(st, "")
        # frames without a .dat: left out in step 3 (no beam) or failed
        stems = {sc.name.stem for _, sc in items}
        missing = []
        for (dd, name), raw in raws.items():
            if dd != det:
                continue
            sc = exp.scan_index.scan_of(bl15_scans.parse_frame(raw, "", exp.data_format).stem)
            if sc is None or sc.name.stem not in stems:
                continue
            if not (out_root / det / "Reduction" / name).is_file():
                exp.frame_corrections(raw, det)
                missing.append({"frame": raw.name, "why": getattr(exp, "last_frame_error", "") or "not reduced yet"})
        curves = [{"name": st, "curve": _thin(*d, n=points), "excluded": st in out_set}
                  for st, f, d, c, sc in frames[:frame_curves]]
        files = {}
        for tag, p in (("combined", out_root / det / "Combined" / f"{sample}_{det}.dat"),
                       ("subtracted", out_root / det / "Subtracted" / f"{sample}_{det}_sub.dat")):
            if p.is_file():
                d = _read(p)
                if d is not None:
                    files[tag] = {"file": str(p.relative_to(out_root)), "curve": _thin(*d, n=points), "footer": _footer(p)}
        bg = (files.get("subtracted") or {}).get("footer", {}).get("background")
        if bg:
            p = out_root / det / "Combined" / f"{bg}_{det}.dat"
            d = _read(p) if p.is_file() else None
            if d is not None:
                files["background"] = {"file": str(p.relative_to(out_root)), "curve": _thin(*d, n=points), "name": bg}
        images = []
        img_dir = out_root / det / "Reduction" / "2D"
        for st, f, *_ in frames:
            for kind in ("detector", "qmap", "cake"):
                for ext in (".png", ".jpg", ".svg"):
                    p = img_dir / f"{f.stem}_{kind}{ext}"
                    if p.is_file():
                        images.append({"frame": st, "kind": kind, "rel": str(p.relative_to(out_root))})
                        break
        cs = [c for *_, c, _ in frames if c]
        Ts = [_f(c.get("transmission")) for c in cs if c.get("transmission_is_true")]
        units = exp.units_label()
        summary = {
            **_poni_info(exp, det),
            "mask_file": (exp.mask_files or {}).get(det.lower()),
            "gap_mask": bool(exp.bl.get("mask_negative", True)),
            "npt": len(frames[0][2][0]) if frames else None, "npt_mode": exp.bl.get("npt_mode", "fixed"),
            "unit": exp.unit, "units": units, "normalisation": "+".join(exp.normalization) or "none",
            "corrections": _corrections_used(exp, det), "error_model": exp.error_model,
            "frames": len(frames), "frames_excluded": sum(1 for st, *_ in frames if st in out_set),
            "frames_auto_out": sorted(left.items()), "frames_missing": missing,
            "positions": m.positions, "positions_left_out": m.positions_left_out,
            "T_mean": _f(np.mean(Ts)) if Ts else None, "T_sd": _f(np.std(Ts)) if len(Ts) > 1 else None,
            "dark_from": sorted({(c.get("diode_dark") or {}).get("from") for c in cs} - {None}),
            "empty_from": sorted({(c.get("empty_beam") or {}).get("scan") for c in cs} - {None}),
            "max_count_rate": max([r.get("rate", {}).get(det) or 0 for r in frames_rows.values()], default=None) or None,
            "count_rate_limit": _f(exp.bl.get("count_rate_limit")),
            "flags": sorted({fl for c in cs for fl in (c.get("flags") or [])}),
        }
        dets.append({"det": det, "summary": summary, "frames": curves,
                     "combined_preview": _thin(m.q, m.I, m.s, n=points) if m.I is not None and len(m.I) else None,
                     "files": files, "images": images})
    swaxs = {}
    for tag, p in (("swaxs", out_root / "SAXS" / "Combined" / f"{sample}_SWAXS.dat"),
                   ("swaxs_sub", out_root / "SAXS" / "Subtracted" / f"{sample}_SWAXS_sub.dat")):
        if p.is_file():
            d = _read(p)
            if d is not None:
                swaxs[tag] = {"file": str(p.relative_to(out_root)), "curve": _thin(*d, n=points), "footer": _footer(p)}
    role = next(iter(by.values()))[0][1].role
    rows = sorted(frames_rows.values(), key=lambda r: (r["scan"], r["index"] if r["index"] is not None else -1))
    return {"sample": sample, "role": role, "detectors": dets, "frames": rows, "swaxs": swaxs,
            "excluded": excl, "preview": exclude is not None, "post_enabled": bool(opt.get("enabled")),
            "settings": {k: opt[k] for k in ("outlier_k", "outlier_min", "positions", "error")}}


def set_exclusions(project_root: Path, sample: str, frames: list[str], reason: str = "") -> dict:
    """Leave frames of one measurement out of steps 7-9 (both detectors); an empty list removes the exception."""
    d = post.load_exclusions(Path(project_root))
    frames = sorted({str(f) for f in frames if str(f)})
    if frames:
        d[sample] = {"frames": frames, "reason": str(reason or "")[:200]}
    else:
        d.pop(sample, None)
    post.save_exclusions(Path(project_root), d)
    return d
