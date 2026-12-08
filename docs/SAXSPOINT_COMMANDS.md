# SAXSpoint 700: every command the platform sends

The counterpart of `docs/audits/BEAMLINE_SAFETY_AUDIT.md` for the lab SAXSpoint 700.
Source: SAXSdrive Command Interface Description, Rev. 04 (SAXSdrive 2.02.280), in
`manuals/SAXSpoint700/vendor_docs/`. Code: `src/beamline/saxspoint.py`
(`SaxspointDriver`, trigger only). Status (November 2026): **wired into the reactor**
(Instruments → 1 · Setup: X-ray instrument SAXSpoint 700; `src/reactor/instruments.py`),
simulated and tested, never run against the instrument yet. The pipeline does not
read the NeXus files yet, so a closed loop gets no results from the SAXSpoint.

## Connection

TCP to the SAXSpoint PC, default `192.168.100.1:12345` (manual p. 1, 4). The port is
open only while the operator's Automatic Experiment is running with a Trigger sequence
first; the platform cannot start it, and must reconnect after every restart (p. 5, 7).
Messages are ASCII JSON, no delimiter:
`{"NexusFilePostfix": "...", "Value": "...", "ExceptionText": ""}` (p. 2).

## What is sent (the whole list)

| Value | When | Effect (manual) | Guard |
|---|---|---|---|
| `ping` | **Ping (read only)** (Instruments, step 3), `tools/saxspoint_ping.py` | SAXSdrive answers `pong` (p. 2) | read only; refused (busy) while a measurement holds the link |
| `start` | one per sample or background collection, and **Test trigger** (step 3) | runs the operator's measurement sequences once; the postfix is appended to the data file names (p. 2 to 3) | postfix `<recipe_id>_<sample/bkg keyword>`; recipe ids are `[A-Za-z0-9_-]`, at most 64, without role words, checked when the recipe is queued (the manual recommends 12 characters, a warning above that); one at a time, the driver waits for this postfix's answer |
| `stop` | only **Send stop** (step 3, asks first; idle, ready or E-stop) | the current sequences finish, then the experiment ends and the connection closes; no status message after it (p. 2, 7) | never sent on a timeout, an error or when the app closes |

`SaxspointDriver._send` refuses every other value (`SaxspointRefused`), and is the only
place that writes to the socket. `set_temperature` is refused: a trigger-only SAXSpoint
holds the temperature set in its experiment, so heated runs need a separate heater.

## What is received

`finished` (the collection succeeded), `failed` + `ExceptionText`, `canceled` (stop
button or system error), `pong`. Only the answer carrying the postfix just sent counts;
a late answer for an earlier shot is ignored. Anything but `finished` raises
`SaxspointError`; no answer within `expected_measure_s + measure_margin_s` raises
`SaxspointTimeout`. The platform keeps its own timeout because SAXSdrive's Trigger
timeout does not reliably end the experiment (p. 7, known issue; reproduced by the
simulator).

In the reactor, any of these failures (or a file that does not arrive) pauses
autonomous mode and raises `reactor.safety`; no condition starts until the operator
restarts the Automatic Experiment and **Ping** answers. While a shot is in flight the
reactor holds the current run or flush (flow unchanged).

## Never sent

Anything that moves or configures hardware: detector, sample, beam stop, absorber, slits
(the pysaxsdrive "external commands", beta, are not used), exposure, frames, positions,
temperature, X-ray source, vacuum, interlocks. All of it stays in the operator's
Automatic Experiment.

## Getting the data into the project (`src/beamline/saxspoint_transfer.py`)

After `finished`, the driver waits for the file(s) whose name carries the postfix and
copies them into `<project>/2D/` (SAXSdrive's subfolders kept; no SAXS / WAXS split). Two setups, the same rules:

| Setup | When | Source |
|---|---|---|
| `local` | the platform runs on the SAXSpoint PC (first test) | a folder, e.g. `D:\SAXSdrive\Data\Auto_Run` |
| `sftp` | the platform runs on another PC | the calibration app's SFTP connection (`src/preprocess/sftp_sync.py`): host, user, key file or a password typed in the app (kept for the session, never saved) |

- **Read only on the instrument side:** list and read (SFTP: `listdir_attr` and `get`), never move, rename, write or delete there.
- A file is copied only when its size has stopped changing for `settle_s`, as `.part` then renamed.
- Only files new or changed since the `start` count, so an older file with the same postfix is never taken. A name already in the project with identical content is not copied twice; with different content the new file is kept as `<stem>__2.<ext>`, never overwriting. Two new files with the same name are refused.
- No file within `arrive_timeout_s` of `finished` raises an error ("finished, but its data did not arrive").
- The destination may not be the SAXSdrive folder or inside it (local mode).
- A name matches when it contains the postfix followed by the end, a dot or an underscore (so `Run4_r01_sample` never matches `Run4_r013_sample`). The exact SAXSdrive name pattern is still to be confirmed.

Note for later: the SFTP connection accepts an unknown host key on first contact (the
calibration app's behaviour). On a fixed lab network this is the usual choice; pinning
the SAXSpoint PC's key would be stricter.

Settings: `reactor/config.yml` `saxspoint:` and `saxspoint.transfer:` (key list in
`docs/REACTOR_SETUP.md` §3), or **Autonomous setup → 3 · Data collection** (kept until
the app restarts).

## Bring-up order

1. `python tools/saxspoint_ping.py --sim`, then against the instrument with the operator present (`ping` only).
2. `python tools/saxspoint_trigger_test.py --sim`, then on the instrument with the operator present: one `start` (you type yes), the file copied by `--mode local` or `--mode sftp`. Report the file name and folder.
3. In the reactor app, Simulation first, then Hardware: Instruments steps 1 to 5
   (`docs/AUTONOMOUS_RUN_STEPS.md` §3): SAXSpoint 700 and a separate heater or None,
   **Ping**, **Test trigger**, **Test the data source**, **Run all checks**.
