"""
src/beamline/driver.py — beamline (SPEC) hardware layer.

Wraps the SSRL BL1-5 SPEC infoserver ("bServer") HTTP API used by the group's
MSD.py: every action is a GET to ``{base_url}<sis_command>`` with a ``spec_cmd``
query param, exactly as the operator scripts do. The reactor calls this the same
way it calls the pump driver.

Two backends, like the pumps:
  • "mock" — simulates a temperature ramp + counters; ``collect`` is a no-op that
    logs. Lets the whole closed loop run and be tested with no beamline.
  • "real" — talks to the bServer over HTTP.

HARD SPEC GUARD
---------------
A single lock serializes every SPEC interaction, and ``collect`` holds it for the
entire acquisition. So while an X-ray collection is running:
  • no other SPEC command (temperature, a second collect) can be sent — they
    block until it finishes, so SPEC is never interrupted mid-macro;
  • live reads (``read_state``) skip instead of blocking, so the reactor control
    loop / emergency-stop stay fully responsive.
This is what lets Stop / E-stop act on the PUMPS ONLY and leave the collection to
finish on its own.

Site-specific SPEC strings (temperature counter, collect / newfile macros) come
from config. Defaults are marked ⚠ CONFIRM — verify them on the beamline.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque

logger = logging.getLogger(__name__)
from pathlib import Path


# ── config ─────────────────────────────────────────────────────────────────────
_DEFAULTS = {
    "backend": "mock",                              # "mock" | "real"
    "base_url": "http://127.0.0.1:18085/SIS/",
    # Live-monitor read source: "epics" (recommended) reads temperature/i0/bstop
    # straight from EPICS via caget — independent of SPEC, no remote control, no ct
    # refresh, and works DURING a collection. "spec" reads SPEC counters (legacy).
    "read_source": "spec",                          # "spec" | "epics"
    "epics_pvs": {},                                # {"temperature": "BL01-5:Aux1Temp.G",
                                                    #  "i0": "BL01-5:AuxInput.A", "bstop": "BL01-5:AuxInput.B"}
    "epics_ca_addr_list": "",                       # EPICS_CA_ADDR_LIST (IOC/gateway IP) — needed to reach the PVs
    "epics_ca_auto_addr_list": "NO",                # EPICS_CA_AUTO_ADDR_LIST when addr_list is set
    "temp_counter": "CTEMP",                        # counter reporting temperature (BL1-5)  [spec read_source]
    "bstop_counter": "bstop",
    "i0_counter": "i0",
    "read_refresh_cmd": "",                          # SPEC cmd run before a read to refresh counters
                                                    #   (get_all_counters is otherwise the LAST count).
                                                    #   e.g. "ct 0.1"  ⚠ may open the shutter — prefer a
                                                    #   shutter-free temperature-query macro if you have one.
    "set_temp_cmd": "csettemp {T}",                 # ramp command (from MSD.py)
    "open_shutter_cmd": "sopen",                    # open the fast shutter (from MSD.py)
    "close_shutter_cmd": "sclose",                  # close the fast shutter (from MSD.py)
    "macro_file": "",                               # collection macro template (.txt); blank = named-cmd mode
    "collect_mode": "commands",                     # "commands" (stream macro lines via bServer — no shared FS) | "qdo" (write file + qdo) | "named"
    "macro_out_file": "",                           # where the filled macro is written (SPEC-readable) — qdo mode only
    "qdo_cmd": 'qdo "{file}"',                       # how SPEC runs the filled macro file (qdo mode)
    "newfile_cmd": "newfile {path}",                # sets save dir + prefix (named-cmd mode)
    "collect_cmd": "ct {exposure}",                 # 2D acquisition (named-cmd mode)
    "refresh_min_interval_s": 10.0,                 # s: minimum gap between read_refresh_cmd
                                                    #   invocations. Throttles the COUNTING (dose,
                                                    #   shutter) without throttling the reading.
    "read_during_collect": False,                   # True → keep polling counters DURING a collection
    "cmd_wait_s": 600.0,                             # max wait for SPEC-not-busy between streamed macro lines
    "http_timeout_s": 10.0,
}

# Placeholders the reactor provides for a macro template, as {{token}} markers
# (double braces so real SPEC syntax — %s, if/for { } blocks — passes untouched):
#   {{sample}} {{main_folder}} {{path}} {{recipe_id}} {{role}} {{temperature}}
#   {{exposure}} {{frames}}
_MACRO_KEYS = ("sample", "main_folder", "path", "recipe_id", "role",
               "temperature", "exposure", "frames")


def render_macro(text: str, params: dict) -> str:
    """Fill a SPEC macro template by replacing {{token}} markers only. Uses plain
    string replacement (NOT str.format/%), so SPEC's own %s and { } blocks are
    left exactly as written."""
    out = text
    for k in _MACRO_KEYS:
        if k in params and params[k] is not None:
            out = out.replace("{{" + k + "}}", str(params[k]))
    return out


def _strip_inline_comment(s: str) -> str:
    """Cut a trailing SPEC #-comment, ignoring # inside quotes."""
    q = None
    for i, ch in enumerate(s):
        if q:
            if ch == q:
                q = None
        elif ch in ("'", '"'):
            q = ch
        elif ch == "#":
            return s[:i].strip()
    return s.strip()


def macro_command_lines(text: str) -> list[str]:
    """Split a rendered SPEC macro into individual commands to send one-by-one via
    ``execute_command`` (the "commands" collect mode). Drops blank lines and
    #-comments, strips inline comments, preserves order. Each remaining statement
    is one SPEC command — the same lines ``qdo`` would run, just streamed over the
    bServer so no file needs to live on a SPEC-shared path."""
    out = []
    for raw in text.splitlines():
        s = _strip_inline_comment(raw.strip())
        if s:
            out.append(s)
    return out


def make_beamline(cfg: dict | None = None):
    c = dict(_DEFAULTS)
    c.update((cfg or {}).get("spec", {}) if cfg else {})
    # .strip() as well as .lower(): the pump layer normalises the same way, and
    # any disagreement between the two means a LIVE beamline paired with
    # SIMULATED pumps (or the reverse). They must resolve identically.
    return (SpecBeamline(c) if str(c.get("backend", "mock")).strip().lower() == "real"
            else MockBeamline(c))


# ── base (owns the hard guard; subclasses implement the _do_* primitives) ──────
class BeamlineDriver:
    def __init__(self, cfg: dict):
        self.cfg = dict(_DEFAULTS); self.cfg.update(cfg or {})
        self._lock = threading.RLock()
        self._collecting = False
        self._collect_started = 0.0      # wall clock of the acquisition in flight
        self._collect_expected_s = 0.0   # exposure × frames for that acquisition

    # -- guarded public API ---------------------------------------------------
    def take_control(self) -> None:
        with self._lock:
            self._do_take_control()

    def set_temperature(self, target_c: float) -> None:
        # blocks until any in-progress collection finishes (never interrupts SPEC)
        with self._lock:
            self._do_set_temperature(float(target_c))

    def open_shutter(self) -> None:
        # guarded: waits for any in-progress collection to finish first
        with self._lock:
            self._do_open_shutter()

    def close_shutter(self) -> None:
        with self._lock:
            self._do_close_shutter()

    def collect(self, **params) -> None:
        """Run a 2D acquisition, holding the SPEC lock for the whole thing.

        Records when it started and how long it SHOULD take, so a consumer can
        tell a normal acquisition from a hung one. That distinction is a safety
        matter, not bookkeeping: while this lock is held the reactor cannot read
        the temperature, and TempController deliberately suppresses its
        staleness alarm for the duration. Without a yardstick for "too long",
        that suppression had no ceiling — see collect_overrun_s (audit R3)."""
        expected = 0.0
        try:
            expected = float(params.get("exposure", 0.0) or 0.0) * \
                       max(1, int(params.get("frames", 1) or 1))
        except (TypeError, ValueError):
            expected = 0.0
        with self._lock:
            self._collecting = True
            self._collect_started = time.time()
            self._collect_expected_s = expected
            try:
                self._do_collect(**params)
            finally:
                self._collecting = False
                self._collect_started = 0.0

    def collect_expected_s(self) -> float:
        """How long the acquisition in progress was supposed to take (s), or 0."""
        return float(getattr(self, "_collect_expected_s", 0.0) or 0.0)

    def collect_overrun_s(self) -> float:
        """Seconds by which the acquisition in progress has exceeded its own
        expected duration, or 0.0 when nothing is collecting / it is on time.

        An acquisition that has run well past exposure × frames is not a pause,
        it is a hang — a detector that never reports not-busy, or a SPEC macro
        line sitting inside its ``cmd_wait_s`` (600 s each, 12 lines in the
        shipped macro: two hours). Everything that treats "collecting" as a
        benign reason to stop watching needs to stop treating it that way past
        this point."""
        if not self._collecting:
            return 0.0
        started = float(getattr(self, "_collect_started", 0.0) or 0.0)
        expected = self.collect_expected_s()
        if not started or not expected:
            return 0.0
        return max(0.0, (time.time() - started) - expected)

    def set_recipe(self, recipe) -> None:
        """Tell the backend which recipe is running.

        No-op on real hardware (SPEC doesn't care). MockBeamline uses it to make
        the SIMULATED particles reflect the recipe being executed, which is what
        lets the full autonomous loop be tested without beam.
        """
        return None

    def set_project_root(self, path: str) -> None:
        """Where synthetic data should be written (mock only; no-op on real)."""
        return None

    def _read_source(self) -> str:
        return str(self.cfg.get("read_source", "spec")).lower()

    def read_state(self) -> dict:
        """Canonical {temperature, bstop, i0}.

        read_source == "epics" (recommended): read the live monitors straight from
        EPICS (caget) — independent of SPEC, so it needs no remote control, no `ct`
        refresh, and keeps working DURING a collection. Never touches the SPEC lock.

        read_source == "spec" (legacy): read SPEC counters. Non-blocking — returns {}
        if a SPEC op (e.g. a collection) holds the lock, unless ``read_during_collect``
        is set, in which case it reads concurrently."""
        if self._read_source() == "epics":
            try:
                return self._read_epics_state()
            except Exception:
                return {}
        if self._collecting and self.cfg.get("read_during_collect"):
            try:
                return self._do_read_state()
            except Exception:
                return {}
        if not self._lock.acquire(blocking=False):
            return {}
        try:
            return self._do_read_state()
        finally:
            self._lock.release()

    def read_counters(self) -> dict:
        if self._read_source() == "epics":
            try:
                return self._read_epics_counters()
            except Exception:
                return {}
        if self._collecting and self.cfg.get("read_during_collect"):
            try:
                return self._do_read_counters()
            except Exception:
                return {}
        if not self._lock.acquire(blocking=False):
            return {}
        try:
            return self._do_read_counters()
        finally:
            self._lock.release()

    # EPICS read path (override in subclasses); base returns nothing.
    def _read_epics_state(self) -> dict: return {}
    def _read_epics_counters(self) -> dict: return self._read_epics_state()

    def read_temperature(self):
        return self.read_state().get("temperature")

    def read_bstop(self):
        return self.read_state().get("bstop")

    def is_collecting(self) -> bool:
        return self._collecting

    def close(self) -> None:
        self._do_close()

    # -- primitives (override) ------------------------------------------------
    def _do_take_control(self) -> None: ...
    def _do_set_temperature(self, target_c: float) -> None: ...
    def _do_open_shutter(self) -> None: ...
    def _do_close_shutter(self) -> None: ...
    def _do_read_counters(self) -> dict: return {}
    def _do_read_state(self) -> dict:
        c = self._do_read_counters()
        return {"temperature": c.get(self.cfg["temp_counter"]),
                "bstop": c.get(self.cfg["bstop_counter"]),
                "i0": c.get(self.cfg["i0_counter"])}
    def _do_collect(self, **params) -> None: ...
    def _do_is_busy(self) -> bool: return False
    def _do_close(self) -> None: ...

    def _wait(self, timeout: float = 600.0) -> bool:
        """True when the instrument is free, False if it was still busy at the
        timeout (audit RX4: a timeout used to count as success)."""
        t0 = time.time()
        while self._do_is_busy():
            if time.time() - t0 >= timeout:
                return False
            time.sleep(0.2)
        return True


# ── mock ─────────────────────────────────────────────────────────────────────
class MockBeamline(BeamlineDriver):
    """In-memory beamline: temperature ramps toward the setpoint; counters faked."""

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        self._target = 25.0
        self._temp = 25.0
        self._last = time.time()
        self._ramp = float(self.cfg.get("mock_ramp_c_per_s", 5.0))
        self._collect_s = float(self.cfg.get("mock_collect_s", 0.0))   # simulate acquisition time
        # Bounded (audit R18). Two acquisitions per condition, each a dict
        # that can carry a rendered macro — over a multi-day mock rehearsal
        # this grew without limit, and only the LAST entry is ever read.
        self.collections: deque = deque(maxlen=200)
        self.shutter = "closed"
        # ── synthetic 2D data generator ──
        # Bound to the BACKEND, not to a free-standing flag: this class is only
        # ever constructed for backend="mock" (make_beamline picks SpecBeamline
        # for "real"), so the simulator is ON by default here and CANNOT exist on
        # real hardware. `simulator.enabled: false` remains available to turn it
        # off within mock — but no config value can turn it on for "real".
        self.simulator = None
        sim_cfg = dict(self.cfg.get("simulator") or {})
        if str(self.cfg.get("backend", "mock")).strip().lower() == "real":
            # Defence in depth: should be unreachable (SpecBeamline handles real).
            logger.error("MockBeamline constructed with backend='real' — refusing "
                         "to start the 2D simulator")
        elif sim_cfg.get("enabled", True):
            try:
                from src.simulator import SimulatedCollector          # noqa: PLC0415
                self.simulator = SimulatedCollector(
                    sim_cfg, project_root=self.cfg.get("project_root", ""),
                    log=lambda m: logger.info("%s", m))
                logger.info("MockBeamline: 2D simulator ON (mock backend) — %s",
                            self.simulator.describe_truth())
            except Exception as exc:                                  # pragma: no cover
                logger.warning("MockBeamline: simulator disabled (%s)", exc)
        else:
            logger.info("MockBeamline: 2D simulator OFF "
                        "(spec.simulator.enabled = false)")

    def _advance(self):
        now = time.time(); dt = now - self._last; self._last = now
        step = self._ramp * dt
        if abs(self._target - self._temp) <= step:
            self._temp = self._target
        else:
            self._temp += step if self._target > self._temp else -step

    def _do_take_control(self): pass

    def _do_set_temperature(self, target_c: float):
        self._advance(); self._target = float(target_c)

    def _do_open_shutter(self): self.shutter = "open"
    def _do_close_shutter(self): self.shutter = "closed"

    def _do_read_counters(self) -> dict:
        self._advance()
        frac = max(0.0, min(1.0, self._temp / max(self._target, 1e-6)))
        return {self.cfg["temp_counter"]: round(self._temp, 2),
                self.cfg["bstop_counter"]: round(1.0e5 * (1 - 0.3 * frac), 1),
                self.cfg["i0_counter"]: 1.0e6}

    # mock EPICS path reuses the faked ramp so read_source="epics" also works off-rig
    def _read_epics_state(self) -> dict:
        return self._do_read_state()

    def _do_close(self):
        """Stop any in-flight synthetic acquisition.

        Without this, a simulated acquisition (up to frames × exposure seconds of
        wall clock) kept writing .raw files into the watched folder AFTER the
        backend had been switched to real — interleaving synthetic and genuine
        frames in the same directory.
        """
        sim = self.simulator
        if sim is not None:
            try:
                sim.stop()
            except Exception:
                logger.exception("could not stop the 2D simulator")

    # Forwarded to the simulator so synthetic particles track the live recipe.
    def set_recipe(self, recipe) -> None:
        if self.simulator is not None:
            self.simulator.set_recipe(recipe)

    def set_project_root(self, path: str) -> None:
        if self.simulator is not None:
            self.simulator.set_project_root(path)

    def _do_collect(self, **params):
        rec = dict(params); rec["t"] = time.time()
        mf = self.cfg.get("macro_file")
        if mf:
            try:
                rec["rendered"] = render_macro(Path(mf).read_text(), params)   # for inspection/tests
            except Exception:
                pass

        simulated_ok = False
        if self.simulator is not None:
            # Write real .raw + metadata. Timing is owned by the simulator
            # (speed_factor: 1.0 honours exposure × frames), so mock_collect_s
            # is skipped to avoid double-counting the acquisition time.
            try:
                rec["simulated"] = self.simulator.collect(
                    prefix=str(params.get("sample") or params.get("recipe_id") or "mock"),
                    role=str(params.get("role", "sample")),
                    data_dir=str(params.get("main_folder") or ""),
                    exposure=float(params.get("exposure", 1.0)),
                    frames=int(params.get("frames", 1)),
                    temperature=float(params.get("temperature", 25.0)),
                    recipe_id=str(params.get("recipe_id", "")))
                simulated_ok = True
            except Exception as exc:
                # Keep the traceback out of the console: the reactor log already
                # reports this in operator-readable form via simulator_error.
                logger.error("2D simulator could not write frames: %s: %s",
                             exc.__class__.__name__, exc)
                rec["simulator_error"] = f"{exc.__class__.__name__}: {exc}"
        if not simulated_ok and self._collect_s:
            # No frames were produced, so fall back to simulating the acquisition
            # DURATION — otherwise collect() returns instantly and callers that
            # rely on is_collecting() see nothing happen.
            time.sleep(self._collect_s)

        self.collections.append(rec)


# ── real (SPEC bServer over HTTP) ──────────────────────────────────────────────
class SpecBeamline(BeamlineDriver):
    def __init__(self, cfg: dict):
        super().__init__(cfg)
        import requests                              # noqa: PLC0415
        self._requests = requests
        self._base = self.cfg["base_url"]
        self._to = float(self.cfg["http_timeout_s"])
        self._have_control = False
        self._caget = None      # lazily imported epics.caget (read_source="epics")

    def _read_epics_state(self) -> dict:
        """Read temperature/i0/bstop live from EPICS (caget). Independent of SPEC —
        no remote control, no ct, works during a collection. Returns {} on any error
        (missing pyepics, unreachable PV) so the live plot just shows a gap."""
        pvs = self.cfg.get("epics_pvs") or {}
        if not pvs:
            return {}
        if self._caget is None:
            # Channel Access address config MUST be set before epics is imported.
            import os                                    # noqa: PLC0415
            addr = self.cfg.get("epics_ca_addr_list")
            if addr:
                os.environ["EPICS_CA_ADDR_LIST"] = str(addr)
                os.environ["EPICS_CA_AUTO_ADDR_LIST"] = str(
                    self.cfg.get("epics_ca_auto_addr_list", "NO"))
            from epics import caget          # noqa: PLC0415  (lazy: only if used)
            self._caget = caget
        out = {}
        for key in ("temperature", "bstop", "i0"):
            name = pvs.get(key)
            if not name:
                continue
            v = self._caget(name, timeout=self._to)
            out[key] = float(v) if v is not None else None
        return out

    def _sis(self, command: str, **params):
        r = self._requests.get(self._base + command, params=params, timeout=self._to)
        r.raise_for_status()
        return r.json().get("data")

    def _ensure_control(self):
        # The bServer only runs execute_command while we hold remote control
        # (see main.py handleGET_test: get_remote_control before execute_command).
        # Acquire once, then remember — otherwise commands (ct, csettemp, qdo) are
        # silently ignored and counters never refresh.
        if not self._have_control:
            self._sis("get_remote_control")
            self._have_control = True

    def _cmd(self, spec_cmd: str):
        self._ensure_control()
        try:
            return self._sis("execute_command", spec_cmd=spec_cmd)
        except Exception:
            # a bServer restart drops remote control: take it again next time (RX7)
            self._have_control = False
            raise

    def _do_take_control(self):
        self._sis("get_remote_control")
        self._have_control = True

    def _do_close(self):
        try:
            if self._have_control:
                self._sis("release_remote_control")
                self._have_control = False
        except Exception:
            pass

    def _do_set_temperature(self, target_c: float):
        self._cmd(self.cfg["set_temp_cmd"].format(T=float(target_c)))

    def _do_open_shutter(self):
        self._cmd(self.cfg["open_shutter_cmd"]); self._wait(timeout=30.0)

    def _do_close_shutter(self):
        self._cmd(self.cfg["close_shutter_cmd"]); self._wait(timeout=30.0)

    def _do_read_counters(self) -> dict:
        # get_all_counters returns the values from SPEC's LAST count, so they're
        # stale until something counts. Optionally run a refresh command first to
        # update them (skipped during a collection — never count mid-acquisition).
        #
        # THE REFRESH IS THROTTLED SEPARATELY FROM THE READ (audit R4).
        # `read_refresh_cmd` is usually `ct 0.1`, which obeys sauto and may open
        # the fast shutter — so it is dose on whatever is in the beam, and one
        # more actuation, every single time. READING is nearly free (two GETs).
        # Conflating the two meant the only way to cut the dose was to read less
        # often, which also slowed the over-temperature interlock and turned the
        # live plot into a staircase. They are independent now: read as often as
        # you like, count as rarely as you can stand.
        refresh = self.cfg.get("read_refresh_cmd")
        if refresh and not self._collecting:
            gap = float(self.cfg.get("refresh_min_interval_s", 0.0) or 0.0)
            now = time.time()
            if now - getattr(self, "_last_refresh", 0.0) >= gap:
                self._last_refresh = now
                try:
                    self._cmd(str(refresh))
                    self._wait(timeout=30.0)   # let the count finish before reading (cf. MSD.execute_and_read_count)
                except Exception:
                    pass
        names = self._sis("get_all_counter_mnemonics") or []
        vals = self._sis("get_all_counters") or []
        return dict(zip(names, vals))

    def _do_collect(self, **params):
        p = {"exposure": 1.0, "frames": 1, **params}
        self._do_take_control()
        macro_file = self.cfg.get("macro_file")
        mode = str(self.cfg.get("collect_mode", "commands")).lower()
        if macro_file and mode == "qdo":
            # qdo mode: fill the .txt template, write it, qdo it.
            # NEEDS the filled file to sit on a path SPEC can open (shared mount).
            rendered = render_macro(Path(macro_file).read_text(), p)
            out = Path(self.cfg.get("macro_out_file")
                       or (Path(macro_file).parent / "_autopilot_run.mac"))
            out.write_text(rendered)
            self._cmd(self.cfg["qdo_cmd"].format(file=str(out)))
        elif macro_file:
            # commands mode (default): stream the rendered macro to SPEC line-by-line.
            # No file is written anywhere — works even if SPEC is a different host,
            # because SPEC does its own file I/O via the paths inside the macro.
            # NOTE: use a FLAT macro (inlined values, plain action commands) — SPEC
            # variable assignments / eval(sprintf) don't run reliably through the
            # interactive execute_command path. Wait for SPEC between lines so each
            # command finishes before the next (mirrors MSD.wait_until_SPECfinished).
            wait_s = float(self.cfg.get("cmd_wait_s", 600.0))
            for line in macro_command_lines(render_macro(Path(macro_file).read_text(), p)):
                self._cmd(line)
                if self._wait(timeout=wait_s) is False:
                    raise RuntimeError(f"SPEC still busy {wait_s:g}s after {line!r}: the macro "
                                       f"was stopped there (no more lines sent)")
        else:
            # named-command mode: newfile then the collect command
            if p.get("path"):
                self._cmd(self.cfg["newfile_cmd"].format(path=p["path"]))
            self._cmd(self.cfg["collect_cmd"].format(**p))
        if self._wait() is False:
            raise RuntimeError("SPEC still busy after the collection: not counted as done")

    def _do_is_busy(self) -> bool:
        return bool(self._sis("is_busy"))
