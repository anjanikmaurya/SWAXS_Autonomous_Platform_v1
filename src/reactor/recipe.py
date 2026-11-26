"""
src/reactor/recipe.py — recipe validation and setpoint conversion.

A *recipe* (predicted by the external BO/SAXS step) carries:
    T_reac  (°C), F_tot (µL/min), x_ODE, x_TOP, x_oley  (fractions)

Conversion to per-pump flow rates (µL/min):
    ode_dilution     = x_ODE  · F_tot
    top              = x_TOP  · F_tot
    oleylamine       = x_oley · F_tot
    pd_top_precursor = (1 − x_ODE − x_TOP − x_oley) · F_tot
    ode_flush        = 0            (during synthesis)
"""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field

from .config import PUMP_NAMES, REAGENT_PUMPS, FLUSH_PUMP


class RecipeError(ValueError):
    """Raised when a recipe is out of bounds or breaches a hard safety cap."""


class DuplicateRecipe(RecipeError):
    """This recipe id is already queued, staged or running (audit RA3)."""


@dataclass
class Recipe:
    T_reac: float
    F_tot: float
    x_ODE: float
    x_TOP: float
    x_oley: float
    recipe_id: str = ""
    run_duration: float | None = None     # s, optional override
    flush_rate: float | None = None       # µL/min, optional override
    flush_duration: float | None = None   # s, optional override
    # Arming mode: how the run decides it's ready to start the pumps.
    #   "temperature" — wait for the reactor to reach/hold T_reac (needs a real
    #                   temperature reading; the gate-only default behaviour).
    #   "timed"       — wait a fixed number of seconds, then start the pumps
    #                   regardless of temperature (use when no thermocouple is
    #                   wired to this machine). arm_wait_s sets the wait.
    # Any may be None ("unspecified") → the controller falls back to the config
    # defaults arming.default_mode / default_wait_s.
    arm_mode: str | None = None
    arm_wait_s: float | None = None
    source: str = "api"
    received_at: float = field(default_factory=time.time)
    clamps: list = field(default_factory=list)   # setpoints raised to sensor min

    @classmethod
    def from_dict(cls, d: dict) -> "Recipe":
        def num(k, required=True):
            if k not in d or d[k] in (None, ""):
                if required:
                    raise RecipeError(f"missing required field: {k}")
                return None
            try:
                return float(d[k])
            except (TypeError, ValueError):
                raise RecipeError(f"field {k} is not a number: {d[k]!r}")
        rid = str(d.get("recipe_id") or d.get("id") or "").strip() \
            or f"rcp_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        # The id becomes a file name, a SPEC argument and a data-file postfix:
        # letters, digits, _ and - only (audit RA2: "r1; umv samx 99" was a SPEC
        # statement, "../../x" a path outside the feedback folder).
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,64}", rid):
            raise RecipeError(f"recipe_id {rid!r}: letters, digits, _ or - only, at most 64 "
                              f"characters")
        # ...and it must not contain a role word (sample, bkg, water, …): the
        # pipeline would read its own frames as another role (audit RA5).
        from src.loop_naming import ROLE_TAGS                    # noqa: PLC0415
        bad = [t for t in rid.lower().replace("-", "_").split("_") if t in ROLE_TAGS]
        if bad:
            raise RecipeError(f"recipe_id {rid!r} contains the role word {bad[0]!r}: the "
                              f"pipeline would read it as a {bad[0]} file. Rename it.")
        arm_mode = str(d.get("arm_mode", "") or "").strip().lower()
        if arm_mode and arm_mode not in ("temperature", "timed"):
            raise RecipeError(
                f"arm_mode must be 'temperature' or 'timed', got {arm_mode!r}")
        arm_mode = arm_mode or None      # None → use config default
        arm_wait_s = num("arm_wait_s", required=False)
        if arm_wait_s is not None and arm_wait_s < 0:
            raise RecipeError(f"arm_wait_s must be ≥ 0 (got {arm_wait_s})")

        # The duration/rate overrides had NO sign check, while arm_wait_s
        # beside them did (audit R8). A condition file carrying
        # `flush_rate = 0` produced a full-length flush that moved no liquid —
        # so the next background was measured on a dirty capillary, and every
        # log line said the flush had completed normally. `run_duration = 0`
        # was falsy and silently fell back to the config default, which reads
        # as "my setting was ignored". Refuse all three outright: an override
        # that cannot mean anything is a mistake in the file, not a preference.
        def positive(k):
            v = num(k, required=False)
            if v is not None and v <= 0:
                raise RecipeError(
                    f"{k} must be > 0 when given (got {v}). Leave it out to use "
                    f"the app or config default — a zero or negative "
                    f"{'flush moves no liquid' if 'flush' in k else 'run collects nothing'}.")
            return v

        return cls(
            T_reac=num("T_reac"), F_tot=num("F_tot"),
            x_ODE=num("x_ODE"), x_TOP=num("x_TOP"), x_oley=num("x_oley"),
            recipe_id=rid,
            run_duration=positive("run_duration"),
            flush_rate=positive("flush_rate"),
            flush_duration=positive("flush_duration"),
            arm_mode=arm_mode,
            arm_wait_s=arm_wait_s,
            source=str(d.get("source", "api")),
        )

    @property
    def x_precursor(self) -> float:
        return 1.0 - self.x_ODE - self.x_TOP - self.x_oley

    def to_dict(self) -> dict:
        return {"recipe_id": self.recipe_id, "T_reac": self.T_reac,
                "F_tot": self.F_tot, "x_ODE": self.x_ODE, "x_TOP": self.x_TOP,
                "x_oley": self.x_oley, "run_duration": self.run_duration,
                "flush_rate": self.flush_rate, "flush_duration": self.flush_duration,
                "arm_mode": self.arm_mode, "arm_wait_s": self.arm_wait_s,
                "source": self.source, "clamps": self.clamps}


def parse_param_file(text: str) -> dict:
    """Parse a condition file written by the processing/ML pipeline into a dict
    suitable for :meth:`Recipe.from_dict`.

    Tolerant of format — accepts JSON, ``key = value`` / ``key: value`` lines,
    ``key value`` lines, or a single CSV ``header``/``row`` pair. Field names
    are matched case-insensitively with common aliases:

        temperature -> T_reac | T | temp | temperature | T_set
        total flow  -> F_tot  | Ftot | F | flow_total | total_flow
        fractions   -> x_ODE/x_TOP/x_oley (also xODE/ODE, xTOP/TOP, xoley/oley)
        optional    -> recipe_id|id|name, run_duration, arm_mode, arm_wait_s,
                       flush_rate, flush_duration

    Returns whatever it could extract; :meth:`Recipe.from_dict` then enforces
    the required fields (and raises RecipeError on anything missing/non-numeric).
    """
    import json as _json
    text = (text or "").strip()
    raw: dict = {}
    if text.startswith("{"):
        try:
            raw = _json.loads(text)
        except Exception:
            raw = {}
    if not raw:
        lines = [ln.strip() for ln in text.splitlines()
                 if ln.strip() and not ln.strip().startswith("#")]
        if len(lines) >= 2 and "," in lines[0] and not any(c in lines[0] for c in "=:"):
            hdr = [h.strip() for h in lines[0].split(",")]
            row = [v.strip() for v in lines[1].split(",")]
            raw = dict(zip(hdr, row))
        else:
            for ln in lines:
                if "=" in ln:
                    k, v = ln.split("=", 1)
                elif ":" in ln:
                    k, v = ln.split(":", 1)
                else:
                    parts = ln.split()
                    if len(parts) < 2:
                        continue
                    k, v = parts[0], parts[1]
                raw[k.strip()] = v.strip()

    low = {str(k).strip().lower(): v for k, v in raw.items()}

    def pick(*names):
        for n in names:
            if n in low and str(low[n]).strip() != "":
                return low[n]
        return None

    out: dict = {}
    mapping = {
        "T_reac": ("t_reac", "t", "temp", "temperature", "t_set", "tset", "temp_c"),
        "F_tot":  ("f_tot", "ftot", "f", "flow_total", "total_flow", "flowtotal"),
        "x_ODE":  ("x_ode", "xode", "ode"),
        "x_TOP":  ("x_top", "xtop", "top"),
        "x_oley": ("x_oley", "xoley", "oley", "oleylamine"),
        "recipe_id": ("recipe_id", "id", "name"),
        "run_duration": ("run_duration", "duration"),
        "arm_mode": ("arm_mode",),
        "arm_wait_s": ("arm_wait_s", "arm_wait"),
        "flush_rate": ("flush_rate",),
        "flush_duration": ("flush_duration",),
    }
    for canon, aliases in mapping.items():
        v = pick(*aliases)
        if v is not None:
            out[canon] = v
    return out


def validate(recipe: Recipe, cfg: dict) -> None:
    """Raise RecipeError if the recipe is out of bounds or breaches a hard cap."""
    b = cfg.get("bounds", {})
    s = cfg.get("safety", {})
    t_lo, t_hi = b.get("T_reac", [180.0, 300.0])
    f_lo, f_hi = b.get("F_tot", [40.0, 120.0])
    x_lo, x_hi = b.get("x_each", [0.0, 0.3])
    x_sum_max = b.get("x_sum_max", 0.9)

    if not (t_lo <= recipe.T_reac <= t_hi):
        raise RecipeError(f"T_reac {recipe.T_reac} outside [{t_lo}, {t_hi}] °C")
    if not (f_lo <= recipe.F_tot <= f_hi):
        raise RecipeError(f"F_tot {recipe.F_tot} outside [{f_lo}, {f_hi}] µL/min")
    for nm, x in (("x_ODE", recipe.x_ODE), ("x_TOP", recipe.x_TOP), ("x_oley", recipe.x_oley)):
        if not (x_lo <= x <= x_hi):
            raise RecipeError(f"{nm} {x} outside [{x_lo}, {x_hi}]")
    xsum = recipe.x_ODE + recipe.x_TOP + recipe.x_oley
    if xsum > x_sum_max + 1e-9:
        raise RecipeError(f"x_ODE+x_TOP+x_oley = {xsum:.3f} exceeds {x_sum_max}")
    if recipe.x_precursor < -1e-9:
        raise RecipeError(f"precursor fraction negative ({recipe.x_precursor:.3f})")

    # ── Hard safety caps ─────────────────────────────────────────────────────
    if recipe.T_reac > s.get("T_max", 320.0):
        raise RecipeError(f"SAFETY: T_reac {recipe.T_reac} exceeds T_max {s.get('T_max')}")
    if recipe.F_tot > s.get("F_tot_max", 150.0):
        raise RecipeError(f"SAFETY: F_tot {recipe.F_tot} exceeds F_tot_max {s.get('F_tot_max')}")


def recipe_to_setpoints(recipe: Recipe, cfg: dict, *, validate_first: bool = True,
                        clamps: list | None = None) -> dict:
    """
    Convert a recipe to per-pump flow rates (µL/min).

    Each pump's ``[sensor_min, max_flow]`` is a HARD LIMIT: any nonzero setpoint
    below the pump minimum, or above the pump maximum, **rejects the whole
    recipe** (raises RecipeError) — nothing is clamped and nothing is sent to
    hardware.  A true 0 (pump off) is always allowed.  Returns
    ``{pump_name: rate_uL_min}`` with ode_flush = 0.

    (``clamps`` is accepted for backward compatibility and left empty, since
    out-of-range setpoints are now rejected rather than clamped.)
    """
    if validate_first:
        validate(recipe, cfg)

    raw = {
        "ode_dilution":     recipe.x_ODE * recipe.F_tot,
        "top":              recipe.x_TOP * recipe.F_tot,
        "oleylamine":       recipe.x_oley * recipe.F_tot,
        "pd_top_precursor": recipe.x_precursor * recipe.F_tot,
        FLUSH_PUMP:         0.0,
    }

    pumps_cfg = cfg.get("pumps", {})
    per_pump_max = cfg.get("safety", {}).get("per_pump_max", 1000.0)
    out: dict[str, float] = {}
    for name in PUMP_NAMES:
        rate = float(raw.get(name, 0.0))
        pc = pumps_cfg.get(name, {})
        smin = float(pc.get("sensor_min", 0.0))
        pmax = float(pc.get("max_flow", per_pump_max))
        # ── hard pump min/max: reject the recipe if outside the window ────────
        if 0.0 < rate < smin:
            raise RecipeError(
                f"{name} setpoint {rate:.3g} µL/min is below its minimum "
                f"{smin:g} µL/min (pump min/max are hard limits — recipe rejected). "
                f"A nonzero pump must be ≥ its flow-sensor minimum.")
        if rate > pmax:
            raise RecipeError(
                f"{name} setpoint {rate:.3g} µL/min exceeds its maximum "
                f"{pmax:g} µL/min (recipe rejected).")
        # absolute platform-wide safety cap
        if rate > per_pump_max:
            raise RecipeError(
                f"SAFETY: {name} setpoint {rate:.3g} exceeds per_pump_max {per_pump_max}")
        out[name] = round(rate, 4)
    return out
