"""
docs/mockups/make_saxspoint_experiment_preview.py: inventory of a real SAXSdrive
experiment folder (read only) for the reduction mockup (v4).

Reads only names, the SAXSanalysis 1D exports, calibration XMLs, templates and
protocols (no image is opened), and writes docs/mockups/data/saxspoint_experiment.json:

* samples × configurations (SAXS / WAXS / Extreme WAXS, Cu / Mo), tiles per
  configuration, distance from the file names, and the role (sample, background,
  calibrant, test);
* every SAXSanalysis 1D export (q, I, sigma; downsampled) with its q range, and a
  flag when the range does not fit its configuration;
* the SAXSanalysis distance calibrations (stored -> calibrated per distance);
* the SAXSanalysis processing chain from the .sast templates;
* which protocol files exist and what they cover.

    python docs/mockups/make_saxspoint_experiment_preview.py <experiment folder> [<calibration folder>]
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

OUT = Path(__file__).with_name("data") / "saxspoint_experiment.json"
CONFIGS = [("SAXS_Cu", "SAXS", "Cu"), ("WAXS_Cu", "WAXS", "Cu"), ("XWAXS_Cu", "Extreme WAXS", "Cu"), ("XWAXS_Mo", "Extreme WAXS", "Mo")]
EXPECT_QMAX = {"SAXS_Cu": (2, 8), "WAXS_Cu": (8, 16), "XWAXS_Cu": (20, 45), "XWAXS_Mo": (40, 80)}


def config_of(name: str) -> str | None:
    n = name.lower()
    if "_mo" in n or "mosource" in n:
        return "XWAXS_Mo"
    if "extreme" in n or "ext_waxs" in n or "extremewaxs" in n:
        return "XWAXS_Cu"
    if "waxs" in n:
        return "WAXS_Cu"
    if "saxs" in n:
        return "SAXS_Cu"
    return None


def read_dat(p: Path, npts: int = 160):
    rows = []
    for line in p.read_text(errors="replace").splitlines():
        if line and (line[0].isdigit() or line[0] == "-"):
            try:
                v = [float(x) for x in line.split(",")[:3]]
                if v[0] > 0 and v[1] > 0:
                    rows.append(v)
            except ValueError:
                pass
    a = np.array(rows)
    if not len(a):
        return None
    idx = np.unique(np.round(np.geomspace(1, len(a), npts)).astype(int) - 1)
    b = a[idx]
    return {"n": int(len(a)), "qmin": float(a[:, 0].min()), "qmax": float(a[:, 0].max()),
            "q": b[:, 0].round(5).tolist(), "I": b[:, 1].round(6).tolist(), "s": b[:, 2].round(6).tolist() if a.shape[1] > 2 else None}


def calib_xml(p: Path):
    t = ET.parse(p).getroot(); out = {}
    for c in t.iter("InterpolationCurveParameters"):
        nm = c.findtext("TransformationName")
        pt = c.find("DataPoints/Point")
        if nm and pt is not None:
            out[nm] = (float(pt.findtext("X")), float(pt.findtext("Y")))
    if "distance" not in out:
        return None
    x, y = out["distance"]
    return {"file": p.name, "stored_mm": round(x * 1e3, 2), "calibrated_mm": round(y * 1e3, 2),
            "offset_mm": round((y - x) * 1e3, 2), "meridional_mrad": round(out.get("meridional_angle", (0, 0))[1] * 1e3, 3)}


def chain(p: Path):
    s = p.read_text(encoding="utf-8-sig", errors="replace"); tools = []
    for m in re.finditer(r"<Tool>\s*<Type>(.*?)</Type>\s*<Configuration>(.*?)</Configuration>", s, re.S):
        cfg = re.sub(r">[A-Za-z0-9+/=]{100,}<", "><", m.group(2))
        keys = {k: v.strip() for k, v in re.findall(r"<(MedianFrames|NumBinsX|NumBinsY|Average|AutoMerge|Recalculate|MinVal|MaxVal|"
                                                     r"TransformationType|ReductionMode|NumBinsName|AutoBinningName|Prefix|Postfix|ExportConversion)>([^<]*)<", cfg)}
        tools.append({"tool": m.group(1), "settings": keys})
    return {"file": p.name, "tools": tools}


def protocols(folder: Path):
    out = []
    for pf in sorted(folder.rglob("*.Protocol.xml")):
        try:
            t = ET.parse(pf).getroot(); S = t.find("Series")
            sdds = sorted({round(float(s.find("SampleDetectorDistance").findtext("Value")) * 1e3, 1) for s in S}) if S is not None else []
            out.append({"file": str(pf.relative_to(folder.parent)), "series": 0 if S is None else len(S),
                        "started": t.findtext("Started", "")[:16], "sdd_mm": sdds,
                        "autosampler": t.findtext("IsAutosamplerExperiment")})
        except Exception:                                    # noqa: BLE001
            continue
    return out


def main(argv: list[str]) -> None:
    exp = Path(argv[0]); extra = [Path(a) for a in argv[1:]]
    frames = exp / "frames"
    samples = []
    for sd in sorted(p for p in frames.iterdir() if p.is_dir()):
        m = re.match(r"(.+?)_([A-D][0-9])$", sd.name)
        name, pos = (m.group(1), m.group(2)) if m else (sd.name, "")
        role = ("background" if name.lower() == "blank" else "calibrant" if "lab6" in sd.name.lower()
                else "test" if name.lower() == "test" else "sample")
        cfg = {}
        for d in sorted(p for p in sd.iterdir() if p.is_dir()):
            k = config_of(d.name)
            files = sorted(d.glob("*.h5z"))
            sdd = re.search(r"SDD(\d+)mm", files[0].name) if files else None
            if k:
                cfg[k] = {"folder": d.name, "tiles": len(files), "sdd_mm": int(sdd.group(1)) if sdd else None}
        for f in sorted(sd.glob("*_1D_*.dat")):
            k = config_of(f.name)
            r = read_dat(f)
            if not (k and r):
                continue
            lo, hi = EXPECT_QMAX[k]
            r["file"] = f.name
            r["flag"] = None if lo <= r["qmax"] <= hi else f"q max {r['qmax']:.1f} nm⁻¹ does not fit {k} (expected {lo} to {hi}): check this export"
            cfg.setdefault(k, {"folder": None, "tiles": 0, "sdd_mm": None})["ref"] = r
        loose = sorted(sd.glob("*.h5z"))
        samples.append({"id": sd.name, "name": name, "pos": pos, "role": role, "configs": cfg,
                        "loose_files": [f.name for f in loose]})
    cal = [c for c in (calib_xml(p) for p in sorted(exp.glob("*Calibration*.xml"))) if c]
    temps = [chain(p) for p in sorted(frames.glob("*.sast"))]
    agbeh = []
    for folder in [exp.parent, *extra]:
        for p in sorted(folder.glob("AgBeh*.h5z")):
            s = re.search(r"SDD(\d+)mm", p.name)
            agbeh.append({"file": p.name, "sdd_mm": int(s.group(1)) if s else None})
    res = {"experiment": exp.name, "path": str(exp), "configs": [{"key": k, "label": f"{a} · {b}"} for k, a, b in CONFIGS],
           "samples": samples, "calibrations": cal, "templates": temps, "agbeh": agbeh,
           "protocols": protocols(exp.parent), "averaged_files": len(list((exp / "Processed Arturas Averaged").glob("*.h5z")))}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(res), encoding="utf-8")
    n = sum(len(s["configs"]) for s in samples)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} kB): {len(samples)} sample folders, {n} configurations, "
          f"{len(cal)} calibrations, {len(temps)} templates, {len(agbeh)} AgBeh files")


if __name__ == "__main__":
    main(sys.argv[1:])
