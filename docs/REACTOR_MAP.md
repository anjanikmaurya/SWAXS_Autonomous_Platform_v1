# Reactor app — code map & troubleshooting guide

Where to look when something misbehaves. The reactor app is a thin Flask shell
(`reactor/app.py` + `templates/index.html`); all logic lives in `src/reactor/` and
`src/beamline/`. Function/method names are used instead of line numbers (stable
across edits) — search the file for the name.

---

## Symptom → where to look

| Symptom | File · function |
|---|---|
| Live plot frozen / stale temp·bstop·I0 | `src/beamline/driver.py` · `SpecBeamline._do_read_counters` (needs `read_refresh_cmd`, remote control) |
| Live plot frozen **only during a collection** (and the temperature interlock with it) | `driver.read_state` / `read_counters` (non-blocking, skipped while `_collecting`); `config.yml spec.read_source` → `"epics"`, or `read_during_collect: true` |
| Temperature wrong counter / value | `config.yml spec.temp_counter`; driver `_do_read_state` |
| `csettemp` / any command does nothing (silently) | `SpecBeamline._ensure_control` (must hold remote control) |
| Collection 500 error on a line | `driver._do_collect` (commands mode); use the FLAT macro (no `var=` lines) |
| Collection writes to wrong folder | `config.yml spec.data_dir`; `collection._fire_spec_collection` (builds path) |
| Files not named `<id>_sample`/`<id>_bkg` | `collection._fire_spec_collection`; `config.yml spec.sample_tag/bkg_tag` |
| Sample/background shot fires at wrong time | `controller._tick_once` (uses `spec_lead`, `_spec_fired`/`_bkg_fired`); `config.yml spec.background_when`; `sequence._enter_flush` (`_flush_kind`, `_bkg_recipe_id`: empty = no background collected) |
| Run or flush "end held" in the log | `collection._hold_for_shot` (a shot is in flight, `shots_in_flight`; bounded by `_shot_hold_limit`, then `shot_overran` in the run record) |
| Start refused / "Before Start: …" in the summary | `controller.readiness` (separate heater untested, heater None with temperature arming, SAXSpoint ping / fault / data folder / lead); checked in `start`, `set_auto_run`, `sequence._begin_next` |
| Instrument or heater change refused | `controller.set_instruments` (idle, autonomous off, every queued condition passes the new setup), `instruments.check_pair` (SAXSpoint + SPEC heater is not allowed) |
| SAXSpoint ping / trigger / stop | `src/beamline/saxspoint.py` `SaxspointDriver` (`ping`, `_do_collect`, `stop_experiment`, `_recv_until`); `controller.saxspoint_ping` / `saxspoint_stop` |
| SAXSpoint file not copied, or the wrong one | `src/beamline/saxspoint_transfer.py` `DataTransfer` (`snapshot`, `wait_for`, `matches`); `config.yml saxspoint.transfer` |
| SAXSpoint failure paused autonomous mode | `collection._fire_spec_collection` (sets `_sp_fault`, raises `reactor.safety`); cleared by a successful Ping |
| Separate heater refused in Hardware / heater test fails | `src/reactor/heater.py make_heater` (no real driver yet), `controller.test_heater` |
| Pumps won't start / arming stuck | `sequence._begin_next` → `_start_recipe`, `controller._tick_once` (arming block); `config.yml arming` (`temperature`\|`timed` only) |
| E-stop / Stop behaviour | `controller.estop` (pumps only; also sets `auto_run = False`), `abort` |
| Nothing runs after an E-stop + Reset | `controller.estop` disabled auto-run — re-arm **▶ Run autonomously** |
| Reactor won't cool after run | it cools only when no condition follows: `sequence._cool_down`; `config.yml temperature.cooldown_c` |
| Background waits / "RAMPING" in the log | `sequence._bkg_temperature_ready` (setpoint vs reading, `temperature.timeout`) |
| Simulation/Hardware toggle issues | `controller.switch_backend`; `app.py /api/backend` |
| SPEC still "held" after quitting | `controller.shutdown` + `atexit` in `app.py` |
| Pump on wrong COM / not found | `src/reactor/hardware.py RealPump`, `PumpBank`; serial matching |
| A "Run all checks" line fails | `src/reactor/checks.py` (`_pumps_present`, `_pumps_healthy`, `_pressure`, `_temperature`, `_beamline`, `_instrument`); each failure carries its fix hint |
| UI field not applying | `templates/index.html` `pushSpec()` / `pushRunSettings()` → matching `/api/*` route |

---

## Control panel — what each button does (operator reference)

```
idle ──Start──▶ arming ──(temp stable / timed wait)──▶ running ──run ends──▶ flushing ──▶ ready
  ▲                │                                                            │
  └──── Reset ◀─ estop ◀── EMERGENCY STOP (from any state) ; Vent → idle (from any state)
```

(With the shipped `spec.background_when: "before"` a flush + background shot runs
*between* Start and `arming` — see the lifecycle section below.)

Every button ultimately acts on the 5 pumps (4 reagent + 1 flush/solvent). What
distinguishes the "make it stop" controls is **not** the pump action (several call
the same `idle_all()`) but the **state they leave you in** and **what they
preserve** (current recipe, pending queue, auto-run).

| Button (label) | Endpoint | Controller method | Valid in states | Effect | Intended use |
|---|---|---|---|---|---|
| ＋ Add to queue | `/api/recipe` | `submit()` | any (queues) | Validates + enqueues one recipe. Auto-starts **only** if Auto-run is on and system is idle/ready. | Hand-enter a single condition to run. |
| ▶ Run autonomously (toggle) | `/api/auto_run` | `set_auto_run()` | any | Flips auto-run; when on, the next queued/dropped recipe starts automatically. | Hand the reactor to the folder/ML loop. |
| Start / ⏩ Start pumps now | `/api/start` **or** `/api/start_now` | `start()` / `start_now()` | idle/ready → `start`; arming → `start_now` | Begins the next queued recipe; **during arming** the same button skips the remaining arming wait and starts the pumps now. Relabels automatically. | Begin a run; or override the arming wait. |
| ■ Stop → flush | `/api/abort` | `abort()` | arming, running, flushing | arming/running → stop reagents and go to **flush**; **flushing → idle** (stops the flush, despite the label). | Cleanly end the current run and flush the line. |
| Flush now | `/api/flush` | `flush_now()` | idle, ready | Runs the flush/solvent pump at the set rate/duration. | Clear the line between runs. |
| Reset | `/api/reset` | `reset()` | estop, ready | Idles all, returns to **idle**. | Clear an E-stop (or a finished "ready") back to idle. |
| 🟦 Vent all pumps | `/api/vent` | `vent_all()` | any | `idle_all()` (P0 → chamber pressure 0), state → idle, **keeps** the queue and auto-run. An E-stop is **latched** and not cleared. | Release chamber pressure without abandoning the run plan. |
| 🛑 EMERGENCY STOP | `/api/estop` | `estop()` | any | `idle_all()`, state → **estop**, clears the current recipe, **turns auto-run OFF**. Locks out Start until Reset. | Fault / danger — stop everything immediately. |
| 🗑 Clear queue | `/api/queue/clear` | `clear_queue()` | any | Empties pending recipes (does not touch a running one). | Drop queued conditions. |
| Tare — Pressure / Flow / Both (per pump) | `/api/tare` | `tare_pump()` | idle, ready, estop | Zeroes the pump's pressure (`R0`) and/or flow sensor (`R1`). | Calibrate a pump while stopped. |
| Apply limits (per pump) | `/api/pumps` | `set_pump_limits()` | any | Updates per-pump min/max flow used for validation + dashboard bars, and `cal ×`. | Constrain a pump's allowed flow range. |
| Collect now (Instruments, step 3, beamline) | `/api/collect_now` | `collect_now()` | idle, ready, estop | One test shot (`manual_<time>`), asks first in Hardware. | Check the collection path. |
| Ping / Test trigger / Send stop (step 3, SAXSpoint) | `/api/saxspoint/ping`, `/api/collect_now`, `/api/saxspoint/stop` | `saxspoint_ping()`, `collect_now()`, `saxspoint_stop()` | ping: not during a measurement; trigger and stop: idle, ready, estop | Ping is read only; Test trigger sends one `start` (asks first in Hardware); Send stop ends the operator's experiment. | Bring up the SAXSpoint. |
| Test the heater (step 4) | `/api/instruments/test_heater` | `test_heater()` | any | Read only: a fresh, plausible reading from the chosen heater. | Required before a heated run with a separate controller. |
| Run all checks (step 5) | `/api/checks/run` | `checks.run_all()` | any | Read only, sends nothing. | Go / no-go before a run. |

**Four controls call the same `idle_all()`** — E-stop, Vent, Reset, and
Abort-during-flush. They are behaviourally distinct, but only by the resulting
**state** and **what they preserve**, which the labels don't make obvious:

| Control | Ends in state | Keeps queue? | Keeps current recipe? | Re-arm needed? |
|---|---|---|---|---|
| EMERGENCY STOP | estop | yes | no | must Reset first, **and re-enable auto-run** |
| Vent all pumps | idle | yes | no | no (Start again) |
| Reset | idle | yes | — | no |
| Stop → flush (during flush) | idle | yes | — | no |

---

## reactor/app.py — HTTP layer (nothing scientific here)

- `_CFG = load_config()` — reads `reactor/config.yml`.
- `_ctrl = ReactorController(...)` — the one controller instance (created at import).
- `atexit.register(_ctrl.shutdown)` — releases SPEC control on exit.
- Routes (all thin wrappers around controller methods):
  - `/api/recipe` → `submit`; `/api/start` → `start`; `/api/start_now` → `start_now`
  - `/api/abort` → `abort`; `/api/estop` → `estop`; `/api/reset` → `reset`; `/api/vent` → `vent_all`
  - `/api/flush` → `flush_now`; `/api/queue/clear` → `clear_queue`; `/api/auto_run` → `set_auto_run`
  - `/api/backend` → `switch_backend`; `/api/spec_settings` → `set_spec_settings`
  - `/api/collect_now` → `collect_now`; `/api/run_settings` → `set_run_settings`
  - `/api/pumps` → pump limits; `/api/tare` → `tare_pump`; `/api/set_project` → project root (+ `default_data_dir`)
  - `/api/recipes_folder` (GET+POST) → the watched conditions folder (persists in
    `reactor_settings.json`); `/api/project` → current project root
  - `/api/config` → bounds / pump names / flush defaults for the UI form
  - `/api/checks` (GET) and `/api/checks/run` (POST) → the read-only readiness checks
    (`src/reactor/checks.py`, "Run all checks", Instruments step 5; sends nothing to
    the pumps or the instrument). There are no `/api/slack*` routes: notifications are
    the watchdog app's (Autonomous Watch, port 5110).
  - `/api/instruments` (GET → `instrument_status`, POST → `set_instruments`: X-ray
    instrument, heater, SAXSpoint settings); `/api/instruments/test_heater` →
    `test_heater`; `/api/saxspoint/ping`, `/stop`, `/transfer_test` →
    `saxspoint_ping`, `saxspoint_stop`, `saxspoint_transfer_test`
  - `/api/restart_notice` (run settings restored or lost); `/api/shutdown` (make safe;
    every POST after it answers 503)
- `_reject_cross_site` (`before_request`): a POST whose Origin or Referer is not this machine gets a 403.
- `_persist_instruments` / `_restore_instruments`: the instrument and heater choice in
  `<project>/.swaxs_state/` (the Simulation | Hardware choice is not kept).
  - `/api/health` → hub health probe (state, queue length, runs completed)
  - `/api/status`, `/api/stream` (SSE, calls `_ctrl.status()` every 0.5 s)
- Persistence helpers: `_limits_path`/`_save_limits`/`_load_limits`
  (`<project_root>/reactor_limits.json` — **returns `None` and silently skips when
  no project root is set**, and is replayed over `config.yml` on `/api/set_project`).

## reactor/templates/index.html — UI (one file: HTML + JS)

- Instruments tab, five cards: `step1Card` … `hwCheckCard`. `pickInstr()` / `pickHeater()` →
  `/api/instruments`; `spPing()` / `spTest()` / `spStop()`; `testHeater()`; `runChecks()`
  (results kept per mode + instrument + heater, `_chkValid`, 10 min); `renderInstr()` fills
  the Autonomous setup summary.
- `pushSpec()` → POSTs Autonomous setup, step 3 Data collection (exposure/frames/tags/lead/**data_dir**);
  `saveSp()` / `spTransferTest()` for the SAXSpoint fields.
- `pushRunSettings()` / run-settings inputs → `/api/run_settings` (arm mode, durations, flush).
- `collectNow()` → `/api/collect_now`. Arming UI: `armModeChange()`.
- Live plot: `BL` buffer, `drawBeamline()`, `blLegendHTML()` (temp 2 dp, bstop/I0 4 dp),
  collection 📷 markers (`MARKS`, `updateCollectBadge()`).
- Status sync: the SSE handler fills fields once (`window._specInit`) and updates readouts
  (`t-cur`, `t-bstop`, …).

## src/reactor/controller.py + sequence/supervisor/collection: the brain (state machine + run loop)

> **Split, October 2026.** `ReactorController` is now one class spread over four
> files (methods moved verbatim; it inherits the three mixins):
> `controller.py` (public API, E-stop, loop, status, shutdown) ·
> `sequence.py` (`_begin_next`, `_start_recipe`, `_enter_running`, `_end_run`,
> `_enter_flush`, `_end_flush`, `_to_idle`, `_abandon_condition`, `_arm_progress`) ·
> `supervisor.py` (`_safety_check`, `_check_flush_safety`) ·
> `collection.py` (`set_spec_settings`, `default_data_dir`, `collect_now`,
> `_dispatch_shot`, `_hold_for_shot`, `_fire_spec_collection`). In the symptom table
> a method is named with its file (`sequence._end_run`); everything not listed here
> is in `controller.py`. Beside them: `checks.py` (read-only readiness checks),
> `instruments.py` (instrument and heater choice, `make_saxspoint`) and `heater.py`
> (`SimHeater`, `make_heater`).

States: `idle`, `arming`, `running`, `flushing`, `ready`; `estop` from anywhere.
With the shipped `spec.background_when: "before"` the **order is
`flushing → arming → running → flushing`** — pressing Start begins a flush, not an
arm (see the lifecycle below).

- **Lifecycle** (`spec.background_when: "before"`, the shipped default — the
  background precedes its synthesis, so a run **starts with a flush**):
  `submit` (queue) → `start`/`start_now` → `_begin_next` → stashes the recipe in
  `_pending` and calls `_enter_flush(kind="blank", bkg_recipe_id=<upcoming id>)` →
  background shot at `flush_deadline − spec_lead` → `_end_flush` sees
  `_flush_kind == "blank"` and calls `_start_recipe` (this is where arming actually
  happens: `temperature` or `timed`, `arm_wait_s`/`default_wait_s`) →
  `_enter_running` (pumps on) → sample shot at `run_deadline − spec_lead` (each shot
  runs in its own thread via `_dispatch_shot`; a phase whose shot is still in flight
  is held by `_hold_for_shot`) →
  `_end_run` (reagents off; **ramp** to the next condition's T via `_ramp_to`, or
  `_cool_down` when none follows) → `_enter_flush` (the background waits in
  `_bkg_temperature_ready` until the reactor is at its sample's T)
  → `_end_flush` → next recipe or `ready`.
  With `background_when: "after"` (legacy) `_begin_next` goes straight to
  `_start_recipe` and the blank is collected during the post-run flush instead.
  `_bkg_recipe_id` decides whether a flush collects a background at all (empty =
  none).
- **Control loop:** `_loop` (background thread) is only the wrapper — it calls
  `_tick_once` and E-stops on any escaping exception. `_tick_once` holds the actual
  per-tick logic: state advance, deadlines, firing the sample shot at
  `run_deadline − spec_lead` and the background shot at `flush_deadline − spec_lead`;
  `_safety_check` enforces `T_max` etc. (and notes once per run when temperature
  polling is paused for an acquisition).
- **Collection:** `_fire_spec_collection(recipe_id, role)` — builds `<id>_<tag>` and the
  path, calls `beamline.collect(...)`. `collect_now(role)` — manual, idle-only.
- **Safety:** `estop` (pumps only, beamline untouched), `abort`, `reset`, `vent_all`.
- **Live settings:** `set_run_settings`, `set_spec_settings`, `default_data_dir`,
  `set_pump_limits`, `tare_pump`.
- **Backend:** `switch_backend` (rebuilds pumps + instrument + heater via `_build_links`;
  refused while autonomous mode is on).
- **Instruments:** `set_instruments`, `readiness`, `instrument_status`, `test_heater`,
  `saxspoint_ping` / `saxspoint_stop` / `saxspoint_transfer_test`, `_cool_old_link`
  (cools the old heater before a swap).
- **Exit:** `shutdown` (idle pumps, stop the loop, idle again, close the pump serial ports, cool a separate heater, then close shutter and release SPEC control).
- **UI feed:** `status()` — the dict the app streams (state, pumps, temperature{current,
  bstop,i0}, spec{…}, last_collect).

## src/reactor/hardware.py — pumps + temperature

- `MockPump` / `RealPump` (serial, `src/reactor/drivers/Py_P_Pump.py`) — one syringe pump.
- `PumpBank` — all pumps: `set_pump_flow`, `set_all`, `idle_all` (E-stop, per-pump
  guarded), `zero_pumps` (reagents at run end), `tare`, `tick`, `state`.
- `TempController` — `set_temperature` (commands the beamline `csettemp` when wired),
  `read`, `tick` (throttled beamline read → `current`/`bstop`/`i0`), `is_stable`.

## src/beamline/saxspoint.py + saxspoint_transfer.py: the SAXSpoint 700

- `SaxspointDriver` (the beamline interface, trigger only): `_send` is the only socket
  write and refuses anything but `ping` / `start` / `stop`; `ping`, `_do_collect`
  (`start` with the postfix, waits for this postfix's `finished`, then the file),
  `stop_experiment`; `_do_set_temperature` refuses. `SaxsdriveSim`: the simulated
  SAXSdrive used in Simulation and by the tests.
- `DataTransfer` (`LocalSource` / `SftpSource`): read only on the instrument side;
  `snapshot` before a shot, `wait_for` copies only new files once their size settles.
- Every command: `docs/SAXSPOINT_COMMANDS.md`.

## src/beamline/driver.py — the ONLY thing that talks to SPEC/bServer

- `make_beamline(cfg)` → `MockBeamline` or `SpecBeamline` (per `spec.backend`).
- `SpecBeamline`: `_sis` (HTTP GET), `_cmd` (execute_command, auto `_ensure_control`),
  `_do_set_temperature` (`csettemp`), `_do_read_counters` (optional `ct` refresh),
  `_do_open_shutter`/`_do_close_shutter` (`sopen`/`sclose`), `_do_collect`
  (commands mode streams flat-macro lines / qdo mode), `close` (release control).
- Read path: `_read_source` (`config.yml spec.read_source`) picks between the SPEC
  counters and `_read_epics_state` (`caget` on `spec.epics_pvs`; sets
  `EPICS_CA_ADDR_LIST` before importing `epics`, returns `{}` on any error so the
  plot just gaps). The EPICS path takes no SPEC control and works during a collection.
- Hard SPEC guard: `collect` holds the lock the whole acquisition; `read_state` is
  non-blocking (skips during a collection unless `read_during_collect`), which is
  why the SPEC read path goes dark for `frames × exposure` seconds per shot.
- Helpers: `render_macro` (fills `{{markers}}`), `macro_command_lines` (splits a flat
  macro into SPEC commands).

## Config & macros

- `reactor/config.yml` — pumps, `arming`, `flush`, `safety`, `temperature`, `run`,
  `folders`, `instrument`, `heater`, `saxspoint`, `spec`. Key-by-key reference:
  `docs/REACTOR_SETUP.md` §3.
- `reactor/macros/Singlesnapshot.flat.template.txt` — used by **commands** mode
  (plain action commands, values inlined).
- `reactor/macros/Singlesnapshot.template.txt` — **qdo mode only** (SPEC variable
  assignments + `eval(sprintf)`, which don't survive `execute_command`). Never
  point `commands` mode at this file: `sopen` fires while the save path may not be set.

## Related (closed loop, not the reactor app itself)

- `src/optimizer/` — Bayesian campaign proposing next conditions (`campaign.py`).
- `src/analysis/nanoparticle.py` — size/PDI/phase/confidence from subtracted SAXS.
- `src/loop_naming.py` — the `recipe_id` filename convention shared with the pipeline.

---

## Standalone bench tools (bypass the app; one SPEC client at a time)

Five `tools/beamline_*_test.py` scripts — runbook, order and safety notes:
`tools/BEAMLINE_TESTING.md`. Safety audit: `docs/audits/BEAMLINE_SAFETY_AUDIT.md`.
