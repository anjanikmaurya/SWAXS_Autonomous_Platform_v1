# Synthesis (reactor) app: deep audit, 2026-11-25

Scope: `reactor/app.py`, `reactor/templates/index.html`, `src/reactor/`,
`src/beamline/` (SPEC, SAXSpoint, transfer). Read-only, four parts in parallel:
control and safety (RC), app layer (RA), page (RU), X-ray instrument layer (RX).
Known items (REACTOR_AUDIT R1 to R28, OPEN_DEFECTS incl. RQ1 to RQ4) are not
repeated. "Confirmed" means reproduced with the mock backend or the Flask test
client; the rest is from the code. The register (`OPEN_DEFECTS.md`) carries every ID.

**Status (2026-11-25, same day): all 35 fixed**, two with a small remainder (RX7,
RU12), tests in `tests/test_synthesis_audit_2026_11.py` (31) plus the updated
reactor tests; the golden run was re-recorded once, for RA4 (an E-stop now closes
the run on the record). Notable choices: RC1/RX3 hold the current phase (flow
unchanged) while a shot is in flight, bounded by the instrument's own timeout,
then go on loudly (`shot_overran` in the run record); a short beamline lead is a
warning, not a block, because the hold keeps the data right; recipe ids are
`[A-Za-z0-9_-]{1,64}` without role words on every backend; heater None with
temperature arming is a readiness item.

Every command sent to an instrument is still on its documented list
(`BEAMLINE_SAFETY_AUDIT.md`, `SAXSPOINT_COMMANDS.md`).

## Control and safety (RC)

| ID | Severity | Finding | Fix |
|---|---|---|---|
| RC1 | ~~HIGH (data; regression)~~ **FIXED** | Reagents can start while the background is still being measured: `_end_flush` starts the staged recipe when the flush deadline passes, without waiting for the collection to finish; with the reactor already at temperature (ramp during the flush), arming passes in seconds. Confirmed (separate heater: running while collecting). | Never end a flush, or start a recipe, while its background shot is in flight. |
| RC2 | ~~HIGH (safety)~~ **FIXED** | A start blocked by the instrument check (`_begin_next`) leaves the heater hot, `current` set and auto-run ON; nothing resumes it. `set_auto_run(True)` ignores readiness. Confirmed. | Cool down, clear current, turn auto-run off in the block; refuse auto-run ON when not ready. |
| RC3 | ~~MED-HIGH (safety)~~ **FIXED** | Changing instrument/heater or backend (allowed in E-stop) orphans the old heater at its setpoint. `switch_backend` also clears the E-stop latch; `shutdown()` never cools a separate heater. Confirmed. | Cool the old link before the swap (or refuse while hot); keep E-stop latched; cool on shutdown. |
| RC4 | ~~MED~~ **FIXED** | The control loop can stall, holding its lock, for the rest of a SPEC collection (`set_temperature` waits on the driver lock): no safety checks, Stop blocks. Confirmed (about 6 s; up to about 70 s with shipped settings). E-stop still works. | Skip an unchanged setpoint; never call the driver under the controller lock. |
| RC5 | ~~LOW-MED~~ **FIXED** | In E-stop no temperature alarm runs (T_max, stale), while the heater stays at its setpoint. | Still evaluate T_max and staleness in E-stop and alert once. |
| RC6 | ~~LOW~~ **FIXED** | SAXSpoint ping / fault flags are not tied to the link they describe (ping races a settings change; any later shot clears a fault, even after "stop"). | Record a link generation with each flag. |

## App layer (RA)

| ID | Severity | Finding | Fix |
|---|---|---|---|
| RA1 | ~~HIGH (security)~~ **FIXED** | Any web page in the operator's browser can POST to the reactor (start, auto-run, recipe, E-stop, shutdown): no cross-site check, unlike the hub and the assistant. Confirmed (auto-run turned on from a foreign Origin). | The hub's `_reject_cross_site` in the reactor. |
| RA2 | ~~HIGH~~ **FIXED** | `recipe_id` and `data_dir` are not validated: `;` or a newline become extra SPEC statements; `recipe_id="../../x"` writes files outside the feedback folder. Confirmed. | `[A-Za-z0-9_-]{1,64}` for recipe ids on every backend; refuse `;`, newlines, quotes in `data_dir`. |
| RA3 | ~~HIGH~~ **FIXED** | Re-saving the same conditions folder (or a touched file) queues every condition again, including the one running: it is dosed twice. Confirmed. | Skip sources already queued, staged or current; clear caches only when the folder really changes. |
| RA4 | ~~HIGH~~ **FIXED** | An E-stop during a run drops the condition with no record, no feedback, no manifest; its file stays and runs again after a restart. Confirmed. | Close the run as "estopped", write feedback, retire the file NOT RUN. |
| RA5 | ~~MED~~ **FIXED** | `file.averaged` can end the wrong run (keyword without a role tag ends any run) or never end the right one (a recipe id containing a role word). Confirmed. | Require `rid == current` for folder/auto runs; refuse role words inside recipe ids. |
| RA6 | ~~MED~~ **FIXED** | `spec_lead_s` accepts nan, inf, negatives, and they survive a restart: no shot ever fires. Confirmed. | Finite and ≥ 0, else 409. |
| RA7 | ~~MED~~ **FIXED** | Switching project keeps the old project's conditions folder and pump limits when the new one has none saved; the switch is allowed mid-run. Confirmed (first part). | Reset to config defaults before loading; refuse unless idle and auto-run off. |
| RA8 | ~~MED~~ **FIXED** | After `/api/shutdown` the routes still start runs, with no control loop. Confirmed. | 503 after shutdown, except status. |
| RA9 | ~~LOW~~ **FIXED** | `/api/run_settings` says ok and saves values it refused. Confirmed. | Report and save only accepted values. |
| RA10 | ~~LOW~~ **FIXED** | A JSON body of `null` or a list gives a 500 on several routes. Confirmed. | Check the body is an object; 400. |

## Page (RU)

| ID | Severity | Finding | Fix |
|---|---|---|---|
| RU1 | ~~HIGH~~ **FIXED** | Green readiness results survive an instrument or heater change (and never expire): step 5 says "✓ go" for the old setup. | Key results on backend + instrument + heater; clear on change; stale after 10 min. |
| RU2 | ~~HIGH~~ **FIXED** | "Save SAXSpoint settings" wipes the saved data folder and SFTP login (form never filled from the server; blank fields saved). | Return saved transfer settings (no password) and fill the form; ignore blanks server-side. |
| RU3 | ~~HIGH~~ **FIXED** | The Autonomous setup summary says "ready ✓" when the checks were never run or failed (it shows only the instrument gate). | Combine with step 5, or name it "Instrument setup". |
| RU4 | ~~MED-HIGH~~ **FIXED** | One null number (NaN → null) throws in `render()` and freezes most of the page while it still looks live. | Null-safe formatting, a try/catch per section, a visible render-error pill. |
| RU5 | ~~MED~~ **FIXED** | Heater None with temperature arming (the default): no condition can ever start, yet the summary says ready. | Readiness item, and suggest timed arming. |
| RU6 | ~~MED~~ **FIXED** | Errors from Start, Reset, Clear queue, Flush now land in a field on another tab; autonomous mode's reply is ignored. | A message visible on every tab; disable Start when not ready. |
| RU7 | ~~MED~~ **FIXED** | Start and Run autonomously in Hardware have no confirmation. | Confirm in Hardware, naming instrument and heater. |
| RU8 | ~~MED~~ **FIXED** | The SAXSdrive address cannot be set on the page, though the text says it can. | Host and port fields. |
| RU9 | ~~LOW-MED~~ **FIXED** | The two mode toggles lock by different rules. | One rule. |
| RU10 | ~~LOW~~ **FIXED** | Wording from the wrong instrument (temperature tooltip, Live plots titles, a "Hardware test" mention, fixed flush-pump limits in options, step 1 chip always ✓). | Instrument-aware text. |
| RU11 | ~~LOW~~ **FIXED** | Test trigger and Vent are clickable when the server will refuse. | Disable by state. |
| RU12 | ~~LOW~~ **FIXED except** the older Autonomous setup labels (radio roles, close buttons, tare and theme labels, SAXSpoint labels done) | Accessibility: radio groups without roles, labels not linked, tare buttons unnamed, close × not reachable by keyboard. | ARIA roles and labels. |

## X-ray instrument layer (RX)

| ID | Severity | Finding | Fix |
|---|---|---|---|
| RX1 | ~~HIGH~~ **FIXED** | A SAXSpoint shot can be reported "finished" with an earlier shot's answer (the reply's postfix is never checked). Confirmed (B returned in 0.00 s on A's finished). | Accept only the reply for the postfix sent; clear the inbox before "start". |
| RX2 | ~~HIGH~~ **FIXED** | The copy can take the wrong file: an old file with the same postfix is returned at once; a same-size new file is never copied; subfolders collide; the match has no left boundary. Confirmed. | Only files new since "start"; never skip on name+size; keep subfolders or refuse duplicates; boundary on both sides. |
| RX3 | ~~HIGH (data)~~ **FIXED** | Runs and flushes end on their timer while a shot is still running (sample measured on flush solvent; background on reagent); the beamline has no lead ≥ exposure check. | Hold the phase until the shot returns (bounded), record overruns; beamline readiness check. Same root as RC1. |
| RX4 | ~~MED~~ **FIXED** | A SPEC wait that times out counts as success; the macro continues on a busy SPEC and "DONE" is logged. | Raise on timeout and stop the macro. |
| RX5 | ~~LOW-MED~~ **FIXED** | A manual shot can run on the instrument just switched away from. | Cancel unless the beamline object is still current; count shots in flight. |
| RX6 | ~~LOW~~ **FIXED** | Ping can hold a web request for a whole measurement. | Non-blocking lock; "busy". |
| RX7 | ~~LOW~~ **FIXED except** the full-tree listing (still recursive; fine for one experiment folder) | Slow growth over days: `sent`, `copied`, simulator lists and threads; full-tree listing every second. SPEC remote control cached forever. | Bounded deques; list only the experiment folder; re-take control. |

## Suggested order

1. RC1 + RX3 (one change: never end a phase or start reagents while a shot runs), RX1, RX2.
2. RA1, RA2, RA3, RA4, RC2, RC3.
3. RU1, RU2, RU3, RU4, RA5 to RA8, RC4, RC5, RX4.
4. The rest.
