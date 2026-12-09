"""Sample, configuration, source and panorama tile from SAXSdrive folder and file names.

The file's own sample_name is the experiment name in the reference data, so the
sample comes from the measurement folder SAXSdrive writes:

    frames/<group>/<sample>_<n>_<config>_<source>Source/<date>_<exp>_<src>_<bs>_SDD<mm>mm_Pano<rc>_frames[_<k>].h5z
    e.g.  frames/FAU_C1/FAU_C1_000_SAXS_CuSource/20261029_NizeolitesSWAXS_Cu_BSNi3mm_SDD1598mm_Pano11_frames.h5z
          frames/Blank/Blank_C4_0011_ExtremeWAXS_MoSource/..._Pano00_frames_0011.h5z
          frames/Blank/Blank_C4_0011_SAXS_CuSource/2nd measurement/...   (a repeat: its own measurement)

The SAXSdrive counters (_000, _0011, _0008) are not used as the platform index.
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

# Any source an element symbol (Cu, Mo, Ag, Cr, Ga ...), any configuration name of letters, digits or '-'
# (SAXS, WAXS, ExtremeWAXS, MAXS2 ...), and the experiment name optional (December 2026: files without
# one were skipped as "unknown name")
_FOLDER = re.compile(r"^(?P<sample>.+?)_(?P<n>\d{3,4})_(?P<config>[A-Za-z][A-Za-z0-9-]*?)_(?P<source>[A-Z][a-z]?)Source$")
_FILE = re.compile(r"^(?P<date>\d{8})(?:_(?P<exp>.+?))?_(?P<source>[A-Z][a-z]?)_(?P<bs>[^_]+)_SDD(?P<sdd>\d+)mm"
                   r"(?:_Pano(?P<tile>\d\d))?(?:_Gapless(?P<gap>\d+))?_frames(?:_(?P<k>\d+))?\.(?:h5z|h5|nxs)$",
                   re.IGNORECASE)

DEFAULT_INCLUDE = ("*_frames*.h5z",)
DEFAULT_EXCLUDE = ("*averaged*", "*_1D_*.dat", "*.sasf*")
DEFAULT_STANDARDS = ("*AgBeh*", "*LaB6*", "*Lab6*")
CONFIG_DETECTOR = {"SAXS": "SAXS", "WAXS": "WAXS", "EXTREMEWAXS": "WAXS"}


@dataclass(frozen=True)
class FileInfo:
    path: Path
    sample: str            # from the folder, else the file's experiment part
    config: str            # SAXS / WAXS / ExtremeWAXS / "" if unknown
    source: str            # Cu / Mo
    sdd_mm: int            # stored distance from the file name
    tile: str              # "11" for Pano11, "" for a single image
    date: str
    repeat: str = ""       # subfolder below the measurement folder ("2nd measurement"), "" if none

    @property
    def measurement_key(self) -> tuple:
        """Tiles with the same key are one measurement (one panorama)."""
        return (self.sample, self.config, self.source, self.sdd_mm, str(self.path.parent))

    @property
    def tile_rc(self) -> tuple[int, int] | None:
        return (int(self.tile[0]), int(self.tile[1])) if self.tile else None


def parse_path(path: str | Path) -> FileInfo | None:
    """None when the file name is not a SAXSdrive frames file."""
    p = Path(path)
    m = _FILE.match(p.name)
    if not m:
        return None
    f, repeat = None, ""
    for depth, folder in enumerate(list(p.parents)[:3]):      # a repeat sits one level down
        f = _FOLDER.match(folder.name)
        if f:
            repeat = "/".join(x.name for x in reversed(list(p.parents)[:depth]))
            break
    if f and f["source"] != m["source"]:
        f = None                      # folder and file disagree: trust neither folder field
    sample = f["sample"] if f else (m["exp"] or "")
    if not sample:
        return None                   # neither a measurement folder nor an experiment name: cannot name it
    config = f["config"] if f else ""
    return FileInfo(path=p, sample=sample, config=config, source=m["source"], sdd_mm=int(m["sdd"]),
                    tile=m["tile"] or "", date=m["date"], repeat=repeat)


def _match(name: str, patterns) -> bool:
    return any(fnmatch.fnmatch(name.lower(), pat.lower()) for pat in patterns)


def is_standard(path: str | Path, patterns=DEFAULT_STANDARDS) -> bool:
    """A calibration standard: the file name or any parent folder matches."""
    p = Path(path)
    return _match(p.name, patterns) or any(_match(part, patterns) for part in p.parent.parts)


def is_excluded(path: str | Path, include=DEFAULT_INCLUDE, exclude=DEFAULT_EXCLUDE) -> bool:
    name = Path(path).name
    return (not _match(name, include)) or _match(name, exclude)


def detector_of(config: str, sdd_mm: int) -> str:
    """SAXS or WAXS output tree for a configuration (unknown config: by distance)."""
    d = CONFIG_DETECTOR.get(config.upper())
    return d if d else ("SAXS" if sdd_mm >= 1000 else "WAXS")
