"""SAXSpoint 700: from the SAXSdrive data folder to the platform's 1D files.

One pass (``SaxspointPipeline.run_once``), called by the Reduction app's watcher:

1. list the SAXSdrive files (include / exclude patterns, standards skipped by name),
   group them into measurements (one panorama = one measurement);
2. a measurement is ready when all its tiles are there, or when no new tile has arrived
   for ``wait_tiles_s`` (then it is reduced and flagged as partial); a file must not have
   changed for ``file_settle_s``;
3. reduce it (integrate.py) -> extra/<sample>_<config>_<source>_<idx>_<DET>.dat;
4. re-merge every configuration of that sample seen so far (merge.py) -> the pipeline
   files in 1D/SAXS/Reduction and 1D/WAXS/Reduction. A file that already exists is moved
   to Reduction/superseded/ first: configurations can arrive hours apart;
5. manifest ``files`` entries, a report per sample, and the state of what is done.

Output names follow the beamline pattern, so Average, Background and Quality read them:
    <sample>_<idx>_SAXS.dat, <sample>_<idx>_WAXS.dat, <sample>_Mo_<idx>_WAXS.dat
The footer carries raw beamline numbers only (the parser keeps numbers only);
T, the geometry and the corrections go to the manifest.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable

import numpy as np

from .correct import FrameOptions, MaskOptions
from .geometry import CAL_FILE, CalibrationError, CalibrationTable
from .integrate import Curve, IntegrationOptions, reduce_measurement
from .merge import MergeOptions, Part, merge_sample
from .naming import (DEFAULT_EXCLUDE, DEFAULT_INCLUDE, DEFAULT_STANDARDS, FileInfo, detector_of,
                     is_excluded, is_standard, parse_path)
from .reader import ReadError, read_measurement
from .rebin import rebin_log
from .report_header import merged_header, raw_info, setting_code, setting_header
from .absolute import check_sources, scale_for
from .sample_table import match as table_match, read as read_table, resolve as resolve_table, tables as unit_tables

UNIT_KEYS = ("normalise_to", "thickness_mm", "thickness_by_name", "thickness_source", "composition", "composition_by_name",
             "density_g_cm3", "density_by_name", "units_skip", "absolute_factor", "sample_table", "fluorescence")
from .export import ExportOptions, compare_with_export, export_curve, find_saxsanalysis_export


def _walk(root: Path):
    """Every file under root, following linked folders (sorted, each real folder once)."""
    import os                                                           # noqa: PLC0415
    seen = set()
    out = []
    for d, dirs, files in os.walk(root, followlinks=True):
        real = os.path.realpath(d)
        if real in seen:
            dirs[:] = []
            continue
        seen.add(real)
        out += [Path(d) / f for f in files]
    return sorted(out)


def _png(img, path: Path, extent=None, title: str = "") -> None:
    """The stitched image as a PNG, with a colour scale chosen from the data (display.py)."""
    from .display import save_png                                       # noqa: PLC0415
    save_png(img, path, extent, title=title, origin="upper", label="counts per pixel (mean frame)",
             xlabel="x (mm, from the beam)", ylabel="y (mm)")


def load_mask_file(path: Path) -> np.ndarray:
    """A mask from .npy (True / non-zero = masked) or an image format fabio reads (.edf, ...)."""
    if not path.is_file():
        raise ReadError(f"mask file not found: {path}")
    if path.suffix.lower() == ".npy":
        a = np.load(path)
    else:
        import fabio                                                  # noqa: PLC0415
        a = fabio.open(str(path)).data
    return np.asarray(a) != 0

STATE_FILE = "saxspoint_reduction.json"          # in <project>/.swaxs_state/
SOURCE_CODE = {"Cu": 1, "Mo": 2}


MAX_TRIES = 3            # a measurement that fails this often with the same files is skipped until they change
STATE_SAVE_S = 20.0      # during a pass the state is written at most this often (and at the end, always)


def _rss_mb() -> float | None:
    """Resident memory of this process (MB), for the pass summary: a long run should stay flat."""
    try:
        import psutil                                                   # noqa: PLC0415
        return round(psutil.Process().memory_info().rss / 2 ** 20, 1)
    except Exception:                                                   # noqa: BLE001
        return None


@dataclass
class PipelineSettings:
    data_directory: str
    project_root: str
    output_directory: str = ""                   # blank: <project>/1D
    poni_directory: str = ""                     # blank: <project>/poni
    include: tuple = DEFAULT_INCLUDE
    exclude: tuple = DEFAULT_EXCLUDE
    standards: tuple = DEFAULT_STANDARDS
    file_settle_s: float = 5.0
    wait_tiles_s: float = 1800.0                 # counted from the last tile that arrived
    # tiles per panorama: 0 = automatic, per configuration, source and distance (December 2026: a 3 x 3 panorama
    # was assumed for all): the most tiles any measurement of that kind has in the data folder; while the newest
    # tile is younger than tile_gap_s a measurement waits, since more may still come. A number here, or per
    # kind in tiles_expected_by_config ({"SAXS_Cu_1598mm": 9}; without the distance: every distance), fixes it.
    tiles_expected: int = 0
    tiles_expected_by_config: dict = field(default_factory=dict)
    tile_gap_s: float = 300.0
    frames: FrameOptions = field(default_factory=FrameOptions)
    masks: MaskOptions = field(default_factory=MaskOptions)
    integration: IntegrationOptions = field(default_factory=IntegrationOptions)
    merge: MergeOptions = field(default_factory=MergeOptions)
    operator: str = ""
    # step 1
    sample_name: str = "folder"                  # folder / prot (Samples.xml: position -> name) / file
    protocol: str = "use"                        # use (when present) / file (protocol_file) / off
    protocol_file: str = ""
    thickness_source: str = "all"                # all (one value) / pat (by name) / file (the file's sample_thickness)
    absolute_factor: float | None = None         # K from the absolute-scale check (applied after background)
    exports: ExportOptions = field(default_factory=ExportOptions)
    # step 4: where the distance comes from
    geometry_source: str = "table"               # table (calibration per distance) / offset (file + offset) / stored
    geometry_offset_m: float = 0.0118
    interpolate: bool = False                    # between calibrated distances of the same source
    no_calibration: str = "refuse"               # refuse / offset (file geometry + geometry_offset_m)
    # step 8: background and absolute scale (optional, per sample; src/reduction/saxspoint/absolute.py)
    normalise_to: str = "relative"               # relative / mass (I/m, cm^2/g) / volume (I/t, cm^-1): applied per
    thickness_mm: float | None = None            #   configuration after its Blank is subtracted, before the merge
    thickness_by_name: dict = field(default_factory=dict)
    composition: str = ""                        # chemical formula for mu/rho (xraydb); "" = relative
    composition_by_name: dict = field(default_factory=dict)
    density_g_cm3: float | None = None           # volume units from T: t = m / density
    density_by_name: dict = field(default_factory=dict)
    units_skip: tuple = ("LaB6", "AgBeh", "Water", "GC", "Glassy")   # standards: never scaled
    sample_table: str = ""                       # CSV / Excel, one row per sample: composition, density, thickness
                                                 #   (sample_table.py); rows typed on the page win for the same name
    # step 7
    gapless: bool = True                         # integrate gapless (shifted) shots with the others
    stitch: bool = False                         # also a stitched 2D image (for looking, not for the 1D)
    stitch_bins: tuple | None = None             # None: one pixel pitch
    stitch_average: bool = True                  # average the pixels in a cell (else sum)
    stitch_overlap: str = "one"                  # where tiles overlap: one (the tile farthest from its edge) / average
    images_2d: tuple = ("detector", "qmap")      # 2D images per measurement: detector (stitched, mm), qmap, cake (q, chi)
    images_2d_formats: tuple = ("png",)          # png / jpg / tif / pdf / svg
    images_2d_data: tuple = ()                   # the arrays as well: npz (with axes) / tif (32-bit) / edf
    images_2d_folder: str = "SAXS/Reduction/2D"  # inside the output folder (1D/), or an absolute folder
    stitch_mask: str = "detector"                # detector (bad pixels, gaps, beamstop only) / all (as the 1D, with the holder shadow)
    stitch_qmap: bool = False
    stitch_cake: bool = False
    seam_check: bool = True
    seam_sigma: float = 3.0
    q_check: bool = True                         # q check of a standard (Test card, Fit now)
    q_check_limit: float = 0.005
    t_check: bool = True
    t_images_tol: float = 0.01                   # file T vs the two beam images
    # T relative to the Blank (empty holder) of the same configuration and source. At 59 mm the holder
    # and windows sit next to the detector and add counts round the beam in the transmitted-beam image:
    # the Blank reads T = 1.026 (Cu) / 1.019 (Mo), while at 478 and 1598 mm it reads 1.000. auto: only
    # where the Blank's T differs from 1 by more than t_blank_limit; always; off.
    tiles_excluded: dict = field(default_factory=dict)   # {"ExtremeWAXS_Cu": ["10"]}: per configuration (tiles.py)
    tile_exclusions: dict = field(default_factory=dict)  # {"FAU_C1 0001 ExtremeWAXS Cu": {"tiles": [...], "reason": ""}}
    t_blank: str = "auto"
    t_blank_limit: float = 0.005
    t_spread_tol: float = 0.0                    # T over the beam core (10-90 %): 0 = off (scattering samples spread it)
    i0_drift_tol: float = 0.05                   # I0 vs the last file of the same source
    t_between_tol: float = 0.02                  # T of SAXS vs WAXS of one sample
    t_fail: str = "review"                       # review (flag) / stop (do not write)
    # X-ray fluorescence in the Mo data (fluorescence.py): auto (when the sample's composition has an element Mo
    # excites and Cu does not, e.g. Ni) / on / off. A flat offset from the Cu/Mo overlap is subtracted from Mo.
    fluorescence: str = "auto"
    missing: str = "flag"                        # flag (refuse the file) / manual (use the values below)
    manual_i0: float | None = None
    manual_T: float | None = None

    @property
    def out_root(self) -> Path:
        return Path(self.output_directory) if self.output_directory else Path(self.project_root) / "1D"

    @property
    def poni_dir(self) -> Path:
        return Path(self.poni_directory) if self.poni_directory else Path(self.project_root) / "poni"


@dataclass
class Measurement_:
    key: tuple
    files: list[FileInfo]

    @property
    def sample(self) -> str:
        return self.files[0].sample

    @property
    def config(self) -> str:
        return self.files[0].config

    @property
    def source(self) -> str:
        return self.files[0].source

    @property
    def sdd_mm(self) -> int:
        return self.files[0].sdd_mm

    @property
    def repeat(self) -> str:
        return self.files[0].repeat

    @property
    def is_panorama(self) -> bool:
        return any(f.tile for f in self.files)

    def signature(self) -> list:
        return sorted([str(f.path), f.path.stat().st_size, round(f.path.stat().st_mtime, 3)] for f in self.files)


_CFG_NAME = {"ExtremeWAXS": "Extreme WAXS"}


def _nm(config: str, source: str) -> str:
    """'Extreme WAXS Mo': how a configuration is named in the log."""
    return f"{_CFG_NAME.get(config, config) or '(no configuration)'} {source}".strip()


def write_dat(path: Path, curve: Curve, header: list[str], footer: dict, setting=None) -> None:
    """Beamline-style .dat: '#' header, q I sigma columns, numeric YML footer. Atomic. ``setting``: per point,
    the code of the measurement setting it comes from (merged files: a 4th integer column)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    with open(part, "w", encoding="utf-8") as f:
        for h in header:
            if h:
                f.write(f"# {h}\n")
        if setting is None:
            f.write("#       q_nm^-1              I           sigma \n")
            for q, I, s in zip(curve.q, curve.I, curve.sigma):
                f.write(f"  {q:.6e}    {I:.6e}   {s:.6e}\n")
        else:
            f.write("#       q_nm^-1              I           sigma   setting\n")
            for q, I, s, c in zip(curve.q, curve.I, curve.sigma, setting):
                f.write(f"  {q:.6e}    {I:.6e}   {s:.6e}   {int(c)}\n")
        f.write("\n# METADATA INFORMATION (YML FORMAT)\n")
        for k, v in footer.items():
            if isinstance(v, (int, float)) and np.isfinite(v):
                f.write(f"# {k}: {v}\n")
    part.replace(path)


class SaxspointPipeline:
    def __init__(self, settings: PipelineSettings, log: Callable[[str, str], None] | None = None,
                 now: Callable[[], float] = time.time):
        self.s = settings
        self.log = log or (lambda msg, level="info": None)
        self.now = now
        self.state_path = Path(settings.project_root) / ".swaxs_state" / STATE_FILE
        self.state = self._load_state()

    # ── state ────────────────────────────────────────────────────────────────
    # ── what is done is recorded relative to the data folder, so a moved or renamed project
    #    (or the same data seen from another computer) is not reduced again ──────────────
    def _rel(self, p) -> str:
        p = Path(p)
        try:
            return p.resolve().relative_to(Path(self.s.data_directory).resolve()).as_posix()
        except (ValueError, OSError):
            return p.as_posix()

    def _out_rel(self, p) -> str:
        try:
            return Path(p).resolve().relative_to(self.s.out_root.resolve()).as_posix()
        except (ValueError, OSError):
            return str(p)

    def _out_abs(self, v: str) -> Path:
        """A configuration's curve: relative to the 1D folder (older records: absolute; when that
        no longer exists, the part after the last '<1D folder name>/')."""
        p = Path(v)
        if not p.is_absolute():
            return self.s.out_root / p
        if p.exists():
            return p
        parts = Path(v.replace("\\", "/")).parts
        idx = [i for i, x in enumerate(parts) if x == self.s.out_root.name]
        return self.s.out_root / Path(*parts[idx[-1] + 1:]) if idx and idx[-1] + 1 < len(parts) else p

    def state_key(self, m: "Measurement_") -> str:
        k = list(m.key)
        k[-1] = self._rel(k[-1])
        return json.dumps(k)

    def file_signature(self, m: "Measurement_") -> list:
        return sorted([self._rel(f.path), f.path.stat().st_size, round(f.path.stat().st_mtime, 3)] for f in m.files)

    def _migrate(self, st: dict) -> dict:
        """Records written before December 2026 used absolute paths: make them relative to the
        data folder, by its name (the part after the last '<data folder name>/')."""
        name = Path(self.s.data_directory).name
        def rel(v: str) -> str:
            if not isinstance(v, str) or not (v.startswith("/") or (len(v) > 2 and v[1] == ":")):
                return v
            parts = Path(v.replace("\\", "/")).parts
            idx = [i for i, x in enumerate(parts) if x == name]
            return Path(*parts[idx[-1] + 1:]).as_posix() if idx and idx[-1] + 1 < len(parts) else v
        done = {}
        for k, v in (st.get("done") or {}).items():
            try:
                kk = json.loads(k)
                kk[-1] = rel(kk[-1])
                if isinstance(v.get("signature"), list):
                    v["signature"] = sorted([rel(a), b, c] for a, b, c in v["signature"])
                done[json.dumps(kk)] = v
            except Exception:                                     # noqa: BLE001
                done[k] = v
        st["done"] = done
        return st

    @property
    def journal_path(self) -> Path:
        return self.state_path.with_suffix(".journal")

    def _load_state(self) -> dict:
        try:
            st = self._migrate(json.loads(self.state_path.read_text()))
        except Exception:                                         # noqa: BLE001
            st = {"done": {}, "parts": {}}
        # measurements finished after the last full save (a crash or a kill): one JSON line each
        try:
            lines = self.journal_path.read_text().splitlines() if self.journal_path.is_file() else []
        except OSError:
            lines = []
        for line in lines:
            try:
                e = json.loads(line)
            except ValueError:                                    # a line cut short by the crash
                continue
            st.setdefault("done", {})[e["k"]] = e["done"]
            if e.get("sk"):
                st.setdefault("parts", {}).setdefault(e["sk"], {})[e["pk"]] = e["part"]
                tm = st.setdefault("to_merge", [])
                if json.loads(e["sk"]) not in tm:
                    tm.append(json.loads(e["sk"]))
        return st

    def _journal(self, k: str, sk: str | None = None, pk: str | None = None) -> None:
        """Record one finished measurement at once, cheaply (the full state is written at most every
        STATE_SAVE_S): a kill loses nothing, and the cost does not grow with the run."""
        e = {"k": k, "done": self.state["done"][k]}
        if sk:
            e.update(sk=sk, pk=pk, part=self.state["parts"][sk][pk])
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.journal_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(_jsonable(e), separators=(",", ":")) + "\n")
            f.flush()
        self._save_state()

    def _save_state(self, force: bool = False) -> None:
        """Atomic, compact; during a pass at most every STATE_SAVE_S (the state grows with every
        measurement, about 4 kB each: a long autonomous run must not rewrite it after each one).
        A crash loses at most that much progress, which is simply reduced again."""
        now = time.time()
        if not force and now - getattr(self, "_saved_at", 0.0) < STATE_SAVE_S:
            self._dirty = True
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, separators=(",", ":")))
        tmp.replace(self.state_path)
        try:
            self.journal_path.unlink()                               # now in the full state
        except FileNotFoundError:
            pass
        self._saved_at, self._dirty = now, False

    # ── discovery ────────────────────────────────────────────────────────────
    def measurements(self) -> tuple[list[Measurement_], dict]:
        root = Path(self.s.data_directory)
        groups: dict[tuple, list[FileInfo]] = {}
        skipped = {"standards": 0, "excluded": 0, "unknown_name": 0}
        for p in _walk(root):
            if not p.is_file() or p.suffix.lower() not in (".h5z", ".h5", ".nxs"):
                continue
            if is_excluded(p, self.s.include, self.s.exclude):
                skipped["excluded"] += 1
                continue
            if is_standard(p, self.s.standards):
                skipped["standards"] += 1
                continue
            info = parse_path(p)
            if info is None:
                skipped["unknown_name"] += 1
                continue
            if self.s.sample_name == "prot":
                info = self._protocol_name(info)
            groups.setdefault(info.measurement_key, []).append(info)
        ms = [Measurement_(k, sorted(v, key=lambda f: f.tile)) for k, v in groups.items()]
        self._seen_tiles = {}
        for m in ms:                              # the panorama of each kind, as measured (for automatic tiles)
            key = (m.config, m.source, m.sdd_mm)
            self._seen_tiles[key] = max(self._seen_tiles.get(key, 0), len(m.files))
        return ms, skipped

    def expected_tiles(self, m) -> int:
        """Tiles a full measurement of this kind has (see tiles_expected)."""
        from .tiles import per_kind                                     # noqa: PLC0415
        by = per_kind(self.s.tiles_expected_by_config, m.config, m.source, m.sdd_mm)
        if by:
            return int(by)
        if self.s.tiles_expected:
            return int(self.s.tiles_expected)
        return max(getattr(self, "_seen_tiles", {}).get((m.config, m.source, m.sdd_mm), 0), len(m.files), 1)

    def protocol(self):
        if getattr(self, "_proto", None) is None:
            from .protocol import Protocol, read_protocol              # noqa: PLC0415
            if self.s.protocol == "off":
                self._proto = Protocol()
            else:
                self._proto = read_protocol(self.s.data_directory,
                                            self.s.protocol_file if self.s.protocol == "file" and self.s.protocol_file else None)
        return self._proto

    def _protocol_name(self, info: FileInfo) -> FileInfo:
        """FAU_C1 -> the protocol's name for position C1 (+ the position, so names stay unique)."""
        import dataclasses                                              # noqa: PLC0415
        mpos = re.search(r"_([A-Z]\d{1,2})$", info.sample)
        if not mpos:
            return info
        name = self.protocol().name_for(mpos.group(1))
        return dataclasses.replace(info, sample=f"{name}_{mpos.group(1)}") if name else info

    def standards(self) -> list[Measurement_]:
        """The calibration standards found (by name), grouped like measurements: for Fit now
        and the q check. Not reduced as samples."""
        root = Path(self.s.data_directory)
        groups: dict[tuple, list[FileInfo]] = {}
        for p in _walk(root):
            if p.is_file() and p.suffix.lower() in (".h5z", ".h5", ".nxs") and is_standard(p, self.s.standards):
                info = parse_path(p)
                if info is not None:
                    groups.setdefault(info.measurement_key, []).append(info)
        return [Measurement_(k, sorted(v, key=lambda f: f.tile)) for k, v in groups.items()]

    def ready(self, m: Measurement_) -> tuple[bool, str]:
        now = self.now()
        mt = [f.path.stat().st_mtime for f in m.files]
        if now - max(mt) < self.s.file_settle_s:
            return False, "a file is still being written"
        n_exp = self.expected_tiles(m)
        from .tiles import per_kind                                     # noqa: PLC0415
        auto = not (per_kind(self.s.tiles_expected_by_config, m.config, m.source, m.sdd_mm) or self.s.tiles_expected)
        if m.is_panorama and auto and now - max(mt) < self.s.tile_gap_s:
            return False, f"waiting: the last tile is {now - max(mt):.0f} s old, more may come ({len(m.files)} so far)"
        if not m.is_panorama or len(m.files) >= n_exp:
            return True, ""
        if now - max(mt) >= self.s.wait_tiles_s:
            return True, f"partial panorama: {len(m.files)} of {n_exp} tiles"
        return False, f"waiting for tiles ({len(m.files)} of {n_exp})"

    # ── one pass ─────────────────────────────────────────────────────────────
    def fingerprint(self) -> str:
        """A short hash of the settings that change the result (not folders, waits or the
        operator), stored with each reduced measurement so a later pass can tell whether it
        was reduced with the current settings."""
        import hashlib                                                  # noqa: PLC0415
        d = _jsonable(asdict(self.s))
        for k in ("data_directory", "project_root", "operator", "file_settle_s", "wait_tiles_s", "exports") + UNIT_KEYS:
            d.pop(k, None)                                              # step 8 only redoes the merge after background
        d.get("masks", {}).pop("user_mask", None)
        cal = self.s.poni_dir / CAL_FILE
        d["_calibration"] = cal.read_text() if cal.is_file() else ""
        return hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()[:12]

    def run_once(self, reprocess: bool = False, stop=None) -> dict:
        """One pass. ``reprocess``: reduce every measurement again, even unchanged ones.
        ``stop``: a threading.Event (or a function returning True) asked after every measurement:
        a stop then ends the pass cleanly, within one measurement. Progress is recorded after every
        measurement, so stopping (or the app being killed) never makes finished work be redone,
        and samples whose merged files were not yet written are merged on the next pass."""
        stop_asked = (stop.is_set if hasattr(stop, "is_set") else stop) or (lambda: False)
        self._blank_cache = None
        cal = CalibrationTable.load(self.s.poni_dir / CAL_FILE)
        ms, skipped = self.measurements()
        fp = self.fingerprint()
        summary = {"reduced": [], "waiting": [], "refused": [], "skipped": skipped, "written": [],
                   "found": len(ms), "unchanged": 0, "older_settings": 0, "stopped": False, "to_do": 0,
                   "data_directory": self.s.data_directory, "data_directory_exists": Path(self.s.data_directory).is_dir()}
        t_start = time.time()
        self._n_warn = 0
        if not summary["data_directory_exists"]:
            self.log(f"⛔ data directory not found: {self.s.data_directory}", "error")
        touched: set[tuple] = set(tuple(x) for x in self.state.get("to_merge", []))   # left by a stopped pass
        blank_T = self._blank_transmissions(ms)
        order = sorted(ms, key=lambda m: min(f.path.stat().st_mtime for f in m.files))
        n_steps = 3 if self.s.merge.when == "after" else 2
        if order:
            self.log(f"── Step 1 of {n_steps} · 2D → 1D: each measurement ({len(order)} found; unchanged ones are skipped)", "header")
        for n_m, m in enumerate(order):
            if stop_asked():
                summary["stopped"] = True
                summary["to_do"] = len(order) - n_m
                self.log(f"■ stopped: {len(summary['reduced'])} reduced in this pass, {len(order) - n_m} measurement(s) "
                         "not looked at yet (they are taken up on the next run)", "warn")
                break
            k = self.state_key(m)
            sig = self.file_signature(m)
            done = self.state["done"].get(k, {})
            tb = self._t_blank_for(m, blank_T)
            from .tiles import tiles_out                                 # noqa: PLC0415
            tx = tiles_out(self.s, m.sample, self._index(m), m.config, m.source, m.sdd_mm)
            if not reprocess and done.get("signature") == sig and "failed" in done:
                if int(done.get("tries", 0)) >= MAX_TRIES:
                    summary["refused"].append(f"{m.sample} {m.config} {m.source}: failed {done['tries']} times, skipped "
                                              f"until its files change or Reprocess ({done['failed']})")
                    continue
            elif not reprocess and done.get("signature") == sig and done.get("t_blank") != (tb[0] if tb else None) \
                    and "refused" not in done:
                self.log(f"↻ {m.sample} {m.config} {m.source}: the Blank's T changed, reduced again", "info")
            elif not reprocess and done.get("signature") == sig and sorted(done.get("tiles_out") or []) != sorted(tx) \
                    and "refused" not in done:
                self.log(f"↻ {m.sample} {m.config} {m.source}: tiles left out changed ({', '.join(tx) or 'none'}), "
                         "reduced again", "info")
            elif not reprocess and done.get("signature") == sig:
                summary["unchanged"] += 1
                if done.get("settings") != fp:
                    summary["older_settings"] += 1
                continue
            ok, why = self.ready(m)
            if not ok:
                summary["waiting"].append(f"{m.sample} {m.config} {m.source}: {why}")
                continue
            try:
                c = self._calibration(cal, m)
            except CalibrationError as e:
                summary["refused"].append(f"{m.sample} {m.config} {m.source}: {e}")
                self.log(f"⛔ {m.sample} {m.config} {m.source}: {e}", "error")
                continue
            if not self.s.gapless:
                m = Measurement_(m.key, [f for f in m.files if "gapless" not in f.path.name.lower()]) \
                    if any("gapless" not in f.path.name.lower() for f in m.files) else m
            self._n_left_out = sum(1 for f in m.files if (f.tile or "") in tx)
            if tx and any((f.tile or "") not in tx for f in m.files):         # tiles left out (rule / this measurement)
                m = Measurement_(m.key, [f for f in m.files if (f.tile or "") not in tx])
            self.log(f"… {n_m + 1}/{len(order)}  {m.sample} · {_nm(m.config, m.source)} · {m.sdd_mm} mm · "
                     f"{len(m.files)} file(s): {m.files[0].path.name}" + (" …" if len(m.files) > 1 else ""), "info")
            try:                                  # one bad file must not stop the pass (long, unattended runs)
                try:
                    tiles = [read_measurement(f.path) for f in m.files]
                except ReadError as e:
                    summary["refused"].append(f"{m.sample}: {e}")
                    self.log(f"⛔ {e}", "error")
                    continue
                if self.s.missing == "manual":
                    for t in tiles:
                        if not (np.isfinite(t.i0) and t.i0 > 0) and self.s.manual_i0:
                            t.i0 = float(self.s.manual_i0); t.i_exit = t.i0 * float(self.s.manual_T or 1.0)
                        if not (np.isfinite(t.transmittance) and t.transmittance > 0) and self.s.manual_T:
                            t.transmittance = float(self.s.manual_T)
                for t in tiles:
                    t.t_file = t.transmittance
                    if tb and np.isfinite(t.transmittance):
                        t.transmittance = t.transmittance / tb[0]
                if not all(np.isfinite(t.i0) and t.i0 > 0 and np.isfinite(t.transmittance) and t.transmittance > 0
                           for t in tiles):
                    summary["refused"].append(f"{m.sample} {m.config}: no I0 or T in the file")
                    self.log(f"⛔ {m.sample} {m.config} {m.source}: the file has no I0 or T (a test or alignment image?)",
                             "error")
                    self.state["done"][k] = {"signature": sig, "at": self.now(), "refused": "no I0 or T"}
                    continue
                if not all(t.all_corrections_applied for t in tiles):
                    summary["refused"].append(f"{m.sample} {m.config}: a detector correction was not applied")
                    self.log(f"⛔ {m.sample} {m.config}: the file says count rate / flat field / pixel mask "
                             "was not applied by the detector", "error")
                    continue
                t0 = time.time()
                masks = self._masks_for(m)
                iopts = self.s.integration
                if self.s.exports.ascii2d and not iopts.qmap:                  # the 2D ASCII export needs the q-map
                    import dataclasses                                          # noqa: PLC0415
                    iopts = dataclasses.replace(iopts, qmap=True)
                curve = reduce_measurement(tiles, c, frames=self.s.frames, masks=masks, opts=iopts)
                curve.meta["raw"] = raw_info(m, tiles, self.s.data_directory)    # for the data-file report
                if tb:
                    curve.meta["t_blank"] = {"T_blank": tb[0], "blank": tb[1], "T_file": tiles[0].t_file}
                if tx:
                    curve.meta["tiles_out"] = tx
                if curve.q.size < 10:
                    summary["refused"].append(f"{m.sample} {m.config}: no valid points after masking")
                    self.log(f"⛔ {m.sample} {m.config} {m.source}: no valid points after masking", "error")
                    continue
                flags = self._checks(m, tiles, curve)
                if self.s.t_check and self.s.t_fail == "stop" and any(f.startswith("T") or f.startswith("I0") for f in flags):
                    summary["refused"].append(f"{m.sample} {m.config} {m.source}: {'; '.join(flags)}")
                    self.log(f"⛔ {m.sample} {m.config} {m.source}: not written (transmission check: {'; '.join(flags)})", "error")
                    continue
                if why:
                    flags.append(why)
                curve.meta["flags"] = flags
                idx = self._index(m)
                det = detector_of(m.config, m.sdd_mm)
                part_path = self.s.out_root / det / "Reduction" / "extra" / \
                    f"{m.sample}_{m.config}_{m.source}_{idx:04d}_{det}.dat"
                write_dat(part_path, curve, setting_header(self.s, m.sample, idx, m.config, m.source, curve.meta, kind="reduced",
                                                           q_max=float(curve.q.max()), legacy=self._header(m, curve)),
                          self._footer(tiles[0], curve))
                self._write_extra(part_path, curve)
                if self.s.exports.compare and m.config in (self.s.exports.compare_configs or ()):
                    ex = find_saxsanalysis_export(m.files[0].path.parent.parent, m.sample, m.config, m.source,
                                                  self.s.exports.compare_pattern)
                    if ex is not None:
                        cq, cI = curve.q, curve.I
                        if self.s.exports.compare_mode == "counts":       # like for like: no corrections, counts
                            import dataclasses                              # noqa: PLC0415
                            cc = reduce_measurement(tiles, c, frames=self.s.frames, masks=masks,
                                                    opts=dataclasses.replace(iopts, mode="counts", statistic="mean",
                                                                             npt_mode="auto", rebin="no", desmear="off"))
                            cq, cI = cc.q, cc.I
                        cmpres = compare_with_export(cq, cI, ex, self.s.exports.compare_mode, self.s.exports.compare_limit)
                        curve.meta["compare_saxsanalysis"] = cmpres
                        self.log(f"  ≟ {m.sample} {m.config} {m.source} vs {ex.name}: shape within "
                                 f"{100 * cmpres.get('shape_deviation_median', float('nan')):.1f} % (median), ratio "
                                 f"{cmpres.get('ratio_median', float('nan')):.4g}"
                                 + ("" if cmpres.get("pass") else "  ⚠ above the limit"), "ok" if cmpres.get("pass") else "warn")
                flags += self._panorama_extras(m, tiles, c, masks, part_path)
                self._frame_extras(m, tiles, c, masks, part_path)
                self._images_2d(m, tiles, c, masks, idx)
                if self.s.integration.rebin == "res" and curve.q.size > 2:
                    from .rebin import resample                                # noqa: PLC0415
                    rq, rI, rs = resample(curve.q, curve.I, curve.sigma, self.s.integration.resample_points,
                                          self.s.integration.resample_grid)
                    write_dat(part_path.with_name(part_path.stem + "_resampled.dat"), Curve(rq, rI, rs),
                              ["RESAMPLED (interpolated): points are correlated; for display or grid matching only, never for fitting"], {})
                sk = json.dumps([m.sample, idx])
                self.state["parts"].setdefault(sk, {})[f"{m.config}_{m.source}"] = {
                    "path": self._out_rel(part_path), "config": m.config, "source": m.source, "meta": _jsonable(curve.meta)}
                self.state["done"][k] = {"signature": sig, "at": self.now(), "settings": fp, "t_blank": tb[0] if tb else None,
                                         "tiles_out": sorted(tx)}
                touched.add((m.sample, idx))
                self.state["to_merge"] = sorted([list(t) for t in touched])
                self._journal(k, sk, f"{m.config}_{m.source}")          # progress survives a stop, a crash or a kill
                summary["reduced"].append(f"{m.sample} {m.config} {m.source} ({len(tiles)} tiles, {time.time() - t0:.1f} s)")
                self.log(f"✓ {m.sample} · {_nm(m.config, m.source)} · {len(tiles)} tile(s) · T {tiles[0].transmittance:.3f} · "
                         f"{len(curve.q)} points · {time.time() - t0:.1f} s", "ok")
                for fl in flags:
                    self._warn(f"   ⚠ {fl}")
                del tiles, curve
                import gc                                                   # noqa: PLC0415
                gc.collect()
            except Exception as e:                                       # noqa: BLE001
                tries = int(done.get("tries", 0)) + 1 if "failed" in done else 1
                self.state["done"][k] = {"signature": sig, "at": self.now(), "failed": f"{type(e).__name__}: {e}"[:300],
                                         "tries": tries}
                summary["refused"].append(f"{m.sample} {m.config} {m.source}: failed ({type(e).__name__}: {e})")
                self.log(f"⛔ {m.sample} {m.config} {m.source}: reduction failed (try {tries} of {MAX_TRIES}): "
                         f"{type(e).__name__}: {e}", "error")
                self._journal(k)
                import gc                                               # noqa: PLC0415
                gc.collect()
        pend = self.state.setdefault("pending", {})
        for sk in list(pend):
            s_, i_ = json.loads(sk)
            touched.add((s_, i_))
        after: set[tuple] = set()
        if touched:
            self.log(f"── Step 2 of {n_steps} · merge each sample's configurations ({len(touched)} sample(s))"
                     + (" · before background, kept for reference: use the Subtracted files" if n_steps == 3 else ""), "header")
        for sample, idx in sorted(touched):
            if self._should_wait(sample, idx, summary):
                continue
            pend.pop(json.dumps([sample, idx]), None)
            try:
                summary["written"] += self._merge_and_write(sample, idx)
            except Exception as e:                                       # noqa: BLE001
                self.log(f"⛔ {sample} {idx:04d}: merge failed ({type(e).__name__}: {e}); tried again next pass", "error")
                continue
            if self.s.merge.when == "after":
                after.add((sample, idx))
            self.state["to_merge"] = [t for t in self.state.get("to_merge", []) if tuple(t) != (sample, idx)]
            self._save_state()
        ufp = self.units_fingerprint()
        if self.s.merge.when == "after" and self.state.get("units_fp") not in (None, ufp):
            self.log("↻ step-8 settings or the sample table changed: all samples are merged after background again", "info")
            after |= {tuple(json.loads(k)) for k in self.state.get("parts", {})}
        self.state["units_fp"] = ufp
        if after:                                                      # merge after background
            if any(self.is_blank(s_) for s_, _ in after):              # a new Blank: every sample again
                after |= {tuple(json.loads(k)) for k in self.state.get("parts", {})}
            todo = [t for t in sorted(after) if not self.is_blank(t[0])]
            if todo:
                self.log(f"── Step 3 of {n_steps} · subtract each configuration's Blank, scale per mass, merge "
                         f"({len(todo)} sample(s)) → 1D/<det>/Subtracted/", "header")
            for sample, idx in sorted(after):
                if not self.is_blank(sample):
                    try:
                        summary["written"] += self._merge_and_write(sample, idx, after_background=True)
                    except Exception as e:                               # noqa: BLE001
                        self.log(f"⛔ {sample} {idx:04d}: merge after background failed ({type(e).__name__}: {e})", "error")
        self.state["to_merge"] = [t for t in self.state.get("to_merge", []) if (t[0], t[1]) in
                                  {tuple(json.loads(k)) for k in self.state.get("pending", {})}]
        self._save_state(force=True)
        summary["memory_mb"] = _rss_mb()
        summary["seconds"] = round(time.time() - t_start, 1)
        summary["warnings"] = self._n_warn
        return summary

    def _warn(self, msg: str) -> None:
        self._n_warn = getattr(self, "_n_warn", 0) + 1
        self.log(msg, "warn")

    # ── pieces ───────────────────────────────────────────────────────────────
    def _index(self, m: Measurement_) -> int:
        """1 for the first measurement of a sample, 2 for a repeat in a subfolder, ..."""
        if not m.repeat:
            return 1
        digits = "".join(ch for ch in m.repeat.split()[0] if ch.isdigit())
        return int(digits) if digits else 2

    def _should_wait(self, sample: str, idx: int, summary: dict) -> bool:
        if self.s.merge.late != "wait":
            return False
        planned = set(self.protocol().sdd_mm)
        if not planned:
            return False
        sk = json.dumps([sample, idx])
        have = {round((r.get("meta") or {}).get("sdd_stored_mm") or 0) for r in self.state["parts"].get(sk, {}).values()}
        missing = sorted(d for d in planned if not any(abs(d - h) <= 3 for h in have))
        if not missing:
            return False
        first = self.state.setdefault("pending", {}).setdefault(sk, self.now())
        if self.now() - first >= self.s.merge.wait_configs_s:
            self.log(f"  ⌛ {sample}: still missing {missing} mm after {self.s.merge.wait_configs_s / 60:.0f} min: merging what is there", "warn")
            return False
        summary["waiting"].append(f"{sample}: waiting for the protocol's distances {missing} mm")
        return True

    def _images_2d(self, m, tiles, cal, masks, idx: int) -> list[str]:
        """The detector image, the q-map and the cake of this measurement (images.py), for the eye."""
        kinds = [k for k in (self.s.images_2d or ()) if k in ("detector", "qmap", "cake")]
        if not kinds:
            return []
        import dataclasses                                              # noqa: PLC0415
        from . import images                                            # noqa: PLC0415
        from .integrate import _prepare                                 # noqa: PLC0415
        try:
            mo = dataclasses.replace(masks, shadow="off", shadow_by_config={})   # every measured pixel
            geoms, _, mlist, _, comb, *_ = _prepare(tiles, cal, self.s.frames, mo, self.s.integration, light=True)
            folder = Path(self.s.images_2d_folder)
            folder = folder if folder.is_absolute() else self.s.out_root / folder
            base = folder / f"{m.sample}_{m.config}_{m.source}_{idx:04d}"
            c0 = comb[0]
            nfr = len(c0.used) if c0.used else tiles[0].frames.shape[0]
            what = (f"{m.sample} {m.config} {m.source}, L = {geoms[0].distance_m * 1e3:.1f} mm, "
                    f"{len(tiles)} tile(s), {nfr} x {c0.count_time:g} s")
            out = []
            counts = images._counts(comb, tiles)                         # once for every image
            for k in kinds:
                im = {"detector": images.detector_image, "qmap": images.qmap_image,
                      "cake": images.cake_image}[k](tiles, geoms, mlist, comb, counts=counts)
                out += images.write(im, base.with_name(base.name + "_" + k), title=what,
                                    formats=self.s.images_2d_formats, data=self.s.images_2d_data)
            del geoms, mlist, comb, counts
            return out
        except Exception as e:                                          # noqa: BLE001
            self.log(f"  2D images of {m.sample} {m.config} {m.source} not written: {e}", "warn")
            return []

    def _panorama_extras(self, m, tiles, cal, masks, part_path: Path) -> list[str]:
        if len(tiles) < 2 or not (self.s.stitch or self.s.seam_check):
            return []
        from .integrate import _prepare                                # noqa: PLC0415
        from .panorama import seam_check, stitch                        # noqa: PLC0415
        geoms, ginfo, mlist, minfo, comb, data, var, flats, norms = _prepare(tiles, cal, self.s.frames, masks,
                                                                             self.s.integration)
        flags = []
        if self.s.seam_check:
            sc = seam_check(tiles, geoms, mlist, comb, flats, norms, self.s.seam_sigma)
            for b in sc["flagged"]:
                flags.append(f"seam: tiles {m.files[b['tiles'][0]].tile} / {m.files[b['tiles'][1]].tile} differ by "
                             f"{b['median_sigma']:.1f} sigma (ratio {b['ratio']:.3f})")
        if self.s.stitch:
            smask = mlist
            if self.s.stitch_mask == "detector":
                # the image shows every measured pixel: the holder shadow and the 2theta cut are
                # for the 1D curves (they are real, and seeing them in 2D is the check); only
                # bad pixels, module gaps, beamstop and direct beam are left out
                import dataclasses                                      # noqa: PLC0415
                from .correct import build_masks                        # noqa: PLC0415
                smask, _ = build_masks(tiles, geoms, dataclasses.replace(masks, shadow="off", shadow_by_config={}))
            st = stitch(tiles, geoms, smask, comb, average=self.s.stitch_average, overlap=self.s.stitch_overlap,
                        bins=tuple(self.s.stitch_bins) if self.s.stitch_bins else None)
            base = part_path.with_name(part_path.stem + "_stitched")
            np.savez_compressed(base.with_suffix(".npz"), **st)
            if "detector" not in (self.s.images_2d or ()):            # else step 8 draws it (images.py)
                _png(st["image"], base.with_suffix(".png"), st["extent_mm"],
                     title=f"{m.sample} {m.config} {m.source}: {len(tiles)} tile(s)")
            if self.s.stitch_qmap or self.s.stitch_cake:
                from .pixels import cake, pixel_set, qmap                  # noqa: PLC0415
                ps = pixel_set(tiles, geoms, mlist, comb, flats, norms)
                if self.s.stitch_qmap:
                    qx, qy, M, V = qmap(ps)
                    np.savez_compressed(base.with_name(base.name + "_qmap.npz"), qx=qx, qy=qy, I=M, var=V)
                if self.s.stitch_cake:
                    cq, cchi, cI = cake(ps, 500, 360)
                    np.savez_compressed(base.with_name(base.name + "_cake.npz"), q=cq, chi=cchi, I=cI)
        return flags

    def _frame_extras(self, m, tiles, cal, masks, part_path: Path) -> None:
        import copy                                                     # noqa: PLC0415
        fo = self.s.frames
        if fo.each_frame:
            n = tiles[0].frames.shape[0]
            for i in range(n):
                f1 = copy.copy(fo); f1.mode, f1.frames, f1.frames_text, f1.reject_outliers = "frames", [i], "", False
                c1 = reduce_measurement(tiles, cal, frames=f1, masks=masks, opts=self.s.integration)
                write_dat(part_path.parent / "frames" / f"{part_path.stem}_f{i + 1:04d}.dat", c1,
                          [f"frame {i + 1} of {n} (time series)"], {})
                ex = self.s.exports
                if "frame" in ex.parts and c1.q.size and (ex.ascii or ex.pdh or ex.atsas or ex.nexus):
                    me = {k: c1.meta.get(k) for k in ("sdd_stored_mm", "wavelength_nm", "temperature_C",
                                                     "sample_x_mm", "sample_y_mm")}
                    me.update({"sample": m.sample, "frame": i + 1})
                    export_curve(self.s.out_root, part_path.stem, c1.q, c1.I, c1.sigma, me, ex)
        if fo.per_file and len(tiles) > 1:
            for t, f in zip(tiles, m.files):
                c1 = reduce_measurement([t], cal, frames=fo, masks=masks, opts=self.s.integration)
                if c1.q.size:
                    write_dat(part_path.with_name(part_path.stem + f"_tile{f.tile or 'x'}.dat"), c1,
                              [f"one input file: {f.path.name}"], {})

    def _calibration(self, cal: CalibrationTable, m: Measurement_):
        from .geometry import Calibration                              # noqa: PLC0415
        src = self.s.geometry_source
        if src == "stored":
            return Calibration(m.sdd_mm, m.source, offset_m=0.0, origin="stored distance (uncorrected, tests only)")
        if src == "offset":
            return Calibration(m.sdd_mm, m.source, offset_m=self.s.geometry_offset_m,
                               origin=f"file geometry + {self.s.geometry_offset_m * 1e3:.2f} mm")
        try:
            return cal.get(m.sdd_mm, m.source)
        except CalibrationError:
            if self.s.interpolate:
                c = cal.interpolate(m.sdd_mm, m.source)
                if c is not None:
                    return c
            if self.s.no_calibration == "offset":
                return Calibration(m.sdd_mm, m.source, offset_m=self.s.geometry_offset_m,
                                   origin=f"no calibration: file geometry + {self.s.geometry_offset_m * 1e3:.2f} mm")
            raise

    def _masks_for(self, m: Measurement_):
        """The mask options, with this distance's mask file loaded when masks come from files."""
        import copy                                                    # noqa: PLC0415
        mo = copy.copy(self.s.masks)
        if mo.source in ("file", "draw"):
            name = mo.files.get(str(m.sdd_mm)) or mo.files.get(m.sdd_mm)
            if name:
                p = Path(name) if Path(name).is_absolute() else self.s.poni_dir / name
                mo.user_mask = load_mask_file(p)
        return mo

    def _checks(self, m: Measurement_, tiles, curve: Curve) -> list[str]:
        f = []
        t0 = tiles[0]
        T = t0.transmittance
        tol = max(3 * np.sqrt(max(t0.transmittance_var, 0.0)), 0.002)
        if not (0 < T <= 1.0 + tol):
            f.append(f"T = {T:.4f} above 1 (beyond its uncertainty)" if T > 1 else f"T = {T:.4f}")
        if not self.s.t_check:
            return f + ([f"{len(tiles) + getattr(self, '_n_left_out', 0)} of {self.expected_tiles(m)} tiles"] if len(tiles) + getattr(self, '_n_left_out', 0) < self.expected_tiles(m)
                        and m.is_panorama else [])
        if t0.direct_beam is not None and t0.transmitted_beam is not None:
            a = np.nansum(t0.direct_beam); b = np.nansum(t0.transmitted_beam)
            Tf = getattr(t0, "t_file", T)                                    # as in the file, before the Blank
            if a > 0 and abs(b / a - Tf) / max(Tf, 1e-9) > self.s.t_images_tol:
                f.append(f"transmission: file {Tf:.3f}, beam images {b / a:.3f} ({100 * abs(b / a - Tf) / max(Tf, 1e-9):.0f} % apart): "
                         "the absolute level of this measurement is less certain")
        if self.s.t_spread_tol > 0:
            from .preview import transmission_checks                       # noqa: PLC0415
            tc = transmission_checks(t0)
            sp = tc.get("spread")
            if sp is not None and np.isfinite(sp) and sp > self.s.t_spread_tol:
                f.append(f"T over the beam core varies {100 * sp:.1f} % ({tc['spot_min']:.3f} to {tc['spot_max']:.3f})")
        last = self.state.setdefault("last_i0", {}).get(m.source)
        if last and abs(t0.i0 / last - 1) > self.s.i0_drift_tol:
            f.append(f"incident beam (I0) {100 * (t0.i0 / last - 1):+.1f} % from the previous {m.source} measurement: source drift?")
        self.state["last_i0"][m.source] = float(t0.i0)
        if len(tiles) + getattr(self, '_n_left_out', 0) < self.expected_tiles(m) and m.is_panorama:
            f.append(f"{len(tiles) + getattr(self, '_n_left_out', 0)} of {self.expected_tiles(m)} tiles")
        return f

    def _write_extra(self, part_path: Path, curve: Curve) -> None:
        """Extra integration types next to the configuration's curve, in extra/."""
        for name, val in (curve.extra or {}).items():
            if isinstance(val[0], str) and val[0] == "map":
                _, qx, qy, M, V = val
                gx, gy = np.meshgrid(qx, qy)
                ok = np.isfinite(M)
                out = part_path.with_name(part_path.stem + f"_{name}.txt")
                with open(out, "w") as fh:
                    pass
                from .export import write_ascii_2d                         # noqa: PLC0415
                write_ascii_2d(out, gx[ok], gy[ok], M[ok], V[ok])          # the SAXSanalysis 2D ASCII layout
                continue
            if isinstance(val[0], str) and val[0] == "cake":
                _, q, chi, I = val
                out = part_path.with_name(part_path.stem + f"_{name}.txt")
                with open(out, "w") as fh:
                    fh.write("# cake I(q, chi): first row q (nm^-1), first column chi (deg)\n")
                    np.savetxt(fh, np.vstack([np.r_[np.nan, q], np.c_[chi, I]]), fmt="%.6e")
            else:
                x, I, sg = val
                write_dat(part_path.with_name(part_path.stem + f"_{name}.dat"), Curve(x, I, sg),
                          [f"extra integration: {name}"], {})

    def _header(self, m: Measurement_, curve: Curve) -> list[str]:
        g = curve.meta.get("geometry", {})
        return [f"SAXSpoint 700 reduction (src/reduction/saxspoint), {time.strftime('%Y-%m-%dT%H:%M:%S')}",
                f"Sample: {m.sample}  Configuration: {m.config}  Source: {m.source}  Stored SDD: {m.sdd_mm} mm",
                f"Distance used: {g.get('distance_m', float('nan')) * 1e3:.2f} mm ({g.get('calibration', '')})",
                f"Beam centre: {g.get('centre_from', '')}, shift {g.get('centre_shift_px')} px",
                f"Normalisation: {curve.meta.get('mode')}; corrections: {', '.join(curve.meta.get('corrections', []))}",
                (f"T relative to the Blank: {curve.meta['t_blank']['T_file']:.4f} / {curve.meta['t_blank']['T_blank']:.4f} "
                 f"({curve.meta['t_blank']['blank']})" if curve.meta.get("t_blank") else ""),
                ("Tiles left out: " + "; ".join(f"{t} ({why})" for t, why in curve.meta["tiles_out"].items())
                 if curve.meta.get("tiles_out") else ""),
                f"Mask: {json.dumps({k: v for k, v in curve.meta.get('mask', {}).items() if k != 'masked_fraction'})}",
                f"Tiles: {curve.meta.get('tiles')}; points: {len(curve.q)}"]

    @staticmethod
    def _footer(t, curve: Curve) -> dict:
        g = curve.meta.get("geometry", {})
        return {"i0": t.i0, "bstop": t.i_exit, "absorber": t.absorber_attenuation, "Seconds": float(np.nanmean(t.count_time)),
                "sdd": t.distance_m * 1e3, "sdd_used": g.get("distance_m", np.nan) * 1e3,
                "wavelength_nm": t.wavelength_m * 1e9, "source": SOURCE_CODE.get(t.source, 0),
                "TEMP": t.sample_temperature_K - 273.15 if np.isfinite(t.sample_temperature_K) else -1.0}

    def _blank_transmissions(self, ms) -> dict:
        """(config, source) -> (T of the latest Blank measurement, its name), from the file headers."""
        out = {}
        if self.s.t_blank == "off":
            return out
        # the same Blank as _blank_parts: per configuration the last Blank sample in name order, its
        # highest repeat index (December 2026: by file time here, by name there; with two Blanks they differed)
        for m in sorted(ms, key=lambda x: (x.sample, self._index(x))):
            if not self.is_blank(m.sample):
                continue
            try:
                f = min(m.files, key=lambda f: 0 if f.tile in ("11", "") else 1)
                T = float(read_measurement(f.path, images=False).transmittance)
            except Exception:                                           # noqa: BLE001
                continue
            if np.isfinite(T) and T > 0:
                out[(m.config, m.source)] = (round(T, 6), f"{m.sample} {m.config} {m.source}")
        return out

    def _t_blank_for(self, m, blank_T: dict):
        tb = blank_T.get((m.config, m.source))
        if not tb or self.s.t_blank == "off":
            return None
        if self.s.t_blank == "auto" and abs(tb[0] - 1) <= self.s.t_blank_limit:
            return None
        return tb

    def _load_parts(self, sample: str, idx: int) -> list[Part]:
        parts = []
        for rec in self.state["parts"].get(json.dumps([sample, idx]), {}).values():
            p = self._out_abs(rec["path"])
            if not p.is_file():
                continue
            a = np.loadtxt(p, comments="#", ndmin=2)
            if a.shape[0] < 2 or a.shape[1] < 3:
                continue
            parts.append(Part(rec["config"], rec["source"], Curve(a[:, 0], a[:, 1], a[:, 2], rec.get("meta", {})),
                              rec.get("meta", {})))
        return parts

    def is_blank(self, sample: str) -> bool:
        pat = (self.s.merge.blank or "").lower()
        return bool(pat) and pat in sample.lower()

    def _blank_parts(self, exclude: str = "") -> dict[tuple[str, str], tuple[Part, str]]:
        key = (exclude, len(self.state.get("parts", {})), id(self.state.get("parts")))
        hit = getattr(self, "_blank_cache", None)
        if hit and hit[0] == key:
            return hit[1]
        out = self._blank_parts_load(exclude)
        self._blank_cache = (key, out)
        return out

    def _blank_parts_load(self, exclude: str = "") -> dict[tuple[str, str], tuple[Part, str]]:
        """(config, source) -> (the Blank's curve, its name): per configuration the latest Blank
        measurement that has it (the highest index of the last Blank sample in name order)."""
        out = {}
        keys = sorted((json.loads(k) for k in self.state.get("parts", {})), key=lambda t: (t[0], t[1]))
        for b_sample, b_idx in keys:
            if b_sample == exclude or not self.is_blank(b_sample):
                continue
            for p in self._load_parts(b_sample, b_idx):
                out[(p.config, p.source)] = (p, f"{b_sample}_{b_idx:04d}")
        return out

    def _subtracted_parts(self, sample: str, parts: list[Part]) -> tuple[list[Part], list[str]]:
        """Each configuration minus the Blank's same configuration and source, at scale 1 (both
        are already divided by t, I0, T and the solid angle). A configuration without its Blank is
        left out, never merged unsubtracted with subtracted ones."""
        from src.background.core import _subtract                         # noqa: PLC0415
        blanks = self._blank_parts(exclude=sample)
        out, notes = [], []
        for p in parts:
            b = blanks.get((p.config, p.source))
            if b is None:
                notes.append(f"{p.config} {p.source}: no Blank measured in this configuration, left out")
                continue
            bp, name = b
            from .merge import _Cover                                    # noqa: PLC0415
            good = np.isfinite(bp.curve.I) & (bp.curve.I > 0)
            if good.sum() < 10:
                notes.append(f"{p.config} {p.source}: the Blank ({name}) has no valid points, left out")
                continue
            inside = _Cover(bp.curve).valid(p.curve.q)                  # never extrapolate the Blank
            q, I, sg = _subtract(p.curve.q, p.curve.I, p.curve.sigma, bp.curve.q, bp.curve.I, bp.curve.sigma, 1.0)
            ok = np.isfinite(I) & np.isfinite(sg) & inside
            q, I, sg = q[ok], I[ok], sg[ok]
            meta = {**p.meta, "blank": name, "blank_files": list((bp.meta.get("raw") or {}).get("files") or [])}
            sc = self._scale(sample, p, bp)
            meta["units"] = sc
            if sc.get("divide"):
                I, sg = I / sc["divide"], sg / sc["divide"]
            elif sc.get("note"):
                notes.append(f"{p.config} {p.source}: {sc['note']}")
            out.append(Part(p.config, p.source, Curve(q, I, sg, p.curve.meta), meta))
        if self.s.normalise_to in ("mass", "volume"):
            units = {p.meta["units"].get("units") for p in out}
            if len(units) > 1:                                         # never merge scaled with relative
                keep = [p for p in out if p.meta["units"].get("divide")]
                if keep:
                    for p in out:
                        if not p.meta["units"].get("divide"):
                            notes.append(f"{p.config} {p.source}: relative while the others are scaled, left out")
                    out = keep
            sdd = {(p.config, p.source): p.meta.get("sdd_stored_mm") for p in out}
            notes += check_sources({(p.config, p.source, sdd[(p.config, p.source)]): p.meta["units"] for p in out})
        return out, notes

    def units_fingerprint(self) -> str:
        """Step 8's settings and the sample table's content: a change redoes only the merge after background."""
        import hashlib                                                  # noqa: PLC0415
        d = {k: _jsonable(getattr(self.s, k, None)) for k in UNIT_KEYS}
        p = resolve_table(self.s.project_root, self.s.sample_table)
        d["_table"] = read_table(p)["rows"] if p is not None else []
        return hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()[:12]

    def _unit_settings(self):
        """The settings step 8 uses: the page's tables over the sample table's rows (the page wins)."""
        import dataclasses                                              # noqa: PLC0415
        comp, dens, thick, rows = unit_tables(self.s.project_root, self.s.sample_table)
        if getattr(self, "_table_logged", None) != self.s.sample_table and self.s.sample_table:
            p = resolve_table(self.s.project_root, self.s.sample_table)
            for e in read_table(p)["errors"][:20]:
                self.log(f"sample table: {e}", "warn")
            self._table_logged = self.s.sample_table
        s = dataclasses.replace(self.s, composition_by_name={**comp, **(self.s.composition_by_name or {})},
                                density_by_name={**dens, **(self.s.density_by_name or {})},
                                thickness_by_name={**thick, **(self.s.thickness_by_name or {})})
        return s, rows

    @staticmethod
    def _t_raw(meta: dict) -> float:
        tb = meta.get("t_blank")
        return float(tb["T_file"]) if tb else float(meta.get("transmittance") or np.nan)

    def _scale(self, sample: str, p: Part, bp: Part) -> dict:
        """Step 8 for one configuration: Beer-Lambert with T / T_Blank (same configuration and source)."""
        if self.s.normalise_to not in ("mass", "volume"):
            return {"mode": "relative", "units": "partial absolute", "divide": None}
        Ts, Tb = self._t_raw(p.meta), self._t_raw(bp.meta)
        T_s = Ts / Tb if Tb and np.isfinite(Tb) else np.nan
        var = float(p.meta.get("transmittance_var") or 0.0) / (Tb * Tb) if Tb else 0.0
        ft = p.meta.get("sample_thickness_m")
        try:
            ft = float(ft) if ft is not None and np.isfinite(float(ft)) and float(ft) > 0 else None
        except (TypeError, ValueError):
            ft = None
        us, rows = self._unit_settings()
        sc = scale_for(us, sample, T_s, var, p.meta.get("wavelength_nm") or 0.0, file_thickness_mm=ft * 1e3 if ft else None)
        pat = table_match(sample, rows)
        page = table_match(sample, list(self.s.composition_by_name or {}) + list(self.s.density_by_name or {}))
        if pat and not (page and len(page) >= len(pat)):
            sc["table"] = f"{Path(self.s.sample_table).name} row {rows[pat]} ({pat})"
        return sc

    def _merge_and_write(self, sample: str, idx: int, after_background: bool = False) -> list[str]:
        parts = self._load_parts(sample, idx)
        if not parts:
            return []
        notes = []
        self._lognotes = []                                   # shown under the sample's ✓ line, not before it
        self._first_line = True
        if after_background:
            parts, notes = self._subtracted_parts(sample, parts)
            self._lognotes += [("⚠", n) for n in notes]
            if not parts:
                for kind, n in self._lognotes:
                    self._warn(f"   {sample}: {n}") if kind == "⚠" else self.log(f"   {sample}: {n}", "info")
                return []
        parts = self._fluorescence(sample, parts)
        written = []
        footer_src = sorted(parts, key=lambda p: p.step)[0]
        merged = merge_sample(parts, self.s.merge)
        own = {}                                   # each setting in its own file (users choose the q range themselves)
        for p in parts:
            d_ = detector_of(p.config, int(round(p.meta.get("sdd_stored_mm") or 0)))
            own[f"{p.config} {p.source}"] = (d_, f"{sample}_{p.config}_{p.source}_{idx:04d}_{d_}"
                                            + ("_sub.dat" if after_background else ".dat"))
        siblings = [f"{d_}/{'Subtracted' if after_background else 'Reduction'}/extra/{n}" for d_, n in own.values()]
        used_of = {}
        for _, (_c, _i) in merged.items():
            for u in _i.get("used", []):
                used_of.setdefault(u["part"], u)
        if after_background:                       # the subtracted settings, one file each (before the merge)
            for p in parts:
                d_, n = own[f"{p.config} {p.source}"]
                pm = {**p.meta, "blank": p.meta.get("blank")}
                write_dat(self.s.out_root / d_ / "Subtracted" / "extra" / n, p.curve,
                          setting_header(self.s, sample, idx, p.config, p.source, pm, kind="subtracted",
                                         units=p.meta.get("units"), q_max=float(p.curve.q.max()) if p.curve.q.size else None,
                                         used=used_of.get(f"{p.config} {p.source}"),
                                         legacy=[f"SAXSpoint 700 reduction (src/reduction/saxspoint), {time.strftime('%Y-%m-%dT%H:%M:%S')}",
                                                 f"Sample: {sample}  Configuration: {p.config}  Source: {p.source}  (background subtracted)",
                                                 self._units_line([p])]),
                          {"i0": pm.get("i0", np.nan), "bstop": pm.get("i_exit", np.nan), "Seconds": pm.get("count_time_s", np.nan),
                           "sdd": pm.get("sdd_stored_mm", np.nan), "wavelength_nm": pm.get("wavelength_nm", np.nan),
                           "source": SOURCE_CODE.get(pm.get("source", ""), 0)})
        for tag, (curve, info) in merged.items():
            det = "SAXS" if tag in ("SAXS",) else ("WAXS" if tag.endswith("WAXS") or tag == "WAXS" else "SAXS")
            if tag in ("SAXS", "WAXS"):
                name = f"{sample}_{idx:04d}_{tag}.dat"
            elif re.fullmatch(r"[A-Z][a-z]?_WAXS", tag):                # a second source in its own file: Mo_WAXS ...
                name, det = f"{sample}_{tag.split('_')[0]}_{idx:04d}_WAXS.dat", "WAXS"
            elif tag == "SWAXS":
                name, det = f"{sample}_{idx:04d}_SAXS.dat", "SAXS"
            elif tag == "full":                                         # msplit: the merged curve, before the cut
                name, det = f"{sample}_{idx:04d}_merged.dat", "SAXS"
            elif tag.startswith("q") and "_" in tag:                   # q ranges: q0_SAXS, q1_WAXS ...
                rng, det = tag.split("_", 1)
                name = f"{sample}_{rng}_{idx:04d}_{det}.dat"
            elif tag.endswith("mm"):                                  # per distance: 1598mm
                det = "SAXS" if int(tag[:-2]) >= 1000 else "WAXS"
                name = f"{sample}_{tag}_{idx:04d}_{det}.dat"
            elif re.fullmatch(r"[A-Z][a-z]?", tag):                   # per source
                det = "SAXS" if tag == "Cu" else "WAXS"
                name = f"{sample}_{tag}_{idx:04d}_{det}.dat"
            else:
                det = detector_of(tag.split("_")[0], 0)
                name = f"{sample}_{tag.replace('_', '')}_{idx:04d}_{det}.dat"
            if after_background:
                name = name[:-4] + "_sub.dat"
            path = self.s.out_root / det / ("Subtracted" if after_background else "Reduction") / ("extra" if tag == "full" else "") / name
            if path.exists():
                sup = path.parent / "superseded" / f"{path.stem}_{time.strftime('%Y%m%dT%H%M%S')}{path.suffix}"
                sup.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), sup)
            meta = footer_src.meta
            hdr = [f"SAXSpoint 700 reduction (src/reduction/saxspoint), {time.strftime('%Y-%m-%dT%H:%M:%S')}",
                   f"Sample: {sample}  Output: {tag}  Merged: {', '.join(info.get('parts', []))}",
                   (f"Merged first, then cut at q = {info['cut'][0] if info['cut'][0] is not None else '-inf'} to "
                    f"{info['cut'][1] if info['cut'][1] is not None else 'inf'} nm^-1" if info.get("cut") else
                    ("Merged curve before the q cut" if tag == "full" else "")),
                   f"Overlaps: {json.dumps(info.get('overlaps', []))}",
                   f"Overlap rule: {info.get('overlap', '')}; used: "
                   + "; ".join(f"{u['part']} {u['q_from']:g}-{u['q_to']:g}" for u in info.get("used", []))
                   + (f"; scaled: {json.dumps(info['scaled'])}" if info.get("scaled") else "")
                   + (f"; offsets: {json.dumps(info['offsets'])}" if info.get("offsets") else ""),
                   ("Level at each join: " + "; ".join(
                       f"{j['from']} -> {j['to']} at q {j['q_join']:g}: x {j['scale']:.4f}"
                       + (f" + {j['offset']:.4g}" if j.get("offset") else "")
                       + (f", overlap {j['overlap'][0]:g}-{j['overlap'][1]:g} ({j['width']:g} nm^-1)" if j.get("overlap") else ", no overlap")
                       + f" ({j['how']})" for j in info["joins"])) if info.get("joins") else "",
                   (("Merged after background: each configuration minus the Blank's same configuration at scale 1 ("
                     + ", ".join(sorted({p.meta.get('blank', '') for p in parts})) + ")"
                     + (f"; {'; '.join(notes)}" if notes else "")) if after_background else ""),
                   self._units_line(parts) if after_background else
                   "Units: partial absolute, 1/sr per incident photon (t . I0 . T . solid angle; per mass / per volume in the *_sub.dat after background)",
                   f"Flags: {'; '.join(info.get('flags', []) + notes) or 'none'}"]
            foot = {"i0": meta.get("i0", np.nan), "bstop": meta.get("i_exit", np.nan),
                    "Seconds": meta.get("count_time_s", np.nan), "sdd": meta.get("sdd_stored_mm", np.nan),
                    "wavelength_nm": meta.get("wavelength_nm", np.nan),
                    "source": SOURCE_CODE.get(meta.get("source", ""), 0)}
            tb = self._t_between(parts)
            if tb:
                info.setdefault("flags", []).append(tb)
            extra_codes: dict = {}
            names = curve.meta.get("part") if isinstance(curve.meta, dict) else None
            if names is None or len(names) != curve.q.size:
                names = [info.get("parts", ["?"])[0]] * curve.q.size
            codes = [setting_code(str(n), extra_codes) for n in names]
            legend = {str(n): setting_code(str(n), extra_codes) for n in dict.fromkeys(names)}
            hdr = merged_header(self.s, sample, idx, tag, info, parts, after_background=after_background, legacy=hdr,
                                codes=legend, siblings=siblings)
            write_dat(path, curve, hdr, foot, setting=codes)
            if self.s.integration.fit_copy and curve.q.size > 20 and tag != "full":
                lq, lI, ls = rebin_log(curve.q, curve.I, curve.sigma, points=self.s.integration.fit_copy_points)
                write_dat(path.parent / "extra" / f"{path.stem}_log.dat", Curve(lq, lI, ls),
                          [f"log-binned copy of {path.name} for fitting ({len(lq)} points, weighted averaging)"], foot)
            self._manifest(path, det, sample, idx, info, parts, stage="subtracted" if after_background else "reduced")
            written.append(str(path))
            ex = self.s.exports
            if ex.ascii or ex.pdh or ex.atsas or ex.nexus:
                meta_e = {"sdd_stored_mm": meta.get("sdd_stored_mm"), "wavelength_nm": meta.get("wavelength_nm"),
                          "sample": sample, "index": idx, "temperature_C": meta.get("temperature_C"),
                          "sample_x_mm": meta.get("sample_x_mm"), "sample_y_mm": meta.get("sample_y_mm")}
                written += export_curve(self.s.out_root, path.stem, curve.q, curve.I, curve.sigma, meta_e, ex)   # *_sub after background
            rel = path.relative_to(self.s.out_root.parent) if self.s.out_root.parent in path.parents else path
            first, self._first_line = self._first_line, False
            self.log((f"✓ {sample} → {rel}" if first else f"   also → {rel}"), "ok")
            if first:
                for kind, n in getattr(self, "_lognotes", []):
                    self._warn(f"   ⚠ {n}") if kind == "⚠" else self.log(f"   • {n}", "info")
            # the join levels before background include the holder and air: in the header only when the
            # subtracted files are made too (they are the ones to use)
            if after_background or self.s.merge.when != "after":
                for fl in info.get("flags", []):
                    self._warn(f"   ⚠ {fl}")
        if not after_background:
            self._report(sample, idx, parts)
        self._lognotes = None
        return written

    def _fluorescence(self, sample: str, parts: list[Part]) -> list[Part]:
        """Subtract the flat fluorescence offset from each Mo configuration that has a Cu partner at the same
        distance (Setup step 8, Fluorescence). Records what was done in the part's meta (the header shows it)."""
        from .fluorescence import excited_elements, flat_offset          # noqa: PLC0415
        from .merge import _reliable_end                                  # noqa: PLC0415
        mode = getattr(self.s, "fluorescence", "auto") or "auto"
        out = list(parts)
        for i, p in enumerate(parts):
            if p.source == "Cu":
                continue
            cu = next((x for x in parts if x.config == p.config and x.source == "Cu"), None)
            note = {"mode": mode, "applied": False}
            if mode == "off":
                note["why"] = "switched off (Setup, step 8)"
            elif cu is None:
                note["why"] = "no Cu measurement at this distance to compare with"
            else:
                els = []
                if mode == "auto":
                    us, _rows = self._unit_settings()
                    from .absolute import by_name                         # noqa: PLC0415
                    comp = (p.meta.get("units") or {}).get("composition") or by_name(sample, us.composition, us.composition_by_name)
                    els = excited_elements(comp) if comp else []
                    if not comp:
                        note["why"] = "no composition for this sample: not checked"
                    elif not els:
                        note["why"] = f"{comp}: no element that {p.source} excites and Cu does not"
                if mode == "on" or els:
                    jq = sorted(float(x) for x in (self.s.merge.join_q or ()) if x)
                    # the operator's Cu -> Mo join: the largest typed join both cover (not the first, which is SAXS -> WAXS)
                    q_hi = max((x for x in jq if p.curve.q.min() < x <= cu.curve.q.max()), default=None)
                    q_hi = q_hi or _reliable_end(cu.curve, self.s.merge.reliable_rel or 0.15)
                    f = flat_offset(cu.curve, p.curve, q_hi=q_hi)
                    if f is None:
                        note["why"] = "too few points where Cu and Mo overlap"
                    elif f["offset"] <= 2 * f["err"]:
                        note.update(f, why="no significant extra level in Mo")
                    else:
                        c = Curve(p.curve.q, p.curve.I - f["offset"], np.sqrt(p.curve.sigma ** 2 + f["err"] ** 2), p.curve.meta)
                        note.update(f, applied=True, elements=els)
                        out[i] = Part(p.config, p.source, c, {**p.meta, "fluorescence": note})
                        msg = (f"X-ray fluorescence in {_nm(p.config, p.source)}: {100 * f['offset'] / f['level_mo']:.0f} % of its level "
                               f"removed (flat {f['offset']:.3g}, from the Cu overlap at q {f['q_lo']:.3g}-{f['q_hi']:.3g} nm⁻¹)"
                               + (f"; {els[0].split(' (')[0]}" + (" ..." if len(els) > 1 else "") if els else ""))
                        if getattr(self, "_lognotes", None) is not None:
                            self._lognotes.append(("•", msg))
                        else:
                            self.log("   • " + msg, "info")
                        continue
            out[i] = Part(p.config, p.source, p.curve, {**p.meta, "fluorescence": note})
        return out

    def _t_between(self, parts: list[Part]) -> str:
        if not self.s.t_check:
            return ""
        T = {p.config: p.meta.get("transmittance") for p in parts if p.source == "Cu"}
        a, b = T.get("SAXS"), T.get("WAXS")
        if a and b and abs(a / b - 1) > self.s.t_between_tol:
            return f"T SAXS {a:.4f} vs WAXS {b:.4f}"
        return ""

    @staticmethod
    def _units_line(parts: list[Part]) -> str:
        """Header line of step 8: the units and, per configuration, what they came from."""
        us = [p.meta.get("units") or {} for p in parts]
        if not any(u.get("divide") for u in us):
            return "Units: partial absolute (" + "; ".join(sorted({u["note"] for u in us if u.get("note")}) or ["not scaled"]) + ")"
        def one(p):
            u = p.meta["units"]
            bits = [f"T/T_Blank {u['T_s']:.4f}" if u.get("T_s") else "",
                    f"mu/rho {u['mu_rho_cm2_g']:.4g} cm^2/g" if u.get("mu_rho_cm2_g") else "",
                    (f"m {u['areal_mass_g_cm2']:.4g}" + (f" +- {u['areal_mass_err']:.2g}" if u.get("areal_mass_err") else "")
                     + " g/cm^2") if u.get("areal_mass_g_cm2") else "",
                    f"t {u['thickness_cm'] * 10:.4g} mm ({u.get('from', '')})" if u.get("thickness_cm") else "",
                    f"x K {u['K']:g}" if u.get("K") else "absolute without a standard"]
            bits.append(f"from {u['table']}" if u.get("table") else "")
            return f"{p.config} {p.source}: " + ", ".join(b for b in bits if b)
        u0 = next(u for u in us if u.get("divide"))
        return (f"Units: {u0['units']} per sr, absolute (primary-beam method, no standard needed) ({u0.get('composition') or ''}); "
                + "; ".join(one(p) for p in parts))

    def _sample_units(self, sample: str, parts: list[Part] | None = None) -> dict:
        """What step 8 did, for the manifest: per configuration the units, T / T_Blank, mu/rho,
        areal mass or thickness and K (empty for relative)."""
        if self.s.normalise_to == "relative":
            return {}
        per = {f"{p.config}_{p.source}": _jsonable(p.meta.get("units") or {}) for p in parts or []}
        applied = any(v.get("divide") for v in per.values())
        return {"normalise_to": self.s.normalise_to, "applied": applied, "per_configuration": per,
                "units": next((v["units"] for v in per.values() if v.get("divide")), "partial absolute")}

    def _manifest(self, path: Path, det: str, sample: str, idx: int, info: dict, parts: list[Part],
                  stage: str = "reduced") -> None:
        try:
            from src.manifest import make_provenance, put_file_entries   # noqa: PLC0415
            prov = make_provenance("reduction", input_files=[], user=self.s.operator,
                                   config={"instrument": "saxspoint700", "merge": asdict(self.s.merge),
                                           "integration": _jsonable(asdict(self.s.integration))})
            meta = {"instrument": "saxspoint700", "merged": info.get("parts", []),
                    "blanks": sorted({p.meta.get("blank") for p in parts if p.meta.get("blank")}),
                    "overlaps": info.get("overlaps", []), "flags": info.get("flags", []),
                    "absolute_units": self._sample_units(sample, parts),
                    "configurations": {f"{p.config}_{p.source}": {
                        "transmittance": p.meta.get("transmittance"), "geometry": p.meta.get("geometry"),
                        "mask": p.meta.get("mask"), "corrections": p.meta.get("corrections"),
                        "frames": p.meta.get("frames"), "flags": p.meta.get("flags")} for p in parts}}
            put_file_entries(self.s.project_root, [dict(                 # O3: this one row only
                path=path, stage=stage, detector=det.lower(), keyword=sample, scan_idx=idx,
                metadata=_jsonable(meta), provenance=prov,
                quality_flags=list(info.get("flags", [])))])
        except Exception as e:                                    # noqa: BLE001
            self.log(f"[manifest] {e}", "warn")

    def _report(self, sample: str, idx: int, parts: list[Part]) -> None:
        rep = self.s.out_root / "reports" / f"{sample}_{idx:04d}_reduction.json"
        rep.parent.mkdir(parents=True, exist_ok=True)
        rep.write_text(json.dumps({"sample": sample, "index": idx, "settings": _jsonable(asdict(self.s)),
                                   "configurations": {f"{p.config}_{p.source}": _jsonable(p.meta) for p in parts}},
                                  indent=1, default=str))


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return None if x.size > 16 else x.tolist()
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    return x
