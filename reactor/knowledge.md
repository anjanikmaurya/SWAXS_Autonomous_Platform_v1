# Autonomous Synthesis: knowledge

## 1. What the app is for

The Autonomous Synthesis app (port 5108) is the **execution layer** for the
5-pump continuous-flow nanoparticle reactor (Fong et al., J. Chem. Phys. 154,
224201, 2021: Dolomite Mitos P-pumps with LG16 flow sensors). It takes an
already-chosen recipe, sets the reactor temperature (through SPEC or a separate
heater), drives the pumps, triggers the 2D SAXS acquisitions (sample and
background) on the chosen X-ray instrument (beamline 1-5 or the SAXSpoint 700),
and flushes the line between conditions. It does **not** choose recipes or analyse data:
the Analyzer app (port 5107) owns the Bayesian optimizer and writes the
conditions this app runs.

## 2. Where it sits in the pipeline

- **Reads** condition files from the conditions folder
  (`folders.recipes`, default `1D/SAXS/Conditions` under the project root,
  a sibling of `1D/SAXS/Subtracted`). Accepts `*.dat` / `*.txt` from the
  optimizer and `*.json`, oldest first (filename breaks a tie). Recipes can
  also arrive by `POST /api/recipe` or the manual form.
- **Writes** 2D frames via SPEC (or the simulator) into the 2D tree, named
  `{recipe_id}_{sample_tag}` and `{recipe_id}_{bkg_tag}` (defaults `sample`,
  `bkg`). The shared `recipe_id` is how the Background app pairs them. The
  keywords are not free text: the sample keyword must be `sample` or `smp`,
  the background keyword one of `background`, `solvent`, `buffer`, `blank`,
  `empty`, `water`, `bkg`, `bg` (`src/loop_naming.py`). Anything else is
  refused with a message, because the averaging and subtraction apps could
  not tell the two acquisitions apart.
- **Withdrawn conditions**: a condition file the analyzer moves to
  `Conditions/done/` (new campaign, abort, or an expired condition) is dropped
  from the queue, including one staged behind its pre-synthesis blank flush.
  The blank flush itself carries on (solvent only) and ends as a plain flush.
- **Listens** for the `file.averaged` bus event (with a folder watch on
  `folders.averaged_watch`, `1D/SAXS/Averaged`, as backstop) to know the
  measurement for the current recipe is done.
- **Records** each finished run in the manifest under `reactor.runs.<recipe_id>`,
  writes `<project_root>/reactor/feedback/<recipe_id>.done.json` (full record
  plus a `flow_series` delivered-flow trace, sampled every `run.log_interval_s`,
  default 2 s), and emits `reactor.run_complete` (recipe_id, recipe, setpoints,
  measured_flows, started, ended, duration_s, reason, status) for the optimizer.
  A run that never left `arming` produces no record, so the optimizer never
  trains on a synthesis that did not happen.
- A condition file is moved to `folders.processed` (`1D/SAXS/Conditions/done`)
  only when the reactor is **finished** with it (ran, abandoned, or cleared from
  the queue), so a restart re-reads anything still waiting.
- **Notifications**: the reactor sends none. All platform notifications come
  from Autonomous Watch (port 5110); see [NOTIFICATIONS.md](../docs/NOTIFICATIONS.md).

## 3. How to use it

### Page layout

- **Top bar**: **Simulation | Hardware** toggle (switches pumps, X-ray
  instrument and heater together; allowed only when idle, ready or in E-stop,
  with autonomous mode off and no collection running; Hardware asks first), the
  project folder, and a link back to the hub.
- **Left column**: synthesis route (Flow reactor; Liquid handling robot and
  Syringe well plate are placeholders) and the **Pump controls**, visible from
  every tab: **Start**, **Stop → flush**, **Flush now**, **Vent all pumps**,
  **Reset**, **EMERGENCY STOP**. While arming, Start becomes "Start pumps now"
  (skips the wait, asks for confirmation) with the arming progress above it.
- **Tabs**: **Instruments**, **Autonomous setup**, **Live plots**.
- **Activity log**: docked under the tabs, always visible. Errors from the left
  column buttons show on every tab.

### Step by step

1. **Pick the backend.** Simulation (the default) runs simulated pumps,
   temperature and synthetic 2D data. Hardware opens the pump serial ports and
   connects to the chosen instrument (close the Dolomite GUI first).
2. **Instruments tab**, five steps, each card with a ✓ or "to do" chip (the
   operator procedure: `docs/AUTONOMOUS_RUN_STEPS.md` §3):
   - **1 · Setup**: the mode (Simulation | Hardware, the same switch as the top
     bar), the X-ray instrument (Beamline 1-5 or SAXSpoint 700) and the heater
     (through SPEC, separate controller, None). Idle, autonomous off; queued conditions are re-checked for the new setup, and the X-ray instrument never changes while Conditions-folder (Analyser campaign) conditions are queued.
   - **2 · Pumps**: **Tare** (Hardware only: pressure with the air disconnected,
     flow with no flow) and **Limits and calibration (µL/min)**: Min, Max and
     **Cal ×** per pump, then **Apply limits** (saved to `reactor_limits.json`).
   - **3 · X-ray instrument**: Beamline: live bstop and I0, and **Collect now**
     (one test shot, idle only; asks first in Hardware). SAXSpoint: status,
     **Ping**, **Test trigger** (asks first in Hardware), **Send stop**, and folded
     sections for the operator's SAXSdrive steps and what the platform sends.
   - **4 · Heater and temperature**: current vs target with a badge (live,
     simulated, or a placeholder), the heater test, and whether the pumps wait for
     the temperature (temperature arming) or start after a fixed wait (timed).
   - **5 · Readiness checks (go / no-go)**: **Run all checks**, read only (pumps,
     pressure, temperature, I0/bstop, instrument and heater ready). Run it last; it
     says which mode it tested, is cleared when the mode, instrument or heater
     changes, expires after 10 min, and each failed line links to its step
     (`src/reactor/checks.py`).
3. **Autonomous setup tab.** Opens with a summary: **Measuring with**,
   **Heater**, **Checks** ("ready ✓" only when nothing is left to do and step 5
   passed for this setup) and **Change in Instruments**.
   - **1 · Recipe source: conditions folder**: set the watched folder (must
     exist). Persisted in `reactor_settings.json` and reloaded on start.
   - **2 · Timing**: start the pumps "after a fixed wait of N s" (timed) or
     when "reactor reaches temperature"; **Synthesis duration (s)**,
     **Flush rate (µL/min)**, **Flush duration (s)**, **Flush pump**.
   - **3 · Data collection**: Sample keyword, Background keyword, Trigger before
     end (s), and for the beamline Exposure (s per frame), Number of frames, Save
     folder (SPEC). For the SAXSpoint: SAXSdrive address and port, measurement
     time, timeout margin, Local folder or SFTP, the SAXSdrive data folder, **Save
     SAXSpoint settings** (kept until the app restarts; the password is never
     saved) and **Test the data source (read only)**.
   - **4 · Run**: manual recipe (T_reac, F_tot, x_ODE, x_TOP, x_oley) with
     **Add to queue**, and **Run autonomously** (the auto-run toggle).
4. **Live plots tab**: flow rate, chamber pressure, beamline (temperature,
   bstop, I0 with collection markers), and Run status (state, recipe, elapsed,
   flush remaining, delivered volume, queue with a clear button).

### Run lifecycle

States: `idle`, `arming`, `running`, `flushing`, `ready`, `estop`.
Normal path with `background_when: "before"` (shipped): `idle → flushing
(background) → arming → running → flushing → ready`.

- **Arming**: with the SPEC heater, temperature is commanded through SPEC
  (`spec.set_temp_cmd`, `csettemp {T}`) and read back from the `CTEMP` counter,
  or from EPICS when `spec.read_source: "epics"`. A separate heater is commanded
  and read by the app; with heater None nothing is sent (use timed arming).
- **Running**: pumps flow at the recipe setpoints. The sample acquisition fires
  `spec.spec_lead_s` (180 s) before the run end.
- **Ending a run**: the run ends when a new SAXS averaged file for the current
  recipe appears. This is always on: `run.end_on_measurement` is NOT read by the code
  (a no-op kept for old configs), so setting it `false` does not disable it.
  `run.default_duration` (600 s) is the fallback if no measurement arrives;
  Stop also ends the run. With `run.advance_on_new_file: true` the condition
  keeps flowing until the next condition is queued, then flushes and advances,
  but not before `run.min_dwell_s` (60 s) and not before its 2D collection has
  fired.
- **Shot in flight**: a run or flush whose shot is still being taken is held
  (flow unchanged) until the shot returns, and reagents never start while a
  background shot runs. The hold is bounded (the instrument's own timeout plus a
  margin); past it the reactor goes on, logs an error, raises `reactor.safety`
  and marks `shot_overran` in the run record.
- **Background timing** (`spec.background_when`): `"before"` (default) flushes,
  collects the blank on the clean capillary tagged with the **upcoming**
  recipe_id, then runs the synthesis. If the line is already clean from the
  previous post-run flush, the blank uses a short rinse (`flush.blank_rinse_s`,
  30 s) instead of a full flush; cold start or post-abort does a full flush.
  `"after"` collects the blank during the post-run flush.
- **Flush**: the 4 reagent pumps zero and the flush pump runs at `flush.rate`
  for `flush.duration`; new recipes wait until it is done. On completion it
  advances to the next queued recipe **only while auto-run is on**.
- **Ramping**: the reactor does NOT cool between conditions. During the flush it
  ramps to the temperature of the sample the background belongs to (the next
  condition in `"before"` mode; the finished one is held in `"after"` mode), and
  the background is taken only when the setpoint and the reading agree, so
  sample and background are at the same temperature. The flush keeps running
  meanwhile; after `temperature.timeout` the background is taken anyway, with a
  warning. `temperature.cooldown_c` (25 °C) is set only when no condition follows.

### Stopping autonomous mode is a pause, not an abort

Turning **Run autonomously** off never interrupts anything: the current
condition finishes, flushes, and the loop stops at `ready` with the queue kept.
`/api/status` shows `pausing` (stopping after this one) and `paused_with_queue`
(stopped, work waiting). Pausing is the way to change data-collection settings
(see below). A paused flush is a plain clean-out and does not stage the next
blank.

### X-ray instrument and heater (Nov 2026)

Two independent choices on **Instruments → 1 · Setup**, changed only when idle
and autonomous mode off; queued conditions must pass the new setup's checks
(heated ones need a heater), else nothing changes (a change cools the old heater first
and clears the checks); every run record keeps `instrument` and `heater`. The **Simulation | Hardware** switch still makes
everything real or simulated at once.

- **X-ray instrument**: **Beamline 1-5** (SPEC, as before) or **SAXSpoint 700**
  (SAXSdrive Command Interface, trigger only: `ping`, `start` with the postfix
  `<recipe_id>_<keyword>`, `stop` only when you press Send stop). The operator
  builds and starts the Automatic Experiment in SAXSdrive (Trigger sequence
  first); exposure, frames, positions and temperature are set there. After
  `finished` the file with that postfix is copied into `<project>/2D` (SAXSdrive's subfolders kept) from
  a local folder or by SFTP (read only on the SAXSpoint PC). If a measurement
  fails, is canceled or its file does not arrive, autonomous mode pauses and
  nothing else starts until the operator restarts the experiment and Ping
  answers. In Simulation a simulated SAXSdrive answers (`saxspoint.sim_measure_s`).
  The pipeline does not read SAXSpoint (NeXus) files yet.
- **Heater**: **through the beamline (SPEC)** (as before; beamline only),
  **separate controller** (must pass "Test the heater" before a heated run; only
  simulated until its driver exists), or **None** (recipes above
  `heater.room_max_c` are refused at intake, no setpoint is ever sent).
- **Simulation | Hardware** applies to the chosen instrument and heater; it is
  refused while autonomous mode is on, resets their checks, and a separate heater
  cannot go to Hardware until its driver exists. The instrument choice survives a
  restart; auto-run never resumes into a different backend or instrument.
- **Before Start** (summary at the top of Autonomous setup): separate heater
  tested; heater None only with timed arming; SAXSpoint pinged, no fault, data
  folder set, and "Trigger before end" at least the measurement time. Until then
  Start is refused and no condition starts (a blocked start cools down and turns
  autonomous mode off). The defaults add no new check. The step 5 checks are
  shown in the summary but not enforced.
- **Recipe ids** are letters, digits, `_` and `-`, at most 64, and must not
  contain a role word (`sample`, `bkg`, `water`, …), on every instrument.

## 4. Settings and defaults (`reactor/config.yml`)

All flows are µL/min, all times real seconds, temperatures °C, pressure mbar.
There is no time compression on any backend, Simulation included: shorten the
durations themselves for a quick test.

### Recipe to setpoints

A recipe (`T_reac`, `F_tot`, `x_ODE`, `x_TOP`, `x_oley`) becomes:
`ode_dilution = x_ODE·F_tot`, `top = x_TOP·F_tot`, `oleylamine = x_oley·F_tot`,
`pd_top_precursor = (1 − x_ODE − x_TOP − x_oley)·F_tot`, `ode_flush = 0`.

| Key | Default | Meaning |
|---|---|---|
| `pumps.<name>.sensor_min` / `max_flow` | 0 / 1000 (pd_top_precursor, ode_flush), 0 / 50 (oleylamine, top, ode_dilution) | Hard limits per pump |
| `pumps.<name>.max_pressure` | 10000 mbar | Pressure ceiling per pump |
| `pumps.<name>.calibration_factor` | 1.0 | Water-to-fluid correction (live-editable) |
| `pumps.<name>.flowrate_table` / `volume_limit` | unset | Optional calibration table / µL cap per run |
| `bounds` | T_reac 180–300, F_tot 40–120, each x 0–0.3, x_sum_max 0.9 | Recipe validation |
| `safety.T_max` / `F_tot_max` / `per_pump_max` / `max_pressure` | 320 / 150 / 1000 / 10000 | Hard caps |
| `safety.flow_tol` / `bad_flow_s` / `flow_settle_s` | 0.2 / 12 s / 10 s | Flow-health band, hold time, settle grace |
| `safety.flow_fault_estop` / `temp_stale_estop` | false / false | Warn only (true = E-stop) |
| `temperature.tolerance` / `stable_hold` / `timeout` | 2 °C / 5 s / 900 s | Temperature arming gate |
| `temperature.read_interval_s` | 1.0 s | Read rate for temperature, bstop, I0 |
| `temperature.cooldown_c` | 25 °C | Set only when no condition follows (blank = leave as is) |
| `arming.default_mode` / `default_wait_s` | temperature / 120 s | See below |
| `run.default_duration` / `min_dwell_s` | 600 s / 60 s | Fallback run time, minimum dwell |
| `run.advance_on_new_file` | true | Hold condition until the next file arrives |
| `run.resume_auto_run` / `clear_queue_on_restart` | false / false | Restart policy |
| `flush.pump` / `rate` / `duration` / `blank_rinse_s` | ode_dilution / 50 / 1200 s / 30 s | Flush |
| `spec.backend` | mock | Startup backend (UI: Simulation) |
| `spec.exposure_s` / `frames` / `spec_lead_s` | 10 s / 10 / 180 s | 2D acquisition |
| `spec.background_when` | before | Blank before or after its synthesis |
| `spec.read_source` | spec | `spec` counters or `epics` PVs |
| `spec.read_refresh_cmd` / `refresh_min_interval_s` | `ct 0.1` / 0 | Counter refresh before each read |
| `spec.data_dir_from_hub` / `hub_path_map` | true | Follow the hub folder, Windows to Linux prefix swap |
| `spec.mock_data_dir` | blank | Simulation save folder (blank = hub folder) |
| `spec.simulator.*` | enabled | Synthetic 2D frames, Simulation only |
| `instrument.measure` / `heater` | beamline / instrument | Startup instrument and heater (a choice saved for the project wins) |
| `heater.room_max_c` / `max_setpoint_c` | 40 °C / `safety.T_max` | Heater None limit; separate heater setpoint ceiling (refused above, never clamped) |
| `saxspoint.host` / `port` | 192.168.100.1 / 12345 | SAXSdrive Command Interface |
| `saxspoint.expected_measure_s` / `measure_margin_s` / `sim_measure_s` | 300 / 120 / 20 s | Measurement time, our timeout margin, simulated measurement |
| `saxspoint.transfer.mode` / `settle_s` / `arrive_timeout_s` | local / 3 s / 120 s | How files reach `2D` |
| `poll_interval` | 3.0 s | Conditions folder polling |

### Arming modes

`arming.default_mode` accepts only `"temperature"` or `"timed"`:

- **temperature**: wait until the reactor reaches and holds `T_reac`. Needs a
  live temperature reading; without one every condition waits out
  `temperature.timeout` (900 s) and is abandoned. The app warns at the start of
  arming if the reading is not live.
- **timed**: wait `arming.default_wait_s` (120 s), then start the pumps
  regardless of temperature. Use when no thermocouple is wired to this machine.

The shipped default is `temperature`. A recipe may override with `arm_mode` /
`arm_wait_s`. Any other value (including `"ramp"`) is rejected at intake.

### Flush pump

The configured flush pump is `ode_dilution` (same ODE line) while `ode_flush` is
down; switch it in Timing. A reagent pump used for flushing is capped at its own
`max_flow` (50 µL/min for ode_dilution). Changing the flush pump during a flush
applies from the next flush.

### Which value is in force

- Conditions folder: `reactor_settings.json` (project root) wins over YAML.
- Pump limits and calibration: `reactor_limits.json` (project root) wins over YAML.
- Run settings (arm mode, wait, synthesis duration, flush rate/duration/pump)
  and data-collection settings (exposure, frames, trigger, keywords, save
  folder) are saved in `.swaxs_state/` and restored on restart if under 48 h
  old. A banner says whether they were restored or lost (back on config
  defaults). A blank field is ignored, not reset.
- The backend toggle is session-only; set `SWAXS_REACTOR_BACKEND=real` to start
  in Hardware mode. The instrument and heater choice is kept in `.swaxs_state/`
  (up to 30 days) and restored; auto-run is never resumed into a different
  backend or instrument.
- SAXSpoint settings saved in the app last until the app restarts; permanent
  values go in `reactor/config.yml` `saxspoint:`.
- Switching project starts from the config defaults, then loads that project's
  saved settings; it is refused unless idle with autonomous mode off.

## 5. Safety notes

- **Hard limits are not clamped.** A recipe whose setpoint for any pump is above
  `max_flow`, or nonzero but below `sensor_min`, is rejected and nothing is sent.
  Bounds and safety caps are checked at submit; a runtime breach (temperature,
  pressure, flow caps, `volume_limit`) trips the E-stop.
- **The flush is supervised** too: flow faults warn (or E-stop with
  `safety.flow_fault_estop`), a pump that should be idle but keeps flowing for
  `bad_flow_s` warns, and one that exceeds its `volume_limit` while idle E-stops.
- **EMERGENCY STOP** idles every pump at once and latches state `estop`;
  only **Reset** clears it (a backend switch does not). A run in progress is
  closed on the record as E-stopped and its condition file retired, so it does
  not run again after a restart. The heater stays at its setpoint; the
  temperature is still watched and alerted on. **Vent all pumps** releases pressure from any state
  but does not clear an E-stop. **Stop → flush** ends the run and flushes.
- **Auto-run is not resumed after a restart** (`run.resume_auto_run: false`): a
  power blip must not start reagents into a hot reactor unattended. The app
  reports that auto-run was on and waits for a deliberate Start.
- **Data-collection settings are frozen** while auto-run is on or the state is
  arming, running or flushing (`POST /api/spec_settings` returns 409 and the
  fields grey out). Changing them mid-campaign would make conditions
  incomparable. `exposure_s <= 0` is always refused (it writes blank frames).
- **`ct 0.1` may open the fast shutter.** With `read_source: "spec"` it runs on
  every read. Before an unattended run, run `sauto off` in SPEC, use
  `read_source: "epics"`, or blank `read_refresh_cmd`. With `"spec"`, reads also
  pause during each collection.
- The simulator exists only in the mock backend: Hardware mode can never write
  synthetic data.
- When the hub stops the app it first calls `/api/shutdown` to idle the pumps,
  cool a separate heater and release SPEC; after that every POST answers 503.
- A POST from another site (Origin or Referer not this machine) is refused.
- **SAXSpoint**: only `ping`, `start`, `stop`; `stop` only on **Send stop**. A
  failed, canceled or missing measurement pauses autonomous mode
  (`docs/SAXSPOINT_COMMANDS.md`).

## 6. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Condition sits in arming, then abandoned after 900 s | Temperature arming with no live reading. Check the temperature badge and **Run all checks**; use timed arming if no thermocouple is wired. |
| Recipe rejected at intake | A pump setpoint outside `[sensor_min, max_flow]`, out-of-bounds recipe, or a bad `arm_mode`. The log names the field. |
| Data-collection fields greyed out | Auto-run is on or a run is active. Turn **Run autonomously** off, let the condition finish, edit, re-arm. |
| Queue not advancing after flush | Auto-run is off (paused with queue). Press **Run autonomously** or **Start**. |
| Can't switch Simulation/Hardware | Only allowed when idle, ready or estop, with autonomous mode off and no collection running. A separate heater is refused in Hardware (no driver yet). |
| Start refused, "Before Start: …" | The setup is not ready: see the summary on Autonomous setup and §3 "Before Start". |
| SAXSpoint: no pong | The operator must start the Automatic Experiment (Trigger sequence first); check `saxspoint.host` / `port` and the network. |
| SAXSpoint paused autonomous mode | A measurement failed or its file did not arrive. Operator restarts the experiment, **Ping**, then **Run autonomously**. |
| Run or flush "end held" | A shot is still being taken; normal. Raise "Trigger before end" if it happens every time. |
| Temperature / bstop frozen during a collection | Expected with `read_source: "spec"`; use `"epics"` (test PVs with `tools/beamline_epics_test.py`). |
| Wrong save folder on the rig | Check `spec.hub_path_map` prefixes, or set **Save folder (SPEC)**. |
| Did a condition actually collect? | `logs/reactor.log` has a simulator line per acquisition (frames written, peak counts, non-zero pixels) and all warnings/errors from the run. |

More: [REACTOR_SETUP.md](../docs/REACTOR_SETUP.md),
[REACTOR_HARDWARE_SETUP.md](../docs/REACTOR_HARDWARE_SETUP.md),
[BEAMLINE_TESTING.md](../tools/BEAMLINE_TESTING.md),
[PRE_BEAMTIME_READINESS.md](../docs/audits/PRE_BEAMTIME_READINESS.md).
Hardware mode needs `pip install -r requirements-hardware.txt` (pyserial,
pyepics). The real pump call sites are marked `⟵ REAL DRIVER` in
`src/reactor/hardware.py`; pumps are matched by serial number, COM port is the
fallback.

## 7. API routes

| Route | Purpose |
|---|---|
| `GET /api/health`, `GET /api/status`, `GET /api/stream` | Health, full status, SSE log + status |
| `GET /api/config`, `GET /api/project`, `POST /api/set_project` | Config and project folder |
| `GET /api/restart_notice` | Whether settings were restored or lost on restart |
| `GET/POST /api/recipes_folder` | Conditions folder |
| `GET/POST /api/pumps` | Pump limits and calibration |
| `POST /api/recipe` | Submit a recipe (JSON) |
| `POST /api/start`, `/api/start_now`, `/api/abort` | Start, skip arming wait, stop and flush |
| `POST /api/estop`, `/api/reset`, `/api/vent` | E-stop, clear, vent all pumps |
| `POST /api/flush` | Flush now (idle or ready only) |
| `POST /api/auto_run`, `/api/queue/clear` | Auto-run on/off, clear queue (files go to `done/`) |
| `POST /api/spec_settings`, `/api/run_settings` | Data-collection and run settings |
| `POST /api/collect_now`, `/api/tare` | Test acquisition, tare pumps |
| `POST /api/backend` | `{"backend": "mock"}` (Simulation) or `"real"` (Hardware) |
| `GET /api/checks`, `POST /api/checks/run` | Read-only hardware checklist |
| `GET/POST /api/instruments` | X-ray instrument, heater, SAXSpoint settings (idle, autonomous off; the queue is re-checked) |
| `POST /api/instruments/test_heater` | Read-only heater test |
| `POST /api/saxspoint/ping`, `/api/saxspoint/stop`, `/api/saxspoint/transfer_test` | SAXSdrive ping, send stop (asks first), list the data folder |
| `POST /api/shutdown` | Make safe before exit (local only, called by the hub) |
