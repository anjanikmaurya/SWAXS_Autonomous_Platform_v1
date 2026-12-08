"""SAXSpoint reduction settings: <project>/saxspoint.yml <-> PipelineSettings, and the watcher.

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

SETTINGS_FILE = "saxspoint.yml"
from .export import ExportOptions
_NESTED = {"frames": FrameOptions, "masks": MaskOptions, "integration": IntegrationOptions, "merge": MergeOptions,
           "exports": ExportOptions}
_SKIP = {"user_mask"}                                   # arrays are not settings
_TUPLES = {"threshold", "q_range", "method", "azimuth_range", "manual_centre_rc", "sector_centres_deg",
           "azimuthal_q", "cake_bins", "q_bounds", "sdd_ranges", "parts", "qmap_bins", "stitch_bins"}


def _sub(cls, d: dict):
    names = {f.name for f in fields(cls)}
    kw = {}
    for k, v in (d or {}).items():
        if k in names and k not in _SKIP:
            kw[k] = tuple(v) if isinstance(v, list) and k in _TUPLES else v
    return cls(**kw)


def settings_from_dict(d: dict, project_root: str) -> PipelineSettings:
    top = {f.name for f in fields(PipelineSettings)} - set(_NESTED)
    kw = {k: (tuple(v) if isinstance(v, list) else v) for k, v in (d or {}).items() if k in top}
    kw["project_root"] = project_root
    kw.setdefault("data_directory", str(Path(project_root) / "2D" / "SAXS"))
    for k, cls in _NESTED.items():
        kw[k] = _sub(cls, (d or {}).get(k, {}))
    return PipelineSettings(**kw)


def settings_to_dict(s: PipelineSettings) -> dict:
    d = asdict(s)
    d.pop("project_root", None)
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
    d = yaml.safe_load(p.read_text()) if p.is_file() else {}
    return settings_from_dict(d or {}, project_root)


def load_settings_file(path: str | Path, project_root: str) -> PipelineSettings:
    """Settings from any YAML file: a saxspoint.yml, or a config.yml with a ``saxspoint:`` section."""
    d = yaml.safe_load(Path(path).read_text()) or {}
    if isinstance(d.get("saxspoint"), dict):
        d = d["saxspoint"]
    return settings_from_dict(d, project_root)


def save_settings(s: PipelineSettings, path: str | Path | None = None) -> Path:
    p = Path(path) if path else Path(s.project_root) / SETTINGS_FILE
    p.write_text(yaml.safe_dump(settings_to_dict(s), sort_keys=False))
    return p


class SaxspointWatcher:
    """Runs ``SaxspointPipeline.run_once`` every ``interval`` s in a thread until stopped."""

    def __init__(self):
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.last_summary: dict = {}
        self.last_error: str = ""

    @property
    def alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, settings: PipelineSettings, interval: float, log: Callable[[str, str], None]) -> bool:
        if self.alive:
            return False
        self._stop = threading.Event()
        stop = self._stop

        def loop():
            pipe = SaxspointPipeline(settings, log=log)
            log(f"▶ SAXSpoint watch: {settings.data_directory} every {interval:g} s", "info")
            while not stop.is_set():
                try:
                    self.last_summary = pipe.run_once()
                    self.last_error = ""
                    w = self.last_summary.get("waiting", [])
                    if w:
                        log(f"  … {len(w)} measurement(s) waiting: {w[0]}" + (" …" if len(w) > 1 else ""), "info")
                except Exception as e:                       # noqa: BLE001
                    self.last_error = str(e)
                    log(f"⛔ SAXSpoint pass failed: {e}", "error")
                stop.wait(max(1.0, float(interval)))
            log("■ SAXSpoint watch stopped", "info")

        self._thread = threading.Thread(target=loop, daemon=True, name="saxspoint-watch")
        self._thread.start()
        return True

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)
