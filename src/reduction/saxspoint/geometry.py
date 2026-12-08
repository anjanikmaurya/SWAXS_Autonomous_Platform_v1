"""Geometry for SAXSpoint 700 measurements: calibration per (distance, source),
beam centre, and one pyFAI integrator per panorama tile.

Coordinates are detector pixel indices (row, col) of the tile's own image.

* Beam centre of a tile from its detector position: row = -height/px, col = -x_translation/px
  (checked on the reference data). Panorama tiles differ only in the translation, so the
  centre found once (on the direct-beam image, taken at the centre position) is carried to
  every tile by the translation difference.
* Distance: the stored distance is short by a constant offset (11.76 mm in the reference
  SAXSanalysis calibrations, 478.34 -> 490.10 mm and 58.84 -> 70.65 mm). A calibration
  gives either the distance itself or that offset.
* Tilt: the file's meridional_angle (0.65 mrad) is shown, not applied (it moves q by < 0.1 %).
  A geometry fit on a standard (calib_fit.fit_geometry_from_tiles) or a .poni can give rot1 /
  rot2; they apply to every tile (the detector is rigid). Interpolated calibrations carry no tilt.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np

from .reader import Measurement

CAL_FILE = "saxspoint_calibration.json"     # in the project's poni/ folder


class CalibrationError(Exception):
    pass


@dataclass
class Calibration:
    """One (stored distance, source) entry."""
    sdd_mm: int                    # stored distance, rounded, from the file name
    source: str                    # Cu / Mo
    distance_m: float | None = None   # calibrated sample-detector distance, or
    offset_m: float | None = None     # an offset added to the stored distance
    centre_shift_px: tuple[float, float] = (0.0, 0.0)   # (d_row, d_col) added to the file centre
    origin: str = ""               # where it came from (poni, SAXSanalysis xml, fit, typed)
    rot1: float = 0.0              # detector tilt (pyFAI rot1, rot2, rad), from a geometry fit or a .poni
    rot2: float = 0.0
    poni_offset_m: tuple[float, float] = (0.0, 0.0)     # pyFAI PONI minus the beam centre (m): 0 without tilt
    centre_fixed: bool = False     # the centre came from a ring fit on a standard: used instead of the beam image

    def distance_for(self, m: Measurement) -> float:
        if self.distance_m is not None:
            return float(self.distance_m)
        if self.offset_m is not None:
            return float(m.distance_m + self.offset_m)
        raise CalibrationError(f"calibration {self.sdd_mm} mm {self.source} has neither distance nor offset")


class CalibrationTable:
    """Calibrations by (stored distance, source). Missing entries are refused, never guessed."""

    def __init__(self, entries=()):
        self.entries: dict[tuple[int, str], Calibration] = {}
        for e in entries:
            self.add(e)

    def add(self, cal: Calibration) -> None:
        self.entries[(int(cal.sdd_mm), cal.source)] = cal

    def get(self, sdd_mm: int, source: str, *, tolerance_mm: int = 3) -> Calibration:
        for (d, s), cal in self.entries.items():
            if s == source and abs(d - int(sdd_mm)) <= tolerance_mm:
                return cal
        raise CalibrationError(f"no calibration for {sdd_mm} mm, {source}: calibrate this distance first")

    def interpolate(self, sdd_mm: int, source: str) -> Calibration | None:
        """The offset (calibrated - stored distance) interpolated linearly between the calibrated
        distances of the same source; outside them, the nearest one (SAXSanalysis 6.2.7 with one
        point: a constant offset). A fallback: calibrating the distance itself is better."""
        pts = []
        for (d, s), c in self.entries.items():
            if s != source:
                continue
            off = c.offset_m if c.offset_m is not None else (c.distance_m - d / 1000.0 if c.distance_m else None)
            if off is not None:
                pts.append((d, off))
        if not pts:
            return None
        pts.sort()
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        off = float(np.interp(int(sdd_mm), xs, ys))
        return Calibration(sdd_mm, source, offset_m=off,
                           origin=f"interpolated from {', '.join(str(x) for x in xs)} mm ({source})")

    def missing(self, keys) -> list[tuple[int, str]]:
        out = []
        for d, s in sorted(set(keys)):
            try:
                self.get(d, s)
            except CalibrationError:
                out.append((d, s))
        return out

    # persistence ------------------------------------------------------------
    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps([asdict(c) for c in self.entries.values()], indent=2))

    @classmethod
    def load(cls, path: str | Path) -> "CalibrationTable":
        p = Path(path)
        if not p.is_file():
            return cls()
        rows = json.loads(p.read_text())
        return cls(Calibration(**{**r, "centre_shift_px": tuple(r.get("centre_shift_px", (0, 0))),
                                  "poni_offset_m": tuple(r.get("poni_offset_m", (0, 0)))}) for r in rows)


def calibration_from_saxsanalysis_xml(path: str | Path, sdd_mm: int, source: str) -> Calibration:
    """A SAXSanalysis 'Beamline Parameter Fit Applier' file. Only the distance is used:
    the file also stores x_translation = height = 0, which are not beam positions.
    With one calibration point SAXSanalysis applies it as a constant offset (this is what
    the reference FAU SAXS session did at 1598 mm with the 478 mm file), so the offset is kept."""
    txt = Path(path).read_text(encoding="utf-8-sig")
    m = re.search(r"<TransformationName>distance</TransformationName>\s*<DataPoints>(.*?)</DataPoints>", txt, re.S)
    if not m:
        raise CalibrationError(f"{Path(path).name}: no distance calibration")
    pts = [(float(x), float(y)) for x, y in re.findall(r"<X>([^<]+)</X>\s*<Y>([^<]+)</Y>", m.group(1))]
    if not pts:
        raise CalibrationError(f"{Path(path).name}: empty distance calibration")
    x, y = min(pts, key=lambda p: abs(p[0] * 1000 - sdd_mm))
    return Calibration(sdd_mm=sdd_mm, source=source, offset_m=y - x, origin=f"SAXSanalysis {Path(path).name}")


def saxsanalysis_xml_sdd(path: str | Path) -> int:
    """The stored distance (mm) a SAXSanalysis calibration .xml was made at (its first X)."""
    m = re.search(r"<X>([^<]+)</X>", Path(path).read_text(encoding="utf-8-sig"))
    return round(float(m.group(1)) * 1000) if m else 0


def calibration_from_poni(path: str | Path, m_ref: Measurement, sdd_mm: int, source: str) -> Calibration:
    """A pyFAI .poni fitted on the centre tile ``m_ref``: its distance, and its beam centre
    as a shift from the file centre (so it carries to the other tiles)."""
    from pyFAI import load as _load                                   # noqa: PLC0415
    ai = _load(str(path))
    py, px = m_ref.pixel_size_m
    r0, c0 = m_ref.beam_centre_px
    # with a tilt the beam centre (where 2theta = 0) is not the PONI: take it from pyFAI's Fit2D view
    f2 = ai.getFit2D()
    bc_r, bc_c = f2["centerY"], f2["centerX"]                         # pixel units, 0-based edges
    shift = (bc_r - 0.5 - r0, bc_c - 0.5 - c0)
    off = (ai.poni1 - (bc_r) * py, ai.poni2 - (bc_c) * px)
    return Calibration(sdd_mm=sdd_mm, source=source, distance_m=float(ai.dist), centre_shift_px=shift,
                       rot1=float(ai.rot1), rot2=float(ai.rot2), poni_offset_m=off, origin=f"poni {Path(path).name}")


def beam_centre_from_image(m: Measurement, box_mm: float = 3.0) -> tuple[float, float] | None:
    """Centre of mass of the direct-beam image in a box of +- box_mm around the file
    centre. The image is taken at the centre position; returns (row, col) in that frame,
    or None when the beam is not in the image."""
    b = m.direct_beam
    if b is None:
        return None
    r0, c0 = m.beam_centre_px
    h = box_mm * 1e-3 / m.pixel_size_m[0]
    R, C = np.indices(b.shape)
    sel = (np.abs(R - r0) <= h) & (np.abs(C - c0) <= h) & np.isfinite(b)
    w = np.where(sel, b, 0.0)
    w = np.clip(w - np.median(w[sel]) if sel.any() else w, 0, None)
    s = w.sum()
    if s <= 0:
        return None
    return float((w * R).sum() / s), float((w * C).sum() / s)


@dataclass
class TileGeometry:
    measurement: Measurement
    beam_rc: tuple[float, float]       # beam position in this tile's pixel indices
    distance_m: float
    rot1: float = 0.0                  # detector tilt (same for every tile: the detector is rigid)
    rot2: float = 0.0
    poni_offset_m: tuple[float, float] = (0.0, 0.0)

    def integrator(self):
        try:                                                       # pyFAI >= 2025
            from pyFAI.integrator.azimuthal import AzimuthalIntegrator   # noqa: PLC0415
        except ImportError:                                        # pyFAI 2024.x (the pinned version)
            from pyFAI.azimuthalIntegrator import AzimuthalIntegrator    # noqa: PLC0415
        from pyFAI.detectors import Detector                       # noqa: PLC0415
        m = self.measurement
        py, px = m.pixel_size_m
        det = Detector(pixel1=py, pixel2=px, max_shape=m.shape)
        return AzimuthalIntegrator(dist=self.distance_m, poni1=(self.beam_rc[0] + 0.5) * py + self.poni_offset_m[0],
                                   poni2=(self.beam_rc[1] + 0.5) * px + self.poni_offset_m[1],
                                   rot1=self.rot1, rot2=self.rot2, rot3=0.0,
                                   detector=det, wavelength=m.wavelength_m)

    def two_theta(self) -> np.ndarray:
        m = self.measurement
        if self.rot1 or self.rot2:                                    # tilted: pyFAI's exact 2theta
            return np.asarray(self.integrator().twoThetaArray(m.shape))
        py, px = m.pixel_size_m
        R, C = np.indices(m.shape)
        rr = np.hypot((R - self.beam_rc[0]) * py, (C - self.beam_rc[1]) * px)
        return np.arctan2(rr, self.distance_m)


def tile_geometries(tiles: list[Measurement], cal: Calibration, *, centre: str = "beam_image",
                    box_mm: float = 3.0, manual_rc=None) -> tuple[list[TileGeometry], dict]:
    """Geometry of every tile of one measurement. ``centre``: 'beam_image' (moments on the
    direct-beam image, fallback: file), 'file', or 'calibration' (file + the calibration shift)."""
    ref = min(tiles, key=_beam_offset)                 # the centre tile (beam on the detector)
    r0, c0 = ref.beam_centre_px
    used = "file"
    if getattr(cal, "centre_fixed", False) and centre in ("beam_image", "file", "calibration"):
        shift, used = cal.centre_shift_px, "calibration (ring fit on a standard)"
    elif centre == "beam_image":
        bc = beam_centre_from_image(ref, box_mm)
        if bc is not None:
            shift, used = (bc[0] - r0, bc[1] - c0), "beam image (moments)"
        else:
            shift = cal.centre_shift_px
    elif centre == "calibration":
        shift, used = cal.centre_shift_px, "calibration"
    elif centre == "manual" and manual_rc is not None:
        shift, used = (float(manual_rc[0]) - r0, float(manual_rc[1]) - c0), "manual"
    else:
        shift = (0.0, 0.0)
    out = []
    for m in tiles:
        r, c = m.beam_centre_px
        out.append(TileGeometry(m, (r + shift[0], c + shift[1]), cal.distance_for(m),
                                rot1=float(getattr(cal, "rot1", 0.0) or 0.0), rot2=float(getattr(cal, "rot2", 0.0) or 0.0),
                                poni_offset_m=tuple(getattr(cal, "poni_offset_m", (0.0, 0.0)) or (0.0, 0.0))))
    info = {"centre_from": used, "centre_shift_px": [round(shift[0], 3), round(shift[1], 3)],
            "distance_m": out[0].distance_m, "calibration": cal.origin}
    return out, info


def _beam_offset(m: Measurement) -> float:
    """How far the beam is from inside the tile (0 when it falls on the detector)."""
    r, c = m.beam_centre_px
    rows, cols = m.shape
    return max(0.0, -r, r - rows) + max(0.0, -c, c - cols)
