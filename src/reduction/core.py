#!/usr/bin/env python3
"""
src/reduction/core.py — SWAXS Data Correction and 1D Integration
=================================================================
Designed for continuous, uninterrupted multi-day operation at the beamline.

Memory strategy
---------------
* Process ONE file at a time.
* After integrate1d() writes the .dat, the raw detector array and all
  intermediate numpy arrays are explicitly deleted and gc.collect() is called.
* Results returned from process_saxs_file / process_waxs_file contain ONLY
  small scalar values (corrections summary, output filename) — never the full
  detector array or the q/I/err vectors.  Those are written to disk and freed.
* run_pipeline() never accumulates a list of results.  It returns only counts.

Experiment caching
------------------
The Experiment object keeps PyFAI AzimuthalIntegrator objects loaded in RAM
between files.  Loading a PONI file is slow; keeping the integrator alive
avoids that cost for every subsequent file.  Callers (app.py) should keep ONE
Experiment instance alive for the lifetime of a monitoring session and only
recreate it if the config changes.
"""

import gc
import logging
import os
import re
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import fabio
import numpy as np
import pyFAI
import xraydb

from . import process_metadata
from . import read_raw_file
from .bl15 import pixels as bl15_pixels
from .bl15 import scans as bl15_scans


class FrameRejected(ValueError):
    """Step 3: a frame without beam (beam off, top-up, closed shutter). Marked done, never retried:
    the data cannot change."""


# step settings of the BL 1-5 reduction (config.yml ``bl15:``), with their defaults
BL15_DEFAULTS = {
    "columns": dict(bl15_scans.DEFAULT_COLUMNS),
    "roles": dict(bl15_scans.DEFAULT_ROLES),
    "mask_negative": True,            # step 2: Pilatus gaps (-1) and bad pixels (-2)
    "hot_pixel_factor": 0.0,          # step 2: off
    "beam_off_frac": 0.5,             # step 3: reject below this x the scan median i0 per second
    "ramp": 0.05, "jump": 0.02,       # step 3: flags
    "energy_check": 0.001,            # step 4: .poni wavelength vs the .pdi LAMBDA (fraction)
    "diode_dark": "scan",             # step 5: scan / near / fixed / off
    "i0_dark_per_s": 0.0, "bstop_dark_per_s": 0.0,
    "transmission_ref": "near",       # step 5: near / first / typed / off
    "sensor_efficiency": True, "sensor_um": {"saxs": 450.0, "waxs": 450.0},
    "self_absorption": True, "self_absorption_min_deg": 0.0,
    "reduce_darks": False,            # step 1: dark scans give the diode darks only
    "solid_angle_absolute": True,     # step 5: I per steradian (pixel area / distance^2), one scale for SAXS and WAXS
    "count_rate_limit": 1.0e6,        # step 3: flag a pixel counting faster (counts/s); 0 = off
    "npt_mode": "fixed",              # step 6: fixed (npt_radial) / auto (radial pixels / 2) / log
    "self_absorption_geometry": "flat",   # step 5: flat (plate normal to the beam) / cap (vertical capillary)
    "air_path_mm": {"saxs": 0.0, "waxs": 0.0},   # step 5: air in front of a detector outside vacuum (0 = none)
    "geometry_by_date": [],           # step 4: [{from: ISO time, saxs: .poni, waxs: .poni}]; empty = poni_files
    "integration": {},                # step 6: bl15/extras.py INTEGRATION_DEFAULTS
    "exports": {},                    # step 9: bl15/extras.py EXPORT_DEFAULTS
    "images_2d": {},                  # step 9: bl15/extras.py IMAGE_DEFAULTS
}


_PREFIX_CACHE: dict = {}


def detect_prefixes(data_directory, data_format: str = ".raw") -> tuple[str, str]:
    """The detectors' file prefixes (BL 1-5: ``sone_`` and ``b_tassone_``), from the files themselves: one
    exposure is written by both detectors with the same name after a detector prefix, so the prefix is
    what is left before the longest run of ``_``-separated words a SAXS and a WAXS name share at their end.
    ("", "") when there is only one detector or no pair."""
    d = Path(data_directory)
    key = str(d)
    if key in _PREFIX_CACHE:
        return _PREFIX_CACHE[key]
    import os                                                          # noqa: PLC0415

    def names(sub):
        try:
            return sorted(e.name for e in os.scandir(d / sub) if e.name.endswith(data_format))[:200]
        except OSError:
            return []
    sx, wx = names("SAXS"), names("WAXS")
    out = ("", "")
    if sx and wx:
        best = None
        for a in sx[:20]:
            ta = a.split("_")
            for b in wx:
                tb = b.split("_")
                k = 0
                while k < min(len(ta), len(tb)) and ta[-1 - k] == tb[-1 - k]:
                    k += 1
                if k >= 2 and (best is None or k > best[0]):
                    best = (k, "_".join(ta[:-k]), "_".join(tb[:-k]))
        if best:
            out = (best[1] + "_" if best[1] else "", best[2] + "_" if best[2] else "")
    if sx or wx:                                                       # an empty folder: look again next time
        _PREFIX_CACHE[key] = out
    return out


def effective_prefixes(config: dict) -> tuple[str, str]:
    """The prefixes typed in config.yml, else the ones the files show (``detect_prefixes``)."""
    s = config.get("saxs_filename_prefix") or ""
    w = config.get("waxs_filename_prefix") or ""
    if s or w or not config.get("data_directory"):
        return s, w
    fmt = "." + (config.get("beamline") or {}).get("data_format", "raw")
    return detect_prefixes(config["data_directory"], fmt)


def bl15_settings(config: dict) -> dict:
    """config.yml ``bl15:`` over the defaults (nested dicts merged one level)."""
    user = config.get("bl15") or {}
    out = {}
    for k, v in BL15_DEFAULTS.items():
        u = user.get(k, v)
        out[k] = {**v, **(u or {})} if isinstance(v, dict) else u
    for k, v in user.items():
        out.setdefault(k, v)
    return out

__all__ = [
    "Experiment",           # Main class: holds PyFAI integrators, runs corrections
    "run_pipeline",         # Process all new .raw files in a folder
    "find_new_raw_files",   # Scan for unprocessed .raw files
    "resolve_normalization",# Collapse overlapping normalization terms to one mode
    "_fmt_result_line",     # Format a result dict into a log string (used by app.py)
]

logger = logging.getLogger("swaxs_pipeline")
logging.getLogger("pyFAI").setLevel(logging.ERROR)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

_VALID_NORM_TERMS = ("bstop", "i0", "absolute")


def resolve_normalization(raw_norm) -> Tuple[List[str], List[str]]:
    """
    Collapse a list of normalization terms to ONE physically-meaningful mode.

    The terms overlap, so multiplying them is non-physical:
      * "absolute" already includes bstop (NF = bstop·d/K).
      * dividing by both "i0" and "bstop" double-counts the flux (counts/(I0²·T)).

    Resolution rules:
      * unknown terms are dropped (with a warning),
      * "absolute" + anything  → ["absolute"],
      * "i0" + "bstop"         → ["bstop"]  (keep transmission correction),
      * otherwise the de-duplicated single term is kept.

    Parameters
    ----------
    raw_norm : str | list[str] | None
        The ``normalization`` config value.

    Returns
    -------
    (resolved, warnings) : tuple[list[str], list[str]]
        ``resolved`` is a 0- or 1-element list; ``warnings`` are human-readable
        messages the caller should log.
    """
    if raw_norm is None:
        raw_norm = ["bstop"]
    if isinstance(raw_norm, str):
        raw_norm = [raw_norm]

    warnings: List[str] = []
    cleaned: List[str] = []
    for term in raw_norm:
        t = str(term).lower().strip()
        if not t:
            continue
        if t not in _VALID_NORM_TERMS:
            warnings.append(
                f"Unknown normalization term '{t}' ignored. "
                f"Valid terms: {set(_VALID_NORM_TERMS)}."
            )
            continue
        cleaned.append(t)

    seq = list(dict.fromkeys(cleaned))   # de-dupe, preserve order

    if "absolute" in seq and len(seq) > 1:
        dropped = [t for t in seq if t != "absolute"]
        warnings.append(
            f"normalization combines 'absolute' with {dropped}; 'absolute' "
            f"already includes the bstop·thickness term. Using 'absolute' alone."
        )
        seq = ["absolute"]
    elif "i0" in seq and "bstop" in seq:
        warnings.append(
            "normalization combines 'i0' and 'bstop', which double-normalizes "
            "the flux (counts/(I0²·T)). Using 'bstop' (flux × transmission)."
        )
        seq = ["bstop"]

    return seq, warnings


def _extract_ctemp(metadata: dict) -> Optional[float]:
    """
    Try common key names for sample temperature in beamline metadata.
    Returns the temperature as a float (°C or K depending on beamline),
    or None if no temperature field is present.
    """
    for k in ("ctemp", "CTEMP", "sample_temp", "SampleTemp",
              "temperature", "Temperature", "temp", "Temp", "T_sample"):
        v = metadata.get(k)
        if v is not None:
            try:
                return float(v)
            except (TypeError, ValueError):
                pass
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Experiment class
# ─────────────────────────────────────────────────────────────────────────────

class Experiment:
    """
    Holds PyFAI integrators and config for one processing session.

    Create ONE instance per monitoring session and keep it alive.
    process_saxs_file / process_waxs_file are safe to call repeatedly
    from a single background thread — each call frees all large arrays
    before returning.
    """

    # BL 1-5 step defaults at class level, so an Experiment made without __init__ (tests) still works
    bl: dict = BL15_DEFAULTS
    scan_index = None


    def __init__(self, config: dict, log_callback: Optional[Callable] = None):
        self._log = log_callback or (lambda msg, tag="info": None)

        self.data_directory   = Path(config["data_directory"])
        self.poni_directory   = Path(config["poni_directory"])
        self.poni_files       = config["poni_files"]
        self.mask_files       = config["mask_files"]
        self.detector_shapes  = config["detector_shapes"]
        self.compound         = config["compound"]
        self.energy_keV       = float(config["energy_keV"])
        self.density_g_cm3    = float(config["density_g_cm3"])
        self.thickness        = config.get("thickness")
        self.mode             = config["mode"].upper()
        self.metadata_format  = config["metadata_format"]
        self.npt_radial       = int(config["npt_radial"])
        self.error_model      = config["error_model"]
        self.i0_offset        = float(config.get("i0_offset",    0.0))
        self.bstop_offset     = float(config.get("bstop_offset", 0.0))
        # Air (empty-beam) measurements — used to normalise out the air-path
        # attenuation and compute the true sample transmission:
        #   T_sample = (bstop_corr/i0_corr) / (bstop_air_corr/i0_air_corr)
        # Both must be > 0 for air normalisation to be applied.
        self.i0_air           = float(config.get("i0_air",    0.0))
        self.bstop_air        = float(config.get("bstop_air", 0.0))
        self.saxs_prefix, self.waxs_prefix = effective_prefixes(config)   # typed, or found from the files
        beamline              = config.get("beamline", {"data_format": "raw"})
        self.data_format      = "." + beamline["data_format"]

        # Normalization options — any subset of {"bstop", "i0", "absolute"}.
        # The PyFAI normalization_factor is the PRODUCT of all selected terms.
        # An empty list means raw integrated counts (no normalization).
        #   "bstop"    → divide by transmitted-beam monitor (∝ Φ₀·T)
        #   "i0"       → divide by incident-beam monitor (∝ Φ₀)
        #   "absolute" → divide by bstop × thickness_cm  (gives cm⁻¹ units)
        self.normalization, _norm_warnings = resolve_normalization(
            config.get("normalization", ["bstop"])
        )
        for _w in _norm_warnings:
            logger.warning(_w)
            self._log(f"  ⚠ {_w}", "warn")

        # "i0" alone normalizes by incident flux only — it does NOT correct for
        # sample absorption/transmission.  Make that explicit.  (Audit fix 3.4)
        if self.normalization == ["i0"]:
            self._log(
                "  ⚠ 'i0' normalization corrects incident flux only — NOT sample "
                "absorption/transmission.", "warn"
            )

        if not self.data_directory.exists():
            raise RuntimeError(f"Data directory not found: {self.data_directory}")
        if not self.poni_directory.exists():
            raise RuntimeError(f"PONI directory not found: {self.poni_directory}")
        if self.mode not in ("SAXS", "WAXS", "SWAXS"):
            raise ValueError(f"mode must be SAXS, WAXS, or SWAXS — got '{self.mode}'")

        # Allow caller to specify an explicit output directory; default to
        # sibling "1D" folder next to the data_directory.
        _out = (config.get("output_directory") or "").strip()
        self.output_dir_1d = Path(_out) if _out else self.data_directory.parent / "1D"
        self.output_dir_1d.mkdir(parents=True, exist_ok=True)
        self._log(f"  Output directory: {self.output_dir_1d}", "info")
        if self.saxs_prefix or self.waxs_prefix:
            self._log(f"  File prefixes:    SAXS '{self.saxs_prefix}', WAXS '{self.waxs_prefix}'"
                      + ("" if config.get("saxs_filename_prefix") or config.get("waxs_filename_prefix") else " (found from the files)"), "info")

        _norm_display = {
            "bstop": "Bstop", "i0": "I₀", "absolute": "Absolute (Bstop×d)"
        }
        norm_label = (
            " + ".join(_norm_display.get(n, n) for n in self.normalization)
            if self.normalization else "None (raw counts)"
        )
        self._log(f"  Normalization:    {norm_label}", "info")

        # Absolute calibration constant K (from water or glassy-carbon standard).
        # Only meaningful when "absolute" is in self.normalization.
        # K > 0 converts semi-absolute → true absolute:
        #   norm_factor = (bstop × d_cm) / K
        #   → I(q) = K × counts / (bstop × d_cm)  [cm⁻¹]
        # K = 1.0 means uncalibrated (semi-absolute, same as before).
        self.calibration_factor = float(config.get("absolute_calibration_factor", 1.0))
        if self.calibration_factor <= 0:
            logger.warning("absolute_calibration_factor must be > 0; defaulting to 1.0")
            self.calibration_factor = 1.0
        if "absolute" in self.normalization:
            if self.calibration_factor == 1.0:
                self._log("  Calibration K:    1.0 (semi-absolute; set K from water/GC standard for true cm⁻¹)", "warn")
            else:
                self._log(f"  Calibration K:    {self.calibration_factor:.6g}", "info")

        # ── PyFAI integration parameters ────────────────────────────────────
        # unit — q-axis output unit passed to integrate1d
        #   "q_nm^-1" → nm⁻¹ (DEFAULT — matches the rest of the platform:
        #               averaging writer, analysis, Guinier/Dmax interpretation)
        #   "q_A^-1"  → Å⁻¹
        #   "2th_deg" → 2θ in degrees
        #   "2th_rad" → 2θ in radians
        # NOTE: the platform's downstream modules assume nm⁻¹.  If you override
        # this, Rg/Dmax magnitudes will be in the chosen unit (dimensionless
        # qRg checks are unaffected).  (Audit fix 3.3)
        self.unit = config.get("unit", "q_nm^-1")

        # Solid angle correction (cos³θ factor, almost always True)
        self.correct_solid_angle = bool(config.get("correct_solid_angle", True))

        # Polarization correction factor p ∈ [-1, 1]
        #   +1 → horizontal,  -1 → vertical,  0 → unpolarised
        #   ~0.99 is typical for a synchrotron undulator or wiggler
        #   None → PyFAI skips the correction
        pol = config.get("polarization_factor")
        self.polarization_factor = float(pol) if pol is not None else None

        # Radial (q or 2θ) integration range — (min, max) in the chosen unit
        r_min = config.get("radial_range_min")
        r_max = config.get("radial_range_max")
        self.radial_range = (
            (float(r_min), float(r_max))
            if (r_min is not None and r_max is not None) else None
        )

        # Azimuthal (χ) range in degrees — (min, max); None = full circle
        a_min = config.get("azimuth_range_min")
        a_max = config.get("azimuth_range_max")
        self.azimuth_range = (
            (float(a_min), float(a_max))
            if (a_min is not None and a_max is not None) else None
        )

        # Dummy / delta-dummy — pixel values to treat as masked
        dum = config.get("dummy")
        self.dummy       = float(dum) if dum is not None else None
        ddm = config.get("delta_dummy")
        self.delta_dummy = float(ddm) if ddm is not None else None

        # Dark-current frame files (2D, one per detector)
        # Subtracted pixel-by-pixel from detector image before integration.
        # Different from the scalar i0_offset / bstop_offset corrections.
        self.dark_file_cfg = config.get("dark_files") or {}
        self.flat_file_cfg = config.get("flat_files") or {}

        # Log integration settings
        self._log(f"  Output unit:      {self.unit}", "info")
        self._log(f"  Solid angle corr: {self.correct_solid_angle}", "info")
        pol_str = f"{self.polarization_factor:.3f}" if self.polarization_factor is not None else "none"
        self._log(f"  Polarization p:   {pol_str}", "info")
        if self.polarization_factor is None:
            # Synchrotron beams are strongly horizontally polarized; a factor of
            # ~0.95–0.99 is recommended for quantitative work.  (Audit fix 3.5)
            self._log(
                "  ⚠ No polarization correction set — for synchrotron data set "
                "polarization_factor ≈ 0.95–0.99 in config.yml.", "warn"
            )
        if self.radial_range:
            self._log(f"  q range:          {self.radial_range[0]} – {self.radial_range[1]} ({self.unit})", "info")
        if self.azimuth_range:
            self._log(f"  χ range:          {self.azimuth_range[0]}° – {self.azimuth_range[1]}°", "info")

        # ── BL 1-5 steps (config.yml bl15:) ──────────────────────────────────
        self.bl = bl15_settings(config)
        if self.metadata_format == "csv":
            self.scan_index = bl15_scans.ScanIndex(self.data_directory, self.bl["roles"], self.bl["columns"])
        else:   # .pdi: the same scans from the .pdi of every frame (SAXS folder; WAXS for a WAXS-only run)
            pdi_dir = self.data_directory / ("WAXS" if self.mode == "WAXS" else "SAXS")
            self.scan_index = bl15_scans.PdiScanIndex(pdi_dir, self.bl["roles"], self.bl["columns"],
                                                      prefixes=(self.saxs_prefix, self.waxs_prefix))
        self._noted: set = set()               # one-time log lines (no dark scan, energy check ...)

        self._load_integrators()

    def _note(self, key: str, msg: str, tag: str = "warn") -> None:
        noted = self.__dict__.setdefault("_noted", set())
        if key not in noted:
            noted.add(key)
            self._log(f"  {'⚠' if tag == 'warn' else '·'} {msg}", tag)

    def _energy_check(self, raw_file_path: Path, ai, det: str) -> None:
        """Step 4: the .poni wavelength against the .pdi LAMBDA of the run (once per detector)."""
        lim = float(self.bl.get("energy_check") or 0)
        if lim <= 0 or f"energy-{det}" in self.__dict__.setdefault("_noted", set()):
            return
        pdi = Path(str(raw_file_path) + ".pdi")
        try:
            m = re.search(r"LAMBDA\s*=\s*([\d.]+)", pdi.read_text(errors="replace")) if pdi.is_file() else None
        except OSError:
            m = None
        if not m:
            return
        lam_pdi = float(m.group(1)) * 1e-10
        dev = abs(ai.wavelength / lam_pdi - 1)
        if dev > lim:
            self._note(f"energy-{det}", f"{det}: the .poni wavelength {ai.wavelength * 1e10:.5f} Å differs from the "
                       f"file's {lam_pdi * 1e10:.5f} Å by {100 * dev:.2f} %: q is off by as much; recalibrate or use the "
                       "right .poni", "error")
        else:
            self._noted.add(f"energy-{det}")

    def _load_integrators(self):
        """Load PyFAI integrators and optional 2D correction frames — kept alive for the session."""
        if self.mode in ("SAXS", "SWAXS"):
            poni_path = self.poni_directory / self.poni_files["saxs"]
            if not poni_path.exists():
                raise FileNotFoundError(f"SAXS PONI not found: {poni_path}")
            self.ai_saxs = pyFAI.load(str(poni_path))
            self._log(f"  Loaded SAXS integrator: {poni_path.name}", "info")

            saxs_mask_name = (self.mask_files or {}).get("saxs")
            if saxs_mask_name:
                mask_path = self.poni_directory / saxs_mask_name
                self.saxs_mask = fabio.open(str(mask_path)).data
                self._log(f"  Loaded SAXS mask:       {mask_path.name}", "info")
            else:
                self.saxs_mask = None

            # 2D dark current frame (pixel-level subtraction before integration)
            saxs_dark_name = self.dark_file_cfg.get("saxs")
            if saxs_dark_name:
                dark_path = self.poni_directory / saxs_dark_name
                self.saxs_dark = fabio.open(str(dark_path)).data.astype(np.float32)
                self._log(f"  Loaded SAXS dark frame: {dark_path.name}", "info")
            else:
                self.saxs_dark = None

            # 2D flat field frame (pixel-level sensitivity correction)
            saxs_flat_name = self.flat_file_cfg.get("saxs")
            if saxs_flat_name:
                flat_path = self.poni_directory / saxs_flat_name
                self.saxs_flat = fabio.open(str(flat_path)).data.astype(np.float32)
                self._log(f"  Loaded SAXS flat field: {flat_path.name}", "info")
            else:
                self.saxs_flat = None

        if self.mode in ("WAXS", "SWAXS"):
            poni_path = self.poni_directory / self.poni_files["waxs"]
            if not poni_path.exists():
                raise FileNotFoundError(f"WAXS PONI not found: {poni_path}")
            self.ai_waxs = pyFAI.load(str(poni_path))
            self._log(f"  Loaded WAXS integrator: {poni_path.name}", "info")

            waxs_mask_name = (self.mask_files or {}).get("waxs")
            if waxs_mask_name:
                mask_path = self.poni_directory / waxs_mask_name
                self.waxs_mask = fabio.open(str(mask_path)).data
                self._log(f"  Loaded WAXS mask:       {mask_path.name}", "info")
            else:
                self.waxs_mask = None

            waxs_dark_name = self.dark_file_cfg.get("waxs")
            if waxs_dark_name:
                dark_path = self.poni_directory / waxs_dark_name
                self.waxs_dark = fabio.open(str(dark_path)).data.astype(np.float32)
                self._log(f"  Loaded WAXS dark frame: {dark_path.name}", "info")
            else:
                self.waxs_dark = None

            waxs_flat_name = self.flat_file_cfg.get("waxs")
            if waxs_flat_name:
                flat_path = self.poni_directory / waxs_flat_name
                self.waxs_flat = fabio.open(str(flat_path)).data.astype(np.float32)
                self._log(f"  Loaded WAXS flat field: {flat_path.name}", "info")
            else:
                self.waxs_flat = None

    def _read_metadata(self, raw_file_path: Path, detector_type: str) -> dict:
        if self.metadata_format == "csv":
            return process_metadata.process_csv_metadata(raw_file_path)
        elif self.metadata_format == "pdi":
            return process_metadata.process_pdi_full(raw_file_path, detector_type)
        else:
            raise RuntimeError(f"Unknown metadata_format '{self.metadata_format}'.")

    def _compute_corrections(self, metadata: dict, raw_file_path: Path) -> dict:
        fname = raw_file_path.name

        # ── Bug fix 1: detect missing metadata keys explicitly ───────────────
        # Silently falling back to 1.0 when i0/bstop are absent would produce
        # completely wrong normalization with no warning.  We now check for the
        # key first and raise a clear error so the user knows the metadata
        # format doesn't match what the pipeline expects.
        # step 1 column map (config.yml bl15.columns), then the usual names, in any case
        I0_KEY    = bl15_scans.column(metadata.keys(), "i0", self.bl["columns"])
        BSTOP_KEY = bl15_scans.column(metadata.keys(), "bstop", self.bl["columns"])

        if I0_KEY is None:
            raise KeyError(
                f"{fname}: 'i0' not found in metadata. "
                f"Available keys: {list(metadata.keys())}. "
                "Check that metadata_format matches your files (csv vs pdi) "
                "and that the CSV/PDI contains an 'i0' or 'I0' column (or set its name in step 1, Columns)."
            )
        if BSTOP_KEY is None:
            raise KeyError(
                f"{fname}: 'bstop' not found in metadata. "
                f"Available keys: {list(metadata.keys())}. "
                "Check that metadata_format matches your files (csv vs pdi) "
                "and that the CSV/PDI contains a 'bstop' or 'Bstop' column (or set its name in step 1, Columns)."
            )

        i0    = float(metadata[I0_KEY])
        bstop = float(metadata[BSTOP_KEY])

        # A blank/NaN metadata cell (as opposed to a missing *column*) parses to
        # float('nan'), and every `<= 0` guard below is False for NaN — so without
        # this an all-NaN .dat would be published as complete and consumed
        # downstream as real data. Reject non-finite readings up front, on the same
        # per-file skip path run_pipeline() already handles. (Audit fix: NaN metadata)
        if not (np.isfinite(i0) and np.isfinite(bstop)):
            self._log(
                f"  ⛔ {fname}: non-finite i0/bstop (i0={i0}, bstop={bstop}) "
                f"— skipping file. Check the CSV/PDI for a blank cell.", "error"
            )
            raise ValueError(
                f"{fname}: non-finite i0/bstop (i0={i0}, bstop={bstop}); file skipped "
                f"to avoid an all-NaN profile. Check for a blank metadata cell."
            )

        # ── step 1 / 3 / 5: the scan of this frame, its dark and its empty beam ──
        t_key = bl15_scans.column(metadata.keys(), "time", self.bl["columns"])
        try:
            t = float(metadata[t_key]) if t_key else float("nan")
        except (TypeError, ValueError):
            t = float("nan")
        scan = None
        name = bl15_scans.parse_frame(raw_file_path, "", getattr(self, "data_format", ".raw"))
        if self.scan_index is not None:
            try:
                scan = self.scan_index.scan_of(name.stem)
            except Exception:                                          # noqa: BLE001
                scan = None
        flags: list = []
        if scan is not None and scan.role == "dark" and not self.bl.get("reduce_darks", False):
            # a shutter-closed scan: it gives the diode darks, it is not a measurement
            self._log(f"  · {fname}: dark scan (shutter closed), used for the diode darks, not reduced", "info")
            raise FrameRejected(f"{fname}: dark scan")
        dark_src = "offsets"
        i0_dark_s = bs_dark_s = None
        mode = str(self.bl.get("diode_dark", "scan"))
        if mode in ("scan", "near") and scan is not None and np.isfinite(t):
            d = self.scan_index.dark_for(scan) if mode == "scan" else None
            if mode == "near" or d is None:
                darks = [x for x in self.scan_index.scans() if x.role == "dark"]
                d = None
                for x in sorted(darks, key=lambda x: abs(x.mtime - scan.mtime)):
                    di0, dbs = x.per_s("i0"), x.per_s("bstop")
                    if np.isfinite(di0) and np.isfinite(dbs) and di0 < 0.3 * self.scan_index.beam_level():
                        d = (di0, dbs, x.name.stem); break
            if d is not None:
                i0_dark_s, bs_dark_s, dark_src = d
            else:
                self._note("nodark", "no dark scan (shutter closed) found: diode offsets from config.yml "
                           "(i0_offset / bstop_offset) are used. Measure a _dark scan for each sample.")
        elif mode == "fixed" and np.isfinite(t):
            i0_dark_s, bs_dark_s, dark_src = float(self.bl.get("i0_dark_per_s") or 0), float(self.bl.get("bstop_dark_per_s") or 0), "fixed"
        if i0_dark_s is not None:
            i0_corr, bstop_corr = i0 - i0_dark_s * t, bstop - bs_dark_s * t
        else:
            i0_corr    = i0    - self.i0_offset
            bstop_corr = bstop - self.bstop_offset
        # step 3: beam off rejects, ramps and jumps flag
        if scan is not None and name.index is not None and scan.role != "dark":
            reject, fl = bl15_scans.frame_checks(scan, int(name.index), i0_dark_s or 0.0, bs_dark_s or 0.0,
                                                 {"beam_off_frac": self.bl.get("beam_off_frac", 0.5),
                                                  "ramp": self.bl.get("ramp", 0.05), "jump": self.bl.get("jump", 0.02)})
            if reject and float(self.bl.get("beam_off_frac") or 0) > 0:
                self._log(f"  ⊘ {fname}: {fl[0]}, frame left out (no beam)", "warn")
                raise FrameRejected(f"{fname}: {fl[0]}")
            flags += fl

        # ── Bug fix 2: bad-fallback for negative corrected values ────────────
        # Original code fell back to the raw (un-corrected) i0/bstop value,
        # which is scientifically inconsistent — the offset subtraction was
        # meant to remove dark current; using the uncorrected value defeats that.
        # Correct action: use a tiny epsilon, log a prominent warning, and
        # flag the result so the user can investigate the offset settings.
        # Non-positive corrected diode readings make transmission, thickness and
        # normalization all meaningless. Rather than emit a silently-wrong .dat
        # (old behaviour: substitute ε=1e-10), skip the file with a clear error.
        # run_pipeline() catches this per-file, logs ✗, and continues. (Audit fix 3.7)
        if i0_corr <= 0:
            self._log(
                f"  ⛔ {fname}: I0_corrected ≤ 0 (i0={i0:.4f}, offset={self.i0_offset:.4f}) "
                f"— skipping file. Check i0_offset.", "error"
            )
            raise ValueError(
                f"{fname}: I0_corrected = {i0_corr:.4f} ≤ 0 (i0={i0:.4f} − offset "
                f"{self.i0_offset:.4f}). File skipped to avoid corrupt normalization; "
                f"i0_offset should be ≤ the dark-current reading (shutter closed)."
            )

        if bstop_corr <= 0:
            self._log(
                f"  ⛔ {fname}: Bstop_corrected ≤ 0 (bstop={bstop:.4f}, offset={self.bstop_offset:.4f}) "
                f"— skipping file. Check bstop_offset.", "error"
            )
            raise ValueError(
                f"{fname}: Bstop_corrected = {bstop_corr:.4f} ≤ 0 (bstop={bstop:.4f} − "
                f"offset {self.bstop_offset:.4f}). File skipped to avoid corrupt "
                f"normalization; check bstop_offset in config."
            )

        # ── Air-path normalisation (optional) ────────────────────────────────
        # If i0_air / bstop_air are configured, compute the TRUE sample
        # transmission by dividing out the empty-beam ratio:
        #   T_sample = (bstop_corr / i0_corr) / (bstop_air_corr / i0_air_corr)
        #            = (bstop_corr × i0_air_corr) / (i0_corr × bstop_air_corr)
        # Without air values (both default to 0.0) behaviour is unchanged.
        i0_air_corr    = self.i0_air    - self.i0_offset
        bstop_air_corr = self.bstop_air - self.bstop_offset

        ref = str(self.bl.get("transmission_ref", "near"))
        empty = None
        if ref in ("near", "first") and scan is not None:
            if ref == "near":
                empty = self.scan_index.empty_for(scan)
            else:
                es = sorted((x for x in self.scan_index.scans() if x.role == "empty"), key=lambda x: x.mtime)
                empty = self.scan_index.empty_for(es[0]) if es else None
            if empty is None:
                self._note("noempty", "no empty-beam scan found: T is the raw bstop/i0 ratio (or i0_air / bstop_air of "
                           "config.yml). Measure an empty-beam scan (e.g. Air) in the run.")
        if empty is not None and empty[0] > 0:
            T_raw_air  = float(empty[0])
            T_sample   = (bstop_corr / i0_corr) / T_raw_air
            bstop_norm = bstop_corr / T_raw_air
            _has_air_scan = True
        elif i0_air_corr > 0.0 and bstop_air_corr > 0.0:
            _has_air_scan = False
            T_raw_air  = bstop_air_corr / i0_air_corr
            T_sample   = (bstop_corr / i0_corr) / T_raw_air
            # Air-corrected bstop for normfactor: T_sample × i0_corr
            bstop_norm = bstop_corr * (i0_air_corr / bstop_air_corr)
        else:
            _has_air_scan = False
            T_sample   = bstop_corr / i0_corr
            bstop_norm = bstop_corr  # no air measurement: unchanged behaviour

        # ── Transmission sanity check — scoped to what actually uses T ────────
        # `transmission` feeds exactly ONE numerical path: the Beer-Lambert
        # thickness below, and only when `thickness` is not configured. The
        # normalization factor (bstop / i0 / absolute) never reads it — "bstop"
        # uses bstop_norm, "i0" uses i0_corr, "absolute" uses bstop_norm × d.
        #
        # So T > 1 is only worth a warning when thickness is auto-derived. With
        # an explicit thickness it is provenance-only, and without an air
        # measurement T is merely the raw ratio of two differently-gained diodes,
        # where exceeding 1 is normal and not an error. (Audit fix: the old
        # message blamed "air measurement values" even when none were configured.)
        _has_air = (i0_air_corr > 0.0 and bstop_air_corr > 0.0) or _has_air_scan
        _auto_thickness = self.thickness is None
        _absolute = "absolute" in self.normalization

        # Against an empty-beam scan, T a little above 1 is diode noise (the empty beam itself, or a
        # very thin sample): clipped to 1 without a warning.
        _noise = _has_air_scan and (T_sample <= 1.02 or (scan is not None and scan.role == "empty"))
        if T_sample > 1.0 and _auto_thickness and not _noise:
            cause = (
                f"check the empty-beam scan {empty[1]} (measured in the same conditions?)"
                if _has_air_scan else
                "check the air measurement values (i0_air / bstop_air)"
                if _has_air else
                "no air measurement is configured (i0_air / bstop_air = 0), so this "
                "is only the raw bstop/I0 diode ratio, not a true transmission"
            )
            impact = (
                "ABSOLUTE CALIBRATION WILL BE WRONG — set an explicit `thickness` "
                "(in metres) or measure the empty-beam path."
                if _absolute else
                f"reported thickness will be 0 mm; I(q) is unaffected in "
                f"'{'+'.join(self.normalization) or 'none'}' mode. Set an explicit "
                f"`thickness` (in metres) to fix the provenance."
            )
            self._log(
                f"  ⚠ {fname}: T_sample = {T_sample:.4f} > 1.0 — {cause}. "
                f"Clipped to 1.0, so {impact}",
                "error" if _absolute else "warn"
            )
        elif T_sample > 1.0 and not _noise:
            # Explicit thickness configured → T is not used numerically anywhere.
            logger.debug(
                "%s: T_sample = %.4f > 1.0 (clipped); thickness is set explicitly "
                "so transmission is provenance-only.", fname, T_sample
            )

        if _has_air and T_sample > 1.02:            # step 5, transmission check (any thickness setting)
            flags.append(f"T = {T_sample:.4f} above 1: check the dark and the empty-beam scan")
        transmission = np.clip(T_sample, 1e-6, 1.0)

        # Thickness — use configured value or derive via Beer-Lambert
        # xraydb.material_mu() returns μ in cm⁻¹; × 100 converts to m⁻¹.
        # Beer-Lambert: T = exp(−μ_m · d_m)  →  d_m = −ln(T) / μ_m
        # NOTE (audit 3.6): deriving thickness from transmission assumes the
        # configured `compound`/`density` are the BULK material in the beam
        # (e.g. the solvent/buffer). For dilute samples this is an approximation;
        # prefer setting an explicit `thickness` when the cell path length is known.
        if self.thickness is not None:
            thickness_m = float(self.thickness)
        else:
            mu_cm = xraydb.material_mu(
                self.compound,
                energy=self.energy_keV * 1000,   # xraydb expects energy in eV
                density=self.density_g_cm3,       # → returns cm⁻¹
            )
            mu_m = mu_cm * 100.0                 # cm⁻¹ × 100 = m⁻¹
            thickness_m = (-np.log(float(transmission)) / mu_m) if mu_m > 0 else 0.0

        # ── Normalization factor ─────────────────────────────────────────────
        # PyFAI's integrate1d DIVIDES every pixel count by normalization_factor
        # before azimuthal averaging.  For a scalar NF this is equivalent to
        # dividing the final 1-D profile — but passing it inside integrate1d is
        # more correct for Poisson error propagation.
        #
        # Supported terms:
        #   "bstop"    → NF = bstop_corr              (∝ Φ₀·T — standard SSRL)
        #   "i0"       → NF = i0_corr                 (∝ Φ₀ only)
        #   "absolute" → NF = (bstop_corr × d_cm) / K (→ I(q) ∝ dΣ/dΩ [cm⁻¹])
        #
        # An empty list → NF = 1.0 (raw integrated counts).
        t_cm = thickness_m * 100.0          # m → cm  (used in "absolute" term)
        norm_factor = 1.0
        _known_terms = {"bstop", "i0", "absolute"}
        for term in self.normalization:
            if term not in _known_terms:
                # Minor fix: warn on unrecognised terms so they don't silently vanish
                logger.warning(
                    f"Unknown normalization term '{term}' ignored. "
                    f"Valid terms: {_known_terms}."
                )
                self._log(f"  ⚠ Unknown normalization term '{term}' ignored.", "warn")
                continue
            if term == "bstop":
                # Use air-normalised bstop when air values are available.
                # bstop_norm = bstop_corr × (i0_air_corr/bstop_air_corr) = T_sample × i0_corr
                # Falls back to bstop_corr when no air measurement is provided.
                norm_factor *= bstop_norm
            elif term == "i0":
                norm_factor *= i0_corr
            elif term == "absolute":
                # norm_factor = (bstop_norm × d_cm) / K
                # PyFAI then computes: I(q) = counts / NF = K·counts/(I0·T·d_cm)
                # Use bstop_norm (air-corrected transmitted flux = I0·T_sample) so
                # that, when air measurements are configured, absolute scale is
                # air-corrected consistently with the "bstop" mode. Falls back to
                # bstop_corr when no air measurement is given. (Audit fix 3.2)
                abs_norm = bstop_norm * max(t_cm, 1e-10)
                norm_factor *= abs_norm / max(self.calibration_factor, 1e-30)

        if norm_factor <= 0:
            logger.warning(f"normalization_factor ≤ 0 for {fname}; defaulting to 1")
            norm_factor = 1.0

        return {
            "i0":                        i0,
            "bstop":                     bstop,
            "i0_corrected":              i0_corr,
            "bstop_corrected":           bstop_corr,
            "transmission":              float(transmission),
            "normalization_factor":      norm_factor,
            "thickness_m":               thickness_m,
            "calibration_factor":        self.calibration_factor,
            "count_time_s":              t,
            "frame_index":               name.index,
            "diode_dark": ({"i0_per_s": i0_dark_s, "bstop_per_s": bs_dark_s, "from": dark_src}
                           if i0_dark_s is not None else {"i0": self.i0_offset, "bstop": self.bstop_offset, "from": "offsets"}),
            "empty_beam": ({"bstop_over_i0": empty[0], "scan": empty[1]} if empty is not None else None),
            "transmission_raw": float(bstop_corr / i0_corr),
            # T is a true transmission only against an empty beam (scan or i0_air / bstop_air); the
            # raw diode ratio is not, so nothing that needs T (self-absorption) may use it
            "transmission_is_true":      bool(_has_air),
            "flags": flags,
        }

    def _make_output_path(self, raw_file_path: Path,
                          detector_type: str, prefix: str) -> Path:
        output_dir = self.output_dir_1d / detector_type.upper() / "Reduction"
        output_dir.mkdir(parents=True, exist_ok=True)
        # Strip the data-format token as a SUFFIX only. `.replace(fmt, "")` removed
        # every occurrence, so a name that embedded the token mid-stem (e.g.
        # "scan.raw_sample_0001.raw") produced a mangled/colliding output name.
        name = raw_file_path.name
        stem = name[: -len(self.data_format)] if name.endswith(self.data_format) else name
        if prefix and stem.startswith(prefix):
            stem = stem[len(prefix):]
        return output_dir / f"{stem}_{detector_type.upper()}.dat"

    def _pixel_inputs(self, det: str, img: np.ndarray, ai, corrections: dict):
        """Steps 2, 5 and 6 per frame: (mask, flat, npt). mask = mask file | gaps | hot pixels;
        flat = sensor efficiency x self-absorption x the flat file; npt fixed or from the radial span."""
        shape = img.shape
        mask = getattr(self, f"{det}_mask")
        mask = np.asarray(mask, bool) if mask is not None else None     # .edf masks are 0 / 1 integers
        extra = None
        if self.bl.get("mask_negative", True):
            extra = bl15_pixels.gap_mask(img)
        hot = float(self.bl.get("hot_pixel_factor") or 0)
        if hot > 0:
            h = bl15_pixels.hot_pixels(np.where(img < 0, 0, img), hot)
            extra = h if extra is None else (extra | h)
        if extra is not None and extra.any():
            mask = extra if mask is None else (mask | extra)
        sensor = (self.bl.get("sensor_um") or {}).get(det, 450.0)
        T = corrections.get("transmission") if corrections.get("transmission_is_true") else None
        if T is None and self.bl.get("self_absorption", True):
            self._note(f"nosa-{det}", f"{det.upper()}: self-absorption not corrected: no empty-beam scan or air values, "
                       "so the transmission is unknown (the raw bstop/i0 ratio is not one). Measure an empty-beam scan (e.g. Air) "
                       "or set its name in Setup, step 1, scan roles")
        flat = bl15_pixels.factors(
            ai, shape, T if self.bl.get("self_absorption", True) else None,
            efficiency=bool(self.bl.get("sensor_efficiency", True)), sensor_um=float(sensor or 450.0),
            self_absorption=bool(self.bl.get("self_absorption", True)),
            self_absorption_min_deg=float(self.bl.get("self_absorption_min_deg") or 0),
            user_flat=getattr(self, f"{det}_flat"),
            geometry=str(self.bl.get("self_absorption_geometry") or "flat"),
            air_mm=float((self.bl.get("air_path_mm") or {}).get(det) or 0.0))
        npt = self.npt_radial
        if str(self.bl.get("npt_mode", "fixed")) == "auto":
            npt = bl15_pixels.auto_points(ai, shape)
        corrections["npt"] = int(npt)
        corrections["masked_pixels"] = int(np.count_nonzero(mask)) if mask is not None else 0
        return mask, flat, npt

    def units_label(self) -> str:
        """What the .dat intensities are, from the settings (the manifest and the Inspect tab)."""
        sr = self.correct_solid_angle and self.bl.get("solid_angle_absolute", True)
        return (("per sr, " if sr else "per pixel, ")
                + {"bstop": "per transmitted beam (bstop)", "i0": "per incident beam (i0)",
                   "absolute": "x K per bstop per cm"}.get("+".join(self.normalization), "raw counts"))

    def frame_corrections(self, raw_file_path: Path, det: str) -> dict | None:
        """The corrections of one frame without reducing it and without log lines (steps 7-9)."""
        log, self._log = self._log, (lambda *a, **k: None)
        self.last_frame_error = ""
        try:
            return self._compute_corrections(self._read_metadata(raw_file_path, det.upper()), raw_file_path)
        except Exception as exc:                                       # noqa: BLE001  (rejected, missing CSV row ...)
            self.last_frame_error = str(exc)
            return None
        finally:
            self._log = log

    def retire_output(self, raw_file_path: Path, det: str) -> None:
        """A frame now left out: move a .dat an earlier run wrote for it to superseded/, so averages
        downstream no longer pick it up."""
        try:
            prefix = self.saxs_prefix if det == "SAXS" else self.waxs_prefix
            out = self._make_output_path(raw_file_path, det, prefix)
            if out.is_file():
                dest = out.parent / "superseded"
                dest.mkdir(exist_ok=True)
                out.replace(dest / out.name)
                self._log(f"    moved the earlier {out.name} to superseded/", "warn")
        except OSError:
            pass

    # ── Public file-processing methods ────────────────────────────────────────

    def process_saxs_file(self, raw_file_path: Path) -> dict:
        """
        Process one SAXS .raw file end-to-end.

        Memory contract: detector array and q/I/err vectors are allocated,
        used, then explicitly deleted inside a finally block before returning.
        The caller sees ONLY a small dict of scalars (no arrays).

        Returned dict keys:
          filename    – output .dat filename
          corrections – I0/bstop/transmission/thickness/normalization_factor
          ctemp       – sample temperature float or None
        """
        return self._process(raw_file_path, "saxs")

    def process_waxs_file(self, raw_file_path: Path) -> dict:
        """Same as process_saxs_file but for the WAXS detector."""
        return self._process(raw_file_path, "waxs")

    def _ai_for(self, det: str, raw_file_path: Path):
        """Step 4, geometry per run: the .poni valid at the time of the frame (bl15.geometry_by_date,
        entries {from: ISO time, saxs: file, waxs: file}), else the one .poni of the detector."""
        table = self.bl.get("geometry_by_date") or []
        if table:
            import datetime as _dt                                     # noqa: PLC0415
            try:
                t = raw_file_path.stat().st_mtime
            except OSError:
                t = None
            best = None
            for row in table:
                try:
                    t0 = _dt.datetime.fromisoformat(str(row.get("from"))).timestamp()
                except (TypeError, ValueError):
                    continue
                if row.get(det) and t is not None and t >= t0 and (best is None or t0 > best[0]):
                    best = (t0, row[det])
            if best is not None:
                cache = self.__dict__.setdefault("_ai_by_poni", {})
                if best[1] not in cache:
                    cache[best[1]] = pyFAI.load(str(self.poni_directory / best[1]))
                    self._log(f"  {det.upper()}: geometry {best[1]} from {_dt.datetime.fromtimestamp(best[0]):%Y-%m-%d %H:%M}", "info")
                return cache[best[1]]
        return getattr(self, f"ai_{det}")

    def _process(self, raw_file_path: Path, det: str) -> dict:
        from .bl15 import extras as bl15_extras                       # noqa: PLC0415
        D = det.upper()
        detector_data = q = intensity = error = px = None
        try:
            detector_data = read_raw_file.read_detector_image(raw_file_path, self.detector_shapes[det])
            metadata    = self._read_metadata(raw_file_path, D)
            corrections = self._compute_corrections(metadata, raw_file_path)
            ctemp       = _extract_ctemp(metadata)
            prefix      = self.saxs_prefix if det == "saxs" else self.waxs_prefix
            output_path = self._make_output_path(raw_file_path, D, prefix)
            ai = self._ai_for(det, raw_file_path)
            self._energy_check(raw_file_path, ai, D)
            mask, flat, npt = self._pixel_inputs(det, detector_data, ai, corrections)
            opt = bl15_extras.merged(self.bl.get("integration"), bl15_extras.INTEGRATION_DEFAULTS)
            dark = getattr(self, f"{det}_dark")
            nf = corrections["normalization_factor"]
            # Absolute solid angle (Pauw 2017, SA): pyFAI's correctSolidAngle divides by the solid angle
            # RELATIVE to the PONI pixel (cos^3), so a detector 17 x closer (WAXS 0.17 m vs SAXS 2.9 m) read
            # ~285 x higher per pixel and the two were not on one scale. Dividing by the PONI pixel's own
            # solid angle (pixel area / distance^2) makes I per steradian on every detector.
            if self.correct_solid_angle and self.bl.get("solid_angle_absolute", True):
                omega0 = float(ai.detector.pixel1 * ai.detector.pixel2 / ai.dist ** 2)
                nf = nf * omega0
                corrections["solid_angle_sr"] = omega0
            corrections["intensity_units"] = self.units_label()
            # step 3: Pilatus count-rate linearity (Trueb 2012: rate-corrected to about 1e6 counts/s/pixel)
            lim = float(self.bl.get("count_rate_limit") or 0)
            t_s = corrections.get("count_time_s")
            if lim > 0 and t_s and np.isfinite(t_s) and t_s > 0:
                good = detector_data[~mask] if mask is not None else detector_data
                peak = float(np.max(good)) / float(t_s) if good.size else 0.0
                corrections["max_count_rate"] = peak
                if peak > lim:
                    corrections.setdefault("flags", []).append(
                        f"count rate {peak:.3g} counts/s in a pixel: above the detector's linear range ({lim:.0g})")
                    self._note(f"rate-{det}", f"{D}: a pixel counts {peak:.3g}/s, above {lim:.0g}/s where the Pilatus "
                               "is no longer linear: check the beamstop and the direct beam, or mask those pixels")

            # ERROR PROPAGATION: `error_model` (config.yml) sets how pyFAI
            # computes `error` here — "poisson" gives sigma_i^2 = max(1, signal_i)
            # per pixel, propagated through normalization/dark/flat inside this
            # same call. See docs/ERROR_PROPAGATION.md §2 for what ships vs. what
            # the literature recommends, and Pauw 2013 (10.1088/0953-8984/25/38/383201)
            # / Sedlak, Bruetzel & Lipfert 2017 (10.1107/S1600576717003077) for the
            # underlying theory.
            q, intensity, error = ai.integrate1d(
                detector_data, npt,
                unit=self.unit,
                correctSolidAngle=self.correct_solid_angle,
                polarization_factor=self.polarization_factor,
                radial_range=self.radial_range,
                azimuth_range=self.azimuth_range,
                dark=dark,
                flat=flat,
                dummy=self.dummy,
                delta_dummy=self.delta_dummy,
                error_model=self.error_model,
                mask=mask,
                normalization_factor=nf,
                method=bl15_extras.method(opt),
                # Write to a .part first: the footer is appended in a SECOND
                # open, so a watcher that read the final path in between saw a
                # complete-looking .dat with NO metadata (no transmission, no
                # thickness) — and marked it done forever.
                filename=str(_part_path(output_path)),
            )
            part = _part_path(output_path)
            # step 6: pixel statistic / log bins / curve ends / rebinning (same pixels, same corrections)
            npt_mode = str(self.bl.get("npt_mode", "fixed"))
            kinds = list((self.bl.get("images_2d") or {}).get("kinds") or [])
            want_images = bool(kinds) and ((self.bl.get("images_2d") or {}).get("every", "scan") == "frame"
                                           or not (corrections.get("frame_index") or 0))
            need_px = (opt["statistic"] != "mean" or npt_mode == "log" or opt["qmap"] or opt["cuts"] or opt["gisaxs"]
                       or opt["cake"] or opt["azimuthal"]
                       or want_images or (bl15_extras.any_export(self.bl.get("exports")) and
                                          bl15_extras.merged(self.bl.get("exports"), bl15_extras.EXPORT_DEFAULTS)["ascii2d"]))
            if need_px:
                px = bl15_extras.Pixels(ai, detector_data, mask, flat, nf, dark, self.correct_solid_angle,
                                        self.polarization_factor)
            static = getattr(self, f"{det}_mask")
            static = (np.asarray(static, bool) if static is not None else np.zeros(detector_data.shape, bool)) | (detector_data < 0)
            q2, I2, s2, notes = bl15_extras.radial(ai, px, np.asarray(q), np.asarray(intensity), np.asarray(error),
                                                   opt, self.unit, npt_mode, static, detector_data.shape)
            if notes or len(q2) != len(q):
                bl15_extras.rewrite_rows(part, q2, I2, s2, notes)
            q, intensity, error = q2, I2, s2
            corrections["npt"] = int(len(q))
            try:
                _assert_has_signal(intensity, raw_file_path, D, self._log)
            except ValueError:
                # Discard the .part, or a rejected frame leaves a stub behind on
                # every poll for the rest of the beamtime.
                part.unlink(missing_ok=True)
                raise
            try:                           # every correction, numbered in the order applied (Pauw 2017)
                from .bl15 import report as bl15_report                # noqa: PLC0415
                bl15_report.insert_into_dat(part, bl15_report.frame_lines(self, det, corrections, raw_file_path.name, ai,
                                                                             raw_path=raw_file_path, metadata=metadata))
            except Exception as exc:                                   # noqa: BLE001  (the report never stops a frame)
                self._note(f"report-{det}", f"{D}: correction list not written in the header: {exc}")
            _append_metadata_to_dat(part, metadata)
            part.replace(output_path)      # atomic publish

            # the rest never stops the frame: extras, exports, images
            try:
                self._outputs(det, raw_file_path, output_path, ai, detector_data, mask, flat, nf, dark, opt, npt,
                              q, intensity, error, corrections, ctemp, px, want_images, kinds)
            except Exception as exc:                                   # noqa: BLE001
                self._note(f"extras-{det}", f"{D}: extra integrations / exports skipped: {exc}")
            return {
                "filename":    output_path.name,
                "corrections": corrections,
                "ctemp":       ctemp,
            }
        finally:
            # Free every large array immediately — the caller gets nothing back
            del detector_data, q, intensity, error, px
            gc.collect()

    def _outputs(self, det, raw, output_path, ai, img, mask, flat, nf, dark, opt, npt, q, I, s,
                 corrections, ctemp, px, want_images, kinds) -> None:
        """Step 6 extra integration types, step 9 exports and 2D images of one frame."""
        from .bl15 import extras as bl15_extras                       # noqa: PLC0415
        D = det.upper()
        types = [k for k in ("sectors", "azimuthal", "cake", "qmap", "cuts", "gisaxs") if opt[k]]
        exd = self.bl.get("exports") or {}
        e = bl15_extras.merged(exd, bl15_extras.EXPORT_DEFAULTS)
        ext = {}
        if types or e["ascii2d"]:
            o2 = {**opt, "qmap": opt["qmap"] or bool(e["ascii2d"] and bl15_extras.any_export(exd))}
            ext = bl15_extras.extras(ai, img, mask, flat, nf, dark, o2, unit=self.unit, npt=npt,
                                     q_range=self.radial_range, solid_angle=self.correct_solid_angle,
                                     polarization=self.polarization_factor, px=px)
            keep = {k: v for k, v in ext.items() if opt["qmap"] or k != "qmap"}
            if keep:
                bl15_extras.write_extras(output_path, keep, raw.name)
        if opt["fit_copy"] and len(q) > 20 and self.unit in bl15_extras.TO_NM:
            from .saxspoint.rebin import rebin_log                    # noqa: PLC0415
            lq, lI, ls = rebin_log(q, I, s, points=int(opt["fit_copy_points"]))
            bl15_extras.write_dat(output_path.parent / "extra" / f"{output_path.stem}_log.dat", lq, lI, ls,
                                  [f"log-binned copy of {output_path.name} for fitting ({len(lq)} points)"], self.unit)
        name = bl15_scans.parse_frame(raw, self.saxs_prefix if det == "saxs" else self.waxs_prefix,
                                      getattr(self, "data_format", ".raw"))
        if bl15_extras.any_export(exd) and e["level"] in ("frame", "both"):
            meta = bl15_extras.export_meta(name, ai, corrections, ctemp)
            bl15_extras.export(output_path.parent.parent, output_path.stem, q, I, s, self.unit, meta, exd,
                               qmap=ext.get("qmap"))
        if want_images and px is not None:
            im = self.bl.get("images_2d") or {}
            folder = output_path.parent / "2D"
            t = corrections.get("count_time_s")
            title = f"{output_path.stem}" + (f", {t:g} s" if t and np.isfinite(t) else "")
            bl15_extras.images(px, kinds, folder / output_path.stem, title,
                               im.get("formats") or ["png"], im.get("data") or [])


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_result_line(result: dict) -> str:
    """Format the per-file success log line (I0, bstop, T, thickness, K, CTEMP)."""
    c     = result["corrections"]
    i0    = c["i0_corrected"]
    bstop = c["bstop_corrected"]
    t     = c["transmission"]
    thick = c["thickness_m"] * 1000          # → mm
    ctemp = result.get("ctemp")
    calib = c.get("calibration_factor", 1.0)

    ctemp_str = f"  CTEMP={ctemp:.1f}°C" if ctemp is not None else ""
    calib_str = f"  K={calib:.6g}" if calib != 1.0 else ""
    return (
        f"    ✓ {result['filename']}\n"
        f"      I0={i0:.2f}  Bstop={bstop:.2f}  T={t:.4f}  "
        f"thickness={thick:.3f} mm{calib_str}{ctemp_str}"
    )


#: A profile needs at least this many positive intensity points to be worth
#: publishing. Matches the threshold the averaging core applies when deciding
#: whether a frame can contribute (src/plot_reduction._average_group), so a
#: .dat that reduction accepts is one the average app can actually use.
_MIN_POSITIVE_POINTS = 3


def _assert_has_signal(intensity, raw_file_path, detector, log) -> None:
    """Refuse to publish a .dat with no positive intensity.

    Reduction already skips a frame whose corrected i0 or bstop is non-positive,
    because normalising by it would be meaningless. A frame of ZERO COUNTS slips
    past all of those: i0 and bstop are read from the counters and are perfectly
    healthy, so every guard passes and pyFAI dutifully integrates zeros into a
    structurally perfect profile — right q grid, right row count, finite sigma,
    and I = 0 everywhere.

    Nothing downstream can tell that apart from real data until the averaging
    core's validity mask rejects every frame, which is two stages and up to ten
    minutes later, by which point the batch is consumed and the condition is
    lost. Run20 lost r006 exactly this way: a zero exposure time produced twenty
    blank frames, twenty flawless-looking .dat files, and one confusing "no
    usable frames" message.

    Raising here puts the failure where the cause is. run_pipeline() catches it
    per-file, logs ✗ and continues, and the .part is discarded — so no
    misleading .dat is ever published.
    """
    try:
        import numpy as _np
        n_pos = int((_np.asarray(intensity) > 0).sum())
    except Exception:
        return                      # never let the check itself fail a good frame
    if n_pos >= _MIN_POSITIVE_POINTS:
        return
    name = Path(raw_file_path).name
    log(f"  ⛔ {name}: {detector} integrates to no signal ({n_pos} positive "
        f"point(s)) — skipping file. The detector frame is blank: check the "
        f"exposure time, the shutter, and the mask.", "error")
    raise ValueError(
        f"{name}: {detector} profile has {n_pos} positive intensity point(s), "
        f"fewer than {_MIN_POSITIVE_POINTS}. The 2D frame carries no counts, so "
        f"the .dat would be zeros — skipped rather than published, because a "
        f"zero profile is indistinguishable from real data until averaging.")


def _part_path(dat_path: Path) -> Path:
    """Sibling temp name used so a .dat is published atomically, footer included."""
    return dat_path.with_suffix(dat_path.suffix + ".part")


def _append_metadata_to_dat(dat_path: Path, metadata: dict):
    with open(dat_path, "a", encoding="utf-8") as f:
        f.write("\n# METADATA INFORMATION (YML FORMAT)\n")
        for key, value in metadata.items():
            if key != "#":
                f.write(f"# {key}: {value}\n")


def find_new_raw_files(
    config: dict, processed_files: set
) -> Tuple[List[Path], List[Path]]:
    """
    Scan the data directory for .raw files not yet in processed_files.
    Returns (saxs_files, waxs_files) sorted by filename.
    """
    data_dir    = Path(config["data_directory"])
    mode        = config["mode"].upper()
    data_format = "." + config.get("beamline", {}).get("data_format", "raw")

    saxs_files: List[Path] = []
    waxs_files: List[Path] = []

    if mode in ("SAXS", "SWAXS"):
        for f in sorted(data_dir.glob(f"**/SAXS/**/*{data_format}")):
            if (
                not str(f).endswith(".raw.pdi")
                and str(f) not in processed_files
                and not os.path.basename(f).startswith("._")
            ):
                saxs_files.append(f)

    if mode in ("WAXS", "SWAXS"):
        for f in sorted(data_dir.glob(f"**/WAXS/**/*{data_format}")):
            if (
                not str(f).endswith(".raw.pdi")
                and str(f) not in processed_files
                and not os.path.basename(f).startswith("._")
            ):
                waxs_files.append(f)

    return saxs_files, waxs_files


def run_pipeline(
    config: dict,
    log_callback: Optional[Callable] = None,
    processed_files: Optional[set] = None,
    experiment: Optional[Experiment] = None,
    stop_event=None,          # threading.Event — set it to request a graceful stop
    file_done_callback: Optional[Callable] = None,
    # Optional callable(result: dict, raw_path: Path, detector: str) → None.
    # Called after each file is successfully processed.  Used by app.py to
    # emit event-bus events and register files in the manifest.  Any exception
    # raised inside the callback is caught and silently ignored so that a
    # broken callback never stops the pipeline.
    processed_lock=None,      # optional threading.Lock guarding processed_files
) -> dict:
    """
    Process all new .raw files, strictly one at a time.

    Pass a pre-created Experiment via the `experiment` argument to avoid
    reloading PyFAI integrators on every call (critical for monitoring mode).

    Pass a threading.Event as `stop_event` to allow the caller to request a
    graceful stop between files.  The pipeline checks the event before each
    file; the current file always completes before the stop takes effect.

    Pass a ``file_done_callback`` to receive a notification after each
    successfully reduced file (used by app.py for event-bus publishing and
    manifest registration).

    Returns {"saxs_count": int, "waxs_count": int, "stopped": bool}.
    """
    if processed_files is None:
        processed_files = set()

    def _mark_done(path) -> None:
        # The app shares processed_files with its persistence code, which
        # iterates the set under its own lock (Q6): take the same lock here.
        if processed_lock is None:
            processed_files.add(str(path))
        else:
            with processed_lock:
                processed_files.add(str(path))

    log     = log_callback or (lambda msg, tag="info": None)
    stopped = False          # set True if stop_event fires mid-run

    def _is_stopped():
        return stop_event is not None and stop_event.is_set()

    if experiment is None:
        log("Loading PyFAI integrators…", "info")
        try:
            experiment = Experiment(config, log_callback=log)
        except Exception as e:
            log(f"Setup failed: {e}", "error")
            raise

    saxs_files, waxs_files = find_new_raw_files(config, processed_files)
    log(f"New files: {len(saxs_files)} SAXS + {len(waxs_files)} WAXS", "info")

    n_saxs = n_waxs = n_rejected = 0

    if saxs_files:
        log(f"\nProcessing {len(saxs_files)} SAXS file(s)…", "header")
        for i, f in enumerate(saxs_files, 1):
            if _is_stopped():
                log("⏹  Stop requested — halting after current batch.", "warn")
                stopped = True
                break
            log(f"  [{i}/{len(saxs_files)}]  {f.name}", "info")
            try:
                result = experiment.process_saxs_file(f)  # arrays freed inside
                _mark_done(f)
                n_saxs += 1
                log(_fmt_result_line(result), "ok")
                if file_done_callback is not None:
                    try:
                        file_done_callback(result, f, "saxs")
                    except Exception:
                        pass
            except FrameRejected:
                _mark_done(f)              # no beam: the data cannot change, do not retry
                n_rejected += 1
                experiment.retire_output(f, "SAXS")
            except Exception as e:
                log(f"    ✗ {f.name}: {e}", "error")
                logger.exception(e)
            gc.collect()   # belt-and-suspenders between files

    if waxs_files and not stopped:
        log(f"\nProcessing {len(waxs_files)} WAXS file(s)…", "header")
        for i, f in enumerate(waxs_files, 1):
            if _is_stopped():
                log("⏹  Stop requested — halting after current batch.", "warn")
                stopped = True
                break
            log(f"  [{i}/{len(waxs_files)}]  {f.name}", "info")
            try:
                result = experiment.process_waxs_file(f)
                _mark_done(f)
                n_waxs += 1
                log(_fmt_result_line(result), "ok")
                if file_done_callback is not None:
                    try:
                        file_done_callback(result, f, "waxs")
                    except Exception:
                        pass
            except FrameRejected:
                _mark_done(f)
                n_rejected += 1
                experiment.retire_output(f, "WAXS")
            except Exception as e:
                log(f"    ✗ {f.name}: {e}", "error")
                logger.exception(e)
            gc.collect()

    if n_rejected:
        log(f"  {n_rejected} frame(s) left out: dark scans or no beam", "warn")
    log(f"\nOutput written to: {experiment.output_dir_1d}", "ok")
    return {"saxs_count": n_saxs, "waxs_count": n_waxs, "rejected_count": n_rejected, "stopped": stopped}
