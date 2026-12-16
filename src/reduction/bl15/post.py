"""Steps 7-9 for BL 1-5: one curve per measurement, background, absolute scale, SAXS + WAXS.

Optional (config.yml ``bl15: post: enabled``, default off): the per-frame files in
``1D/<det>/Reduction/`` stay exactly as they are, so the Average and Background apps and the
reactor loop keep working on them. This writes, per measurement (one sample name: every position,
scan and frame of it):

* ``1D/<det>/Combined/<sample>_<det>.dat``        frames and positions combined (step 7)
* ``1D/<det>/Subtracted/<sample>_<det>_sub.dat``  minus its background, when one is chosen here (step 8)
* ``1D/SAXS/Combined/<sample>_SWAXS.dat``          SAXS and WAXS as one curve, when asked (step 9)
* ``1D/bl15_report.csv``                           what was used and left out, per measurement

Step 7. Frames of one position are compared with their median curve: a frame whose level (median
ratio to the median curve) or shape (rms of the normalised residual) is more than ``k`` x the MAD
away from the others is left out (a bubble, a moved sample, a beam dump not caught by the diodes).
At least 3 % off in level (and, for the shape, an rms twice the counting noise), so frames
that agree within their noise never reject one another. The same test then for
the positions (their mean curves), and the kept positions are averaged. Errors: sqrt(sum sigma^2) / n.

Step 8. The background (a holder, the solvent, the empty beam) is subtracted at scale 1: every frame
is already divided by its own bstop (proportional to I0 x T), so the sample and its background are on
one scale (counts per transmitted photon), and nothing is fitted. The sample's own transmission is
T / T_background. Absolute units: per areal mass (Beer-Lambert with the composition) or per thickness
(given, or from the density), each times K when one is typed (glassy carbon or water measured on the
same scale; ``saxspoint.absolute.scale_for``). Without K the values are relative per mass or thickness: the
diodes are not photon counters, so (unlike the SAXSpoint 700) a standard is needed for absolute units.

Step 9. Separate files per detector (default), or one curve: ``saxspoint.merge.combine`` (longest
distance first, each detector to its reliable end, joins logged; no rescaling: an overlap ratio far
from 1 is reported). On the usual BL 1-5 layout the detectors do not overlap (SAXS to about
2.5 nm^-1, WAXS from about 12 nm^-1), so the curve has a gap between them.

A measurement is redone only when one of its files or a setting changed (fingerprint in
``.swaxs_state/bl15_post.json``), and only once it is complete: every frame of its scans reduced
(or left out), or nothing new for ``wait_min`` minutes.
"""
from __future__ import annotations

import csv
import hashlib
import json
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from . import scans as bl15_scans
from .report import post_lines

DEFAULTS = {
    "enabled": False,
    "outlier_k": 5.0,              # step 7: frames and positions further than k x MAD
    "outlier_min": 0.03,           #   and at least 3 % off in level (diode noise and beam drift stay in)
    "positions": True,             # combine the positions (else one file per position)
    "wait_min": 30.0,              # complete after this long without a new frame
    "background": "app",           # step 8: app (the Background app) / empty / role / table
    "background_table": {},        #   sample pattern -> background sample name
    "units": "relative",           # relative / mass / volume
    "absolute_factor": None,       # K (typed); None: relative per mass or thickness
    "sample_table": "",            # CSV / Excel with composition, density, thickness_mm
    "composition": "", "density_g_cm3": None, "thickness_mm": None,
    "error": "poisson",            # poisson / max (the larger of Poisson and the frame spread, 5 or more frames)
    "merge": "separate",           # separate / one
    "reliable_rel": 0.15, "end_trim": 0.03,
    "join_q": None,                # step 9: the SAXS -> WAXS join (in the output unit); None = automatic
    "levels": "absolute",          # step 9, SAXS vs WAXS level: absolute (keep, factor 1: both are per steradian) / match
    "match_by": "fit",             #   match: fit (least squares over the overlap) / join (ratio round the join)
    "fit_background": False,       #   fit: also a flat background of WAXS
    "fit_width": 0.20,             #   fit: within ± this fraction of q round the join; 0 = the whole overlap
    "level_limit": 0.10,           # warn when SAXS and WAXS differ by more than this in the overlap
    "min_overlap": 1.0,            # warn when they share less q than this (nm^-1)
}


def settings(bl: dict) -> dict:
    return {**DEFAULTS, **((bl or {}).get("post") or {})}


@dataclass
class Frame:
    path: Path
    q: np.ndarray
    I: np.ndarray
    s: np.ndarray
    T: float | None = None
    pos: str = ""


@dataclass
class Measurement:
    sample: str
    det: str
    frames: list = field(default_factory=list)
    left_out: list = field(default_factory=list)      # (file, why)
    q: np.ndarray | None = None
    I: np.ndarray | None = None
    s: np.ndarray | None = None
    T: float | None = None
    T_var: float = 0.0
    positions: int = 0
    positions_left_out: list = field(default_factory=list)
    role: str = "sample"
    mtime: float = 0.0
    changed: bool = True
    fp: str = ""
    fp_all: str = ""
    items: list = field(default_factory=list)
    bg: "Measurement | None" = None
    sub: tuple | None = None                          # (I, sigma, units) after step 8


# ── reading ──────────────────────────────────────────────────────────────────

def read_dat(path: Path):
    a = np.loadtxt(path, comments="#", ndmin=2)
    q, I = a[:, 0], a[:, 1]
    s = a[:, 2] if a.shape[1] > 2 else np.sqrt(np.abs(I))
    bad = (I == 0) | ~np.isfinite(I)                 # pyFAI writes 0 in empty bins (beamstop, gaps)
    return q, np.where(bad, np.nan, I), np.where(bad, np.nan, s)


def _on_grid(q0, q, I, s):
    if len(q) == len(q0) and np.allclose(q, q0, rtol=1e-6, atol=0):
        return I, s
    return np.interp(q0, q, I, left=np.nan, right=np.nan), np.interp(q0, q, s, left=np.nan, right=np.nan)


# ── step 7: outliers and combining ───────────────────────────────────────────

def _mad_out(x: np.ndarray, k: float, floor: float) -> np.ndarray:
    """True where x is further than max(k x 1.4826 MAD, floor) from the median."""
    x = np.asarray(x, float)
    ok = np.isfinite(x)
    out = ~ok
    if ok.sum() < 3:
        return out
    med = np.median(x[ok])
    mad = 1.4826 * np.median(np.abs(x[ok] - med))
    return out | (np.abs(x - med) > max(k * mad, floor))


def outliers(I: np.ndarray, s: np.ndarray, k: float, floor: float) -> tuple[np.ndarray, list[str]]:
    """Rows of I (frames or positions) to leave out, with why: level or shape against the median curve."""
    n = I.shape[0]
    if n < 3:
        return np.zeros(n, bool), [""] * n
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(I, axis=0)
        level = np.nanmedian(I / med, axis=1)
        resid = (I / level[:, None] - med) / s
        shape = np.sqrt(np.nanmean(resid ** 2, axis=1))
    lv = _mad_out(level, k, floor)
    # shape: also clearly beyond the noise (rms of the normalised residual 1 for counting noise alone)
    sh = _mad_out(shape, k, 0.0) & (shape > max(1.5 * np.nanmedian(shape), 2.0)) & ~lv
    why = [f"level x {level[i]:.3f}" if lv[i] else (f"shape (rms {shape[i]:.2f})" if sh[i] else "")
           for i in range(n)]
    return lv | sh, why


def mean_curve(I: np.ndarray, s: np.ndarray):
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        n = np.sum(np.isfinite(I), axis=0)
        Im = np.nanmean(I, axis=0)
        sm = np.sqrt(np.nansum(np.where(np.isfinite(I), s ** 2, 0.0), axis=0)) / np.where(n > 0, n, np.nan)
    return Im, sm


def combine(m: Measurement, k: float, floor: float, by_position: bool = True, error: str = "poisson") -> Measurement:
    q0 = m.frames[0].q
    groups: dict = {}
    for f in m.frames:
        groups.setdefault(f.pos if by_position else "", []).append(f)
    pos_I, pos_s, pos_T, pos_names = [], [], [], []
    for pos, fs in sorted(groups.items()):
        I = np.vstack([_on_grid(q0, f.q, f.I, f.s)[0] for f in fs])
        s = np.vstack([_on_grid(q0, f.q, f.I, f.s)[1] for f in fs])
        bad, why = outliers(I, s, k, floor)
        if bad.all():
            bad[:] = False
        for f, b, w in zip(fs, bad, why):
            if b:
                m.left_out.append((f.path.name, w))
        Im, sm = mean_curve(I[~bad], s[~bad])
        if error == "max" and (~bad).sum() >= 5:
            # the larger of the counting error and the spread of the frames (standard error of the mean):
            # a drift or a moving sample within a position shows up in the error bars
            with np.errstate(all="ignore"), warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                spread = np.nanstd(I[~bad], axis=0, ddof=1) / np.sqrt(np.sum(np.isfinite(I[~bad]), axis=0))
            sm = np.fmax(sm, spread)
        pos_I.append(Im); pos_s.append(sm); pos_names.append(pos)
        Ts = [f.T for f, b in zip(fs, bad) if not b and f.T is not None]
        pos_T.append(float(np.mean(Ts)) if Ts else np.nan)
    PI, PS = np.vstack(pos_I), np.vstack(pos_s)
    bad, why = outliers(PI, PS, k, floor) if len(pos_I) >= 3 else (np.zeros(len(pos_I), bool), [""] * len(pos_I))
    if bad.all():
        bad[:] = False
    m.positions_left_out = [f"{p or 'one position'}: {w}" for p, b, w in zip(pos_names, bad, why) if b]
    m.q = q0
    m.I, m.s = mean_curve(PI[~bad], PS[~bad])
    Tk = np.array(pos_T)[~bad]
    Tk = Tk[np.isfinite(Tk)]
    m.T = float(np.mean(Tk)) if Tk.size else None
    m.T_var = float(np.var(Tk) / max(Tk.size, 1)) if Tk.size > 1 else 0.0
    m.positions = int((~bad).sum())
    return m


# ── writing ──────────────────────────────────────────────────────────────────

def write_dat(path: Path, q, I, s, unit: str, header: dict, steps: list | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    ok = np.isfinite(I)
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(f"# BL 1-5 reduction steps 7-9 (src/reduction/bl15/post.py)\n")
        for line in steps or []:
            fh.write(f"# {line}\n")
        fh.write(f"#       {unit}              I           sigma\n")
        for a, b, c in zip(np.asarray(q)[ok], np.asarray(I)[ok], np.asarray(s)[ok]):
            fh.write(f"  {a:.6e}    {b:.6e}   {c:.6e}\n")
        fh.write("\n# METADATA INFORMATION (YML FORMAT)\n")
        for key, v in header.items():
            fh.write(f"# {key}: {v}\n")
    tmp.replace(path)


# ── the run ──────────────────────────────────────────────────────────────────

def _fingerprint(files: list[Path], opts: dict) -> str:
    h = hashlib.sha1(json.dumps(opts, sort_keys=True, default=str).encode())
    for f in sorted(files):
        try:
            st = f.stat()
            h.update(f"{f.name}:{st.st_mtime_ns}:{st.st_size}".encode())
        except OSError:
            pass
    return h.hexdigest()


def _state_path(project: Path) -> Path:
    return project / ".swaxs_state" / "bl15_post.json"


EXCLUSIONS = "bl15_exclusions.json"


def exclusions_path(project: Path) -> Path:
    return Path(project) / ".swaxs_state" / EXCLUSIONS


def load_exclusions(project: Path) -> dict:
    """{sample: {"frames": [frame stems], "reason": str}}: frames left out by hand in the Inspect tab
    (both detectors: one exposure). Read again on every pass."""
    try:
        d = json.loads(exclusions_path(project).read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_exclusions(project: Path, d: dict) -> None:
    p = exclusions_path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".part")
    tmp.write_text(json.dumps(d, indent=1, sort_keys=True))
    tmp.replace(p)


def frame_stem(f: Path, det: str) -> str:
    """The frame's name without the detector tag: the same for its SAXS and WAXS files."""
    return f.name[: -len(f"_{det}.dat")] if f.name.endswith(f"_{det}.dat") else f.stem


def run(experiment, project_root: Path, log=lambda m, t="info": None, force: bool = False) -> dict:
    """Steps 7-9 for every complete measurement. ``experiment``: the reduction's Experiment (its scan
    index, settings and per-frame transmission). Cheap when nothing changed: only fingerprints are
    taken, and only the measurements that changed (with their background and other detector) are read."""
    opt = settings(experiment.bl)
    out_root = Path(experiment.output_dir_1d)
    index = experiment.scan_index
    if index is None:
        log("  steps 7-9 need the CSV metadata (per-scan files): skipped", "warn")
        return {"written": 0, "measurements": 0}
    state_p = _state_path(Path(project_root))
    try:
        state = json.loads(state_p.read_text())
    except (OSError, ValueError):
        state = {}
    now = time.time()
    raws = _raw_files(experiment)
    raw_count: dict = {}                       # (det, scan stem) -> raw frames on disk (reduced or left out)
    for (det_, _), r in raws.items():
        sc = index.scan_of(bl15_scans.parse_frame(r, "", experiment.data_format).stem)
        if sc is not None:
            raw_count[(det_, sc.name.stem)] = raw_count.get((det_, sc.name.stem), 0) + 1
    excl = load_exclusions(Path(project_root))
    fopts = {**{k: v for k, v in opt.items() if k != "enabled"}, "exports": experiment.bl.get("exports")}

    # 1. the complete measurements and their fingerprints (no curves read)
    by_det: dict = {}
    for det in ("SAXS", "WAXS"):
        folder = out_root / det / "Reduction"
        groups: dict = {}
        for f in (sorted(folder.glob("*.dat")) if folder.is_dir() else []):
            stem = f.name[: -len(f"_{det}.dat")] if f.name.endswith(f"_{det}.dat") else f.stem
            sc = index.scan_of(stem)
            if sc is None or sc.role in ("dark", "skip"):
                continue
            groups.setdefault(sc.name.sample, []).append((f, sc))
        for sample, items in sorted(groups.items()):
            fl = [f for f, _ in items]
            uniq = {sc.name.stem: sc for _, sc in items}.values()
            n_rows = sum(len(sc.i0) if sc.i0 is not None else 0 for sc in uniq)
            n_raw = sum(raw_count.get((det, sc.name.stem), 0) for sc in uniq)
            if not force and n_raw < n_rows and now - max(f.stat().st_mtime for f in fl) < 60 * float(opt["wait_min"]):
                continue                       # still being measured
            m = Measurement(sample, det, role=items[0][1].role, mtime=min(sc.mtime for sc in uniq),
                            fp=_fingerprint(fl, {**fopts, "excluded": excl.get(sample)}))
            m.items = items
            by_det.setdefault(det, {})[sample] = m

    # 2. what changed: its own files, a setting, or its background
    todo = []
    for det, ms in by_det.items():
        for sample, m in ms.items():
            m.bg = _background_for(m, ms, opt)
            m.fp_all = m.fp + (f"|{m.bg.sample}:{m.bg.fp}" if m.bg is not None else "")
            m.changed = force or state.get(f"{det}:{sample}") != m.fp_all
            if m.changed:
                todo.append(m)

    def load(m: Measurement) -> Measurement:
        if m.I is None:
            ex = excl.get(m.sample) or {}
            out = set(ex.get("frames") or [])
            for f, sc in m.items:
                if frame_stem(f, m.det) in out:
                    m.left_out.append((f.name, "left out by hand" + (f": {ex['reason']}" if ex.get("reason") else "")))
                    continue
                q, I, s = read_dat(f)
                m.frames.append(Frame(f, q, I, s, _frame_T(experiment, raws.get((m.det, f.name)), m.det),
                                      sc.name.position_key))
            if m.frames:
                combine(m, float(opt["outlier_k"]), float(opt["outlier_min"]), bool(opt["positions"]), str(opt.get("error", "poisson")))
            else:                                                       # every frame left out by hand
                m.q = m.I = m.s = np.array([])
        return m

    # 3. steps 7 and 8 for what changed
    report, written = [], 0
    unit = experiment.unit
    for m in sorted(todo, key=lambda x: (x.det, x.sample)):
        load(m)
        det, sample = m.det, m.sample
        base = {"sample": sample, "detector": det, "frames": len(m.frames) - sum(1 for _, why in m.left_out if not why.startswith("left out by hand")),
                "frames_left_out": "; ".join(f"{a} ({b})" for a, b in m.left_out) or "none",
                "positions": m.positions, "positions_left_out": "; ".join(m.positions_left_out) or "none",
                "transmission": "" if m.T is None else f"{m.T:.5f}"}
        ai_ = experiment.ai_saxs if det == "SAXS" else experiment.ai_waxs
        rep = {**base, "unit": unit, "files": "; ".join(f.path.name for f in m.frames) or "-",
               "detector_info": (f"{getattr(ai_.detector, 'name', 'Pilatus')} ({det}), distance {ai_.dist * 1e3:.2f} mm, "
                                 f"{12.398419843 / (ai_.wavelength * 1e10):.3f} keV") if ai_ is not None else "",
               "conditions": "SSRL beamline 1-5; per frame (count time, temperature, time): each frame header, section 6"}
        write_dat(out_root / det / "Combined" / f"{sample}_{det}.dat", m.q, m.I, m.s, unit, base, post_lines("comb", rep))
        _export(experiment, out_root / det, f"{sample}_{det}", m.q, m.I, m.s, sample, det)
        written += 1
        row = {**base, "background": "", "T_sample": "", "units": "relative", "divide": "", "note": ""}
        if m.bg is not None:
            bg = load(m.bg)
            Ib, sb = _on_grid(m.q, bg.q, bg.I, bg.s)
            I = m.I - Ib
            s = np.sqrt(m.s ** 2 + sb ** 2)
            T_s = (m.T / bg.T) if (m.T and bg.T) else (m.T if m.T else np.nan)
            sc_ = _units(experiment, opt, sample, T_s, m.T_var, det, project_root)
            if sc_.get("divide"):
                I, s = I / sc_["divide"], s / sc_["divide"]
            row.update(background=bg.sample, T_sample="" if not np.isfinite(T_s) else f"{T_s:.5f}",
                       units=sc_.get("units", "relative"), divide=sc_.get("divide") or "", note=sc_.get("note", ""))
            hd = {**base, "background": bg.sample, "background_scale": 1.0, "T_sample": row["T_sample"],
                  "units": row["units"], "note": row["note"]}
            write_dat(out_root / det / "Subtracted" / f"{sample}_{det}_sub.dat", m.q, I, s, unit, hd, post_lines("sub", {**rep, **hd, "sc": sc_}))
            _export(experiment, out_root / det, f"{sample}_{det}_sub", m.q, I, s, sample, det)
            written += 1
            m.sub = (I, s, row["units"])
        report.append(row)
        state[f"{det}:{sample}"] = m.fp_all

    # 4. step 9
    if opt["merge"] == "one":
        written += _merge_detectors(experiment, by_det, opt, out_root, log, load, project_root)
    if report:
        _write_report(out_root / "bl15_report.csv", report)
        for r in report:
            if r["frames_left_out"] != "none" or r["positions_left_out"] != "none":
                log(f"  {r['detector']} {r['sample']}: left out {r['frames_left_out']}; positions {r['positions_left_out']}", "warn")
        log(f"  steps 7-9: {len(report)} measurement(s) combined, {written} file(s) written", "ok")
        try:
            state_p.parent.mkdir(parents=True, exist_ok=True)
            tmp = state_p.with_name(state_p.name + ".part")
            tmp.write_text(json.dumps(state, indent=1))
            tmp.replace(state_p)
        except OSError:
            pass
    return {"written": written, "measurements": len(report)}


def _raw_files(experiment) -> dict:
    """(det, reduced .dat name) -> its raw frame, for the frames of the data folder."""
    out = {}
    data = Path(experiment.data_directory)
    fmt = experiment.data_format
    for det, prefix in (("SAXS", experiment.saxs_prefix), ("WAXS", experiment.waxs_prefix)):
        for r in data.glob(f"**/{det}/**/*{fmt}"):
            try:
                out[(det, experiment._make_output_path(r, det, prefix).name)] = r
            except OSError:
                pass
    return out


def _frame_T(experiment, raw: Path | None, det: str) -> float | None:
    """The true transmission of a reduced frame (None when there is no empty-beam reference)."""
    if raw is None:
        return None
    c = experiment.frame_corrections(raw, det)
    if c and c.get("transmission_is_true"):
        return float(c["transmission"])
    return None


def _background_for(m: Measurement, ms: dict, opt: dict) -> Measurement | None:
    how = opt["background"]
    if how == "app" or m.role in ("empty", "background", "q_standard"):
        return None
    cands = []
    if how == "empty":
        cands = [x for x in ms.values() if x.role == "empty"]
    elif how == "role":
        cands = [x for x in ms.values() if x.role == "background"]
    elif how == "table":
        from ..saxspoint import sample_table                           # noqa: PLC0415
        pat = sample_table.match(m.sample, (opt.get("background_table") or {}).keys())
        if pat:
            want = str(opt["background_table"][pat]).lower()
            cands = [x for x in ms.values() if want and want in x.sample.lower()]
    cands = [x for x in cands if x.sample != m.sample]
    if not cands:
        return None
    return min(cands, key=lambda x: abs(x.mtime - m.mtime))          # the nearest in time


def _units(experiment, opt, sample, T_s, T_var, det, project_root) -> dict:
    if opt["units"] not in ("mass", "volume"):
        return {"units": "relative"}
    from ..saxspoint import absolute, sample_table                     # noqa: PLC0415
    comp, dens, thick, _ = sample_table.tables(project_root, opt.get("sample_table") or "")
    s = SimpleNamespace(normalise_to=opt["units"], merge=SimpleNamespace(blank=""), units_skip=(),
                        absolute_factor=opt.get("absolute_factor"), composition=opt.get("composition") or "",
                        composition_by_name=comp, thickness_mm=opt.get("thickness_mm"), thickness_by_name=thick,
                        thickness_source="", density_g_cm3=opt.get("density_g_cm3"), density_by_name=dens)
    ai = experiment.ai_saxs if det == "SAXS" else experiment.ai_waxs
    sc = absolute.scale_for(s, sample, float(T_s), float(T_var or 0), ai.wavelength * 1e9)
    # BL 1-5 measures I0 and bstop with diodes / ion chambers, not with the detector: unlike the SAXSpoint 700
    # (photon counts), the scale is absolute only with K from water or glassy carbon (Orthaber 2000, Allen 2017)
    if not sc.get("K"):
        if sc.get("divide"):
            sc["units"] = {"cm^2/g": "per g/cm^2 (relative: no K)", "cm^-1": "per cm (relative: no K)"}.get(sc["units"], sc["units"])
        elif sc.get("units") == "partial absolute":
            sc["units"] = "relative"
        if sc.get("note"):
            sc["note"] = sc["note"].replace("partial absolute", "relative")
    return sc


def _merge_detectors(experiment, by_det, opt, out_root: Path, log, load, project_root=None) -> int:
    from ..saxspoint.integrate import Curve                           # noqa: PLC0415
    from ..saxspoint.merge import Part, combine as mcombine          # noqa: PLC0415
    n = 0
    f = 10.0 if experiment.unit == "q_A^-1" else 1.0                   # the merge works in nm^-1
    for sample in sorted(set(by_det.get("SAXS", {})) & set(by_det.get("WAXS", {}))):
        ms = [by_det["SAXS"][sample], by_det["WAXS"][sample]]
        if not any(m.changed for m in ms):
            continue
        for m in ms:
            load(m)
            if m.sub is None and m.bg is not None:
                load(m.bg)                                             # the other detector's step 8, unchanged: redo it
                Ib, sb = _on_grid(m.q, m.bg.q, m.bg.I, m.bg.s)
                T_s = (m.T / m.bg.T) if (m.T and m.bg.T) else (m.T if m.T else np.nan)
                sc_ = _units(experiment, opt, sample, T_s, m.T_var, m.det, project_root)
                d = sc_.get("divide") or 1.0
                m.sub = ((m.I - Ib) / d, np.sqrt(m.s ** 2 + sb ** 2) / d, sc_.get("units", "relative"))
        # the combined curves, and the subtracted ones when both detectors were subtracted
        versions = [("Combined", "", [(m.I, m.s) for m in ms], "relative")]
        if all(m.sub is not None for m in ms):
            versions.append(("Subtracted", "_sub", [(m.sub[0], m.sub[1]) for m in ms], ms[0].sub[2]))
        for folder, tag, curves, units in versions:
            parts = []
            for det, m, (I, sg) in zip(("SAXS", "WAXS"), ms, curves):
                ai = experiment.ai_saxs if det == "SAXS" else experiment.ai_waxs
                ok = np.isfinite(I) & np.isfinite(sg) & (sg > 0)
                if folder == "Combined":
                    ok &= I > 0
                parts.append(Part(det, "Cu", Curve(m.q[ok] * f, I[ok], sg[ok], {}), {"sdd_stored_mm": ai.dist * 1000}))
            jq = (float(opt["join_q"]) * f,) if opt.get("join_q") else ()   # the operator's SAXS -> WAXS join (nm^-1)
            c, info = mcombine(parts, overlap="crossover", end_trim=float(opt["end_trim"]),
                               reliable_rel=float(opt["reliable_rel"]), use_to_end=("*",), join_q=jq,
                               scale="match" if opt.get("levels") == "match" else "none",
                               match_over=opt.get("match_by") or "fit", fit_background=bool(opt.get("fit_background")),
                               fit_width=float(opt.get("fit_width") if opt.get("fit_width") is not None else 0.2))
            ov = [f"{o['a']} / {o['b']} = {o['ratio']:.3f}" for o in info.get("overlaps", [])]
            jn = info.get("joins") or []
            hdr = {"sample": sample, "parts": "SAXS + WAXS", "units": units,
                   "overlap_ratios": "; ".join(ov) or "no overlap (the detectors do not share a q range)"}
            for j in jn:
                hdr["join"] = (f"q {j['q_join'] / f:g}; WAXS level x {j['scale']:.4f}"
                               + (f" + {j['offset']:.4g}" if j.get("offset") else "") + f" ({j['how']})")
            write_dat(out_root / "SAXS" / folder / f"{sample}_SWAXS{tag}.dat", c.q / f, c.I, c.sigma, experiment.unit, hdr,
                      post_lines("merge_sub" if tag else "merge", {"sample": sample, "unit": experiment.unit, "frames": "see the SAXS and WAXS files", "frames_left_out": "-",
                                                                    "positions": "-", "positions_left_out": "-",
                                                                    "background": "each detector's own", "units": units,
                                                                    "join": hdr.get("join", "no overlap, no join")}))
            _export(experiment, out_root / "SAXS", f"{sample}_SWAXS{tag}", c.q / f, c.I, c.sigma, sample, "SAXS")
            n += 1
            lim, mino = float(opt.get("level_limit") or 0.1), float(opt.get("min_overlap") or 0)
            for j in jn:
                if abs(j["scale"] - 1) > lim:
                    log(f"  ⚠ {sample}: SAXS and WAXS levels differ by {100 * (j['scale'] - 1):+.0f} % in the overlap "
                        f"(more than {100 * lim:.0f} %): both are per steradian, so check the transmission, thickness "
                        "and geometry" + ("" if opt.get("levels") == "match" else "; not rescaled"), "warn")
                if mino and j.get("width") is not None and 0 < j["width"] < mino:
                    log(f"  ⚠ {sample}: SAXS and WAXS share only {j['width']:.2f} nm⁻¹ of q (less than {mino:g}): "
                        "the level comparison is uncertain", "warn")
    return n


def _export(experiment, det_root: Path, base: str, q, I, s, sample: str, det: str) -> None:
    """Step 9 exports of a per-measurement curve (exports.level measurement or both)."""
    from . import extras                                               # noqa: PLC0415
    d = experiment.bl.get("exports") or {}
    if not extras.any_export(d) or extras.merged(d, extras.EXPORT_DEFAULTS)["level"] not in ("measurement", "both"):
        return
    ai = experiment.ai_saxs if det == "SAXS" else experiment.ai_waxs
    ok = np.isfinite(I)
    extras.export(det_root, base, np.asarray(q)[ok], np.asarray(I)[ok], np.asarray(s)[ok], experiment.unit,
                  {"sample": base, "wavelength_nm": float(ai.wavelength) * 1e9, "sdd_stored_mm": float(ai.dist) * 1e3},
                  {**d, "ascii2d": False})


def _write_report(path: Path, rows: list[dict]) -> None:
    old = {}
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                old[(r["detector"], r["sample"])] = r
    except (OSError, KeyError):
        pass
    for r in rows:
        old[(r["detector"], r["sample"])] = r
    cols = list(rows[0].keys())
    tmp = path.with_name(path.name + ".part")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for k in sorted(old):
            w.writerow(old[k])
    tmp.replace(path)
