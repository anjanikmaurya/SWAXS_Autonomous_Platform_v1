#!/usr/bin/env python3
"""
reduction/app.py — Reduction & Correction Flask backend (port 5102)
====================================================================
Launch (from the activated venv — see CLAUDE.md; `uv run` is NOT supported here):
    python reduction/app.py

Then open  http://localhost:5102  in any browser.

For multi-day continuous operation use gunicorn instead of the dev server:
    gunicorn -w 1 --threads 8 -b 127.0.0.1:5102 "reduction.app:app"

Routes
------
  GET  /                     → main SPA
  GET  /api/browse           → directory listing for file browser
  POST /api/run              → one-shot processing run (background thread)
  POST /api/run/stop         → request graceful stop of active one-shot run
  GET  /api/stream           → Server-Sent Events — live log
  POST /api/monitor/start    → start continuous file watching
  POST /api/monitor/stop     → stop watching
  GET  /api/monitor/status   → {"monitoring": bool}
  POST /api/retry-failed     → clear per-file failure counts (alias: /api/reset)
  GET  /api/list-dat         → .dat files in a directory
  GET  /api/list-raw         → .raw files in a directory
  GET  /api/dat-data         → q/I/err for one .dat file
  GET  /api/raw-image        → detector image as base64 PNG
  POST /api/save-config      → write config to YAML
  POST /api/load-config      → read config from YAML

Design notes
------------
* The Experiment object (PyFAI integrators) is created ONCE and cached
  globally.  It is reused across all Run Now calls and across all poll
  cycles of the monitor, so PONI files are loaded only once per session.
  The cache is invalidated automatically if the config hash changes.

* Files are processed strictly one at a time.  src.reduction.core
  frees detector arrays after each file; app.py never accumulates results.

* The monitor loop catches per-file exceptions without crashing the loop,
  so a single bad file never stops continuous acquisition.

* matplotlib backend is set once at import time (never inside a handler).
"""

from __future__ import annotations   # allow `X | None` type hints on Python 3.9

import base64
import collections
import gc
import getpass
import hashlib
import io
import json
import logging
import os
import queue
import sys
import threading
import time
import traceback
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import yaml

# ── matplotlib: set backend ONCE at module level ──────────────────────────────
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from flask import (
    send_file,
    Flask, Response, jsonify, render_template,
    request, stream_with_context,
)

# ── sys.path: add project root so src.* imports resolve ──────────────────────
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.plot_lock import locked as _mpl_locked              # noqa: E402  (N14: one pyplot user at a time)
from src.backlog import partition_backlog, describe as describe_backlog  # noqa: E402
from src.favicon import register_favicon               # noqa: E402
from src.reduction import core as reduction_core  # noqa: E402
from src.reduction.process_metadata import CSVMetadataNotFound  # noqa: E402
from src.reduction.csv_wait import decide_csv_wait                # noqa: E402
from src.manifest import (                        # noqa: E402
    update_manifest, add_file_entry, make_provenance, set_project_meta, put_file_entries,
)
from src.runstate import (save_monitor, load_monitor, monitor_alive,      # noqa: E402
                          save_state, load_state)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _current_user(explicit: str | None = None) -> str:
    """
    Determine who is running the reduction. The operator is entered once, in
    the hub (October 2026); see src/operator_id.py for the order:
    explicit value  →  hub's operator in the project manifest  →  SWAXS_USER_ID
    env (exported by the hub)  →  OS login  →  'unknown'.
    """
    from src.operator_id import current_operator
    return current_operator(os.environ.get("SWAXS_PROJECT", "") or None, explicit)


def _record_run_meta(project_root, operator: str, mode: str) -> None:
    """
    Record run/operator metadata in manifest['project_meta'] so the experiment
    captures WHO ran a reduction and WHEN. Appends the operator to the unique
    users list and stamps last_run_by / last_run_at / last_run_app.
    Errors are swallowed so a manifest issue never blocks a run.
    """
    def _mut(m):
        users = list(m.get("project_meta", {}).get("users", []))
        if operator and operator not in users:
            users.append(operator)
        set_project_meta(
            m,
            users        = users,
            last_run_by  = operator,
            last_run_at  = _now_iso(),
            last_run_app = "reduction",
            last_run_mode = mode,
        )

    try:
        update_manifest(project_root, _mut)
    except Exception as exc:
        _emit(f"  [manifest] could not record run metadata: {exc}", "warn")

# ── Event bus (graceful degradation: no crash if hub is down) ─────────────────
try:
    from src.events import EventBusClient as _EventBusClient
    _bus = _EventBusClient("reduction").connect(retry=True)
except Exception:
    _bus = None

app = Flask(__name__)

# Per-app browser-tab icon, from apps.yml — ten apps on ten ports
# otherwise give ten identical tabs. See src/favicon.py.
register_favicon(app, "reduction")
app.config["JSON_SORT_KEYS"] = False
logging.basicConfig(level=logging.WARNING)

# ─────────────────────────────────────────────────────────────────────────────
# SSE state
# ─────────────────────────────────────────────────────────────────────────────

_sse_clients: list = []
_sse_lock    = threading.Lock()
_log_buffer: collections.deque = collections.deque(maxlen=500)


def _emit(msg: str, tag: str = "info"):
    """Push one log line to all connected SSE clients and the replay buffer."""
    item = {"msg": msg, "tag": tag}
    _log_buffer.append(item)
    with _sse_lock:
        for q in list(_sse_clients):
            try:
                q.put_nowait(item)
            except queue.Full:
                pass   # slow client — drop the message


# ─────────────────────────────────────────────────────────────────────────────
# Experiment cache
# ─────────────────────────────────────────────────────────────────────────────
# Keeps PyFAI AzimuthalIntegrators alive across runs/poll cycles.
# Loading PONI files is slow; recreating the Experiment every call
# was the main source of sluggishness.

_exp_lock        = threading.Lock()
_cached_exp      = None   # src.reduction.core.Experiment instance
_cached_exp_hash = None   # md5 of the config that produced it


def _config_hash(config: dict) -> str:
    return hashlib.md5(
        json.dumps(config, sort_keys=True, default=str).encode()
    ).hexdigest()


def _bl_project(experiment=None) -> Path:
    """The project a BL 1-5 run belongs to: the hub's project folder; only without one the parent of the data
    folder (before December 2026 always the latter, so a stale config.yml pointing at another project's data sent
    the 1D files and the manifest there, silently)."""
    root = (os.environ.get("SWAXS_PROJECT", "") or "").strip()
    if root:
        return Path(root)
    return Path(experiment.data_directory).parent if experiment is not None else Path.cwd()


def _with_project_output(config: dict) -> dict:
    """A blank output_directory means <hub project>/1D (the folder every other app reads), not
    <data_directory>/../1D; a config pointing outside the project is said once in the log."""
    root = (os.environ.get("SWAXS_PROJECT", "") or "").strip()
    if not root or not isinstance(config, dict):
        return config
    cfg = dict(config)
    out = (cfg.get("output_directory") or "").strip()
    if not out:
        cfg["output_directory"] = str(Path(root) / "1D")
    try:
        rp = Path(root).resolve()
        for k in ("data_directory", "output_directory"):
            v = (cfg.get(k) or "").strip()
            if v and rp not in Path(v).expanduser().resolve().parents and Path(v).expanduser().resolve() != rp:
                key = f"{k}:{v}:{root}"
                if key not in _outside_noted:
                    _outside_noted.add(key)
                    _emit(f"⚠ config.yml: {k} is outside the hub project ({v}; project {root})"
                          + ("; the 1D files go to the project's 1D folder" if k == "data_directory" and not out else
                             "; check that this config.yml belongs to this project" if k == "output_directory" else ""),
                          "warn")
    except OSError:
        pass
    return cfg


_outside_noted: set = set()


def _get_experiment(config: dict):
    """Return the cached Experiment, creating a new one only if config changed."""
    global _cached_exp, _cached_exp_hash
    config = _with_project_output(config)
    h = _config_hash(config)
    with _exp_lock:
        if _cached_exp is None or _cached_exp_hash != h:
            _emit("Loading PyFAI integrators (first time or config changed)…", "info")
            _cached_exp      = reduction_core.Experiment(config, log_callback=_emit)
            _cached_exp_hash = h
            _emit("Integrators ready.", "ok")
        return _cached_exp


def _invalidate_experiment():
    """Call this when an unrecoverable error has likely corrupted the state."""
    global _cached_exp, _cached_exp_hash
    with _exp_lock:
        _cached_exp      = None
        _cached_exp_hash = None


# ─────────────────────────────────────────────────────────────────────────────
# Monitoring state
# ─────────────────────────────────────────────────────────────────────────────

_processed_files: set = set()
_monitoring           = False
_monitor_thread       = None
# Guards the check-then-set in monitor_start(): two concurrent POSTs (a UI
# click racing the boot-time auto-resume, say) could otherwise both pass the
# "already monitoring" guard before either flips _monitoring, each starting
# its own _loop() thread — two monitors racing over the same _processed_files
# set, each seeing files the other hasn't marked yet and reducing (and
# emitting file.reduced for) the same .raw file twice.
_monitor_start_lock   = threading.Lock()
# Q5: a per-run stop event. Stop used to clear only the shared _monitoring flag,
# so a Start within one poll interval set it again before the old thread woke,
# and the old loop carried on (old settings) beside the new one. Each loop now
# owns its own Event; Stop sets it (also waking the sleep) and a new Start
# never reuses it.
_monitor_stop_event   = threading.Event()
_monitor_project      = [""]       # the hub project the BL 1-5 monitor was started in (O10)
#: How long Start waits for a stopping loop to finish its current file.
_MONITOR_JOIN_S       = 5.0

# ── N1: the processed set must survive a restart ─────────────────────────────
# It used to be memory-only, and find_new_raw_files() filters on nothing else,
# so after a restart every .raw in the tree was "new": every .dat rewritten,
# thousands of manifest writes under the cross-process lock, and the live frames
# starved behind the backlog. Two independent defences, because either alone has
# a hole: the persisted set (fast, exact) and an on-disk output check (works
# even when the state file is missing or the project folder moved).
_PROCESSED_STATE = "reduction_processed"
_processed_lock  = threading.Lock()


def _save_processed() -> None:
    """Persist the processed set. Paths are stored RELATIVE to the project root
    where possible, so a remounted or copied project still recognises its own
    work. Never raises — bookkeeping must not stop a reduction."""
    root = _state_root()
    if not root:
        return
    try:
        rp = Path(root)
        rel = []
        with _processed_lock:
            for f in _processed_files:
                try:
                    rel.append(str(Path(f).resolve().relative_to(rp.resolve())))
                except Exception:
                    rel.append(str(f))          # outside the project: keep absolute
        save_state(root, _PROCESSED_STATE, {"files": sorted(rel)})
    except Exception as exc:
        _emit(f"  [state] could not save the processed list: {exc}", "warn")


def _load_processed() -> None:
    """Restore the processed set at startup, re-absolutising relative entries."""
    root = _state_root()
    if not root:
        return
    try:
        # This almost always restores NOTHING, and that is by design — it is
        # also the mechanism behind "restarting re-reduces the whole folder".
        #
        # load_state() defaults to honour_no_resume=True, and
        # src/runstate.resume_disabled() is True unless SWAXS_RESUME=1, because
        # the platform starts fresh on every restart (Sept 2026). So on a normal
        # restart the processed set comes back EMPTY, every .raw in the tree
        # looks new, and the only thing standing between the operator and a full
        # re-reduction is the mtime check in _already_reduced() — which any
        # re-stamping of the raw files defeats.
        #
        # That is why the real defence is _seed_processed_from_disk() at Start,
        # which reads the OUTPUT folder rather than a memo that resume policy is
        # allowed to throw away. This call is the fast path for the opt-in
        # resume case, not the guarantee.
        st = load_state(root, _PROCESSED_STATE) or {}
        rp = Path(root)
        restored = set()
        for f in st.get("files") or []:
            pth = Path(f)
            restored.add(str(pth if pth.is_absolute() else (rp / pth)))
        if restored:
            with _processed_lock:
                _processed_files.update(restored)
            _emit(f"  [state] {len(restored)} already-reduced frame(s) remembered "
                  f"from the previous session", "info")
    except Exception as exc:
        _emit(f"  [state] could not load the processed list: {exc}", "warn")


# A .raw that is still being written by the detector must not be reduced (a
# truncated frame either raises or, worse, integrates to garbage); wait until
# its mtime has been stable for a moment. A file that keeps failing must not
# be retried every poll for the rest of the beamtime — give up after a few
# tries and say so once. Counts are in-memory: a restart gets a fresh chance.
_SETTLE_S      = 2.0
_MAX_FAILURES  = 3
_fail_counts: dict[str, int] = {}

#: One-element list so the monitor loop can flip it without a `global`. Reset on
#: every monitor start, so each run says once — and only once — how much of the
#: folder it is skipping.
_skip_note_shown = [False]

# ── CSV-race defence ──────────────────────────────────────────────────────────
# The metadata CSV for an acquisition is written when the acquisition
# COMPLETES, but .raw frames land throughout it — a missing CSV is normal for
# every frame of a run still in progress. Tracked per filename PREFIX (the
# same keyword _parse_raw_kw_idx already derives, e.g.
# "Run9_r003_sample_scan1"), not per file: it's the prefix's arrivals that show
# whether the acquisition is still alive, not any one stuck frame's. In-memory
# like _fail_counts — a restart gets a fresh chance.
_prefix_last_seen: dict[str, float] = {}


def _note_prefix_activity(raws: list[Path]) -> None:
    """Record the newest .raw mtime seen so far for each raw's filename prefix.
    Called on every poll with every not-yet-processed .raw currently on disk
    (before settle/already-reduced filtering) — the broadest available signal
    of "is this acquisition still producing frames."""
    for raw in raws:
        kw, _idx = _parse_raw_kw_idx(raw)
        try:
            mtime = raw.stat().st_mtime
        except OSError:
            continue
        if mtime > _prefix_last_seen.get(kw, 0.0):
            _prefix_last_seen[kw] = mtime


def _ready_to_reduce(raw: Path) -> bool:
    if _fail_counts.get(str(raw), 0) >= _MAX_FAILURES:
        return False
    try:
        return (time.time() - raw.stat().st_mtime) >= _SETTLE_S
    except OSError:
        return False        # vanished between glob and stat — pick it up next cycle


def _note_failure(raw: Path) -> bool:
    """Record one failure for `raw`. Returns True exactly on the call that
    crosses the permanent-skip threshold, so the caller emits the
    "permanently skipped" event exactly once."""
    n = _fail_counts.get(str(raw), 0) + 1
    _fail_counts[str(raw)] = n
    if n == _MAX_FAILURES:
        _emit(f"  ⏭  {raw.name}: failed {n}× — skipping until restart or "
              f"“Retry failed”", "warn")
        return True
    return False


def _publish_permanent_skip(raw: Path, detector: str, keyword: str) -> None:
    """Emit ``file.skipped`` the moment a frame is given up on for good — the
    signal that tells the watchdog an average gate for this recipe/lane will
    never fill, instead of leaving it to guess from a timeout."""
    if _bus is None:
        return
    try:
        _bus.emit_file_skipped(str(raw), keyword=keyword, detector=detector,
                                n_failures=_MAX_FAILURES)
    except Exception:
        pass


def _raw_detector(raw_path) -> str | None:
    """"SAXS" / "WAXS" for a .raw, from its folder, the same way
    ``reduction_core.find_new_raw_files`` classifies it (``**/SAXS/**`` vs
    ``**/WAXS/**``). The innermost matching folder wins. None when the path
    names neither."""
    for part in reversed(Path(raw_path).parent.parts):
        if part.upper() in ("SAXS", "WAXS"):
            return part.upper()
    return None


def _already_reduced(raw_path, out_root, prefixes=(), detector=None) -> bool:
    """True when this .raw already has a NEWER .dat on disk.

    The second defence, and the one that works with no saved state at all — it
    is what keeps reduction from re-reducing a folder when the processed-set is
    missing (a fresh clone, a two-laptop move). A .raw modified
    after its .dat (a re-acquisition, a corrected frame) is correctly treated
    as new again.

    ``prefixes`` must carry ``saxs_filename_prefix`` / ``waxs_filename_prefix``
    from config.yml. ``Experiment._make_output_path`` STRIPS a configured
    prefix from the output stem (src/reduction/core.py), so with a prefix set
    the output is ``{stem-without-prefix}_SAXS.dat`` while this glob looked for
    ``{stem-with-prefix}*.dat`` — it matched nothing, the check always returned
    False, and the only defence against reprocessing the folder was silently
    inoperative on exactly the setups that configure a prefix.

    Q3 (Oct 2026): only THIS raw's detector folder is consulted, and only the
    exact output name ``{stem}_{DET}.dat`` counts. It used to glob
    ``{stem}*.dat`` in both SAXS/ and WAXS/Reduction, so with prefixes stripped
    (both detectors then share a stem) whichever detector finished first marked
    the other's frame as done, and that frame was never reduced. A ``{stem}*``
    glob also let ``scan1_0001`` match ``scan1_00010_SAXS.dat``.
    ``detector`` overrides the folder-derived one (``_raw_detector``).
    """
    try:
        raw = Path(raw_path)
        stem = raw.name
        for suffix in (".raw", ".tif", ".tiff", ".cbf", ".edf"):
            if stem.lower().endswith(suffix):
                stem = stem[: -len(suffix)]
                break
        # Try the name as-is and with each configured prefix stripped, because
        # the output may have been written either way.
        stems = {stem}
        for p in prefixes:
            if p and stem.startswith(p):
                stems.add(stem[len(p):])
        det = (detector or "").upper() or _raw_detector(raw)
        dets = (det,) if det in ("SAXS", "WAXS") else ("SAXS", "WAXS")
        raw_mtime = raw.stat().st_mtime
        for det in dets:
            d = Path(out_root) / det / "Reduction"
            if not d.is_dir():
                continue
            for s in stems:
                cand = d / f"{s}_{det}.dat"
                if cand.is_file() and cand.stat().st_mtime >= raw_mtime:
                    return True
        return False
    except Exception:
        return False        # never let the check itself skip a frame


def _seed_processed_from_disk(config, out_root, *, now=None) -> str:
    """Mark everything already sitting in the folder as done, so pressing Start
    begins a NEW run rather than re-running the folder.

    This is the default, and the reason it cannot be left to
    ``_already_reduced`` alone: that check compares mtimes, so anything that
    re-stamps the .raw files — an SFTP pull, a two-laptop sync (SYNC.md), a
    restore from backup, `cp` without `-p` — makes the whole back-catalogue
    look newer than its own .dat output and the folder is reduced from scratch.
    The operator sees a fresh run stall for minutes to hours behind work that
    was already done, which is exactly the failure ``src/backlog.py`` exists to
    prevent for the other three monitors.

    So: enumerate the folder at Start and apply the shared rule — output on
    disk, or no output but older than the crash-gap window, counts as done;
    anything newer than the window is left alone, because it may be a frame
    that landed just before the last crash. Reducing the back-catalogue anyway
    is still available, but it is now something the operator asks for
    (``reprocess_existing``), not something a restart decides for them.

    Returns the one-line operator note, or "" when there was nothing to skip.
    """
    prefixes = reduction_core.effective_prefixes(config)
    try:
        saxs_all, waxs_all = reduction_core.find_new_raw_files(config, set())
    except Exception as exc:
        _emit(f"  [seed] could not list the folder ({exc}) — falling back to "
              f"the per-file .dat check", "warn")
        return ""

    candidates = []
    det_of = {}
    for det, files in (("SAXS", saxs_all), ("WAXS", waxs_all)):
        for f in files:
            det_of[str(f)] = det
            try:
                candidates.append((f, Path(f).stat().st_mtime))
            except OSError:
                candidates.append((f, 0.0))

    done, todo = partition_backlog(
        candidates,
        has_output=lambda f: _already_reduced(f, out_root, prefixes,
                                              detector=det_of.get(str(f))),
        now=time.time() if now is None else now,
    )
    if done:
        with _processed_lock:
            _processed_files.update(str(f) for f in done)
    return describe_backlog(done, todo, "frame")


# Stop event for one-shot /api/run calls.
# Cleared at the start of every new run; set by /api/run/stop.
_run_stop_event = threading.Event()

# ── N2 ───────────────────────────────────────────────────────────────────────
# Serialises one-shot runs against each other. (Runs are serialised against the
# MONITOR by refusing outright — see /api/run.) Held for the lifetime of the
# worker thread, so it is a flag rather than a `with` block around the request.
_run_active = False
_run_active_lock = threading.Lock()


class _run_lock_guard:
    """Claim the one-shot-run slot. `with _run_lock_guard() as got:` is False
    when another run already holds it."""

    def __enter__(self) -> bool:
        global _run_active
        with _run_active_lock:
            if _run_active:
                return False
            _run_active = True
            return True

    def __exit__(self, *exc) -> bool:
        return False        # the WORKER releases it, not the request


def _release_run_slot() -> None:
    global _run_active
    with _run_active_lock:
        _run_active = False

# ─────────────────────────────────────────────────────────────────────────────
# Image rendering: thread pool + LRU cache
# ─────────────────────────────────────────────────────────────────────────────

_render_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="img-render")
_img_cache: collections.OrderedDict = collections.OrderedDict()
_IMG_CACHE_MAX = 30


@_mpl_locked
def _render_image(file_path: str, rows: int, cols: int,
                  cmap: str, log_scale: bool, clip_pct: float) -> dict:
    """Render a .raw file to base64 PNG.  Runs in the thread pool."""
    data = np.fromfile(file_path, dtype=np.int32)
    if data.size != rows * cols:
        return {"error": (
            f"File has {data.size} values but {rows}×{cols}={rows*cols} expected."
        )}
    data = data.reshape(rows, cols)

    disp = data.astype(float)
    if log_scale:
        disp   = np.where(disp > 0, np.log10(disp), np.nan)
        clabel = "log₁₀(counts)"
    else:
        clabel = "counts"

    lo = np.nanpercentile(disp, clip_pct)
    hi = np.nanpercentile(disp, 100 - clip_pct)

    fig, ax = plt.subplots(figsize=(7, 5.5), dpi=100)
    im = ax.imshow(disp, aspect="auto", cmap=cmap, origin="lower",
                   interpolation="nearest", vmin=lo, vmax=hi)
    fig.colorbar(im, ax=ax, label=clabel, shrink=0.88)
    ax.set_title(Path(file_path).name, fontsize=9)
    ax.set_xlabel("Pixel column")
    ax.set_ylabel("Pixel row")
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    img_b64 = base64.b64encode(buf.read()).decode()
    del buf

    result = {
        "image": img_b64,
        "shape": [rows, cols],
        "min":   int(data.min()),
        "max":   int(data.max()),
        "mean":  round(float(data.mean()), 2),
    }
    del data, disp
    gc.collect()
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Event bus + manifest helpers
# ─────────────────────────────────────────────────────────────────────────────

def _parse_raw_kw_idx(raw_path: Path) -> tuple:
    """
    Extract (keyword, scan_idx) from a raw file stem.
    e.g.  BSA_10mg_001.raw  →  keyword='BSA_10mg', scan_idx=1
    Falls back to (full_stem, 0) if the stem doesn't end with digits.
    """
    stem  = raw_path.stem            # strip .raw
    parts = stem.rsplit("_", 1)
    if len(parts) == 2 and parts[1].isdigit():
        return parts[0], int(parts[1])
    return stem, 0


def _register_reduced(result: dict, raw_path: Path, detector: str,
                      experiment, config: dict, user: str = "") -> None:
    """
    Called after each successful file reduction.
    1. Emits a ``file.reduced`` event on the hub event bus.
    2. Registers the output .dat in manifest.json (v2 schema).

    All errors are caught locally so that a bad manifest write never
    interrupts the reduction pipeline.
    """
    kw, scan_idx = _parse_raw_kw_idx(raw_path)
    out_path = (experiment.output_dir_1d
                / detector.upper() / "Reduction"
                / result["filename"])

    # ── 1. Event bus ────────────────────────────────────────────────────────
    if _bus is not None:
        try:
            _bus.emit_file_reduced(
                str(out_path),
                keyword  = kw,
                scan_idx = scan_idx,
                detector = detector,
            )
        except Exception:
            pass

    # ── 2. Manifest (locked read-modify-write — safe across apps) ────────────
    try:
        project_root = _bl_project(experiment)
        prov = make_provenance(
            "reduction",
            input_files = [raw_path],
            user = user,
            config = {
                k: config[k] for k in
                ("npt_radial", "error_model", "mode", "compound", "normalization",
                 "absolute_calibration_factor", "unit")
                if k in config
            },
        )
        corr = result.get("corrections", {})
        put_file_entries(project_root, [dict(                     # O3: this one row only
            path          = out_path,
            stage         = "reduced",
            detector      = detector,
            keyword       = kw,
            scan_idx      = scan_idx,
            metadata      = {k: float(v) for k, v in corr.items()
                             if isinstance(v, (int, float))},
            provenance    = prov,
        )])
    except Exception as exc:
        _emit(f"  [manifest] write error: {exc}", "warn")


def _bl15_post(experiment) -> None:
    """BL 1-5 steps 7-9 (config.yml bl15.post.enabled): one curve per measurement, background,
    units, SAXS + WAXS. Never stops the reduction."""
    try:
        if not ((experiment.bl or {}).get("post") or {}).get("enabled"):
            return
        from src.reduction.bl15 import post as bl15_post
        bl15_post.run(experiment, _bl_project(experiment), log=_emit)
    except Exception as exc:                                           # noqa: BLE001
        _emit(f"  ⚠ steps 7-9 skipped this pass: {exc}", "warn")


def _process_one_raw(f: Path, detector: str, experiment, config: dict,
                      operator: str, interval: float) -> None:
    """Process one already-vetted .raw file: reduce it, or classify and
    record the failure. Shared by the SAXS and WAXS legs of _loop() (also the
    unit of work the tests drive directly, with no Flask app running).

    A missing CSV (CSVMetadataNotFound) is checked against decide_csv_wait
    before it is allowed to count against the file's strike budget — while
    its filename prefix is still producing new frames, the acquisition (and
    its CSV) is presumably still running, and "no CSV yet" is not a failure.
    Every other exception (a genuinely corrupt frame, a bad CSV row, …)
    counts immediately, exactly as before.
    """
    kw, _idx = _parse_raw_kw_idx(f)
    process_fn = (experiment.process_saxs_file if detector == "saxs"
                  else experiment.process_waxs_file)
    try:
        result = process_fn(f)   # frees arrays inside
        with _processed_lock:
            _processed_files.add(str(f))
        _emit(reduction_core._fmt_result_line(result), "ok")
        _register_reduced(result, f, detector, experiment, config, operator)
        return
    except reduction_core.FrameRejected:
        # BL 1-5 step 3 (no beam) or a dark scan: logged by the reduction; done, never retried
        with _processed_lock:
            _processed_files.add(str(f))
        experiment.retire_output(f, detector.upper())
        return
    except CSVMetadataNotFound as e:
        if decide_csv_wait(_prefix_last_seen.get(kw), time.time(), interval) == "wait":
            _emit(f"  ⏳ {f.name}: {e} — '{kw}' may still be acquiring, waiting", "info")
            return
        _emit(f"  ✗  {f.name}: {e}", "error")
    except Exception as e:
        _emit(f"  ✗  {f.name}: {e}", "error")
    if _note_failure(f):   # single bad file — log, continue, give up after N tries
        _publish_permanent_skip(f, detector, kw)


# ─────────────────────────────────────────────────────────────────────────────
# Routes — pages
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "app": "reduction"})


@app.route("/api/set_project", methods=["POST"])
def set_project():
    """Accept project root from hub; no-op if reduction manages its own config."""
    body = request.get_json(force=True)
    project = body.get("path", "").strip()
    if project:
        old = os.environ.get("SWAXS_PROJECT", "")
        os.environ["SWAXS_PROJECT"] = project
        # SAXSpoint: a watch belongs to its project; never keep writing into the old one
        spw = globals().get("_sp_watcher")
        if spw is not None and spw.alive and Path(spw.project_root).resolve() != Path(project).resolve():
            spw.stop()
            _emit(f"■ SAXSpoint watch stopping (after its current measurement): the hub project changed from {old} to {project}", "warn")

            def _then_resume():
                spw.stop(wait=600)                           # let the current measurement finish
                globals().get("_boot_resume_saxspoint", lambda: None)()
            threading.Thread(target=_then_resume, daemon=True).start()
        # BL 1-5 (O10): the monitor's config, data folder and outputs belong to the project it was started in;
        # keeping it running after a project switch wrote into the old folder while the hub showed the new one
        global _monitoring
        mp = _monitor_project[0]
        if monitor_alive(_monitoring, _monitor_thread) and mp and Path(mp).resolve() != Path(project).resolve():
            _monitoring = False
            _monitor_stop_event.set()
            _emit(f"■ BL 1-5 monitor stopped (after its current file): the hub project changed from {mp} to {project}. "
                  "Load the new project's config.yml and press Start.", "warn")
    return jsonify({"ok": True})


@app.route("/api/project")
def api_project():
    """Current project root (set by the hub) — used by the UI to auto-fill paths."""
    return jsonify({"project_root": os.environ.get("SWAXS_PROJECT", "")})


@app.route("/")
def index():
    return render_template("index.html")


# ─────────────────────────────────────────────────────────────────────────────
# Routes — file browser
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/browse")
def browse():
    requested = request.args.get("path", str(Path.home()))
    try:
        p = Path(requested).expanduser().resolve()
        if not p.is_dir():
            p = p.parent if p.parent.is_dir() else Path.home()

        def _safe(items):
            return sorted(
                [x.name for x in items
                 if not x.name.startswith(".") and x.exists()],
                key=str.lower,
            )

        return jsonify({
            "path":   str(p),
            "parent": str(p.parent) if p != p.parent else None,
            "dirs":   _safe(x for x in p.iterdir() if x.is_dir()),
            "files":  _safe(x for x in p.iterdir() if x.is_file()),
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# Routes — pipeline control
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/run", methods=["POST"])
def run():
    """One-shot run: find all new files, process one at a time, stream progress."""
    config = request.json or {}
    if not config:
        return jsonify({"ok": False, "error": "No config provided"}), 400

    # ── N2: never run concurrently with the monitor ──────────────────────────
    # Both paths call _get_experiment(), which returns the SAME cached
    # Experiment — hence the same pyFAI AzimuthalIntegrator, whose contract is
    # single-threaded — and both write then replace() the same `.part`. An
    # interleave publishes a truncated `.dat` atomically, so it looks complete
    # to every downstream size/mtime check and is consumed as real data.
    # Refusing is the honest answer: the monitor is already processing new
    # files, so a one-shot run has nothing to add.
    # Check-and-claim under the monitor's start lock, so a Start racing this
    # request cannot slip in between the two (Q6).
    if not _monitor_start_lock.acquire(timeout=5):
        return jsonify({"ok": False, "error": "Monitor start in progress"}), 409
    try:
        if monitor_alive(_monitoring, _monitor_thread) or (
                _monitor_thread is not None and _monitor_thread.is_alive()):
            return jsonify({
                "ok": False,
                "error": ("The file monitor is running (or still stopping): it "
                          "is already reducing new files. Stop monitoring first "
                          "if you need a one-shot run."),
            }), 409
        with _run_lock_guard() as got:
            if not got:
                return jsonify({"ok": False,
                                "error": "A one-shot run is already in progress."}), 409
    finally:
        _monitor_start_lock.release()

    # Operator is metadata, not an Experiment parameter — pop it BEFORE the
    # config is hashed/cached so changing operator never reloads PyFAI. (user capture)
    operator = _current_user(config.pop("operator", None))

    # Clear any previous stop request before starting a fresh run
    _run_stop_event.clear()

    def _worker():
        try:
            _emit("=" * 56, "header")
            _emit("▶  Processing run started", "header")
            _emit(f"   Operator: {operator}   ·   {_now_iso()}", "info")
            _emit("=" * 56, "header")

            # Reuse cached integrators
            try:
                experiment = _get_experiment(config)
            except Exception as e:
                _emit(f"Failed to load integrators: {e}", "error")
                _emit("__RUN_DONE__", "sentinel")
                return

            # Record who ran this and when, into the manifest project metadata.
            _record_run_meta(_bl_project(experiment), operator, "run")

            counts = reduction_core.run_pipeline(
                config,
                log_callback      = _emit,
                processed_files   = _processed_files,
                processed_lock    = _processed_lock,     # Q6
                experiment        = experiment,          # pass cached — not reloaded
                stop_event        = _run_stop_event,     # allows graceful mid-run stop
                file_done_callback = lambda result, raw_path, det: (
                    _register_reduced(result, raw_path, det, experiment, config, operator)
                ),
            )
            if not counts.get("stopped"):
                _bl15_post(experiment)
            if counts.get("stopped"):
                _emit(
                    f"\n⏹  Run stopped by user — "
                    f"{counts['saxs_count']} SAXS + {counts['waxs_count']} WAXS processed",
                    "warn",
                )
            else:
                _emit(
                    f"\n✓  Done — {counts['saxs_count']} SAXS + "
                    f"{counts['waxs_count']} WAXS files processed",
                    "ok",
                )
        except Exception:
            _emit(traceback.format_exc(), "error")
            _invalidate_experiment()           # stale state — force reload next run
        finally:
            _release_run_slot()                # N2: free the slot for the next run
            _emit("__RUN_DONE__", "sentinel")

    threading.Thread(target=_worker, daemon=True).start()
    return jsonify({"ok": True})


@app.route("/api/bl15/scans", methods=["POST"])
def api_bl15_scans():
    """Step 1: the scans of the data folder by role, each with the dark and empty beam it would use."""
    from src.reduction.bl15 import scans as bl15_scans
    cfg = request.get_json(force=True) or {}
    bl = reduction_core.bl15_settings(cfg)
    data = Path(str(cfg.get("data_directory") or "")).expanduser()
    if not data.is_dir():
        return jsonify({"ok": False, "error": f"data folder not found: {data}"})
    idx = bl15_scans.ScanIndex(data, bl["roles"], bl["columns"])
    rows, counts = [], {}
    for sc in idx.scans():
        counts[sc.role] = counts.get(sc.role, 0) + 1
        if sc.role == "dark":
            continue
        d = idx.dark_for(sc)
        e = idx.empty_for(sc) if sc.role != "empty" else None
        rows.append({"scan": sc.name.stem, "sample": sc.name.sample, "role": sc.role,
                     "frames": 0 if sc.i0 is None else int(len(sc.i0)),
                     "dark": d[2] if d else None, "empty": e[1] if e else None,
                     "missing": [c for c, v in (("time", sc.t), ("i0", sc.i0), ("bstop", sc.bstop)) if v is None]})
    return jsonify({"ok": True, "counts": counts, "scans": rows[:500], "n": len(rows)})


@app.route("/api/bl15/inspect", methods=["POST"])
def api_bl15_inspect():
    """The BL 1-5 Inspect tab: every measurement with reduced frames. Body: the page's config."""
    from src.reduction.bl15 import inspect as bl15_inspect
    try:
        exp = _get_experiment(request.get_json(force=True) or {})
        return jsonify({"ok": True, "samples": bl15_inspect.index(exp)})
    except Exception as exc:                                           # noqa: BLE001
        return jsonify({"ok": False, "error": str(exc)})


@app.route("/api/bl15/inspect/sample", methods=["POST"])
def api_bl15_inspect_sample():
    """Everything about one measurement. Body {config, sample, exclude (optional: a preview without
    these frames)}."""
    from src.reduction.bl15 import inspect as bl15_inspect
    try:
        b = request.get_json(force=True) or {}
        exp = _get_experiment(b.get("config") or {})
        return jsonify({"ok": True, **bl15_inspect.sample_view(exp, _bl_project(exp), b["sample"],
                                                                exclude=b.get("exclude"))})
    except Exception as exc:                                           # noqa: BLE001
        return jsonify({"ok": False, "error": str(exc)})


@app.route("/api/bl15/inspect/exclude", methods=["POST"])
def api_bl15_inspect_exclude():
    """Leave frames of one measurement out of steps 7-9 (an empty list uses them all again).
    Body {config, sample, frames: [...], reason}."""
    from src.reduction.bl15 import inspect as bl15_inspect
    try:
        b = request.get_json(force=True) or {}
        exp = _get_experiment(b.get("config") or {})
        d = bl15_inspect.set_exclusions(_bl_project(exp), b["sample"], b.get("frames") or [], b.get("reason", ""))
        return jsonify({"ok": True, "exclusions": d.get(b["sample"]) or {}})
    except Exception as exc:                                           # noqa: BLE001
        return jsonify({"ok": False, "error": str(exc)})


@app.route("/api/bl15/inspect/file")
def api_bl15_inspect_file():
    """An image the BL 1-5 reduction wrote, inside its output folder only."""
    exp = _cached_exp
    if exp is None:
        return jsonify({"ok": False, "error": "no reduction loaded"}), 404
    root = Path(exp.output_dir_1d).resolve()
    p = (root / request.args.get("rel", "")).resolve()
    if root not in p.parents or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".svg") or not p.is_file():
        return jsonify({"ok": False, "error": "not found"}), 404
    return send_file(str(p))


@app.route("/api/bl15/abscheck", methods=["POST"])
def api_bl15_abscheck():
    """Step 8: K from water or glassy carbon measured in the run. Body {config, kind: water|gc, standard,
    empty, thickness_mm, temp_C, certified, expected}."""
    from src.reduction.bl15 import abscheck as bl15_abscheck
    try:
        b = request.get_json(force=True) or {}
        exp = _get_experiment(b.get("config") or {})
        r = bl15_abscheck.k_from_standard(exp, _bl_project(exp), b.get("kind", "water"),
                                          b["standard"], b["empty"], float(b.get("thickness_mm") or 0),
                                          float(b.get("temp_C") or 20), b.get("certified") or "",
                                          expected=float(b["expected"]) if b.get("expected") else None)
        return jsonify({"ok": True, **r})
    except Exception as exc:                                           # noqa: BLE001
        return jsonify({"ok": False, "error": str(exc)})


@app.route("/api/bl15/qcheck", methods=["POST"])
def api_bl15_qcheck():
    """Step 4: the ring positions of every measured standard (AgBeh, LaB6, Si) against their known q."""
    from src.reduction.bl15 import qcheck as bl15_qcheck
    cfg = request.get_json(force=True) or {}
    try:
        exp = _get_experiment(cfg)
    except Exception as exc:                                           # noqa: BLE001
        return jsonify({"ok": False, "error": str(exc)})
    if exp.scan_index is None:
        return jsonify({"ok": False, "error": "the q check reads the scan CSVs (metadata format csv)"})
    limit = float(((exp.bl or {}).get("q_check_pct")) or 0.5)
    res = bl15_qcheck.check_run(exp.output_dir_1d, exp.scan_index, exp.unit, limit)
    return jsonify({"ok": True, "limit_pct": limit, "results": res})


@app.route("/api/run/stop", methods=["POST"])
def run_stop():
    """
    Request a graceful stop of the currently active one-shot run.
    The pipeline finishes the file it is currently processing, then halts.
    Has no effect if no run is active.
    """
    _run_stop_event.set()
    _emit("⏹  Stop requested — finishing current file then halting…", "warn")
    return jsonify({"ok": True})

def _stale_monitor_notice() -> None:
    """The previous worker thread is gone but its flag was still set. Say so —
    silently taking over would hide the fact that processing had stopped."""
    try:
        _emit("⚠  the previous monitor thread had died (its status still said "
              "running) — taking over with the new settings", "warn")
    except Exception:
        pass



@app.route("/api/monitor/start", methods=["POST"])
def monitor_start():
    global _monitoring, _monitor_thread, _monitor_stop_event
    # The alive-check, the _monitoring flag, and starting the thread must be
    # one atomic step — two concurrent POSTs (e.g. a UI click racing the
    # boot-time auto-resume) could otherwise both see "not running" and each
    # start its own _loop() thread, both racing over _processed_files.
    if not _monitor_start_lock.acquire(timeout=5):
        return jsonify({"ok": False, "error": "Monitor start already in progress"}), 409
    try:
        # Refuse only if the worker is ACTUALLY alive. A bare flag check meant
        # that a monitor whose thread had died reported "Already monitoring"
        # forever, so the app could never be restarted from the UI
        # (src/runstate.monitor_alive).
        if monitor_alive(_monitoring, _monitor_thread):
            return jsonify({"ok": False, "error": "Already monitoring"})
        _spw = globals().get("_sp_watcher")
        if _spw is not None and _spw.alive:
            return jsonify({"ok": False, "error": "the SAXSpoint 700 watcher is running: stop it first"})
        # Q6: a one-shot Run now shares the cached Experiment (single-threaded
        # pyFAI integrator) and the same `.part` files. /api/run already refuses
        # while Watch runs; this is the other direction.
        with _run_active_lock:
            run_busy = _run_active
        if run_busy:
            return jsonify({
                "ok": False,
                "error": ("A one-shot run (Run now) is in progress. Wait for it to "
                          "finish, or stop it, before starting the monitor."),
            }), 409
        # Q5: Stop was pressed but the old loop is still finishing a file.
        # Give it a moment; if it is still going, refuse rather than run two.
        if _monitor_thread is not None and _monitor_thread.is_alive():
            _monitor_stop_event.set()
            _monitor_thread.join(timeout=_MONITOR_JOIN_S)
            if _monitor_thread.is_alive():
                return jsonify({
                    "ok": False,
                    "error": ("The previous monitor is still finishing its current "
                              "file. Try Start again in a few seconds."),
                }), 409
        if _monitoring:
            _stale_monitor_notice()

        data     = request.json or {}
        config   = data.get("config", {})
        interval = max(int(data.get("interval", 10)), 1)
        operator = _current_user(data.get("operator") or config.pop("operator", None))
        # Reducing what is ALREADY in the folder is opt-in (Sept 2026). Pressing
        # Start means "begin a new run", not "redo the folder" — see
        # _seed_processed_from_disk for why the mtime check alone was not enough.
        reprocess = bool(data.get("reprocess_existing", False))

        if not config:
            return jsonify({"ok": False, "error": "No config provided"}), 400

        stop_ev = threading.Event()        # Q5: this run's own stop signal
        _monitor_stop_event = stop_ev
        _monitor_project[0] = (os.environ.get("SWAXS_PROJECT", "") or "").strip()
        _monitoring = True
        _skip_note_shown[0] = False      # say it once per run, not once per process
        _emit(f"👁  Monitoring started — checking every {interval} s  ·  Operator: {operator}", "ok")
        if reprocess:
            # Loud, because this is the expensive path and the one that starves
            # live frames behind the back-catalogue.
            with _processed_lock:
                _processed_files.clear()
            _save_processed()
            _emit("♻  Reprocess existing frames is ON — every frame in the folder "
                  "will be reduced again, oldest first. New frames wait behind it.",
                  "warn")

        def _loop():
            """
            Continuous monitor loop designed to run for days without crashing.

            Key properties:
            - Experiment created ONCE at loop start, reused every poll cycle.
            - Files processed strictly one at a time.
            - Per-file exceptions are caught and logged; the loop continues.
            - If the Experiment itself fails, it is recreated on the next cycle
              (with exponential back-off to avoid rapid retry storms).
            - gc.collect() is called after every file and every poll cycle.
            """
            experiment    = None
            backoff       = interval   # seconds to wait after a setup error
            MAX_BACKOFF   = 300        # cap at 5 minutes
            seeded        = reprocess  # nothing to seed when redoing the folder

            def _live() -> bool:
                return _monitoring and not stop_ev.is_set()

            while _live():
                # ── Ensure we have a working Experiment ──────────────────────
                if experiment is None:
                    try:
                        experiment = _get_experiment(config)
                        backoff = interval   # reset back-off on success
                        _record_run_meta(_bl_project(experiment), operator, "monitor")
                    except Exception as e:
                        _emit(f"⚠  Cannot load integrators: {e}", "error")
                        _emit(f"   Retrying in {backoff} s…", "warn")
                        stop_ev.wait(backoff)
                        backoff = min(backoff * 2, MAX_BACKOFF)
                        continue

                # ── Claim the existing folder as done, once per run ──────────
                # Deliberately here and not in monitor_start: the output root
                # comes off the Experiment, and building one loads the
                # integrators, which must not block the POST.
                if not seeded:
                    seeded = True
                    try:
                        note = _seed_processed_from_disk(
                            config, experiment.output_dir_1d)
                        if note:
                            _skip_note_shown[0] = True   # already said it
                            _emit(f"  ↪ {note}", "ok")
                            _emit("     Tick “Reprocess existing frames” before "
                                  "starting if you want them reduced again.", "info")
                            _save_processed()
                    except Exception as exc:
                        _emit(f"  [seed] skipped ({exc}) — relying on the "
                              f"per-file .dat check", "warn")

                # ── Scan for new files ────────────────────────────────────────
                try:
                    saxs_new, waxs_new = reduction_core.find_new_raw_files(
                        config, _processed_files
                    )
                except Exception as e:
                    _emit(f"⚠  File scan error: {e}", "error")
                    stop_ev.wait(interval)
                    continue

                # Record prefix activity from the RAW scan, before any settle/
                # already-reduced filtering below — this is the broadest signal
                # of "is this acquisition still producing frames" available.
                _note_prefix_activity(saxs_new + waxs_new)

                # Second defence against re-reducing the whole experiment when the
                # persisted processed-set is missing/unreadable at boot (fresh clone,
                # two-laptop move, deleted state dir): skip any .raw whose .dat is
                # already newer on disk. `_already_reduced` existed and was unit-tested
                # but was never wired into the live pipeline.
                _out_root = experiment.output_dir_1d
                _prefixes = (experiment.saxs_prefix, experiment.waxs_prefix)
                _n_before = len(saxs_new) + len(waxs_new)
                # …unless the operator explicitly asked to redo the folder, in
                # which case a newer .dat is exactly what they want overwritten.
                # Q3: each list is checked against its OWN detector's output.
                _done_saxs = (lambda f: False) if reprocess else \
                        (lambda f: _already_reduced(f, _out_root, _prefixes,
                                                    detector="SAXS"))
                _done_waxs = (lambda f: False) if reprocess else \
                        (lambda f: _already_reduced(f, _out_root, _prefixes,
                                                    detector="WAXS"))
                saxs_new = [f for f in saxs_new
                            if not _done_saxs(f) and _ready_to_reduce(f)]
                waxs_new = [f for f in waxs_new
                            if not _done_waxs(f) and _ready_to_reduce(f)]

                # Say so ONCE, the first time a folder with previous work in it
                # is skipped. Silence here is what made "started a run, nothing
                # happens for ten minutes" impossible to tell apart from a hang.
                _n_skipped = _n_before - len(saxs_new) - len(waxs_new)
                if _n_skipped > 0 and not _skip_note_shown[0]:
                    _skip_note_shown[0] = True
                    _emit(f"  ↪ {_n_skipped} frame(s) already have a newer .dat — "
                          f"skipping them (this is a new run, not a re-run of the "
                          f"folder)", "ok")

                if not saxs_new and not waxs_new:
                    _emit("  (no new files)", "info")
                else:
                    _emit(
                        f"  New: {len(saxs_new)} SAXS + {len(waxs_new)} WAXS — processing…",
                        "ok",
                    )
                    # Notify event bus of newly discovered raw files
                    if _bus is not None:
                        for f in saxs_new:
                            try:
                                _bus.emit_watch_new_raw(str(f), "saxs")
                            except Exception:
                                pass
                        for f in waxs_new:
                            try:
                                _bus.emit_watch_new_raw(str(f), "waxs")
                            except Exception:
                                pass

                # ── Process SAXS files — one at a time ────────────────────────
                for f in saxs_new:
                    if not _live():
                        break
                    _emit(f"  SAXS  {f.name}", "info")
                    _process_one_raw(f, "saxs", experiment, config, operator, interval)
                    gc.collect()

                # ── Process WAXS files — one at a time ────────────────────────
                for f in waxs_new:
                    if not _live():
                        break
                    _emit(f"  WAXS  {f.name}", "info")
                    _process_one_raw(f, "waxs", experiment, config, operator, interval)
                    gc.collect()

                # ── End-of-cycle cleanup ──────────────────────────────────────
                # N1: persist the processed set once per CYCLE, not per file — a
                # restart then resumes where the last completed cycle left off
                # instead of re-reducing the whole experiment.
                if saxs_new or waxs_new:
                    _save_processed()
                if _live():
                    _bl15_post(experiment)    # cheap when nothing changed (fingerprints only)
                gc.collect()
                stop_ev.wait(interval)

            _emit("⏹  Monitoring stopped", "warn")

        _monitor_thread = threading.Thread(target=_loop, daemon=True)
        _monitor_thread.start()
        return jsonify({"ok": True})
    finally:
        _monitor_start_lock.release()


@app.route("/api/monitor/stop", methods=["POST"])
def monitor_stop():
    global _monitoring
    _monitoring = False
    _monitor_stop_event.set()          # Q5: stops THIS run's loop for good
    return jsonify({"ok": True})


@app.route("/api/monitor/status")
def monitor_status():
    # Report the THREAD, not the flag: a dead worker used to read as healthy.
    return jsonify({"monitoring": monitor_alive(_monitoring, _monitor_thread)})


@app.route("/api/retry-failed", methods=["POST"])
@app.route("/api/reset", methods=["POST"])          # old name, kept working
def retry_failed():
    """Give the frames that were given up on another chance.

    This used to be "Reset files": it cleared `_processed_files` as well, on
    the theory that forgetting the bookkeeping is how you ask for a re-run.
    Once Start began seeding from the folder (`_seed_processed_from_disk`)
    that stopped being true in both directions:

      * harmless case — clearing the set achieves nothing, because the next
        Start rebuilds it from the .dat files on disk;
      * harmful case — clearing it DURING a run skips the seeding (that
        happens once, at the first poll), so the loop falls back to the mtime
        check, and on a folder whose .raw files have been re-stamped that
        check is exactly the one that is fooled. A button labelled "reset the
        list" silently became "re-reduce the whole experiment", with no
        confirm, while the beamline was running.

    So the processed set is left alone — `reprocess_existing` at Start is the
    one way to ask for a re-run, and it says so. What remains here is the only
    thing this endpoint did that nothing else does: clear the per-file failure
    counts, so a frame that failed `_MAX_FAILURES` times is retried without
    restarting the app.
    """
    n = sum(1 for v in _fail_counts.values() if v >= _MAX_FAILURES)
    _fail_counts.clear()
    if n:
        _emit(f"↻  {n} frame(s) that had been given up on will be retried", "ok")
    else:
        _emit("↻  No frames were being skipped for repeated failures — "
              "nothing to retry", "info")
    return jsonify({"ok": True, "retried": n})


# ─────────────────────────────────────────────────────────────────────────────
# Routes — SSE
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/stream")
def stream():
    client_q: queue.Queue = queue.Queue(maxsize=500)
    for item in list(_log_buffer)[-100:]:
        client_q.put_nowait(item)
    with _sse_lock:
        _sse_clients.append(client_q)

    def _generate():
        try:
            while True:
                try:
                    item = client_q.get(timeout=20)
                    yield f"data: {json.dumps(item)}\n\n"
                except queue.Empty:
                    yield "data: {\"tag\": \"ping\"}\n\n"
        except GeneratorExit:
            pass
        finally:
            with _sse_lock:
                try:
                    _sse_clients.remove(client_q)
                except ValueError:
                    pass

    return Response(
        stream_with_context(_generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ─────────────────────────────────────────────────────────────────────────────
# Routes — config YAML
# ─────────────────────────────────────────────────────────────────────────────

def _in_project(path: str) -> str:
    """A typed relative path means inside the hub project, not the app's working folder."""
    p = Path(path).expanduser()
    root = os.environ.get("SWAXS_PROJECT", "").strip()
    return str(p if p.is_absolute() or not root else Path(root) / p)


@app.route("/api/save-config", methods=["POST"])
def save_config():
    data = request.json or {}
    cfg  = data.get("config", {})
    path = data.get("path", "")
    if not path:
        return jsonify({"ok": False, "error": "No path specified"}), 400
    path = _in_project(path)
    from src.utils import file_guard                                   # noqa: PLC0415
    cur, base = file_guard.version(path), data.get("base_version") or ""
    if not data.get("force") and cur and cur != base:
        # changed outside this page since it was loaded, or an existing file this page never loaded:
        # never overwritten without the user's choice
        return jsonify({"ok": False, "conflict": True, "path": path, "changed_at": file_guard.mtime(path),
                        "never_loaded": not base,
                        "error": "the file was changed outside this page since it was loaded" if base
                                 else "a file is already there that this page did not load"}), 409
    try:
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(cfg, f, default_flow_style=False, sort_keys=False)
        return jsonify({"ok": True, "path": path, "version": file_guard.version(path)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/load-config", methods=["POST"])
def load_config():
    path = (request.json or {}).get("path", "")
    if not path:
        return jsonify({"ok": False, "error": "No path specified"}), 400
    path = _in_project(path)
    try:
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        from src.utils import file_guard                               # noqa: PLC0415
        return jsonify({"ok": True, "config": cfg, "version": file_guard.version(path)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# Routes — 1-D data
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/list-dat")
def list_dat():
    dir_path = request.args.get("dir", "")
    try:
        p = Path(dir_path)
        if not p.is_dir():
            return jsonify({"files": [], "error": f"Not a directory: {dir_path}"})
        files = sorted(
            f.name for f in p.iterdir()
            if f.suffix.lower() == ".dat" and not f.name.startswith("._")
        )
        return jsonify({"files": files, "dir": str(p)})
    except Exception as e:
        return jsonify({"files": [], "error": str(e)})


@app.route("/api/dat-data")
def dat_data():
    file_path = request.args.get("file", "")
    if not file_path or not Path(file_path).is_file():                 # a missing file is a bad request, not a crash
        return jsonify({"error": f"no such file: {file_path or '(none given)'}"}), 400
    try:
        p = Path(file_path)
        data_rows, metadata, in_meta = [], {}, False

        with open(p, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line:
                    continue
                if line.startswith("#"):
                    if "METADATA INFORMATION" in line:
                        in_meta = True
                        continue
                    if in_meta and ":" in line:
                        key, _, val = line[1:].strip().partition(":")
                        try:
                            metadata[key.strip()] = float(val.strip())
                        except ValueError:
                            pass
                    continue
                parts = line.split()
                if parts and any(c.isalpha() for c in parts[0]):
                    continue
                if len(parts) >= 2:
                    try:
                        row = [float(x) for x in parts[:3]]
                        if len(row) == 2:
                            row.append(0.0)
                        data_rows.append(row)
                    except ValueError:
                        pass

        if not data_rows:
            return jsonify({"error": f"No numeric data in {p.name}"}), 400

        arr = np.array(data_rows)
        result = {
            "name":      p.name,
            "q":         arr[:, 0].tolist(),
            "intensity": arr[:, 1].tolist(),
            "error":     arr[:, 2].tolist(),
            "metadata":  metadata,
            "n_points":  len(data_rows),
        }
        del arr, data_rows
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# Routes — 2-D detector image
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/api/list-raw")
def list_raw():
    dir_path = request.args.get("dir", "")
    try:
        p = Path(dir_path)
        if not p.is_dir():
            return jsonify({"files": [], "error": f"Not a directory: {dir_path}"})
        files = sorted(
            f.name for f in p.iterdir()
            if f.suffix.lower() == ".raw" and not f.name.startswith("._")
        )
        return jsonify({"files": files, "dir": str(p)})
    except Exception as e:
        return jsonify({"files": [], "error": str(e)})


@app.route("/api/raw-image")
def raw_image():
    """
    Render a .raw detector file as base64 PNG.
    - Render runs in a dedicated thread pool (not a Flask request thread).
    - Results are cached (LRU, max 30) so replaying the same file is instant.
    - Debouncing on the frontend ensures we don't queue renders on every
      slider pixel.
    """
    file_path = request.args.get("file", "")
    if not file_path or not Path(file_path).is_file():
        return jsonify({"error": f"no such file: {file_path or '(none given)'}"}), 400
    rows      = int(request.args.get("rows", 1043))
    cols      = int(request.args.get("cols", 981))
    cmap      = request.args.get("cmap", "viridis")
    log_scale = request.args.get("log", "true").lower() == "true"
    clip_pct  = float(request.args.get("clip", 2.0))

    cache_key = hashlib.md5(
        f"{file_path}|{rows}|{cols}|{cmap}|{log_scale}|{clip_pct}".encode()
    ).hexdigest()

    if cache_key in _img_cache:
        _img_cache.move_to_end(cache_key)
        return jsonify(_img_cache[cache_key])

    try:
        future = _render_pool.submit(
            _render_image, file_path, rows, cols, cmap, log_scale, clip_pct
        )
        result = future.result(timeout=60)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if "error" in result:
        return jsonify(result), 400

    _img_cache[cache_key] = result
    if len(_img_cache) > _IMG_CACHE_MAX:
        _img_cache.popitem(last=False)

    return jsonify(result)


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────


# ── resume the processing loop after a restart (platform audit O1) ────────────
# Every automation used to start ONLY from an operator click and persisted
# nothing, so a 03:00 restart left the platform looking correctly restored — the
# hub even remembered the project folder — while doing nothing at all. Frames
# accumulated, nothing was processed, and every card stayed green.
#
# The saved body is replayed through the SAME endpoint, so there is no second
# copy of the argument parsing to drift out of sync.
_MON_APP = "reduction"


def _state_root() -> str:
    """Where run-state lives. Several apps leave `_project_root` empty until the
    hub POSTs it, so fall back to the env var the hub also sets — otherwise the
    state silently has nowhere to go."""
    # `_project_root` does not exist in THIS app (unlike average/background) —
    # referencing it raised NameError, which both callers swallowed, so the
    # monitor state was never saved and never resumed. Reduction alone did not
    # come back after a restart while every other app did. Read the env var the
    # hub sets, plus whatever set_project() recorded.
    return (globals().get("_project_root", "")
            or os.environ.get("SWAXS_PROJECT", "") or "").strip()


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
    try:
        params = load_monitor(_state_root(), _MON_APP)
        if not params:
            return
        # A restart is never a request to redo the folder, even if the run being
        # resumed was started with the box ticked. Replaying that flag is how a
        # crash at 3 a.m. turns into the whole back-catalogue being reduced
        # again while the beamline is still producing frames.
        if params.get("reprocess_existing"):
            _emit("  ↪ resuming WITHOUT reprocessing existing frames "
                  "(a restart continues the run, it does not redo the folder)",
                  "info")
        params = {**params, "reprocess_existing": False}
        rv = app.test_client().post("/api/monitor/start", json=params)
        body = rv.get_json(silent=True) or {}
        # "Already monitoring" is a SUCCESS for our purposes: the loop is running.
        # Without this a second resume attempt (e.g. the hub re-POSTing the project
        # folder) logged an alarming failure for a perfectly healthy state.
        already = "already" in str(body.get("error", "")).lower()
        if body.get("ok", rv.status_code == 200) or already:
            _emit("♻  auto-processing RESUMED after restart "
                   "(saved settings reused)", "ok")
        else:
            _emit(f"⚠  could not resume auto-processing: {body.get('error')}",
                   "warn")
    except Exception as exc:
        _emit(f"⚠  auto-processing resume failed: {exc}", "warn")


# ─────────────────────────────────────────────────────────────────────────────
# SAXSpoint 700 (src/reduction/saxspoint; spec docs/design/SAXSPOINT_REDUCTION_SPEC.md)
# The BL 1-5 routes above are unchanged. Same live log (/api/stream) for both.
# ─────────────────────────────────────────────────────────────────────────────
from src.reduction.saxspoint.settings import (SaxspointWatcher, load_settings,   # noqa: E402
                                              save_settings, settings_from_dict, settings_to_dict,
                                              file_version, file_mtime, remember, save_checked)
from src.reduction.saxspoint import geometry as _sp_geo                         # noqa: E402

_sp_watcher = SaxspointWatcher()
_SP_MON_APP = "reduction_saxspoint"
_INSTR_STATE = "reduction_instrument"


def _sp_project() -> str:
    root = _state_root()
    if not root:
        raise ValueError("no project folder: choose one in the hub first")
    return root


def _sp_err(e: Exception, code: int = 400):
    return jsonify({"ok": False, "error": str(e)}), code


@app.route("/repo/<path:rel>")
def repo_file(rel: str):
    """Read-only: the vendor manuals and docs the Guide links to (manuals/, docs/ only)."""
    from flask import abort, send_from_directory                     # noqa: PLC0415
    top = rel.split("/", 1)[0]
    if top not in ("manuals", "docs") or ".." in Path(rel).parts:
        abort(404)
    full = (_ROOT / rel).resolve()
    if not str(full).startswith(str((_ROOT / top).resolve())) or not full.is_file():
        abort(404)
    return send_from_directory(str(full.parent), full.name)


@app.route("/api/instrument", methods=["GET", "POST"])
def api_instrument():
    """Which instrument the page shows: 'bl15' (SSRL BL 1-5) or 'saxspoint'."""
    root = _state_root()
    if request.method == "POST":
        inst = (request.get_json(silent=True) or {}).get("instrument", "bl15")
        if inst not in ("bl15", "saxspoint"):
            return _sp_err(ValueError(f"unknown instrument {inst!r}"))
        if root:
            save_state(root, _INSTR_STATE, {"instrument": inst})
        return jsonify({"ok": True, "instrument": inst})
    st = load_state(root, _INSTR_STATE, honour_no_resume=False) if root else None
    return jsonify({"instrument": (st or {}).get("instrument", "bl15")})


@app.route("/api/saxspoint/settings", methods=["GET", "POST"])
def sp_settings():
    try:
        root = _sp_project()
        if request.method == "POST":
            b = request.get_json(force=True) or {}
            base, force = b.pop("_base_version", None), bool(b.pop("_force", False))
            r = save_checked(root, b, base, force=force)
            return jsonify(r), (200 if r.get("ok") else 409)
        v, d = remember(root)
        return jsonify({"ok": True, "settings": d, "version": v})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/settings/version")
def sp_settings_version():
    """The settings file's version, polled by the page: a change made outside it is shown, never overwritten."""
    try:
        root = _sp_project()
        return jsonify({"ok": True, "version": file_version(root), "changed_at": file_mtime(root)})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/calibration", methods=["GET", "POST", "DELETE"])
def sp_calibration():
    """GET the table; POST one entry {sdd_mm, source, distance_m | offset_m, origin} or
    {xml: path, sdd_mm, source} to import a SAXSanalysis file; DELETE {sdd_mm, source}."""
    try:
        s = load_settings(_sp_project())
        path = s.poni_dir / _sp_geo.CAL_FILE
        t = _sp_geo.CalibrationTable.load(path)
        if request.method in ("POST", "DELETE"):
            b = request.get_json(force=True) or {}
            sdd, src = int(b["sdd_mm"]), str(b["source"])
            if request.method == "DELETE":
                t.entries.pop((sdd, src), None)
            elif b.get("xml"):
                t.add(_sp_geo.calibration_from_saxsanalysis_xml(b["xml"], sdd, src))
            elif b.get("poni"):
                from src.reduction.saxspoint.pipeline import SaxspointPipeline   # noqa: PLC0415
                from src.reduction.saxspoint.reader import read_measurement     # noqa: PLC0415
                ms, _ = SaxspointPipeline(s).measurements()
                ref = next((x for x in ms if abs(x.sdd_mm - sdd) <= 3 and x.source == src), None)
                if ref is None:
                    raise ValueError(f"a .poni needs one measurement at {sdd} mm {src} to know the file's centre")
                f = next((x for x in ref.files if x.tile in ("11", "")), ref.files[0])
                pp = Path(b["poni"]) if Path(b["poni"]).is_absolute() else s.poni_dir / b["poni"]
                t.add(_sp_geo.calibration_from_poni(pp, read_measurement(f.path, images=False), sdd, src))
            else:
                if b.get("distance_m") in (None, "") and b.get("offset_m") in (None, ""):
                    raise ValueError("give a distance or an offset")
                t.add(_sp_geo.Calibration(
                    sdd, src,
                    distance_m=float(b["distance_m"]) if b.get("distance_m") not in (None, "") else None,
                    offset_m=float(b["offset_m"]) if b.get("offset_m") not in (None, "") else None,
                    origin=str(b.get("origin", "typed"))))
            path.parent.mkdir(parents=True, exist_ok=True)
            t.save(path)
        rows = [{"sdd_mm": c.sdd_mm, "source": c.source, "distance_m": c.distance_m, "offset_m": c.offset_m,
                 "origin": c.origin} for c in sorted(t.entries.values(), key=lambda c: (-c.sdd_mm, c.source))]
        return jsonify({"ok": True, "path": str(path), "calibrations": rows})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/scan")
def sp_scan():
    """What is in the data folder: measurements, readiness, missing calibrations."""
    try:
        from src.reduction.saxspoint.pipeline import SaxspointPipeline   # noqa: PLC0415
        s = load_settings(_sp_project())
        if not Path(s.data_directory).is_dir():
            raise ValueError(f"data directory not found: {s.data_directory}")
        pipe = SaxspointPipeline(s)
        ms, skipped = pipe.measurements()
        t = _sp_geo.CalibrationTable.load(s.poni_dir / _sp_geo.CAL_FILE)
        out = []
        for m in sorted(ms, key=lambda m: (m.sample, m.config, m.source)):
            ok, why = pipe.ready(m)
            k = pipe.state_key(m)
            out.append({"sample": m.sample, "config": m.config, "source": m.source, "sdd_mm": m.sdd_mm,
                        "repeat": m.repeat, "tiles": len(m.files), "ready": ok, "why": why,
                        "done": pipe.state["done"].get(k, {}).get("signature") == pipe.file_signature(m),
                        "key": list(m.key)})
        missing = t.missing({(m.sdd_mm, m.source) for m in ms})
        layouts = {}                                  # tiles seen per configuration and source (step 7 maps)
        for m in ms:
            L = layouts.setdefault(f"{m.config}_{m.source}_{m.sdd_mm}mm",
                                   {"tiles": set(), "most": 0, "label": f"{m.config} {m.source} · {m.sdd_mm} mm", "sdd": m.sdd_mm})
            L["tiles"] |= {f.tile for f in m.files if f.tile}
            L["most"] = max(L["most"], len(m.files))
        layouts = {k: {**v, "tiles": sorted(v["tiles"])}           # longest distance first
                   for k, v in sorted(layouts.items(), key=lambda kv: (-kv[1]["sdd"], kv[0]))}
        return jsonify({"ok": True, "measurements": out, "skipped": skipped, "layouts": layouts,
                        "missing_calibrations": [{"sdd_mm": d, "source": src} for d, src in missing],
                        "samples": sorted({m.sample for m in ms})})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


def _sp_measurement(s, key):
    from src.reduction.saxspoint.pipeline import SaxspointPipeline       # noqa: PLC0415
    pipe = SaxspointPipeline(s)
    ms, _ = pipe.measurements()
    m = next((x for x in ms + pipe.standards() if list(x.key) == key), None) if key else None
    if m is None and ms:
        t = _sp_geo.CalibrationTable.load(s.poni_dir / _sp_geo.CAL_FILE)
        m = next((x for x in ms if not t.missing([(x.sdd_mm, x.source)])), ms[0])
    if m is None:
        raise ValueError("no measurement found in the data directory")
    return m


@app.route("/api/saxspoint/test", methods=["POST"])
def sp_test():
    """Reduce one measurement without writing anything (the Test card): curve, curve with the
    stored distance, image with mask and beam centre, beam images, T checks, values read."""
    try:
        from src.reduction.saxspoint.preview import run_test            # noqa: PLC0415
        from src.reduction.saxspoint.pipeline import SaxspointPipeline, _jsonable   # noqa: PLC0415
        s = load_settings(_sp_project())
        m = _sp_measurement(s, (request.get_json(silent=True) or {}).get("key"))
        cal = SaxspointPipeline(s)._calibration(_sp_geo.CalibrationTable.load(s.poni_dir / _sp_geo.CAL_FILE), m)
        r = run_test(s, m, cal)
        std = (request.get_json(silent=True) or {}).get("standard")
        if std and s.q_check:
            from src.reduction.saxspoint.calib_fit import q_check        # noqa: PLC0415
            r["q_check"] = q_check(np.array(r["q"]), np.array(r["I"]), std, s.q_check_limit * 100)
        return jsonify({"ok": True, "sample": m.sample, "config": m.config, "source": m.source,
                        "sdd_mm": m.sdd_mm, "key": list(m.key), "shape": list(r.get("shape", (1062, 1028))), **_jsonable(r)})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/mask", methods=["POST"])
def sp_mask_draw():
    """Save the shapes drawn on the Test image as the mask of one distance: {sdd_mm, shapes,
    add: bool}. Written to <poni>/mask_<sdd>mm.npy and used as that distance's mask file."""
    try:
        from src.reduction.saxspoint.extras import rasterize           # noqa: PLC0415
        root = _sp_project()
        b = request.get_json(force=True) or {}
        s = load_settings(root)
        sdd = int(b["sdd_mm"])
        shape = tuple(b.get("shape") or (1062, 1028))
        m = rasterize(shape, b.get("shapes") or [])
        from src.reduction.saxspoint.pipeline import load_mask_file   # noqa: PLC0415
        name = f"mask_{sdd}mm.edf"
        path = s.poni_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if b.get("add") and path.is_file():
            old = load_mask_file(path)
            if old.shape == m.shape:
                m = m | old
        import fabio                                                    # noqa: PLC0415
        fabio.edfimage.EdfImage(data=m.astype(np.int8)).write(str(path))
        s.masks.source = "draw"
        s.masks.files[str(sdd)] = name
        save_settings(s)
        return jsonify({"ok": True, "path": str(path), "masked": int(m.sum()), "settings": settings_to_dict(s)})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/abscheck", methods=["POST"])
def sp_abscheck():
    """Absolute-scale check: {kind: water, water_key, empty_key, thickness_mm, temp_C} or
    {kind: gc, gc_key, certified, thickness_mm}. Returns K (relative -> cm^-1) and stores it."""
    try:
        from src.reduction.saxspoint.extras import absolute_factor, glassy_carbon_factor   # noqa: PLC0415
        from src.reduction.saxspoint.integrate import reduce_measurement                    # noqa: PLC0415
        from src.reduction.saxspoint.pipeline import SaxspointPipeline                      # noqa: PLC0415
        from src.reduction.saxspoint.reader import read_measurement                         # noqa: PLC0415
        root = _sp_project()
        b = request.get_json(force=True) or {}
        s = load_settings(root)
        pipe = SaxspointPipeline(s)
        table = _sp_geo.CalibrationTable.load(s.poni_dir / _sp_geo.CAL_FILE)

        def curve(key):
            m = _sp_measurement(s, key)
            return reduce_measurement([read_measurement(f.path) for f in m.files], pipe._calibration(table, m),
                                      frames=s.frames, masks=s.masks, opts=s.integration)
        d = float(b.get("thickness_mm") or 0)
        if d <= 0:
            raise ValueError("give the thickness (capillary diameter) in mm")
        if b.get("kind", "water") == "water":
            w, e = curve(b["water_key"]), curve(b["empty_key"])
            r = absolute_factor(w.q, w.I, e.q, e.I, d, float(b.get("temp_C", 20)), tuple(b.get("q_range") or (1.0, 3.0)))
            if b.get("expected") and r.get("plateau_rel_per_cm"):                 # a typed expected value wins
                r["expected_cm-1"] = float(b["expected"])
                r["K"] = r["expected_cm-1"] / r["plateau_rel_per_cm"]
        else:
            g = curve(b["gc_key"])
            r = glassy_carbon_factor(g.q, g.I / (d / 10.0), b["certified"])
        if r.get("K"):
            s.absolute_factor = float(r["K"])
            save_settings(s)
        return jsonify({"ok": True, **r})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/sample_table")
def sp_sample_table():
    """The sample table read against the data folder (step 8); ``path`` = what the page's box says
    (used and saved, relative when inside the project)."""
    try:
        from src.reduction.saxspoint import sample_table as st              # noqa: PLC0415
        from src.reduction.saxspoint.pipeline import SaxspointPipeline      # noqa: PLC0415
        root = _sp_project()
        s = load_settings(root)
        samples = sorted({m.sample for m in SaxspointPipeline(s, log=lambda *a, **k: None).measurements()[0]})
        path = (request.args.get("path") or "").strip()
        if "path" in request.args and path != (s.sample_table or ""):    # the box on the page: use and keep it
            try:                                                          # inside the project: saved relative
                path = str(Path(path).expanduser().resolve().relative_to(Path(root).resolve()))
            except (ValueError, OSError):
                pass
            s.sample_table = path
            save_settings(s)
        return jsonify({"ok": True, "sample_table": s.sample_table, **st.overview(s, samples)})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/standards")
def sp_standards():
    """Calibration standards found in the data directory (Fit now, the q check)."""
    try:
        from src.reduction.saxspoint.pipeline import SaxspointPipeline   # noqa: PLC0415
        s = load_settings(_sp_project())
        out = [{"name": m.files[0].path.name, "sample": m.sample, "source": m.source, "sdd_mm": m.sdd_mm,
                "tiles": len(m.files), "key": list(m.key)} for m in SaxspointPipeline(s).standards()]
        return jsonify({"ok": True, "standards": out})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/fit", methods=["POST"])
def sp_fit():
    """Fit now: the distance from a standard's rings. Body {key, standard, guess_mm?}; with
    {apply: true} the result is added to the calibration table for that distance and source."""
    try:
        from src.reduction.saxspoint.calib_fit import fit_from_tiles     # noqa: PLC0415
        from src.reduction.saxspoint.reader import read_measurement     # noqa: PLC0415
        b = request.get_json(force=True) or {}
        s = load_settings(_sp_project())
        m = _sp_measurement(s, b.get("key"))
        tiles = [read_measurement(f.path) for f in m.files]
        centre = s.integration.centre if s.integration.centre != "manual" else "beam_image"
        r = fit_from_tiles(tiles, b.get("standard", "agbeh"), b.get("guess_mm"), masks=s.masks, centre=centre)
        from src.reduction.saxspoint.calib_fit import best_calibration, fit_geometry_from_tiles   # noqa: PLC0415
        geo = None
        try:                                                  # distance + centre (+ tilt) on ring points
            geo = fit_geometry_from_tiles(tiles, r["standard"], r["distance_mm"], [x["q_expected"] for x in r["rings"]],
                                          masks=s.masks, centre=centre, tilt=bool(b.get("tilt")),
                                          points_per_q=float(b.get("points_per_q") or 20),
                                          arc_deg=float(b.get("arc_deg") or 360))
            r["geometry"] = {k: (list(v) if isinstance(v, tuple) else v) for k, v in geo.items()}
        except ValueError as e:                               # too few ring points: distance only
            r["geometry_error"] = str(e)
        choice = best_calibration(tiles, r["standard"], m.sdd_mm, r, geo, masks=s.masks, centre=centre)
        r["candidates"] = [{k: v for k, v in c.items() if k != "calibration"} for c in choice["candidates"]]
        r["chosen"] = choice["best"]["name"]
        if b.get("apply"):
            path = s.poni_dir / _sp_geo.CAL_FILE
            t = _sp_geo.CalibrationTable.load(path)
            cal = choice["best"]["calibration"]
            cal.origin = (f"fit: {r['standard']} {m.files[0].path.name}, {r['chosen']}, worst ring "
                          f"{choice['best']['worst_pct']:.2f} %")
            t.add(cal)
            other = "Mo" if m.source == "Cu" else "Cu"          # the other source at this distance: same distance,
            try:                                                # its own centre from its beam image
                t.get(m.sdd_mm, other)
            except _sp_geo.CalibrationError:
                t.add(_sp_geo.Calibration(m.sdd_mm, other, distance_m=cal.distance_m,
                                          origin=f"distance from the {m.source} fit ({m.files[0].path.name}); "
                                                 f"centre from the {other} beam image"))
                r["also_added"] = f"{m.sdd_mm} mm {other}"
            path.parent.mkdir(parents=True, exist_ok=True)
            t.save(path)
            r["applied"] = True
        r["sdd_mm"], r["key"] = m.sdd_mm, list(m.key)
        return jsonify({"ok": True, **r})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


# ── Inspect tab (SAXSpoint): one reduced sample, every configuration ─────────
@app.route("/api/saxspoint/inspect")
def sp_inspect_index():
    try:
        from src.reduction.saxspoint.inspect import index               # noqa: PLC0415
        return jsonify({"ok": True, "samples": index(load_settings(_sp_project()))})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/inspect/sample", methods=["POST"])
def sp_inspect_sample():
    try:
        from src.reduction.saxspoint.inspect import sample_view         # noqa: PLC0415
        b = request.get_json(force=True) or {}
        return jsonify({"ok": True, **sample_view(load_settings(_sp_project()), b["sample"], int(b.get("idx", 1)))})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/inspect/beam", methods=["POST"])
def sp_inspect_beam():
    try:
        from src.reduction.saxspoint.inspect import beam_view           # noqa: PLC0415
        from src.reduction.saxspoint.pipeline import _jsonable          # noqa: PLC0415
        b = request.get_json(force=True) or {}
        r = beam_view(load_settings(_sp_project()), b["sample"], int(b.get("idx", 1)), b["config"], b["source"])
        return jsonify({"ok": True, **_jsonable(r)})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/inspect/tiles", methods=["POST"])
def sp_inspect_tiles():
    """Each tile of one measurement against the centre tile, and a preview without some tiles."""
    try:
        from src.reduction.saxspoint.pipeline import _jsonable          # noqa: PLC0415
        from src.reduction.saxspoint.tiles import tile_check            # noqa: PLC0415
        b = request.get_json(force=True) or {}
        r = tile_check(load_settings(_sp_project()), b["sample"], int(b.get("idx", 1)), b["config"], b["source"],
                       exclude=b.get("exclude") or [])
        return jsonify({"ok": True, **_jsonable(r)})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/inspect/exclude", methods=["POST"])
def sp_inspect_exclude():
    """Leave tiles out of one measurement (saved in the settings; the next pass reduces it again).
    Body {sample, idx, config, source, tiles: [...], reason}; an empty list removes the exception."""
    try:
        from src.reduction.saxspoint.tiles import CENTRE, measurement_key   # noqa: PLC0415
        b = request.get_json(force=True) or {}
        tiles = sorted({str(t) for t in (b.get("tiles") or []) if str(t) and str(t) != CENTRE})
        s = load_settings(_sp_project())
        ex = dict(s.tile_exclusions or {})
        key = measurement_key(b["sample"], int(b.get("idx", 1)), b["config"], b["source"])
        if tiles:
            ex[key] = {"tiles": tiles, "reason": str(b.get("reason") or "")[:200]}
        else:
            ex.pop(key, None)
        s.tile_exclusions = ex
        save_settings(s)
        return jsonify({"ok": True, "key": key, "tiles": tiles, "tile_exclusions": ex})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/inspect/file")
def sp_inspect_file():
    """An image the pipeline wrote, inside the output folder only."""
    try:
        s = load_settings(_sp_project())
        root = Path(s.out_root).resolve()
        p = (root / request.args.get("rel", "")).resolve()
        if root not in p.parents or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".svg", ".pdf", ".tif") or not p.is_file():
            return jsonify({"ok": False, "error": "not found"}), 404
        return send_file(str(p))
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/fileinfo", methods=["POST"])
def sp_fileinfo():
    """Step 1, 'What is read from a file': every value the reduction takes from one file."""
    try:
        from src.reduction.saxspoint.preview import file_values         # noqa: PLC0415
        from src.reduction.saxspoint.reader import read_measurement     # noqa: PLC0415
        s = load_settings(_sp_project())
        m = _sp_measurement(s, (request.get_json(silent=True) or {}).get("key"))
        f = next((x for x in m.files if x.tile in ("11", "")), m.files[0])
        return jsonify({"ok": True, "file": f.path.name, "rows": file_values(read_measurement(f.path))})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/config", methods=["POST"])
def sp_config_file():
    """Save or load the SAXSpoint settings as YAML at a path: {action: save|load, path}."""
    try:
        from src.reduction.saxspoint.settings import load_settings_file   # noqa: PLC0415
        root = _sp_project()
        b = request.get_json(force=True) or {}
        path = str(b.get("path", "")).strip()
        if not path:
            raise ValueError("give a file path")
        if b.get("action") == "load":
            s = load_settings_file(path, root)
            save_settings(s)                                 # becomes the project's settings
            return jsonify({"ok": True, "settings": settings_to_dict(s)})
        s = settings_from_dict(b.get("settings") or settings_to_dict(load_settings(root)), root)
        return jsonify({"ok": True, "path": str(save_settings(s, path))})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/run", methods=["POST"])
def sp_run_once():
    """Run now: one pass over the folder, in the background (stop it with /api/saxspoint/run/stop;
    follow it with /api/saxspoint/monitor/status). {wait: true} runs it in the request instead."""
    try:
        if _sp_watcher.alive:
            raise ValueError("SAXSpoint processing is already running (Run now or Watch): stop it first"
                             if not _sp_watcher.stopping else "the last pass is still stopping: try again in a moment")
        if _monitoring:
            raise ValueError("the SSRL BL 1-5 watcher is running: stop it first")
        root = _sp_project()
        b = request.get_json(silent=True) or {}
        user = _current_user()

        def current():
            st = load_settings(root)
            st.operator = user
            return st
        current()                                            # fail now on a bad settings file
        _sp_watcher.start(current, 0, _emit, reprocess=bool(b.get("reprocess")), once=True)
        if b.get("wait"):
            _sp_watcher._thread.join()
            return jsonify({"ok": True, "summary": _sp_watcher.last_summary, "error": _sp_watcher.last_error or None})
        return jsonify({"ok": True, "started": True})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/run/stop", methods=["POST"])
def sp_run_stop():
    """Stop Run now (or Watch) after the measurement it is on; returns at once."""
    was = _sp_watcher.alive
    _sp_watcher.stop()
    if was:
        _emit("■ stopping after the current measurement…", "warn")
    return jsonify({"ok": True, "stopping": _sp_watcher.stopping})


@app.route("/api/saxspoint/monitor/start", methods=["POST"])
def sp_monitor_start():
    try:
        root = _sp_project()
        if _monitoring:
            raise ValueError("the SSRL BL 1-5 watcher is running: stop it first")
        b = request.get_json(silent=True) or {}
        user = _current_user()

        def current():                                       # re-read before every pass
            st = load_settings(root)
            st.operator = user
            return st
        current()                                            # fail now on a bad settings file
        interval = float(b.get("interval", 10))
        if not _sp_watcher.start(current, interval, _emit, reprocess=bool(b.get("reprocess"))):
            return jsonify({"ok": True, "already": True})
        save_monitor(root, _SP_MON_APP, True, {"interval": interval})
        return jsonify({"ok": True})
    except Exception as e:                                   # noqa: BLE001
        return _sp_err(e)


@app.route("/api/saxspoint/monitor/stop", methods=["POST"])
def sp_monitor_stop():
    if _sp_watcher.alive:
        _emit("■ stopping the SAXSpoint watch after the current measurement…", "warn")
    _sp_watcher.stop()
    try:
        save_monitor(_sp_project(), _SP_MON_APP, False)
    except Exception:                                        # noqa: BLE001
        pass
    return jsonify({"ok": True})


@app.route("/api/saxspoint/monitor/status")
def sp_monitor_status():
    w = _sp_watcher
    return jsonify({"monitoring": w.alive and not w.once, "running": w.alive, "once": w.once,
                    "stopping": w.stopping, "finished_at": w.finished_at, "last_error": w.last_error,
                    "summary": w.last_summary or {},
                    "last": {k: (len(v) if isinstance(v, list) else v) for k, v in (w.last_summary or {}).items()}})


def _boot_resume_saxspoint() -> None:
    time.sleep(2.5)
    try:
        params = load_monitor(_state_root(), _SP_MON_APP)
        if params:
            rv = app.test_client().post("/api/saxspoint/monitor/start", json=params)
            if (rv.get_json(silent=True) or {}).get("ok"):
                _emit("♻  SAXSpoint watch RESUMED after restart", "ok")
    except Exception as exc:                                 # noqa: BLE001
        _emit(f"⚠  SAXSpoint watch resume failed: {exc}", "warn")


# N1: restore the processed set at startup, so a restart resumes where the last
# completed cycle left off instead of re-reducing the whole experiment. Must sit
# AFTER _state_root() is defined — an earlier call raised NameError into a
# swallowing except and silently did nothing.
try:
    _load_processed()
except Exception:                      # never block startup on bookkeeping
    pass

if os.environ.get("SWAXS_NO_WATCH", "").strip().lower() not in ("1", "true", "yes"):
    threading.Thread(target=_boot_resume_monitor, daemon=True).start()
    threading.Thread(target=_boot_resume_saxspoint, daemon=True).start()

if __name__ == "__main__":
    print()
    print("  ┌─────────────────────────────────────────────────────────────┐")
    print("  │   SWAXS Reduction & Correction App                          │")
    print("  │   Open  http://localhost:5102  in a browser                 │")
    print("  │                                                             │")
    print("  │   For multi-day runs, use gunicorn instead:                 │")
    print("  │   gunicorn -w 1 --threads 8 -b 127.0.0.1:5102 \\            │")
    print("  │       'reduction.app:app'                                   │")
    print("  │                                                             │")
    print("  │   Press  Ctrl-C  to stop                                    │")
    print("  └─────────────────────────────────────────────────────────────┘")
    print()
    app.run(host="127.0.0.1", port=5102, debug=False, threaded=True)
