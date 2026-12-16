"""
average/app.py — Visualisation & Average Flask backend (port 5103)
==================================================================
Run:  python average/app.py           (from the activated venv — see CLAUDE.md)
Open: http://localhost:5103
"""

from __future__ import annotations   # allow `X | None` type hints on Python 3.9

import base64
import collections
import datetime
import gc
import hashlib
import io
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from flask import Flask, render_template, request, jsonify

# ─── sys.path ────────────────────────────────────────────────────────────────
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.plot_lock import locked as _mpl_locked              # noqa: E402  (N14: one pyplot user at a time)
from src.favicon import register_favicon               # noqa: E402
from src.plot_reduction import (                                       # noqa: E402
    read_folder, average_and_save, average_batch, diagnose_unusable,
    list_folder_index, detector_tagged, acquisition_order_key,
)
from src.backlog import partition_backlog                              # noqa: E402
from src.utils.read_dat_metadata import read_dat_data_metadata         # noqa: E402
from src.loop_naming import condition_keyword                          # noqa: E402
from src.manifest import (                                             # noqa: E402
    update_manifest,
    add_file_entry, make_provenance,
)
from src.runstate import (save_monitor, load_monitor, monitor_alive,      # noqa: E402
                          save_state, load_state, state_path)

# ── Event bus (graceful degradation) ─────────────────────────────────────────
try:
    from src.events import EventBusClient as _EventBusClient
    _bus = _EventBusClient("average").connect(retry=True)
except Exception:
    _bus = None

app = Flask(__name__)
# Reload templates when the file changes, even with debug off. Without this
# Jinja compiles index.html once at startup and caches it, so an edit to the
# UI only showed after the whole app process was restarted — which is why
# repeated layout fixes appeared not to land on a browser refresh alone.
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True

# Per-app browser-tab icon, from apps.yml — ten apps on ten ports
# otherwise give ten identical tabs. See src/favicon.py.
register_favicon(app, "average")

# Project root (populated by hub via /api/set_project)
_project_root: str = ""

# ── Auto-averaging monitor state ──────────────────────────────────────────────
# A daemon thread polls the Reduction folder(s); whenever a sample accumulates
# another N frames it averages that batch and writes it to the Averaged folder.
_avg_monitoring: bool = False
_avg_monitor_thread: threading.Thread | None = None
_avg_lock = threading.Lock()
_avg_log: collections.deque = collections.deque(maxlen=500)   # (seq, line) items
_avg_seq: int = 0
# ── N3/N4: batch state is IDENTITIES, not a count ────────────────────────────
# (detector, keyword) -> {"files": set[str], "n": int}
#   files — the frame filenames already averaged into a batch
#   n     — how many batches have been written (for batch numbering)
#
# It used to be a bare count used to slice a freshly re-globbed list. Two
# failures followed. (N4) read_folder silently skips unreadable files, so one
# transient read failure shortened the group and shifted every later slice: a
# frame silently reused, another dropped, and if the count outran the group that
# keyword stopped averaging FOREVER with nothing logged. (N3) monitor_start
# zeroed the dict on every start — including the boot resume — so a restart
# re-averaged the whole night, overwriting each batch file and firing one
# file.averaged per batch, which the reactor treats as measurement-complete.
#
# Tracking filenames makes membership invariant under a missing frame, and
# persisting it makes a restart resume instead of redo.
_avg_batch_state: dict = {}
_BATCH_STATE = "average_batch"


def _bkey(key) -> str:
    """JSON needs string keys; the state is keyed by a (detector, keyword) tuple."""
    det, kw = key
    return f"{det}|{kw}"


def _batch_rec(key) -> dict:
    return _avg_batch_state.setdefault(tuple(key), {"files": set(), "n": 0})


def _unconsumed(key, filenames) -> list:
    """The frames in this group not yet averaged, in the order given."""
    done = _batch_rec(key)["files"]
    return [f for f in filenames if f not in done]


def _batch_number(key) -> int:
    """1-based number for the NEXT batch. Derived from batches written, never
    from len(consumed), so it cannot rewind and overwrite an earlier file."""
    return _batch_rec(key)["n"] + 1


def _mark_consumed(key, filenames) -> None:
    rec = _batch_rec(key)
    rec["files"].update(filenames)
    rec["n"] += 1


def _consumed_for(det: str) -> set:
    """Every filename this detector has already averaged into a batch.

    Handed to read_folder(skip_names=...) so the poll never stats or parses a
    frame it is about to discard anyway. The loop re-read and re-parsed EVERY
    .dat in the Reduction folder every cycle (defect N7), so by the small hours
    the scan cost more than the averaging and the monitor fell progressively
    behind the acquisition it was tracking. Cost is now proportional to NEW
    frames. `todo` — and therefore the gate this app publishes, which Auto
    Watch reads — is unchanged: those files were filtered out one line later.

    Keyed by detector because a keyword is only unique within one.
    """
    out: set = set()
    for (d, _kw), rec in list(_avg_batch_state.items()):
        if d == det:
            out |= set(rec.get("files") or ())
    return out


def _save_batch_state() -> None:
    """Persist batch state next to the monitor state. Never raises."""
    root = _state_root()
    if not root:
        return
    try:
        save_state(root, _BATCH_STATE, {
            "groups": {_bkey(k): {"files": sorted(v["files"]), "n": int(v["n"])}
                       for k, v in _avg_batch_state.items()},
        })
    except Exception as exc:
        _avg_emit(f"⚠ could not save the batch state: {exc}", "warn")


def _load_batch_state() -> None:
    """Restore batch state at startup.

    honour_no_resume=False: SWAXS_NO_RESUME means "do not auto-restart the
    monitor", not "re-average everything you already averaged". Forgetting this
    costs a night's work and protects nothing.
    """
    root = _state_root()
    if not root:
        return
    try:
        # Fresh by default (Sept 2026): batch state is restored only under
        # SWAXS_RESUME=1; otherwise a restart re-averages from scratch.
        st = load_state(root, _BATCH_STATE) or {}
        for sk, v in (st.get("groups") or {}).items():
            det, _, kw = sk.partition("|")
            _avg_batch_state[(det, kw)] = {"files": set(v.get("files") or []),
                                           "n": int(v.get("n") or 0)}
        if _avg_batch_state:
            done = sum(len(v["files"]) for v in _avg_batch_state.values())
            _avg_emit(f"↩ resumed batch state — {done} frame(s) already averaged "
                      f"in {len(_avg_batch_state)} group(s)", "info")
    except Exception as exc:
        _avg_emit(f"⚠ could not load the batch state: {exc}", "warn")


def _out_dir_for(folder, outdir) -> Path:
    """Where one detector's averages go: the explicit folder, or the sibling
    ``Averaged/`` of its Reduction folder (the loop's long-standing default)."""
    return Path(outdir) if outdir else Path(folder).parent / "Averaged"


def _detector_tags(dets) -> dict:
    """det -> "SAXS"/"WAXS" for every detector whose output folder is shared
    with another detector, else det -> None (Q12).

    With one folder for both (the UI sends the same "Output folder" to both),
    the SAXS and WAXS averages had identical names and the second overwrote
    the first. Only the colliding case gets the ``_{DET}`` tag, so the default
    layout (1D/SAXS/Averaged, 1D/WAXS/Averaged) keeps its names exactly."""
    def _key(det_folder_out):
        _det, folder, outdir = det_folder_out
        try:
            return str(_out_dir_for(folder, outdir).resolve())
        except Exception:
            return str(_out_dir_for(folder, outdir))
    keys = [_key(d) for d in dets]
    return {d[0]: (d[0].upper() if keys.count(k) > 1 else None)
            for d, k in zip(dets, keys)}


def _seed_batch_state_from_disk(dets, n_per_batch: int, *, now=None) -> None:
    """Reconstruct the batch state from the Averaged files already on disk.

    What a FRESH operator start used to do instead was `_avg_batch_state = {}`,
    which told the loop that nothing in the Reduction folder had ever been
    averaged. On a project with a previous run in it, the next poll therefore
    re-averaged the WHOLE folder, oldest first, before touching the frames of
    the run just started — one worker thread, so the live frames waited behind
    all of it and the loop looked stalled. And because `n` reset to 0, the
    rewrite started at `batch001`, OVERWRITING the existing batch001 for every
    group: not just slow, lossy.

    Rebuilt from the only durable record there is, the output filenames
    (`{kw}_batch{NNN}_{N}files_{label}.dat`, plus `_{DET}` when both detectors
    share the output folder):

      • `n` = how many batches that group already has, so numbering continues
        at the next one instead of overwriting
      • the first `n * n_per_batch` frames of the group, in acquisition order,
        are the ones those batches consumed — marked consumed

    Only batches of the CURRENT `n_per_batch` count are read that way: a group
    averaged at a different batch size is not a statement about how many
    frames this run's batches will consume.

    Q13: every frame NOT accounted for by such a batch then goes through the
    shared fresh-start rule (src/backlog.partition_backlog), as in Reduction
    and Background: older than the crash-gap window = history, marked consumed
    (batch numbering untouched); recent = left for the loop. Before this, a
    fresh start with a different N re-averaged the whole back-catalogue.
    """
    total_seeded = 0
    total_history = 0
    tags = _detector_tags(dets)
    now = time.time() if now is None else now
    for det, folder, outdir in dets:
        fp = Path(folder)
        out_dir = _out_dir_for(folder, outdir)
        if not fp.is_dir():
            continue
        tag = tags.get(det)
        # How many batches each group already has on disk.
        batches: dict = {}
        if out_dir.is_dir():
            for p in out_dir.glob(f"*_batch*_{n_per_batch}files_*.dat"):
                # In a shared folder only THIS detector's tagged files count.
                if tag and not p.name.upper().endswith(f"_{tag}.DAT"):
                    continue
                m = re.match(rf"(?P<kw>.+)_batch(?P<no>\d+)_{n_per_batch}files_",
                             p.name)
                if m:
                    kw = m.group("kw")
                    batches[kw] = max(batches.get(kw, 0), int(m.group("no")))
        # Which frames those batches consumed, in acquisition order.
        #
        # list_folder_index, not read_folder: this only needs each file's
        # group and its position in the sequence, both of which come from the
        # NAME. read_folder opened and parsed every .dat in the Reduction
        # folder — the largest in the project — into q/I/sigma arrays that
        # were then thrown away, and it did it synchronously inside
        # POST /api/monitor/start. That is why "Start auto-averaging" sat dead
        # for so long on a folder with history in it while the subtraction
        # app's equivalent button felt instant: its seed only globs and stats.
        try:
            frames = list_folder_index(fp)
        except Exception as exc:
            _avg_emit(f"⚠  {det.upper()}: could not scan for existing batches: {exc}", "warn")
            continue
        groups: dict = {}
        for fd in frames:
            gk = condition_keyword(fd["filename"]) or fd["keyword"]
            groups.setdefault(gk, []).append(fd)
        for kw, n_batches in batches.items():
            grp = sorted(groups.get(kw, []), key=acquisition_order_key)
            consumed = [fd["filename"] for fd in grp[: n_batches * n_per_batch]]
            rec = _batch_rec((det, kw))
            rec["files"].update(consumed)
            rec["n"] = max(rec["n"], n_batches)
            total_seeded += len(consumed)
        # Q13: the rest of the folder, by the shared backlog rule.
        for kw, grp in groups.items():
            rec = _avg_batch_state.get((det, kw))
            seen = rec["files"] if rec else set()
            cands = []
            for fd in grp:
                if fd["filename"] in seen:
                    continue
                try:
                    mt = (fp / fd["filename"]).stat().st_mtime
                except OSError:
                    mt = now                    # unknown age: leave it alone
                cands.append((fd["filename"], mt))
            if not cands:
                continue
            history, _recent = partition_backlog(
                cands, has_output=lambda _f: False, now=now)
            if history:
                _batch_rec((det, kw))["files"].update(history)
                total_history += len(history)
    if total_seeded:
        _avg_emit(f"↪ {total_seeded} frame(s) in "
                  f"{len(_avg_batch_state)} group(s) were already averaged — "
                  f"skipping them and continuing the batch numbering "
                  f"(a new run, not a re-run of the folder)", "ok")
    if total_history:
        _avg_emit(f"↪ {total_history} older frame(s) with no batch at this size "
                  f"are history, skipping them (a new run, not a re-run of the "
                  f"folder)", "ok")
    _save_batch_state()


#: (det, keyword) -> frames waiting, so the 'still waiting' line is
#: logged once per change instead of every poll
_avg_pending: dict = {}
_avg_status: dict = {"monitoring": False, "batches": 0, "last": None,
                     "frames_per_average": None, "interval": None}
#: The operator's LAST auto-average settings, restored on a restart so the UI can
#: show what a run would use (the aa-* fields otherwise revert to HTML defaults
#: while a resumed monitor runs the saved values — displayed != executed).
_LAST_SETTINGS: dict = {}
#: Two-tier restart notice (see reactor/background). "restored" = calm, "lost" =
#: loud (stale/unreadable), "none" = fresh start / monitor was stopped → no banner.
_AVG_NOTICE: dict = {"level": "none", "message": "", "params": []}


_FRAMES_RE = __import__("re").compile(r"_(\d+)files_")


def _frames_from_name(name: str) -> int:
    """Frames averaged, from the filename average_and_save wrote. 0 if unknown —
    an honest 0 is better than a plausible wrong number in the event payload."""
    m = _FRAMES_RE.search(str(name))
    return int(m.group(1)) if m else 0


def _avg_emit(msg: str, tag: str = "info") -> None:
    """Append a line to the auto-averaging log (consumed by the SSE stream)."""
    global _avg_seq
    line = {"ts": datetime.datetime.now().strftime("%H:%M:%S"), "msg": msg, "tag": tag}
    with _avg_lock:
        _avg_seq += 1
        _avg_log.append((_avg_seq, line))

# ── 2D image rendering — thread pool + LRU cache ─────────────────────────────
_render_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="img-render")
_img_cache: collections.OrderedDict = collections.OrderedDict()
_IMG_CACHE_MAX = 30


def _q_extent(poni_file: str, rows: int, cols: int):
    """Return (extent, xlabel, ylabel, ax_ratio) using pyFAI.
    extent = [qx_min, qx_max, qy_min, qy_max] in nm⁻¹, or None on failure."""
    try:
        import pyFAI                                           # noqa: PLC0415
        ai      = pyFAI.load(poni_file)
        q_arr   = ai.array_from_unit((rows, cols), unit="q_nm^-1")
        chi_arr = ai.chiArray((rows, cols))
        qx = q_arr * np.cos(chi_arr)
        qy = q_arr * np.sin(chi_arr)
        qx_rng = float(qx.max() - qx.min())
        qy_rng = float(qy.max() - qy.min())
        extent = [float(qx.min()), float(qx.max()),
                  float(qy.min()), float(qy.max())]
        ratio  = qx_rng / qy_rng if qy_rng > 0 else cols / rows
        return extent, r"$q_x$  (nm$^{-1}$)", r"$q_y$  (nm$^{-1}$)", ratio
    except Exception:
        return None, "Pixel column", "Pixel row", cols / rows


@_mpl_locked
def _render_array(arr: np.ndarray, rows: int, cols: int,
                  cmap: str, log_scale: bool, clip_pct: float,
                  title: str = "", poni_file: str = "") -> dict:
    """Render a 2D array. Returns {"png": base64_str, "svg": svg_str}.
    If poni_file is given, axes show qx/qy in nm⁻¹ instead of pixels.
    Both formats are produced from the same figure in a single render pass."""
    disp = arr.astype(float)
    if log_scale:
        disp   = np.where(disp > 0, np.log10(disp), np.nan)
        clabel = "log₁₀(counts)"
    else:
        clabel = "counts"

    lo = np.nanpercentile(disp, clip_pct)
    hi = np.nanpercentile(disp, 100 - clip_pct)

    # Axes: q-space if PONI supplied, pixel indices otherwise
    if poni_file and Path(poni_file).is_file():
        extent, xlabel, ylabel, ax_ratio = _q_extent(poni_file, rows, cols)
    else:
        extent, xlabel, ylabel, ax_ratio = None, "Pixel column", "Pixel row", cols / rows

    # Figure size preserves the correct aspect ratio (q-space or pixel)
    dpi      = 100
    max_ax   = 7.0                             # max axis dimension in inches
    ax_w_in  = max_ax if ax_ratio >= 1 else max_ax * ax_ratio
    ax_h_in  = max_ax / ax_ratio if ax_ratio >= 1 else max_ax
    fig_w    = ax_w_in + 1.7                   # +colorbar + margins
    fig_h    = ax_h_in + 1.0

    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=dpi)
    im = ax.imshow(disp, aspect="equal", cmap=cmap, origin="lower",
                   interpolation="nearest", vmin=lo, vmax=hi,
                   extent=extent)
    fig.colorbar(im, ax=ax, label=clabel, shrink=0.88)
    if title:
        ax.set_title(title, fontsize=9)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    fig.tight_layout()

    # PNG
    png_buf = io.BytesIO()
    fig.savefig(png_buf, format="png", dpi=dpi, bbox_inches="tight")
    png_buf.seek(0)
    png_b64 = base64.b64encode(png_buf.read()).decode()

    # SVG (vector, same figure — no extra render cost)
    svg_buf = io.BytesIO()
    fig.savefig(svg_buf, format="svg", bbox_inches="tight")
    svg_buf.seek(0)
    svg_str = svg_buf.read().decode("utf-8")

    plt.close(fig)
    del png_buf, svg_buf, disp
    return {"png": png_b64, "svg": svg_str}


def _render_image(file_path: str, rows: int, cols: int,
                  cmap: str, log_scale: bool, clip_pct: float,
                  poni_file: str = "") -> dict:
    """Render a .raw detector file to a base64 PNG. Runs in thread pool.
    If poni_file is given, axes show qx/qy in nm⁻¹ instead of pixels."""
    data = np.fromfile(file_path, dtype=np.int32)
    if data.size != rows * cols:
        return {"error": (
            f"File has {data.size} values but {rows}×{cols}={rows*cols} expected. "
            "Check detector shape selection."
        )}
    data = data.reshape(rows, cols)
    rendered = _render_array(data, rows, cols, cmap, log_scale, clip_pct,
                              title=Path(file_path).name, poni_file=poni_file)
    result = {
        "image":   rendered["png"],   # base64 PNG for browser display
        "shape":   [rows, cols],
        "min":     int(data.min()),
        "max":     int(data.max()),
        "mean":    round(float(data.mean()), 2),
        "nonzero": int(np.count_nonzero(data)),
    }
    del data
    gc.collect()
    return result


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "app": "average"})


@app.route("/api/set_project", methods=["POST"])
def set_project():
    """Accept project root from hub."""
    global _project_root
    body    = request.get_json(force=True)
    project = body.get("path", "").strip()
    if project:
        import os
        os.environ["SWAXS_PROJECT"] = project
        _project_root = project
        _restore_settings()      # project root now known → restore last settings
    return jsonify({"ok": True})


@app.route("/api/project")
def api_project():
    """Current project root (set by the hub) — used by the UI to auto-fill paths."""
    return jsonify({"project_root": _project_root})


@app.route("/")
def index():
    # The batch size must not exceed the frames one reactor acquisition writes,
    # or no loop batch ever completes (see /api/auto_average/start). Default it
    # to the reactor's spec.frames so a fresh page cannot ship that deadlock.
    return render_template("index.html",
                           default_frames=_frames_per_acquisition() or 10)


@app.route("/api/browse", methods=["GET"])
def api_browse():
    """Return subdirectories (and optionally files) of a path for the browser modal.
    Query params:
      path       – directory to list (default: home)
      files_ext  – if given (e.g. '.poni'), also return files with that extension
    """
    raw        = request.args.get("path", "").strip()
    files_ext  = request.args.get("files_ext", "").strip().lower()   # e.g. ".poni"
    p          = Path(raw) if raw else Path.home()
    # Gracefully fall back if path doesn't exist
    while not p.exists() and p != p.parent:
        p = p.parent
    if not p.is_dir():
        p = Path.home()
    try:
        dirs  = sorted(d.name for d in p.iterdir()
                       if d.is_dir() and not d.name.startswith("."))
        files = sorted(f.name for f in p.iterdir()
                       if f.is_file() and f.name.lower().endswith(files_ext)
                       ) if files_ext else []
    except PermissionError:
        dirs, files = [], []
    return jsonify({
        "current": str(p),
        "parent":  str(p.parent) if p != p.parent else None,
        "dirs":    dirs,
        "files":   files,
    })


@app.route("/api/discover-keywords", methods=["POST"])
def api_discover_keywords():
    """
    Scan 1D output folders and return unique filename-stem prefixes with file counts.
    Useful for discovering sample IDs without typing them from memory.

    Body:
      saxs_folder, waxs_folder  – paths to scan
      strip_first  (int ≥0)     – remove this many tokens from the start of each stem
      strip_last   (int ≥0)     – remove this many tokens from the end of each stem
      delimiter    (str)         – token separator, default "_"
      middle_filter (str)        – case-insensitive substring; only return prefixes that contain it
    Returns: { prefixes: [{label, saxs, waxs, examples}, ...], total, errors }
    """
    body          = request.get_json(force=True)
    saxs_dir      = body.get("saxs_folder",  "").strip()
    waxs_dir      = body.get("waxs_folder",  "").strip()
    strip_first   = max(0, int(body.get("strip_first",  0)))
    strip_last    = max(0, int(body.get("strip_last",   1)))
    delimiter     = body.get("delimiter",    "_") or "_"
    middle_filter = body.get("middle_filter", "").strip().lower()

    def get_prefix(stem: str) -> str | None:
        """Apply start/end trimming. Returns None if nothing would remain."""
        parts = stem.split(delimiter)
        lo    = strip_first
        hi    = len(parts) - strip_last
        if lo >= hi:
            return None          # over-trimmed — skip this file
        return delimiter.join(parts[lo:hi])

    results: dict = {}   # label → {saxs:int, waxs:int, examples:[str]}
    errors:  list = []

    for folder_str, det in [(saxs_dir, "saxs"), (waxs_dir, "waxs")]:
        if not folder_str:
            continue
        p = Path(folder_str)
        if not p.is_dir():
            errors.append(f"{det.upper()}: folder not found — {folder_str}")
            continue
        for f in sorted(p.glob("*.dat")):
            prefix = get_prefix(f.stem)
            if prefix is None:
                continue
            # Apply middle filter (case-insensitive substring on the resulting prefix)
            if middle_filter and middle_filter not in prefix.lower():
                continue
            if prefix not in results:
                results[prefix] = {"saxs": 0, "waxs": 0, "examples": []}
            results[prefix][det] += 1
            if len(results[prefix]["examples"]) < 3:
                results[prefix]["examples"].append(f.name)

    prefixes = [
        {"label": k, "saxs": v["saxs"], "waxs": v["waxs"], "examples": v["examples"]}
        for k, v in sorted(results.items())
    ]
    return jsonify({"prefixes": prefixes, "total": len(prefixes), "errors": errors})


def _numeric_meta(md: dict) -> dict:
    """Return only the numeric (finite, non-NaN) metadata fields as floats."""
    out: dict[str, float] = {}
    for k, v in (md or {}).items():
        try:
            fv = float(v)
            if not np.isnan(fv):
                out[k] = fv
        except (TypeError, ValueError):
            pass
    return out


def _i0_stats(kw_files: list) -> tuple[dict, float | None]:
    """Return (filename→i0 dict, median_i0) for a keyword's file list."""
    all_i0: dict[str, float] = {}
    for fd in kw_files:
        raw = fd["metadata"].get("i0")
        if raw is not None:
            try:
                v = float(raw)
                if np.isfinite(v):
                    all_i0[fd["filename"]] = v
            except (TypeError, ValueError):
                pass
    if not all_i0:
        return all_i0, None
    return all_i0, float(np.median(list(all_i0.values())))


@app.route("/api/scan", methods=["POST"])
def api_scan():
    """Count matching .dat files per keyword — fast glob, no data read."""
    body     = request.get_json(force=True)
    keywords = [k.strip() for k in body.get("keywords", []) if k.strip()]
    result   = {}
    for label, raw in [("saxs", body.get("saxs_folder", "")),
                        ("waxs", body.get("waxs_folder", ""))]:
        folder = Path(raw.strip()) if raw else Path("")
        if not folder.exists():
            result[label] = {"_error": f"Not found: {raw}"}
            continue
        dats = list(folder.glob("*.dat"))
        result[label] = {kw: sum(1 for f in dats if kw in f.name)
                         for kw in keywords}
    return jsonify(result)


@app.route("/api/load", methods=["POST"])
def api_load():
    """Load and downsample .dat curves for Plotly display."""
    body          = request.get_json(force=True)
    keywords      = [k.strip() for k in body.get("keywords", []) if k.strip()]
    max_per_kw    = max(1, int(body.get("max_per_kw", 50)))
    n_display     = max(50,  int(body.get("n_display",  300)))
    i0_filter_pct = float(body.get("i0_filter_pct", 0))

    response = {"saxs": {}, "waxs": {}, "errors": []}

    for det, raw in [("saxs", body.get("saxs_folder", "")),
                     ("waxs", body.get("waxs_folder", ""))]:
        # A blank field means "this detector is not in use" — skip it. The old
        # code built Path(""), which is the CWD: it exists, so the guard below
        # never fired and a SAXS-only run averaged whatever .dat files happened to
        # be in the launch directory as if they were experiment data.
        if not (raw or "").strip():
            continue
        folder = Path(raw.strip())
        if not folder.exists():
            response["errors"].append(f"{det.upper()} not found: {raw}")
            continue
        try:
            files = read_folder(folder, keywords=keywords or None)
        except Exception as exc:
            response["errors"].append(f"{det.upper()} load error: {exc}")
            continue

        groups: dict[str, list] = {}
        for f in files:
            groups.setdefault(f["keyword"], []).append(f)

        det_out = {}
        for kw, kw_files in groups.items():
            # ── I0 stats and bad-frame detection ──────────────────────────
            all_i0, median_i0 = _i0_stats(kw_files)
            bad_set: set[str] = set()
            if i0_filter_pct > 0 and median_i0 is not None and abs(median_i0) > 1e-10:
                for fname, i0v in all_i0.items():
                    if abs(i0v - median_i0) / abs(median_i0) * 100 > i0_filter_pct:
                        bad_set.add(fname)

            good_files      = [fd for fd in kw_files if fd["filename"] not in bad_set]
            bad_frames_info = [
                {"name": fd["filename"],
                 "scan_idx": int(fd["scan_idx"]),
                 "i0": all_i0.get(fd["filename"]),
                 "meta": _numeric_meta(fd["metadata"])}   # time fields for axis placement
                for fd in kw_files if fd["filename"] in bad_set
            ]
            # ──────────────────────────────────────────────────────────────

            curves    = []
            meta_rows = []
            for fd in good_files[:max_per_kw]:
                q, I, sig = fd["q"], fd["I"], fd["sigma"]
                mask = (q > 0) & (I > 0)
                if not mask.any():
                    continue
                q, I, sig = q[mask], I[mask], sig[mask]
                if len(q) > n_display:
                    idx = np.round(np.linspace(0, len(q) - 1, n_display)).astype(int)
                    q, I, sig = q[idx], I[idx], sig[idx]
                curves.append({
                    "name":     fd["filename"],
                    "scan_idx": int(fd["scan_idx"]),
                    "q":        q.tolist(),
                    "I":        I.tolist(),
                    "sigma":    sig.tolist(),
                })
                safe = _numeric_meta(fd["metadata"])
                meta_rows.append({"scan_idx": int(fd["scan_idx"]), **safe})

            det_out[kw] = {
                "curves":     curves,
                "meta":       meta_rows,
                "bad_frames": bad_frames_info,
                "median_i0":  median_i0,
                "i0_values":  all_i0,
            }
        response[det] = det_out

    return jsonify(response)


@app.route("/api/average", methods=["POST"])
def api_average():
    """Run average_and_save() and return averaged curves."""
    body          = request.get_json(force=True)
    keywords      = [k.strip() for k in body.get("keywords", []) if k.strip()]
    output_dir    = body.get("output_dir", "").strip() or None
    i0_filter_pct = float(body.get("i0_filter_pct", 0))
    q_min         = body.get("q_min", None)
    q_max         = body.get("q_max", None)
    q_min         = float(q_min) if q_min not in (None, "") else None
    q_max         = float(q_max) if q_max not in (None, "") else None
    response      = {"saxs": {}, "waxs": {}, "errors": [], "saved": []}

    # Manifest mutations are collected and applied atomically (locked) at the end.
    pending = []

    # Q12: one output folder for both detectors gave both averages the same
    # name, so WAXS overwrote SAXS. Tag the names only in that case.
    _man = [(d, (r or "").strip(), output_dir)
            for d, r in (("saxs", body.get("saxs_folder", "")),
                         ("waxs", body.get("waxs_folder", "")))
            if (r or "").strip()]
    tags = _detector_tags(_man)

    for det, raw in [("saxs", body.get("saxs_folder", "")),
                     ("waxs", body.get("waxs_folder", ""))]:
        # A blank field means "this detector is not in use" — skip it. The old
        # code built Path(""), which is the CWD: it exists, so the guard below
        # never fired and a SAXS-only run averaged whatever .dat files happened to
        # be in the launch directory as if they were experiment data.
        if not (raw or "").strip():
            continue
        folder = Path(raw.strip())
        if not folder.exists():
            response["errors"].append(f"{det.upper()} not found: {raw}")
            continue
        try:
            saved = average_and_save(str(folder), keywords,
                                     output_dir=output_dir,
                                     i0_filter_pct=i0_filter_pct,
                                     q_min=q_min, q_max=q_max,
                                     detector_tag=tags.get(det))
            for kw, out_path in saved:
                response["saved"].append(str(out_path))
                _, q, I, sigma, _ = read_dat_data_metadata(out_path)
                mask = (q > 0) & (I > 0)
                # The true frame count is in the filename written by
                # average_and_save ("{kw}_{n}files_..."). It is NOT mask.sum(),
                # which counts positive q-points.
                n_avg = _frames_from_name(out_path.name)
                response[det][kw] = {
                    "q":     q[mask].tolist(),
                    "I":     I[mask].tolist(),
                    "sigma": sigma[mask].tolist(),
                }

                # ── Event bus ──────────────────────────────────────────────
                if _bus is not None:
                    try:
                        _bus.emit_file_averaged(
                            str(out_path),
                            keyword  = kw,
                            # int(), not mask.sum(): that is an np.int64, which
                            # json.dumps refuses — and publishing one used to take
                            # the event bus down for the rest of the process. It is
                            # also the wrong number (positive q-points, not frames).
                            n_files  = n_avg,
                            detector = det,
                        )
                    except Exception:
                        pass

                # ── Manifest ───────────────────────────────────────────────
                if _project_root:
                    try:
                        prov = make_provenance(
                            "average",
                            input_files = [folder],
                            config      = {"keyword": kw, "detector": det,
                                           "i0_filter_pct": i0_filter_pct},
                        )
                        pending.append(lambda m, out_path=out_path, det=det, kw=kw, prov=prov:
                            add_file_entry(
                                m,
                                path       = out_path,
                                stage      = "averaged",
                                detector   = det,
                                keyword    = kw,
                                scan_idx   = 0,
                                provenance = prov,
                            ))
                    except Exception:
                        pass

        except Exception as exc:
            response["errors"].append(f"{det.upper()} averaging error: {exc}")

    if _project_root and pending:
        try:
            update_manifest(_project_root, lambda m: [fn(m) for fn in pending])
        except Exception:
            pass

    return jsonify(response)


# ── Auto-averaging monitor routes ─────────────────────────────────────────────

def _frames_per_acquisition() -> int:
    """How many frames the reactor writes per 2D acquisition (0 = unknown).

    Read from the reactor's own config so the two halves of the loop cannot
    silently disagree about something this consequential.
    """
    try:
        from src.reactor import load_config              # noqa: PLC0415
        return int((load_config().get("spec") or {}).get("frames", 0) or 0)
    except Exception:
        return 0


def _avg_monitor_loop(dets, n_per_batch, interval, i0_filter_pct,
                      n_pts, keywords, label_suffix, q_min=None, q_max=None):
    """
    Continuous auto-averaging loop (runs in a daemon thread).

    Each cycle: scan every detector's Reduction folder, group reduced frames by
    keyword, sort each group by frame index, and — for every full block of
    ``n_per_batch`` frames not yet consumed — average that block and write it to
    the Averaged folder.  State (frames consumed per sample) persists across
    cycles so each frame contributes to exactly one batch (rolling batches).
    """
    global _avg_monitoring
    _avg_emit(f"▶  Auto-averaging started — {n_per_batch} frames/batch, "
              f"every {interval}s", "ok")

    tags = _detector_tags(dets)          # Q12: tag names only when folders collide
    while _avg_monitoring:
        pending: list[dict] = []
        for det, folder, outdir in dets:
            fp = Path(folder)
            if not fp.is_dir():
                continue
            try:
                frames = read_folder(fp, keywords=keywords or None,
                                     skip_names=_consumed_for(det))
            except Exception as exc:
                _avg_emit(f"⚠  {det.upper()} scan error: {exc}", "error")
                continue

            # Group by keyword and order each group by acquisition index. For
            # reactor loop files, group by the role-aware key {recipe_id}_{role}
            # so all sample frames (and all background frames) of a condition
            # average together and stay separable — aligns with the reactor's
            # filename convention. Non-loop files keep their derived keyword.
            groups: dict[str, list[dict]] = {}
            for fd in frames:
                gk = condition_keyword(fd["filename"]) or fd["keyword"]
                groups.setdefault(gk, []).append(fd)

            for kw, grp in groups.items():
                grp.sort(key=acquisition_order_key)      # Q29: scan, then index
                key = (det, kw)
                # N4: what is LEFT is defined by identity, not by an index into
                # a list that a failed read can shorten.
                todo = [fd for fd in grp
                        if fd["filename"] not in _batch_rec(key)["files"]]

                # Say where each group stands. Without this the loop was SILENT
                # whenever a group had fewer frames than one batch — and because
                # loop frames are grouped per {recipe_id}_{role}, a recipe that
                # produces spec.frames (10) frames can never reach a 30-frame
                # batch: no average is EVER written, the autonomous loop gets no
                # subtracted profile, and the only symptom is "averaging seems
                # slow". It was not slow; it was deadlocked.
                have = len(todo)
                # Only 0 < have < n_per_batch is a genuine "partial batch, waiting
                # for more" state. have == 0 means either nothing has arrived yet
                # or a prior batch already consumed everything this group will
                # ever produce (e.g. a finished recipe) — either way there is no
                # partial progress to report, so don't leave a have:0 entry
                # sitting in _avg_pending forever once that becomes true.
                if 0 < have < n_per_batch:
                    if _avg_pending.get(key) != have:
                        _avg_pending[key] = have
                        _avg_emit(f"…  {kw} [{det}]: {have}/{n_per_batch} frames — "
                                  f"waiting for {n_per_batch - have} more", "info")
                else:
                    _avg_pending.pop(key, None)

                while _avg_monitoring and len(todo) >= n_per_batch:
                    batch    = todo[:n_per_batch]
                    batch_no = _batch_number(key)
                    out_dir  = _out_dir_for(fp, outdir)
                    out_path = out_dir / detector_tagged(
                        f"{kw}_batch{batch_no:03d}_{n_per_batch}files_"
                        f"{label_suffix}.dat", tags.get(det))
                    try:
                        written, n_used = average_batch(
                            batch, kw, out_path,
                            i0_filter_pct=i0_filter_pct, n_pts=n_pts,
                            q_min=q_min, q_max=q_max,
                            return_n_used=True,
                        )
                    except Exception as exc:
                        _avg_emit(f"✗  {kw} [{det}] batch {batch_no}: {exc}", "error")
                        break   # stop this group; retry next cycle

                    # Advance regardless so a bad batch can't loop forever.
                    # Consume by NAME, and persist: a restart must not redo this.
                    _mark_consumed(key, [fd["filename"] for fd in batch])
                    todo = todo[n_per_batch:]
                    _save_batch_state()

                    if written is None:
                        # "no usable frames — skipped" on its own sent the
                        # operator to read a rotating log file for the reason,
                        # which during a beamtime means the reason is lost.
                        # Worse, the batch is consumed (above) and the frames
                        # are static on disk, so this condition will NEVER
                        # produce an average — say why, name the frames, and
                        # tell the rest of the loop so the background app is
                        # not left waiting on a gate that can never fill.
                        try:
                            why = diagnose_unusable(batch)
                        except Exception as exc:          # never mask the skip
                            why = f"reason could not be determined ({exc})"
                        _avg_emit(f"⚠  {kw} [{det}] batch {batch_no} dropped — "
                                  f"{why}", "warn")
                        _avg_emit(f"     frames: {batch[0]['filename']} … "
                                  f"{batch[-1]['filename']}  ·  these are "
                                  f"consumed and will not be retried", "warn")
                        if _bus is not None:
                            try:
                                _bus.emit_average_skipped(
                                    keyword=kw, detector=det, batch=batch_no,
                                    n_files=len(batch), reason=why,
                                    files=[fd["filename"] for fd in batch],
                                )
                            except Exception:
                                pass
                        continue

                    _avg_status["batches"] += 1
                    _avg_status["last"] = written.name
                    # Q27: the frames that CONTRIBUTED, not the batch size: I0 or
                    # validity rejection can leave fewer.
                    _used = (f"{n_used} frames" if n_used == n_per_batch else
                             f"{n_used} of {n_per_batch} frames used")
                    _avg_emit(f"✓  {written.name}  ({_used})", "ok")

                    if _bus is not None:
                        try:
                            _bus.emit_file_averaged(
                                str(written), keyword=kw,
                                n_files=int(n_used), detector=det,
                            )
                        except Exception:
                            pass

                    if _project_root:
                        try:
                            prov = make_provenance(
                                "average",
                                input_files=[fp],
                                config={"keyword": kw, "detector": det,
                                        "auto_average": True,
                                        "frames_per_average": n_per_batch,
                                        "frames_used": int(n_used),
                                        "batch": batch_no,
                                        "i0_filter_pct": i0_filter_pct},
                            )
                            pending.append({"path": written, "det": det,
                                            "kw": kw, "batch": batch_no,
                                            "prov": prov})
                        except Exception:
                            pass

        if _project_root and pending:
            try:
                def _apply(m, items=pending):
                    for it in items:
                        add_file_entry(
                            m, path=it["path"], stage="averaged",
                            detector=it["det"], keyword=it["kw"],
                            scan_idx=it["batch"], provenance=it["prov"],
                        )
                update_manifest(_project_root, _apply)
            except Exception as exc:
                _avg_emit(f"⚠  manifest update failed: {exc}", "warn")

        gc.collect()
        time.sleep(interval)

    _avg_monitoring = False
    _avg_status["monitoring"] = False
    _avg_emit("⏹  Auto-averaging stopped", "warn")

def _stale_monitor_notice() -> None:
    """The previous worker thread is gone but its flag was still set. Say so —
    silently taking over would hide the fact that processing had stopped."""
    try:
        _avg_emit("⚠  the previous monitor thread had died (its status still said "
              "running) — taking over with the new settings", "warn")
    except Exception:
        pass



@app.route("/api/monitor/start", methods=["POST"])
def monitor_start():
    """Start the auto-averaging monitor.

    Body: { frames_per_average, interval, saxs_folder, waxs_folder,
            output_dir_saxs?, output_dir_waxs?, i0_filter_pct?, n_pts?,
            keywords?, label_suffix? }
    """
    global _avg_monitoring, _avg_monitor_thread, _avg_batch_state
    # Refuse only if the worker is ACTUALLY alive. A bare flag check meant that a
    # monitor whose thread had died reported "Already monitoring" forever, so the
    # app could never be restarted from the UI (src/runstate.monitor_alive).
    if monitor_alive(_avg_monitoring, _avg_monitor_thread):
        return jsonify({"ok": False, "error": "Already monitoring"})
    if _avg_monitoring:
        _stale_monitor_notice()

    body          = request.get_json(force=True)
    n_per_batch   = max(int(body.get("frames_per_average", 0) or 0), 1)
    # 3 s, not 10. The 10 s default existed because every poll re-parsed the
    # whole Reduction folder (N7); with skip_names the scan is proportional to
    # NEW frames, so a shorter interval costs almost nothing and takes ~7 s of
    # pure waiting out of every reduce→average handoff. This app has no 2-poll
    # stability gate — it consumes by filename — so the interval IS the latency.
    interval      = max(int(body.get("interval", 3) or 3), 1)
    saxs_folder   = (body.get("saxs_folder", "") or "").strip()
    waxs_folder   = (body.get("waxs_folder", "") or "").strip()
    out_saxs      = (body.get("output_dir_saxs", "") or "").strip() or None
    out_waxs      = (body.get("output_dir_waxs", "") or "").strip() or None
    i0_filter_pct = float(body.get("i0_filter_pct", 0) or 0)
    n_pts         = int(body.get("n_pts", 1000) or 1000)
    label_suffix  = (body.get("label_suffix", "") or "Average").strip()
    keywords      = [k.strip() for k in body.get("keywords", []) if k.strip()]
    _qn           = body.get("q_min", None)
    _qx           = body.get("q_max", None)
    q_min         = float(_qn) if _qn not in (None, "") else None
    q_max         = float(_qx) if _qx not in (None, "") else None

    dets = []
    if saxs_folder:
        dets.append(("saxs", saxs_folder, out_saxs))
    if waxs_folder:
        dets.append(("waxs", waxs_folder, out_waxs))
    if not dets:
        return jsonify({"ok": False,
                        "error": "No reduction folder provided"}), 400

    # Catch the configuration deadlock BEFORE it wastes a night.
    #
    # Loop frames are grouped per {recipe_id}_{role}, so frames from different
    # recipes never combine. If one acquisition delivers fewer frames than a batch
    # needs, that group can never complete and NOTHING is ever averaged — the
    # autonomous loop then has no subtracted profile, no fit and no next recipe,
    # with no error anywhere. The shipped reactor default is spec.frames = 10 and
    # the shipped batch size here is 30, which is exactly that deadlock.
    per_acq = _frames_per_acquisition()
    if per_acq and n_per_batch > per_acq:
        _avg_emit(f"⚠  frames/batch is {n_per_batch} but the reactor collects "
                  f"{per_acq} frames per acquisition. Loop frames are grouped per "
                  f"recipe, so a batch of {n_per_batch} can NEVER complete and no "
                  f"average will be written. Set frames/batch to {per_acq} (or "
                  f"lower), or raise spec.frames in reactor/config.yml.", "error")

    # N3: the boot resume replays the saved body through this same endpoint, so
    # it restores the saved state. A FRESH operator start no longer WIPES it —
    # it reconstructs it from the Averaged files already on disk. "Fresh start"
    # means start a new run, not redo the folder; wiping made the next poll
    # re-average every previous run's frames ahead of the live ones and restart
    # batch numbering at 001 over the top of the existing files. See
    # _seed_batch_state_from_disk and src/backlog.py.
    if bool((request.get_json(silent=True) or {}).get("resume")):
        _load_batch_state()
    else:
        _avg_batch_state = {}
        _seed_batch_state_from_disk(dets, n_per_batch)
    _avg_pending.clear()
    _avg_status.update({"monitoring": True, "batches": 0, "last": None,
                        "frames_per_average": n_per_batch, "interval": interval,
                        # full param set so the UI reflects EXACTLY what a running
                        # monitor uses — not just batch size / interval.
                        "i0_filter_pct": i0_filter_pct, "n_pts": n_pts,
                        "keywords": keywords, "label_suffix": label_suffix,
                        "q_min": q_min, "q_max": q_max})
    _avg_monitoring = True

    _avg_monitor_thread = threading.Thread(
        target=_avg_monitor_loop,
        args=(dets, n_per_batch, interval, i0_filter_pct,
              n_pts, keywords, label_suffix, q_min, q_max),
        daemon=True,
    )
    _avg_monitor_thread.start()
    return jsonify({"ok": True})


@app.route("/api/monitor/stop", methods=["POST"])
def monitor_stop():
    global _avg_monitoring
    _avg_monitoring = False
    return jsonify({"ok": True})


def _gate_snapshot() -> dict:
    """What every waiting group is still short of, for external monitors.

    The averaging gate ("wait until the group has a full batch") is the single
    most common place the autonomous loop parks, and from the outside it is
    indistinguishable from a crash. `_avg_pending` already holds `have` for
    every group below the threshold — publish it, rather than let a dashboard
    re-derive the count from the folder and disagree with the app that gates.

    Snapshot the dict: the monitor thread mutates it while this request runs.
    """
    return {
        "expected": _avg_status.get("frames_per_average"),
        "waiting": [{"detector": det, "keyword": kw, "have": have}
                    for (det, kw), have in list(_avg_pending.items())],
    }


@app.route("/api/monitor/status")
def monitor_status():
    # Report the THREAD, not the flag: a dead worker used to read as healthy.
    # last_settings lets the UI pre-fill the fields to what a run would use when
    # no monitor is running, so displayed == executed after a restart.
    return jsonify({**_avg_status,
                    "monitoring": monitor_alive(_avg_monitoring,
                                                _avg_monitor_thread),
                    "gate": _gate_snapshot(),
                    "last_settings": _LAST_SETTINGS})


@app.route("/api/restart_notice")
def api_restart_notice():
    """Whether the auto-average settings were restored, lost, or this is a fresh
    start — the UI renders a two-tier banner so displayed never silently != executed."""
    return jsonify(_AVG_NOTICE)


@app.route("/api/monitor/stream")
def monitor_stream():
    """Server-sent-events stream of auto-averaging log lines."""
    from flask import Response

    def _generate():
        last_seq = 0
        # Replay recent backlog so a late-connecting UI sees prior lines.
        while True:
            with _avg_lock:
                new = [(s, ln) for (s, ln) in _avg_log if s > last_seq]
            for s, ln in new:
                last_seq = s
                yield f"data: {json.dumps(ln)}\n\n"
            yield ": keepalive\n\n"
            time.sleep(0.8)

    return Response(_generate(), mimetype="text/event-stream")


# ── 2D raw-file routes ────────────────────────────────────────────────────────

@app.route("/api/list-raw")
def api_list_raw():
    """List .raw detector files in a directory."""
    dir_path = request.args.get("dir", "").strip()
    try:
        p = Path(dir_path)
        if not p.is_dir():
            return jsonify({"files": [], "error": f"Not a directory: {dir_path}"})
        files = sorted(
            f.name for f in p.iterdir()
            if f.suffix.lower() == ".raw" and not f.name.startswith("._")
        )
        return jsonify({"files": files, "dir": str(p)})
    except Exception as exc:
        return jsonify({"files": [], "error": str(exc)})


@app.route("/api/raw-image")
def api_raw_image():
    """
    Render a .raw detector file as a base64 PNG.
    Query params: file, rows, cols, cmap, log (bool), clip (float %),
                  poni (optional path to .poni file — enables qx/qy axes).
    Results are LRU-cached (max 30 entries).
    """
    file_path = request.args.get("file", "").strip()
    rows      = int(request.args.get("rows", 1043))
    cols      = int(request.args.get("cols", 981))
    cmap      = request.args.get("cmap", "viridis")
    log_scale = request.args.get("log", "true").lower() == "true"
    clip_pct  = float(request.args.get("clip", 2.0))
    poni_file = request.args.get("poni", "").strip()

    if not file_path or not Path(file_path).is_file():
        return jsonify({"error": f"File not found: {file_path}"}), 400

    cache_key = hashlib.md5(
        f"{file_path}|{rows}|{cols}|{cmap}|{log_scale}|{clip_pct}|{poni_file}".encode()
    ).hexdigest()

    if cache_key in _img_cache:
        _img_cache.move_to_end(cache_key)
        return jsonify(_img_cache[cache_key])

    try:
        future = _render_pool.submit(
            _render_image, file_path, rows, cols, cmap, log_scale, clip_pct, poni_file
        )
        result = future.result(timeout=60)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

    if "error" in result:
        return jsonify(result), 400

    _img_cache[cache_key] = result
    if len(_img_cache) > _IMG_CACHE_MAX:
        _img_cache.popitem(last=False)

    return jsonify(result)


# ── 2D save routes ───────────────────────────────────────────────────────────

@app.route("/api/save-image", methods=["POST"])
def api_save_image():
    """
    Save the currently-displayed 2D image as PNG+SVG to {raw_dir}/Saved_2D/.
    Body: { file, rows, cols, cmap, log, clip, poni (optional) }
    """
    body      = request.get_json(force=True)
    file_path = body.get("file", "").strip()
    rows      = int(body.get("rows", 1043))
    cols      = int(body.get("cols", 981))
    cmap      = body.get("cmap", "viridis")
    log_scale = str(body.get("log", "true")).lower() == "true"
    clip_pct  = float(body.get("clip", 2.0))
    poni_file = body.get("poni", "").strip()

    if not file_path or not Path(file_path).is_file():
        return jsonify({"error": f"File not found: {file_path}"}), 400

    # Single render pass → both PNG and SVG (with q-axes if PONI provided)
    rendered = _render_array(
        np.fromfile(file_path, dtype=np.int32).reshape(rows, cols).astype(float),
        rows, cols, cmap, log_scale, clip_pct,
        title=Path(file_path).name, poni_file=poni_file
    )

    save_dir = Path(file_path).parent / "Saved_2D"
    save_dir.mkdir(exist_ok=True)
    stem     = Path(file_path).stem
    png_path = save_dir / f"{stem}.png"
    svg_path = save_dir / f"{stem}.svg"
    png_path.write_bytes(base64.b64decode(rendered["png"]))
    svg_path.write_text(rendered["svg"], encoding="utf-8")

    return jsonify({
        "saved": str(png_path),
        "name":  stem,
        "png":   png_path.name,
        "svg":   svg_path.name,
    })


@app.route("/api/save-average", methods=["POST"])
def api_save_average():
    """
    Average all filtered .raw files pixel-by-pixel and save as PNG+SVG to
    {raw_dir}/Saved_2D/{last_stem}_average_{N}files_{timestamp}.png/.svg
    Body: { dir, files: [...], rows, cols, cmap, log, clip, poni (optional) }
    """
    body      = request.get_json(force=True)
    directory = body.get("dir", "").strip()
    files     = body.get("files", [])
    rows      = int(body.get("rows", 1043))
    cols      = int(body.get("cols", 981))
    cmap      = body.get("cmap", "viridis")
    log_scale = str(body.get("log", "true")).lower() == "true"
    clip_pct  = float(body.get("clip", 2.0))
    poni_file = body.get("poni", "").strip()

    if not files:
        return jsonify({"error": "No files specified"}), 400
    d = Path(directory)
    if not d.is_dir():
        return jsonify({"error": f"Directory not found: {directory}"}), 400

    acc     = np.zeros((rows, cols), dtype=np.float64)
    n_ok    = 0
    skipped = []
    for fname in files:
        fp = d / fname
        if not fp.is_file():
            skipped.append(fname); continue
        raw = np.fromfile(fp, dtype=np.int32)
        if raw.size != rows * cols:
            skipped.append(fname); continue
        acc += raw.reshape(rows, cols)
        n_ok += 1

    if n_ok == 0:
        return jsonify({"error": "No valid files could be read"}), 400

    ts        = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    last_stem = Path(files[-1]).stem
    title     = f"Pixel average — {n_ok} files  (last: {Path(files[-1]).name})  [{ts}]"
    rendered  = _render_array(acc / n_ok, rows, cols, cmap, log_scale, clip_pct,
                               title=title, poni_file=poni_file)
    del acc
    gc.collect()

    save_dir  = d / "Saved_2D"
    save_dir.mkdir(exist_ok=True)
    base_name = f"{last_stem}_average_{n_ok}files_{ts}"
    png_path  = save_dir / f"{base_name}.png"
    svg_path  = save_dir / f"{base_name}.svg"
    png_path.write_bytes(base64.b64decode(rendered["png"]))
    svg_path.write_text(rendered["svg"], encoding="utf-8")

    return jsonify({
        "saved":   str(png_path),
        "name":    base_name,
        "png":     png_path.name,
        "svg":     svg_path.name,
        "n_files": n_ok,
        "skipped": skipped,
    })


# ─── Entry point ─────────────────────────────────────────────────────────────

# ── resume the processing loop after a restart (platform audit O1) ────────────
# Every automation used to start ONLY from an operator click and persisted
# nothing, so a 03:00 restart left the platform looking correctly restored — the
# hub even remembered the project folder — while doing nothing at all. Frames
# accumulated, nothing was processed, and every card stayed green.
#
# The saved body is replayed through the SAME endpoint, so there is no second
# copy of the argument parsing to drift out of sync.
_MON_APP = "average"


def _state_root() -> str:
    """Where run-state lives. Several apps leave `_project_root` empty until the
    hub POSTs it, so fall back to the env var the hub also sets — otherwise the
    state silently has nowhere to go."""
    return (_project_root or os.environ.get("SWAXS_PROJECT", "") or "").strip()


def _restore_settings() -> None:
    """Load the operator's LAST auto-average settings unconditionally so the UI can
    show what a run would use after a restart. This restores VALUES only — resuming
    the monitor loop stays behind the resume policy (SWAXS_RESUME). Sets the two-tier
    restart notice. Idempotent — safe to call from import, set_project and the boot."""
    global _LAST_SETTINGS, _AVG_NOTICE
    root = _state_root()
    if not root:
        return
    try:
        # No age cap here: we want to SEE a stale file so we can warn about it
        # rather than silently ignore it (load_monitor would just return None).
        st = load_state(root, f"{_MON_APP}_monitor", honour_no_resume=False)
        if not st or not st.get("running"):
            return          # nothing saved, or the monitor was stopped → no banner
        params = st.get("params") or {}
        age_h = (time.time() - float(st.get("_saved_at", 0) or 0)) / 3600.0
        if params and age_h <= 48.0:
            _LAST_SETTINGS = dict(params)
            _AVG_NOTICE = {
                "level": "restored",
                "message": "Auto-average settings were restored from your last "
                           "session. Review them before starting.",
                "params": ["frames/batch", "interval", "keywords", "q-range"]}
        else:
            _AVG_NOTICE = {
                "level": "lost",
                "message": "Saved auto-average settings could NOT be restored (too "
                           "old or unreadable). The fields show DEFAULTS — set "
                           "frames/batch, interval and keywords before starting.",
                "params": ["frames/batch", "interval", "keywords", "q-range"]}
    except Exception:
        pass


@app.after_request
def _persist_monitor_state(resp):
    try:
        if request.path == "/api/monitor/start" and resp.status_code == 200:
            if (resp.get_json(silent=True) or {}).get("ok", True):
                save_monitor(_state_root(), _MON_APP, True,
                             request.get_json(silent=True) or {})
        elif request.path == "/api/monitor/stop":
            save_monitor(_state_root(), _MON_APP, False)
    except Exception:
        pass
    return resp


def _boot_resume_monitor() -> None:
    time.sleep(2.0)                      # let the hub push the project folder first
    # Restore the displayed settings regardless of whether the loop resumes, so the
    # UI shows what a run would use even when auto-resume is off (the default).
    _restore_settings()
    try:
        params = load_monitor(_state_root(), _MON_APP)
        if not params:
            return
        # N3: mark this as a RESUME. The endpoint is shared with the operator's
        # Start button, and clearing the batch state there is what made a restart
        # re-average the whole night and re-fire file.averaged per batch.
        params = {**params, "resume": True}
        rv = app.test_client().post("/api/monitor/start", json=params)
        body = rv.get_json(silent=True) or {}
        # "Already monitoring" is a SUCCESS for our purposes: the loop is running.
        # Without this a second resume attempt (e.g. the hub re-POSTing the project
        # folder) logged an alarming failure for a perfectly healthy state.
        already = "already" in str(body.get("error", "")).lower()
        if body.get("ok", rv.status_code == 200) or already:
            _avg_emit("♻  auto-processing RESUMED after restart "
                   "(saved settings reused)", "ok")
        else:
            _avg_emit(f"⚠  could not resume auto-processing: {body.get('error')}",
                   "warn")
    except Exception as exc:
        _avg_emit(f"⚠  auto-processing resume failed: {exc}", "warn")


# Restore the displayed settings at import (the hub sets SWAXS_PROJECT in our env),
# so the fields are correct before the first request — a VALUE restore, deliberately
# NOT gated by the monitor-resume policy. set_project / the boot thread refresh it.
_restore_settings()

if os.environ.get("SWAXS_NO_WATCH", "").strip().lower() not in ("1", "true", "yes"):
    threading.Thread(target=_boot_resume_monitor, daemon=True).start()

if __name__ == "__main__":
    import os
    _project_root = os.environ.get("SWAXS_PROJECT", "")
    print("━" * 42)
    print("  SAXS/WAXS Visualization App")
    print("  → http://localhost:5103")
    print("━" * 42)
    app.run(debug=False, port=5103, threaded=True)
