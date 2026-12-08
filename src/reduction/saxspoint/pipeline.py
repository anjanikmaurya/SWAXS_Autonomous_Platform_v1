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
    tiles_expected: int = 9                      # a 3 x 3 panorama
    frames: FrameOptions = field(default_factory=FrameOptions)
    masks: MaskOptions = field(default_factory=MaskOptions)
    integration: IntegrationOptions = field(default_factory=IntegrationOptions)
    merge: MergeOptions = field(default_factory=MergeOptions)
    operator: str = ""
    # step 1
    sample_name: str = "folder"                  # folder / file (protocol: not built yet)
    # step 4: where the distance comes from
    geometry_source: str = "table"               # table (calibration per distance) / offset (file + offset) / stored
    geometry_offset_m: float = 0.0118
    interpolate: bool = False                    # between calibrated distances of the same source
    no_calibration: str = "refuse"               # refuse / offset (file geometry + geometry_offset_m)
    # step 5
    normalise_to: str = "relative"               # relative / volume / mass: volume and mass are carried to the
    thickness_mm: float | None = None            #   manifest and applied after the Blank is subtracted
    thickness_by_name: dict = field(default_factory=dict)
    composition: str = ""
    composition_by_name: dict = field(default_factory=dict)
    t_check: bool = True
    t_images_tol: float = 0.01                   # file T vs the two beam images
    i0_drift_tol: float = 0.05                   # I0 vs the last file of the same source
    t_between_tol: float = 0.02                  # T of SAXS vs WAXS of one sample
    t_fail: str = "review"                       # review (flag) / stop (do not write)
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


def write_dat(path: Path, curve: Curve, header: list[str], footer: dict) -> None:
    """Beamline-style .dat: '#' header, q I sigma columns, numeric YML footer. Atomic."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    with open(part, "w", encoding="utf-8") as f:
        for h in header:
            f.write(f"# {h}\n")
        f.write("#       q_nm^-1              I           sigma \n")
        for q, I, s in zip(curve.q, curve.I, curve.sigma):
            f.write(f"  {q:.6e}    {I:.6e}   {s:.6e}\n")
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
    def _load_state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text())
        except Exception:                                         # noqa: BLE001
            return {"done": {}, "parts": {}}

    def _save_state(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1))
        tmp.replace(self.state_path)

    # ── discovery ────────────────────────────────────────────────────────────
    def measurements(self) -> tuple[list[Measurement_], dict]:
        root = Path(self.s.data_directory)
        groups: dict[tuple, list[FileInfo]] = {}
        skipped = {"standards": 0, "excluded": 0, "unknown_name": 0}
        for p in sorted(root.rglob("*")):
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
            groups.setdefault(info.measurement_key, []).append(info)
        return [Measurement_(k, sorted(v, key=lambda f: f.tile)) for k, v in groups.items()], skipped

    def ready(self, m: Measurement_) -> tuple[bool, str]:
        now = self.now()
        mt = [f.path.stat().st_mtime for f in m.files]
        if now - max(mt) < self.s.file_settle_s:
            return False, "a file is still being written"
        if not m.is_panorama or len(m.files) >= self.s.tiles_expected:
            return True, ""
        if now - max(mt) >= self.s.wait_tiles_s:
            return True, f"partial panorama: {len(m.files)} of {self.s.tiles_expected} tiles"
        return False, f"waiting for tiles ({len(m.files)} of {self.s.tiles_expected})"

    # ── one pass ─────────────────────────────────────────────────────────────
    def run_once(self) -> dict:
        cal = CalibrationTable.load(self.s.poni_dir / CAL_FILE)
        ms, skipped = self.measurements()
        summary = {"reduced": [], "waiting": [], "refused": [], "skipped": skipped, "written": []}
        touched: set[tuple] = set()
        for m in sorted(ms, key=lambda m: min(f.path.stat().st_mtime for f in m.files)):
            k = json.dumps(list(m.key))
            sig = m.signature()
            if self.state["done"].get(k, {}).get("signature") == sig:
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
            curve = reduce_measurement(tiles, c, frames=self.s.frames, masks=masks, opts=self.s.integration)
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
            write_dat(part_path, curve, self._header(m, curve), self._footer(tiles[0], curve))
            self._write_extra(part_path, curve)
            sk = json.dumps([m.sample, idx])
            self.state["parts"].setdefault(sk, {})[f"{m.config}_{m.source}"] = {
                "path": str(part_path), "config": m.config, "source": m.source, "meta": _jsonable(curve.meta)}
            self.state["done"][k] = {"signature": sig, "at": self.now()}
            touched.add((m.sample, idx))
            summary["reduced"].append(f"{m.sample} {m.config} {m.source} ({len(tiles)} tiles, {time.time() - t0:.1f} s)")
            self.log(f"✓ {m.sample} {m.config} {m.source}: {len(tiles)} tiles, T = {tiles[0].transmittance:.3f}"
                     + (f"  ⚠ {'; '.join(flags)}" if flags else ""), "warn" if flags else "ok")
        for sample, idx in sorted(touched):
            summary["written"] += self._merge_and_write(sample, idx)
        self._save_state()
        return summary

    # ── pieces ───────────────────────────────────────────────────────────────
    def _index(self, m: Measurement_) -> int:
        """1 for the first measurement of a sample, 2 for a repeat in a subfolder, ..."""
        if not m.repeat:
            return 1
        digits = "".join(ch for ch in m.repeat.split()[0] if ch.isdigit())
        return int(digits) if digits else 2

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
        if mo.source == "file":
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
            return f + ([f"{len(tiles)} of {self.s.tiles_expected} tiles"] if len(tiles) < self.s.tiles_expected
                        and m.is_panorama else [])
        if t0.direct_beam is not None and t0.transmitted_beam is not None:
            a = np.nansum(t0.direct_beam); b = np.nansum(t0.transmitted_beam)
            if a > 0 and abs(b / a - T) / max(T, 1e-9) > self.s.t_images_tol:
                f.append(f"T from the beam images {b / a:.4f} vs file {T:.4f}")
        last = self.state.setdefault("last_i0", {}).get(m.source)
        if last and abs(t0.i0 / last - 1) > self.s.i0_drift_tol:
            f.append(f"I0 changed {100 * (t0.i0 / last - 1):+.1f} % from the last {m.source} file")
        self.state["last_i0"][m.source] = float(t0.i0)
        if len(tiles) < self.s.tiles_expected and m.is_panorama:
            f.append(f"{len(tiles)} of {self.s.tiles_expected} tiles")
        return f

    def _write_extra(self, part_path: Path, curve: Curve) -> None:
        """Extra integration types next to the configuration's curve, in extra/."""
        for name, val in (curve.extra or {}).items():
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
                f"Mask: {json.dumps({k: v for k, v in curve.meta.get('mask', {}).items() if k != 'masked_fraction'})}",
                f"Tiles: {curve.meta.get('tiles')}; points: {len(curve.q)}"]

    @staticmethod
    def _footer(t, curve: Curve) -> dict:
        g = curve.meta.get("geometry", {})
        return {"i0": t.i0, "bstop": t.i_exit, "Seconds": float(np.nanmean(t.count_time)),
                "sdd": t.distance_m * 1e3, "sdd_used": g.get("distance_m", np.nan) * 1e3,
                "wavelength_nm": t.wavelength_m * 1e9, "source": SOURCE_CODE.get(t.source, 0),
                "TEMP": t.sample_temperature_K - 273.15 if np.isfinite(t.sample_temperature_K) else -1.0}

    def _merge_and_write(self, sample: str, idx: int) -> list[str]:
        sk = json.dumps([sample, idx])
        parts = []
        for rec in self.state["parts"].get(sk, {}).values():
            p = Path(rec["path"])
            if not p.is_file():
                continue
            a = np.loadtxt(p, comments="#", ndmin=2)
            if a.shape[0] < 2 or a.shape[1] < 3:
                continue
            parts.append(Part(rec["config"], rec["source"], Curve(a[:, 0], a[:, 1], a[:, 2], rec.get("meta", {})),
                              rec.get("meta", {})))
        if not parts:
            return []
        written = []
        footer_src = sorted(parts, key=lambda p: p.step)[0]
        for tag, (curve, info) in merge_sample(parts, self.s.merge).items():
            det = "SAXS" if tag in ("SAXS",) else ("WAXS" if tag.endswith("WAXS") or tag == "WAXS" else "SAXS")
            if tag in ("SAXS", "WAXS"):
                name = f"{sample}_{idx:04d}_{tag}.dat"
            elif tag == "Mo_WAXS":
                name, det = f"{sample}_Mo_{idx:04d}_WAXS.dat", "WAXS"
            elif tag == "SWAXS":
                name, det = f"{sample}_{idx:04d}_SAXS.dat", "SAXS"
            elif tag.startswith("q") and "_" in tag:                   # q ranges: q0_SAXS, q1_WAXS ...
                rng, det = tag.split("_", 1)
                name = f"{sample}_{rng}_{idx:04d}_{det}.dat"
            elif tag.endswith("mm"):                                  # per distance: 1598mm
                det = "SAXS" if int(tag[:-2]) >= 1000 else "WAXS"
                name = f"{sample}_{tag}_{idx:04d}_{det}.dat"
            elif tag in ("Cu", "Mo"):                                 # per source
                det = "SAXS" if tag == "Cu" else "WAXS"
                name = f"{sample}_{tag}_{idx:04d}_{det}.dat"
            else:
                det = detector_of(tag.split("_")[0], 0)
                name = f"{sample}_{tag.replace('_', '')}_{idx:04d}_{det}.dat"
            path = self.s.out_root / det / "Reduction" / name
            if path.exists():
                sup = path.parent / "superseded" / f"{path.stem}_{time.strftime('%Y%m%dT%H%M%S')}{path.suffix}"
                sup.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), sup)
            meta = footer_src.meta
            hdr = [f"SAXSpoint 700 reduction (src/reduction/saxspoint), {time.strftime('%Y-%m-%dT%H:%M:%S')}",
                   f"Sample: {sample}  Output: {tag}  Merged: {', '.join(info.get('parts', []))}",
                   f"Overlaps: {json.dumps(info.get('overlaps', []))}",
                   f"Flags: {'; '.join(info.get('flags', [])) or 'none'}"]
            foot = {"i0": meta.get("i0", np.nan), "bstop": meta.get("i_exit", np.nan),
                    "Seconds": meta.get("count_time_s", np.nan), "sdd": meta.get("sdd_stored_mm", np.nan),
                    "wavelength_nm": meta.get("wavelength_nm", np.nan),
                    "source": SOURCE_CODE.get(meta.get("source", ""), 0)}
            tb = self._t_between(parts)
            if tb:
                info.setdefault("flags", []).append(tb)
            write_dat(path, curve, hdr, foot)
            if self.s.integration.fit_copy and curve.q.size > 20:
                lq, lI, ls = rebin_log(curve.q, curve.I, curve.sigma, points=self.s.integration.fit_copy_points)
                write_dat(path.parent / "extra" / f"{path.stem}_log.dat", Curve(lq, lI, ls),
                          [f"log-binned copy of {path.name} for fitting ({len(lq)} points, weighted averaging)"], foot)
            self._manifest(path, det, sample, idx, info, parts)
            written.append(str(path))
            self.log(f"→ {path.relative_to(self.s.out_root.parent) if self.s.out_root.parent in path.parents else path}"
                     + (f"  ⚠ {'; '.join(info['flags'])}" if info.get("flags") else ""),
                     "warn" if info.get("flags") else "ok")
        self._report(sample, idx, parts)
        return written

    def _t_between(self, parts: list[Part]) -> str:
        if not self.s.t_check:
            return ""
        T = {p.config: p.meta.get("transmittance") for p in parts if p.source == "Cu"}
        a, b = T.get("SAXS"), T.get("WAXS")
        if a and b and abs(a / b - 1) > self.s.t_between_tol:
            return f"T SAXS {a:.4f} vs WAXS {b:.4f}"
        return ""

    def _sample_units(self, sample: str) -> dict:
        """Thickness / composition for absolute units, carried to the manifest; applied after
        the Blank is subtracted (SAXSanalysis 7.3.4), not here."""
        if self.s.normalise_to == "relative":
            return {}
        d = self.s.thickness_mm
        for pat, v in (self.s.thickness_by_name or {}).items():
            if pat and pat in sample:
                d = v
        comp = self.s.composition
        for pat, v in (self.s.composition_by_name or {}).items():
            if pat and pat in sample:
                comp = v
        return {"normalise_to": self.s.normalise_to, "thickness_mm": d, "composition": comp,
                "applied": False, "note": "to be applied after background subtraction"}

    def _manifest(self, path: Path, det: str, sample: str, idx: int, info: dict, parts: list[Part]) -> None:
        try:
            from src.manifest import add_file_entry, make_provenance, update_manifest   # noqa: PLC0415
            prov = make_provenance("reduction", input_files=[], user=self.s.operator,
                                   config={"instrument": "saxspoint700", "merge": asdict(self.s.merge),
                                           "integration": _jsonable(asdict(self.s.integration))})
            meta = {"instrument": "saxspoint700", "merged": info.get("parts", []),
                    "overlaps": info.get("overlaps", []), "flags": info.get("flags", []),
                    "absolute_units": self._sample_units(sample),
                    "configurations": {f"{p.config}_{p.source}": {
                        "transmittance": p.meta.get("transmittance"), "geometry": p.meta.get("geometry"),
                        "mask": p.meta.get("mask"), "corrections": p.meta.get("corrections"),
                        "frames": p.meta.get("frames"), "flags": p.meta.get("flags")} for p in parts}}
            update_manifest(self.s.project_root, lambda m: add_file_entry(
                m, path=path, stage="reduced", detector=det.lower(), keyword=sample, scan_idx=idx,
                metadata=_jsonable(meta), provenance=prov,
                quality_flags=list(info.get("flags", []))))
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
