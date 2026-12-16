"""SAXSpoint reduction settings: <project>/SAXSpoint700_config.yml <-> PipelineSettings, and the watcher.

The file is plain YAML so it can be read, diffed and copied between projects, like the
beamline's config.yml. Unknown keys are ignored; missing keys take the defaults.
"""
from __future__ import annotations

import threading
import time
from dataclasses import asdict, fields
from pathlib import Path
from typing import Callable

import yaml

from .correct import FrameOptions, MaskOptions
from .integrate import IntegrationOptions
from .merge import MergeOptions
from .pipeline import PipelineSettings, SaxspointPipeline

SETTINGS_FILE = "SAXSpoint700_config.yml"
LEGACY_SETTINGS_FILE = "saxspoint.yml"           # before December 2026: read when the new file is not there yet
from .export import ExportOptions
_NESTED = {"frames": FrameOptions, "masks": MaskOptions, "integration": IntegrationOptions, "merge": MergeOptions,
           "exports": ExportOptions}
_SKIP = {"user_mask"}                                   # arrays are not settings
_TUPLES = {"threshold", "units_skip", "use_to_end", "q_range", "method", "azimuth_range", "manual_centre_rc", "sector_centres_deg",
           "azimuthal_q", "cake_bins", "q_bounds", "split_bounds", "sdd_ranges", "parts", "qmap_bins", "stitch_bins",
           "images_2d", "images_2d_formats", "images_2d_data", "compare_configs", "join_q"}


def _sub(cls, d: dict):
    names = {f.name for f in fields(cls)}
    kw = {}
    for k, v in (d or {}).items():
        if k in names and k not in _SKIP:
            kw[k] = tuple(v) if isinstance(v, list) and k in _TUPLES else v
    return cls(**kw)


# Folders saved relative to the project when they are inside it, so a project folder can be
# moved or opened on another computer; folders outside it (e.g. the SAXSdrive folder) stay absolute.
_PATHS = ("data_directory", "output_directory", "poni_directory", "protocol_file")
_EXPORT_PATHS = ("folder", "pdh_folder", "atsas_folder", "nexus_folder")


def _resolve(v: str, root: str) -> str:
    if not v:
        return v
    p = Path(str(v)).expanduser()
    return str(p if p.is_absolute() else (Path(root) / p))


def _relative(v: str, root: str) -> str:
    if not v or not root:
        return v
    try:
        rel = Path(v).resolve().relative_to(Path(root).resolve())
        return rel.as_posix() or "."
    except (ValueError, OSError):
        return v


def settings_from_dict(d: dict, project_root: str) -> PipelineSettings:
    top = {f.name for f in fields(PipelineSettings)} - set(_NESTED)
    kw = {k: (tuple(v) if isinstance(v, list) else v) for k, v in (d or {}).items() if k in top}
    kw["project_root"] = project_root
    kw.setdefault("data_directory", "2D")                                # no SAXS / WAXS split for the SAXSpoint
    for k in _PATHS:
        if kw.get(k):
            kw[k] = _resolve(kw[k], project_root)
    for k, cls in _NESTED.items():
        kw[k] = _sub(cls, (d or {}).get(k, {}))
    for k in _EXPORT_PATHS:
        v = getattr(kw["exports"], k, "")
        if v:
            setattr(kw["exports"], k, _resolve(v, project_root))
    if kw["integration"].desmear_profile:
        kw["integration"].desmear_profile = _resolve(kw["integration"].desmear_profile, project_root)
    return PipelineSettings(**kw)


def settings_to_dict(s: PipelineSettings, relative: bool = False) -> dict:
    """``relative=True`` for the file on disk: folders inside the project as project-relative."""
    d = asdict(s)
    root = d.pop("project_root", None)
    if relative and root:
        for k in _PATHS:
            d[k] = _relative(d.get(k, ""), root)
        for k in _EXPORT_PATHS:
            d["exports"][k] = _relative(d["exports"].get(k, ""), root)
        d["integration"]["desmear_profile"] = _relative(d["integration"].get("desmear_profile", ""), root)
    d.get("masks", {}).pop("user_mask", None)
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items()}
        if isinstance(x, tuple):
            return [clean(v) for v in x]
        return x
    return clean(d)


def load_settings(project_root: str) -> PipelineSettings:
    p = Path(project_root) / SETTINGS_FILE
    if not p.is_file() and (Path(project_root) / LEGACY_SETTINGS_FILE).is_file():
        p = Path(project_root) / LEGACY_SETTINGS_FILE                # the next save writes SETTINGS_FILE
    d = yaml.safe_load(p.read_text()) if p.is_file() else {}
    return settings_from_dict(d or {}, project_root)


def load_settings_file(path: str | Path, project_root: str) -> PipelineSettings:
    """Settings from any YAML file: a SAXSpoint700_config.yml (or older saxspoint.yml), or a config.yml with a ``saxspoint:`` section."""
    path = Path(path) if Path(path).is_absolute() else Path(project_root) / path
    d = yaml.safe_load(path.read_text()) or {}
    if isinstance(d.get("saxspoint"), dict):
        d = d["saxspoint"]
    return settings_from_dict(d, project_root)


def save_settings(s: PipelineSettings, path: str | Path | None = None) -> Path:
    p = Path(path) if path else Path(s.project_root) / SETTINGS_FILE
    if not p.is_absolute():                                  # a typed relative path: inside the project
        p = Path(s.project_root) / p
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(settings_to_dict(s, relative=True), sort_keys=False))
    return p



# ── the settings file changed outside the page (December 2026) ──────────────────────────────────────────
# The Setup page saves 0.6 s after every change. A page opened before the file was edited elsewhere (another
# window or computer, a text editor, a script) used to write its old values back over the new ones, silently.
# Each load and save now carries the file's version; a save from an older version is merged key by key with
# what changed on disk, and refused (conflict) only where both changed the same setting.
_SEP = "\x1f"
_SEEN: dict = {}                                     # (project, version) -> flat settings the page was given


def file_version(project_root: str) -> str:
    """Short hash of the settings file's bytes ('' when there is none)."""
    import hashlib                                                     # noqa: PLC0415
    p = Path(project_root) / SETTINGS_FILE
    try:
        return hashlib.sha1(p.read_bytes()).hexdigest()[:12]
    except OSError:
        return ""


def file_mtime(project_root: str) -> float | None:
    try:
        return (Path(project_root) / SETTINGS_FILE).stat().st_mtime
    except OSError:
        return None


def _flat(d, pre: str = "") -> dict:
    out = {}
    if isinstance(d, dict) and d:
        for k, v in d.items():
            out.update(_flat(v, f"{pre}{_SEP}{k}" if pre else str(k)))
    else:
        out[pre] = d
    return out


def _unflat(f: dict) -> dict:
    out: dict = {}
    for k, v in f.items():
        parts = k.split(_SEP)
        cur = out
        for p_ in parts[:-1]:
            cur = cur.setdefault(p_, {})
        cur[parts[-1]] = v
    return out


def _label(k: str) -> str:
    return k.replace(_SEP, ".")


def remember(project_root: str) -> tuple[str, dict]:
    """The settings as the page gets them, with their version (kept to merge a later save)."""
    d = settings_to_dict(load_settings(project_root))
    v = file_version(project_root)
    _SEEN[(str(project_root), v)] = _flat(d)
    while len(_SEEN) > 64:
        _SEEN.pop(next(iter(_SEEN)))
    return v, d


def save_checked(project_root: str, page: dict, base_version: str | None, force: bool = False) -> dict:
    """Save the page's settings unless the file changed since the page loaded it (``base_version``).
    Changed on disk but other settings than the page changed: merged (both kept). The same setting changed
    on both sides: nothing saved, {"conflict": True, "both": [...]}. ``force``: the page's values win."""
    root = str(project_root)
    cur = file_version(root)
    page_d = settings_to_dict(settings_from_dict(page or {}, root))
    if not force and cur and not base_version:
        # a page that does not say which version it loaded (an older page, opened before the app was updated)
        # must not overwrite the file: it holds whatever it showed when it was opened (December 2026, the
        # Ozge_Anjani settings were reset twice this way)
        disk_f, page_f = _flat(settings_to_dict(load_settings(root))), _flat(page_d)
        diff = sorted(_label(k) for k in set(disk_f) | set(page_f) if disk_f.get(k) != page_f.get(k))
        if diff:
            return {"ok": False, "conflict": True, "both": diff[:30], "outside": diff[:30], "version": cur,
                    "changed_at": file_mtime(root), "error": "this page is older than the settings file: reload it"}
    if force or not cur or not base_version or base_version == cur:
        save_settings(settings_from_dict(page_d, root))
        v, d = remember(root)
        return {"ok": True, "version": v, "settings": d, "outside": []}
    disk_f = _flat(settings_to_dict(load_settings(root)))
    page_f = _flat(page_d)
    base_f = _SEEN.get((root, base_version))
    if base_f is None:                                 # the app restarted since the page loaded: cannot merge
        diff = sorted(_label(k) for k in set(disk_f) | set(page_f) if disk_f.get(k) != page_f.get(k))
        return {"ok": False, "conflict": True, "both": diff[:30], "outside": diff[:30], "version": cur,
                "changed_at": file_mtime(root)}
    keys = set(disk_f) | set(base_f) | set(page_f)
    outside = {k for k in keys if disk_f.get(k) != base_f.get(k)}
    mine = {k for k in keys if page_f.get(k) != base_f.get(k)}
    both = sorted(_label(k) for k in outside & mine if disk_f.get(k) != page_f.get(k))
    if both:
        return {"ok": False, "conflict": True, "both": both[:30], "outside": sorted(_label(k) for k in outside)[:30],
                "version": cur, "changed_at": file_mtime(root)}
    merged = dict(disk_f)
    for k in mine:
        if k in page_f:
            merged[k] = page_f[k]
        else:
            merged.pop(k, None)
    save_settings(settings_from_dict(_unflat(merged), root))
    v, d = remember(root)
    return {"ok": True, "version": v, "settings": d, "outside": sorted(_label(k) for k in outside)[:30],
            "changed_at": file_mtime(root)}

class SaxspointWatcher:
    """Runs ``SaxspointPipeline.run_once`` in a thread: every ``interval`` s until stopped
    (Watch for new files), or once (``once=True``: Run now). A stop is asked between
    measurements, so it ends cleanly within one measurement; ``stop()`` returns at once and
    ``stopping`` stays True until the current measurement is finished."""

    def __init__(self):
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.last_summary: dict = {}
        self.last_error: str = ""
        self.project_root: str = ""
        self.once = False
        self.finished_at: float | None = None

    @property
    def alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def stopping(self) -> bool:
        return self.alive and self._stop.is_set()

    def start(self, settings, interval: float, log: Callable[[str, str], None], reprocess: bool = False,
              once: bool = False) -> bool:
        """``settings``: PipelineSettings (fixed), or a function returning them, called before
        every pass, so a setting changed while watching is used from the next pass on."""
        if self.alive:
            return False
        self._stop = threading.Event()
        stop = self._stop
        get = settings if callable(settings) else (lambda: settings)
        first = get()
        self.project_root = first.project_root
        self.once, self.last_summary, self.last_error, self.finished_at = once, {}, "", None

        def loop():
            nonlocal reprocess
            if not once:
                log(f"▶ SAXSpoint watch: {first.data_directory} every {interval:g} s", "info")
            else:
                log(f"▶ SAXSpoint run: one pass over {first.data_directory}", "info")
            last_dir = first.data_directory
            while not stop.is_set():
                try:
                    cur = get()
                    if cur.data_directory != last_dir:
                        log(f"  ↪ data directory now {cur.data_directory}", "info")
                        last_dir = cur.data_directory
                    self.last_summary = SaxspointPipeline(cur, log=log).run_once(reprocess=reprocess, stop=stop)
                    if reprocess and not once:
                        log(f"  ↻ reprocessed {len(self.last_summary.get('reduced', []))} measurement(s); from now on only new ones", "info")
                    reprocess = False                            # once, on the first pass
                    self.last_error = ""
                    w = self.last_summary.get("waiting", [])
                    if w and not once:
                        log(f"  … {len(w)} measurement(s) waiting: {w[0]}" + (" …" if len(w) > 1 else ""), "info")
                except Exception as e:                       # noqa: BLE001
                    self.last_error = str(e)
                    log(f"⛔ SAXSpoint pass failed: {e}", "error")
                if once:
                    break
                stop.wait(max(1.0, float(interval)))
            self.finished_at = time.time()
            if not once:
                log("■ SAXSpoint watch stopped", "info")

        self._thread = threading.Thread(target=loop, daemon=True, name="saxspoint-run" if once else "saxspoint-watch")
        self._thread.start()
        return True

    def stop(self, wait: float = 0.0) -> None:
        """Ask the pass to stop after the measurement it is on. ``wait`` s to wait for it (0: return at once)."""
        self._stop.set()
        if wait and self._thread is not None:
            self._thread.join(wait)
