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
        raise ValueError("no scan index: check the data directory (step 1)")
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
    files_used = _files_used(exp, by, raws, dets, out_root, Path(project_root))
    rows = sorted(frames_rows.values(), key=lambda r: (r["scan"], r["index"] if r["index"] is not None else -1))
    return {"sample": sample, "role": role, "detectors": dets, "frames": rows, "swaxs": swaxs, "files_used": files_used,
            "excluded": excl, "preview": exclude is not None, "post_enabled": bool(opt.get("enabled")),
            "settings": {k: opt[k] for k in ("outlier_k", "outlier_min", "positions", "error")}}


def _abs(p) -> str:
    try:
        return str(Path(p).absolute())                     # as the user named it (links not followed)
    except OSError:
        return str(p)


def _entry(kind: str, what: str, files, note: str = "", warn: str = "", det: str = "") -> dict:
    files = [Path(f) for f in files if f]
    missing = [str(f) for f in files if not f.exists()]
    return {"type": kind, "det": det, "what": what, "files": [_abs(f) for f in files], "n": len(files),
            "note": note, "warn": warn or (f"{len(missing)} file(s) not found" if missing else "")}


def _files_used(exp, by: dict, raws: dict, dets: list, out_root: Path, project_root: Path) -> list[dict]:
    """Every file the reduction of this measurement read, with its full name, per type, and whether each
    partner is the one it should be (its own dark scan, an empty beam close in time)."""
    idx = exp.scan_index
    out = []
    scans = {}
    for det in DETS:
        for f, sc in by.get(det, []):
            scans[sc.name.stem] = sc
    csv = exp.metadata_format == "csv"
    for det in DETS:
        items = by.get(det, [])
        if not items:
            continue
        rf = [raws.get((det, f.name)) for f, _ in items]
        out.append(_entry("written", "per-frame .dat (Reduction)", [f for f, _ in items], det=det))
        out.append(_entry("frames", f"{len(items)} raw frame(s)", rf, det=det,
                          warn="" if all(rf) else f"{sum(1 for r in rf if r is None)} .dat without its raw frame"))
        if not csv:
            pdi = [Path(str(r) + ".pdi") for r in rf if r]
            note = ("WAXS .pdi without counters use the SAXS .pdi of the same frame" if det == "WAXS" else "")
            out.append(_entry("metadata", "counters per frame (.pdi next to each frame)", pdi, note, det=det))
    if csv:
        out.append(_entry("metadata", "scan CSV(s): one row per frame, row = frame index",
                          [p for sc in scans.values() for p in idx.files_of(sc)]))
    # the partners, as the reduction chose them (frame_corrections of the first frame of each scan)
    darks, empties = {}, {}
    for stem, sc in sorted(scans.items()):
        f, _ = next((x for x in by.get("SAXS", []) + by.get("WAXS", []) if x[1].name.stem == stem))
        det = "SAXS" if (f, sc) in by.get("SAXS", []) else "WAXS"
        c = exp.frame_corrections(raws.get((det, f.name)), det) if raws.get((det, f.name)) else None
        if not c:
            continue
        d = (c.get("diode_dark") or {}).get("from")
        if d and d != "offsets":
            darks.setdefault(d, []).append(sc)
        e = (c.get("empty_beam") or {}).get("scan")
        if e:
            empties.setdefault(e, []).append(sc)
        if not d or d == "offsets":
            out.append(_entry("dark", f"{stem}: no dark scan", [], warn="diode offsets of config.yml used (i0_offset, bstop_offset)"))
        if not e:
            out.append(_entry("empty beam", f"{stem}: no empty-beam scan", [],
                              warn="T is only the diode ratio: no self-absorption, no subtraction at scale 1"))
    for d, for_scans in sorted(darks.items()):
        ds = idx.by_stem(d)
        own = [s for s in for_scans if ds is not None and bl15_scans.strip_dark(ds.name.sample, idx.roles) == s.name.sample
               and ds.name.position_key == s.name.position_key]
        same = [s for s in for_scans if ds is not None and bl15_scans.strip_dark(ds.name.sample, idx.roles) == s.name.sample]
        how = ("own dark scan (same name + dark word, same position)" if len(own) == len(for_scans) else
               "same sample, another position" if len(same) == len(for_scans) else "nearest dark scan in time: not this sample's")
        dt = max(abs(ds.mtime - s.mtime) for s in for_scans) / 60 if ds else None
        out.append(_entry("dark", f"{d}  for {len(for_scans)} scan(s)", idx.files_of(ds) if ds else [],
                          f"{how}; up to {dt:.0f} min apart" if dt is not None else how,
                          warn="" if "own" in how or "same sample" in how else "check: not the sample's own dark scan"))
    for e, for_scans in sorted(empties.items()):
        es = idx.by_stem(e)
        dt = max(abs(es.mtime - s.mtime) for s in for_scans) / 60 if es else None
        out.append(_entry("empty beam", f"{e}  for {len(for_scans)} scan(s)", idx.files_of(es) if es else [],
                          f"nearest empty-beam scan in time; up to {dt:.0f} min apart" if dt is not None else "",
                          warn="check: more than 3 h from the sample" if dt and dt > 180 else ""))
    # geometry, masks, 2D corrections
    pd = Path(exp.poni_directory)
    for det in DETS:
        if not by.get(det):
            continue
        k = det.lower()
        poni = [pd / p for p in {(exp.poni_files or {}).get(k)} if p]
        for row in (exp.bl.get("geometry_by_date") or []):
            if row.get(k):
                poni.append(pd / row[k])
        out.append(_entry("geometry", ".poni (distance, beam centre, tilt, wavelength)", poni, det=det,
                          note="the .poni valid at the time of each frame" if len(poni) > 1 else ""))
        for kind, files in (("mask", exp.mask_files), ("2D dark", exp.dark_file_cfg), ("flat field", exp.flat_file_cfg)):
            name = (files or {}).get(k)
            if name:
                out.append(_entry(kind, f"{kind} file", [pd / name], det=det))
        if exp.bl.get("mask_negative", True):
            out.append(_entry("mask", "gap mask: pixels < 0 of every frame (no file)", [], det=det))
    # steps 7-9: background, sample table, written files
    opt = post.settings(exp.bl)
    if opt.get("units") in ("mass", "volume") and opt.get("sample_table"):
        from ..saxspoint import sample_table                           # noqa: PLC0415
        p = sample_table.resolve(project_root, opt["sample_table"])
        out.append(_entry("sample table", "composition, density, thickness per sample", [p] if p else [],
                          warn="" if p else f"{opt['sample_table']} not found"))
    excl = post.exclusions_path(project_root)
    if excl.exists() and next(iter(by.values()))[0][1].name.sample in post.load_exclusions(project_root):
        out.append(_entry("left out by hand", "frames left out in the Inspect tab", [excl]))
    for d in dets:
        bg = (d["files"].get("background") or {})
        if bg:
            out.append(_entry("background", f"{bg.get('name')} (combined)", [out_root / bg["file"]], det=d["det"]))
        for tag, f in d["files"].items():
            if tag != "background":
                out.append(_entry("written", tag, [out_root / f["file"]], det=d["det"]))
    order = ["frames", "metadata", "dark", "empty beam", "geometry", "mask", "2D dark", "flat field", "background",
             "sample table", "left out by hand", "written"]
    out.sort(key=lambda x: (order.index(x["type"]) if x["type"] in order else 99, x["det"]))
    return out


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
