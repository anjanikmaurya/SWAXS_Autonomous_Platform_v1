"""
tools/saxspoint_ping.py: is SAXSdrive's Command Interface reachable? READ ONLY.

Sends exactly one "ping" and waits for "pong" (SAXSdrive Command Interface
Description, Rev. 04, p. 2). It never sends "start" or "stop", so it cannot
start a measurement or end the experiment.

Before running, the operator must start an Automatic Experiment in SAXSdrive
whose first sequence is a Trigger sequence (that is what opens the port).

    python tools/saxspoint_ping.py                       # 192.168.100.1:12345
    python tools/saxspoint_ping.py --host 192.168.100.1 --port 12345
    python tools/saxspoint_ping.py --sim                 # against the simulator, no instrument
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.beamline.saxspoint import DEFAULTS, SaxsdriveSim, SaxspointDriver   # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=DEFAULTS["host"])
    ap.add_argument("--port", type=int, default=DEFAULTS["port"])
    ap.add_argument("--sim", action="store_true", help="start a simulated SAXSdrive on localhost first")
    a = ap.parse_args()
    sim = None
    if a.sim:
        sim = SaxsdriveSim()
        sim.operator_start_experiment()
        a.host, a.port = "127.0.0.1", sim.port
    d = SaxspointDriver({"saxspoint": {"host": a.host, "port": a.port}})
    ok = d.ping()
    d.close()
    if sim:
        sim.close()
    print(f"SAXSdrive at {a.host}:{a.port}: " + ("pong ✓" if ok else
          "no answer ✕ (is the Automatic Experiment with a Trigger sequence running?)"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
