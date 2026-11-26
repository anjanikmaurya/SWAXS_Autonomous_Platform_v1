# Starting an autonomous measurement: operator steps

**What this is for.** The order of operations for a closed-loop run at the
beamline: the reactor makes a sample, SPEC collects it, the data apps reduce,
average and subtract it, the Autonomous Analyser fits it and proposes the next
recipe, and the reactor runs that. Follow the steps in order. §3 is the reference
for the reactor's **Instruments** tab; the other reactor docs point here.

**SAXSpoint 700 instead of the beamline?** The reactor side (§3) works the same,
with the SAXSpoint lines below. The pipeline does not read SAXSpoint (NeXus) files
yet, so a closed loop gets no results: today the SAXSpoint path is for testing the
reactor and the trigger, not for a campaign.

Want to rehearse first with no beam? The same steps work in **Simulation**; see
[SIMULATED_2D_DATA.md](SIMULATED_2D_DATA.md). For the final go/no-go list, see
[audits/PRE_BEAMTIME_READINESS.md](audits/PRE_BEAMTIME_READINESS.md).

**Several stages are manual to start.** The reactor's conditions watcher and the
analyser's folder watcher start by themselves; the reduction, averaging and
subtraction monitors and the optimiser campaign do not. If any one of them is off,
the loop stalls at that stage. Every app also starts fresh after a stop or hub
restart: monitors do not resume and the campaign is not resumed (export
`SWAXS_RESUME=1` before launching to opt back into resuming). Reactor pump limits,
the conditions folder and the reactor's run and data-collection settings are kept.

---

## 0. Hardware and beamline (before any software)

1. Pumps powered, USB connected, lines primed, no leaks.
2. Flow cell mounted at the sample position; beam ready; hutch searched.
3. bServer (`pySSRL-bServer`) running on the control PC.
4. Temperature controller in remote/SPEC mode.
5. The beamline link bench-tested with the reactor app stopped:
   [tools/BEAMLINE_TESTING.md](../tools/BEAMLINE_TESTING.md).

SAXSpoint instead of items 3 to 5: the operator builds and starts the Automatic
Experiment in SAXSdrive (Trigger sequence first), and `tools/saxspoint_ping.py`
answers ([SAXSPOINT_COMMANDS.md](SAXSPOINT_COMMANDS.md), bring-up order). The
SAXSpoint cannot heat the reactor through its trigger: choose a separate heater or
None in §3.

## 1. Launch the platform

1. Start the hub with the launcher, `./start_platform.sh` (macOS/Linux) or
   `start_platform.bat` (Windows), and open **http://localhost:5100**.
2. **Choose the project folder** in the hub's top bar (the experiment folder with
   `2D/`, `poni/` and `config.yml`) and type your name in **Operator**.
3. Start the apps you need: **Geometry Calibration** (5101, only if the `.poni`
   files still have to be made), **Reduction & Correction** (5102),
   **Visualisation & Average** (5103), **Background Subtraction** (5104),
   **Autonomous Analyser** (5107), **Autonomous Synthesis** (5108) and
   **Autonomous Watch** (5110). Quality Gate (5105) and Guinier (5109) are
   optional.
4. Open each app and check it shows the right project folder. If one shows a
   blank or wrong folder (it can happen when a network drive mounts late), choose
   the folder again in the hub. Check Autonomous Synthesis and Autonomous Analyser
   in particular.

## 2. Check the project config

1. `<project>/config.yml` → `data_directory` is `<project>/2D`. Reduction writes
   its `1D/` tree next to `data_directory`, so a leftover value pointing elsewhere
   sends every output away from the other apps.
2. `poni/` holds the `.poni` and mask files that `config.yml` names.

## 3. Reactor and beamline setup (Autonomous Synthesis, 5108)

**Instruments** tab, five cards in order; each shows ✓ when its step is done.

1. **1 · Setup**: **Mode** Simulation | Hardware (the same switch as the top bar;
   Hardware asks first), the **X-ray instrument** (**Beamline 1-5** or **SAXSpoint
   700**) and the **Heater** (**Through the beamline (SPEC)**, **Separate
   controller** or **None**). Changeable only when idle and with
   autonomous mode off; queued conditions are re-checked for the new setup, and the X-ray
   instrument does not change while Analyser conditions are queued (Pause or Abort
   the campaign first: one campaign, one instrument); a change clears the checks. Hardware refuses a separate
   heater until its driver exists.
2. **2 · Pumps**: **Tare** per pump (**Pressure** with the air disconnected,
   **Flow** with no flow through the sensor, or **Both**; Hardware, idle only), then
   **Limits and calibration (µL/min)**: Min, Max and **Cal ×**, **Apply limits**.
   See [PUMP_FLOW_CALIBRATION.md](PUMP_FLOW_CALIBRATION.md).
3. **3 · X-ray instrument**:
   - Beamline: bstop and I₀ are updating; **Collect now** takes one test shot
     (idle only, asks first in Hardware; see §4). Check the activity log shows
     the SPEC save folder (`SPEC data_dir → /msd_data/…`) pointing at your
     project's `2D/SAXS`. If the `hub_path_map` prefixes in `reactor/config.yml`
     are wrong, it stays at the shipped `/msd_data/.../Auto_Test` and SPEC writes
     where nothing is reduced.
   - SAXSpoint: **Ping (read only)** must answer (the operator starts the
     Automatic Experiment first; the folded "operator's steps" list it); **Test
     trigger (idle only)** sends one `start`; **Send stop** ends the operator's
     experiment and is needed only to finish.
4. **4 · Heater and temperature**: current vs target with its source badge (live,
   simulated, or a placeholder). With a separate controller press **Test the
   heater (read only)**: it must pass before a heated run. With None, only
   room-temperature recipes (up to `heater.room_max_c`, 40 °C) run.
5. **5 · Readiness checks (go / no-go)**: **Run all checks**, last. Read only:
   pumps connected and answering, pressure, live temperature, I₀/bstop (beamline
   only), instrument and heater ready. It names the mode it tested; results clear
   when the mode, instrument or heater changes and expire after 10 min. A failed
   line links to its step.

Then **Autonomous setup**, which opens with a summary (**Measuring with**,
**Heater**, **Checks**; "ready ✓" only when nothing is left to do and step 5
passed for this setup):

6. **2 · Timing**: when to start the pumps (**after a fixed wait** or when the
   **reactor reaches temperature**; heater None needs the fixed wait),
   **Synthesis duration**, **Flush rate**, **Flush duration** and **Flush pump**
   (shipped: `ode_dilution`).
7. **3 · Data collection**: **Sample keyword** (`sample`), **Background keyword**
   (`bkg`), **Trigger before end**, and
   - Beamline: **Exposure**, **Number of frames** and **Save folder (SPEC)** (filled
     from the hub folder). Trigger before end longer than frames × exposure.
   - SAXSpoint: SAXSdrive address and port, **Measurement time of the experiment**,
     **Our timeout margin**, how files reach `2D/SAXS` (**Local folder** or
     **SFTP**) and the SAXSdrive data folder, then **Save SAXSpoint settings** and
     **Test the data source (read only)**. Trigger before end at least the
     measurement time. Exposure and frames are set in SAXSdrive.

No condition starts (**Start** and **Run autonomously** say why) while the setup
still has something to do (separate heater not tested; heater None with
temperature arming; SAXSpoint not pinged, faulted, without a data folder, or with
Trigger before end shorter than the measurement). Step 5 itself is your go / no-go:
the app shows it in the summary but does not enforce it.

### `reactor/config.yml` settings that change how the run behaves

Not in the UI; check them before the first cycle.

| Key | Shipped | Why it matters |
|---|---|---|
| `spec.read_source` | `"spec"` | With `"spec"`, temperature, I₀ and bstop stop updating for the whole of every collection (10 s × 10 frames = 100 s with no fresh temperature for the over-temperature interlock). `"epics"` keeps reading; verify the PVs with `tools/beamline_epics_test.py` first. |
| `spec.background_when` | `"before"` | Physical order of each cycle, see §7. `"after"` is the older order. |
| `run.resume_auto_run` | `false` | **Run autonomously** is not switched back on after an app restart, because that would move pumps unattended. Turn it on by hand. |
| `temperature.cooldown_c` | `25.0` | Set only when no condition follows (queue empty, paused, Stop). Between conditions the flush ramps to the next condition's temperature, and the background waits until the reactor is there, so sample and background are measured at the same temperature. |

**Target Runs.** Each campaign is a Target Run tagged `Run1`, `Run2`, … (one more
than the highest on disk). The tag is the start of every `recipe_id` (`Run3_r001`,
…) and so of every 2D file name, which makes each dataset traceable to its
conditions. **Abort** in the analyser ends the campaign; the next **Start
campaign** is a new Target Run.

**Notifications.** Set up Slack in Autonomous Watch before an overnight run:
[NOTIFICATIONS.md](NOTIFICATIONS.md).

## 4. Single-shot dry pass (always do this first)

1. Autonomous Synthesis → **Instruments**, step 3 → **Collect now** as *sample*
   (SAXSpoint: **Test trigger**).
2. A `.raw` appears under `<project>/2D/SAXS/` (SAXSpoint: its NeXus file is
   copied there; the rest of this pass needs beamline data).
3. Start the monitors (step 5) or run each app once by hand, and follow the shot:
   `2D/SAXS` → `1D/SAXS/Reduction` → `Averaged` → `Subtracted`.
4. The analyser fits the subtracted file and the **size is physical, not 10× off**
   (that confirms the q-unit path).

## 5. Start the pipeline monitors (they do not start by themselves)

1. **Reduction & Correction** → **Run & monitor** tab → switch on **Watch for new
   files** (checks `2D/` every 10 s by default).
2. **Visualisation & Average** → **Auto-Average** tab → set **Frames per average
   (N)** to the reactor's **Number of frames**, then **Start auto-averaging**. The
   field defaults to 30 and the reactor to 10 frames; with N larger than the frames
   per acquisition no average is ever written (the log warns).
3. **Background Subtraction** → **Auto-Subtract** tab → sample and background
   keywords, scale method, and the trim/rebin q-range (default 0.3 to 6.0 nm⁻¹,
   549 points) → **Start auto-subtraction**.
4. Optional: **Quality Gate** → **Start grading**.

## 6. Start the optimiser campaign (Autonomous Analyser, 5107)

1. **Setup** tab: check the watched **Folder** (`1D/SAXS/Subtracted`), set **Target
   diameter (nm)** and **Tolerance ± (nm)**, **Max PDI** and **Max experiments**,
   and confirm the parameter bounds match your chemistry.
2. **Start campaign.** The analyser fits each new subtracted profile and writes the
   next condition into `1D/SAXS/Conditions/`.
3. **Quality gate.** If the Quality Gate is running and putting profiles in
   `Subtracted/Good/`, the analyser fits only those. If `Good/` is empty or missing,
   it fits every subtracted profile, and a bad subtraction (wrong pairing, wrong
   background) still reaches the campaign. Low-confidence fits enter the optimiser
   as noisy observations rather than being dropped. Watch the first few conditions.

## 7. Launch the autonomous run (Autonomous Synthesis)

1. **Autonomous setup**, step 4 → **Run autonomously**. The reactor runs each
   condition file in `1D/SAXS/Conditions/`, oldest first. The campaign wrote the
   first one at **Start campaign**; you can also queue one by hand with **Add to
   queue**.
2. Watch the **first full cycle** before leaving. With `background_when: "before"`
   the order is:

   ```
   flush → background shot (clean capillary, tagged with the UPCOMING recipe_id)
        → arm → synthesis → sample shot
        → reduce → average → subtract → analyser fit
        → next condition queued → reactor runs it
   ```

   The sample and its background share one `recipe_id`, which is how Background
   Subtraction pairs them. A run or flush whose shot is still being taken is held
   (flow unchanged) until the shot returns, so reagents never reach a background
   and flush solvent is never measured as a sample; an overrun is logged and
   raised as `reactor.safety`. After the first cycle the pre-synthesis flush is a short
   solvent rinse (`flush.blank_rinse_s`, 30 s), because the line is already clean.
   With `background_when: "after"` the blank is collected during the post-synthesis
   flush instead (arm → synthesis → sample shot → flush → background shot).

## 8. During the run and stopping

- **Pause:** turn **Run autonomously** off. The current condition finishes and
  flushes, then the reactor waits with the queue kept. This is when beamline
  settings (exposure, frames, trigger before end) can be changed; they apply when
  you turn it back on.
- **No more new conditions:** **Pause** in the Analyser (Setup tab, next to
  Start). The queued conditions still run and their results are recorded, so the
  reactor queue runs empty (e.g. before switching the X-ray instrument). **Abort**
  there ends the campaign and withdraws the queued conditions (NOT RUN).
- **End the current run early:** **Stop → flush**.
- **Stop / EMERGENCY STOP** act on the pumps only and never interrupt an X-ray
  collection in progress. An E-stop also turns **Run autonomously** off: after
  clearing the fault, press **Reset**, then switch **Run autonomously** on again.
- **At the end:** stop the reactor app (from the hub) to idle the pumps, close the
  shutter and hand SPEC control back to beamline staff (a separate heater is
  cooled to `temperature.cooldown_c`). An E-stop leaves the heater at its setpoint
  (the temperature is still watched); cool it by hand (SPEC: `csettemp <ambient>`).

---

## Won't-start checklist

- **Start refused, or autonomous mode paused itself?** The summary at the top of
  Autonomous setup and the activity log say what is left (§3). After a SAXSpoint
  failure the operator restarts the Automatic Experiment, then **Ping**, then
  **Run autonomously** again.
- **Nothing reducing?** Reduction's **Watch for new files** is off,
  `data_directory` is not `<project>/2D`, or SPEC writes to a different `2D/SAXS`.
- **Nothing averaging?** **Frames per average (N)** is larger than the reactor's
  **Number of frames**, or the monitor is not started.
- **Nothing subtracting?** The monitor is not started, or the keywords are wrong.
- **Optimiser not advancing?** Campaign not started, the analyser and reactor are
  on different project folders (choose the folder again in the hub), or bad
  subtractions are feeding it.
- **Sizes 10× off?** A q-unit problem. The analyser converts Å⁻¹ to nm⁻¹ itself,
  but confirm it on the dry pass.
- **Autonomous Watch** (5110) names the stage that stalled.
