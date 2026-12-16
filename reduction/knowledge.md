# Reduction & Correction: knowledge

## What this app is for
Reduction & Correction (port 5102) turns raw 2D detector frames (`.raw`) into
calibrated, normalized 1D profiles (`.dat`: q, I, σ) with pyFAI azimuthal
integration. It handles SAXS, WAXS, or both detectors (SWAXS). It can reduce a
folder once (**Run now**) or watch it and reduce frames as they land
(**Watch for new files**), which is how it runs during an autonomous loop.

## Where it sits in the pipeline
- **Upstream:** Geometry Calibration (5101) provides the `.poni` files; the
  beamline (or the calibration app's SFTP copy) provides the raw data.
- **Reads:**
  - frames: every `*.raw` under `<data_directory>/**/SAXS/**` and `**/WAXS/**`
    (`._*` files and `.raw.pdi` are ignored);
  - metadata: a CSV in `2D/` (CSV mode) or the `.raw.pdi` beside each frame (PDI mode);
  - geometry: `poni_directory` + `poni_files`, optional masks, dark and flat frames.
- **Writes:** `<output_dir>/<DET>/Reduction/<stem>_<DET>.dat`, e.g.
  `1D/SAXS/Reduction/scan_0007_SAXS.dat`. `<output_dir>` is `output_directory`,
  or by default a `1D/` folder beside the `2D/` data folder. `<stem>` is the raw
  filename without the `.raw` suffix and without any configured
  `saxs_filename_prefix` / `waxs_filename_prefix`.
- **Manifest:** section `files` (shared with the average app).
- **Events:** `watch.new_raw` when the watcher sees a frame, `file.reduced` per
  `.dat`, `file.skipped` when a frame is given up on.
- **Downstream:** Visualisation & Average (5103) reads `1D/<DET>/Reduction/`.

## How to use it
The sidebar has two tabs: **Setup** and **Run & monitor**.

### Setup tab
Both Setup panels (SAXSpoint 700 and BL 1-5) show a choice of 2 to 4 options as pills (tab buttons),
with the chosen option's full wording under them (`templates/_choice_pills.html`); longer lists
(geometry source, output mode, coarser 2D grid) stay drop-downs. Rows doing the same job have the
same name on both: Mask, Detector mask, Counting error, Combine frames, Reject outlier frames,
Error bar, Geometry from, Normalise by, Detector efficiency, Self-absorption, Polarisation,
Integration types ... Curve ends, Output files, File names, Also export, 2D images.
When the hub sets a project, the folder fields fill in automatically
(`<project>/2D`, `<project>/poni`, `<project>/1D`, `<project>/config.yml`).
Since December 2026 the BL 1-5 Setup is the same nine steps as the SAXSpoint 700
(`reduction/templates/_bl15_setup.html`); each step card has a **Settings** and a
**Guide** tab, and the chips at the top open a step. The old keys keep their
names in `config.yml`; the new settings are under `bl15:`.

1. **Files, metadata and scan roles**: data, output and PONI directories; the
   detector table (file prefix, rows × columns, sensor thickness); detectors used
   (SAXS and WAXS / one); metadata (scan CSV or .pdi); **Columns** (count time,
   i0, bstop, monitor, temperature; any case); **Scan roles** (words of the scan
   name: dark `_dark`, empty beam `Air, empty`, background, q standards
   `AgBeh, LaB6, Si`, absolute standard `GC, glassy, water`, not combined);
   **Check the scans** lists every scan with its role, dark and empty beam.
2. **Masks**: gap mask (pixels < 0, on), mask files, hot pixels (off; × the 3 × 3
   median), dummy value, 2D dark frames.
3. **Frames and error bars**: beam off (50 % of the scan's beam), ramp flag (5 %),
   sample-moved flag (bstop / i0, 2 %), error model.
4. **Geometry, energy and q calibration**: SAXS / WAXS .poni, energy (keV),
   energy check against the .pdi LAMBDA (0.1 %), **Run the q check** on the
   reduced standards (0.5 %); geometry per run (one .poni, or the .poni valid
   from a given time: `bl15.geometry_by_date`).
5. **Normalisation and transmission** (the SAXSpoint 700 step 5 layout): **Normalise by**
   (pills None / I₀ · T · t from bstop, default / I₀ · t from i0 / bstop × d legacy, the active
   mode's formula under them, ÷ solid angle and per steradian); **Diode dark** (from the dark
   scan per second, default; nearest dark scan; fixed per second; fixed offsets as before);
   **Transmission** against the empty beam (nearest, default; first; typed values);
   **Transmission check** (T above 1 by more than 2 % flagged); **Detector efficiency**;
   **Self-absorption** (above 2θ, flat plate or capillary, needs a true T); **Air path**;
   **Polarisation** (factor p, default 0.95, or off); **Thickness (one for all)**. The flat
   field files are in step 2.
6. **Integration** (the same rows, order and figures as the SAXSpoint 700 step 6; the figures
   are the SAXSpoint panel's own, copied in the page): number of points (automatic = radial pixels ÷ 2, fixed, or
   log-spaced bins), unit, q range, χ range, pixel splitting (bbox as before /
   full / none), pixel statistic (mean / sigma-clipped mean / median), curve ends
   (0.05 × the median pixels per bin), rebinning (every n / n per decade), a
   log-binned copy for fitting, and the SAXSpoint integration types: sectors,
   azimuthal I(χ), cake, q-map, line cuts, GISAXS cuts (2D ones on an n × n
   coarser grid if asked).
7. **Positions, scans and repeats**: **Steps 7 to 9** on / off (off by default);
   one measurement per sample name; outliers (5 × MAD and 3 % in level); complete
   after every frame or 30 min.
8. **Background and absolute scale**: in the Background app (default) or here
   (background role, table, empty beam); units relative / per mass / per volume
   with the sample table and K; **Absolute-scale check** (None / Water / Glassy carbon, as on the
   SAXSpoint): K from water minus its empty capillary, or glassy carbon minus the empty beam against the
   certified curve, on the SAXS detector; one K for both detectors (per steradian).
9. **Merge and output**: separate files (default) or also one merged SAXS + WAXS
   curve; reliable end (3 %, 15 %); error bars of steps 7 (Poisson, or the larger
   of Poisson and the frame spread) are in step 7. **Also export** (every frame,
   each combined curve, or both): ASCII (SAXSanalysis), the q-map as 2D ASCII,
   PDH, ATSAS, NXcanSAS (.h5 / .h5z), names from file / sample / index /
   temperature / x, y / date, prefix, postfix, folder. **2D images**: detector,
   q-map, cake in png / jpg / tif / pdf / svg, arrays as npz / tif / edf, for the
   first frame of each scan or every frame.

Every card keeps its explanations in its **Guide** tab (naming the scans: step 1, Guide);
the Settings tab has short notes only. **Save or load config (YAML)** is the last card. A `config.yml` without `bl15:`
loads with a fixed number of points, as before.

The form is the config: every Run or Watch sends the current form values, so
edits apply without saving (save them to keep them).

### Inspect tab (BL 1-5)
The same layout as the SAXSpoint 700 Inspect tab (styles and the 1D plot are shared,
`templates/_inspect_plot.html`), for one measurement (one sample name: all its
positions, scans and frames; `src/reduction/bl15/inspect.py`):
- **What was used, per detector**: .poni, distance, tilt, beam centre, energy,
  pixel and its solid angle, frames and positions (with those step 7 left out and
  why), frames without a .dat (step 3: no beam), the dark and empty-beam scans,
  T over the frames, normalisation and units, masks, corrections, error model and
  points, the highest count rate (first frame of each scan), flags.
- **Files used, per correction**: the full name of every file read (raw frames, scan CSVs or
  .pdi, the dark and empty-beam scans with their files, .poni, masks, flat / 2D dark, sample
  table, exclusions) and written, with a ⚠ when a partner is not the sample's own dark scan or
  the empty beam is more than 3 h away.
- **Frames**: every frame with t, i0 and bstop per second (darks subtracted), T and
  its level against the median curve of its position on each detector. Untick
  frames, **Preview** (nothing saved), **Leave them out of steps 7 to 9** (both
  detectors: one exposure; `.swaxs_state/bl15_exclusions.json`, read on every
  pass), **Use all frames again**. The per-frame .dat files are not touched.
- **1D curves**: each frame, the combined curve as steps 7 to 9 would make it (also
  when they are off), the Combined / Subtracted / SWAXS files, the background.
- **Diodes and T per frame**, and the **2D images** the reduction wrote.
Routes: `POST /api/bl15/inspect` (list), `/api/bl15/inspect/sample` (`{config,
sample, exclude}`), `/api/bl15/inspect/exclude`, `GET /api/bl15/inspect/file?rel=`.

### Run & monitor tab
- **Run now**: reduces, one at a time, every frame not yet reduced in this app
  session (SAXS first, then WAXS). It does not check for an existing `.dat`, so
  on a freshly started app it re-reduces the whole folder. **Stop** halts after
  the current frame. Refused while the watcher is running.
- **Watch for new files** (toggle) **every N seconds** (default 10): starts a
  *new run*. At the first poll everything already in the folder is treated as
  done (see below), and only new frames are reduced. A frame is reduced once its
  file has been unchanged for 2 s. A frame counts as already reduced only when
  its OWN detector folder holds exactly `{stem}_SAXS.dat` (or `_WAXS.dat`),
  newer than the frame; a WAXS `.dat` never marks the SAXS frame done.
  Start is refused (409) while a Run now is in progress, and also when the
  previous watcher is still finishing its current frame after Stop (try again
  a few seconds later); two watchers never run side by side.
- **Reprocess existing frames** (checkbox, ticked before starting the watcher):
  reduces every frame in the folder again, oldest first, overwriting existing
  output; new frames queue behind it, so do not use it during a beamtime. It is
  not saved with the config and is forced off when the watcher auto-resumes
  after a restart.
- **↻ Retry failed**: a frame that fails 3 times is skipped for the rest of the
  session (and `file.skipped` tells Autonomous Watch to stop waiting for it).
  This button clears those failure counts only; it does not re-reduce frames
  that worked.
- **Clear log**; the **Live log** streams progress and per-frame results.

What the watcher counts as already done at the first poll (shared rule in
`src/backlog.py`):

| Frame | Verdict |
|---|---|
| has a `.dat` at least as new as the `.raw` | done, skipped |
| no `.dat`, older than 10 min | history, skipped |
| no `.dat`, newer than 10 min | reduced (it may have landed just before a crash) |

The log says so once, as a line starting `↪ N existing frames already
processed` ("this is a new run, not a re-run of the folder"). After
that, a `.raw` that is newer than its `.dat` (a re-acquisition) is reduced again.

The operator name is entered once, in the hub top bar (this app has no field of
its own).

## Processing steps

### Naming BL 1-5 scans (so the roles are found)
- **Sample**: what is in the beam and its condition, `Run1_PVP50`; never a role word as a separate word (`Run1_Si_doped` is read as the Si standard: write `Run1_Sidoped`).
- **Dark**: the sample's exact name plus `_dark`, same position, shutter closed: `Run1_PVP50_dark`.
- **Empty beam**: nothing in the beam, `Run1_air` or `Run1_empty_beam`; at least one per run, never an empty holder.
- **Background**: the empty holder (or solvent alone) the samples sit in, `Run1_empty_capi`, one per holder type.
- **Standards**: the standard's name alone, `Run1_AgBeh`, `Run1_LaB6`, `Run1_Si`, `Run1_GC`, `Run1_water`.
- **Every name**: words joined by `_`, no spaces, the same spelling every time; SPEC adds `_x…_y…_scan1_0003` itself.

### BL 1-5 steps per frame (December 2026, `src/reduction/bl15/`)
- **Scans** (`scans.py`): the scan CSVs of `2D/` are read once per change; a `.pdi` run
  (no CSVs) gets the same scans from the `.pdi` of every frame (`PdiScanIndex`, each read once). A
  frame's scan is the CSV stem in its name; sample = stem without position
  (`x…`, `y…`, `dy…`, `ctr…`), scan and index. Roles by whole words of the name;
  dark wins (`Air_dark` is the dark of `Air`).
- **Dark scans** are not reduced (they only give the diode darks) and frames
  without beam (i0 per second, dark subtracted, below 50 % of the scan's 90th
  percentile) are left out: both are logged (`·`, `⊘`), marked done and never
  retried (`FrameRejected`). A `.dat` an earlier run wrote for such a frame moves
  to `Reduction/superseded/`.
- **Diode dark per second**: from the sample's own dark scan (same name with
  `_dark`), else the same sample, else the nearest in time; a "dark" scan with
  i0 above 30 % of the run's beam had beam in it and is passed over. Subtracted
  as dark/s × count time. No dark scan: `i0_offset` / `bstop_offset`, logged once.
- **Transmission**: T = (bstop/i0 of the frame, dark corrected) ÷ (the same for the
  nearest empty-beam scan, median over its frames with beam). Without an
  empty-beam scan: `i0_air` / `bstop_air`, else the raw ratio, which is **not** a
  transmission: then no correction uses T (`transmission_is_true: false`).
  T a little above 1 (≤ 2 %, or the empty beam itself) is clipped without a warning.
- **Per pixel** (`pixels.py`, as pyFAI's `flat`): sensor efficiency of the Si
  sensor at oblique incidence, (1 − e^(−µd/cosα))/(1 − e^(−µd)); self-absorption of
  a flat sample with the true T; times a flat-field file. On the WAXS detector
  at 2θ ≈ 37° and T = 0.45 the self-absorption alone is +10 %.
- **Mask** = mask file | pixels < 0 | hot pixels (when on).
- **Points**: automatic = radial pixels the detector spans ÷ 2 (about 440 SAXS,
  250 WAXS); fixed = `npt_radial` (and for a `config.yml` without `bl15:`).
- **Energy check**: the .poni wavelength against the frame's .pdi LAMBDA, once
  per detector; off by more than 0.1 % is an error line in the log.
- New per-file manifest fields: `count_time_s`, `diode_dark`, `empty_beam`,
  `transmission_raw`, `transmission_is_true`, `flags`, `npt`, `masked_pixels`.

On Demo_Data (Run1): T of the PES supports 0.955-0.970 (± 0.003 over 90 frames;
it was the raw ratio 0.45 before), Air 0.999, GC 0.80; LaB₆ rings within 0.12 %
and AgBeh within 0.08 % of their known q.

### BL 1-5 integration types and outputs (`extras.py`)
On the same corrected pixels as the radial curve (dark, mask, flat factors, solid
angle, polarisation, the frame's normalisation), written per frame:
`1D/<det>/Reduction/extra/<stem>_<det>_<type>.dat` (`sector<angle>`, `azimuthal`,
`cut_h`, `cut_v`, `gi_qy`, `gi_qz`, `log`) and `.txt` (`cake`: first row q, first
column χ; `qmap`: SAXSanalysis 2D ASCII). Sectors are averaged with the opposite
side (weights 1/σ²). The cake, I(χ) and q-map are binned from the corrected
pixels (no pixel splitting across χ = ±180°, where the WAXS detector sits). χ as
pyFAI, q in nm⁻¹. Exports in `1D/<det>/exports/<format>/` (q in 1/nm; not for
2θ units); images in `1D/<det>/Reduction/2D/`. Pixel statistic or log bins
replace pyFAI's mean with `saxspoint.pixels.bin1d` on the same pixels. Curve ends
use the static mask (mask file and gaps), so every frame of a detector has the
same bins. On Demo_Data the sectors and line cuts of PES are within 1 % of the
radial curve; curve ends drop the first three SAXS bins at the beamstop edge
(I up to 2 × 10⁴, from a few pixels) and the high-q corner bins.

### BL 1-5 correction list in each file (`report.py`, December 2026)
Every reduced frame's .dat header (and every steps 7-9 file) has the same eight numbered sections as the
SAXSpoint 700 files ([1] file, [2] columns and units, [3] corrections, [4] sample amount, [5] detector,
[6] conditions, [7] merging, [8] blanks and standards). Section [3] lists the corrections numbered in the order
applied with Pauw et al. 2017 codes ([DS] read, [MK] mask, [DT] count-rate check, [DC] dark, [FL] flat,
[TI/FX] time and flux, [TR] transmission, [SA] self-absorption with its formula and x = −ln T, [DE] sensor
efficiency, [PO] polarisation with p and the pyFAI convention, [SO] absolute solid angle, [TH] thickness,
[AU] K, [AI] integration), each with on / off, the value and the method. Steps 7-9 files add combine, [BG]
background, per mass / K and the merge. Units: BL 1-5 diodes are not photon counters, so per mass or volume
is "relative: no K" until K from water or glassy carbon is entered (the SAXSpoint 700 differs: absolute
without a standard). Normalisation `absolute` divides by d before any background subtraction, against the
literature order; for subtracted data use `bstop` and per mass / volume in step 8.

### BL 1-5 steps 7 to 9 (`post.py`, `bl15.post.enabled`, off by default)
After each Run and each watch pass, per complete measurement (sample name):
frames of a position compared with their median curve (level and shape;
5 × MAD, at least 3 % in level), then the positions; the kept ones averaged
(σ = √Σσ² / n). Written to `1D/<det>/Combined/<sample>_<det>.dat`. With a
background chosen here, minus it at scale 1 (both are counts per transmitted
photon), T_s = T / T_background, and per mass or volume via
`saxspoint.absolute.scale_for`: `Subtracted/<sample>_<det>_sub.dat`. Merge
**one**: also `SAXS/Combined/<sample>_SWAXS.dat` (and `_SWAXS_sub.dat`) with
the SAXSpoint merge. **Level at the join** (`levels`): *keep the absolute scale* (default: both detectors are
per steradian, WAXS × 1, the factor measured and logged) or *scale WAXS to match* (`match_by`: *fit over the
overlap*, weighted least squares within ± `fit_width` (20 %) of the join, optional flat background; or *ratio
round the join*). `join_q` fixes the SAXS → WAXS join; a level difference over `level_limit` (10 %) or an overlap
under `min_overlap` (1 nm⁻¹) is warned. `1D/bl15_report.csv`: frames and
positions used and left out, T, background, units. Fingerprints in
`.swaxs_state/bl15_post.json`: a measurement is redone only when a frame, its
background or a setting changed. The per-frame files are untouched.

### 1. Metadata
- **CSV mode** (`metadata_format: csv`): the CSV lives in the folder one level
  above `SAXS/`/`WAXS/` (i.e. in `2D/`). The CSV whose filename stem appears in
  the raw name (with its `_NNNN` index removed) as whole `_`-separated words is
  used; the longest match wins. `run_scan1.csv` matches `run_scan1_0003.raw` and
  `sone_run_scan1_0003.raw`, but never `run_scan10_0003.raw`.
  The row read is the frame index from the filename (`run_0009.raw` → row 9;
  4 or more digits).
- **PDI mode** (`metadata_format: pdi`): reads `<frame>.raw.pdi`. If a WAXS PDI
  has no counters, the matching SAXS PDI is used.
- Required counters: an I₀ column (`i0`, `I0`, `Ion0`, `ion0`, `I0_diode`) and a
  beamstop column (`bstop`, `Bstop`, `bstop_diode`, `Bstop_diode`, `bs`).
- During a watch, a frame whose CSV has not appeared yet waits (no failure is
  counted) while new frames with the same filename prefix are still arriving
  (within 3 poll intervals), because the CSV is written when the acquisition ends.

### 2. Corrections and normalization
`*_corr = raw value − offset` (`i0_offset`, `bstop_offset`).

Transmission:
```
T = bstop_corr / i0_corr                                    (no air values)
T = (bstop_corr / i0_corr) / (bstop_air_corr / i0_air_corr) (both air values > 0)
```
T is clipped to [1e-6, 1]. With air values set, the air-corrected transmitted
flux (`I0·T_sample`) replaces `bstop_corr` in the bstop and absolute modes.

PyFAI divides every pixel by one scalar `normalization_factor` (NF) inside
`integrate1d`, so Poisson variances scale correctly (by 1/NF²). Exactly one mode:

| Mode | NF | Result |
|---|---|---|
| `bstop` (default) | `bstop_corr` | `I = counts/(I0·T)`: flux and transmission corrected (semi-absolute), standard at SSRL |
| `i0` | `i0_corr` | `I = counts/I0`: incident flux only, no absorption correction (the log warns) |
| `absolute` | `(bstop·d_cm)/K` | `I = K·counts/(I0·T·d)` = dΣ/dΩ in cm⁻¹; K = `absolute_calibration_factor` from a water or glassy-carbon standard (K = 1 is semi-absolute) |
| none (`[]`) | 1 | raw integrated counts |

There is no exposure-time division: `i0` and `bstop` already scale with flux ×
time.

Thickness `d`: `thickness` in metres if set; otherwise Beer-Lambert
`d = −ln(T)/μ`, with `μ_cm = xraydb.material_mu(compound, energy_eV, density)`
in cm⁻¹ (`d_m = −ln(T)/(100·μ_cm)`). This assumes `compound`/`density` describe
the bulk absorber in the beam (solvent or buffer); for dilute samples it is an
approximation. Thickness only affects the absolute mode.

Other pyFAI corrections: solid angle (default on), polarization
(`polarization_factor`, ≈0.95 to 0.99 for synchrotron; when unset the log warns),
2D dark and flat frames, mask, dummy pixels.

Frames are **skipped** (no `.dat` written) when: the corrected i0 or bstop is ≤ 0;
i0 or bstop is blank/NaN; or the integrated profile has fewer than 3 positive
points (a blank frame).

### 3. Output file
- Written atomically: pyFAI writes `<name>.dat.part`, the footer is appended,
  then it is renamed to `.dat`, so a watcher never sees a half-written file.
- Header: pyFAI's own `#` block (version, integration parameters, geometry).
  There is no `# q(nm-1) I(a.u.) sigma(a.u.)` column line; do not parse for one.
- Body: three columns, q (in `unit`, nm⁻¹ by default), I, σ.
- Footer: `# METADATA INFORMATION (YML FORMAT)` followed by `# <key>: <value>`
  lines holding only the raw beamline metadata (I0, Bstop, CTEMP, ...).
- The computed corrections (`transmission`, `thickness_m`,
  `normalization_factor`, `i0_corrected`, `bstop_corrected`,
  `calibration_factor`) are **not** in the `.dat`. They are only in the manifest
  under `files.<path>.metadata`.

### 4. Manifest
Each `.dat` is registered under `files.<path>` with `stage: reduced`,
`detector`, `keyword`, `scan_idx`, `metadata` (the corrections) and
`provenance` (operator, run id, timestamp, input file, and a config snapshot of
`npt_radial`, `error_model`, `mode`, `compound`, `normalization`,
`absolute_calibration_factor`, `unit`). Each run also stamps
`project_meta` (`users`, `last_run_by`, `last_run_at`, `last_run_app`,
`last_run_mode`). The operator is resolved by `src/operator_id.py`: hub operator
(`project_meta.current_operator`), then `SWAXS_USER_ID`, then the OS login.

## Why the normalization is correct
The detector records
```
I_meas(q) = I0 · T · t · ΔΩ · ε · (dΣ/dΩ)(q)        (+ background)
```
(`I0` incident flux, `T` transmission, `t` thickness, `ΔΩ` pixel solid angle,
`ε` detector efficiency), so `dΣ/dΩ = I_meas / (I0 · T · t · ΔΩ · ε)`. The
beamstop diode measures the transmitted flux, so `bstop ∝ I0·T` and `i0 ∝ I0`,
which gives `T = bstop / i0`.

`ΔΩ` is absolute on BL 1-5 since December 2026 (`bl15.solid_angle_absolute`):
pyFAI's `correctSolidAngle` divides only by the solid angle relative to the PONI
pixel (cos³), so the pipeline also divides by that pixel's own solid angle,
pixel area / distance² (3.6 × 10⁻⁹ sr on the SAXS detector at 2.86 m, 1.0 × 10⁻⁶ sr
on the WAXS detector at 0.17 m). The .dat values are then per steradian and the
two detectors are on one scale; before, WAXS read about 285 × too high against
SAXS. The manifest gives `solid_angle_sr` and `intensity_units` per file. The full
audit: `docs/audits/BL15_REDUCTION_AUDIT_2026_12.md`.

The modes overlap, so they are never multiplied. `["bstop", "absolute"]` would
give `NF = bstop²·d/K`, i.e. `I ∝ counts/(I0²·T²·d)`, and `["i0", "bstop"]` would
give `I ∝ counts/(I0²·T)`: both physically meaningless. `resolve_normalization`
collapses combinations with a warning: `absolute` + anything → `absolute`;
`i0` + `bstop` → `bstop`. Unknown terms are ignored with a warning.

References:
- Pauw, "Everything SAXS", J. Phys. Condens. Matter 25, 383201 (2013),
  https://doi.org/10.1088/0953-8984/25/38/383201
- BSRF absolute-intensity calibration, Nucl. Instrum. Methods A (2018),
  https://www.sciencedirect.com/science/article/abs/pii/S0168900218306260
- EMBL BioSAXS data-reduction notes (Kikhney),
  https://www.embl-hamburg.de/biosaxs/courses/embo2012/slides/data-reduction-processing-kikhney.pdf

## Uncertainty σ(q)
σ comes from Poisson counting statistics: with `error_model: poisson` pyFAI uses
`σᵢ² = max(1, signalᵢ)` per pixel and propagates it through dark, flat, mask and
the normalization factor inside the same `integrate1d` call
(`src/reduction/core.py`), so σ is divided by the same scalar as I.

Limits worth knowing before quoting error bars:
1. Nothing checks that `.raw` holds unprocessed photon counts. If the detector
   firmware applies gain, flat or dead-time corrections first, Poisson σ is wrong.
2. With no WAXS mask (`mask_files.waxs: null`), dead pixels feed into I and σ.
3. `dummy`/`delta_dummy` are unset by default, so a firmware sentinel value for
   bad pixels would be integrated as signal.
4. No azimuthal cross-check or blank-frame χ² check is run.

Full treatment: `docs/ERROR_PROPAGATION.md` §2. Further reading: Sedlak, Bruetzel
& Lipfert 2017, J. Appl. Cryst. 50, 621-630
(https://doi.org/10.1107/S1600576717003077); Kieffer et al. 2025, J. Appl.
Cryst. 58, 138-153, pyFAI's error-model citation
(https://doi.org/10.1107/S1600576724011038).

## config.yml reference
```yaml
# Required (missing keys raise KeyError)
data_directory: /path/to/2D
poni_directory: /path/to/poni
poni_files:      {saxs: atT_SAXS.poni, waxs: atT_WAXS.poni}
mask_files:      {saxs: RT_SAXS_mask_03.edf, waxs: null}   # null = no mask
detector_shapes: {saxs: [1043, 981], waxs: [195, 487]}     # [rows, cols]
compound: C2H4
energy_keV: 12
density_g_cm3: 0.92
mode: SWAXS                 # SAXS | WAXS | SWAXS
metadata_format: csv        # csv | pdi
npt_radial: 1000            # no default
error_model: poisson        # no default; poisson | azimuthal

# Optional (defaults shown)
thickness: null             # METRES (0.001 = 1 mm); null = from transmission
normalization: [bstop]      # bstop | i0 | absolute; one mode; [] = raw counts
absolute_calibration_factor: 1.0   # K for absolute mode
unit: q_nm^-1               # q_nm^-1 | q_A^-1 | 2th_deg | 2th_rad
correct_solid_angle: true
polarization_factor: null   # null = skip; ~0.95-0.99 for synchrotron
radial_range_min: null      # in `unit`; applied only if BOTH are set
radial_range_max: null
azimuth_range_min: null     # χ in degrees; applied only if BOTH are set
azimuth_range_max: null
dummy: null                 # pixel value treated as masked
delta_dummy: null           # tolerance around dummy
dark_files: null            # {saxs: file, waxs: file}, 2D dark frames
flat_files: null            # {saxs: file, waxs: file}, 2D flat fields
i0_offset: 0.0              # scalar diode dark-current offsets
bstop_offset: 0.0
i0_air: 0.0                 # empty-beam readings; 0 = not measured
bstop_air: 0.0
output_directory: null      # null or "" = 1D/ beside data_directory
saxs_filename_prefix: ""    # stripped from output names
waxs_filename_prefix: ""
beamline: {type: "1-5", data_format: raw}   # data_format = frame file extension
```
`dark_files`/`flat_files` are 2D frames applied pixel by pixel; they are
unrelated to the scalar `i0_offset`/`bstop_offset` diode corrections.

## SAXSpoint 700 (Anton Paar, SAXSdrive .h5z files)

Choose **SAXSpoint 700** in the left column (Instrument); the tabs on top are Setup | Run & monitor.
Setup has the processing-order strip, a warning line when something stops the reduction (no data, missing
calibration), **Test on one file**
(reduces one measurement, writes nothing: image with mask and beam centre, beam images, T checks, the
curve with the stored and the calibrated distance), and nine step cards, each with a **Guide** tab.
Settings are saved as soon as they change. Four options are still marked "not built yet" and cannot be
used: the SAXS + WAXS module, Born Again export, and the line-focus profiles in PDH / ATSAS exports
(no data or format to check them on).
**Tiles**: Setup step 7 "Tiles used" leaves a tile out of every measurement of one configuration; Inspect →
Tiles compares each tile with the centre tile, previews the curve without some tiles and leaves them out
of one measurement (with a reason). The centre tile is always used; the tile beside the beam is step 2's.
**Inspect** (third tab, SAXSpoint only) shows one reduced sample, every distance and source: what was used
per configuration (distance and calibration, beam centre, I₀, T as in the file, the Blank's T and T
used, masks and holder-shadow cut, frames, corrections, flags, seam and SAXSanalysis comparison), the 1D
curves (each configuration, merged, after background, the Blank; log / linear, q range, error bars) with which
configuration was used where, the 2D images the pipeline wrote, and on request the beam images of each
configuration (direct, through the sample, T per pixel, T within 2-20 px). It reads the reduction's files; the
beam images are read from the raw files again. Nothing is written.
Run & monitor is the same tab as for BL 1-5 (Run now = one pass over the folder; Watch for new files =
a pass every N seconds).

- **Folders** (they follow the hub project; change the project in the hub and the page reloads them):
  data = `<project>/2D` by default (no SAXS / WAXS subfolder: one SAXSpoint measurement holds both; the
  reactor copies SAXSdrive's `frames/<sample>/<config>/` tree there), or the SAXSdrive folder itself;
  output `<project>/1D`; calibrations and masks `<project>/poni`; settings `<project>/SAXSpoint700_config.yml` (an older `saxspoint.yml` is read once and saved under the new name)
  (folders inside the project are saved relative, so a moved project still works). A relative path typed
  in Save or load config means inside the project. A running SAXSpoint watch stops when the hub switches
  project (it never writes into the old one) and resumes for the new project if it was running there;
  settings changed while watching are used from the next pass.
- **Data**: the SAXSdrive experiment folder, or the project's 2D folder when the reactor copies files.
  Sample names come from the measurement folders, e.g. `frames/FAU_C1/FAU_C1_000_SAXS_CuSource/` gives
  `FAU_C1`; the file's own sample field is the experiment name. A `2nd measurement` subfolder is a repeat
  (index 0002). Folders or files matching `*LaB6*`, `*AgBeh*` are standards and are not reduced.
- **Calibration**: one entry per stored distance and source (Cu / Mo), in
  `poni/saxspoint_calibration.json`: a distance, or an offset added to the stored distance (the
  SAXSanalysis calibrations give +11.76 mm at 478 mm and +11.81 mm at 59 mm). Missing = refused.
- **Normalisation**: I = counts / (t · I₀ · T · ΔΩ) with ΔΩ absolute, so distances agree; I₀ is the file's
  flux_entering_sample as stored, **not** × low_absorber_attenuation (57 Cu, 55 Mo). With that factor
  (December 2026, removed the same month) the fumed-silica sample SiO2_D3 came out 57× below absolute: its
  Porod level (395 m²/g) and its independent-atom scattering at q = 40-60 nm⁻¹ both agree within about
  10 % without it. So the scale is SAXSanalysis' partial absolute (§6.2.9, §8.1.1: no standard needed) and,
  per mass in step 8, cm²/g (per sr), **absolute without a standard**: the EIGER2 counts photons and measures
  I₀ and T with the same pixels, so the counts cancel (SAXSanalysis manual §6.2.9, §8.1.2: "no measurement of a
  calibrant is needed"; SAXSpoint 700 Reference Guide §2.12). Water or glassy carbon is an optional cross-check
  (K ≈ 1 expected); a K entered multiplies the result. Detector efficiency (matters for Mo), flat-sample
  self-absorption, polarisation p = 0. Reduction files are partial absolute (× sample amount); per mass or
  volume is step 8, after the Blank is subtracted.
- **Masks**: the beamstop moves with the detector (one shadow, disc + arm, on the same pixels in every
  tile); the tile the direct beam falls next to is left out by default (in it the beam is not behind the
  beamstop, and on the Blank it reads 1.3-3.4x the centre tile at every shared q; the other tiles cover that q); the sample-holder shadow at high angles
  is found automatically (isotropic samples; switch off for oriented ones) and the data are cut where it
  covers most of the ring (2θ = 44° on the reference Extreme WAXS panoramas). It is set per configuration
  (**anisotropic samples — fibres, films, oriented or flow-aligned material, textured powders: set it off for every configuration, since the search and the brightest directions take real anisotropy for shadow**; default off for SAXS, on for WAXS, and for Extreme WAXS "brightest directions only": above 2θ = 20°
  only the part of each ring within 5 % of its brightest 10° wedge, because the holder's countersunk hole
  dims each ring by 10-30 % smoothly with direction at 59 mm). The search runs on the image divided by its mean
  round each ring, so a sharp Bragg ring is not taken for a shadow (before December 2026 it was, which left
  gaps in the 1D curves).
- **Output**: `1D/SAXS/Reduction/<sample>_0001_SAXS.dat` (q < 7 nm⁻¹), `1D/WAXS/Reduction/<sample>_0001_WAXS.dat`,
  `<sample>_Mo_0001_WAXS.dat`; each configuration in `Reduction/extra/`; reports in `1D/reports/`.
- **Background and absolute scale** (step 8, December 2026; merge and output became step 9): per
  configuration and source the Blank's same configuration is subtracted (When to merge = After background),
  then, optional and per sample, **Per mass or volume** (on top of step 5's normalisation, which is already
  absolute per photon and steradian, "partial absolute": the EIGER2 counts I₀, T and the scattering with the same
  pixels, so no standard is needed; SAXSanalysis §6.2.9, §8.1.2): *off* (default), *per mass* I/m in cm²/g with the areal mass
  m = −ln(T/T_Blank)/(µ/ρ) from each configuration's own T (µ/ρ from the composition, a chemical formula, via
  xraydb at the file's energy; no thickness or density needed: powders, pellets), or *per volume* I/t in cm⁻¹
  (t given, e.g. a capillary, or t = m/ρ with a density). The result is absolute (cm²/g or cm⁻¹, per sr). Water or glassy
  carbon (Standard check) is an optional cross-check, K ≈ 1 expected; a K entered multiplies. Composition, density and thickness
  are per sample-name pattern: samples without one stay partial absolute (not per mass), and so do the Blank, the standards (LaB6,
  AgBeh, Water, GC, Glassy in the name) and samples with T/T_Blank ≥ 0.99. The scaled curves are merged; a
  configuration not per mass while others are is left out of the merge (logged). Check: the areal
  mass from Cu and Mo at one distance must agree within 5 %, else flagged (wrong composition or another spot).
  On the reference data with composition SiO2, MFI and MOR agree within 1 %; the Ni-loaded samples give Mo
  about 2× Cu (Ni absorbs much more above its K edge, 8.3 keV): give their real composition. The header of
  each `*_sub.dat` has a "Units:" line (per configuration T/T_Blank, µ/ρ, m ± error or t) and the full report (below); the manifest
  has `absolute_units.per_configuration`; Inspect shows "Units (step 8)". With When to merge = Here (before
  background) everything stays partial absolute. Code: `src/reduction/saxspoint/absolute.py`.
  **Many samples: the sample table** (step 8, shown with per mass / per volume): a CSV or Excel file in the
  project, one row per sample or part of a name, columns `sample`, `composition`, `density_g_cm3`,
  `thickness_mm` (found by name in any case and order; also name / formula / density / thickness; other
  columns such as notes are ignored; blank = not given; names match in any case, the longest match wins).
  It is the only place for per-sample values on the page (the page keeps one thickness for all, e.g. a
  capillary, or the protocol's). Press **Check**: rows read, rows with a bad formula or number (row number
  given, left out), samples that will not be put per mass, and what each sample will use and from which row. Read
  again whenever it changes, also during a run: a change (or any step-8 setting) redoes only the merges after
  background, not the reductions. The `_sub.dat` header says which row was used. (`composition_by_name` and
  the like still work from the YAML and win over the table for the same name.) Code: `src/reduction/saxspoint/sample_table.py`.
- **Joins and levels** (step 9; December 2026 the page shows only join at q, level at the joins, match by and the warnings; the rest below is under *Advanced*). **Overlap rule** (default *lowest error wins*): at each q the configuration with the lowest error per
  unit q (σ/I × √bin width, over ±3 % in q) is used, a finer one kept while within 1.5 × the best. Every
  point is a measured point of one configuration (peaks keep their resolution); the noisy end of a
  configuration is replaced by the next; a configuration's gaps (module gaps, holder shadow) are filled
  from the next one and never bridged by a straight line. The q ranges used are in the file header
  ("used:"). Also: *finest wins*, *weighted* (averages only where the curve is smooth). Overlap ratios
  are flagged. **Level at the joins**: *keep the absolute scale* (`merge.scale: none`, default: every configuration × 1, the factor at each join measured and reported) or *scale to match* (`scale: match`), *match by* (`match_over`) **fit over the overlap** (`fit`: weighted least squares of s·I (+ flat background, `fit_background`) within ± `fit_width` = 20 % of q round each join, peaks left out; Irena / NIST) or **ratio round the join** (`join`: integrated intensities within ±6 %, no step at the join; best on the reference run). Factors are chained. Each join's factor, overlap range and method are in the header; a level difference above `overlap_limit` (10 %) or an overlap under `min_overlap` (1 nm⁻¹) is flagged. **Join at q** (`merge.join_q`, up to 5 values in nm⁻¹) fixes the hand-overs for every sample, so a peak always comes from the same configuration (resolution); blank = automatic, in the valley before a peak (a join is never on a peak). Ozge_Anjani uses 4.75 / 15 / 33 (Cu agrees with Mo within 5 % up to 34 nm⁻¹ after background); the outer 3 % of each configuration's q range is left to the next one (`merge.end_trim`; panorama corners read high), and every configuration is used to the end of its reliable range before the next one takes over, longest distance first and Cu before Mo (`merge.use_to_end: ['*']`): the reliable end is where its running relative error passes max(15 %, 3× its median) (`merge.reliable_rel`) or its level departs >30 % from the next configuration (Extreme WAXS Cu beyond q ≈ 35 nm⁻¹); a hand-over is moved off a Bragg peak; the last configuration loses its noisy tail (Mo above ≈ 80 nm⁻¹) (on the
  reference zeolites Extreme WAXS is about 10 % low: another illuminated spot).
- **Data-file report** (every .dat, December 2026; `src/reduction/saxspoint/report_header.py`): after the short
  lines the platform reads (Sample:, Overlaps:, used:, Level at each join:, Units:, Flags:) eight numbered sections:
  [1] file and raw files used, [2] columns and units (q nm⁻¹; I, partial absolute or cm² g⁻¹ sr⁻¹ absolute; σ),
  [3] every correction in order with on/off, value and method (polarisation with the pyFAI convention, self-absorption
  with its formula, x = −ln T and A at the largest angle), [4] sample amount, [5] detector (threshold: not in the
  SAXSdrive files, so "not recorded in the raw file"), [6] conditions (chamber, holder from *.Experiment.xml, file
  times; pressure and sealing not recorded), [7] merging, [8] Blanks (with their raw files) and standards. Each
  subtracted setting is also written on its own (`1D/<det>/Subtracted/extra/<sample>_<config>_<source>_<idx>_<det>_sub.dat`);
  merged files have a 4th integer column, the setting of each point (1 SAXS Cu, 2 WAXS Cu, 3 ExtremeWAXS Cu,
  4 ExtremeWAXS Mo).
- **2D images** (step 9, on by default): per measurement a detector image (tiles stitched, mm from the beam)
  and a q-map (q_x, q_y, transmission), counts per pixel over the frames used, in
  `1D/SAXS/Reduction/2D/<sample>_<config>_<source>_0001_detector.png` / `_qmap.png`. Figures as PNG, JPG,
  TIFF, PDF or SVG; the arrays optionally as NPZ (with axes), 32-bit TIFF or EDF. Every measured pixel is
  shown (the holder shadow is left in, as a check of the 2θ cut); colour scale from the data.
  **Cake** (tick it): counts per pixel against q (400 bins) and χ (180 bins of 2°; 0° right, 90° up).
- **Stitched 2D**: step 7 no longer has its own stitched-image block (it repeated step 8's 2D images and
  step 6's q-map and cake); overlaps come from one tile (farthest from its edge), not an average.
- **T relative to the Blank** (step 5, auto): at 59 mm the sample sits next to the detector and the Blank
  reads T = 1.026 (Cu) / 1.019 (Mo); T is divided by the Blank's T of the same configuration where it is off 1
  by more than 0.5 %. Extreme WAXS and WAXS still differ by up to about 10 % on some powders after this and
  after each configuration's own Blank (different part of the sample in the beam): merge after background,
  and keep Extreme WAXS / Mo in their own files (always written) or use scale to match knowingly.
- **Merge after background** (step 8, Background): each configuration minus the Blank's same
  configuration and source (scale 1; per configuration the latest Blank measurement that has it), then
  merged: `1D/<det>/Subtracted/<sample>_0001_<det>_sub.dat`. Samples are redone when a Blank arrives; a
  configuration without a Blank is left out. Don't also run the Background app on these samples.
- **Calibration check, 59 mm LaB₆ (December 2026)**: with the +11.8 mm offset and the beam-image centre the
  rings are off by up to +0.40 % (q too high); Fit now gives 70.99 mm with a ring-fit centre 3 px above the
  beam-image one, worst ring 0.19 %. Fit now now tries the distance fit and the ring fit (distance + centre,
  + tilt if ticked) and applies the one with the smallest worst ring error; the other source at that
  distance gets the same distance, with its own beam-image centre. The 478 mm LaB₆ file is one centre
  tile (q ≤ 6.9 nm⁻¹, below the first LaB₆ ring at 15.1), so it cannot calibrate 478 mm: measure AgBeh
  there, or a LaB₆ panorama. There is no standard at 1598 mm in this experiment.
- **Stopping**: Run now has a Stop button; Stop, or switching Watch off, ends the pass after the measurement in
  progress (a few seconds; the badge shows "Stopping…"). Finished measurements are kept and not redone; the
  rest are taken up on the next run. Progress is saved after every measurement, so even a killed app loses
  at most the measurement it was on.
- **Merge first, then split at q** (step 8, Output files): one merged curve over the whole q range, cut at
  the q values you give (one value → `_SAXS.dat` below and `_WAXS.dat` above; several → `_q0_`, `_q1_` …),
  optionally keeping the merged curve in `Reduction/extra/<sample>_0001_merged.dat`. Same numbers as
  "split at q" with this point-by-point merge; the order is guaranteed and several cuts are possible.
- **Background app**: choose **Fixed scale = 1.0** for these files (its default, auto, would rescale
  data that are already divided by I₀ and T).
- **Calibration tools** (step 4): *Fit now* fits the distance to a standard's rings (AgBeh, LaB6, Si,
  Al2O3) found in the data folder; *Apply* adds it to the table; *Update overlay* runs the Test card on the
  standard with the q check (limit 0.5 %). Beam centre *by click* on the Test image.
- **Detector tilt** (step 4, Fit now, tick *detector tilt*): ring points are taken in azimuthal sectors
  (*points per ring* × q per turn, over the *part of the ring used*), and pyFAI's geometry refinement fits
  distance, beam centre and tilt (rot1, rot2) on the centre tile; the tilt holds for every tile. It is
  kept only when it lowers the ring rms by 10 % or more, else Apply stores distance and centre without it.
  It needs wide angles (LaB₆ at the WAXS position); on the reference 59 mm LaB₆ the tilt did not help
  (rms 0.096° both ways), so the reference calibrations stay untilted. A .poni with a tilt is used as is.
- **T spread over the beam core** (step 5): off by default (0). Strongly scattering samples spread the
  transmitted beam (LaB₆ about 120 %, FAU 10 %), so set a limit only for weak scatterers.
- **Desmearing** (Advanced, line collimation): Lake with a rectangular slit length, or a beam profile
  file: text with x (mm on the detector), weight along the slit and optionally across it (needed for
  length + width), or a SAXSdrive .h5z of the beam (its direct-beam image is projected). The profile is
  centred, smoothed and resampled; only q units are desmeared.
- **Export names** (step 8): also *frame number* (per-frame exports, with "each frame" in step 3) and
  *sample X / Y* (mm, from `entry/data/sample_x`, `sample_y`); temperature now comes from the file.
- **Masks drawn** on the Test image (step 2, Create by drawing): rectangle 2 clicks, pie centre + 2,
  arc centre + 3, polygon clicks + double-click; Save as .edf writes `poni/mask_<sdd>mm.edf`.
- **Protocol** (step 1): with `Samples.xml` next to the data, names by holder position (C1 → FAU) and,
  with Later configurations = wait, the merge waits for the planned distances (2 h at most).
- **Absolute-scale check** (step 5): water (expected value by temperature) or glassy carbon (certified
  curve) gives K, stored and applied after the Blank is subtracted.
- **Extras**: sectors, azimuthal I(χ), cake, q-map, line cuts, GISAXS cuts, stitched image, per-frame and
  per-file curves, resampled copy, log copy for fitting; exports PDH / ATSAS / NeXus; comparison with a
  SAXSanalysis export (counts, like for like).
- Routes: `/api/instrument`, `/api/saxspoint/settings`, `/calibration`, `/scan`, `/test` (one
  measurement, writes nothing), `/fileinfo`, `/standards`, `/fit`, `/mask`, `/template`, `/abscheck`,
  `/config`, `/run`, `/monitor/start|stop|status`.

### SAXSpoint 700: long unattended and autonomous runs

How the SAXSpoint reduction stays up for days:

- **Nothing kept in memory between measurements:** each measurement's images are read, reduced and freed
  (del + gc), pyFAI's caches are reset, every figure is closed; merging reads the per-configuration files back
  from disk. Each pass starts from the files and the state on disk. Measured: about 0.3 MB more per 10
  measurements (the state itself), a pass over 120 unchanged measurements 0.06 s. The pass summary carries the
  process memory (`memory_mb`) so a monitor can watch it.
- **Progress is never lost:** each finished measurement is appended to a journal
  (`.swaxs_state/saxspoint_reduction.journal`, one line), the full state is written at most every 20 s and at the
  end of a pass; a crash or a kill replays the journal on the next start.
- **One bad file does not stop the run:** a measurement whose reduction fails is logged and skipped for this
  pass, tried again on the next ones, and after 3 failures with the same files left alone until they change (or
  Reprocess). A failed merge is retried on the next pass. A failed pass is logged and the watcher goes on.
- **Files still arriving:** a file younger than "file complete" is not read; a panorama waits while its newest
  tile is under 5 min old (automatic tile count) or until its tiles are in.
- **Bounded output:** each rewritten merged file goes to superseded/ once per new configuration of that
  sample; the live log keeps the last lines only.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| q range looks wrong | PONI does not match the detector (SAXS vs WAXS), `poni_files` points at the wrong file, or the distance in the PONI is off. Recalibrate in Geometry Calibration. |
| Transmission > 1 (warned when thickness is auto) | Without air values T is only the raw bstop/I0 diode ratio, so > 1 can be normal; it is clipped to 1 and the derived thickness becomes 0. With air values: wrong offset sign, beam drift, or bad `i0_air`/`bstop_air`. Set an explicit `thickness` for absolute work. |
| Very low transmission (< 0.02) | Sample too thick, beam off-centre, or sample dried on the window. |
| Negative I at high q | Not expected here: reduction does no background subtraction. Negative values appear after subtraction of noisy data; cut q_max before analysis. |
| Hot pixels or streaks | Check the mask `.edf` covers bad pixels and the beamstop; set `dummy` if the detector flags dead pixels with a value. |
| "No CSV matching ..." | CSV mode: no CSV in `2D/` whose name appears in the raw name as whole `_`-separated words. During a watch this waits while the acquisition is still producing frames. Check `metadata_format`. |
| "'i0' (or 'bstop') not found in metadata" | Wrong `metadata_format`, or the CSV/PDI lacks an I0/Bstop column. |
| "Could not parse frame index" | The raw name has no `_NNNN.` index (4+ digits), needed to pick the CSV row. |
| "I0_corrected ≤ 0" / "Bstop_corrected ≤ 0" | The offset is larger than the reading; the frame is skipped. Offsets should be the shutter-closed reading. |
| "integrates to no signal" | Blank frame (zero exposure, shutter closed, or a mask covering everything); skipped. |
| "failed 3×, skipping until restart or Retry failed" | Fix the cause, then **↻ Retry failed**. |
| Run now refused: "The file monitor is running" | Only one of Run now / Watch can run; the watcher is already reducing new files (or is still stopping). |
| Watch refused: "A one-shot run (Run now) is in progress" | Only one of Run now / Watch can run. Wait for the run to finish, or Stop it, then start the watcher. |
| Watch refused: "The previous monitor is still finishing" | Stop was pressed and the old watcher is still on its current frame. Press Start again in a few seconds. |
| Restart re-reduced old frames, or did not | Run now redoes frames not seen this session; use Watch (which skips existing output) unless you want a full redo. |
| KeyError `npt_radial` / `error_model` | Both are required in `config.yml`. |

## API routes

| Route | Purpose |
|---|---|
| `GET /api/health` | `{"status": "ok", "app": "reduction"}` |
| `POST /api/set_project` | `{path}` from the hub; sets `SWAXS_PROJECT` |
| `GET /api/project` | `{project_root}` |
| `GET /api/browse?path=` | Folder browser |
| `POST /api/run` | One-shot run with the config in the body (409 if the watcher runs) |
| `POST /api/run/stop` | Stop the one-shot run after the current frame |
| `POST /api/monitor/start` | `{config, interval, reprocess_existing}` start the watcher (409 while Run now is active or the previous watcher is still stopping) |
| `POST /api/monitor/stop` | Stop the watcher |
| `GET /api/monitor/status` | `{monitoring}` |
| `POST /api/retry-failed` | Clear failure counts (old name `/api/reset` still works) |
| `GET /api/stream` | Server-sent log stream |
| `POST /api/save-config` / `POST /api/load-config` | Write / read a YAML config at `path` |
| `GET /api/list-dat?dir=` / `GET /api/dat-data?file=` | List `.dat` files / read one |
| `GET /api/list-raw?dir=` / `GET /api/raw-image?file=` | List `.raw` files / render one as an image |
| `POST /api/bl15/scans` | BL 1-5 step 1: `{config}` → every scan with its role, frames, dark and empty-beam scan |
| `POST /api/bl15/qcheck` | BL 1-5 step 4: `{config}` → ring positions of each reduced q standard against their known q |

### Settings changed outside the page (December 2026)
The SAXSpoint Setup page saves on every change, from the version of SAXSpoint700_config.yml it loaded. If the file
was changed elsewhere in the meantime (another window or computer, a text editor, a script), the changes are merged:
settings changed only in the file are kept, a blue notice lists them, and the page shows the file. If the same setting
was changed in both places nothing is saved and an orange banner offers *Use the file's settings* or *Keep this
page's settings (overwrite)*. The page checks the file every 10 s. BL 1-5 *Save as YAML* asks before overwriting a
file that changed since it was loaded, or that the page never loaded.

### X-ray fluorescence in the Mo data, and the join level near peaks (December 2026)
Mo Kα (17.48 keV) excites Ni (K edge 8.33 keV) and elements up to Y; Cu Kα (8.05 keV) does not. A Ni sample's Mo
curve therefore sits on a flat extra level (Ni Kα 7.5 keV counted by the EIGER2 unless its threshold is above it,
about 9 keV; the files do not record the threshold) that the Blank does not hold. Setup step 8, **X-ray
fluorescence** (`fluorescence`: auto / on / off; auto when the composition has such an element) subtracts the
median of I(Mo) − I(Cu) over the upper part of their overlap (peaks left out, scale kept 1); the header lists it.
Reference run: 10-29 % of the Mo level for the Ni samples; Cu → Mo ratio 1.00-1.08 afterwards. Join level: a typed
join beyond the finer configuration's reliable end measures just below that end, and the whole-overlap ratio when the
window is mostly on peaks (FAU 0.90 instead of 0.63). The settings' absolute levels agree within about ±10 %.

