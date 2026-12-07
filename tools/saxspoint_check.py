"""
tools/saxspoint_check.py: reduce a SAXSpoint 700 experiment folder and check the result
against what is known. Read only on the data folder; writes into a project folder.

    python tools/saxspoint_check.py <experiment folder> <project folder> [--sample FAU_C1]

The experiment folder is the SAXSdrive one (with frames/ and the SAXSanalysis
LaB6_*_Calibration_*.xml files). Without <project>/poni/saxspoint_calibration.json the
distances come from those XMLs as offsets (what SAXSanalysis itself did); 1598 mm and Mo use
the 478 mm / 59 mm Cu offsets and say so (no AgBeh at 1598 mm and no Mo LaB6 yet).

Checks printed:
  1. every measurement found, reduced or refused, and why;
  2. SAXS vs WAXS of the sample in relative units (should be ~1: absolute solid angle);
  3. ours (1598 mm, counts) vs the SAXSanalysis WAXS export (478 mm): flat ratio of
     (L_WAXS / L_SAXS)^2 ~ 0.093 if shape and q agree (the SAXSanalysis SAXS export is not used:
     it differs in shape from their own WAXS export and misses the (111) peak);
  4. the FAU (111) Bragg peak position in every configuration.
"""
from __future__ import annotations

import argparse
import glob
import sys
import warnings
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

from src.reduction.saxspoint import read_measurement                                    # noqa: E402
from src.reduction.saxspoint.geometry import (CAL_FILE, Calibration, CalibrationTable,     # noqa: E402
                                              calibration_from_saxsanalysis_xml)
from src.reduction.saxspoint.integrate import IntegrationOptions, reduce_measurement     # noqa: E402
from src.reduction.saxspoint.pipeline import PipelineSettings, SaxspointPipeline         # noqa: E402


def default_calibrations(exp: Path) -> CalibrationTable:
    t = CalibrationTable()
    w = exp / "LaB6_4x5_Stage_Calibration_WAXS.xml"
    x = exp / "LaB6_4x5_Stage_Calibration_Extreme_WAXS.xml"
    if w.is_file():
        c = calibration_from_saxsanalysis_xml(w, 478, "Cu")
        t.add(c)
        t.add(Calibration(1598, "Cu", offset_m=c.offset_m, origin=f"{c.origin}, applied at 1598 mm (no AgBeh there yet)"))
    if x.is_file():
        c = calibration_from_saxsanalysis_xml(x, 59, "Cu")
        t.add(c)
        t.add(Calibration(59, "Mo", offset_m=c.offset_m, origin=f"{c.origin}, used for Mo (no Mo LaB6 yet)"))
    return t


def peak_111(q, I, lo=4.2, hi=4.8):
    s = (q > lo) & (q < hi)
    if s.sum() < 3:
        return None
    return float(q[s][np.argmax(I[s] - np.interp(q[s], [q[s][0], q[s][-1]], [I[s][0], I[s][-1]]))])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("experiment")
    ap.add_argument("project")
    ap.add_argument("--sample", default="FAU_C1")
    a = ap.parse_args(argv)
    exp, proj = Path(a.experiment), Path(a.project)
    cal_path = proj / "poni" / CAL_FILE
    if not cal_path.is_file():
        cal_path.parent.mkdir(parents=True, exist_ok=True)
        t = default_calibrations(exp)
        t.save(cal_path)
        print(f"calibrations written to {cal_path}:")
        for c in t.entries.values():
            print(f"   {c.sdd_mm:5d} mm {c.source}: offset {c.offset_m * 1e3:.2f} mm  ({c.origin})")
    p = SaxspointPipeline(PipelineSettings(data_directory=str(exp / "frames"), project_root=str(proj)),
                          log=lambda m, lvl="info": print("  ", m))
    s = p.run_once()
    print(f"\n1. reduced {len(s['reduced'])}, refused {len(s['refused'])}, waiting {len(s['waiting'])}, "
          f"files written {len(s['written'])}, skipped {s['skipped']}")
    for r in s["refused"]:
        print("   refused:", r)

    out = proj / "1D"
    S = out / "SAXS" / "Reduction" / "extra" / f"{a.sample}_SAXS_Cu_0001_SAXS.dat"
    W = out / "WAXS" / "Reduction" / "extra" / f"{a.sample}_WAXS_Cu_0001_WAXS.dat"
    if S.is_file() and W.is_file():
        s_, w_ = np.loadtxt(S, ndmin=2), np.loadtxt(W, ndmin=2)
        q = np.linspace(0.6, 4.0, 12)
        r = np.interp(q, s_[:, 0], s_[:, 1]) / np.interp(q, w_[:, 0], w_[:, 1])
        print(f"2. {a.sample} SAXS / WAXS (relative units), q 0.6-4: median {np.median(r):.3f}, "
              f"spread {np.std(r) / np.median(r) * 100:.1f} %")

    ex = glob.glob(str(exp / "frames" / "*" / f"{a.sample.split('_')[0]}_WAXS_1D_*merge_1D.dat"))
    tiles = sorted((exp / "frames").glob(f"*/{a.sample}_*_SAXS_CuSource/*.h5z"))
    if ex and tiles:
        ref = np.loadtxt(ex[0], delimiter=",", comments="#")
        cal = CalibrationTable.load(proj / "poni" / CAL_FILE).get(1598, "Cu")
        c = reduce_measurement([read_measurement(f) for f in tiles], cal, opts=IntegrationOptions(mode="counts"))
        q = np.linspace(0.3, 4.4, 16)
        r = np.interp(q, c.q, c.I) / np.interp(q, ref[:, 0], ref[:, 1])
        print(f"3. ours (1598 mm, counts) / SAXSanalysis WAXS export: median {np.median(r):.4f} "
              f"(expected ~{(0.4901 / c.meta['geometry']['distance_m']) ** 2:.4f}), spread {np.std(r) / np.median(r) * 100:.1f} %")
        pk = peak_111(ref[:, 0], ref[:, 1])
        print(f"   (111) peak: SAXSanalysis WAXS {pk:.3f} nm-1" if pk else "")
    for f in sorted((out / "WAXS" / "Reduction" / "extra").glob(f"{a.sample}_*.dat")) + \
            sorted((out / "SAXS" / "Reduction" / "extra").glob(f"{a.sample}_*.dat")):
        d = np.loadtxt(f, ndmin=2)
        pk = peak_111(d[:, 0], d[:, 1])
        print(f"4. (111) peak in {f.name}: {pk:.3f} nm-1" if pk else f"4. {f.name}: (111) not in range")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
