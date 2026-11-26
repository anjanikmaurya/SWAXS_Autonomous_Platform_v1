# Autonomous Synthesis (reactor app): software setup

**What this is for.** Installing, configuring and first-running the Autonomous
Synthesis app (port **5108**), which drives the five-pump flow reactor, the heater
and one X-ray instrument: the SPEC beamline 1-5 (temperature, shutter, 2D
collection) or the lab SAXSpoint 700 (trigger only). Related docs:

- the physical rig (pumps, temperature, beamline wiring):
  [REACTOR_HARDWARE_SETUP.md](REACTOR_HARDWARE_SETUP.md)
- pump flow calibration: [PUMP_FLOW_CALIBRATION.md](PUMP_FLOW_CALIBRATION.md)
- bench tests for the beamline link: [tools/BEAMLINE_TESTING.md](../tools/BEAMLINE_TESTING.md)
- the SAXSpoint 700 (commands, data copy, bring-up):
  [SAXSPOINT_COMMANDS.md](SAXSPOINT_COMMANDS.md)
- running a campaign, including the Instruments tab step by step:
  [AUTONOMOUS_RUN_STEPS.md](AUTONOMOUS_RUN_STEPS.md)
- where things are in the code: [REACTOR_MAP.md](REACTOR_MAP.md)

---

## 1. Install

Install the platform as in [QUICKSTART.md](../QUICKSTART.md) (Python 3.10 or newer,
`pip install -r requirements-core.txt`). That is enough for **Simulation**, which
needs no hardware at all.

For the **real rig** also install:

```bash
pip install -r requirements-hardware.txt   # pyserial (pumps) + pyepics (EPICS reads)
```

Real hardware also needs USB access to the Mitos pumps and network access to the
X-ray instrument: the SPEC bServer (default `http://127.0.0.1:18085/SIS/`) or the
SAXSpoint PC's SAXSdrive Command Interface (default `192.168.100.1:12345`; this PC
needs a fixed IP in `192.168.100.x`, see
[manuals/SAXSpoint700/README.md](../manuals/SAXSpoint700/README.md)). SFTP from the
SAXSpoint PC uses `paramiko`, already in `requirements-core.txt`.

## 2. Simulation and Hardware

The app talks to the **pumps**, the **X-ray instrument** and the **heater**, and one
toggle in its top bar (also on Instruments, step 1) covers all of them:

- **Simulation** (backend `mock`): simulated pumps and temperature, and a simulated
  instrument (synthetic 2D frames for the beamline,
  [SIMULATED_2D_DATA.md](SIMULATED_2D_DATA.md); a simulated SAXSdrive for the
  SAXSpoint). The default.
- **Hardware** (backend `real`): the real pumps, instrument and heater.

The toggle is locked while a run is in progress **and while autonomous mode is on**
(a campaign must not switch data source between two conditions). The startup
backend comes from the environment variable `SWAXS_REACTOR_BACKEND` (`mock`, the
default, or `real`); the toggle choice does not survive an app restart, so check it
after every restart. Every run record notes which backend produced it. The X-ray
instrument and heater choice does survive a restart; if auto-run was on before a
restart in a different setup (e.g. Hardware, now Simulation), it is never resumed.
Switching the toggle resets the instrument and heater checks: run them again.

**When to use which.** Simulation for learning the app, rehearsing a campaign and
testing settings (nothing moves, no X-rays). Hardware only with the rig connected,
the Dolomite GUI closed and the beamline staff (or the SAXSpoint operator) informed:
switch while idle with autonomous off (the app asks first), then work through the
Instruments tab, steps 1 to 5
([AUTONOMOUS_RUN_STEPS.md](AUTONOMOUS_RUN_STEPS.md) §3). In Hardware, **Start**,
**Run autonomously**, **Collect now** and **Test trigger** each ask first.

Switching the toggle does **not** re-read `reactor/config.yml`. After editing that
file, restart the app.

**X-ray instrument and heater** are two more choices, on **Instruments → 1 ·
Setup**, changed only when idle and with autonomous mode off; queued conditions are
re-checked for the new setup and the change is refused if one cannot run there.
The X-ray instrument is never changed while conditions from the Conditions folder
(the Analyser campaign) are queued: one campaign learns from one instrument; the
Analyser also holds results from another instrument and pauses:

| Choice | Options (config value) | Notes |
|---|---|---|
| X-ray instrument (`instrument.measure`) | **Beamline 1-5** (`beamline`, default), **SAXSpoint 700** (`saxspoint`) | SAXSpoint is trigger only: [SAXSPOINT_COMMANDS.md](SAXSPOINT_COMMANDS.md) |
| Heater (`instrument.heater`) | **Through the beamline (SPEC)** (`instrument`, default), **Separate controller** (`separate`), **None** (`none`) | SPEC only with the beamline. A separate heater is simulated only: Hardware refuses it until its driver exists (`manuals/Heater_controller/`). None refuses recipes above `heater.room_max_c` and needs timed arming. |

The defaults behave exactly as before the choice existed. The choice is saved per
project (`.swaxs_state/`) and survives a restart; a change cools the old heater
first and clears the checks.

## 3. Configure `reactor/config.yml`

Everything rig-specific lives in this file, each key with a comment. The parts to
check:

- **`pumps`**: one entry per pump. Matched by `serial` first (portable across PCs,
  COM numbers change), with `address` (COM/tty) as fallback; map them with
  `tools/map_pumps.py`. `sensor_min` / `max_flow` are hard limits from the installed
  LG16 sensor: a recipe whose setpoint for a pump is nonzero but below `sensor_min`,
  or above `max_flow`, is rejected, never clamped.
  **The shipped config has `sensor_min: 0.0` on every pump, and on Hardware the app
  refuses to open the pump ports until each one is set to the sensor's real
  minimum.** Optional per pump: `calibration_factor`, `flowrate_table`,
  `volume_limit`, `max_pressure` (mbar).
- **`bounds`** / **`safety`**: allowed recipe ranges and absolute caps (`T_max`,
  `F_tot_max`, `per_pump_max`, `max_pressure`). A breach is rejected when the recipe
  is submitted and trips the E-stop during a run. `safety.flow_fault_estop: false`
  (shipped) means a pump that stays off its setpoint warns instead of E-stopping.
- **`temperature`**: `tolerance` (2 °C), `read_interval_s` (1 s) and `cooldown_c`
  (25 °C: set only when no condition follows; `null` leaves it as is). Between
  conditions the flush **ramps** to the temperature of the sample its background
  pairs with (the next condition in `before` mode, the finished one in `after`
  mode), and the background fires only when the setpoint and the reading agree
  (at most `timeout` s, then it fires with a warning).
- **`arming`**: `default_mode` is `temperature` (shipped: wait until the reactor is
  at temperature) or `timed` (wait `default_wait_s`, 120 s). These are the only two
  modes; a condition file with any other `arm_mode` is rejected.
- **`flush`**: `rate` (50 µL/min), `duration` (1200 s = 20 min), `blank_rinse_s`
  (30 s) and `pump` (shipped: `ode_dilution`, a reagent pump capped at 50 µL/min;
  switch to `ode_flush` when the dedicated line works). All but `blank_rinse_s` can
  be changed in the app.
- **`spec`** (beamline):
  - `base_url` (bServer), `enabled` (false = run the loop with no 2D collection)
  - `read_source`: `"spec"` (shipped; counters, refreshed with `read_refresh_cmd:
    "ct 0.1"`) or `"epics"` (recommended; keeps reading during a collection, uses
    `epics_pvs` and `epics_ca_addr_list`). See §6.
  - `temp_counter: CTEMP`, `i0_counter`, `bstop_counter` (only for `"spec"`);
    `read_during_collect` (keep polling counters during a collection, only if the
    bServer allows it); `refresh_min_interval_s` (minimum gap between `ct` refreshes)
  - `set_temp_cmd: "csettemp {T}"`, `open_shutter_cmd`, `close_shutter_cmd`
  - `macro_file` (the **flat** `reactor/macros/Singlesnapshot.flat.template.txt`) and
    `collect_mode: commands`
  - `data_dir`: the Linux folder SPEC saves to (the pipeline's 2D base);
    `data_dir_from_hub` + `hub_path_map` translate the hub's Windows project path
    (`X:\bl1-5`) to the Linux one (`/msd_data/checkout/bl1-5`). Confirm both prefixes
    on the rig.
  - `spec_lead_s`, `exposure_s`, `frames`, `sample_tag`, `bkg_tag` (the app's Data
    collection fields)
  - `background_when`: `"before"` (shipped: blank on the clean capillary before each
    synthesis) or `"after"`
  - `mock_data_dir` and `simulator.*`: Simulation only
- **`instrument`**: the startup choice, `measure` (`beamline` | `saxspoint`) and
  `heater` (`instrument` | `separate` | `none`). A choice saved for the project
  wins.
- **`heater`** (the separate controller): `driver` (empty: no real driver yet),
  `room_max_c` (40 °C: with heater None, recipes above it are refused), optional
  `max_setpoint_c` (default `safety.T_max`; a setpoint above it is refused, never
  clamped) and `sim_ramp_c_per_s`.
- **`saxspoint`**: `host` / `port` (`192.168.100.1` / `12345`), `connect_timeout_s`,
  `expected_measure_s` (300 s, how long the operator's sequences take) and
  `measure_margin_s` (120 s; our timeout is their sum), `sim_measure_s` (20 s,
  Simulation), and `transfer:` (`mode` `local` | `sftp`, `source_dir`, `settle_s`,
  `arrive_timeout_s`, and for SFTP `host`, `port`, `username`, `key_path`). The
  same fields are on **Autonomous setup → 3 · Data collection** when the SAXSpoint
  is chosen; values saved there last until the app restarts (the SFTP password is
  never saved), so put permanent values here.
- **`run`**: `default_duration`, `resume_auto_run: false` (Run autonomously is not
  switched back on after a restart), `clear_queue_on_restart: false` (the queue in
  the conditions folder is kept across restarts, so the reactor and the analyser can
  be started in either order).
- **`folders`**: `recipes: 1D/SAXS/Conditions` (the watched conditions folder; it
  can also be changed in the app), relative to the project folder.

Pump limits and `Cal ×` set in the app are saved to
`<project>/reactor_limits.json` (only when a project folder is selected) and
override the values in `config.yml` from then on.

## 4. Run

Start the platform with the launcher (`./start_platform.sh` or
`start_platform.bat`), choose the project folder in the hub, then press **Start**
and **Open** on the **Autonomous Synthesis** card. The hub passes the project folder
to the app and stops it when the hub closes.

For development you can start it alone, with the environment activated:

```bash
python reactor/app.py                              # http://localhost:5108
SWAXS_REACTOR_BACKEND=real python reactor/app.py   # start on Hardware
```

## 5. First-run checklist

1. The app opens at http://localhost:5108 and the top-bar toggle shows the mode you
   expect.
2. **Instruments** tab, steps 1 to 5 in order (Setup, Pumps, X-ray instrument,
   Heater and temperature, Readiness checks); each card shows ✓ when done. The
   procedure is in [AUTONOMOUS_RUN_STEPS.md](AUTONOMOUS_RUN_STEPS.md) §3.
3. **In Simulation:** queue a recipe (**Autonomous setup**, step 4, **Add to
   queue**) and press **Start** in the left column. With `background_when:
   "before"` the sequence is flush → background shot → arm → synthesis → sample
   shot → flush. The first thing you see is a full flush (20 min at the shipped
   duration), not arming: the app has not hung. Shorten **Flush duration** for a
   quick test.
4. **On the rig:** bench-test the instrument first: the beamline with the app
   stopped ([tools/BEAMLINE_TESTING.md](../tools/BEAMLINE_TESTING.md)), or the
   SAXSpoint with `tools/saxspoint_ping.py` and `tools/saxspoint_trigger_test.py`
   ([SAXSPOINT_COMMANDS.md](SAXSPOINT_COMMANDS.md)). Then take one test shot from
   the app (Instruments, step 3: **Collect now**, or **Test trigger**).
5. The new file is under `<project>/2D/SAXS`. Beamline `.raw` frames are reduced;
   SAXSpoint NeXus files are copied there but the pipeline does not read them yet.

## 6. Safety notes (Hardware)

- **Stop** and **EMERGENCY STOP** act on the **pumps only** and never interrupt an
  X-ray collection in progress.
- **E-stop also turns Run autonomously off**, so the folder watcher cannot restart
  the rig into an unresolved fault. Clear the fault, press **Reset**, then switch
  **Run autonomously** on again deliberately.
- **Start pumps now** (skipping the arming wait) asks for confirmation and shows the
  current and target temperature.
- **With `read_source: "spec"` the over-temperature interlock has no fresh reading
  during every acquisition.** A collection holds the SPEC link, so temperature, I₀
  and bstop stop updating for the whole shot (10 s × 10 frames = 100 s) and the live
  plot freezes for that window; the app logs it once per run. Fix: `read_source:
  "epics"` (verify the PVs with `tools/beamline_epics_test.py`), or
  `read_during_collect: true` if the bServer tolerates counter reads mid-scan.
- `ct 0.1` obeys SPEC's `sauto` and may open the shutter. Run `sauto off` in SPEC,
  or use `read_source: "epics"`, which never counts. See
  [audits/PRE_BEAMTIME_READINESS.md](audits/PRE_BEAMTIME_READINESS.md).
- With `read_source: "spec"`, the app holds SPEC remote control while it is open on
  Hardware. Stop the app or switch to Simulation to hand control back. Stopping the
  app idles the pumps, closes the shutter and releases SPEC control.
- Run **one SPEC client at a time**: do not run the bench tools against the real
  beamline while the app is on Hardware.
- **SAXSpoint:** the platform sends only `ping`, `start` and (when you press **Send
  stop**) `stop`; it never sends `stop` by itself. A failed, canceled or missing
  measurement pauses autonomous mode (`reactor.safety`) until the operator restarts
  the Automatic Experiment and **Ping** answers again.
- Shutting the app down also cools a separate heater to `temperature.cooldown_c`;
  the SPEC heater is left to the beamline.
- Every command sent to an instrument:
  [audits/BEAMLINE_SAFETY_AUDIT.md](audits/BEAMLINE_SAFETY_AUDIT.md) (SPEC) and
  [SAXSPOINT_COMMANDS.md](SAXSPOINT_COMMANDS.md) (SAXSpoint).
