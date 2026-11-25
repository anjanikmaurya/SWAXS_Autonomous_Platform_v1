# SAXSpoint 700: every command the platform sends

The counterpart of `docs/audits/BEAMLINE_SAFETY_AUDIT.md` for the lab SAXSpoint 700.
Source: SAXSdrive Command Interface Description, Rev. 04 (SAXSdrive 2.02.280), in
`manuals/SAXSpoint700/vendor_docs/`. Code: `src/beamline/saxspoint.py`
(`SaxspointDriver`, trigger only). Status (November 2026): simulated and tested,
**not yet wired into the reactor** and never run against the instrument.

## Connection

TCP to the SAXSpoint PC, default `192.168.100.1:12345` (manual p. 1, 4). The port is
open only while the operator's Automatic Experiment is running with a Trigger sequence
first; the platform cannot start it, and must reconnect after every restart (p. 5, 7).
Messages are ASCII JSON, no delimiter:
`{"NexusFilePostfix": "...", "Value": "...", "ExceptionText": ""}` (p. 2).

## What is sent (the whole list)

| Value | When | Effect (manual) | Guard |
|---|---|---|---|
| `ping` | connection test, `tools/saxspoint_ping.py`, the checks | SAXSdrive answers `pong` (p. 2) | read only |
| `start` | one per sample or background collection | runs the operator's measurement sequences once; the postfix is appended to the data file names (p. 2 to 3) | postfix `<recipe_id>_<sample/bkg tag>`, file-name characters only, at most 32 (the manual recommends 12, a warning above that); one at a time, the driver waits for the answer |
| `stop` | only `stop_experiment()`, i.e. an explicit operator action | the current sequences finish, then the experiment ends and the connection closes; no status message after it (p. 2, 7) | never sent on a timeout, an error or when the app closes |

`SaxspointDriver._send` refuses every other value (`SaxspointRefused`), and is the only
place that writes to the socket. `set_temperature` is refused: a trigger-only SAXSpoint
holds the temperature set in its experiment, so heated runs need a separate heater.

## What is received

`finished` (the collection succeeded), `failed` + `ExceptionText`, `canceled` (stop
button or system error), `pong`. Anything but `finished` raises `SaxspointError`; no
answer within `expected_measure_s + measure_margin_s` raises `SaxspointTimeout`. The
platform keeps its own timeout because SAXSdrive's Trigger timeout does not reliably end
the experiment (p. 7, known issue; reproduced by the simulator).

## Never sent

Anything that moves or configures hardware: detector, sample, beam stop, absorber, slits
(the pysaxsdrive "external commands", beta, are not used), exposure, frames, positions,
temperature, X-ray source, vacuum, interlocks. All of it stays in the operator's
Automatic Experiment.

## Bring-up order (proposal)

1. `python tools/saxspoint_ping.py --sim`, then against the instrument with the operator present (`ping` only).
2. One `start` with postfix `test_001`, operator present, a short experiment.
3. Wire into the reactor (instrument choice, Simulation first), then a closed loop.
