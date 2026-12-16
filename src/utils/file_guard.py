"""A settings file changed outside the page that is about to save it (December 2026).

``version(path)`` is a short hash of the file's bytes ('' when there is none). A page keeps the version it loaded
and sends it back with its save; the save is refused when the file now has another version, unless the user
chooses to overwrite. Used by the BL 1-5 "Save as YAML" (reduction/app.py); the SAXSpoint 700 settings merge
key by key instead (src/reduction/saxspoint/settings.py save_checked).
"""
from __future__ import annotations

import hashlib
from pathlib import Path


def version(path) -> str:
    try:
        return hashlib.sha1(Path(path).read_bytes()).hexdigest()[:12]
    except OSError:
        return ""


def mtime(path) -> float | None:
    try:
        return Path(path).stat().st_mtime
    except OSError:
        return None


def changed_since(path, base: str | None) -> bool:
    """True when the file exists and differs from the version the page loaded (no base: a new file, not changed)."""
    cur = version(path)
    return bool(cur and base and cur != base)
