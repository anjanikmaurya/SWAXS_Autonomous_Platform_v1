"""
src/beamline/saxspoint_transfer.py: bring each SAXSpoint measurement into the project.

SAXSdrive saves its NeXus files on the SAXSpoint PC. After it answers "finished"
for a postfix, the platform waits for the file(s) carrying that postfix and copies
them into ``<project>/2D/`` (SAXSdrive's subfolders kept: they carry the sample name; no
SAXS / WAXS split, one measurement holds both), where the Reduction app looks. Two sources, the same
rules:

  local   the platform runs on the SAXSpoint PC (first test): copy from a folder
  sftp    the platform runs on another PC: the same SFTP connection the calibration
          app uses for the beamline (src/preprocess/sftp_sync.py, paramiko)

Rules, both sources
  * READ ONLY on the instrument side: files are listed and read, never moved,
    renamed, written or deleted there.
  * A file is copied only once its size has stopped changing for ``settle_s``
    (SAXSdrive may still be closing it), to ``<name>.part`` and then renamed, so
    the pipeline never sees half a file.
  * Only a file new or changed since the shot started counts (snapshot before
    "start"). A file with the same name and the very same bytes is not copied
    again; the same name with different data is kept as <stem>__2.<ext>, never
    overwritten. Two new files with one name are refused.
  * No file within ``arrive_timeout_s`` of "finished" is an error, not a wait
    forever: the measurement is reported as collected-but-missing.
  * The destination may not be the source folder or inside it.

Name matching: the manual says only that the postfix is appended to the data
file names (Command Interface Rev. 04, p. 2); the exact pattern is to be
confirmed on the instrument. A file matches when its name contains the postfix
followed by an end of name, a dot or an underscore, so ``Run4_r01_sample`` does
not match ``Run4_r013_sample``.
"""
from __future__ import annotations

import os
import re
import shutil
import stat as _stat
import time
from pathlib import Path, PurePosixPath

DEFAULTS = {
    "mode": "local",            # local | sftp
    "source_dir": "",           # SAXSdrive data folder (local path, or remote path for sftp)
    "dest_dir": "",             # <project>/2D
    "settle_s": 3.0,            # size unchanged this long before copying
    "poll_s": 1.0,
    "arrive_timeout_s": 120.0,  # after "finished"
    "suffixes": [".h5", ".h5z", ".nxs", ".hdf5", ".sim.json"],   # NeXus (+ the simulator's stand-in)
    # sftp only (same keys as the calibration app's SFTP sync)
    "host": "", "port": 22, "username": "", "password": "", "key_path": "",
}


class TransferError(RuntimeError):
    """No file arrived, or the copy failed."""


def matches(name: str, postfix: str) -> bool:
    """Does a file name carry this postfix (and not a longer one)?"""
    if not postfix:
        return False
    return re.search(r"(?:^|(?<=[_.\-]))" + re.escape(postfix) + r"(?=$|[._])", name) is not None


def _has_suffix(name: str, suffixes) -> bool:
    low = name.lower()
    return any(low.endswith(s.lower()) for s in (suffixes or []))


# ── sources: list and read, nothing else ─────────────────────────────────────
class LocalSource:
    def __init__(self, folder: str | Path) -> None:
        self.folder = Path(folder)

    def describe(self) -> str:
        return f"local folder {self.folder}"

    def list(self) -> list[tuple[str, str, int]]:
        """[(id, name, size, mtime, relative path)] for every file under the folder. The
        relative path keeps SAXSdrive's subfolders (frames/<sample>/<config>/), which carry
        the sample name: the file's own sample field is the experiment name."""
        out = []
        if not self.folder.is_dir():
            return out
        for root, _dirs, files in os.walk(self.folder):
            for f in files:
                p = Path(root) / f
                try:
                    st = p.stat()
                    out.append((str(p), f, st.st_size, st.st_mtime, p.relative_to(self.folder).as_posix()))
                except OSError:
                    pass
        return out

    def fetch(self, ident: str, local_tmp: Path) -> None:
        with open(ident, "rb") as src, open(local_tmp, "wb") as dst:   # read only
            shutil.copyfileobj(src, dst, 1 << 20)

    def close(self) -> None:
        return None


class SftpSource:
    """The calibration app's SFTP connection, used to list and download only."""

    def __init__(self, cfg: dict, connect=None) -> None:
        self.cfg, self.remote = cfg, str(cfg.get("source_dir") or ".")
        self._connect = connect          # tests inject a fake; default: sftp_sync._connect
        self._sftp = self._ssh = None

    def describe(self) -> str:
        return f"sftp://{self.cfg.get('username')}@{self.cfg.get('host')}{self.remote}"

    def _client(self):
        if self._sftp is None:
            if self._connect is None:
                from src.preprocess.sftp_sync import _connect          # noqa: PLC0415
                self._connect = _connect
            self._sftp, self._ssh = self._connect(self.cfg)
        return self._sftp

    def list(self) -> list[tuple[str, str, int]]:
        out, stack = [], [self.remote]
        sftp = self._client()
        while stack:
            d = stack.pop()
            for a in sftp.listdir_attr(d):
                rp = str(PurePosixPath(d) / a.filename)
                if a.st_mode is not None and _stat.S_ISDIR(a.st_mode):
                    stack.append(rp)
                else:
                    try:
                        rel = PurePosixPath(rp).relative_to(PurePosixPath(self.remote)).as_posix()
                    except ValueError:
                        rel = a.filename
                    out.append((rp, a.filename, int(a.st_size or 0), float(a.st_mtime or 0), rel))
        return out

    def fetch(self, ident: str, local_tmp: Path) -> None:
        self._client().get(ident, str(local_tmp))                       # download only

    def close(self) -> None:
        for c in (self._sftp, self._ssh):
            try:
                if c is not None:
                    c.close()
            except Exception:
                pass
        self._sftp = self._ssh = None


# ── the transfer ─────────────────────────────────────────────────────────────
class DataTransfer:
    def __init__(self, cfg: dict, source=None, clock=time.time, sleep=time.sleep) -> None:
        self.cfg = {**DEFAULTS, **(cfg or {})}
        mode = str(self.cfg["mode"]).lower()
        if mode not in ("local", "sftp"):
            raise TransferError(f"transfer mode must be 'local' or 'sftp', got {mode!r}")
        if not self.cfg["dest_dir"]:
            raise TransferError("no destination folder (dest_dir): set the project's 2D folder")
        self.dest = Path(self.cfg["dest_dir"])
        if mode == "local":
            if not self.cfg["source_dir"]:
                raise TransferError("no SAXSdrive data folder (source_dir)")
            src, dst = Path(self.cfg["source_dir"]).resolve(), self.dest.resolve()
            if dst == src or src in dst.parents:
                raise TransferError(f"the destination {dst} is the SAXSdrive folder or inside "
                                    f"it: copy into the project, never into the instrument's folder")
        self.source = source or (LocalSource(self.cfg["source_dir"]) if mode == "local"
                                 else SftpSource(self.cfg))
        self.mode, self._clock, self._sleep = mode, clock, sleep
        from collections import deque                              # noqa: PLC0415
        self.copied = deque(maxlen=500)          # bounded over a days-long campaign (RX7)
        self._baseline: dict | None = None

    def set_dest(self, dest: str | Path) -> None:
        """Follow the project folder. The same rule as at construction: never
        into the SAXSdrive folder or inside it."""
        new = Path(dest)
        if self.mode == "local":
            src = Path(self.cfg["source_dir"]).resolve()
            if new.resolve() == src or src in new.resolve().parents:
                raise TransferError(f"the destination {new} is the SAXSdrive folder or inside it")
        self.dest = new

    def describe(self) -> str:
        return f"{self.source.describe()}  →  {self.dest}"

    def test(self) -> tuple[bool, str]:
        """Read-only check: can the source be listed? (nothing is copied)"""
        try:
            n = len(self.source.list())
            return True, f"{self.source.describe()}: {n} file(s) visible"
        except Exception as exc:                              # noqa: BLE001
            return False, f"{self.source.describe()}: {exc}"

    def snapshot(self) -> None:
        """Remember every file (and its size and time) BEFORE a shot, so only a
        file that is new or changed afterwards can be taken as its data (RX2)."""
        try:
            self._baseline = {f[0]: (f[2], f[3]) for f in self.source.list()}
        except Exception:                                         # noqa: BLE001
            self._baseline = None

    def _copy(self, ident: str, name: str, size: int) -> Path:
        """``name`` may be a relative path (subfolders are kept under the destination)."""
        out = self.dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.parent / (out.name + ".part")
        try:
            self.source.fetch(ident, tmp)
            if tmp.stat().st_size != size:
                raise TransferError(f"{name}: copied {tmp.stat().st_size} bytes, expected {size}")
            if out.exists():
                import filecmp                                     # noqa: PLC0415
                if filecmp.cmp(tmp, out, shallow=False):
                    tmp.unlink(missing_ok=True)                    # the very same data: nothing to do
                    return out
                # same name, different data: keep the earlier file, never overwrite
                # it, and never assume name + size means the same data (RX2)
                stem, dot, ext = out.name.partition(".")
                n = 2
                while (out.parent / f"{stem}__{n}{dot}{ext}").exists():
                    n += 1
                out = out.parent / f"{stem}__{n}{dot}{ext}"
            tmp.replace(out)                              # atomic: never half a file
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        self.copied.append(str(out))
        return out

    def wait_for(self, postfix: str, timeout: float | None = None) -> list[Path]:
        """Wait for the file(s) of one measurement, copy them once stable, return
        their paths in the project. Raises TransferError if none arrive."""
        timeout = float(self.cfg["arrive_timeout_s"] if timeout is None else timeout)
        settle, poll = float(self.cfg["settle_s"]), float(self.cfg["poll_s"])
        deadline = self._clock() + timeout
        seen: dict[str, tuple[int, float]] = {}        # ident -> (size, since)
        while True:
            now = self._clock()
            try:
                base = self._baseline or {}
                files = [(f[0], f[4] if len(f) > 4 else f[1], f[2]) for f in self.source.list()
                         if matches(f[1], postfix) and _has_suffix(f[1], self.cfg["suffixes"])
                         and base.get(f[0]) != (f[2], f[3])]        # new or changed since the shot
            except Exception as exc:                              # noqa: BLE001
                raise TransferError(f"cannot list {self.source.describe()}: {exc}") from exc
            stable = []
            for ident, name, size in files:
                prev = seen.get(ident)
                if prev is None or prev[0] != size:
                    seen[ident] = (size, now)
                elif size > 0 and now - prev[1] >= settle:
                    stable.append((ident, name, size))
            if files and len(stable) == len(files):
                names = [n for _i, n, _s in stable]
                if len(set(names)) != len(names):
                    raise TransferError(f"two new files are both named {names} for {postfix!r}: "
                                        f"refusing to guess which is the measurement")
                self._baseline = None
                return [self._copy(i, n, s) for i, n, s in stable]
            if now >= deadline:
                what = (f"{len(files)} file(s) still changing" if files else "no file")
                raise TransferError(f"{what} for {postfix!r} in {self.source.describe()} within "
                                    f"{timeout:g}s of 'finished'")
            self._sleep(poll)

    def close(self) -> None:
        self.source.close()
