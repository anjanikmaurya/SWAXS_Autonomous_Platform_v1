"""
src/reactor/heater.py: the SEPARATE heater controller (its own line, independent
of the X-ray instrument).

TempController reads and commands the reactor temperature through a "link" with
three methods: ``set_temperature(T)``, ``read_state() -> {"temperature": °C}``
and ``is_collecting()``. At the beamline that link is the beamline driver (SPEC
csettemp + its counter). With a separate controller it is one of the classes here.

Today (November 2026) only the SIMULATED controller exists: the real one needs
the controller's model and communication manual (manuals/Heater_controller/).
Choosing "separate" in Hardware mode is therefore refused with that reason, so
nothing can pretend to heat.

Safety, whatever the controller:
  * every setpoint above ``max_setpoint_c`` (default safety.T_max) is REFUSED,
    not clamped: a wrong number must fail loudly, never heat to "the nearest
    allowed" value;
  * the controller's own high-limit alarm, set on the device, is the layer
    that works even when the PC does not; the driver never changes it.

PLACEHOLDER for future development: adding the real driver
  1. Put the model, connection and protocol manual in manuals/Heater_controller/.
  2. Write a class here with the same link as SimHeater (set_temperature,
     read_state, is_collecting, collect_overrun_s, collect_expected_s, close,
     describe), keeping the two safety rules above; reads must report a real,
     fresh value or raise (never a default).
  3. In make_heater(), return it for backend "real" when heater.driver names it
     (reactor/config.yml); every other driver name keeps refusing.
  4. List every command it sends, as docs/SAXSPOINT_COMMANDS.md does for the
     SAXSpoint, and test it against SimHeater's tests (tests/test_reactor_instruments.py).
Nothing else needs to change: the Instruments tab, Test the heater, readiness
and the Live plots temperature line already work through this link.
"""
from __future__ import annotations

import math
import threading
import time


class HeaterError(RuntimeError):
    """The heater refused a command, or cannot be used."""


class SimHeater:
    """A simulated separate heater: first-order ramp toward the setpoint at
    ``ramp_c_per_s``, starting at room temperature. Same link as a real one."""

    def __init__(self, cfg: dict | None = None) -> None:
        h = (cfg or {}).get("heater") or {}
        t = (cfg or {}).get("temperature") or {}
        s = (cfg or {}).get("safety") or {}
        self.ramp = float(h.get("sim_ramp_c_per_s", t.get("mock_ramp", 5.0)))
        self.max_setpoint_c = float(h.get("max_setpoint_c", s.get("T_max", 320.0)))
        self.room_c = float(h.get("sim_room_c", 25.0))
        self.cfg = {"read_source": "epics"}     # not blind during a 2D collection
        self.setpoint = self.room_c
        self._t = self.room_c
        self._at = time.time()
        self._lock = threading.Lock()
        self.commands: list[float] = []         # every setpoint accepted (audit trail)

    # -- the link ------------------------------------------------------------
    def set_temperature(self, target_c: float) -> None:
        T = float(target_c)
        if not math.isfinite(T):
            raise HeaterError(f"setpoint {target_c!r} is not a number")
        if T > self.max_setpoint_c:
            raise HeaterError(f"setpoint {T:g} °C refused: above the heater limit "
                              f"{self.max_setpoint_c:g} °C")
        with self._lock:
            self._advance()
            self.setpoint = max(T, 0.0)
            self.commands.append(self.setpoint)

    def read_state(self) -> dict:
        with self._lock:
            self._advance()
            return {"temperature": round(self._t, 2)}

    def is_collecting(self) -> bool:
        return False

    def collect_overrun_s(self) -> float:
        return 0.0

    def collect_expected_s(self) -> float:
        return 0.0

    def close(self) -> None:
        return None

    def describe(self) -> str:
        return "simulated separate heater"

    # -- simulation ----------------------------------------------------------
    def _advance(self) -> None:
        now = time.time()
        dt, self._at = now - self._at, now
        target = max(self.setpoint, self.room_c)
        step = self.ramp * dt
        if abs(target - self._t) <= step:
            self._t = target
        else:
            self._t += step if target > self._t else -step


def make_heater(cfg: dict, backend: str):
    """The separate heater for this backend, or HeaterError with the reason."""
    if str(backend).lower() != "real":
        return SimHeater(cfg)
    driver = str(((cfg or {}).get("heater") or {}).get("driver", "") or "").strip()
    raise HeaterError(
        "no driver for the separate heater controller yet"
        + (f" ('{driver}' is not implemented)" if driver else "")
        + ": send its model, connection and communication manual "
          "(manuals/Heater_controller/). Use it in Simulation until then.")
