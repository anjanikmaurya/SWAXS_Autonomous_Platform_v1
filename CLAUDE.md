# SWAXS Platform — Developer Guide

## Critical Rules

IMPORTANT: Always run the relevant tests after making changes (verify your work; do not wait to be asked).
IMPORTANT: Run Python from the activated virtual environment (`venv/`), with plain
`python`. Do **not** use `uv run` — there is no `pyproject.toml` or `uv.lock` here,
and the hub launches every sub-app with `sys.executable`, so the interpreter that
starts the hub is the one that must have the dependencies installed.
IMPORTANT: Install with `pip install -r requirements-core.txt`. There is no
`requirements.txt` — it was a `pip freeze` of one Mac that failed to install
on Windows and was removed entirely (September 2026); if an old clone still
has one lying around, delete it rather than install it.
IMPORTANT: VSCode may show false diagnostic warnings for the `periodictable` (pt) library — ignore them, they are not real errors.

---

## The One Rule

**All logic lives in `src/`. All apps are thin Flask shells.**

Every `app.py` does exactly three things:

1. Adds the project root to `sys.path` so `src.*` imports resolve
2. Imports what it needs from `src/`
3. Defines Flask routes

If you find yourself writing science or data logic directly in `app.py`, move it to `src/` first.

The subtraction science (`_subtract`, `_interpolate_onto`, `_auto_scale`,
`_qc_metrics`, `truncate_rebin`) lives in `src/background/core.py` since
September 2026 (was defect **D3**). Only `_write_dat` remains in
`background/app.py`, because it depends on the app's truncation state.

---

## Architecture Overview

Hub-and-spoke: one central hub (port 5100) launches and monitors **ten**
independent Flask apps as subprocesses. Every app follows the same pattern —
`app.py` handles routing, `templates/index.html` is the UI, `knowledge.md` is
indexed by the AI assistant, and all science/data logic lives in the shared
`src/` package.

```
SWAXS_Autonomous_Platform_v1/
│
├── hub/                    # Central launcher (5100) — also knowledge.md, no app entry
├── calibration/            # .raw → CBF, pyFAI .poni generation, SFTP pull (5101)
├── reduction/              # 2D→1D reduction & correction (5102)
├── average/                # Visualisation & Average — viewing + averaging (5103)
├── background/             # Background subtraction (5104)
├── quality/                # AI good/bad grading of subtracted profiles (5105)
├── analysis/               # Guinier, Porod, Kratky, p(r), sasmodels, ATSAS, peaks (5106)
├── analyzer/               # Nanoparticle fit + Bayesian optimizer (5107)
├── reactor/                # Flow-synthesis reactor + X-ray instrument (beamline 1-5 via SPEC,
│                           #   or SAXSpoint 700) + heater; first tab: Instruments (5108)
├── assistant/              # Guinier, the AI assistant (5109; listed last in the hub)
├── watchdog/               # Loop liveness monitor + all platform notifications (5110)
│       └── each of the above: app.py · templates/index.html · knowledge.md
│
├── src/                    # Shared logic — all apps import from here
│   ├── manifest.py             # Cross-app data contract (public API)
│   ├── manifest_store.py       # SQLite backend: manifest.db (default store)
│   ├── operator_id.py          # Who is running: hub operator → SWAXS_USER_ID → OS login
│   ├── folder_browse.py        # Folder listing behind the Browse… buttons (/api/browse)
│   ├── events.py               # WebSocket event bus client + emit_* helpers
│   ├── runstate.py             # Atomic monitor-state persistence; monitor_alive()
│   ├── backlog.py              # Fresh start: what is already done vs new
│   ├── favicon.py · plot_lock.py   # per-app tab icon · one lock for server-side matplotlib
│   ├── proc_lifecycle.py       # Port binding, process trees, log rotation (hub)
│   ├── loop_naming.py          # {recipe_id}_{role} condition keywords
│   ├── plot_reduction.py       # Data loading, averaging, plotting utilities
│   ├── term_banner.py          # the hub's app list in the terminal (icons or coloured marks)
│   ├── preprocess/             # calib.py · raw_convert.py · sftp_sync.py
│   ├── reduction/              # core.py (Experiment, pyFAI) · process_metadata.py
│   │                           #   · read_raw_file.py · csv_wait.py
│   │                           #   · saxspoint/ (SAXSpoint 700 .h5z: reader · naming · geometry
│   │                           #     · correct · integrate · pixels · rebin · merge · panorama · calib_fit · export
│   │                           #     · protocol · extras · pipeline · preview · settings · images · display · absolute (step 8 units) · sample_table (step 8 CSV/Excel)
│   │                           #     · report_header (the 8-section report in every .dat header) · fluorescence (Mo fluorescence offset)
│   │                           #     · inspect (the Inspect tab) · tiles (tiles left out))
│   │                           #   · bl15/ (SSRL BL 1-5 steps: scans · pixels · qcheck · extras (integration types, exports, images) · post (steps 7-9) · abscheck (K) · report (numbered corrections in each .dat header)
│   │                           #     · inspect (the BL 1-5 Inspect tab))
│   ├── utils/read_dat_metadata.py   # .dat parser (q, I, sigma + metadata footer) · utils/file_guard.py (settings file changed outside the page)
│   ├── background/core.py      # subtraction maths, truncate_rebin
│   ├── quality/core.py         # grade_profile, score_metrics
│   ├── analysis/               # core.py · io.py · atsas.py · nanoparticle.py · guidelines.py
│   │                           #   · features.py (curve features) · fit_context.py (pipeline
│   │                           #   context) · model_fit.py (robust model fitter)
│   ├── fitting/                # fitter registry: ls_sphere · ml_regressor · llm_assisted
│   │                           #   · catalogue_bic.py (Catalogue + BIC) · llm_structure.py
│   │                           #   (AI proposes structures) · benchmark.py (known-truth shapes)
│   │                           #   · fit_knowledge.py (what the AI fitter reads: the Fitter part
│   │                           #   of a knowledge base: Guinier's sources, notes, judged fits)
│   │                           #   · ai_guard.py (AI fitter circuit breaker + call budget)
│   ├── optimizer/              # campaign.py · space.py · gp.py · io.py · study.py
│   │                           #   · intake_rules.py (held results, starting-recipe checks)
│   │                           #   · guide.py (the Analyser's Guide tab)
│   │                           #   · ai_design.py (AI Advisor / Co-pilot / Pilot harness)
│   │                           #   · diagnostics.py · plots.py · methods/ (random,
│   │                           #   gp_ucb, turbo, bax, pareto_ehvi)
│   ├── reactor/                # controller.py (API, loop, status) + its parts split out
│   │                           #   Oct 2026: sequence.py (run order) · supervisor.py (safety)
│   │                           #   · collection.py (X-ray shots) · checks.py (read-only
│   │                           #   readiness checks) · hardware.py · config.py · recipe.py
│   │                           #   · intake.py · drivers/Py_P_Pump.py
│   │                           #   · instruments.py (X-ray instrument + heater choice) · heater.py (separate heater)
│   ├── design_knowledge/       # Analyser knowledge bases (Fitter + Design loop parts): store · cards · literature
│   │                           #   (OpenAlex, AI drafting) · campaigns · freeze
│   │                           #   · replay (did the knowledge help?, improvement loop)
│   ├── beamline/               # driver.py (SPEC bServer HTTP + EPICS reads; make_beamline)
│   │                           #   · saxspoint.py (SAXSpoint 700, trigger only, + simulated SAXSdrive)
│   │                           #   · saxspoint_transfer.py (its files into the project: local folder or SFTP, read only)
│   ├── synthesis/              # Instrument contract (phase 0; the reactor uses only its TestResult/TestSpec types, in checks.py):
│   │                           #   types · instrument (gated InstrumentSession) · registry · toy
│   ├── simulator/              # Mock-only synthetic 2D data: ground_truth · pattern
│   │                           #   · writer · collector
│   ├── notify/                 # slack.py · email_notify.py · multi.py — legacy,
│   │                           #   no app imports this since notifications moved
│   │                           #   to watchdog; kept for tests/tools/notify_test.py
│   ├── watchdog/               # policy.py · settings.py · transport.py · messages.py
│   │                           #   · expectations.py · probes.py · diagnose.py
│   └── ai/                     # assistant.py · knowledge.py · memory.py · hints.py
│                               #   · plots.py · code_exec.py · loop_advice.py
│                               #   · layout.py (every knowledge path) · traces.py (answer traces)
│                               #   · models.py (one login + model default for every AI caller)
│
├── apps.yml                # THE app registry — ports, entries, knowledge, manifest keys
├── start_platform.sh       # macOS / Linux launcher
├── start_platform.bat      # Windows launcher (PowerShell, Anaconda Prompt,
│                           #   cmd, or double-click) — the only one; the
│                           #   separate .ps1 was dropped September 2026
├── requirements-core.txt   # What you install (all prebuilt wheels; incl. PySide6 + sasmodels)
├── requirements-hardware.txt   # pyserial, pyepics — real rig only
├── requirements-ai.txt     # anthropic, chromadb, … — AI assistant extras
├── check_imports.py · conftest.py · pytest.ini
├── ai_knowledge/           # the assistant's knowledge: rules/ · reference/ · cases/ · evals/
│                           #   · index/ (rebuilt, not in git); see ai_knowledge/README.md
├── manuals/                # vendor docs, one folder per instrument (SAXSpoint700, Beamline_1-5_SPEC,
│                           #   Dolomite_Mitos_P-Pump, Heater_controller); not yet in git
├── tests/ · tools/ · logs/
├── docs/                   # index of every doc: docs/README.md
└── CLAUDE.md               # This file
```

Ports, in pipeline order: hub 5100 · calibration 5101 · reduction 5102 ·
average 5103 · background 5104 · quality 5105 · analysis 5106 · analyzer 5107 ·
reactor 5108 · assistant 5109 · watchdog 5110. The hub lists the apps in
`apps.yml` order, which puts watchdog before Guinier (assistant), so Guinier is last.

The platform moved off the 5000–5009 block in September 2026: on macOS
Monterey and later, AirPlay Receiver holds port 5000, so the hub could not
bind its default port on a stock Mac. See QUICKSTART.md § "Port … already in
use" for the Windows equivalent (Hyper-V/WSL2 reserves ~100-port blocks).

---

## What Each App Imports from src/

Every app also imports `src.favicon`, every app but calibration imports `src.events`
(bus), and those that run a monitor loop or keep state import `src.runstate`. Apps without their own folder browser import
`src.folder_browse`.

| App | Imports |
|---|---|
| `calibration` | `src.preprocess` (calib, raw_convert, sftp_sync) |
| `reduction` | `src.reduction.core` (Experiment, run_pipeline, find_new_raw_files, FrameRejected), `src.reduction.bl15` (post, qcheck, scans, inspect, abscheck), `src.reduction.saxspoint` (settings, geometry, pipeline, reader, inspect, calib_fit, tiles, preview, extras, integrate; SAXSpoint 700), `src.reduction.process_metadata`, `src.reduction.csv_wait`, `src.utils.file_guard`, `src.backlog`, `src.operator_id`, `src.manifest` |
| `average` | `src.plot_reduction` (read_folder, average_and_save, average_batch), `src.backlog`, `src.utils.read_dat_metadata`, `src.loop_naming`, `src.manifest`, `src.reactor.load_config` |
| `background` | `src.background.core` (subtraction maths), `src.backlog`, `src.manifest`, `src.utils.read_dat_metadata`, `src.reactor.intake` (decide_intake), `src.loop_naming` |
| `quality` | `src.quality` (grade_profile, score_metrics), `src.manifest`, `src.utils.read_dat_metadata` |
| `analysis` | `src.analysis.core`, `src.analysis.io`, `src.analysis.atsas`, `src.quality.core` (detector_of), `src.manifest`, `src.utils.read_dat_metadata` |
| `analyzer` | `src.analysis.nanoparticle`, `src.analysis.fit_context`, `src.fitting` (incl. `fit_knowledge`), `src.optimizer` (campaign, methods, study, io, diagnostics, plots, intake_rules, guide, ai_design), `src.design_knowledge`, `src.ai.loop_advice`, `src.reactor` (load_config, intake, recipe), `src.simulator.ground_truth`, `src.plot_lock`, `src.operator_id`, `src.manifest` |
| `reactor` | `src.reactor` (ReactorController, load_config, checks, config, recipe, intake), `src.loop_naming`, `src.manifest`; `src.beamline`, `src.reactor.instruments` and `src.reactor.heater` only indirectly, via `src/reactor/controller.py`; no longer imports `src.notify` (moved to watchdog) |
| `assistant` | `src.ai.assistant`, `src.ai.hints` |
| `watchdog` | `src.watchdog` (policy, settings, transport, messages, expectations, probes, diagnose), `src.loop_naming` |
| `hub` | `src.proc_lifecycle`, `src.operator_id`, `src.manifest`, `src.term_banner`, `yaml`, Flask, optional `flask_sock` |

---

## Running the Platform

```bash
# Start everything (recommended — resolves the interpreter, checks deps)
./start_platform.sh                 # macOS / Linux
start_platform.bat                  # Windows — PowerShell (.\start_platform.bat),
                                    #   Anaconda Prompt, cmd, or double-click

# Or start the hub manually (venv activated)
python hub/app.py

# Start a single app directly (for development)
python reduction/app.py             # or average / background / quality / analysis
                                    #  / analyzer / reactor / assistant / watchdog
                                    #  / calibration
```

Full install instructions for all platforms: [QUICKSTART.md](QUICKSTART.md).

---

## Experiment Data Structure

Apps read and write data from a user-selected project folder:

```
<project_root>/
├── 2D/
│   ├── SAXS/{*.raw, *.raw.pdi}     # BL 1-5: raw detector images + PDI metadata
│   ├── WAXS/{*.raw, *.raw.pdi}     # BL 1-5
│   ├── frames/<sample>/<config>/*.h5z   # SAXSpoint 700: SAXSdrive's own tree, no SAXS / WAXS split
│   │                               #   (one measurement holds both); copied by saxspoint_transfer.py
│   └── *.csv                       # experiment-level CSV metadata (CSV mode)
├── poni/{*.poni, *.edf}            # pyFAI calibration + detector masks
├── 1D/
│   ├── SAXS/
│   │   ├── Reduction/              # reduction app output (*.dat); SAXSpoint also extra/ (per configuration,
│   │   │                           #   extra integrations, _log.dat), superseded/ (rewritten files) and, in
│   │   │                           #   SAXS/Reduction/2D/, detector + q-map images per measurement
│   │   ├── Averaged/               # average app output
│   │   ├── Subtracted/             # background app
│   │   │   ├── Good/               # Quality Gate: accepted
│   │   │   └── NeedsReview/        # Quality Gate: flagged
│   │   ├── Analysed/<Type>/        # analysis app: JSON + _fit.dat + PNG
│   │   ├── Conditions/             # optimizer → reactor handoff
│   │   └── Results/                # everything kept after the fact, nothing polled from here
│   │       ├── campaign_<id>/          # analyzer: final figures + history.csv, written when a campaign ends
│   │       ├── campaign_<id>.json      # analyzer: durable per-campaign target/outcome record
│   │       ├── Fit/                    # analyzer: PNG + .dat per analyzed profile — every fit, so it can be
│   │       │                           #   checked or replotted after the beamtime without redoing it
│   │       └── QualityReports/         # Quality Gate: CSV reports + accepted lists
│   ├── WAXS/                       # same tree
├── config.yml                      # reduction configuration (BL 1-5)
├── SAXSpoint700_config.yml         # SAXSpoint 700 reduction settings (folders inside the project saved relative;
│                                   #   an older saxspoint.yml is read once, then saved under this name)
├── poni/saxspoint_calibration.json # SAXSpoint calibrations per (distance, source); poni/mask_<sdd>mm.edf drawn masks
├── reactor_limits.json             # persisted pump limits / calibration
├── fit_knowledge.json              # legacy (before Oct 25 2026): AI fitter notes; copy into a base in Knowledge
├── manifest.db                     # cross-app provenance (SQLite, source of truth)
├── manifest.json                   # JSON export of the same, written on every save
├── .manifest_snapshots/            # rotating manifest.db snapshots
└── .swaxs_state/                   # monitor state (src/runstate.py)
```

Note the CSV lives **inside `2D/`**, not at the project root:
`src/reduction/process_metadata.py` globs `raw_file.parent.parent`.

---

## config.yml Reference

```yaml
data_directory: "/path/to/2D"      # Path to 2D raw data folder
poni_directory: "/path/to/poni"    # Calibration and mask files

compound: "C2H4"                   # Sample molecular formula
energy_keV: 12                     # X-ray energy
density_g_cm3: 0.92                # Sample density
thickness: null                    # METRES (0.001 = 1 mm!); null = auto from transmission

mode: "SWAXS"                      # "SAXS", "WAXS", or "SWAXS"
metadata_format: "csv"             # "csv" or "pdi"

detector_shapes:
  saxs: [1043, 981]
  waxs: [195, 487]

poni_files: {saxs: "atT_SAXS.poni", waxs: "atT_WAXS.poni"}
mask_files: {saxs: "RT_SAXS_mask_03.edf", waxs: null}   # null = no mask

# Detector offsets and air-path measurements (0 = not measured)
i0_offset: 0.0
bstop_offset: 0.0
i0_air: 0.0
bstop_air: 0.0

# Integration — npt_radial and error_model are REQUIRED (KeyError if absent)
npt_radial: 1000
error_model: "poisson"
unit: "q_nm^-1"                    # DEFAULT nm⁻¹ (matches average/analysis)

# Optional integration controls
correct_solid_angle: true
radial_range_min: null             # both bounds needed, or neither
radial_range_max: null
azimuth_range_min: null
azimuth_range_max: null
dummy: null                        # masked-pixel value
delta_dummy: null
dark_files: null                   # dark-frame correction
flat_files: null                   # flat-field correction
output_directory: null             # default: <project>/1D
saxs_filename_prefix: ""           # blank = found from the files (src/reduction/core.py detect_prefixes)
waxs_filename_prefix: ""

# Normalization — choose ONE mode (terms overlap; combos collapse w/ a warning)
normalization: ["bstop"]           # "bstop" (default) | "i0" | "absolute"
absolute_calibration_factor: 1.0   # K for "absolute" mode (water/GC standard)
polarization_factor: null          # ~0.95–0.99 for synchrotron; null = skip

beamline: {type: "1-5", data_format: "raw"}

# BL 1-5 steps (December 2026; all optional, defaults shown; src/reduction/core.py BL15_DEFAULTS)
bl15:
  columns: {time: Seconds, i0: i0, bstop: bstop, monitor: mon, temperature: CTEMP}
  roles: {dark: "_dark", empty: "Air, empty beam, emptybeam, EB", background: "empty capi, empty capillary, empty cell", q_standards: "AgBeh, LaB6, Si",
          absolute: "GC, glassy, water", skip: ""}
  mask_negative: true      # Pilatus gaps
  beam_off_frac: 0.5       # frames below this x the scan's beam: left out (FrameRejected)
  diode_dark: scan         # scan / near / fixed / off (= i0_offset, bstop_offset)
  transmission_ref: near   # empty-beam scan: near / first / off (= i0_air, bstop_air)
  sensor_efficiency: true
  self_absorption: true    # only with a true T (an empty beam)
  solid_angle_absolute: true   # I per steradian (pixel area / dist^2), one scale for SAXS and WAXS
  count_rate_limit: 1.0e6  # flag a pixel counting faster (Pilatus dead time)
  npt_mode: fixed          # absent key = fixed (npt_radial); the page saves auto
  integration: {}          # step 6 extras: src/reduction/bl15/extras.py INTEGRATION_DEFAULTS (curve_ends 0.05 on)
  exports: {}              # step 9: ASCII / 2D ASCII / PDH / ATSAS / NXcanSAS (EXPORT_DEFAULTS)
  images_2d: {}            # step 9: detector / qmap / cake figures + arrays (IMAGE_DEFAULTS)
  post: {enabled: false}   # steps 7-9: src/reduction/bl15/post.py
```

### Normalization modes

PyFAI divides each pixel by one scalar `normalization_factor` before integration:

- **bstop** (default): `NF = bstop_corr` → `I = counts/(I0·T)` (transmission-corrected, semi-absolute).
- **i0**: `NF = i0_corr` → `I = counts/I0` (incident-flux only; no absorption correction).
- **absolute**: `NF = (bstop·d_cm)/K` → `I = K·counts/(I0·T·d)` = dΣ/dΩ in cm⁻¹.

There is no exposure-time division — normalize by `i0`/`bstop` (which scale with flux × time).
Frames with a non-positive corrected `i0`/`bstop` are skipped (no `.dat` written).
The **operator/user** is entered once, in the hub top bar (Operator box), and
resolved by `src/operator_id.py` (hub operator in the manifest → `SWAXS_USER_ID`
→ OS login); it is stored in each file's provenance plus `project_meta`.

Combining terms is a physics error, not a preference:
`["bstop","absolute"]` gives `NF = bstop²·d/K`, i.e. `I ∝ counts/(I0²T²·d)` —
meaningless. The full derivation is in `reduction/knowledge.md`.

### Transmission formula

When `i0_air` and `bstop_air` are provided (non-zero):

```
T_sample = (bstop_corr / i0_corr) / (bstop_air_corr / i0_air_corr)
```

where `*_corr = raw_value − offset`. When they are zero the simpler ratio `bstop_corr / i0_corr` is used.

Note: the computed corrections (transmission, thickness, normalization_factor) go
to `manifest.json` **only**. The `.dat` footer carries the raw beamline metadata
under `# METADATA INFORMATION (YML FORMAT)` and nothing else.

---

## Adding a New App

1. Create `myapp/app.py` — copy the `sys.path` block from any existing app, add your Flask routes
2. Create `myapp/templates/index.html` — the UI
3. Create `myapp/knowledge.md` — the AI assistant indexes it (see any existing one)
4. If the app needs new logic, add it to `src/`
5. **Register it in `apps.yml`** — a new entry with a unique `id`, `port`, `entry`, and
   optionally `knowledge`, `manifest_key`, `description`, `icon_id` + `accent` (the
   sprite icon and accent token the hub renders), `icon` (emoji fallback), `color`.
   No `hub/app.py` change is needed; `POST /api/apps/reload` re-reads the registry live.
6. Add the port to both launcher banners (`start_platform.sh`, `start_platform.bat`)

---

## Key Dependencies

| Package | Purpose |
|---|---|
| `flask` | Web framework for the hub and all ten apps |
| `flask-sock`, `simple-websocket`, `websocket-client` | WebSocket event bus (hub `:5100/ws`) |
| `pyFAI` | Detector calibration and azimuthal integration |
| `fabio` | Scientific image I/O (.raw, .edf, .cbf) |
| `xraydb` | X-ray absorption coefficients |
| `numpy`, `pandas` | Numerical processing, beamline CSV metadata |
| `matplotlib` | Plot generation (server-side, Agg backend) |
| `scipy` | Curve fitting (analysis, nanoparticle sizing) |
| `pyyaml` | `config.yml`, `apps.yml` parsing |
| `psutil` | Hub process lifecycle (start/stop/reclaim ports) |
| `paramiko` | SFTP data copy (calibration app; SAXSpoint files when `saxspoint.transfer.mode: sftp`) |
| `requests` | SPEC/bServer HTTP driver |
| `openpyxl` | .xlsx export from the analysis app |

Optional: `requirements-hardware.txt` (pyserial, pyepics) for the real rig;
`requirements-ai.txt` (anthropic, chromadb, …) for the assistant. (`sasmodels`, for
the analysis app's model tab, and `PySide6`, for the pyFAI-calib2 GUI, are in
`requirements-core.txt`.) Everything optional degrades gracefully — the app
says what is missing and keeps working.

---

## manifest.json — Cross-App Data Contract

`src/manifest.py` manages the manifest at the project root. By default
it is stored in SQLite, `manifest.db` (`src/manifest_store.py`; transactional,
with rotating snapshots in `.manifest_snapshots/`), and a `manifest.json` export
is still written on every save, so readers of the JSON keep working.
`SWAXS_MANIFEST_BACKEND=json` restores the old single-file store. Each app reads
and writes only its own section, declared as `manifest_key` in `apps.yml`, and
must never overwrite another app's keys.

| App | Section |
|---|---|
| reduction, average | `files` |
| background | `background` |
| quality | `quality` |
| analysis, analyzer | `analyses` |
| reactor | `reactor.runs` |
| assistant | `ai_memory` |

`events` holds a rolling window of the last 100 bus events. The assistant reads
the whole manifest to answer questions about the experiment.

---

## Event Bus

The hub runs a WebSocket bus at `ws://localhost:5100/ws`. Envelope:

```json
{"type": "file.reduced", "source_app": "reduction",
 "timestamp": "...", "data": {...}, "ai_triggered": false}
```

Note `type` and `timestamp` — not `event_type`/`ts`. Emit via the `emit_*`
helpers in `src/events.py`; subscribe with `EventBusClient("myapp").on_event(cb).connect(retry=True)`.
Encoding failures drop the single event, not the connection.

---

## Where the docs are

Every doc, one line each: **`docs/README.md`**. The ones most often needed:

| Doc | What |
|---|---|
| [QUICKSTART.md](QUICKSTART.md) | Install and first run, all platforms |
| `docs/CHANGELOG.md` | Running summary of notable changes; start here to catch up |
| `docs/ARCHITECTURE.md` | System as built: hub, event bus, manifest, `src/` map |
| `docs/audits/OPEN_DEFECTS.md` | **The register of known open defects** |
| `docs/AUTONOMOUS_RUN_STEPS.md` | Operator runbook for a closed-loop run |
| `docs/SAXSPOINT_COMMANDS.md`, `docs/audits/BEAMLINE_SAFETY_AUDIT.md` | Every command sent to the SAXSpoint 700 / beamline 1-5 |
