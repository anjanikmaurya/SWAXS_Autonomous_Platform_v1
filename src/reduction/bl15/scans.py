"""BL 1-5 scans: names, roles, the scan CSVs, and what a frame is paired with.

A BL 1-5 frame is ``<prefix><scan stem>_<index>.raw`` (index = 4+ digits = its row in the scan CSV,
which sits in the 2D folder, one level above SAXS/ and WAXS/). The scan stem carries the sample name
and, optionally, position and scan tokens: ``Run1_FAU_x-12.3_y4.5_dy0_ctr0_scan1``.

Roles come from words in the sample name (step 1, ``bl15.roles``): dark (shutter closed), empty
beam, background, q standards, absolute standard, skip.

Diode readings (i0 ion chamber, bstop beamstop diode) are integrated over the count time, so their
dark readings are taken PER SECOND from a dark scan and subtracted as dark/s x t (step 5): a fixed
offset is wrong as soon as count times differ.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

POS_RE = re.compile(r"_(x|y|z|dx|dy|dz|th|ctr)(-?\d+(?:\.\d+)?)(?=_|$)", re.I)
SCAN_RE = re.compile(r"_(scan\d+)$", re.I)
INDEX_RE = re.compile(r"_(\d{4,})$")

DEFAULT_COLUMNS = {"time": "Seconds", "i0": "i0", "bstop": "bstop", "monitor": "mon", "temperature": "CTEMP"}
ALIASES = {"time": ("Seconds", "sec", "seconds", "time", "count_time"),
           "i0": ("i0", "I0", "Ion0", "ion0", "I0_diode"),
           "bstop": ("bstop", "Bstop", "bstop_diode", "Bstop_diode", "bs"),
           "monitor": ("mon", "i1", "Monitor"),
           "temperature": ("CTEMP", "TEMP", "temperature")}
DEFAULT_ROLES = {"dark": "_dark", "empty": "Air, empty beam, emptybeam, EB", "background": "empty capi, empty capillary, empty cell", "q_standards": "AgBeh, LaB6, Si",
                 "absolute": "GC, glassy, water", "skip": ""}


def words(s: str | None) -> list[str]:
    return [w.strip() for w in str(s or "").split(",") if w.strip()]


@dataclass
class ScanName:
    stem: str                      # the scan stem (CSV name), without prefix and index
    sample: str                    # stem without position and scan tokens
    position: dict = field(default_factory=dict)
    scan: str = ""
    index: int | None = None

    @property
    def position_key(self) -> str:
        return "_".join(f"{k}{v:g}" for k, v in sorted(self.position.items()))


def parse_frame(path: Path | str, prefix: str = "", data_format: str = ".raw") -> ScanName:
    """Sample, position, scan and index of a frame (or of a CSV / .dat stem)."""
    name = Path(path).name
    for ext in (".raw.pdi", data_format, ".csv", ".dat"):
        if ext and name.endswith(ext):
            name = name[: -len(ext)]
            break
    if prefix and name.startswith(prefix):
        name = name[len(prefix):]
    idx = None
    m = INDEX_RE.search(name)
    if m:
        idx, name = int(m.group(1)), name[: m.start()]
    stem = name
    scan = ""
    m = SCAN_RE.search(name)
    if m:
        scan, name = m.group(1), name[: m.start()]
    pos = {k.lower(): float(v) for k, v in POS_RE.findall(name)}
    sample = POS_RE.sub("", name).strip("_") or name
    return ScanName(stem=stem, sample=sample, position=pos, scan=scan, index=idx)


def has_word(name: str, word: str) -> bool:
    """``word`` in ``name`` as whole tokens (any case; tokens split at anything but letters and digits),
    so "Si" finds Si_powder but not Silica or basic, and "Air" not chair."""
    w = re.sub(r"[^0-9a-z]+", " ", word.lower()).strip()
    if not w:
        return False
    n = " " + re.sub(r"[^0-9a-z]+", " ", name.lower()).strip() + " "
    return f" {w} " in n


def role_of(sample: str, roles: dict) -> str:
    """'dark' / 'empty' / 'background' / 'q_standard' / 'absolute' / 'skip' / 'sample'. Dark wins:
    'Air_dark' is the dark scan of the empty beam, not the empty beam."""
    for key, role in (("dark", "dark"), ("skip", "skip"), ("q_standards", "q_standard"), ("absolute", "absolute"),
                      ("empty", "empty"), ("background", "background")):
        if any(has_word(sample, w) for w in words(roles.get(key))):
            return role
    return "sample"


def strip_dark(sample: str, roles: dict) -> str:
    out = sample
    for w in words(roles.get("dark")):
        t = re.sub(r"[^0-9A-Za-z]+", "", w)
        if t:
            out = re.sub(rf"(?i)(?:(?<=[^0-9a-z])|^)[_\-\s]*{re.escape(t)}(?=[^0-9a-z]|$)", "", out)
    return out.strip("_- ")


def column(df_cols, key: str, columns: dict) -> str | None:
    """The column for ``key`` (time, i0, bstop, monitor, temperature): the configured name, else an alias."""
    cols = {c.strip(): c for c in df_cols}
    lower = {c.lower(): c for c in cols}
    for name in [columns.get(key) or ""] + list(ALIASES.get(key, ())):
        if name and name in cols:
            return cols[name]
        if name and name.lower() in lower:
            return cols[lower[name.lower()]]
    return None


@dataclass
class Scan:
    path: Path
    name: ScanName
    role: str
    mtime: float
    i0: np.ndarray | None = None          # per frame
    bstop: np.ndarray | None = None
    t: np.ndarray | None = None
    mon: np.ndarray | None = None

    def per_s(self, what: str) -> float:
        a, t = getattr(self, what), self.t
        if a is None or t is None or not len(a):
            return float("nan")
        with np.errstate(divide="ignore", invalid="ignore"):
            r = a / np.where(t > 0, t, np.nan)
        return float(np.nanmedian(r))


class ScanIndex:
    """Every scan CSV of the 2D folder, read once per change (mtime and size). The folder is listed
    at most every ``ttl`` seconds (a beamtime folder on a network drive takes ~0.1 ms per stat, and
    every frame asks several times), and the pairings (scan of a frame, its dark, its empty beam)
    are kept until the list changes."""

    def __init__(self, csv_dir: Path, roles: dict | None = None, columns: dict | None = None, ttl: float = 2.0):
        self.csv_dir = Path(csv_dir)
        self.roles = {**DEFAULT_ROLES, **(roles or {})}
        self.columns = {**DEFAULT_COLUMNS, **(columns or {})}
        self.ttl = ttl
        self._cache: dict = {}
        self._list: list = []
        self._listed = -1e18
        self._sig: tuple = ()
        self._memo: dict = {}

    def scans(self) -> list[Scan]:
        now = time.monotonic()
        if now - self._listed < self.ttl:
            return self._list
        out = self._scan_folder()
        sig = tuple(id(sc) for sc in out)
        if sig != self._sig:                       # a scan added, removed or rewritten
            self._sig, self._memo = sig, {}
        self._list, self._listed = out, time.monotonic()
        return out

    def _memoised(self, key, fn):
        if key not in self._memo:
            self._memo[key] = fn()
        return self._memo[key]

    def _scan_folder(self) -> list[Scan]:
        out = []
        for p in sorted(self.csv_dir.glob("*.csv")):
            try:
                st = p.stat()
            except OSError:
                continue
            key = (st.st_mtime_ns, st.st_size)
            hit = self._cache.get(str(p))
            if hit and hit[0] == key:
                out.append(hit[1])
                continue
            sc = self._read(p, st.st_mtime)
            if sc is not None:
                self._cache[str(p)] = (key, sc)
                out.append(sc)
        return out

    def _read(self, p: Path, mtime: float) -> Scan | None:
        import pandas as pd                                            # noqa: PLC0415
        try:
            df = pd.read_csv(p)
        except Exception:                                              # noqa: BLE001
            return None
        df.columns = [str(c).strip() for c in df.columns]
        name = parse_frame(p, "", ".csv")
        sc = Scan(p, name, role_of(name.sample, self.roles), mtime)
        for attr, key in (("i0", "i0"), ("bstop", "bstop"), ("t", "time"), ("mon", "monitor")):
            c = column(df.columns, key, self.columns)
            if c is not None:
                setattr(sc, attr, pd.to_numeric(df[c], errors="coerce").to_numpy(float))
        return sc

    def files_of(self, sc: Scan) -> list[Path]:
        """The metadata file(s) a scan was read from: its CSV."""
        return [sc.path]

    def by_stem(self, stem: str) -> Scan | None:
        return next((x for x in self.scans() if x.name.stem == stem), None)

    def scan_of(self, stem: str) -> Scan | None:
        """The scan whose CSV stem names this frame (the longest whole-token match)."""
        scans_ = self.scans()

        def find():
            best = None
            padded = f"_{stem}_"
            for sc in scans_:
                s = sc.name.stem
                if f"_{s}_" in padded and (best is None or len(s) > len(best.name.stem)):
                    best = sc
            return best
        return self._memoised(("scan_of", stem), find)

    # ── partners ─────────────────────────────────────────────────────────────
    def dark_for(self, sc: Scan, max_fraction: float = 0.3) -> tuple[float, float, str] | None:
        """(i0 dark / s, bstop dark / s, its scan) for a scan: its own dark scan (same sample and
        position with the dark word), else the nearest dark scan in time. A 'dark' scan whose i0 is
        more than ``max_fraction`` of the run's beam level had beam in it and is passed over."""
        self.scans()
        return self._memoised(("dark", id(sc), max_fraction), lambda: self._dark_for(sc, max_fraction))

    def _dark_for(self, sc: Scan, max_fraction: float):
        darks = [d for d in self.scans() if d.role == "dark" and d.i0 is not None and d.t is not None]
        if not darks:
            return None
        own = [d for d in darks if strip_dark(d.name.sample, self.roles) == sc.name.sample
               and d.name.position_key == sc.name.position_key and d.name.scan == sc.name.scan]
        same = [d for d in darks if strip_dark(d.name.sample, self.roles) == sc.name.sample]
        rest = sorted(darks, key=lambda d: abs(d.mtime - sc.mtime))
        # beam in a 'dark' scan: against the run's beam level, not this scan's (a scan during a ramp
        # after a refill can be at 20 % of the beam, below which a real dark would be passed over)
        ref = self.beam_level()
        for d in own + same + rest:
            di0, dbs = d.per_s("i0"), d.per_s("bstop")
            if np.isfinite(di0) and np.isfinite(dbs) and (not np.isfinite(ref) or di0 < max_fraction * ref):
                return di0, dbs, d.name.stem
        return None

    def beam_level(self) -> float:
        """The run's beam: median over the scans with beam of their 90th percentile i0 per second."""
        self.scans()

        def level():
            v = []
            for x in self._list:
                if x.role != "dark" and x.i0 is not None and x.t is not None and len(x.i0):
                    with np.errstate(divide="ignore", invalid="ignore"):
                        r = x.i0 / np.where(x.t > 0, x.t, np.nan)
                    if np.isfinite(r).any():
                        v.append(np.nanpercentile(r, 90))
            return float(np.median(v)) if v else np.inf
        return self._memoised(("beam",), level)

    def empty_for(self, sc: Scan) -> tuple[float, str] | None:
        """(bstop / i0 of the empty beam, dark-corrected, its scan): the empty-beam scan nearest in time."""
        self.scans()
        return self._memoised(("empty", id(sc)), lambda: self._empty_for(sc))

    def _empty_for(self, sc: Scan):
        empties = sorted((e for e in self.scans() if e.role == "empty" and e.i0 is not None and e.bstop is not None),
                         key=lambda e: abs(e.mtime - sc.mtime))
        for e in empties:
            d = self.dark_for(e)
            di0, dbs = (d[0], d[1]) if d else (0.0, 0.0)
            ok = beam_on(e, di0)
            if not ok.any():
                continue
            with np.errstate(divide="ignore", invalid="ignore"):
                r = (e.bstop[ok] - dbs * e.t[ok]) / (e.i0[ok] - di0 * e.t[ok])
            r = r[np.isfinite(r) & (r > 0)]
            if r.size:
                return float(np.median(r)), e.name.stem
        return None


def beam_on(sc: Scan, i0_dark_s: float = 0.0, frac: float = 0.5) -> np.ndarray:
    """Frames of a scan with beam: i0 per second, dark subtracted, at least ``frac`` of the scan's beam
    (its 90th percentile, so a beam dump in most of the scan still leaves the beam level right)."""
    if sc.i0 is None or sc.t is None:
        return np.ones(0, bool)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = (sc.i0 - i0_dark_s * sc.t) / np.where(sc.t > 0, sc.t, np.nan)
    ref = np.nanpercentile(r[r > 0], 90) if np.any(r > 0) else np.nan
    return np.isfinite(r) & (r > 0) & (r >= frac * ref)


def frame_checks(sc: Scan, row: int, i0_dark_s: float, bs_dark_s: float, checks: dict) -> tuple[bool, list[str]]:
    """Step 3 for one frame: (reject, flags). Beam off rejects; a ramp in i0 or a jump in bstop / i0
    within the scan flags."""
    frac = float(checks.get("beam_off_frac", 0.5))
    if sc.i0 is None or sc.t is None or not (0 <= row < len(sc.i0)):
        return False, []
    t = sc.t
    with np.errstate(divide="ignore", invalid="ignore"):
        i0s = (sc.i0 - i0_dark_s * t) / np.where(t > 0, t, np.nan)
        ratio = (sc.bstop - bs_dark_s * t) / (sc.i0 - i0_dark_s * t) if sc.bstop is not None else None
    good = beam_on(sc, i0_dark_s, frac)
    flags = []
    if not good[row]:
        med = np.nanmedian(i0s[good]) if good.any() else np.nan
        return True, [f"beam off: i0 {i0s[row]:.3g}/s against {med:.3g}/s in its scan"]
    med = float(np.nanmedian(i0s[good]))
    dev = i0s[row] / med - 1 if good.sum() > 1 and med > 0 else 0.0     # this frame against its scan
    if abs(dev) > float(checks.get("ramp", 0.05)):
        flags.append(f"i0 {100 * dev:+.0f} % from its scan median (ramp or top-up)")
    if ratio is not None and good.sum() > 1:
        rm = float(np.nanmedian(ratio[good]))
        if rm > 0 and abs(ratio[row] / rm - 1) > float(checks.get("jump", 0.02)):
            flags.append(f"bstop/i0 {100 * (ratio[row] / rm - 1):+.1f} % from its scan (sample moved?)")
    return False, flags


class PdiScanIndex(ScanIndex):
    """The same scans, roles and partners from the .pdi next to every frame, for a run without scan CSVs
    (metadata format .pdi): the frames of one scan are the .pdi files with one stem (file prefix and
    frame index taken off), in index order. Each .pdi is read once (they do not change once written);
    the folder is listed, not stat-ed, so a 10 000-frame run costs one directory listing per pass."""

    def __init__(self, pdi_dir: Path, roles: dict | None = None, columns: dict | None = None,
                 prefixes=(), ttl: float = 2.0):
        super().__init__(pdi_dir, roles, columns, ttl)
        self.prefixes = tuple(p for p in prefixes if p)
        self._pdi: dict = {}          # file name -> (stem, index, counters, mtime)
        self._scans: dict = {}        # stem -> (signature, Scan)

    def files_of(self, sc: Scan) -> list[Path]:
        """The .pdi files of a scan, in frame order."""
        self.scans()
        rows = sorted((idx, n) for n, (stem, idx, _c, _m) in self._pdi.items() if stem == sc.name.stem)
        return [self.csv_dir / n for _, n in rows]

    def _counters(self, path: Path) -> dict:
        out = {}
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return out
        part = text.split("All Counters", 1)[1] if "All Counters" in text else ""
        for line in part.splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                try:
                    out[k.strip()] = float(v.strip().rstrip(";"))
                except ValueError:
                    pass
            elif line.lstrip().startswith("#") and out:
                break                                                  # the next section
        return out

    def _scan_folder(self) -> list[Scan]:
        import os                                                      # noqa: PLC0415
        try:
            names = [e.name for e in os.scandir(self.csv_dir) if e.name.endswith(".pdi")]
        except OSError:
            return []
        for n in names:
            if n in self._pdi:
                continue
            p = self.csv_dir / n
            base = n[: -len(".raw.pdi")] if n.endswith(".raw.pdi") else n[: -len(".pdi")]
            for pre in self.prefixes:
                if base.startswith(pre):
                    base = base[len(pre):]
                    break
            m = INDEX_RE.search(base)
            if not m:
                continue
            c = self._counters(p)
            if not c:
                continue                                                # still being written: next pass
            try:
                mt = p.stat().st_mtime
            except OSError:
                continue
            self._pdi[n] = (base[: m.start()], int(m.group(1)), c, mt)
        groups: dict = {}
        for stem, idx, c, mt in self._pdi.values():
            groups.setdefault(stem, []).append((idx, c, mt))
        out = []
        for stem, rows in sorted(groups.items()):
            rows.sort(key=lambda r: r[0])
            sig = (len(rows), rows[-1][0])
            hit = self._scans.get(stem)
            if hit and hit[0] == sig:
                out.append(hit[1])
                continue
            name = parse_frame(stem + ".pdi", "", ".pdi")
            sc = Scan(self.csv_dir / f"{stem}.pdi", name, role_of(name.sample, self.roles), min(r[2] for r in rows))
            n = max(r[0] for r in rows) + 1                            # row = frame index, as in the CSV
            for attr, key in (("i0", "i0"), ("bstop", "bstop"), ("t", "time"), ("mon", "monitor")):
                col = None
                for r in rows:
                    col = column(r[1].keys(), key, self.columns)
                    if col:
                        break
                if col is None:
                    continue
                a = np.full(n, np.nan)
                for idx, c, _ in rows:
                    if col in c:
                        a[idx] = c[col]
                setattr(sc, attr, a)
            self._scans[stem] = (sig, sc)
            out.append(sc)
        return out
