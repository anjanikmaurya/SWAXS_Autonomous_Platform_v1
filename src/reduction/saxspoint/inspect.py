"""The Inspect tab: everything about one reduced sample, to check that its reduction is right.

For one sample (and repeat index) and every configuration measured (distance x source):
what was used (distance, beam centre, I0, absorber, T as in the file and as used, the Blank's T,
masks, holder-shadow cut, frames, corrections, flags, seam and comparison results), the curve of
each configuration, the merged and the subtracted files, the Blank's curves, the 2D images the
pipeline wrote (detector and q-map), and on request the beam images of one configuration
(direct, transmitted, T per pixel) and its combined detector image with the mask.

Reads what the pipeline left (its state, the 1D files, the 2D images); only the beam images are
read from the raw .h5z again. Nothing is written.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

CONFIG_ORDER = {"SAXS": 0, "WAXS": 1, "ExtremeWAXS": 2}    # only for a part without a stored distance
_SRC = {"Cu": 0, "Mo": 1}


def _order(rec: dict):
    """Longest distance first, then Cu before other sources (configuration names vary between users)."""
    sdd = (rec.get("meta") or {}).get("sdd_stored_mm")
    return (0 if sdd else 1, -(float(sdd or 0)), CONFIG_ORDER.get(rec.get("config"), 9), _SRC.get(rec.get("source"), 2),
            rec.get("config", ""))


def _state(s) -> dict:
    from .pipeline import SaxspointPipeline                            # noqa: PLC0415
    return SaxspointPipeline(s, log=lambda *a, **k: None).state


def _thin(q, I, sg, n: int = 900):
    q, I, sg = (np.asarray(a, float) for a in (q, I, sg))
    if q.size > n:
        k = np.unique(np.round(np.linspace(0, q.size - 1, n)).astype(int))
        q, I, sg = q[k], I[k], sg[k]
    clean = lambda a: [None if not np.isfinite(v) else float(v) for v in a]   # noqa: E731
    return {"q": clean(q), "I": clean(I), "sigma": clean(sg)}


def _read(path: Path):
    a = np.loadtxt(path, comments="#", ndmin=2)
    return (a[:, 0], a[:, 1], a[:, 2] if a.shape[1] > 2 else np.zeros(len(a))) if a.size else None


def _header(path: Path) -> list[str]:
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.startswith("#"):
                break
            if "METADATA" in line:
                break
            out.append(line[1:].strip())
    return [x for x in out if x and not x.startswith("q_") and "q_nm^-1" not in x]


def index(s) -> list[dict]:
    """Every reduced sample and repeat index, with its configurations."""
    from .pipeline import SaxspointPipeline                            # noqa: PLC0415
    st = _state(s)
    pipe = SaxspointPipeline(s, log=lambda *a, **k: None)
    rows = []
    for sk, recs in st.get("parts", {}).items():
        sample, idx = json.loads(sk)
        cfgs = sorted(recs, key=lambda k: _order(recs[k]))
        rows.append({"sample": sample, "idx": idx, "configs": [f'{recs[k]["config"]} {recs[k]["source"]}' for k in cfgs],
                     "blank": pipe.is_blank(sample)})
    rows.sort(key=lambda r: (r["blank"], r["sample"].lower(), r["idx"]))
    return rows


def _summary(meta: dict) -> dict:
    g = meta.get("geometry") or {}
    mk = meta.get("mask") or {}
    tb = meta.get("t_blank") or {}
    fr = meta.get("frames") or [{}]
    used = [len(f.get("used") or []) for f in fr]
    rej = [len(f.get("rejected") or []) for f in fr]
    return {
        "distance_mm": (g.get("distance_m") or np.nan) * 1e3, "sdd_stored_mm": meta.get("sdd_stored_mm"),
        "calibration": g.get("calibration", ""), "centre_from": g.get("centre_from", ""),
        "centre_shift_px": g.get("centre_shift_px"), "tiles": meta.get("tiles"),
        "frames_used": int(np.median(used)) if used else None, "frames_rejected": int(sum(rej)),
        "count_time_s": meta.get("count_time_s"), "i0": meta.get("i0"), "transmittance_used": meta.get("transmittance"),
        "transmittance_file": tb.get("T_file", meta.get("transmittance")), "t_blank": tb.get("T_blank"),
        "t_blank_from": tb.get("blank", ""), "wavelength_nm": meta.get("wavelength_nm"),
        "shadow": mk.get("shadow"), "shadow_fraction": mk.get("shadow_fraction"),
        "two_theta_max_deg": mk.get("two_theta_max_deg"), "beamstop_radius_mm": mk.get("beamstop_radius_mm"),
        "arm": mk.get("arm"), "direct_beam_tiles": mk.get("direct_beam_masked_tiles"),
        "masked_fraction": mk.get("masked_fraction"), "corrections": meta.get("corrections", []),
        "error_model": meta.get("error_model"), "npt": meta.get("npt"), "flags": meta.get("flags", []),
        "compare": meta.get("compare_saxsanalysis"), "temperature_C": meta.get("temperature_C"),
    }


def _merged_files(out_root: Path, sample: str, idx: int, sub: str) -> list[Path]:
    """The merged files of one sample (configuration files sit in extra/, not here)."""
    import re                                                          # noqa: PLC0415
    pat = re.compile(rf"^{re.escape(sample)}_(?:[A-Za-z0-9]+_)?{idx:04d}_(?:SAXS|WAXS)(?:_sub)?\.dat$")
    found = []
    for det in ("SAXS", "WAXS"):
        d = out_root / det / sub
        if d.is_dir():
            found += [p for p in sorted(d.glob(f"{sample}_*.dat")) if pat.match(p.name)]
            ex = d / "extra" / f"{sample}_{idx:04d}_merged{'_sub' if sub == 'Subtracted' else ''}.dat"
            if ex.is_file():
                found.append(ex)
    return found


def sample_view(s, sample: str, idx: int, points: int = 900) -> dict:
    """What the Inspect tab shows for one sample and repeat index."""
    from .pipeline import SaxspointPipeline                            # noqa: PLC0415
    st = _state(s)
    recs = st.get("parts", {}).get(json.dumps([sample, int(idx)]), {})
    if not recs:
        raise ValueError(f"{sample} {idx:04d} has not been reduced yet (Run & monitor)")
    out_root = Path(s.out_root)
    pipe = SaxspointPipeline(s, log=lambda *a, **k: None)
    img_dir = Path(s.images_2d_folder)
    img_dir = img_dir if img_dir.is_absolute() else out_root / img_dir
    configs = []
    for key in sorted(recs, key=lambda k: _order(recs[k])):
        rec = recs[key]
        p = out_root / rec["path"]
        d = _read(p) if p.is_file() else None
        imgs = {}
        for kind in ("detector", "qmap", "cake"):
            hits = sorted(img_dir.glob(f"{sample}_{rec['config']}_{rec['source']}_{int(idx):04d}_{kind}.*"))
            hits = [h for h in hits if h.suffix.lower() in (".png", ".jpg", ".svg")]
            if hits:
                imgs[kind] = str(hits[0].relative_to(out_root)) if out_root in hits[0].parents else str(hits[0])
        configs.append({"key": key, "config": rec["config"], "source": rec["source"], "file": rec["path"],
                        "summary": _summary(rec.get("meta") or {}), "curve": _thin(*d, n=points) if d else None,
                        "images": imgs})
    merged, subtracted = [], []
    for lst, sub in ((merged, "Reduction"), (subtracted, "Subtracted")):
        for p in _merged_files(out_root, sample, int(idx), sub):
            d = _read(p)
            if d is None:
                continue
            hdr = _header(p)
            lst.append({"file": str(p.relative_to(out_root)), "curve": _thin(*d, n=points),
                        "used": next((h.split("used:", 1)[1].strip() for h in hdr if "used:" in h), ""),
                        "overlaps": next((h.split(":", 1)[1].strip() for h in hdr if h.startswith("Overlaps:")), ""),
                        "flags": next((h.split(":", 1)[1].strip() for h in hdr if h.startswith("Flags:")), ""),
                        "levels": next((h.split(":", 1)[1].strip() for h in hdr if h.startswith("Level at each join:")), ""),
                        "units": next((h.split(":", 1)[1].strip() for h in hdr if h.startswith("Units:")), "")})
    blank = []
    if s.normalise_to in ("mass", "volume") and not pipe.is_blank(sample):     # step 8, per configuration
        blanks, parts = pipe._blank_parts(exclude=sample), pipe._load_parts(sample, int(idx))
        for c in configs:
            part = next((x for x in parts if x.config == c["config"] and x.source == c["source"]), None)
            b = blanks.get((c["config"], c["source"]))
            c["summary"]["units"] = (pipe._scale(sample, part, b[0]) if part and b
                                     else {"units": "partial absolute", "note": "no Blank in this configuration"})
    if not pipe.is_blank(sample):
        for (cfg, src), (bp, name) in pipe._blank_parts(exclude=sample).items():
            blank.append({"config": cfg, "source": src, "name": name,
                          "curve": _thin(bp.curve.q, bp.curve.I, bp.curve.sigma, n=points)})
        blank.sort(key=lambda b: (CONFIG_ORDER.get(b["config"], 9), b["source"]))
    return {"sample": sample, "idx": int(idx), "blank_sample": pipe.is_blank(sample), "configs": configs,
            "merged": merged, "subtracted": subtracted, "blank": blank}


def beam_view(s, sample: str, idx: int, config: str, source: str) -> dict:
    """Beam images of one configuration (centre tile: the one with the beam on it), T read in
    every way, and its combined image with the mask and the beam centre used."""
    import dataclasses                                                  # noqa: PLC0415
    from .correct import build_masks, combine_frames                    # noqa: PLC0415
    from .geometry import CalibrationTable, CAL_FILE, tile_geometries, _beam_offset   # noqa: PLC0415
    from .pipeline import SaxspointPipeline                            # noqa: PLC0415
    from .preview import images, transmission_checks                    # noqa: PLC0415
    from .reader import read_measurement                                # noqa: PLC0415
    pipe = SaxspointPipeline(s, log=lambda *a, **k: None)
    ms, _ = pipe.measurements()
    cand = [m for m in ms if m.sample == sample and m.config == config and m.source == source]
    if not cand:
        raise ValueError(f"no {config} {source} measurement of {sample} in the data directory")
    m = next((x for x in cand if pipe._index(x) == int(idx)), cand[0])
    tiles = [read_measurement(f.path) for f in m.files]
    i = min(range(len(tiles)), key=lambda j: _beam_offset(tiles[j]))
    t = tiles[i]
    cal = pipe._calibration(CalibrationTable.load(s.poni_dir / CAL_FILE), m)
    geoms, ginfo = tile_geometries(tiles, cal, centre=s.integration.centre, box_mm=s.integration.centre_box_mm,
                                   manual_rc=s.integration.manual_centre_rc)
    masks, minfo = build_masks(tiles, geoms, pipe._masks_for(m))
    tc = transmission_checks(t)
    img = images(t, masks[i], geoms[i].beam_rc, tc)
    d, tr = t.direct_beam, t.transmitted_beam
    radii = {}
    if d is not None and tr is not None:
        r0, c0 = np.unravel_index(np.nanargmax(d), d.shape)
        R, C = np.indices(d.shape)
        rr = np.hypot(R - r0, C - c0)
        for r in (2, 5, 10, 20):
            sel = rr <= r
            radii[str(r)] = float(np.nansum(tr[sel]) / max(np.nansum(d[sel]), 1e-12))
    blank_T = pipe._t_blank_for(m, pipe._blank_transmissions(ms))
    comb = combine_frames(t, s.frames)
    return {"sample": sample, "config": config, "source": source, "tile": m.files[i].tile or "",
            "tiles": len(tiles), "file": m.files[i].path.name, "images": img,
            "T_file": float(t.transmittance), "T_images": tc.get("T_images"), "T_core_10_90": [tc.get("spot_min"), tc.get("spot_max")],
            "T_left_right": [tc.get("left"), tc.get("right")], "T_within_px": radii,
            "T_blank": blank_T[0] if blank_T else None, "T_blank_from": blank_T[1] if blank_T else "",
            "T_used": float(t.transmittance / blank_T[0]) if blank_T else float(t.transmittance),
            "i0": float(t.i0), "absorber": float(t.absorber_attenuation), "count_time_s": float(comb.count_time),
            "frames": int(t.frames.shape[0]), "frames_used": len(comb.used or []),
            "beam_rc": [float(x) for x in geoms[i].beam_rc], "file_beam_rc": [float(x) for x in t.beam_centre_px],
            "centre_from": ginfo.get("centre_from"), "distance_mm": float(geoms[i].distance_m * 1e3),
            "masked_fraction": float(masks[i].mean()), "mask": {k: v for k, v in minfo.items() if k != "masked_fraction"}}
