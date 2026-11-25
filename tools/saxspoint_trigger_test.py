"""
tools/saxspoint_trigger_test.py: ONE test measurement on the SAXSpoint 700, then
bring its file into the project. Run it with the operator present.

What it sends (SAXSdrive Command Interface Rev. 04, p. 2): one "ping", then, after
you type "yes", one "start" with your postfix. It waits for finished / failed /
canceled with its own timeout. It NEVER sends "stop" and nothing else: exposure,
frames, positions and temperature are whatever the operator's Automatic
Experiment defines.

Before running: in SAXSdrive, a short Automatic Experiment with the Trigger
sequence first (IP of the SAXSpoint PC, port 12345), then Start.

Both data setups (choose with --mode):

  # platform on the SAXSpoint PC: copy from a local folder
  python tools/saxspoint_trigger_test.py --mode local ^
      --source-dir "D:\\SAXSdrive\\Data\\Auto_Run" --dest-dir "C:\\Data\\Test\\2D\\SAXS"

  # platform on another PC: SFTP from the SAXSpoint PC (asks for the password)
  python tools/saxspoint_trigger_test.py --mode sftp --sftp-host 192.168.100.1 ^
      --sftp-user saxs --source-dir "/D:/SAXSdrive/Data/Auto_Run" --dest-dir ~/Data/Test/2D/SAXS

  # no instrument: against the simulated SAXSdrive
  python tools/saxspoint_trigger_test.py --sim

Report back: the printed file name(s) (does the full postfix appear?) and the folder.
"""
from __future__ import annotations

import argparse
import getpass
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.beamline.saxspoint import DEFAULTS, SaxsdriveSim, SaxspointDriver, SaxspointError   # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=DEFAULTS["host"], help="SAXSdrive Command Interface address")
    ap.add_argument("--port", type=int, default=DEFAULTS["port"])
    ap.add_argument("--postfix", default="Run4_r013_sample", help="appended to the data file name")
    ap.add_argument("--expected-s", type=float, default=120.0, help="how long the experiment's measurement takes")
    ap.add_argument("--margin-s", type=float, default=120.0, help="our timeout = expected + margin")
    ap.add_argument("--mode", choices=("local", "sftp", "none"), default="none",
                    help="how to bring the file into the project (none: only trigger)")
    ap.add_argument("--source-dir", default="", help="SAXSdrive data folder (local path, or remote path for sftp)")
    ap.add_argument("--dest-dir", default="", help="the project's 2D/SAXS folder")
    ap.add_argument("--sftp-host", default="")
    ap.add_argument("--sftp-port", type=int, default=22)
    ap.add_argument("--sftp-user", default="")
    ap.add_argument("--sftp-key", default="", help="private key file (else a password is asked)")
    ap.add_argument("--arrive-timeout-s", type=float, default=120.0)
    ap.add_argument("--sim", action="store_true", help="use the simulated SAXSdrive (no instrument)")
    ap.add_argument("--yes", action="store_true", help="do not ask before triggering (simulation only)")
    a = ap.parse_args()

    sim = None
    if a.sim:
        tmp = Path(tempfile.mkdtemp(prefix="saxsdrive_sim_"))
        sim = SaxsdriveSim(measure_s=2.0, data_dir=tmp / "SAXSdrive")
        sim.operator_start_experiment()
        a.host, a.port, a.expected_s, a.margin_s = "127.0.0.1", sim.port, 2.0, 10.0
        a.mode, a.source_dir = "local", str(tmp / "SAXSdrive")
        a.dest_dir = a.dest_dir or str(tmp / "project" / "2D" / "SAXS")
    elif a.yes:
        print("--yes is only allowed with --sim: on the instrument you confirm each trigger.")
        return 2

    cfg = {"saxspoint": {"host": a.host, "port": a.port,
                         "expected_measure_s": a.expected_s, "measure_margin_s": a.margin_s}}
    if a.mode != "none":
        t = {"mode": a.mode, "source_dir": a.source_dir, "dest_dir": a.dest_dir,
             "arrive_timeout_s": a.arrive_timeout_s}
        if a.mode == "sftp":
            t.update(host=a.sftp_host, port=a.sftp_port, username=a.sftp_user, key_path=a.sftp_key)
            if not a.sftp_key:
                t["password"] = getpass.getpass(f"SFTP password for {a.sftp_user}@{a.sftp_host}: ")
        cfg["transfer"] = t
    try:
        d = SaxspointDriver(cfg)
    except Exception as exc:                                   # noqa: BLE001
        print(f"Settings refused: {exc}")
        return 2
    if d.transfer is not None:
        ok, msg = d.transfer.test()
        print(("✓ " if ok else "✕ ") + "data source: " + msg)
        if not ok:
            return 1

    print(f"SAXSdrive at {a.host}:{a.port}: ", end="", flush=True)
    if not d.ping():
        print("no answer ✕ (is the Automatic Experiment with a Trigger sequence running?)")
        return 1
    print("pong ✓")
    if not (a.sim and a.yes):
        ans = input(f'Send ONE "start" with postfix {a.postfix!r} ({len(a.postfix)} characters)? '
                    f'Type yes to measure: ')
        if ans.strip().lower() != "yes":
            print("Nothing sent.")
            d.close()
            return 0
    try:
        d.collect(postfix=a.postfix, exposure=a.expected_s, frames=1)
    except SaxspointError as exc:
        print(f"✕ {exc}")
        d.close()
        return 1
    print(f"✓ SAXSdrive: {d.last_result.get('Value')} for {d.last_result.get('NexusFilePostfix')!r}")
    for f in d.last_files:
        print(f"✓ copied: {f}")
    if d.transfer is None:
        print("(no copy: --mode none). Look in SAXSdrive's data folder for the file name.")
    d.close()
    if sim:
        sim.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
