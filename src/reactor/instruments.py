"""
src/reactor/instruments.py: which X-ray instrument measures, and which line heats.

Two independent choices (reactor/config.yml ``instrument:``; changed in the
Instruments tab, only when idle with an empty queue):

  measure   "beamline"   SSRL beamline 1-5 through SPEC (as before)
            "saxspoint"  the lab SAXSpoint 700 through SAXSdrive, trigger only
  heater    "instrument" through the beamline: SPEC sets and reads it (as before;
                         beamline only, a trigger-only SAXSpoint cannot)
            "separate"   the reactor's own heater controller (src/reactor/heater.py)
            "none"       no heater: recipes above ``heater.room_max_c`` are refused

The Simulation | Hardware switch still decides real or simulated for everything
at once; in Simulation the chosen instrument is its simulated twin (MockBeamline,
or the simulated SAXSdrive) and the separate heater is SimHeater.
"""
from __future__ import annotations

from pathlib import Path

MEASURES = ("beamline", "saxspoint")
HEATERS = ("instrument", "separate", "none")
MEASURE_NAMES = {"beamline": "Beamline 1-5", "saxspoint": "SAXSpoint 700"}
HEATER_NAMES = {"instrument": "through the beamline (SPEC)", "separate": "separate controller",
                "none": "none (room temperature only)"}


def defaults(cfg: dict) -> tuple[str, str]:
    """The startup choice from the config (beamline + instrument heater if unset)."""
    ins = (cfg or {}).get("instrument") or {}
    m = str(ins.get("measure", "beamline")).strip().lower()
    h = str(ins.get("heater", "instrument")).strip().lower()
    return (m if m in MEASURES else "beamline"), (h if h in HEATERS else "instrument")


def check_pair(measure: str, heater: str) -> str:
    """'' if the pair is allowed, else why not."""
    if measure not in MEASURES:
        return f"unknown instrument {measure!r} (use {', '.join(MEASURES)})"
    if heater not in HEATERS:
        return f"unknown heater {heater!r} (use {', '.join(HEATERS)})"
    if measure == "saxspoint" and heater == "instrument":
        return ("a trigger-only SAXSpoint cannot set or read the reactor temperature: "
                "choose a separate heater controller, or none")
    return ""


def project_2d(folder: str) -> str:
    """The project's 2D folder, from a project root (or a 2D folder, or an old 2D/SAXS one).

    SAXSpoint files go into 2D itself, not 2D/SAXS: one SAXSpoint measurement holds SAXS and
    WAXS configurations alike, and SAXSdrive's subfolders (frames/<sample>/<configuration>/)
    are kept because they carry the sample name. The beamline 1-5 layout (2D/SAXS, 2D/WAXS)
    is not used for the SAXSpoint (December 2026)."""
    if not folder:
        return ""
    p = Path(folder)
    if p.name.upper() == "SAXS" and p.parent.name.upper() == "2D":
        return str(p.parent)
    if p.name.upper() == "2D":
        return str(p)
    return str(p / "2D")


def make_saxspoint(cfg: dict, backend: str, project: str):
    """SaxspointDriver for this backend. In Simulation a simulated SAXSdrive runs
    on localhost with its experiment already started (the operator's step), and
    its files are copied from its own folder, exactly as from the real one."""
    from src.beamline.saxspoint import SaxsdriveSim, SaxspointDriver    # noqa: PLC0415
    sp = dict((cfg or {}).get("saxspoint") or {})
    tr = dict(sp.pop("transfer", None) or {})
    # the configured (real) settings, kept apart from the simulator's localhost
    # overrides: the page shows and saves THESE, never the simulator's (RU2)
    saved = {"host": sp.get("host", ""), "port": sp.get("port", ""),
             **{k: tr.get(k) for k in ("mode", "source_dir", "username", "key_path",
                                       "arrive_timeout_s", "settle_s") if k in tr},
             "sftp_host": tr.get("host", ""), "sftp_port": tr.get("port", 22)}
    dest = project_2d(project)
    sim = None
    if str(backend).lower() != "real":
        import tempfile                                                  # noqa: PLC0415
        base = Path(project) / ".swaxs_state" if project else Path(tempfile.gettempdir()) / "swaxs"
        sim_dir = base / "saxsdrive_sim"
        m_s = float(sp.get("sim_measure_s", 20.0))
        sim = SaxsdriveSim(measure_s=m_s, data_dir=sim_dir)
        sim.operator_start_experiment()
        # the simulated measurement takes sim_measure_s; our timeout follows it
        sp.update(host="127.0.0.1", port=sim.port, expected_measure_s=m_s)
        tr = {**tr, "mode": "local", "source_dir": str(sim_dir)}
    if dest:
        tr["dest_dir"] = dest
    # without a destination yet the transfer is built when the project is set
    drv = SaxspointDriver({"saxspoint": sp, "transfer": tr if tr.get("source_dir") else {}})
    drv.sim = sim
    drv.saved_settings = saved
    return drv
