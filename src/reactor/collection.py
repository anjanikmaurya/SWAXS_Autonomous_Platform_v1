"""
src/reactor/collection.py — part of ReactorController (split out October 2026).

SPEC data collection: acquisition settings, Collect now, firing the background and sample shots.

The methods below were moved VERBATIM from controller.py; ReactorController
inherits CollectionMixin, so every call and every self.* attribute is unchanged.
Proven identical by tests/test_reactor_golden_run.py.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque

from .config import REAGENT_PUMPS, FLUSH_PUMP, PUMP_NAMES
from .hardware import PumpBank, TempController
from .recipe import Recipe, RecipeError, recipe_to_setpoints, validate
from ..beamline import make_beamline

#: Module logger. Its absence used to be a safety defect, not a cosmetic one:
#: the control-loop fault handler called `logger.exception(...)` BEFORE the
#: emergency stop, so the resulting NameError skipped the E-stop and killed the
#: supervisor thread with the pumps still commanded.
logger = logging.getLogger("swaxs_platform")

STATES = ["idle", "arming", "running", "flushing", "ready", "estop"]


def _noop(*a, **k):
    return None


def _spec_cfg_for(cfg: dict, backend: str) -> dict:
    """cfg with spec.backend forced to ``backend`` — so the pump Mock/Real choice
    also governs the beamline (one switch covers both)."""
    spec = dict(cfg.get("spec", {})); spec["backend"] = backend
    return {**cfg, "spec": spec}





_DIR_BAD = set(';\n\r"\'`$|&<>')


def _dir_ok(p: str) -> bool:
    """A save folder goes into SPEC commands (newfile …): no statement separators,
    quotes or shell characters (audit RA2)."""
    return not (set(str(p)) & _DIR_BAD)


class CollectionMixin:
    def spec_lock_reason(self) -> str:
        """Why the data-collection settings cannot be changed right now, or ''.

        These define what an acquisition IS — exposure, frame count, the tags
        that become filenames, the folder frames land in. Changing them while
        the loop is collecting does not just risk a bad value (Run20 lost a
        whole condition to an exposure_s of 0); even a VALID change makes the
        conditions before and after it incomparable, which is the one thing a
        campaign cannot tolerate, since the optimizer treats every point as a
        measurement of the same experiment.

        So they are frozen for the duration and the operator stops the run to
        change them. Caller must hold _lock.
        """
        if self.auto_run:
            return ("auto-run is ON — data-collection settings are frozen so "
                    "every condition in the campaign is collected identically. "
                    "Turn auto-run off to change them.")
        if self.state not in ("idle", "ready", "estop"):
            return (f"a run is in progress ({self.state}) — data-collection "
                    f"settings are frozen until it finishes.")
        return ""

    def set_spec_settings(self, d: dict) -> tuple[bool, str]:
        """Live SPEC data-collection settings from the app: exposure_s, frames,
        spec_lead_s, sample_tag, bkg_tag, data_dir. Blank/missing keys are left
        unchanged. Values apply to the NEXT acquisition (read when a collect fires).

        Returns (ok, message) like collect_now/set_backend. Refused outright
        while a run or campaign is in flight — see spec_lock_reason.
        """
        def _tag(v):
            # keep filename-safe tokens only (letters/digits/_-)
            return "".join(c for c in str(v).strip() if c.isalnum() or c in "_-")
        with self._lock:
            locked = self.spec_lock_reason()
            if locked:
                self._log(f"⚙ data-collection settings NOT changed — {locked}",
                          "warn")
                return False, locked
            # The tags are not free text (audit Q21): every downstream parser
            # (src/loop_naming.py) knows only fixed role names. A sample tag it
            # does not know leaves the frames unpaired; one that is really a
            # background name (e.g. "buffer") makes the sample read as a
            # background. Refuse the whole change before applying any of it.
            from src.loop_naming import SAMPLE_TAGS, BKG_TAGS
            bad = []
            st, bt = _tag(d.get("sample_tag", "")), _tag(d.get("bkg_tag", ""))
            if st and st.lower() not in SAMPLE_TAGS:
                bad.append(f"sample keyword '{st}' is not one of "
                           f"{', '.join(SAMPLE_TAGS)}")
            if bt and bt.lower() not in BKG_TAGS:
                bad.append(f"background keyword '{bt}' is not one of "
                           f"{', '.join(BKG_TAGS)}")
            if bad:
                msg = ("data-collection settings NOT changed: "
                       + "; ".join(bad)
                       + ". The averaging and subtraction apps recognise only "
                         "these names.")
                self._log(f"⚙ {msg}", "warn")
                return False, msg
            if str(d.get("exposure_s", "")).strip():
                # A non-positive exposure is silently catastrophic: the mock
                # detector multiplies its intensity map by exposure_s, so 0
                # yields a correctly-sized, entirely BLANK .raw — which reduces
                # to a structurally perfect .dat full of zeros, and only
                # surfaces four stages later as "no usable frames" in the
                # average app. On a real rig it is a zero-second count, i.e.
                # burnt beamtime. `frames` beside it has always been clamped
                # with max(1, ...); exposure_s was not, so a 0 typed into the
                # UI field was accepted verbatim and every later condition
                # collected nothing. Refuse it and keep the working value.
                try:
                    v = float(d["exposure_s"])
                    if v > 0:
                        self._spec_exposure = v
                    else:
                        self._log(f"⚠ exposure_s={v:g} refused — an exposure of "
                                  f"zero or less collects blank frames. Keeping "
                                  f"{self._spec_exposure:g}s.", "warn")
                except (TypeError, ValueError): pass
            if str(d.get("frames", "")).strip():
                try: self._spec_frames = max(1, int(float(d["frames"])))
                except (TypeError, ValueError): pass
            if str(d.get("spec_lead_s", "")).strip():
                import math                                          # noqa: PLC0415
                try:
                    v = float(d["spec_lead_s"])
                except (TypeError, ValueError):
                    v = float("nan")
                if not (math.isfinite(v) and v >= 0):
                    # nan / inf / negative: no shot would ever fire (audit RA6)
                    msg = (f"data-collection settings NOT changed: 'Trigger before end' must "
                           f"be a number ≥ 0 (got {d['spec_lead_s']!r})")
                    self._log(f"⚙ {msg}", "warn")
                    return False, msg
                self._spec_lead = v
            if st:
                self._spec_sample_tag = st.lower()
            if bt:
                self._spec_bkg_tag = bt.lower()
            if str(d.get("data_dir", "")).strip():
                if not _dir_ok(d["data_dir"]):
                    msg = ("data-collection settings NOT changed: the save folder may not "
                           "contain ; \" ' ` $ | & < > or a line break")
                    self._log(f"⚙ {msg}", "warn")
                    return False, msg
                self._spec_data_dir = str(d["data_dir"]).strip()
            msg = (f"exp {self._spec_exposure:g}s ×{self._spec_frames}, "
                   f"lead {self._spec_lead:g}s, tags {self._spec_sample_tag}/"
                   f"{self._spec_bkg_tag}, dir {self._spec_data_dir or '(unset)'}")
            self._log(f"⚙ data-collection: {msg}", "info")
            return True, msg

    def set_project_root(self, path: str) -> None:
        """Tell the controller (and the 2D simulator) where the hub project
        folder is. That folder's config.yml supplies poni_files / detector_shapes,
        so the simulated frames use the SAME geometry the reduction app will."""
        with self._lock:
            self._project_root = str(path or "").strip()
        try:
            self.beamline.set_project_root(self._project_root)
        except Exception:
            pass

    def set_data_dir(self, path: str) -> None:
        """Force the SPEC save folder (used when the hub switches project folder —
        overwrites whatever was there so data_dir follows the hub)."""
        with self._lock:
            p = str(path).strip()
            if p and not _dir_ok(p):
                self._log(f"⚠ save folder NOT changed: {p!r} contains a character SPEC would "
                          f"read as a command", "warn")
                return
            if p and p != self._spec_data_dir:
                self._spec_data_dir = p
                self._log(f"📁 SPEC data_dir → {p}", "info")

    def default_data_dir(self, path: str) -> None:
        """Set data_dir ONLY if it isn't already set (used to seed it from the hub
        project folder without clobbering a config value or the user's UI entry)."""
        with self._lock:
            if path and not self._spec_data_dir:
                self._spec_data_dir = str(path).strip()

    def collect_now(self, role: str = "sample") -> tuple[bool, str]:
        """Fire a one-off SPEC 2D acquisition on demand (dry-run/verify), OUTSIDE a
        run. Allowed only when idle/ready/estop and not already collecting, so it
        never interferes with the automated sample/background collects."""
        with self._lock:
            if self.state not in ("idle", "ready", "estop"):
                return False, f"can't manually collect while {self.state} — the run manages collection"
            if not self._spec_enabled:
                return False, "data collection is disabled (spec.enabled = false)"
            if self.beamline.is_collecting():
                return False, "a collection is already in progress"
            role = "background" if str(role).lower().startswith("b") else "sample"
            rid = "manual_" + time.strftime("%Y%m%d_%H%M%S")
        self._dispatch_shot(rid, role)
        self._log(f"📷 manual collect requested ({role}) — {rid}", "info")
        return True, rid

    def _dispatch_shot(self, recipe_id: str, role: str) -> None:
        """Start one X-ray shot in its own thread and COUNT it from this moment
        (audit RC1/RX3): a run or flush never ends, and reagents never start,
        while a shot is in flight. The count is raised here, at dispatch, not
        when the thread gets round to collecting, so there is no gap."""
        with self._shots_lock:
            self._shots += 1
        threading.Thread(target=self._run_shot,
                         args=(recipe_id, role, self.backend, self.beamline),
                         daemon=True).start()

    def _run_shot(self, recipe_id: str, role: str, backend_at_dispatch: str, bl) -> None:
        try:
            # RX5: the instrument was switched between dispatch and now: the old
            # driver is closed and must not be used (it would reconnect)
            if bl is not self.beamline:
                self._log(f"📷 {role} shot for {recipe_id} CANCELLED — the X-ray instrument "
                          f"changed before it ran", "warn")
                return
            self._fire_spec_collection(recipe_id, role, backend_at_dispatch, bl)
        finally:
            with self._shots_lock:
                self._shots = max(0, self._shots - 1)

    def shots_in_flight(self) -> int:
        return int(getattr(self, "_shots", 0))

    def _shot_hold_limit(self) -> float:
        """How long a phase may be held for a shot still running before we give up
        and say so: the instrument's own timeout plus a margin."""
        if getattr(self, "measure", "beamline") == "saxspoint":
            sp = getattr(self.beamline, "sp", {}) or {}
            tr = getattr(getattr(self.beamline, "transfer", None), "cfg", {}) or {}
            return (float(sp.get("expected_measure_s", 300)) + float(sp.get("measure_margin_s", 120))
                    + float(tr.get("arrive_timeout_s", 0) or 0) + float(tr.get("settle_s", 0) or 0) + 30.0)
        return self._spec_exposure * self._spec_frames + 120.0

    def _hold_for_shot(self, now: float, phase: str) -> bool:
        """True = keep the current phase (the flow as it is) because a shot is
        still being taken; False = go on (no shot, or it overran its limit)."""
        if not self.shots_in_flight():
            self._hold_since = 0.0
            return False
        if not self._hold_since:
            self._hold_since = now
            self._log(f"⏳ {phase} end held: the X-ray shot is still being taken; the "
                      f"current flow continues until it finishes", "info")
            return True
        limit = self._shot_hold_limit()
        if now - self._hold_since <= limit:
            return True
        if not self._shot_overran:
            self._shot_overran = True
            self._log(f"⚠ the X-ray shot overran the {phase} by more than {limit:.0f}s — "
                      f"going on; this condition's data may be wrong", "error")
            self._event("reactor.safety", {"check": "X-ray shot overran the " + phase,
                                           "recipe_id": self.current.recipe_id if self.current else "",
                                           "detail": f"held {now - self._hold_since:.0f}s",
                                           "state": self.state})
        return False

    def _fire_spec_collection(self, recipe_id: str, role: str,
                              backend_at_dispatch: str | None = None,
                              bl=None) -> None:
        """Trigger a SPEC 2D acquisition. ``role`` is 'sample' (during the run) or
        'background' (during the flush). The filename is
        ``{recipe_id}_{tag}`` so averaging separates the two and background
        subtraction pairs them by the shared recipe_id. Runs in its own thread —
        blocking SPEC I/O must not stall the control loop.

        ``backend_at_dispatch`` and ``bl`` are captured by the DISPATCHER at
        Thread-construction time and passed in, so the guard below can detect a
        backend switch that happened between dispatch and this thread running.
        (They used to be read here, inside the thread, and compared to themselves
        one line later — the check could never fire, so a mock-initiated collect
        could execute on real hardware, or vice versa.)"""
        t_start = time.time()
        if backend_at_dispatch is None:
            backend_at_dispatch = self.backend
        if bl is None:
            bl = self.beamline
        try:
            if backend_at_dispatch != self.backend:
                self._log(f"📷 2D {role} collect CANCELLED — backend changed from "
                          f"{backend_at_dispatch} to {self.backend} before it ran", "warn")
                return
            tag = self._spec_sample_tag if role == "sample" else self._spec_bkg_tag
            prefix = f"{recipe_id}_{tag}"
            path = (f"{self._spec_data_dir.rstrip('/')}/{prefix}"
                    if self._spec_data_dir else prefix)
            total_s = self._spec_exposure * self._spec_frames
            is_sp = getattr(self, "measure", "beamline") == "saxspoint"
            if is_sp:
                self._log(f"📷 SAXSpoint {role.upper()} trigger — postfix {prefix} "
                          f"(exposure and frames are the operator's Automatic Experiment) "
                          f"[{self.backend.upper()}]", "ok")
            else:
                self._log(f"📷 2D {role.upper()} collect START — {self._spec_frames} frame(s) "
                          f"× {self._spec_exposure:g}s = {total_s:g}s total "
                          f"[{self.backend.upper()}]", "ok")
                self._log(f"   → {path}_*.raw", "info")
            self._last_collect = {"role": role, "recipe_id": recipe_id, "path": path,
                                  "t": time.time()}
            bl.collect(recipe_id=recipe_id, role=role, path=path,
                       sample=prefix, main_folder=self._spec_data_dir,
                       temperature=self.temp.target,
                       exposure=self._spec_exposure, frames=self._spec_frames)
            # Report what ACTUALLY landed on disk. In mock mode without the
            # simulator, collect() is a no-op — saying "DONE" there is a lie that
            # sends you hunting for files that were never written.
            sim = getattr(bl, "simulator", None)
            recs = getattr(bl, "collections", None) or []
            sim_err = recs[-1].get("simulator_error") if recs else None
            if is_sp:
                files = list(getattr(bl, "last_files", []) or [])
                with self._lock:
                    # only a shot that STARTED after the fault proves it is fixed (RC6)
                    if not self._sp_fault or t_start > getattr(self, "_sp_fault_at", 0.0):
                        self._sp_ping_at, self._sp_fault = time.time(), ""
                self._log(f"📷 SAXSpoint {role.upper()} DONE — finished, "
                          + (f"{len(files)} file(s) copied: {', '.join(f.rsplit('/', 1)[-1].rsplit(chr(92), 1)[-1] for f in files)}"
                             if files else "no copy configured")
                          + f" ({time.time() - t_start:.0f}s)", "ok")
            elif backend_at_dispatch != "real" and sim is None:
                self._log(f"📷 2D {role} collect — NO FILES WRITTEN. The simulated "
                          f"beamline only records the request; set "
                          f"spec.simulator.enabled: true in reactor/config.yml to "
                          f"generate synthetic 2D data.", "warn")
            elif sim_err:
                self._log(f"📷 2D {role} collect — NO FILES WRITTEN: {sim_err}",
                          "error")
            elif sim is not None and getattr(sim, "last", None):
                last = sim.last
                self._log(f"📷 2D {role.upper()} collect DONE — {last['n_frames']} "
                          f"frame(s) written to {last['detector_dir']} "
                          f"({time.time() - t_start:.0f}s)", "ok")
            else:
                self._log(f"📷 2D {role.upper()} collect DONE — {recipe_id} "
                          f"({time.time() - t_start:.0f}s)", "ok")
            self._event("reactor.spec_collect",
                        {"recipe_id": recipe_id, "role": role, "path": path})
        except Exception as exc:
            self._log(f"⚠ 2D {role} collect FAILED for {recipe_id}: {exc}", "error")
            if getattr(self, "measure", "beamline") == "saxspoint":
                # The experiment has ended (failed / canceled), the link broke, or
                # the data did not arrive. Every later trigger would fail too, so
                # pause the loop: no further condition starts (no reagents
                # wasted) until the operator restarts SAXSdrive and pings.
                with self._lock:
                    self._sp_fault = f"the last measurement failed ({str(exc)[:160]})"
                    self._sp_fault_at = time.time()
                    self._sp_ping_at = 0.0
                    was = self.auto_run
                    if was:
                        self.auto_run = False
                self._log("   ⏸ autonomous mode paused: the SAXSpoint must be checked "
                          "(Instruments: the operator restarts the Automatic Experiment, "
                          "then Ping). Nothing else starts until then.", "error")
                self._event("reactor.safety", {"check": "SAXSpoint measurement failed",
                                               "recipe_id": recipe_id,
                                               "detail": str(exc)[:300], "state": self.state})
                if was:
                    try:
                        self._auto_run_changed(False)
                    except Exception:
                        pass
            else:
                self._log(f"   check: SPEC/bServer reachable, save folder writable "
                          f"({self._spec_data_dir or 'UNSET'}), detector armed", "error")

    def _check_mock_dir_writable(self) -> bool:
        """In mock mode the simulator writes with plain file I/O, so the save
        folder must exist locally. The shipped config points data_dir at the
        BEAMLINE path (/msd_data/...), which is unwritable on a laptop — catch
        that here instead of at the first frame."""
        from pathlib import Path                                  # noqa: PLC0415
        d = Path(self._spec_data_dir)
        try:
            d.mkdir(parents=True, exist_ok=True)
            probe = d / ".swaxs_write_test"
            probe.write_text("")
            probe.unlink()
            return True
        except Exception as exc:
            self._log(f"   ⛔ save folder is NOT writable: {d} ({exc.__class__.__name__}) "
                      f"— synthetic data cannot be saved. Point the Save folder at a "
                      f"local directory, or set spec.mock_data_dir in "
                      f"reactor/config.yml.", "error")
            return False
