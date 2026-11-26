"""
src/reactor/hardware.py — pump + temperature hardware interface.

Two backends, selected by ``backend=`` on PumpBank:
  • "mock" (default) — in-memory state; flows converge toward setpoints so the
    dashboard and the run/flush logic behave realistically with no hardware.
  • "real"           — drives the Dolomite Mitos P-pump via the vendored
    ``Py_P_Pump`` SDK.  The exact SDK call sites are marked  ⟵ REAL DRIVER.

The single real call point is ``PumpBank.set_pump_flow(pump, rate_uL_min)``.

Temperature is *read-only* here (gate-only): this app does NOT command a heater.
``TempController`` exposes a target (the recipe's T_reac, used only to decide
when the reactor is "at temperature") and a current reading.  In mock mode the
reading ramps toward the target; the real reading comes from an external
controller via the marked hook.
"""

from __future__ import annotations

import threading
import time


# ── Pumps ─────────────────────────────────────────────────────────────────────

def _fit_flow_power(table) -> float | None:
    """Fit the paws-style power-law flow calibration: measured ≈ setpoint**a.
    ``table`` = [[setpt, measured], …] in µL/min. Returns the exponent a, or None
    if there aren't ≥2 usable points. Uses scipy (paws-identical least squares) if
    available, else a numpy log-log closed form."""
    pts = []
    for row in (table or []):
        try:
            s, m = float(row[0]), float(row[1])
        except (TypeError, ValueError, IndexError):
            continue
        if s > 0 and m > 0:
            pts.append((s, m))
    if len(pts) < 2:
        return None
    import numpy as np                                    # noqa: PLC0415
    s = np.array([p[0] for p in pts]); m = np.array([p[1] for p in pts])
    try:
        from scipy.optimize import minimize               # noqa: PLC0415
        res = minimize(lambda a: float(np.sum((s ** a[0] - m) ** 2)), [1.0])
        return float(res.x[0])
    except Exception:
        ls, lm = np.log(s), np.log(m)                     # log-log fallback: a = Σlns·lnm / Σlns²
        denom = float(np.sum(ls * ls))
        return float(np.sum(ls * lm) / denom) if denom > 0 else None


#: A pump commanded to flow but delivering at or below this fraction of its
#: setpoint is not "within tolerance", it is not pumping. See _flow_ok.
_DEAD_FLOW_FRACTION = 0.1


def _flow_ok(actual: float, target: float, sensitivity: float, tol: float) -> bool:
    """True if the true flow is close enough to the true setpoint (paws logic):
    within ``tol`` (fractional) when the setpoint is above ``sensitivity``, else
    within ``sensitivity`` absolute.

    With one addition (audit R14). The absolute band below ``sensitivity`` had
    a hole: with the shipped ``flow_sensitivity: 1.0`` a pump commanded to
    0.04 µL/min and delivering EXACTLY ZERO was inside ±1.0 µL/min, so it
    reported healthy. The bounds allow setpoints that small (x_each down to 0
    × F_tot 40), the config ships every ``sensor_min`` at 0 so the intake
    rejection cannot fire either, and the result was a wrong mixture that
    passed both guards and was recorded as if it had been delivered.

    A commanded pump delivering essentially nothing is a fault at any setpoint
    — that judgement needs no knowledge of the installed sensor's real floor,
    which is why it can be made today."""
    if target <= 0:
        return True
    if actual <= target * _DEAD_FLOW_FRACTION:
        return False          # commanded to flow, delivering ~nothing
    if target > sensitivity:
        return abs(actual - target) / target <= tol
    return abs(actual - target) <= sensitivity


class _CalibratedPump:
    """Shared flow-calibration + flow-OK + delivered-volume logic for both pumps.

    Calibration (per pump): a power-law table wins (paws: true = raw**a,
    setpt = rate**(1/a)); otherwise a linear ``calibration_factor`` cf
    (true = raw·cf, setpt = rate/cf). cf=1 / no table = identity."""

    def _init_cal(self, calibration_factor=1.0, flowrate_table=None,
                  flow_sensitivity=1.0, flow_tol=0.2, bad_flow_tol=3,
                  volume_limit=None, flow_settle_s=10.0, bad_flow_s=None):
        self.calibration_factor = float(calibration_factor) if calibration_factor else 1.0
        self.flowrate_table = flowrate_table
        self.flow_power = _fit_flow_power(flowrate_table)   # None → use linear cf
        self.flow_sensitivity = float(flow_sensitivity)
        self.flow_tol = float(flow_tol)
        self.bad_flow_tol = int(bad_flow_tol)
        #: How long flow must stay out of band before the pump is flagged.
        #:
        #: This used to be the TICK COUNT above, and a tick is a different
        #: length per backend (audit R15): MockPump ticks from the control loop
        #: at ~5 Hz, RealPump only evaluates health on a successful status poll
        #: every 3 s. Three ticks therefore meant 0.8 s in rehearsal and 12 s on
        #: the rig — a fifteenfold difference in how fast a flow fault is
        #: caught, in a platform that is otherwise deliberate about a mock
        #: rehearsal being timed exactly like the run it stands in for.
        #:
        #: Measuring seconds makes both backends agree. bad_flow_tol is kept as
        #: the fallback (× the real-pump 3 s poll) so an existing config that
        #: only sets the tick count keeps its rig-side behaviour.
        self.bad_flow_s = float(bad_flow_s if bad_flow_s is not None
                                else self.bad_flow_tol * 3.0)
        self._bad_flow_for = 0.0      # seconds spent continuously out of band
        #: grace period after a setpoint change before flow health is judged
        self.flow_settle_s = float(flow_settle_s)
        self._settle_left = 0.0
        self.volume_limit = None if volume_limit in (None, "", 0) else float(volume_limit)
        # health/volume state
        self.flow_ok = True
        self.flow_bad_count = 0
        self.flow_fault = False       # sustained bad flow (beyond bad_flow_tol)
        self.v_delivered = 0.0        # µL delivered since last reset (true flow)
        self.volume_exceeded = False

    def _arm_settle(self, new_target: float) -> None:
        """Restart the settle window whenever the commanded flow changes."""
        if abs(float(new_target) - getattr(self, "target", 0.0)) > 1e-9:
            self._settle_left = self.flow_settle_s

    def _to_setpt(self, rate: float) -> float:
        """Desired TRUE rate → instrument setpoint the pump/sensor understands."""
        if rate == 0:
            return 0.0
        if self.flow_power:
            return (abs(rate) ** (1.0 / self.flow_power)) * (1 if rate > 0 else -1)
        return rate / self.calibration_factor

    def _to_true(self, raw: float) -> float:
        """Raw (water/instrument) reading → true fluid flow."""
        if raw == 0:
            return 0.0
        if self.flow_power:
            return (abs(raw) ** self.flow_power) * (1 if raw > 0 else -1)
        return raw * self.calibration_factor

    def _update_health(self, dt: float) -> None:
        if self.target > 0 and not self.idle:
            # Settle window: a pump cannot reach a new setpoint instantly, so for
            # `flow_settle_s` after a setpoint CHANGE the flow is not judged. Without
            # this every run logs a flow-fault during the initial ramp — false alarms
            # that teach the operator to ignore a genuinely important warning.
            if self._settle_left > 0.0:
                self._settle_left = max(0.0, self._settle_left - dt)
                self.flow_ok, self.flow_bad_count, self.flow_fault = True, 0, False
                self._bad_flow_for = 0.0
            else:
                ok = _flow_ok(self.actual, self.target, self.flow_sensitivity, self.flow_tol)
                self.flow_ok = ok
                self.flow_bad_count = 0 if ok else self.flow_bad_count + 1
                # Accumulate SECONDS out of band, not ticks — so the fault
                # fires after the same wall-clock delay on both backends (R15).
                self._bad_flow_for = 0.0 if ok else self._bad_flow_for + max(0.0, dt)
                self.flow_fault = self._bad_flow_for >= self.bad_flow_s
        else:
            self.flow_ok, self.flow_bad_count, self.flow_fault = True, 0, False
            self._bad_flow_for = 0.0
        self.v_delivered += max(0.0, self.actual) * (dt / 60.0)   # µL (rate µL/min × min)
        if self.volume_limit and self.v_delivered > self.volume_limit:
            self.volume_exceeded = True

    def reset_volume(self) -> None:
        self.v_delivered = 0.0
        self.volume_exceeded = False


class MockPump(_CalibratedPump):
    """In-memory pump: `actual` chases `target` so flows look real."""

    def __init__(self, name: str, max_flow: float, sensor_min: float = 0.0,
                 max_pressure: float = 10000.0, calibration_factor: float = 1.0,
                 flowrate_table=None, flow_sensitivity: float = 1.0,
                 flow_tol: float = 0.2, bad_flow_tol: int = 3, volume_limit=None,
                 flow_settle_s: float = 10.0, bad_flow_s=None):
        self.name = name
        self.max_flow = float(max_flow)
        self.sensor_min = float(sensor_min)
        self.max_pressure = float(max_pressure)
        self.target = 0.0        # commanded µL/min (TRUE)
        self.actual = 0.0        # observed µL/min (mock, TRUE)
        self.pressure = 0.0      # chamber pressure (mbar, mock)
        self.idle = True
        self.state_code = 0      # 0 IDLE / 1 CONTROLLING / 3 ERROR (mock: never faults)
        self.error_code = 0
        self.fault = False
        self.stale = False
        self._init_cal(calibration_factor, flowrate_table, flow_sensitivity,
                       flow_tol, bad_flow_tol, volume_limit, flow_settle_s,
                       bad_flow_s)

    def set_flow(self, rate: float) -> None:
        self._arm_settle(rate)          # ramp grace before flow health is judged
        self.target = float(rate)
        self.idle = (rate == 0.0)

    def tick(self, dt: float) -> None:
        # first-order approach to the setpoint (~2 s time constant)
        self.actual += (self.target - self.actual) * min(1.0, dt / 2.0)
        if abs(self.actual - self.target) < 1e-3:
            self.actual = self.target
        # mock chamber pressure: rises with flow demand, well under the ceiling
        frac = (self.actual / self.max_flow) if self.max_flow else 0.0
        self.pressure = round(0.6 * self.max_pressure * max(0.0, min(1.0, frac)), 1)
        self._update_health(dt)

    def close(self) -> None:
        pass

    def tare_pressure(self) -> None:
        pass

    def tare_flow(self) -> None:
        pass


class RealPump(_CalibratedPump):
    """Adapter around the vendored Py_P_Pump SDK (one serial connection)."""

    def __init__(self, name: str, address: str, pump_id: int,
                 max_flow: float, sensor_min: float = 0.0,
                 max_pressure: float = 10000.0, calibration_factor: float = 1.0,
                 flowrate_table=None, flow_sensitivity: float = 1.0,
                 flow_tol: float = 0.2, bad_flow_tol: int = 3, volume_limit=None,
                 flow_settle_s: float = 10.0, bad_flow_s=None):
        self.name = name
        self.max_flow = float(max_flow)
        self.sensor_min = float(sensor_min)
        self.max_pressure = float(max_pressure)
        # Flow calibration (bypasses the FCC): power-law table if given, else linear
        # calibration_factor. The pump/sensor are water-calibrated; we command the
        # instrument setpoint (_to_setpt) and report true fluid flow (_to_true), so
        # the app's target/actual are TRUE fluid µL/min.
        self._init_cal(calibration_factor, flowrate_table, flow_sensitivity,
                       flow_tol, bad_flow_tol, volume_limit, flow_settle_s,
                       bad_flow_s)
        self.target = 0.0
        self.actual = 0.0
        self.pressure = 0.0
        self.idle = True
        self.state_code = 0      # 0 IDLE / 1 CONTROLLING / 2 TARE / 3 ERROR / 4 LEAK
        self.error_code = 0
        self.fault = False       # True when the pump reports ERROR state (3)
        self.stale = False       # True when status polls keep failing (lost pump)
        self._poll_accum = 0.0   # seconds since last status poll (keepalive)
        self._poll_fails = 0     # consecutive failed status polls
        # after this many consecutive failed polls (~POLL_FAIL_LIMIT×3 s) the
        # pump is treated as lost/hung and marked faulted so the controller's
        # safety check E-stops instead of trusting stale, healthy-looking values.
        self.POLL_FAIL_LIMIT = 3
        # ⟵ REAL DRIVER: open the serial connection to the Mitos P-pump.
        # The driver opens at 57600 8N1 and enters REMOTE control (A1) so the
        # pump accepts flow commands. Status is polled in tick() — that both
        # updates the readings and keeps the pump from dropping out of control
        # (it exits control after ~30 s without a command).
        from .drivers import Py_P_Pump            # noqa: PLC0415
        try:
            self._pump = Py_P_Pump.P_pump(address, name=name, pump_id=pump_id,
                                          verbose=False, enter_remote=False)
        except Exception as exc:
            raise RuntimeError(
                f"pump '{name}': could not open {address!r} ({exc}). "
                f"Is the Dolomite GUI open, or is another program using {address}?"
            ) from exc
        # A pump not in REMOTE control silently IGNORES flow commands, so the
        # controller would command flow the pump never delivers. Require it, and
        # release the port if we can't get it (rather than run blind).
        try:
            got_remote = self._pump.enter_remote()
        except Exception as exc:
            self.close()
            raise RuntimeError(
                f"pump '{name}': error entering REMOTE control on {address!r} ({exc})"
            ) from exc
        if not got_remote:
            self.close()
            raise RuntimeError(
                f"pump '{name}': did not obtain REMOTE control on {address!r} — the "
                f"pump would ignore flow commands. Check it isn't in local/manual "
                f"mode or held by the Dolomite GUI."
            )

    def close(self) -> None:
        try:
            self._pump.close()
        except Exception:
            pass

    def tare_pressure(self) -> None:
        # ⟵ REAL DRIVER: pump pressure tare ('R0'). Air must be disconnected.
        self._pump.tare()

    def tare_flow(self) -> None:
        # ⟵ REAL DRIVER: flow-sensor tare ('R1'). Ensure no flow.
        self._pump.tare_flow()

    def set_flow(self, rate: float) -> None:
        self._arm_settle(rate)          # ramp grace before flow health is judged
        self.target = float(rate)                       # TRUE fluid setpoint (µL/min)
        self.idle = (rate == 0.0)
        # ⟵ REAL DRIVER: set the flow-rate setpoint in µL/min (driver converts
        # to pl/s and sends 'F<pl_s>'). A 0 setpoint sends flow = 0.
        # Command the pump in its instrument units (water / power-law setpoint).
        self._pump.set_flow(self._to_setpt(float(rate)), unit="ul/m")

    def idle_now(self) -> None:
        self.target = 0.0
        self.idle = True
        # ⟵ REAL DRIVER: idle / vent the chamber ('P0').
        self._pump.set_idle()

    def confirm_idle(self) -> bool:
        """Verify the pump actually accepted the idle command — i.e. it is still
        under REMOTE control (mode==1) and not in an ERROR state.

        A 'P0' written to a pump that has silently dropped to manual/local mode
        (e.g. after a >30 s comms gap) is ignored but raises NOTHING, so idle_now()
        reports success while the pump keeps delivering. This is the readback that
        turns that false-success into a surfaced failure. Called on the E-stop path
        AFTER every pump has already been commanded to idle, so its bounded status
        read never delays the actual stop. Returns True only when control is
        confirmed; refreshes the cached fault flag either way."""
        try:
            st = self._pump.read_status()
        except Exception:
            self.fault = True
            self.stale = True
            return False
        mode = st.get("mode")
        self.state_code = st.get("state_code", self.state_code)
        self.fault = (st.get("state_code") == 3) or (mode == 0)
        return (mode == 1) and (st.get("state_code") != 3)

    def tick(self, dt: float) -> None:
        # ⟵ REAL DRIVER: poll status ~every 3 s. This updates the live flow +
        # chamber pressure AND keeps the pump in control mode (any command,
        # including the status query 's', resets the pump's 30 s timeout).
        self._poll_accum += dt
        if self._poll_accum >= 3.0:
            self._poll_accum = 0.0
            try:
                st = self._pump.read_status()
                # raw reading is in instrument (water) units → convert to true flow
                self.actual = self._to_true(st["flow_rate_ulmin"])
                self.pressure = st["chamber_pressure"]
                self.state_code = st["state_code"]
                self.error_code = st["error_code"]
                # 3 = ERROR; mode 0 = manual/local. A pump silently in manual has
                # dropped out of our control (it ignores flow/idle commands), so
                # it is a fault even though its state_code isn't ERROR.
                self.fault = (st["state_code"] == 3) or (st.get("mode") == 0)
                self._poll_fails = 0
                self.stale = False
                self._update_health(self._poll_accum if self._poll_accum else 3.0)
            except Exception:
                # A lost/hung pump must NOT keep its last healthy readings: after
                # a few consecutive failures, flag it faulted+stale so the
                # controller trips a safety E-stop instead of trusting stale data.
                self._poll_fails += 1
                if self._poll_fails >= self.POLL_FAIL_LIMIT:
                    self.stale = True
                    self.fault = True


class PumpBank:
    """The five named pumps + the marked hardware call points."""

    def __init__(self, cfg: dict, backend: str = "mock"):
        from .config import PUMP_NAMES, REAGENT_PUMPS, FLUSH_PUMP
        # Normalise so this layer can never disagree with the beamline layer
        # about what "real" means (see reactor/app.py).
        backend = str(backend).strip().lower()
        if backend not in ("mock", "real"):
            raise ValueError(f"backend must be 'mock' or 'real', got {backend!r}")
        self.backend = backend
        self.pumps: dict[str, object] = {}
        pumps_cfg = cfg.get("pumps", {})
        safety = cfg.get("safety", {})
        pmax_global = float(safety.get("max_pressure", 10000.0))
        # global flow-health thresholds (paws-style), overridable per pump
        fsens = float(safety.get("flow_sensitivity", 1.0))   # µL/min low-flow floor
        ftol = float(safety.get("flow_tol", 0.2))            # fractional flow-OK band
        bft = int(safety.get("bad_flow_tol", 3))             # legacy tick count (× the 3 s real poll)
        bfs = safety.get("bad_flow_s")                       # preferred: SECONDS out of band (R15)
        bfs = float(bfs) if bfs not in (None, "") else None
        fset = float(safety.get("flow_settle_s", 10.0))      # ramp grace after a setpoint change
        # Only build the pumps that are actually used: the reagents plus the SELECTED
        # flush pump. The dedicated ode_flush is skipped entirely when a reagent pump
        # (e.g. ode_dilution) is used for flushing — so a disconnected/no-air ode_flush
        # is never opened, polled, or able to trip the E-stop. A pump can also be
        # explicitly turned off with `enabled: false` in config.
        flush_pump = str(cfg.get("flush", {}).get("pump", FLUSH_PUMP))
        active = set(REAGENT_PUMPS) | {flush_pump}
        used_addrs: dict[str, str] = {}   # resolved device path -> pump name
        for name in PUMP_NAMES:
            pc = pumps_cfg.get(name, {})
            if pc.get("enabled", True) is False or name not in active:
                continue                     # skip unused / disabled pump (e.g. ode_flush)
            mx = float(pc.get("max_flow", 1000.0))
            mn = float(pc.get("sensor_min", 0.0))
            pp = float(pc.get("max_pressure", pmax_global))
            cf = float(pc.get("calibration_factor", 1.0) or 1.0)   # water→fluid flow correction
            tbl = pc.get("flowrate_table")                        # power-law calibration table
            vlim = pc.get("volume_limit")                         # per-pump delivered-volume cap
            cal = dict(calibration_factor=cf, flowrate_table=tbl, flow_sensitivity=fsens,
                       flow_tol=ftol, bad_flow_tol=bft, volume_limit=vlim,
                       flow_settle_s=fset, bad_flow_s=bfs)
            if backend == "real":
                # A zero minimum DISARMS the documented low-flow rejection
                # (audit R14). recipe_to_setpoints refuses a nonzero setpoint
                # below sensor_min — with 0 that branch is unreachable, so a
                # recipe can command a flow the installed LG16 cannot meter,
                # the pump delivers nothing, and the mixture is wrong. Refuse
                # to open real ports rather than run with the guard switched
                # off; the number has to come from the installed sensor and
                # cannot be guessed here.
                if mn <= 0:
                    for q in self.pumps.values():
                        try:
                            q.close()
                        except Exception:
                            pass
                    raise RuntimeError(
                        f"pump '{name}': sensor_min is {mn:g} in reactor/config.yml. "
                        f"A zero minimum silently disables the low-flow rejection — "
                        f"a recipe could command a rate the {pc.get('sensor', 'flow')} "
                        f"sensor cannot measure and the pump would deliver nothing, "
                        f"with no warning anywhere. Set every pump's sensor_min to its "
                        f"installed sensor's real floor before running on hardware.")
                try:
                    addr = pc.get("address", "")
                    serial = str(pc.get("serial", "") or "")
                    if serial:   # match by serial (portable across PCs)
                        from .drivers import Py_P_Pump
                        # may raise if the serial matches more than one port
                        found = Py_P_Pump.find_port_by_serial(serial)
                        if not found:
                            # Do NOT fall back to a stale COM number — on another
                            # PC that port likely belongs to a *different* pump,
                            # which would drive reagents through the wrong line.
                            raise RuntimeError(
                                f"pump '{name}': configured serial {serial!r} not "
                                f"found on any COM port. Refusing to start on a "
                                f"possibly-wrong port — check the pump is connected "
                                f"and the Dolomite GUI is closed, or re-map serials "
                                f"with tools/map_pumps.py.")
                        addr = found
                    if addr in used_addrs:
                        raise RuntimeError(
                            f"pump '{name}' resolved to {addr!r}, already used by "
                            f"pump '{used_addrs[addr]}'. Two pumps cannot share a "
                            f"port — check the serial/address config.")
                    self.pumps[name] = RealPump(name, addr,
                                                int(pc.get("pump_id", 0)), mx, mn, pp, **cal)
                    used_addrs[addr] = name
                except Exception:
                    # release any ports already opened before reporting
                    for p in self.pumps.values():
                        p.close()
                    raise
            else:
                self.pumps[name] = MockPump(name, mx, mn, pp, **cal)

    # ── the single real call point ──────────────────────────────────────────
    def set_pump_flow(self, pump: str, rate: float) -> None:
        """Command one pump to ``rate`` µL/min.  ⟵ swap mock↔real here."""
        if pump not in self.pumps:
            raise KeyError(f"unknown pump: {pump}")
        self.pumps[pump].set_flow(rate)

    def tare(self, name: str, kind: str = "pressure") -> None:
        """Tare one pump. kind='pressure' sends the pump pressure tare (R0).
        (A separate flow-sensor tare command is not yet confirmed.)"""
        p = self.pumps.get(name)
        if p is None:
            raise KeyError(f"unknown pump: {name}")
        if kind == "pressure":
            p.tare_pressure()
        elif kind == "flow":
            p.tare_flow()
        elif kind == "both":
            p.tare_pressure()
            p.tare_flow()
        else:
            raise ValueError(f"unknown tare kind '{kind}'")

    def set_all(self, setpoints: dict) -> list[str]:
        """Command every pump. Guarded per-pump like idle_all/zero_pumps: an
        unguarded raise here used to propagate out of the control loop and kill
        the supervising thread while the pumps already commanded kept flowing.
        Returns the names of any pumps that did NOT accept their setpoint."""
        failed: list[str] = []
        for name in self.pumps:
            try:
                self.set_pump_flow(name, float(setpoints.get(name, 0.0)))
            except Exception:
                failed.append(name)
        return failed

    def idle_all(self) -> list[str]:
        """Idle / vent every pump. Each pump is guarded independently so one
        failed serial port can NEVER prevent the others from being idled — this
        is on the emergency-stop path. Returns the names of any pumps that could
        not be idled OR could not be confirmed idle (so the caller can surface the
        failure loudly).

        Two passes on purpose: pass 1 fires the stop command at EVERY pump first,
        so no pump waits behind another's confirmation readback; pass 2 then reads
        back each real pump and flags any that did not confirm REMOTE control — a
        'P0' to a pump silently in manual mode is ignored but raises nothing, so
        without the readback a still-delivering pump reads as 'idled'."""
        failed: list[str] = []
        reals: list = []
        # Pass 1 — fire the stop at everything, fast.
        for name, p in self.pumps.items():
            try:
                if isinstance(p, RealPump):
                    p.idle_now()
                    reals.append((name, p))
                else:
                    p.set_flow(0.0)
            except Exception:
                failed.append(name)
        # Pass 2 — confirm each real pump actually accepted it (bounded read).
        for name, p in reals:
            try:
                if not p.confirm_idle():
                    failed.append(name)
            except Exception:
                failed.append(name)
        return failed

    def zero_pumps(self, names) -> list[str]:
        """Set the named pumps to 0 µL/min, guarding each independently so one
        failed write can't leave the others still flowing. Returns failed names."""
        failed: list[str] = []
        for name in names:
            try:
                self.set_pump_flow(name, 0.0)
            except Exception:
                failed.append(name)
        return failed

    def tick(self, dt: float) -> None:
        for p in self.pumps.values():
            p.tick(dt)

    def reset_volumes(self) -> None:
        """Zero each pump's delivered-volume counter (call at the start of a run)."""
        for p in self.pumps.values():
            if hasattr(p, "reset_volume"):
                p.reset_volume()

    def flow_faults(self) -> list[str]:
        """Names of pumps with sustained bad flow (true rate far from setpoint)."""
        return [n for n, p in self.pumps.items() if getattr(p, "flow_fault", False)]

    def volume_exceeded(self) -> list[str]:
        """Names of pumps that have passed their delivered-volume limit."""
        return [n for n, p in self.pumps.items() if getattr(p, "volume_exceeded", False)]

    def state(self) -> dict:
        return {name: {"target": round(p.target, 3), "actual": round(p.actual, 3),
                       "max_flow": p.max_flow, "sensor_min": p.sensor_min,
                       "pressure": round(getattr(p, "pressure", 0.0), 1),
                       "max_pressure": getattr(p, "max_pressure", 0.0),
                       "idle": p.idle,
                       "fault": bool(getattr(p, "fault", False)),
                       "stale": bool(getattr(p, "stale", False)),
                       "flow_ok": bool(getattr(p, "flow_ok", True)),
                       "v_delivered": round(getattr(p, "v_delivered", 0.0), 2),
                       "state_code": int(getattr(p, "state_code", 0))}
                for name, p in self.pumps.items()}


# ── Temperature (read-only / gate-only) ───────────────────────────────────────

class TempController:
    """Reactor-temperature *reader* with a target setpoint used only to gate the
    run.  This app does not drive a heater."""

    def __init__(self, cfg: dict, backend: str = "mock", beamline=None, log=None, heater=None,
                 command: bool = True):
        t = cfg.get("temperature", {})
        self.backend = backend
        self.beamline = beamline          # if set, temperature is commanded/read via it
        #: A SEPARATE heater controller (src/reactor/heater.py). When set, the
        #: temperature is commanded and read through it instead of the beamline;
        #: the beamline still supplies bstop / i0 (Nov 2026).
        self.heater = heater
        #: False with heater "none": the reading is kept (T_max still watches it)
        #: but no setpoint is ever sent anywhere.
        self.command = bool(command)
        #: Operator log. A temperature COMMAND that fails must be audible —
        #: see set_temperature (audit R21).
        self._log = log or (lambda msg, tag="info": None)
        self.tolerance = float(t.get("tolerance", 2.0))
        self.stable_hold = float(t.get("stable_hold", 5.0))
        self.timeout = float(t.get("timeout", 900.0))
        self._mock_ramp = float(t.get("mock_ramp", 5.0))
        self._read_interval = float(t.get("read_interval_s", 1.0))   # throttle beamline reads
        #: How far past its own exposure × frames an acquisition may run before
        #: "the collect is holding the SPEC lock" stops excusing a frozen
        #: temperature and becomes a reportable fault. See polling_paused (R3).
        self.collect_pause_grace_s = float(t.get("collect_pause_grace_s", 60.0))
        self._read_accum = self._read_interval
        self.target = 0.0
        self.current = 25.0           # ambient (see `stale` — never trust blindly)
        #: wall-clock of the last SUCCESSFUL temperature read. A failed or
        #: absent read must NOT leave a plausible-looking value standing in for
        #: a live measurement: `current` would freeze at ambient and the T_max
        #: E-stop could never trip. Only meaningful when a beamline is wired.
        self._last_read_ok = time.time()
        self._read_failures = 0
        #: successful reads since this controller was built (a heater test needs
        #: real reads, not the construction-time timestamp)
        self.reads_ok = 0
        self.bstop = None             # live beam-stop counter (from the beamline)
        self.i0 = None                # live incident-flux counter (from the beamline)
        self._in_band_since: float | None = None
        self._lock = threading.Lock()

    @property
    def _tlink(self):
        """Where the temperature is set and read: the separate heater, else the beamline."""
        return self.heater if self.heater is not None else self.beamline

    @property
    def via(self) -> str:
        """heater | beamline | mock | unwired: who sets and reads the temperature."""
        if self.heater is not None:
            return "heater"
        if self.beamline is not None:
            return "beamline"
        return "mock" if self.backend == "mock" else "unwired"

    def _stale_limit(self) -> float:
        return max(15.0, 5.0 * self._read_interval)

    @property
    def polling_paused(self) -> bool:
        """True while a 2D acquisition is deliberately blocking counter reads.

        With ``read_source: "spec"`` and ``read_during_collect: false`` — the
        shipped defaults — ``read_state()`` returns ``{}`` for the WHOLE
        acquisition, because the collect operation holds the SPEC lock and
        read_state() is intentionally non-blocking. That is by design, not a
        fault. With the shipped ``exposure_s: 10 × frames: 10`` an acquisition is
        100 s, so the reading goes "stale" on every single one.

        This is why the raw age must not be read as evidence of a broken sensor:
        the previous code reported
        "🛑 SAFETY: temperature reading is STALE … Check the SPEC/EPICS
        temperature source (spec.temp_counter / spec.epics_pvs)"
        on every acquisition, sending the operator to inspect a counter that was
        working perfectly.

        BUT THE SUPPRESSION IS BOUNDED (audit R3). It used to last exactly as
        long as the lock was held, with no ceiling — and a hung SPEC macro can
        hold that lock for up to ``cmd_wait_s`` per line (12 × 600 s = two hours
        on the shipped macro). For all of it the reactor was flowing reagents,
        the temperature reading was frozen, the T_max cut-out could not fire,
        and the alarm that would have said so was switched off. Once the
        acquisition has overrun its own exposure × frames by more than
        ``collect_pause_grace_s``, this stops being a pause and becomes a
        fault: the property goes False, the reading is allowed to go stale, and
        the existing loud alarm fires.
        """
        bl = self._tlink
        if bl is None:
            return False
        try:
            if not bl.is_collecting():
                return False
        except Exception:
            return False
        # Nothing is collecting → not paused (above). From here we ARE
        # collecting, so the answer defaults to True and only the overrun can
        # overturn it. A backend that cannot report an overrun (no expected
        # duration, or an older driver with no such method) keeps the original
        # behaviour — an unjudgeable pause must not be alarmed on blindly, and
        # must not be silently treated as a hang either.
        try:
            overrun = float(bl.collect_overrun_s())
        except Exception:
            return True
        if overrun <= 0.0:
            return True
        return overrun <= self.collect_pause_grace_s

    @property
    def collect_overrun_s(self) -> float:
        """How far the acquisition in flight has run past its own duration."""
        bl = self._tlink
        if bl is None:
            return 0.0
        try:
            return float(bl.collect_overrun_s())
        except Exception:
            return 0.0

    @property
    def stale(self) -> bool:
        """True when the temperature reading can no longer be trusted.

        Guards the case where the counter name is wrong or the bServer is
        unreachable: read_state() then returns {} forever, `current` stays at
        the ambient default, and `current > T_max` is permanently False — i.e.
        the over-temperature interlock is silently disabled.

        A pause we caused ourselves (see :attr:`polling_paused`) does not count.
        The interlock really is blind during an acquisition, which the controller
        reports once per run as a configuration warning — but it is not a sensor
        fault and must not be raised as one every time we take data.
        """
        if self._tlink is None:
            return False                      # no live source expected
        if self.polling_paused:
            return False
        return self.age_s() > self._stale_limit()

    @property
    def blind_during_collect(self) -> bool:
        """True if a collection will blank the temperature reading.

        The honest remedy is a source that does not go through the SPEC lock:
        ``spec.read_source: "epics"`` (reads the live monitors directly and keeps
        working during a collection) or ``spec.read_during_collect: true``.
        """
        bl = self._tlink
        if bl is None:
            return False
        try:
            cfg = getattr(bl, "cfg", {}) or {}
            src = str(cfg.get("read_source", "spec")).strip().lower()
            return src != "epics" and not cfg.get("read_during_collect", False)
        except Exception:
            return False

    def age_s(self) -> float:
        return time.time() - self._last_read_ok

    @property
    def source(self) -> str:
        """Where `current` comes from — so a consumer can say whether the
        number is a MEASUREMENT or a placeholder.

        "beamline" — read from the SPEC/EPICS counter; `stale` and `age_s`
                     are meaningful.
        "mock"     — the simulated ramp in tick(); a plausible number, not a
                     reading.
        "unwired"  — `read()` is still the shipped stub, which returns the last
                     value (the 25 °C ambient default) forever. It looks like a
                     measurement and is not one, and `stale` cannot detect it
                     because there is no source to go stale. Anything that
                     displays a temperature has to distinguish this case, and
                     temperature-gated arming must not be used in it (see the
                     REAL DRIVER HOOK note on read()).
        """
        if self._tlink is not None:
            return "beamline"                 # a live link (beamline or separate heater): see `via`
        if self.backend == "mock":
            return "mock"
        return "unwired"

    @property
    def trustworthy(self) -> bool:
        """True when `current` is a live reading worth gating a run on."""
        return self.source == "beamline" and not self.stale

    def set_temperature(self, T: float) -> bool:
        """Set the reactor temperature. When a beamline is wired, this COMMANDS
        the controller to ramp to T (csettemp); otherwise it only records the
        target (mock/legacy). Returns True when the command was accepted.

        The exception used to be swallowed with a bare ``pass`` (audit R21), so
        a failed ``csettemp`` was completely invisible. Three places that
        matters:

          * arming — in TIMED mode the pumps start after the fixed wait no
            matter what, so a heater that never got the command means reagents
            flowing at whatever temperature the reactor happens to be;
          * the end-of-run cooldown — the reactor silently stays hot;
          * vent_all's ramp to 0 — same, right after a fault.

        The target is still recorded either way (the UI and the arming gate
        need it), but the failure is now said out loud and reported to the
        caller."""
        link = self._tlink
        with self._lock:
            same = (getattr(self, "_commanded", None) is not None and link is not None
                    and abs(self._commanded - float(T)) < 1e-9
                    and abs(self.target - float(T)) < 1e-9)
            self.target = float(T)
            if not same:
                self._in_band_since = None
        if same:
            # already commanded: do not wait on a link that may be busy with a
            # 2D collection while the control loop holds its lock (audit RC4)
            return True
        if link is None or not self.command:
            return True
        try:
            link.set_temperature(T)               # ⟵ real ramp command
            self._commanded = float(T)
            return True
        except Exception as exc:
            self._commanded = None
            where = ("the separate heater controller" if self.heater is not None
                     else "SPEC/bServer and spec.set_temp_cmd")
            self._log(f"🛑 TEMPERATURE COMMAND FAILED — could not set "
                      f"{float(T):g} °C ({exc.__class__.__name__}: {exc}). The "
                      f"reactor is NOT ramping to this setpoint; the app is "
                      f"showing a target it never reached the heater. Check "
                      f"{where}.", "error")
            return False

    def read(self) -> float:
        # ⟵ REAL DRIVER HOOK — reactor temperature source.
        #
        # This stub returns the last value (ambient) so nothing crashes. Until
        # you wire a sensor, use *timed* arming mode (config `arming.default_mode:
        # timed`, or per recipe) so runs don't depend on this reading.
        #
        # When a temperature source is available, replace the body with ONE of:
        #   • USB/serial thermocouple:
        #       return float(self._thermo.read_celsius())     # your reader object
        #   • external controller writing a file:
        #       return float(Path("/path/to/reactor_temp.txt").read_text().strip())
        #   • network/PLC/Modbus query, etc.
        # Return the current reactor temperature in °C. Keep it fast and
        # non-blocking — this is polled ~5×/second by the control loop.
        return self.current

    def tick(self, dt: float) -> None:
        link = self._tlink
        if link is not None:
            # source temperature (and bstop) from the beamline, throttled so we
            # don't hammer the SPEC server every control tick
            self._read_accum += dt
            if self._read_accum >= self._read_interval:
                self._read_accum = 0.0
                if self.heater is not None and self.beamline is not None:
                    # separate heater: bstop / i0 still come from the beamline
                    try:
                        bst = self.beamline.read_state()
                        self.bstop, self.i0 = bst.get("bstop"), bst.get("i0")
                    except Exception:
                        pass
                try:
                    st = link.read_state()
                    if st.get("temperature") is not None:
                        self.current = float(st["temperature"])
                        self._last_read_ok = time.time()
                        self._read_failures = 0
                        self.reads_ok += 1
                    else:
                        self._read_failures += 1
                    if self.heater is None:
                        self.bstop = st.get("bstop")
                        self.i0 = st.get("i0")
                except Exception:
                    self._read_failures += 1
        elif self.backend != "mock":
            self.current = self.read()
        else:
            step = self._mock_ramp * dt
            if abs(self.target - self.current) <= step:
                self.current = self.target
            else:
                self.current += step if self.target > self.current else -step
        # track how long we've been within tolerance of the target
        if self.target > 0 and abs(self.current - self.target) <= self.tolerance:
            if self._in_band_since is None:
                self._in_band_since = time.time()
        else:
            self._in_band_since = None

    def is_stable(self) -> bool:
        # A stale/frozen reading is never "stable". If the temperature source
        # dies while the last-read `current` happens to sit in-band, tick() stops
        # updating `current` but leaves `_in_band_since` set — so without this
        # guard the arming→running gate would open on a DEAD sensor and inject
        # reagents at an unknown temperature (T_max interlock also blind). Forcing
        # False here routes a stale sensor to the existing ARM-TIMEOUT path.
        if self.stale:
            return False
        return (self.target > 0 and self._in_band_since is not None
                and (time.time() - self._in_band_since) >= self.stable_hold)
