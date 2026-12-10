"""Step 4 for BL 1-5: the q check on a measured standard (AgBeh, LaB6, Si).

The reduced frames of a standard's scan are averaged and their ring positions compared with the
known rings (``saxspoint.calib_fit.q_check``). Off by more than the limit: the .poni distance or
the energy is wrong, and every q of the run is off by as much.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from ..saxspoint import calib_fit
from . import scans as bl15_scans

# words in a sample name -> the standard (any case)
STANDARD_WORDS = {"agbeh": "agbeh", "behenate": "agbeh", "lab6": "lab6", "si": "si", "silicon": "si",
                  "al2o3": "al2o3", "corundum": "al2o3"}
TO_NM = {"q_nm^-1": 1.0, "q_A^-1": 10.0}


def standard_of(sample: str) -> str | None:
    for w in re.split(r"[^0-9a-z]+", str(sample).lower()):
        if w in STANDARD_WORDS:
            return STANDARD_WORDS[w]
    return None


def find_rings(q: np.ndarray, I: np.ndarray, standard: str, window: float = 0.03, contrast: float = 1.3,
               limit_pct: float = 0.5) -> dict:
    """Each known ring looked for within +-``window`` (fraction of q) of where it should be: the
    highest point there, refined by a parabola, counted when it stands ``contrast`` x above the window
    edges. Local, so the direct beam and the beamstop edge (far stronger than any ring) do not hide
    the rings, as they do for a peak search over the whole curve."""
    ok = np.isfinite(I) & (I > 0)
    q, I = q[ok], I[ok]
    rows = []
    if q.size < 10:
        return {"standard": standard, "rings": rows, "max_error_pct": None, "limit_pct": limit_pct, "pass": None}
    for qe in calib_fit.ring_q(standard, q_max=float(q.max())):
        m = np.flatnonzero((q >= qe * (1 - window)) & (q <= qe * (1 + window)))
        if m.size < 7:
            continue
        j = m[np.argmax(I[m])]
        edge = np.median(np.r_[I[m[:3]], I[m[-3:]]])
        if j in (m[0], m[-1]) or not (I[j] > contrast * edge):
            continue
        y0, y1, y2 = np.log(I[j - 1]), np.log(I[j]), np.log(I[j + 1])
        den = y0 - 2 * y1 + y2
        qf = float(q[j] + (0.5 * (y0 - y2) / den * (q[j + 1] - q[j - 1]) / 2 if den else 0.0))
        rows.append({"q_expected": float(qe), "q_found": qf, "error_pct": float((qf - qe) / qe * 100)})
    worst = max((abs(r["error_pct"]) for r in rows), default=None)
    return {"standard": standard, "rings": rows, "max_error_pct": worst, "limit_pct": limit_pct,
            "pass": None if worst is None else worst <= limit_pct}


def _read(path: Path):
    a = np.loadtxt(path, comments="#", ndmin=2)
    q, I = a[:, 0], a[:, 1]
    I = np.where(I == 0, np.nan, I)                     # empty bins (beamstop, outside the detector)
    return q, I


def check_folder(reduction_dir: Path, sample_stems: list[str], standard: str, unit: str = "q_nm^-1",
                 limit_pct: float = 0.5) -> dict:
    """Average the reduced frames whose names hold one of ``sample_stems`` and check their rings."""
    files = sorted(f for f in Path(reduction_dir).glob("*.dat") if any(s in f.name for s in sample_stems))
    if not files:
        return {"standard": standard, "files": 0, "pass": None, "note": "no reduced frames of the standard yet"}
    curves = [_read(f) for f in files]
    n = min(len(c[0]) for c in curves)
    q = curves[0][0][:n]
    with np.errstate(all="ignore"), __import__("warnings").catch_warnings():
        __import__("warnings").simplefilter("ignore", RuntimeWarning)
        I = np.nanmean(np.vstack([c[1][:n] for c in curves]), axis=0)
    ok = np.isfinite(I)
    f = TO_NM.get(unit, 1.0)
    res = find_rings(q[ok] * f, I[ok], standard, limit_pct=limit_pct)
    res["files"] = len(files)
    if not res["rings"]:
        res["note"] = "no ring of the standard found in this q range"
    return res


def check_run(output_dir_1d: Path, index: bl15_scans.ScanIndex, unit: str = "q_nm^-1",
              limit_pct: float = 0.5) -> list[dict]:
    """The q check for every standard scan of the run, per detector."""
    out = []
    by_std: dict = {}
    for sc in index.scans():
        if sc.role == "dark":
            continue
        std = standard_of(sc.name.sample)
        if std:
            by_std.setdefault((sc.name.sample, std), []).append(sc.name.stem)
    for (sample, std), stems in sorted(by_std.items()):
        for det in ("SAXS", "WAXS"):
            r = check_folder(Path(output_dir_1d) / det / "Reduction", stems, std, unit, limit_pct)
            out.append({"sample": sample, "detector": det, **r})
    return out
