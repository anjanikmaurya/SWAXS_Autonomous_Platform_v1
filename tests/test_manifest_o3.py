"""O3: per-frame file records are written without rewriting the whole manifest."""
from __future__ import annotations

import json
import time

from src import manifest as M


def _seed(root, n):
    def mut(m):
        for i in range(n):
            M.add_file_entry(m, path=root / f"f{i}.dat", stage="reduced", detector="saxs", keyword="S", scan_idx=i)
    M.update_manifest(root, mut)


def test_put_file_entries_adds_rows_and_keeps_the_rest(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "_JSON_EXPORT_S", 0.0)
    _seed(tmp_path, 5)
    M.update_manifest(tmp_path, lambda m: M.set_project_meta(m, last_run_by="Albert"))
    M.put_file_entries(tmp_path, [dict(path=tmp_path / "new.dat", stage="reduced", detector="waxs",
                                       keyword="S", scan_idx=9, metadata={"T": 0.5})])
    m = M.load_manifest(M.manifest_path_for(tmp_path))
    assert len(m["files"]) == 6 and m["project_meta"]["last_run_by"] == "Albert"
    rec = m["files"][str((tmp_path / "new.dat").resolve())]
    assert rec["detector"] == "waxs" and rec["metadata"] == {"T": 0.5}
    j = json.loads(M.manifest_path_for(tmp_path).read_text())                 # the JSON export follows
    assert len(j["files"]) == 6
    assert M.query_files(tmp_path, detector="waxs")                          # indexed columns filled


def test_put_file_entries_creates_the_db_on_first_write(tmp_path):
    M.put_file_entries(tmp_path, [dict(path=tmp_path / "a.dat", stage="reduced", detector="saxs", keyword="S")])
    assert len(M.load_manifest(M.manifest_path_for(tmp_path))["files"]) == 1


def test_a_frame_write_no_longer_grows_with_the_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "_JSON_EXPORT_S", 3600.0)                          # export deferred, as in a run
    _seed(tmp_path, 4000)
    t = time.perf_counter()
    for i in range(20):
        M.put_file_entries(tmp_path, [dict(path=tmp_path / f"n{i}.dat", stage="reduced", detector="saxs", keyword="S")])
    fast = (time.perf_counter() - t) / 20
    t = time.perf_counter()
    for i in range(3):
        M.update_manifest(tmp_path, lambda m, i=i: M.add_file_entry(m, path=tmp_path / f"u{i}.dat", stage="reduced",
                                                                   detector="saxs", keyword="S"))
    slow = (time.perf_counter() - t) / 3
    assert fast < slow / 5, (fast, slow)
    assert len(M.load_manifest(M.manifest_path_for(tmp_path))["files"]) == 4023
