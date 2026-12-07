"""Bringing SAXSpoint data into the project: local folder or SFTP, same rules
(src/beamline/saxspoint_transfer.py), and the link to the trigger in
SaxspointDriver. No instrument, no network: the SFTP side is a fake client."""
from __future__ import annotations

import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.beamline.saxspoint import SaxsdriveSim, SaxspointDriver, SaxspointError
from src.beamline.saxspoint_transfer import DataTransfer, SftpSource, TransferError, matches


def _fast(cfg):
    return {"settle_s": 0.05, "poll_s": 0.02, "arrive_timeout_s": 1.0, **cfg}


def _snapshot(folder: Path) -> dict:
    return {str(p): (p.stat().st_size, p.stat().st_mtime) for p in folder.rglob("*") if p.is_file()}


# ── matching ─────────────────────────────────────────────────────────────────
def test_postfix_matching_does_not_confuse_neighbours():
    assert matches("AutoRun_001_Run4_r013_sample.h5z", "Run4_r013_sample")
    assert matches("Run4_r013_sample_frame2.h5", "Run4_r013_sample")
    assert not matches("AutoRun_001_Run4_r0130_sample.h5z", "Run4_r013_sample")
    assert not matches("AutoRun_Run4_r013_samplex.h5", "Run4_r013_sample")
    assert not matches("anything.h5", "")


# ── local folder ─────────────────────────────────────────────────────────────
def test_local_copy_is_read_only_on_the_instrument_side(tmp_path):
    src, dst = tmp_path / "SAXSdrive" / "Data", tmp_path / "proj" / "2D" / "SAXS"
    (src / "sub").mkdir(parents=True)
    (src / "sub" / "AutoRun_001_Run4_r013_sample.h5z").write_bytes(b"x" * 5000)
    (src / "AutoRun_002_Run4_r013_bkg.h5z").write_bytes(b"y" * 10)
    before = _snapshot(src)
    t = DataTransfer(_fast({"mode": "local", "source_dir": str(src), "dest_dir": str(dst)}))
    got = t.wait_for("Run4_r013_sample")
    assert [p.name for p in got] == ["AutoRun_001_Run4_r013_sample.h5z"]
    assert got[0].read_bytes() == b"x" * 5000
    assert not list(dst.glob("*.part"))
    assert _snapshot(src) == before, "nothing on the SAXSpoint side may change"
    assert t.wait_for("Run4_r013_sample") == got and len(t.copied) == 1, "not copied twice"


def test_a_file_still_growing_is_not_copied_until_it_settles(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    f = src / "AutoRun_001_Run4_r014_sample.h5"
    f.write_bytes(b"a")
    ticks = {"n": 0}
    def sleep(_s):                       # SAXSdrive keeps writing for 3 polls
        ticks["n"] += 1
        if ticks["n"] <= 3:
            with open(f, "ab") as h:
                h.write(b"b" * 100)
    t = DataTransfer(_fast({"mode": "local", "source_dir": str(src), "dest_dir": str(dst),
                            "settle_s": 0.0}), sleep=sleep)
    got = t.wait_for("Run4_r014_sample")
    assert got[0].stat().st_size == 301 and ticks["n"] >= 4


def test_no_file_is_an_error_not_a_wait_forever(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    t = DataTransfer(_fast({"mode": "local", "source_dir": str(src), "dest_dir": str(dst),
                            "arrive_timeout_s": 0.2}))
    with pytest.raises(TransferError, match="no file .*within"):
        t.wait_for("Run4_r099_sample")


@pytest.mark.parametrize("dest", ["same", "inside"])
def test_copying_into_the_instrument_folder_is_refused(tmp_path, dest):
    src = tmp_path / "SAXSdrive"
    src.mkdir()
    d = src if dest == "same" else src / "proj" / "2D" / "SAXS"
    with pytest.raises(TransferError, match="never into the instrument"):
        DataTransfer({"mode": "local", "source_dir": str(src), "dest_dir": str(d)})


def test_bad_settings_are_refused(tmp_path):
    with pytest.raises(TransferError):
        DataTransfer({"mode": "ftp", "source_dir": "x", "dest_dir": str(tmp_path)})
    with pytest.raises(TransferError):
        DataTransfer({"mode": "local", "source_dir": "x", "dest_dir": ""})


# ── SFTP (a fake server: list and get only) ──────────────────────────────────
class FakeSftp:
    def __init__(self, files: dict) -> None:
        self.files, self.calls = files, []

    def listdir_attr(self, d):
        self.calls.append(("listdir_attr", d))
        d = d.rstrip("/")
        kids = {}
        for path, data in self.files.items():
            if path.startswith(d + "/"):
                head = path[len(d) + 1:].split("/", 1)
                kids[head[0]] = None if len(head) > 1 else len(data)
        return [SimpleNamespace(filename=k, st_size=v or 0, st_mtime=1.0,
                                st_mode=stat.S_IFDIR if v is None else stat.S_IFREG)
                for k, v in kids.items()]

    def get(self, remote, local):
        self.calls.append(("get", remote))
        Path(local).write_bytes(self.files[remote])

    def close(self):
        self.calls.append(("close",))


def test_sftp_copies_the_same_way_and_only_lists_and_gets(tmp_path):
    fake = FakeSftp({"/data/Auto_Run/2026/AutoRun_001_Run4_r013_sample.h5z": b"n" * 42,
                     "/data/Auto_Run/other.txt": b"z"})
    cfg = _fast({"mode": "sftp", "source_dir": "/data/Auto_Run", "dest_dir": str(tmp_path / "dst"),
                 "host": "192.168.100.1", "username": "saxs"})
    src = SftpSource(cfg, connect=lambda c: (fake, fake))
    t = DataTransfer(cfg, source=src)
    got = t.wait_for("Run4_r013_sample")
    assert got[0].read_bytes() == b"n" * 42
    assert {c[0] for c in fake.calls} <= {"listdir_attr", "get", "close"}, \
        "SFTP may only list and download"
    t.close()


# ── linked to the trigger ────────────────────────────────────────────────────
def test_finished_waits_for_the_data_then_reports_the_files(tmp_path):
    sim = SaxsdriveSim(measure_s=0.1, data_dir=tmp_path / "SAXSdrive")
    sim.operator_start_experiment()
    try:
        d = SaxspointDriver({"saxspoint": {"host": "127.0.0.1", "port": sim.port,
                                           "expected_measure_s": 1, "measure_margin_s": 2},
                             "transfer": _fast({"mode": "local", "source_dir": str(tmp_path / "SAXSdrive"),
                                                "dest_dir": str(tmp_path / "proj" / "2D" / "SAXS")})})
        d.collect(recipe_id="Run4_r013", role="sample")
        assert len(d.last_files) == 1 and d.last_files[0].endswith("_Run4_r013_sample.sim.json")
        assert Path(d.last_files[0]).parent == tmp_path / "proj" / "2D" / "SAXS"
        d.close()
    finally:
        sim.close()


def test_finished_without_a_file_is_reported(tmp_path):
    sim = SaxsdriveSim(measure_s=0.1, data_dir=None)          # writes nothing
    sim.operator_start_experiment()
    (tmp_path / "SAXSdrive").mkdir()
    try:
        d = SaxspointDriver({"saxspoint": {"host": "127.0.0.1", "port": sim.port,
                                           "expected_measure_s": 1, "measure_margin_s": 2},
                             "transfer": _fast({"mode": "local", "source_dir": str(tmp_path / "SAXSdrive"),
                                                "dest_dir": str(tmp_path / "proj"),
                                                "arrive_timeout_s": 0.3})})
        with pytest.raises(SaxspointError, match="finished Run4_r001_sample, but its data did not arrive"):
            d.collect(recipe_id="Run4_r001", role="sample")
        assert d.sent == ["start"]
        d.close()
    finally:
        sim.close()


def test_subfolders_are_kept_because_they_carry_the_sample_name(tmp_path):
    """The SAXSdrive file's sample field is the experiment name; the sample is the folder
    (frames/<sample>/<config>/). Copying flat lost it and renamed clashes to __2."""
    src, dst = tmp_path / "SAXSdrive", tmp_path / "proj" / "2D" / "SAXS"
    name = "20261029_Exp_Cu_BSNi3mm_SDD1598mm_Pano11_frames_Run4_r013_sample.h5z"
    for s in ("FAU_C1", "MFI_A3"):
        d = src / "frames" / s / f"{s}_000_SAXS_CuSource"
        d.mkdir(parents=True)
        (d / name).write_bytes(s.encode() * 100)
    t = DataTransfer(_fast({"mode": "local", "source_dir": str(src), "dest_dir": str(dst)}))
    got = sorted(t.wait_for("Run4_r013_sample"))
    assert [p.relative_to(dst).as_posix() for p in got] == [
        f"frames/FAU_C1/FAU_C1_000_SAXS_CuSource/{name}", f"frames/MFI_A3/MFI_A3_000_SAXS_CuSource/{name}"]
    assert not list(dst.rglob("*__2*"))
