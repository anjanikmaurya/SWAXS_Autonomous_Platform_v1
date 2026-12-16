# Changelog

Notable changes, newest first. Point-in-time detail lives in `docs/audits/`;
this file is the running summary. Dates are when the work landed on `main`.

---

## December 2026

### SAXSpoint live log: steps, the file being reduced, one line per result

- A header per step: "Step 1 of 3 · 2D → 1D", "Step 2 · merge (before background, for reference)", "Step 3 · subtract
  the Blank, scale per mass, merge → Subtracted/".
- Before each measurement: "… 12/54  FAU_C1 · WAXS Cu · 478 mm · 6 file(s): <first file name> …"; after it:
  "✓ FAU_C1 · WAXS Cu · 6 tile(s) · T 0.369 · 977 points · 6.5 s".
- Each merged sample: "✓ FAU_C1 → 1D/SAXS/Subtracted/FAU_C1_0001_SAXS_sub.dat", with its notes and warnings on
  their own indented lines below it (fluorescence removed, mass per area Cu vs Mo, levels at a join). Join warnings of
  the files before background (which still hold the holder and air) stay in their headers when the subtracted files
  are made too.
- Plain wording for the checks (transmission file vs beam images, incident-beam drift, mass per area), "Extreme WAXS"
  instead of "ExtremeWAXS".
- Summary: "── Done in 4 min 12 s: 54 of 54 measurement(s) reduced, 0 refused · 28 file(s) written · 6 warning(s)" and
  which files to use.

### SAXSpoint: fewer, clearer warnings

- The ratio of every pair of configurations over their whole shared range (e.g. SAXS against Extreme WAXS Mo,
  different resolution) is no longer a flag: it stays in the header (Overlaps, section 7). The log, the Flags line
  and the manifest keep what matters: the level at each join when it is off by more than 10 % ("levels differ by
  -13 % at the join; corrected by scale to match" or "not corrected"), a too narrow overlap, and the T checks.
  Without a join report (weighted average) the pair ratios are flagged as before.
- Ozge_Anjani: LaB6 / Lab6 added to the standards, so they are used for calibration and no longer reduced as samples.

### Settings protection: a page opened before the update can no longer reset the file

- A Reduction page opened before the settings protection was installed sends no file version; it reset the
  Ozge_Anjani settings twice (geometry back to file + offset, the sample table back to an absolute path). A save
  without a version is now refused when it differs from the file (409, "this page is older than the settings file:
  reload it"); it goes through only when it changes nothing.

### SAXSpoint: join level not taken from peaks, ±10 % stated, X-ray fluorescence correction for Mo

- **Join level**: with a typed join beyond the finer configuration's reliable end the window was cut to its last
  points (FAU at 15 nm^-1: 14.2-14.6, the flank of the 14.6 peak) and gave 0.63-0.75 for FAU and Ni/FAU against
  about 0.9 from the whole overlap. Now (`merge.join_window_ok`) the window moves just below the reliable end, and when
  it is mostly on peaks the whole-overlap ratio is used, said in the header. Extended-WAXS factors on the reference
  run: 0.87-0.99 (FAU 0.90, Ni/FAU 0.89; SiO2 0.95), no longer 0.63.
- **±10 %**: every header now says the absolute levels of the measurement settings agree within about ±10 % (each
  sees its own spot of the sample), next to the measured ratios.
- **X-ray fluorescence** (new, Setup step 8, `fluorescence: auto | on | off`, default auto;
  `src/reduction/saxspoint/fluorescence.py`): Mo Kα excites Ni (and elements up to Y), Cu Kα does not; the flat glow
  is not in the Blank. Auto applies it when the sample's composition has such an element: the median of
  I(Mo) − I(Cu) over the upper part of their overlap (0.6 q_join to q_join, peaks left out, scale kept 1) is
  subtracted from Mo, listed in the header's corrections. Reference run: 10-29 % of the Mo level for the Ni samples;
  Cu → Mo ratio 1.00-1.08 afterwards (0.73-0.88 before; non-Ni samples 0.98-1.11).

### Reduction: project switch, stale config.yml, image rendering, manifest cost (O10, N14, O3)

- **O10**: switching the hub project now stops a running BL 1-5 monitor (after its current file) with a log line; it
  used to keep writing into the old project. The SAXSpoint watch already stopped.
- **Stale config.yml**: BL 1-5 runs now belong to the hub project: a blank `output_directory` means `<project>/1D`
  (was `<data_directory>/../1D`), manifest, steps 7-9 state and run records go to the hub project, and a config whose
  data or output folder is outside the project is said once in the log.
- **N14**: images are rendered one at a time (`src.plot_lock.locked` on the reduction and average render functions).
- **O3**: `src.manifest.put_file_entries` writes reduction's per-frame records as single rows (7.7 ms instead of
  307 ms per frame with 20 000 entries; used by BL 1-5 and SAXSpoint); every full save now rewrites only rows that
  changed; manifest.json is exported compact and, from the per-frame path, at most every 20 s
  (`SWAXS_MANIFEST_JSON_EXPORT_S`); the watchdog reads the DB instead of the JSON copy.

### Reduction app audit (December 2026)

- Checked: 310 reduction tests; static checks (pyflakes, ruff bug rules: no undefined names, two loop-closure warnings
  are used in the same iteration); every GET route (none fails on a real SAXSpoint project) and every POST route with an
  empty body (all answer 200/400/409, none crashes); the page has no duplicate ids, no JS errors on load for either
  instrument, and every Guide link to /repo resolves.
- Fixed: the SAXSpoint warning line (no data, missing calibration, settings not saved) had been removed with the Ready
  bar and went to the browser console only; it is back at the top of Setup, shown only when there is a warning.
- Fixed: `/api/dat-data` and `/api/raw-image` answered 500 for a missing file; now 400 with the reason.
- CLAUDE.md: the reduction app's imports from src/ brought up to date.
- Still open (OPEN_DEFECTS.md): O3 manifest write cost (reduction writes once per frame), O10 / project switch while a
  BL 1-5 monitor runs, the stale config.yml that relocates the 1D folder, N14 pyplot from a worker pool.

### Settings files are never overwritten silently (Reduction, both instruments)

- Found the hard way: a Reduction page opened before SAXSpoint700_config.yml was edited elsewhere saved its old values
  back over the new ones (the SAXSpoint Setup saves 0.6 s after every change), with no message.
- SAXSpoint 700: every load and save carries the file's version (`settings.file_version`, `remember`,
  `save_checked`). A save from an older version is merged key by key: what changed only in the file is kept, what
  changed only on the page is saved, and a notice lists the file's changes; the same setting changed in both
  places is refused (HTTP 409) with a banner at the top of Setup: "Not saved: ... changed outside this page" and
  two buttons, Use the file's settings / Keep this page's settings (overwrite). The page also checks the file every
  10 s (`/api/saxspoint/settings/version`) and shows the new settings with a notice when it changed.
- Tables built from the scan (tiles left out, expected tiles, mask files) are no longer saved empty when a change is
  made before the scan has filled them.
- BL 1-5 "Save as YAML": refused (409) when the file changed since the page loaded it, or exists and was never
  loaded; the page asks before overwriting (`src/utils/file_guard.py`).

### SAXSpoint: the i0_absorber switch removed

- It had been ignored since early December (I0 is used as stored; the x57 / x55 absorber factor made the scale 57x
  too low on fumed SiO2). The field is gone from `IntegrationOptions`; old settings files that still have it load
  as before (unknown keys are skipped). Ozge_Anjani's settings file no longer lists it.

### SAXSpoint step 9: "Joins and levels" simplified, Guide rewritten

- The Overlaps / Merge weights rows (eleven settings) became one row, **Joins and levels**, with only what changes
  the merged curve: join at q, level at the joins, match by (fit width, flat background), and one warning line
  (levels differ by more than % / overlap narrower than nm^-1). The overlap rule, its tolerances, the weighted-average
  options and the weights moved into a closed **Advanced** block. Setting names and saved files are unchanged.
- Guide for step 9 rewritten: each setting, what it does and when to use it, and Methods and references (Irena /
  Nika Merge, Kline 2006 NIST, BioXTAS RAW, Skou 2014, Pauw 2017, SAXSanalysis 6.2.9 and 8.4).
- "Born Again" spelt BornAgain; the outdated "never rescaled silently" hint removed.

### BL 1-5 data files get the same 8-section report as the SAXSpoint 700; all apps checked

- `src/reduction/bl15/report.py`: every BL 1-5 frame and every steps 7-9 file (Combined, Subtracted, SWAXS) now
  has the same eight sections as the SAXSpoint 700 files: [1] file (raw file, scan, frame), [2] columns and units
  (relative without K), [3] corrections in the Pauw 2017 order, [4] sample amount, [5] detector (Pilatus, pixel,
  sensor, distance, energy; threshold not recorded), [6] conditions (count time, position from the name, CTEMP /
  PRESS when recorded, the raw file's time), [7] merging, [8] dark, empty beam, background, .poni, K.
- Checked on real data (Nylon BL 1-5 frames + steps 7-9; Ozge_Anjani SAXSpoint per-setting, subtracted and
  merged 4-column files): `read_dat_data_metadata`, `q_unit_from_header` / `q_to_nm` (analysis, analyzer),
  the assistant's and hints' loaders and its Angstrom check, `np.loadtxt`, quality, background, and the average
  app's `read_folder` all read every file with the right rows, nm^-1 and the footer. Regression test added.

### BL 1-5 audit: correction steps in every .dat header; per-mass units stay relative without K

- New `src/reduction/bl15/report.py`: every reduced frame's .dat header lists the corrections numbered in the
  order applied, with Pauw et al. 2017 step codes, on/off, the value used and the method: [DS] read (energy,
  distance), [MK] mask, [DT] count-rate check, [DC] dark (diode dark rates and their scan), [FL] flat field,
  [TI/FX] time and flux (normalisation, i0, bstop, count time), [TR] transmission (empty-beam scan), [SA]
  self-absorption (geometry, formula, x = -ln T), [DE] sensor efficiency, [PO] polarisation (pyFAI convention, p),
  [SO] absolute solid angle (Omega0), [TH] thickness, [AU] K, [AI] integration. Steps 7-9 files (Combined,
  Subtracted, SWAXS) list combine, [BG] background, per mass / K and the merge.
- Fix (introduced with the SAXSpoint relabel earlier today): BL 1-5 per-mass / per-volume curves without K were
  labelled cm^2/g; they are "per g/cm^2 (relative: no K)" again. BL 1-5 diodes are not photon counters, so the
  scale is absolute only with K from water or glassy carbon.
- Audit note: normalisation "absolute" divides by the thickness before any background subtraction; the literature
  subtracts first (Pauw 2017). The header says so; for subtracted data use "bstop" and per mass / volume in step 8.

### SAXSpoint 700 intensities labelled absolute (no standard needed)

- The SAXSpoint 700 counts photons: I0 (direct beam) and T are measured with the same EIGER2 pixels as the
  scattering, so I = counts / (t I0 T dOmega) is absolute per photon and steradian without a calibrant
  (SAXSanalysis manual 6.2.9 and 8.1.2; SAXSpoint 700 Reference Guide 2.12). Our checks on fumed SiO2 agree within ~10 %.
- Nothing changes in the numbers, only the labels: per-mass files are "cm^2/g per sr, absolute (primary-beam method,
  no standard needed)" (were "per g/cm^2 (relative)"); Reduction files and unscaled curves are "partial absolute"
  (were "relative"); water / glassy carbon is an optional cross-check (K ~ 1), a K entered still multiplies.
  Headers, Inspect, Setup step 8 (now "Per mass or volume", "Standard check (optional K)"), Guide and knowledge.md.

### SAXSpoint 700 data files: the full reduction report in every header

- New `src/reduction/saxspoint/report_header.py`: every .dat (each setting in Reduction/extra, each subtracted setting,
  every merged file) ends its header with eight numbered sections: [1] file (raw files used, other files of the sample),
  [2] columns and units (q nm^-1; I in 1/sr, or cm^2 g^-1 sr^-1 per gram after background; relative / absolute; what
  sigma holds), [3] corrections numbered in the order applied with on/off, value and method (polarisation with the pyFAI
  convention and p; self-absorption with its formula, x = -ln T and A at the largest angle), [4] sample amount
  (T_s, composition, mu/rho, mass per area), [5] detector (serial, sensor, energy threshold, source kV / mA),
  [6] conditions (chamber, holder from *.Experiment.xml, file times, frames, temperature), [7] merging (q range of each
  setting, level factors, overlap ratios), [8] Blanks (with their raw files) and standards.
- Each subtracted setting is now also written on its own: `1D/<det>/Subtracted/extra/<sample>_<config>_<source>_<idx>_<det>_sub.dat`.
- Merged files get a 4th integer column, the setting of each point (1 = SAXS Cu, 2 = WAXS Cu, 3 = ExtremeWAXS Cu,
  4 = ExtremeWAXS Mo, others 5+); `src/utils/read_dat_metadata.py` now reads files with more than 3 columns (first 3).
- What the raw SAXSdrive files do not hold (chamber pressure, detector threshold, sealed or not) is written as
  "not recorded in the raw file". The reader picks up a threshold field if a file has one.
- The earlier short lines (Sample:, Overlaps:, used:, Level at each join:, Units:, Flags:) stay first: Inspect reads them.

### Fit width round each join (SAXSpoint 700 and BL 1-5)

- One box under *fit over the overlap*: **fit within ± % of q round each join** (`merge.fit_width`, BL `post.fit_width`;
  default 20 %, 0 = the whole overlap; widened x1.5 up to 3 times when too few points). The range used is in the header.
- Ozge_Anjani, joins 4.3 / 15 / 33 nm⁻¹, median step SAXS→WAXS / WAXS→Extreme / Cu→Mo: ±6 % 6.0 / 13.4 / 6.5 %;
  ±10 % 5.7 / 12.4 / 6.4 %; ±20 % 5.4 / 5.9 / 5.6 %; whole 6.7 / 8.3 / 8.4 %; ratio round the join 5.2 / 3.5 / 5.2 %.
  Narrow windows lose too many points to the peak exclusion near the Extreme WAXS join; with a flat background a
  narrow window lets scale and offset trade off (level warnings doubled), so the background is best kept for wide fits.

### Level at the joins, the literature's way (SAXSpoint 700 and BL 1-5)

- How Irena/Nika, NIST SANS (NSORT), BioXTAS RAW and the reviews stitch configurations: a least-squares scale
  (Irena also a flat background) over the overlap, a tolerance warning on the factor, at least 0.1 Å⁻¹ of overlap,
  and, for absolutely normalised data, no fitted factor at all (factor about 1, within ±10 %).
- One clear choice on both instruments, **level at the joins**: *keep the absolute scale* (factor 1, the factor measured
  and only reported; the SAXSpoint and BL 1-5 default) or *scale to match*, then *match by*: **fit over the overlap**
  (new, `match_over: fit`: weighted least squares, errors of both curves, peaks left out; optional **flat background**,
  `fit_background`) or **ratio round the join** (6 % in q). The old `match_over: overlap` reads as `fit`.
- Every join is reported (`info["joins"]`: from, to, q, scale, offset, overlap range and width, method) in the file
  header ("Level at each join"), the SAXSpoint Inspect tab and the BL 1-5 log; flagged when the levels differ by more than
  the overlap check (10 %) or the overlap is narrower than `min_overlap` (1 nm⁻¹).
- BL 1-5 step 9: `levels`, `match_by`, `fit_background`, `level_limit`, `min_overlap` (was: never rescaled).
- Ozge_Anjani, 12 samples, joins 4.3 / 15 / 33 nm⁻¹, median step SAXS→WAXS / WAXS→Extreme / Cu→Mo: absolute 5.9 / 7.8 /
  25.5 %; ratio round the join 5.2 / 3.5 / 5.2 %; fit 6.7 / 8.3 / 8.4 %; fit + background 3.7 / 9.7 / 4.9 %. The fit over
  the whole overlap is not better at WAXS→Extreme WAXS because the two differ in shape there (another spot), not by a
  constant; Cu→Mo is 25 % off on the absolute scale, a correction to check.

### SAXSpoint merge: where scale match measures the level

- New choice next to scale (`merge.match_over`): **just round each join** (6 % in q, default, no step) or **over the whole
  overlap** (integrated intensities over the reliable overlap: one level for the shared range). On Ozge_Anjani the whole
  overlap leaves median steps of 15-18 % at the Extreme WAXS joins (4-7 % round the join), because the configurations
  differ in shape there.
- The level is measured on each configuration's reliable range only: with a typed join near the end of WAXS (15 nm⁻¹)
  its corner bins no longer set the factor (median step at that join 6.0 → 3.5 %).

### SAXSpoint merge: the operator's joins; the level matched right at the join

- Step 9, Overlaps: **join at q**, five fields (nm⁻¹, in q order; blank = automatic). Each replaces the automatic
  hand-over between the two configurations that both cover it; the finer one is used up to it, also past its automatic
  end (e.g. WAXS to 15 nm⁻¹ before Extreme WAXS), and the next one from it (`merge.join_q`). BL 1-5: one field for the
  SAXS → WAXS join (`bl15.post.join_q`).
- Scale match measures the ratio at a join over 6 % in q (was 15 %): where Extreme WAXS and WAXS differ in shape, the wider
  window gave the level away from the join and left a step (SiO2 at 15 nm⁻¹). A given join keeps the next configuration's
  points below it for that ratio.

### SAXSpoint merge: no join on a peak; Cu / Mo join without a step

- A join on a Bragg peak drew half of it at each resolution (FAU: the 14.6 nm⁻¹ peak cut at its top, sharp WAXS on
  the left, broad Extreme WAXS on the right). The hand-over now moves back over the peak to the valley before it
  (at most 30 % in q), using the finer configuration's peaks on its whole curve, including just beyond its cut end.
  Checked on the 14 Ozge_Anjani samples: every join in a valley.
- At one distance, Extreme WAXS Cu now ends where it departs from Mo by more than 12 % (its holder edge; was 30 %),
  so the Cu / Mo joins of BEA, SiO2 and NiMOR no longer step. Between distances 30 % as before.
- Guide (step 9, both instruments): "Never join on a peak". Test `test_join_never_on_a_peak` (the old merge put the
  join on the peak top).

### Corrections on both instruments: capillary on the SAXSpoint, absolute-scale check on BL 1-5

- SAXSpoint 700 step 5: the self-absorption option "capillary (as flat)" was mislabelled: the pipeline already used the
  vertical-capillary model (`saxspoint.extras.capillary_absorption`, the exit path through the round cross-section at
  every pixel, µR from T = exp(−2µR)). Now named "vertical capillary, beam through its centre".
- BL 1-5 step 8: the absolute-scale check of the SAXSpoint (water against its empty capillary, Orthaber 2000; glassy
  carbon against the empty beam and the NIST SRM 3600 curve), on the measurements combined as steps 7-9 would
  (`src/reduction/bl15/abscheck.py`, `POST /api/bl15/abscheck`); K goes into the K field, a spread above 5 % warns.
  One K for both detectors, since the intensities are per steradian.
- Correction coverage, in the Pauw 2017 order, now the same on both except where the instruments differ: diode darks,
  empty-beam T and air path (BL 1-5 only: diodes, air gaps); beam-image T, panorama tiles, desmearing (SAXSpoint only).

### Reduction Setup: pills instead of drop-downs; one wording for both instruments

- Every choice of 2 to 4 options in both Setup panels is a row of pills with the chosen option's full wording under
  it (61 choices: 21 BL 1-5, 40 SAXSpoint); its sub-settings change with the pill. Seven longer or dynamic lists stay
  drop-downs. The hidden `<select>` keeps its id, value and events, so saving and loading are unchanged.
- BL 1-5 row names follow the SAXSpoint panel: Directories, files and scan roles; Mask; Detector mask; Counting error;
  Combine frames; Reject outlier frames; Error bar; Geometry from; Output files; File names.

### BL 1-5 step 5 in the SAXSpoint 700 layout

- Normalisation and transmission rows as on the SAXSpoint: Normalise by (pills, the active mode's formula only, ÷ ΔΩ
  and per steradian), then the BL 1-5 rows the beamline needs (diode dark, transmission against the empty beam), then
  transmission check, detector efficiency, self-absorption (with its 2θ limit and the capillary choice), air path,
  polarisation (factor p or off), one thickness for all. Flat field moved to step 2 with the 2D dark.
- T above 1 by more than 2 % against an empty beam is now a flag in the manifest with any thickness setting (it was
  logged only when the thickness came from T).

### BL 1-5: detector file prefixes found from the files

- The File prefix column is gone from Setup, step 1. With `saxs_filename_prefix` / `waxs_filename_prefix` blank,
  `core.detect_prefixes` takes them from the names a SAXS and a WAXS file of one exposure share (`sone_`,
  `b_tassone_`); typed prefixes in an older config.yml still win. The reduction and the watcher's "already reduced"
  check use the same prefixes.

### BL 1-5 Setup: step 6 as on the SAXSpoint 700; explanations in the Guide tabs

- Step 6 Integration has the SAXSpoint 700 rows, order and wording (integration types first, each with its
  representative figure, then points, statistic, accuracy, unit, q and χ range, coarser 2D grid, rebinning, copy for
  fitting, error bars, curve ends). The figures are the SAXSpoint panel's own, copied in the page with their ids
  renamed: one drawing for both instruments. q and χ ranges have a "limit" box.
- The naming rules, the role matching and the longer notes moved from the Settings tabs to the Guide tabs.

### BL 1-5 Inspect: files used; q-map without empty grid lines

- Inspect lists the full name of every file used per correction (frames, CSV / .pdi, dark and empty-beam scans and
  their files, .poni, masks, flat and 2D dark, sample table, exclusions, written files), and warns when the dark scan
  is not the sample's own or the empty beam is more than 3 h away.
- The BL 1-5 q-map image had cells finer than the pixels (sqrt(N) x 1.1 cells across one detector), so empty cells
  showed as a white grid; the cell is now 1.15 x the q step between neighbouring pixels. Only the Pilatus module
  gaps stay white.

### BL 1-5: scan steps for .pdi runs too; empty capillary is a background

- A run with `.pdi` metadata (no scan CSVs) had no scan index, so no dark scan, no empty beam, no frame checks and
  no self-absorption ("self-absorption not corrected: no empty-beam scan"). `bl15.scans.PdiScanIndex` now builds the
  same scans from the `.pdi` of every frame (read once each; the folder is listed per pass). Nylon_PVP run: 3021 scans,
  T of 50 % Nylon in its capillary 0.805 against the air scan, the empty capillary 0.897.
- Default roles: the empty beam is "Air, empty beam, emptybeam, EB" (was "Air, empty", which made "Empty_capi" an
  empty beam); "empty capi, empty capillary, empty cell" are backgrounds.

### Reduction page: layout audit and a BL 1-5 Inspect tab

- Duplicate ids: the BL 1-5 and SAXSpoint step cards were both `c1`-`c8`, so the SAXSpoint step chips scrolled to
  the hidden BL 1-5 cards; the BL 1-5 cards are now `blc1`-`blc9` (a test checks the page for any repeated id).
- BL 1-5 Setup: "Error bars" in steps 3 and 7 renamed (step 7: combined error bars); step 4 geometry per run next to
  the geometry; the legacy bstop × d pill and its K say what step 8 does instead; "Reliable end" only with a merge.
- Inspect tab for BL 1-5 as for the SAXSpoint 700 (`src/reduction/bl15/inspect.py`, `templates/_bl15_inspect.html`):
  what was used per detector, every frame with diodes, T and level, frames left out of steps 7-9 by hand (preview
  first), 1D curves, diodes per frame, 2D images. One plot and style block for both tabs (`_inspect_plot.html`; the
  SAXSpoint tab's own copy removed).
- Scan CSVs read once per change and matched without a regular expression per CSV: metadata 8 × faster per frame.

### BL 1-5: correction audit against the literature (`docs/audits/BL15_REDUCTION_AUDIT_2026_12.md`)

- **Intensity per steradian** (`bl15.solid_angle_absolute`, on): pyFAI's solid-angle correction is relative to the
  PONI pixel, so the WAXS detector (0.17 m) read ~285 × higher than the SAXS detector (2.86 m). Every BL 1-5 .dat
  is now per sr (I0 and Porod K scale by Ω⁻¹; Rg, Porod n, background scales and grades unchanged). Golden
  reference regenerated for it.
- **Count rate**: a pixel above 10⁶ counts/s (Pilatus dead time, Trueb 2012) flags the frame (`bl15.count_rate_limit`).
- Mask files are cast to bool once (a 0 / 1 integer `.edf` broke the new check).
- Checked and documented: diode darks, transmission, polarisation (pyFAI equals the formula), detector
  efficiency, self-absorption, air path, errors, curve ends, background at scale 1, absolute units; parallax
  (≤ 0.04 % in q) and the rest not corrected, with the reasons.

### BL 1-5: every SAXSpoint integration type and output format

- Step 6 (`src/reduction/bl15/extras.py`): sectors (with the opposite side), azimuthal I(χ), cake, q-map,
  line cuts, GISAXS cuts, an n × n coarser grid for the 2D ones; pixel statistic (mean / clipped mean / median),
  log-spaced bins, pixel splitting (bbox as before / full / none), rebinning, a log copy for fitting.
- Curve ends on by default (0.05 × the median pixels per bin): the beamstop-edge and corner bins are no longer
  written. Golden reference of `test_demo_pipeline_regression` regenerated for it.
- Step 5: vertical-capillary self-absorption, air path in front of a detector. Step 4: .poni by date.
  Step 7: error bars as the larger of Poisson and the frame spread.
- Step 9: exports ASCII, 2D ASCII, PDH, ATSAS, NXcanSAS (per frame, per combined curve, or both) and 2D images
  (detector, q-map, cake; png / jpg / tif / pdf / svg; npz / tif / edf), with the SAXSpoint writers.
- `process_saxs_file` / `process_waxs_file` share one `_process`; extras never stop a frame (logged once).

### BL 1-5 reduction in the nine SAXSpoint steps

- The BL 1-5 Setup is now nine step cards with Settings and Guide tabs (`reduction/templates/_bl15_setup.html`,
  from mockup v25); new settings in `config.yml` under `bl15:`, the old keys unchanged.
- Step 1: scan CSVs indexed once per change (`src/reduction/bl15/scans.py`); column map; scan roles by whole words
  (dark, empty beam, background, q standards, absolute standard, not combined); **Check the scans**
  (`POST /api/bl15/scans`). Dark scans are no longer reduced.
- Step 2: pixels below 0 (Pilatus gaps) masked in every frame; optional hot pixels.
- Step 3: frames without beam left out, logged and marked done (`FrameRejected`; were reduced into large false
  curves); i0 ramps and bstop / i0 jumps flagged per frame in the manifest.
- Step 4: energy check (.poni against the .pdi LAMBDA); q check on the reduced AgBeh / LaB₆ / Si
  (`POST /api/bl15/qcheck`; Demo_Data: within 0.12 %).
- Step 5: diode dark per second from the sample's dark scan (about 9 % of i0 at BL 1-5; was 0 unless typed);
  T against the nearest empty-beam scan (Demo_Data PES supports 0.96-0.97, was the raw diode ratio 0.45);
  sensor efficiency and self-absorption as per-pixel factors, self-absorption only with a true T.
- Step 6: automatic number of points (radial pixels ÷ 2) from the page; a `config.yml` without `bl15:` keeps `npt_radial`.
- Steps 7-9 (`src/reduction/bl15/post.py`, optional, off by default): frames and positions combined per sample with
  MAD outliers, background at scale 1, per mass or volume units, SAXS + WAXS merge, `1D/bl15_report.csv`; the
  per-frame files stay as before for Average, Background and the loop.
- Golden reference of `test_demo_pipeline_regression` regenerated on purpose (dark frames left out; diode dark per
  second; sensor efficiency; flags). New tests: `tests/test_bl15_steps.py` and four BL 1-5 tests in the regression module.

### SAXSpoint merge: longest distance first, each to its reliable end

- Order: longest distance first; at one distance Cu before Mo (distances compared to 1 mm: Cu and Mo stored
  a few µm apart had put Mo first). Each configuration is used to the end of its RELIABLE range, then the
  next takes over (`use_to_end: ['*']`, was WAXS only): SAXS → WAXS → Extreme WAXS Cu → Extreme WAXS Mo.
- Reliable end = the lowest of: the outer 3 % trimmed; where the running relative error passes
  max(15 %, 3 × its median) (`reliable_rel`); where its level departs by more than 30 % from the next
  configuration's at its top end (Extreme WAXS Cu falls by half beyond q ≈ 35 nm⁻¹ at the holder edge).
  The last configuration loses its noisy tail too (Mo above ≈ 80 nm⁻¹); Reduction/extra keeps every curve whole.
- A hand-over is moved off a Bragg peak onto smooth data (within 15 % below the end); the scale factor at each
  join (integrated intensities, ±15 %) chains from SAXS, so there is no step at any join.

### SAXSpoint: final audit (correctness, robustness, performance)

- Blank: the same Blank (last by name, then repeat index) now gives both T_Blank and the subtracted curve
  (T came from the latest file by time); a sample is subtracted only where the Blank has data (it was
  extrapolated flat), and a Blank without valid points leaves the configuration out with a note.
- Split output with scale match: one merge, then cut at q_split (each file had its own factors: a step at 7).
- Join factors: none from integrals at the noise level, none outside 0.2-5, a part's factor from its longest
  run (not a gap it fills); `np.trapezoid` where numpy has it.
- Units: a NaN or text thickness / density never reaches the scale; Cu / Mo areal masses compared at the
  rounded distance, also in volume mode. Sample table: one-column CSV reads; cache keyed on time and size.
- Speed and memory: the stitched detector image places tiles by offset (9 tiles: 0.16 s and 0.3 GB, was
  1.9 s and 1.3 GB); q-map and cake bin tile by tile (90-190 MB, was ~300); the 2D images no longer
  recompute the corrections; counts per pixel computed once for all images; flat-field factors in float32;
  the Blank curves are loaded once per pass.

### SAXSpoint merge: no step at the joins

- Scale match is now local: each configuration is scaled to the one before it at the q where it takes over,
  by the ratio of their integrated intensities within ±15 % in q (an integral is not changed by the broader
  peaks of a coarser resolution), the factors chained from the longest distance. One median over the whole overlap left steps of 10-15 % (WAXS Cu to
  Extreme WAXS Mo at 15 nm⁻¹), because the ratio of two configurations changes with q.
- `merge.end_trim` (default 0.03): the outer 3 % in q of a configuration is left to a later one that covers
  it; the panorama corners there have few pixels and read high (WAXS above about 14.7 nm⁻¹).
- `merge.use_to_end` (default WAXS): WAXS is used to the end of its range before Extreme WAXS takes over,
  whatever the errors: Extreme WAXS has broader peaks and the largest level difference.

### All apps: no all-caps text

- One shared rule (`swaxs-tokens.css`) shows every heading, section label, badge and tab as written, never in
  capitals, with normal letter-spacing. Status words written in capitals are now sentence case: the watchdog's
  stage labels (Collecting, Reducing, Arming, Ready to start, …), the reactor's Stale / Not a measurement /
  Disconnected / Arming, the hub's Standard / Autonomous.

### SAXSpoint: cake image

- 2D images (step 9) and Inspect: a third image, the cake: counts per pixel (log colour) against q
  (400 linear bins) and the azimuthal angle χ (180 bins of 2°), the frames and tiles used, one tile per cell
  where tiles overlap. `images_2d: [..., cake]`; `_cake.png` and, with arrays, `_cake_data.npz`
  (counts_per_pixel, q, chi, pixels per cell).

### SAXSpoint: I₀ no longer × the absorber factor

- "× the beam absorber" removed: I₀ is the file's flux_entering_sample as stored. With the factor, fumed SiO₂
  came out 57× below absolute cm²/g on two independent checks (Porod law with its 395 m²/g; independent-atom
  scattering at q = 40-60 nm⁻¹); without it both agree within about 10 %. `i0_absorber` in old settings files is
  ignored. Cu and Mo now differ by 57/55 in level when merged (scale match takes it out).

### SAXSpoint Setup: text review

- 81 notes and hints rewritten shorter and general (no reference-data numbers; step numbers after the new step 8
  corrected), in `TEXT_EDITS` of `tools/build_saxspoint_panel.py` (the build stops if one no longer matches).
  The Guide of every step rewritten short (What it does / Do / Watch out / Check; References kept); the long
  "Every input" tables, which had stale defaults, removed.

### SAXSpoint: "Start from a SAXSanalysis template (.sast)" removed

- Not needed: the button, its route (`/api/saxspoint/template`) and `extras.read_sast` are gone. Settings are
  saved and loaded as YAML; calibrations from SAXSanalysis .xml still import in step 4.

### SAXSpoint step 8: the sample table

- Composition, density and thickness for many samples from a CSV or Excel file in the project (`sample_table`),
  one row per sample or name pattern (any case, longest match wins); "Check" shows what each sample will use,
  bad rows (by row number) and samples that stay relative. The table is the only per-sample input on the page
  (the per-name composition, density and thickness boxes were removed as duplicates). Read again when it
  changes, also during a run; a change redoes only the merges after background (step-8 settings no longer
  count as "older settings" for the reductions). Headers name the row used.

### All apps: grey instructions, one form size

- Instructions (the notes under or beside a setting) are grey in every app (`--note`, AA in both themes), so
  boxes and labels stand out; setting labels, box text and panel padding are one size everywhere
  (`.9375rem`, weight 600; 16/18 px panels). One rule in `assets/icons/swaxs-tokens.css`, copied to each
  app's `static/`. Reduction: tick boxes no longer stretch or wrap under their text (2D images formats,
  Compare with SAXSanalysis); the sidebar note about the output folders is gone.
- SAXSpoint step 7: the separate "Tiles per panorama" row is gone (it repeated the per-configuration "full
  panorama" box under Tiles used). Each configuration, source and distance has one box: blank = automatic (the
  grey number shown), a number fixes it. The page saves `tiles_expected: 0`; a value there still works from YAML.

### SAXSpoint 700: step 8, background and absolute scale (Beer-Lambert from the composition)

- New step 8 between the panorama and the merge (merge and output is now step 9): the Blank subtraction per
  configuration (When to merge, now "Background") and, optional per sample, **Units**: relative (default), per
  mass (cm²/g, areal mass m = −ln(T/T_Blank)/(µ/ρ) from each configuration's own T, µ/ρ from the composition
  via xraydb) or per volume (cm⁻¹, a thickness or a density). × K from the absolute-scale check, which moved
  here from step 5. Step 5 keeps the per-pixel corrections; its volume / mass pills are gone.
- Never scaled: the Blank, standards, samples without a composition / thickness, T/T_Blank ≥ 0.99, and
  everything merged before background. Cu / Mo areal masses compared at each distance (flag above 5 %).
- Header "Units:" line, manifest `absolute_units.per_configuration`, Inspect "Units (step 8)".
  New settings `density_g_cm3`, `density_by_name`, `units_skip`. Code: `src/reduction/saxspoint/absolute.py`;
  tests: `tests/test_saxspoint_absolute.py`.

### SAXSpoint 700: general instructions, long-run robustness, top bar removed

- Long runs: a measurement that fails is logged and the pass goes on (it was stopping the whole pass, every
  pass, at the same file); after 3 failures with the same files it is left alone until they change; failed
  merges retried next pass. Progress in an append-only journal (one line per measurement) with the full state
  written at most every 20 s, compact: the cost no longer grows with the run, and a kill loses nothing. The
  pass summary reports the process memory. Soak test: 120 measurements in 12 passes, memory +6 MB, state 145 kB.
- General instead of the reference data: mask files per distance found in the data (was a table for 1598 / 478
  / 59 mm); Guide sentences that assumed those distances rewritten; the holder-shadow Guide says to switch it
  off for anisotropic samples (fibres, films, oriented or flow-aligned material, textured powders).
- The bar above the steps (warning line, Test on one file, Open all, Close all) is removed; the test image opens
  from step 4 (beam centre by click, Fit's Update overlay), and the Guide's checks point to the Inspect tab.

### SAXSpoint 700: distances, sources and panoramas as each user measures them

- Tiles per panorama: automatic by default (was a fixed 9): per configuration, source and distance, the most
  tiles any measurement of that kind has; a measurement whose newest tile is under 5 min old waits. A number
  per configuration can be set (`tiles_expected_by_config`).
- Setup builds its per-configuration controls from what is in the data folder: the Tiles used maps, one per
  configuration, source and distance (key "WAXS_Cu_478mm"; a key without the distance applies at every
  distance), each with its own rows and columns of Pano<row><col> and its full-panorama tile count and the holder-shadow choice
  per configuration (was fixed to SAXS / WAXS / Extreme WAXS); "others" covers anything new.
- Inspect orders configurations by distance, then source (was by the names SAXS / WAXS / Extreme WAXS).

### SAXSpoint 700: audit for other samples and setups

- Names: any source (an element symbol: Cu, Mo, Ag, Cr, Ga, In ...), configuration names with digits or '-'
  (MAXS2), and files without an experiment name inside a measurement folder are now read (they were skipped
  as "unknown name"). A file with neither folder nor experiment name is still not taken (30 such AgBeh
  tiles sit loose in 2D/frames of the reference data).
- Sources other than Cu: Ag, Cr, Ga, In, Fe, Co are named from the wavelength. The main source is Cu when
  measured, else the one at the longest distance; every other source is its own file (<sample>_Ag_0001_WAXS.dat),
  where before anything but Cu and Mo was dropped from the merge.
- merge_sample: one helper passes the merge options to every combine (the option list was repeated 11 times).

### SAXSpoint 700: choosing panorama tiles

- Setup, step 7, **Tiles used**: a 3 x 3 map per configuration (SAXS Cu, WAXS Cu, Extreme WAXS Cu / Mo);
  untick a tile to leave it out of every measurement of that configuration (`tiles_excluded`).
- Inspect, **Tiles**: each tile's curve against the centre tile's at the q they share (median ratio),
  a preview of the 1D curve without the unticked tiles (dashed, with any q range lost), and "leave them
  out for this measurement" with a reason (`tile_exclusions`).
- The centre tile (11) is never left out; the tile beside the direct beam stays under step 2. A change
  reduces those measurements again on the next pass; headers list "Tiles left out: 10 (why)"; the
  "n of 9 tiles" check counts left-out tiles as present. `src/reduction/saxspoint/tiles.py`.

### SAXSpoint 700: Extreme WAXS keeps only the brightest directions of each ring

- At 59 mm the sample sits in the holder's countersunk hole; from 2θ ≈ 20-25° each ring loses 10-30 %
  smoothly with direction (left and top most), the same on every sample and the Blank (tile 10 read
  0.80-0.86 of the centre tile at the same q). Too mild for the shadow search, it read the ring low.
- New holder-shadow mode "bright" (Extreme WAXS default): as before, plus above 2θ = 20° only pixels
  within 5 % of the ring's brightest 10° wedge (on the image divided by its ring mean, smoothed) are
  kept. Reference samples, Extreme WAXS Cu: +2.5 to +5 % (FAU, Blank) and +7 to +11 % (MFI) at
  2θ 24-44°; 40-75 % of those pixels kept, error bars x1.1-1.7. Step 2: mode, start angle, tolerance.

### SAXSpoint 700: the tile beside the beamstop is left out

- The steps in the Blank's merged curve (all samples, visible on the Blank) came from one tile: the one
  next to the beam (Pano21), where the beam is not behind the beamstop (it moves with the detector). On
  the Blank it reads 1.3-3.4x the centre tile at every q they share (SAXS q 0.5-2, 20-80 mm from the
  beam), decaying with distance; the other eight tiles agree within a few %. Its pixels joining the
  average at the disc edge (q 0.2 with 8 mm, 0.5 with 20 mm) and the other tiles at q 0.96 made the steps.
- Default now "leave the tile out" (step 2, Direct beam in a panorama tile). Deviation of the 9-tile
  curve from the centre tile alone, median: Blank SAXS 22 % -> 6 %, WAXS 6.3 -> 3.7 %, Extreme WAXS
  1.3 -> 0.7 %; FAU unchanged (0.7-0.9 %). No q range is lost.
- Not the holder: its countersunk holes shadow the Extreme WAXS panorama at high 2θ (the 44-46° cut), but
  SAXS q 0.2-2 is 2θ < 3°, and the lower tiles agree with the centre tile.

### SAXSpoint 700: merged curve in order of distance, then source

- "Lowest error wins" now gives each configuration one contiguous q range, in order SAXS -> WAXS ->
  Extreme WAXS Cu -> Extreme WAXS Mo (longest distance first, Cu before Mo). The hand-over is the split of
  the shared range with the lowest total error. Before, it switched point by point and on MFI went
  WAXS / Extreme WAXS / WAXS / Extreme WAXS across the 5.6 and 6.3 nm^-1 peaks (tops from one resolution,
  flanks from the other). Ni zeolites now: SAXS to 3.2, WAXS to 10-11.5, Extreme WAXS Cu to 30.5-31.9,
  then Mo. Only a gap of a configuration is filled from the next one.

### SAXSpoint 700: Inspect tab

- A third tab after Run & monitor (SAXSpoint only): pick a reduced sample and see, for every distance and
  source, what the reduction used (geometry, beam centre, I0 x absorber, T in the file / of the Blank /
  used, masks, shadow cut, frames, corrections, flags, seams, SAXSanalysis comparison), the 1D curves
  (per configuration, merged, after background, Blank) with the joins, the 2D detector and q-map images,
  and on request the beam images and T per pixel of each configuration. Read only.
  `src/reduction/saxspoint/inspect.py`, routes `/api/saxspoint/inspect*`.

### SAXSpoint 700: second real-data pass

- Direct-beam disc in the tile beside the stop: 20 mm (was 8). That tile's beam is not behind the
  beamstop (it moves with the detector); on the Blank it reads 9-23x the centre tile at 2-8 mm, 3.5x at
  8-12, 1.4x at 12-16 mm (SAXS, WAXS), 1.06x at 16-22 mm (Extreme WAXS). The centre tile covers that q.
- Seam check: bins compared only where both tiles have at least 20 pixels (a tile almost wholly behind
  the holder shadow gave ratios of 4-11).
- Compare with SAXSanalysis: WAXS and Extreme WAXS only; its SAXS exports are not in counts (ratio 0.02).

### SAXSpoint 700: defaults from the Ni-zeolite run

- Merge after background is the default (each configuration minus its own Blank, then merged); the
  usual Reduction files are still written, and without a Blank nothing is subtracted.
- Compare with SAXSanalysis: pass within 5 % (was 2 %; 1-5 % is the normal binning difference).
- Unchanged defaults the run had overridden: direct-beam disc 8 mm, seam check 3 sigma, scale none,
  overlaps lowest error, Mo its own file, T relative to the Blank auto. The page shows these values
  before the settings load.

### SAXSpoint 700: T relative to the Blank at short distance

- In Extreme WAXS the sample moves next to the detector (the detector stays at the WAXS positions); the
  holder and windows then add counts round the beam in the transmitted-beam image: the Blank reads
  T = 1.026 (Cu) / 1.019 (Mo), 1.000 at 478 and 1598 mm. T is now divided by the T of the latest Blank
  of the same configuration and source where that differs from 1 by more than 0.5 % (step 5; auto /
  always / off); measurements are reduced again when the Blank's T changes. Header line "T relative to
  the Blank".
- A beam-core T was tested and rejected: the transmitted beam moves up to 1.2 px with the sample in, and
  the core (r <= 3 px) holds only 15-30 % of the beam, so core values swing by 25 % (MFI: 0.24-0.31).
- Effect: Extreme WAXS Cu +2.6 %, Mo +1.9 %. On the overlaps after each configuration's own Blank:
  MFI 1.005 -> 0.979, FAU 1.146 -> 1.116; the spot-to-spot differences (about +-10 %) are larger than
  this correction.

### SAXSpoint 700: I0 includes the beam absorber

- I0 (flux_entering_sample) equals the counts of the direct-beam image (within 1.5 %), measured through
  the low absorber (x57 Cu, x55 Mo). The normalisation now divides by I0 x attenuation, so Cu and Mo are
  on one flux scale (before: Mo vs Cu off by 3.6 %). All intensities drop by that constant (1/57 for Cu);
  relative within a source, nothing else changes. Option in step 5; the .dat footer adds `absorber`.
- On MFI_A3 the Extreme WAXS Cu / Mo overlap ratio goes from 0.927 to 0.895: the remaining ~10 % is
  not the absorber and is still unexplained (flagged in the merged file; Mo stays its own file by default).

### SAXSpoint 700: audit fixes

- Direct-beam disc in a tile beside the beamstop: 8 mm (was 2 mm). The tile whose edge is next to the
  beam read 2x (Extreme WAXS, to 6 mm) and 3x (SAXS, to 3 mm) the centre tile; per-configuration
  curves were up to 32 % high at the lowest q (Extreme WAXS) and 3 % (SAXS). Now within 0.5 % of the
  centre tile. The SAXS curve starts at q 0.07 instead of 0.057: those points came from the halo.
- Duplicates removed: step 7's stitched-image block (grid, average, overlap, mask, image + σ, q-map, cake)
  repeated step 8's 2D images (pictures and NPZ / TIFF / EDF arrays) and step 6's q-map and cake; it is
  now a pointer to those. One place per output.
- Guidance: the Background app's fixed scale 1.0 applies when merging before background; with After
  background the Background app is not run on these samples. The processing-order note says the
  geometry (step 4) is worked out before the masks of step 2 in a run.

### SAXSpoint 700: detector and q-map images in the pipeline

- Each measurement now also gives a detector image (stitched, mm) and a q-map (q_x, q_y), counts per
  pixel, in `1D/SAXS/Reduction/2D/` (folder configurable). Step 8, 2D images: which images, figure
  formats (PNG, JPG, TIFF, PDF, SVG) and arrays (NPZ with axes, 32-bit TIFF, EDF). About 1-2 s per
  measurement on the 9-tile panoramas. `src/reduction/saxspoint/images.py`.

### SAXSpoint 700: 2D images scaled from the data

- New `src/reduction/saxspoint/display.py`: log colour scale set without the beam core (inner 2 % of the
  area), 2nd-99.5th percentile, at most 4 decades; sparse images averaged in n x n cells until fewer
  than 30 % are 0; 0 counts black, masked grey, colour bar with units. Used for the stitched PNG the
  pipeline writes (was a bare log image without a scale).
- The stitched image shows every measured pixel by default (only bad pixels, module gaps, beamstop and
  direct beam masked; the holder shadow and 2θ cut stay in the 1D); "no data" is left white, not grey.
  Binning is capped at 4 x 4.
- Fixed: stitching failed when a whole tile was masked (the Extreme WAXS upper tiles beyond the shadow cut).

### SAXSpoint 700: holder shadow per configuration

- Step 2 sets the holder-shadow search per configuration (default off for SAXS, on for WAXS and
  Extreme WAXS).
- Fixed: the search compared smoothed pixels with the bright end of a 0.5° 2θ bin, and the 31-pixel
  smoothing (about 2° of 2θ at 59 mm) spread sharp Bragg rings into their neighbours, so whole 2θ bins
  beside a ring were taken for shadow. That emptied q 9.5-14.6 nm⁻¹ of the WAXS panorama and made the
  Extreme WAXS gaps at 7.24-7.47 and 15.55-15.74 nm⁻¹. The image is now divided by its mean round each
  ring (0.05° bins) before the search. Ni zeolites: WAXS shadow 17 % → 0.01 %, no gaps; Extreme WAXS
  still 57-59 % shadowed, cut at 2θ = 44-46°.

### SAXSpoint 700: stitched 2D takes tile overlaps from one tile

- Where panorama rows overlap (y = 0.5 to 4.2 mm on the reference data) each cell now comes from one
  tile, the one whose pixels lie farthest from its detector edge; averaging there doubled the counts and
  showed as a horizontal line in the sparse images. "average" is still an option (step 7). The 1D
  reduction was never affected.

### SAXSpoint 700: merging by lowest error, gap filling, merge after background, centre from the ring fit

- New default for overlaps: lowest error per unit q wins, with one join per crossover (no flicker), each
  point a measured one. Fixes the noisy SAXS tail near 4.6 nm⁻¹ and the straight lines across WAXS gaps
  (9-15 nm⁻¹) seen on the Ni zeolites: a configuration's gaps are now filled from the next one. Finest
  and weighted (weighted now only where the curve is smooth) remain; optional scale matching.
- Merge after background, in the reduction: per-configuration Blank subtraction, then merge, to
  `1D/<det>/Subtracted/*_sub.dat`.
- Fit now picks the best of distance-only and ring-fit (distance + centre, optionally tilt) by the q check
  and stores a fixed centre with it; 59 mm LaB₆: worst ring 0.40 % → 0.19 %.

### SAXSpoint 700: the last reduction options built; "Ready to watch" removed

- Detector tilt fit on a standard (points per ring, part of the ring used): pyFAI geometry refinement of
  distance, beam centre and tilt; kept only when it lowers the ring rms by 10 % or more. Calibrations
  and .poni files now carry rot1 / rot2 to every tile.
- T spread over the beam core as an opt-in per-file check (0 = off).
- Desmearing with a measured beam profile (text or a SAXSdrive .h5z of the beam), length or length +
  width, with centring, smoothing and points.
- Export name parts: frame number (per-frame exports) and sample X / Y; temperature now filled.
- The Ready to watch checklist at the top of Setup is gone; its buttons stay, and one warning line shows
  only when there is no data or a calibration is missing.
- Still not built: SAXS + WAXS module, Born Again export, line-focus profiles in PDH / ATSAS
  (no data to check them on); merge after background is for the Background app.

### SAXSpoint 700: graceful stop

- Run now runs in the background with a Stop button; Stop and switching Watch off end the pass
  after the measurement in progress (a few seconds), shown as "Stopping…" until then. The log says
  how many were reduced and how many are left for the next run.
- Progress is recorded after every measurement, so a stop, a crash or a killed app never makes
  finished measurements be reduced again; samples whose merged files were not yet written are
  merged on the next pass.
- On a hub project switch the old pass finishes its current measurement before the new project's
  watch resumes.

### SAXSpoint 700 settings file renamed: SAXSpoint700_config.yml

- The project's SAXSpoint settings are now `<project>/SAXSpoint700_config.yml` (was `saxspoint.yml`),
  and the Save or load config box starts with that path. A project with only `saxspoint.yml` keeps its
  settings: it is read, and the next save writes `SAXSpoint700_config.yml`.

### SAXSpoint 700: clearer Run results, Reprocess, Load feedback

- Run now / Watch say what a pass found: measurements found, reduced, already reduced and unchanged,
  waiting, refused, and whether the data directory exists. "0 reduced" now explains itself
  ("Nothing new …" or "N were reduced with other settings").
- A settings fingerprint is stored with every reduced measurement, so a pass can tell results made
  with older settings; "Reprocess existing frames" now works for the SAXSpoint too (asks first;
  replaced files go to Reduction/superseded/; on Watch only the first pass reprocesses).
- What is done is recorded relative to the data folder (and the per-configuration curves relative
  to 1D/), so a moved or renamed project, or the same data on another computer, is not reduced
  again; older records with absolute paths are converted on load.
- Save / Load config shows a status line (it worked before but said nothing on success); the
  Browse buttons open a file or a folder as each field needs (the PONI one opened files, the
  protocol / .xml / beam-profile / config ones opened folders).

### SAXSpoint 700: "merge first, then split at q" output

- Step 8, Output files: "One merged curve, then split at q (merge first)". All configurations
  are merged once over the whole q range, then that one curve is cut at the given q values
  (one value: the usual <sample>_0001_SAXS.dat / _WAXS.dat; several: _q0_, _q1_ …); the merged
  curve itself can be kept in Reduction/extra/<sample>_0001_merged.dat. With the point-by-point
  merge used here the numbers equal "split at q"; the mode fixes the order and allows several cuts.

### SAXSpoint 700: folders follow the hub project; no 2D/SAXS for the SAXSpoint

- The reactor copies SAXSpoint files into `<project>/2D` (SAXSdrive's subfolders kept), not
  `<project>/2D/SAXS`: one SAXSpoint measurement holds SAXS and WAXS; the sample name is in the
  folders. The Reduction app's SAXSpoint data folder defaults to `<project>/2D`.
- `saxspoint.yml` saves folders inside the project relative to it (a moved project keeps working).
  Typed relative config paths (both instruments) mean inside the project.
- The SAXSpoint watcher re-reads its settings every pass, and stops when the hub switches project
  (then resumes for the new project if it was running there). The page reloads its settings,
  calibrations, instrument and watch state on a project change.

### SAXSpoint 700: the mockup's remaining options built

- Built (were "not built yet"): Fit now (distance from a standard's rings: AgBeh, LaB6, Si,
  Al2O3; LaB6 at 59 mm fits 70.92 mm, SAXSanalysis 70.65), the q check, beam centre by click,
  masks drawn on the Test image (rectangle, polygon, pie, arc; saved as mask_<sdd>mm.edf),
  sample names and planned distances from Samples.xml (wait for them, then merge), thickness
  from the file, a SAXSanalysis template (.sast), the absolute-scale check (water by
  temperature, glassy carbon against a certified curve: K stored, applied after background),
  median over N frames, one .dat per frame, one per input file, image alignment for a line beam,
  the spread within each ring as error, sigma-clipped and median bins, direct log bins, q-map
  (SAXSanalysis 2D ASCII layout), line cuts, GISAXS cuts (q_y at the Yoneda band, q_z at
  q_y = 0), the coarser 2D grid, a marked resampled copy, capillary self-absorption, Lake
  desmearing (rectangular slit length), the stitched 2D image (+ q-map, cake), the seam check,
  gapless shots, distance-range merging, PDH / ATSAS / NeXus (NXcanSAS) exports with name
  options and folders, and the comparison with a SAXSanalysis export (counts, like for like:
  FAU WAXS ratio 1.009, median shape difference 2.9 %).
- Still not built (tagged on the page): tilt fit, points per ring and opening angle of the fit,
  SAXS + WAXS module, Born Again export, merging after background (Background app), line-focus
  profiles and the measured beam profile for desmearing, frame number and sample X / Y in
  export names, the T spread over the beam spot as a per-file check (information only: a
  scattering sample spreads the transmitted beam).
- Memory: one 9-tile panorama needs about 2.2 GB with pyFAI's exact pixel splitting; the per-pixel
  options add ~0.4 GB (float32, engines freed after each measurement). Folders are searched
  following links.

### SAXSpoint 700 Setup page = mockup v23

- The Reduction page now has the mockup's layout: the instrument in the left column, Setup |
  Run & monitor on top, the processing-order strip, Ready to watch, Test on one file, the eight
  step cards with Settings | Guide tabs and one-line summaries, Advanced, Literature, Save/load.
  The panel is generated from the mockup builder (`tools/build_saxspoint_panel.py`); a test
  fails if the template and the mockup drift apart.
- Every mockup option is either wired to a setting (saved to `saxspoint.yml` on change) or shown
  greyed out with a "not built yet" tag (35 places: e.g. fit now, q check, absolute-scale check,
  q-map, line cuts, GISAXS, stitched 2D image, gapless, exports, desmearing, merge after
  background). New in the backend for this: mask files per distance, threshold on/off, direct
  beam mask/drop/keep, selected frames, geometry from table / offset / stored with interpolation
  and fallback, manual beam centre, the t / I₀ / T / ΔΩ switches, typed Φ and T, transmission
  limits and on-failure action, units, azimuth range, bin width, sectors, azimuthal I(χ), cake,
  1D rebinning, the log copy for fitting, merge by q ranges / distance / source.
- Four rows the real-data check added (holder shadow, curve ends, tiles per panorama, overlaps)
  are marked as such. The Test card's "T over the beam core" is information only: a strongly
  scattering sample spreads the transmitted beam (FAU core 0.27-0.30, whole 0.369).

### SAXSpoint 700 reduction (Reduction app)

- The Reduction app has an Instrument choice in its sidebar: SSRL BL 1-5 (unchanged) or
  SAXSpoint 700. With the SAXSpoint, Setup shows its own eight steps and Run & monitor uses
  the same buttons and live log (`/api/saxspoint/*`). Settings: `<project>/saxspoint.yml`;
  calibrations: `<project>/poni/saxspoint_calibration.json` (typed, or imported from a
  SAXSanalysis LaB6 calibration .xml). A missing calibration is refused, never guessed.
- `src/reduction/saxspoint/`: SAXSdrive `.h5z` read in memory (never changed); sample names
  from the measurement folders; panorama tiles integrated together with their own geometry
  (pyFAI MultiGeometry); beam centre from the direct-beam image; beamstop + arm, direct-beam
  and holder-shadow masks; detector efficiency (Mo), self-absorption, polarisation; SAXS / WAXS
  split at 7 nm⁻¹, Mo its own file; a later configuration rewrites the file (old one to
  `Reduction/superseded/`); manifest entries and a report per sample.
- Checked on the Ni-zeolite reference data (13 samples, 52 panoramas): SAXS/WAXS agree to
  1 % in relative units; our 1598 mm curve matches SAXSanalysis's own 478 mm export in shape
  (ratio 0.0931 vs 0.0927 expected); the FAU (111) peak at 4.475 nm⁻¹ in every Cu
  configuration. `tools/saxspoint_check.py` repeats these checks.
- The reactor's SAXSpoint file transfer keeps the SAXSdrive subfolders (they carry the sample
  name); before, it copied flat and renamed clashes `__2`.
- Not yet: the Background app still defaults to auto scale (set Fixed 1.0 for SAXSpoint files),
  absolute units after background, and the other §4 items of
  `docs/design/SAXSPOINT_REDUCTION_SPEC.md`.

## November 2026

### One campaign, one X-ray instrument

- Reactor: the X-ray instrument does not change while conditions from the
  Conditions folder (the Analyser campaign) are queued; typed conditions are only
  re-checked. Abandoned run records now carry the instrument and heater too.
- Analyser: a campaign records the reactor's instrument at Start. A result
  measured on another instrument is held (`held: "instrument"`, Accept lets it
  count), and the campaign pauses instead of writing a condition while the
  reactor is set to another instrument. Tests: `tests/test_campaign_one_instrument.py`.

### Analyser: Pause and Abort next to Start

- **Pause** / **Resume** and **Abort** moved from the Report tab to the Setup tab,
  next to **Start campaign**. The Abort confirmation now says the queued
  conditions are withdrawn (NOT RUN).

### Instrument change keeps a valid queue

- Switching the X-ray instrument or heater no longer needs an empty queue: every
  queued condition is re-checked with the checks a new one gets (SAXSpoint file
  postfix, heated recipes need a heater). If one fails, nothing changes and the
  queue stays as it was. Switching to the SAXSpoint with conditions queued picks
  the separate heater (the SAXSpoint cannot heat through SAXSdrive).

### Synthesis app deep audit: 35 fixes

- Data: a run or flush is held (flow unchanged) while its X-ray shot is still
  being taken, so reagents never reach a background and flush solvent is never
  measured as a sample (RC1/RX3); a SAXSpoint shot only accepts its own reply
  (RX1); only files new since the shot are copied, never skipped on name and size
  (RX2); a SPEC wait that times out is a failure (RX4).
- Safety and security: cross-site requests refused (RA1); recipe ids and save
  folders cannot carry SPEC commands or paths (RA2); a condition is never dosed
  twice (RA3); an E-stop closes the run on the record and retires its file (RA4);
  a blocked start cools down and turns autonomous off (RC2); no heater is left
  hot by a swap, the E-stop latch survives a backend switch, shutdown cools a
  separate heater (RC3); the temperature is watched during an E-stop (RC5).
- Robustness: anonymous "measurement complete" ignored in campaigns (RA5); lead
  must be ≥ 0 (RA6); a project switch starts from the config defaults and is
  refused mid-run (RA7); nothing starts after shutdown (RA8); refused run settings
  are reported, not saved (RA9); bad request bodies are 400s (RA10); no setpoint
  re-sent to a busy link (RC4); SAXSpoint flags tied to their link (RC6); ping
  never waits for a measurement (RX6); bounded lists (RX7).
- Page: check results belong to one setup and expire after 10 min (RU1); SAXSpoint
  settings are filled from the server and blanks never wipe them, the address is
  editable, the simulator's values never shown as the real ones (RU2, RU8); the
  summary needs the checks to have passed (RU3); one bad number cannot freeze the
  page (RU4); heater None with temperature arming is flagged (RU5); errors show on
  every tab (RU6); Start and Run autonomously ask first in Hardware (RU7); the two
  mode toggles lock alike (RU9); wording, Test trigger by state, accessibility
  (RU10 to RU12). Details: `docs/audits/SYNTHESIS_DEEP_AUDIT_2026_11.md`.

### Reactor: the Instruments tab in five steps

- 1 Setup (mode, X-ray instrument, heater in one card) · 2 Pumps (tare, marked
  Hardware only, and limits) · 3 X-ray instrument (its test; the SAXSpoint's
  operator steps and command list folded) · 4 Heater and temperature (one card) ·
  5 Readiness checks last, as the go / no-go. Each card shows a ✓ / to do chip; a
  failed check links to its step; the UV-Vis placeholder is gone.
- Fixes: heater None no longer fails the temperature check; "(µL/min)" no longer
  reads "(ML/MIN)" in upper-case titles; a real test shot (Collect now, Test
  trigger) asks first in Hardware and Send stop looks like a warning; the
  temperature note says when timed arming does not wait for the temperature.

### Reactor: readiness checks say which mode they test

- The checks card (Instruments tab) shows SIMULATION · the simulated rig or HARDWARE ·
  the real rig, with its own Simulation | Hardware switch (the same as the top bar,
  locked during a run or autonomous mode). Results are cleared the moment the mode
  changes, and a simulated temperature never reads as "live".

### No grey text on the platform

- Secondary and tertiary text (`--muted`, `--faint`) now use the main text colour
  in every app and the hub: near black in the light theme, near white in the dark
  one. Sidebar labels and hints are no longer faded, and text that was dimmed with
  opacity is at full strength. Disabled controls still use `--disabled`, so they
  keep reading as disabled. One change in `assets/icons/swaxs-tokens.css`, copied
  to every app's `static/`.

### Reactor: X-ray instrument and heater choice (the SAXSpoint 700 wired in)

- The first tab is now **Instruments** (was Hardware test). Card 3 chooses the X-ray
  instrument, **Beamline 1-5** or **SAXSpoint 700**; card 3b the heater, **through
  SPEC**, a **separate controller** or **None**. Changed only when idle, with an
  empty queue and autonomous mode off; each run record keeps both. Defaults are
  exactly as before (beamline, heater through SPEC) and add no new check.
- SAXSpoint: trigger only (ping / start / stop), the postfix is the recipe's own
  `<recipe_id>_<keyword>` and is checked when the recipe is queued; its files are
  copied into `2D/SAXS` (local folder or SFTP, read only on the instrument PC). A
  failed, canceled or missing measurement pauses autonomous mode, raises
  `reactor.safety`, and nothing starts until the operator restarts SAXSdrive and
  pings. A run never advances early while its sample is still being measured.
- Heater None refuses heated recipes at intake and never sends a setpoint; a
  separate heater must pass a read-only test before a heated run (simulated only
  until its driver exists); every setpoint above T_max is refused, never clamped.
- **Autonomous setup** opens with a summary (instrument, heater, checks) and Start
  says exactly what is missing. New routes `/api/instruments`,
  `/api/instruments/test_heater`, `/api/saxspoint/{ping,stop,transfer_test}`;
  new event `reactor.instrument`; config sections `instrument:`, `heater:`,
  `saxspoint:`. The pipeline does not read SAXSpoint (NeXus) files yet.
- Simulation | Hardware: refused while autonomous mode is on; names the instrument
  and heater it makes live; resets their checks. The instrument choice survives a
  restart, and auto-run is never resumed into a different backend or instrument.

### SAXSpoint 700: trigger-only driver and a simulated SAXSdrive (not wired yet)

- `src/beamline/saxspoint.py`: a simulated SAXSdrive Command Interface (TCP, JSON
  ping / start / stop, finished / failed / canceled, the operator's Automatic
  Experiment, the known trigger-timeout issue) and the trigger-only client behind the
  beamline interface. It sends only `ping`, `start` and `stop`, keeps its own timeout,
  never sends `stop` by itself and refuses temperatures. Every command:
  `docs/SAXSPOINT_COMMANDS.md`. Read-only check: `tools/saxspoint_ping.py`.
- Mockup `docs/archive/mockups/instrument_mockup_v3.html` follows the same workflow.
- Its data reach the project by a **local folder** (platform on the SAXSpoint PC) or
  **SFTP** (another PC, the calibration app's connection), same rules: read only on
  the instrument side, copied once the size settles, and "finished" counts only when
  the file has arrived (`src/beamline/saxspoint_transfer.py`). One supervised test:
  `tools/saxspoint_trigger_test.py`. Mockup v7 shows both setups.

### Reactor and Analyser quick audit: 9 fixes

- Reactor: "after" mode measures each background at its own condition's T
  (RQ1); Stop during a ramp cools the reactor (RQ2); non-numeric or NaN flush
  values are refused with a 400 (RQ3); a temperature that is never reached now
  alerts the watchdog (RQ4).
- Analyser: q units come from the column label only, so an "å" in a path no
  longer makes sizes 10x too small (AQ1); a late result for an expired condition
  still counts after a restart (AQ2); Continue replays what the loop learned and
  your accepts (AQ3); Start checks the target on the server (AQ4); Continue uses
  the reactor's configured feedback folder (AQ5). Details in
  `docs/audits/OPEN_DEFECTS.md`.

### Reactor: backgrounds measured at their sample's temperature

- The reactor no longer cools to room temperature after every synthesis. During
  the flush it **ramps** to the temperature of the sample the background pairs
  with: the next condition's T (`background_when: "before"`), or the finished
  condition's T held (`"after"`).
- The background fires only once the setpoint and the reading agree (the same
  gate as temperature arming, in either arm mode); the flush keeps running while
  it ramps and never ends before its background. After `temperature.timeout` it
  fires anyway with a warning. With no temperature source wired it fires on the
  flush timer and says so.
- `temperature.cooldown_c` is now used only when no condition follows (queue
  empty, paused, Stop). The reactor page shows "ramping to … °C, background waits".

## October 2026

### Analyser: no fixed 3-min wait before the next recipe; More options open

- One profile per recipe, so the model now learns as soon as the profile's final
  fit is ready and the next recipe goes to the reactor straight away: seconds with
  Catalogue + BIC; with AI-assisted structure, when the AI fit is done (at most
  3 min, then the quick fit). "Wait for more batches" now defaults to 0; set it
  above 0 only for several batch profiles per recipe.
- The More options sections in Setup start open.

### Every app: the same content margin as the reactor

- Content now starts 22 px from the left column (18 px under the tabs) in every
  app; before it ranged from 18 px (reduction, average, watchdog) to 32 px
  (analyzer) and 48 px (calibration, analysis, hub).

### Analyser: Expected shape defaults to sphere only

- A fit of any other structure, core-shell included, is held until you accept it.
  Choose "sphere (core-shell counts)" or "any shape" in Setup when that fits the sample.

### Analyser: Activity log docked at the bottom, as in the reactor app

- The log is no longer a foldable card at the end of the page: it is docked at the
  bottom of the main column (150 px, 500 lines), visible on every tab while the
  page scrolls above it.

### Analyser: thinking "standard" by default; "off" no longer fails the connection

- The AI levels and Test AI connection default to thinking **standard**.
- With thinking **off** the request sets temperature 0, which some gateway models
  refuse; it now retries once without temperature and remembers that model, so
  Test AI connection and the AI levels work with every thinking level.

### Analyser: checker for every function in simulation; broad-distribution fit fix

- `python tools/analyzer_check.py` prints PASS / FAIL per Analyser function (by its
  tests); `--loop` adds one simulated closed-loop campaign per design-loop method;
  `--ai` adds real AI calls.
- Fixed AN15 (found by the checker): size distributions are now integrated over
  ±6σ (was sasmodels' default ±3σ), so broad spheres (PDI above about 0.15) are no
  longer fitted as core-shell or sticky spheres with the wrong size. The simulator
  and the fitter benchmark use the full distribution too; the benchmark numbers in
  `docs/benchmarks/FITTER_BENCHMARK_2026-10.md` need a re-run.

### Analyser quick audit (AN1 to AN14)

- `docs/audits/ANALYZER_QUICK_AUDIT_2026_10.md`: 14 findings, 2 HIGH (a restart
  switches the fitter to the default; the first batch trains the model, = O7),
  all filed in the register.
- Fixed AN1, AN5, AN7: a resumed or continued campaign fits with the fitter it
  started with (paused, or Continue refused, if that fitter is missing), the
  fitter cannot be changed while a campaign runs, and Continue keeps the frozen
  fitter knowledge.
- Fixed AN6, AN8, AN9 (disk over long runs): frozen fitter snapshots are written
  only at Start and pruned; the AI fitter cache keeps 5,000 entries / 30 days;
  trace files are kept 90 days.
- Fixed AN2 (= O7), AN3, AN4: a recipe's batches are collected until its run has
  ended and no batch came for the settle time (Setup, Target & limits, More
  options, default 3 min), then the model learns once from the best batch; the AI
  fitter no longer holds up the loop (Catalogue + BIC at once, the AI refines in
  the background); knowledge tests wait until a campaign has finished.
- The design loop learns from the better fit of each profile: it waits for the
  AI fit (at most 10 min), which replaces the quick Catalogue + BIC fit only when
  its BIC is lower.
- AI fitter safety: the design loop waits at most 3 min for an AI fit; each AI
  call times out after 45 s with no retries; after 3 failed AI fits in a row
  (errors, timeouts, unusable or hallucinated answers, very slow fits) the AI
  fitter pauses for 30 min (Catalogue + BIC only, no tokens); at most 60 AI calls
  an hour; refits too late to help are skipped (`src/fitting/ai_guard.py`).

### Analyser: clearer Setup, named knowledge bases with a Fitter part

- **Setup** now reads top to bottom: Data folders, Target & limits, **Knowledge
  base** (pick one by name, e.g. Pd nanoparticles, with a two-line summary),
  **Fitting**, **Design loop**, Starting recipes. Fitting and Design loop are
  separate full-width lists, each ordered Standard, then ML, then Agentic.
- Case-by-case settings moved under **More options** in their step: Min fit
  confidence; optimiser tuning; AI review interval, apply mode, Claude model and
  thinking; your own starting recipes. Test AI connection stays visible.
- **Knowledge bases** have two parts, Fitter first, then Design loop. The AI
  fitter's sources, notes, judged fits, settings and evaluation now live in the
  base (`ai_knowledge/design/<id>.json`, key `fitter`), not per project; what the
  design loop uses (literature, notes, past campaigns, verdicts, every AI pick)
  is also saved with the base. Setup no longer has these ticks.
- Calls on fits go to the running campaign's base, else the one chosen in Setup.
  A project's older `fit_knowledge.json` can be copied into a base (the file is
  left as it was). Export / Import carry the Fitter part (notes as drafts).

### Analyser: knowledge for the AI fitter

- Setup step 3, with **AI-assisted structure**, now chooses what the AI fitter
  reads: **Guinier's knowledge** part by part (model catalogue, always; operator
  corrections; group SOPs; SAXS guidelines; literature passages found per curve,
  when the index is built; expert cases) and **this project's knowledge**
  (`<project>/fit_knowledge.json`): your notes and your judged fits.
- **Fitting tab**: Right / Wrong-model call under the plot, with the right
  catalogue model and a note. For each new curve the AI sees the most similar
  judged curves (never its own). Repeated corrections draft a note that waits for
  approval.
- Frozen at Start with a content hash; every fit records the version and what it
  used. Without a snapshot the fitter behaves exactly as before.
- **Knowledge, Fitting knowledge**: Project notes, Judged fits, and Fitting
  evaluation (refits the judged curves with Catalogue + BIC and with the AI given
  Guinier's knowledge only, plus notes, plus notes and judged fits; leave one
  out; approve-only improvement that must also win on the held-out half).
  `src/fitting/fit_knowledge.py`; tests `tests/test_fit_knowledge.py`.

### Analyser: choose the Claude model and thinking; test the AI connection

- The Analyser (and the AI fitter, knowledge drafting and loop advice) now log in
  and pick their model exactly as Guinier does, from one module,
  `src/ai/models.py`: `~/.claude/settings.json` is loaded first, and the default
  is a SLAC-gateway model id (`us.anthropic.claude-sonnet-4-6`). Before, they
  fell back to a bare `claude-sonnet-5`, which the gateway rejects, and read the
  default before loading the settings.

- The AI level's box in Setup step 3 now sets the **Claude model** (default from
  your settings, or Sonnet 4.6, Sonnet 5, Opus 4.8, Opus 5, Haiku 4.5; `src/ai/models.py`) and **Thinking** (off,
  standard, deep). Both are recorded with every decision and shown in Report.
- **Test AI connection** (and `python tools/ai_check.py --all`) makes one tiny
  real call and says Connected with the model and time, or the error type; a
  credential is never shown. The Ready list uses the result.

### Analyser: verdicts, replay test and the approve-only improvement loop, Phase 4

- **Verdicts**: Good call / Bad call with one line why on every run in Report,
  Decisions (now listing every run, not only AI picks). Kept with the run and in
  the campaign's knowledge set at once; AI levels read them when Setup ticks
  Your verdicts (Knowledge tab, Your verdicts; one per run, Retire).
- **Did the knowledge help?** (`src/design_knowledge/replay.py`): each finished
  campaign of a set is replayed against an emulator fitted to its own measured
  runs; Random, GP + EI, + past campaigns, + recipes from cards, and optionally
  AI Co-pilot run fresh campaigns with its target and budget. Runs to reach the
  spec and best score after 10, with the caveats stated. Report and Knowledge,
  Evaluation; background job.
- **Harness settings per set** (recipes from knowledge, AI shortlist size, Pilot
  trust region), frozen with the campaign. **Propose improvement** tunes them on
  the older campaigns and proposes a change only if it also wins on the most
  recent one; nothing changes until the operator approves.
- Campaign entries now carry tolerance and PDI cap, so they can be replayed.
- Tests: `tests/test_replay.py` (10); page check 110.

### Analyser: AI Advisor, Co-pilot and Pilot, Phase 3

- `src/optimizer/ai_design.py` wraps the chosen optimiser. **Advisor**: the
  optimiser picks; reviews every 5 or 10 runs may narrow the working range,
  applied only inside the search range (undoable) or after the operator's
  approval. **Co-pilot**: the AI picks one of the optimiser's 5 (its own pick
  first) and must cite. **Pilot**: the AI writes the recipe, checked against
  the search range, pump windows, hard caps, working range, a trust region and
  repeats; one retry, then the optimiser's pick; reviews cannot be off; Start
  needs a confirmation.
- Harness: fixed JSON, code-chosen context (the frozen approved cards only when
  "every AI pick" is on), validation with fallback, cached answers, every
  decision recorded and traced (kind "design"). The AI call runs in the
  background, never under the campaign lock; a pause or abort drops its answer.
- Report, **Decisions**: AI picks, agreement with the optimiser, fallbacks,
  working range, Apply / Reject / Undo. State survives a restart.
- Compare methods can race AI Co-pilot and Pilot (needs the AI login; without
  it they run as GP + EI and say so). The Guide has a page per level.
- Tests: `tests/test_ai_design.py` (27, a scripted stand-in AI); page check 105.

### Analyser: knowledge sets and the Guide, Phase 2

- **Knowledge tab**: design knowledge per chemistry (`src/design_knowledge/`,
  stored in `ai_knowledge/design/`, not read by the assistant). Add knowledge by
  web search (OpenAlex), DOI, PDF, pasted text or your notes; everything lands
  in Drafts for approval; cards are typed (setting, effect, numeric range,
  source), checked against the search range (clipped, or outside and unused)
  and flagged when they read like a safety limit. AI drafting must quote the
  text for every card; without an AI login a sentence filter drafts instead.
  Versioned, nothing deleted (Retire), Export / Import (imports arrive as
  drafts). Finished campaigns join the set with their measured runs.
- **Setup step 4, Knowledge for this campaign**: the set (matching
  `chemistry.yml` preselected), Use Literature / Your notes / Past campaigns.
  **Starting recipes from knowledge** go inside the range the approved cards
  allow (3 by default, out of the spread); contradictory cards keep the full
  range. **Past campaigns** warm-start the optimiser's model (scored against the
  new target, no budget used; `CampaignController(prior=...)`). The set's
  version is frozen at Start and kept for resume and Continue.
- **Guide tab** (`src/optimizer/guide.py`): one page per goal, method and
  concept; every method links to its page.
- Tests: `tests/test_design_knowledge.py` (18), page check now 92 assertions.

### Analyser: goal column and the new Setup, Phase 1

- The Autonomous Analyser (5107) now has the platform's left column: the
  campaign **Goal** (Hit a size, Map the in-spec region, Size vs PDI trade-off,
  Compare methods), with the same Setup · Fitting · Report tabs for every goal.
- **Setup** is four numbered steps: Data folders (Conditions checked against
  the reactor's folder), Target & limits (PDI labelled σ/R̄ from the SAXS fit,
  new **Expected shape** and **Min fit confidence**, the search range shown
  read-only from the reactor config), How it fits & searches (method lists
  grouped Standard / ML / Agentic, filtered to the goal), and **Starting
  recipes** (spread out plus up to 5 of your own; Preview shows the exact cold
  start). A Ready-to-start card checks the setup.
- **Safety**: your own starting recipes are refused unless complete, finite,
  inside the search bounds and pump windows and under the reactor's hard caps;
  a refused Start changes nothing. Every recipe a simulated loop writes is
  checked with the reactor's own `validate()` in the tests.
- **Held results** (`src/optimizer/intake_rules.py`): a fit of another shape
  than expected counts against the budget but does not train the model or end
  the run until the operator accepts it (Fitting tab). The Fitting table shows
  diameter and a Scored column (yes / weak / held).
- **Pause / Resume** (Report tab): no new recipe while paused; results already
  in flight are still recorded; survives a restart. Abort moved beside it.
- Compare methods races only methods that optimise the same score (Random,
  GP + EI, GP + UCB, TuRBO), Random and GP + EI ticked by default, with the
  Setup target.
- Diameter everywhere in the UI (the optimiser still works in radius).
- API: `POST /api/campaign/pause`, `/accept`, `/preview`, `GET /api/search_range`;
  `/api/campaign/start` takes `seeds`, `expected_shape`, `confidence_min`.
- Tests: `tests/test_analyzer_campaign_controls.py`, the jsdom page check
  (now 76 checks).

### Structure fitter, Phase 4: the AI proposes, physics fits

- **LLM-assisted** in the Analyser is now a real structure fitter
  (`src/fitting/llm_structure.py`): the AI reads the curve's features, the
  pipeline context (recipe, `chemistry.yml`, normalisation, background and
  quality flags), a log-log and Kratky plot and the knowledge bundle (model
  catalogue, corrections, SOPs, SAXS guidelines, cached), and names up to 3
  catalogue structures. Each, plus a sphere baseline, is fitted by the robust
  fitter and the lowest BIC wins; a poor winner gets one residual check.
  Proposals are cached per curve, every decision is traced (kind "fitter"),
  and with no AI login or a bad answer it falls back to Catalogue + BIC.
- Benchmark hard sets with real-data problems; Catalogue + BIC 55 % of shapes
  on hard held-out curves, so there is room for the AI to show its value.
- Speed: the catalogue and LLM fitters no longer run the slow sphere fit first
  (48 s down to 5 s on an aggregated curve); each model has an enforced time
  budget (a long rod could previously run for minutes).
- Tests: `tests/test_fitter_phase4.py` (a stand-in AI, no login needed).

### Structure fitter, Phase 3: benchmark

`tools/fitter_benchmark.py` (logic `src/fitting/benchmark.py`) scores every
fitting method on simulated curves of the five catalogue shapes with known
truth, on separate practice and held-out sets, resumable. Held-out, 40 curves:
Catalogue + BIC 100 % shape correct, median size error 0.3 %; sphere fit and ML
regressor 20 % (spheres only) with 49 % and 38 % median size error. Results and
limits: `docs/benchmarks/FITTER_BENCHMARK_2026-10.md`. Test:
`tests/test_fitter_benchmark.py`.

### Structure fitter, Phase 2: robust fitter and Catalogue + BIC method

- `src/analysis/model_fit.py`: fits one catalogue model robustly (scale and
  background solved exactly at every step, sizes on a log scale, bounded least
  squares from several starts seeded by the curve's features, coarse-then-fine
  with a time budget per model). The old `sasmodels_fit` had returned a 50 Å
  sphere as 76 Å; this recovers sphere, cylinder, core-shell, ellipsoid and
  mass-fractal parameters within 2 %.
- New fitting method **Catalogue + BIC** in the Analyser: every catalogue shape,
  then the best with structure factors, lowest BIC wins; picked the true shape
  for 5 of 5 test curves. Reports an equivalent radius to the optimiser.
- The Analyser now records the real model name (not always
  `polydisperse_sphere`), draws any model's fit curve, writes the model's
  parameters ± errors into the Fit record, and asks for the AI comment once
  per curve (it was twice with LLM-assisted).
- Tests: `tests/test_fitter_phase2.py`.

### Structure fitter, Phase 1: context and features

Groundwork for the LLM-assisted structure fitter (plan:
`docs/design/LLM_FITTER_PLAN.md`). `src/analysis/features.py` computes the
model-free features of a curve (Guinier, Porod exponent, Kratky, p(r) Dmax,
invariants, low-q slope, and new oscillation-minima detection);
`src/analysis/fit_context.py` collects what the pipeline knows about a curve
(recipe, `chemistry.yml`, normalisation, background QC, quality flags);
`sasmodels_fit` now reports χ², BIC, AIC and 1σ parameter errors; the closed
model catalogue is `ai_knowledge/rules/saxs_models.yml`; Reduction records the
normalisation mode. Test: `tests/test_fitter_phase1.py`.

### Assistant knowledge organised; every answer traced

- **One layout** for everything the assistant knows (`ai_knowledge/README.md`,
  paths defined once in `src/ai/layout.py`, every source listed in
  `ai_knowledge/sources.yml`): `rules/` (corrections, group SOPs, and the base
  prompt, moved out of `assistant.py` into `system_prompt.md` unchanged),
  `reference/` (literature, user papers, beamline), `cases/` and `evals/` (to be
  filled), `index/` (search index, not in git). Group SOPs are now shared in git.
- Older clones migrate automatically on the assistant's first start; the index
  log's paths are rewritten so no paper is indexed twice.
- **Traces:** every answer writes one line to `logs/assistant_traces/` with the
  prompt parts used, passages retrieved, tool calls, token use and any error
  (`src/ai/traces.py`; local only, no credentials; `SWAXS_ASSISTANT_TRACES=0`
  turns it off). Groundwork for scoring and improving the assistant, after
  Meta-Harness (arXiv 2603.28052). Test: `tests/test_assistant_knowledge_layout.py`.

### Platform quick audit: 37 fixes (Q1 to Q37)

- **Security:** the assistant binds to localhost only; `run_python` runs under an
  audit-hook guard (no network, no programs, no reads or writes outside the
  project and temp); hub and assistant refuse cross-site POSTs.
- **Silent data errors:** Reduction no longer skips a SAXS frame because its
  WAXS twin exists, and matches beamline CSVs on whole name parts (`scan1` never
  matches `scan10`); Analysis converts Å⁻¹ files to nm⁻¹; Background truncation
  is per detector (WAXS off by default); auto Guinier iterates to q·Rg ≤ 1.3 and
  flags a fit that does not converge.
- **Monitors:** a quick Stop then Start can no longer run two loops (Reduction,
  Background); Run now and Watch exclude each other.
- **Loop:** an expired condition is withdrawn and a late result replaces the
  failure; the ML regressor reports low confidence on noise and railed sizes;
  the analyser follows the reactor's Conditions folder; the search space honours
  per-pump limits; Continue and restart keep the right ask count and pending fits.
- **Platform:** `SWAXS_HUB_PORT` reaches every app; the watchdog reports a lost
  bus and shows whether each message was actually sent; hub log handles close
  (Windows crash logs survive restarts); Windows launcher banner fixed.
- Full list: `docs/audits/PLATFORM_QUICK_AUDIT_2026_10.md`.

### Two loop fixes

- **Average: frames per average.** The page shipped N = 30 while the reactor
  collects `spec.frames` = 10 per acquisition, so no loop batch could ever
  complete. The default is now read from `reactor/config.yml` (10 if it cannot
  be read). Test: `tests/test_average_batch_deadlock.py`.
- **Assistant: corrections store.** Chat corrections were appended as JSONL
  lines into `ai_knowledge/corrections.json`, which then stopped parsing, so
  every authoritative correction silently dropped out and the next one added
  overwrote the rest. They now go to the per-user `corrections.jsonl` again,
  and an already affected file is repaired on read (array kept, stray lines
  moved). Test: `tests/test_corrections_channel.py`.
- README and QUICKSTART show the new SWAXS app icons (`tools/build_doc_icons.py`).

### Calibration, forms and Background layout

- **Calibration: Detector menu instead of a Pixel box.** pyFAI-calib2 crashed
  when given only a pixel size (no detector shape). The app now passes a pyFAI
  detector model (`--detector`): **Auto** picks it from the image shape, or
  choose any pyFAI model, grouped by manufacturer (`/api/detectors`). The GUI
  opens with the loaded file as a detached process, so a crash cannot affect
  the other apps (`src/preprocess/calib.py`, `tests/test_calib_launch.py`).
- **Forms: label beside its box** in every app, two fields per line, stacking
  below 1100 px (`assets/icons/swaxs-tokens.css`).
- **Background Subtraction: setup in numbered, logical order.** The file
  buttons (including List) sit together in step 3, and the old "ML output:
  truncate & rebin" card is now **Output q-range & rebinning**, near the end.
- **Hub:** the Bus badge moved to the right of the top bar.

### SQLite manifest store

- The manifest is now stored in `manifest.db` (SQLite, WAL mode,
  `src/manifest_store.py`) with indexed `files`, `analyses`, `background`,
  `quality`, `reactor_runs` and `events` tables. `src/manifest.py` keeps the same
  dict API, so no app changed.
- Every save is one transaction; `manifest.json` is still exported after each save
  for readers of the JSON.
- Rotating snapshots in `.manifest_snapshots/` (throttled to one per 600 s per
  process, plus a `preshrink-*` snapshot whenever a save would drop most of the
  file index). A missing, empty or unreadable DB is restored from the newest
  snapshot; an unreadable JSON with nothing to recover from raises
  `ManifestUnreadableError` instead of starting an empty store.
- `SWAXS_MANIFEST_BACKEND=json` restores the old single-file store. Tests:
  `tests/test_manifest_sqlite.py`, `tests/test_manifest_snapshots.py`,
  `tests/test_manifest_db.py`.

### Operator entered once, in the hub

The operator name moved from the reduction app to an **Operator** box in the hub
top bar. The hub saves it (`logs/hub_operator.txt`), writes it to the project
manifest as `project_meta.current_operator` and exports `SWAXS_USER_ID` to the
apps it launches. `src/operator_id.py` resolves it for provenance: explicit value,
then the manifest, then `SWAXS_USER_ID`, then the OS login.

### Browse… on every folder field

Folder fields across the apps open the shared folder picker (`swaxsBrowse` in
`_icon_helpers.html`). `src/folder_browse.py` serves `GET /api/browse` for the
apps that had no browser of their own; a relative path opens inside the project
folder. Read only.

### Docs refresh

Developer docs checked against the code: `docs/ARCHITECTURE.md` describes the
system as built, the hardening plan and the defect register carry a Done or Open
status with evidence for each item, completed audits carry a status block, and
the design docs state what is built.

### Reactor quick audit: four follow-up fixes

- **Flush pump changed mid-flush** stopped the NEW pump at the end of the flush and
  left the one actually flushing running. The flush now remembers its own pump
  (`_flush_active`) for stopping and supervision; a new choice applies from the
  next flush, and the log says so.
- **Idle pump still flowing during the flush** is now detected without needing a
  `volume_limit`: after `safety.flow_settle_s`, a non-flush pump above a few µL/min
  for `safety.bad_flow_s` warns once (E-stop with `safety.flow_fault_estop: true`).
- **Shutdown** idles the pumps, waits up to 1 s for the loop, idles again (a tick
  in progress could have commanded a flow), closes the pump ports, and only then
  waits for SPEC; a tick after shutdown commands nothing. Fits the hub's 5 s window.
- **Checklist**: an error inside a check stays inside its line; the beamline check
  fails on stale readings; expected pumps follow the flush pump chosen in the app.

### Reactor: all residual risks closed, hardware checklist, controller split

- **R6** the flush (the longest phase) is now supervised like the run: flow faults
  warn once (E-stop only with `safety.flow_fault_estop: true`), and a non-flush
  pump that keeps delivering past its `volume_limit` during the flush E-stops.
  Only volume delivered during the flush counts, so a run's ramp-down tail
  cannot trip it.
- **R5** "Start pumps now" asks for confirmation (showing the current and target
  temperature), and the log records the temperature the pumps started at.
- **Run all checks** on the Hardware test tab: a read-only checklist (pumps
  connected and answering, pressure, temperature is live, I₀/bstop arriving) with
  a fix hint for each failure. `src/reactor/checks.py`, `GET /api/checks`,
  `POST /api/checks/run`. Sends nothing to the hardware.
- **controller.py split** into `controller.py` (API, loop, status, shutdown),
  `sequence.py` (run order), `supervisor.py` (safety) and `collection.py` (SPEC
  shots). Methods moved verbatim (all 46 compared as parsed code: identical).
  A golden Simulation run recorded before the split is replayed by
  `tests/test_reactor_golden_run.py`; it matches exactly.

All eight July reactor risks are now closed in `docs/audits/OPEN_DEFECTS.md`.

### Reactor residual risks re-checked (R1 to R8)

The eight July reactor risks in `docs/audits/OPEN_DEFECTS.md` were checked against
the code. R1, R2, R3 were already fixed. Fixed now: **R7** `shutdown()` joins the
control loop and closes every pump serial port after idling (an open COM port
blocked the next start on Windows); **R8** every run record and manifest entry
carries `backend` (mock or real), so a campaign can tell simulated runs from real
ones; **R4** `run.end_on_measurement` documented as a no-op (measurement-end is
always on). R5 is by design. R6 (volume and flow checks during the flush) was
closed in the entry above. No setting in `reactor/config.yml` changed. Tests:
`tests/test_reactor_open_defects_2026_10.py`.

### Synthesis instrument contract (phase 0)

New `src/synthesis/` package: the contract every future synthesis route and probe
will implement (describe, connect, tests, setup, compile, execute, safe_state,
estop) and an `InstrumentSession` that gates Test → Setup → Ready → Run, refuses
out-of-limit recipes before anything moves, and always ends a failure or e-stop
in safe state. A simulated `ToyMixer` exercises it in
`tests/test_synthesis_contract.py`. Additive only: the reactor app, `src/reactor/`,
`src/beamline/` and `reactor/config.yml` are untouched, and a test fails if any of
them imports the new package. No instrument is registered; robot and well plate
routes stay placeholders until they are developed.

### Autonomous Synthesis: new page layout

The reactor page now uses the left column layout of the other multi-section
apps. Left column: the synthesis route (Flow reactor; robot and well plate are
placeholders), with all pump controls and the emergency stop at its foot. Three
tabs, each a numbered sequence: Hardware test (tare, pump limits, beamline test
shot with live bstop and I₀, reactor temperature), Autonomous setup (recipe
source, timing, data collection, run) and Live plots (flow, pressure, beamline,
run status). The Activity log is docked below and always visible. Every control,
element id, API call and the canvas plotting code are unchanged; forms put the
label beside its box, two per line, and the type scale matches the other apps.
"Run duration" reads "Synthesis duration". A runnable copy with a simulated
backend is `docs/mockups/synthesis_flow_mockup.html`, built from the real page by
`docs/mockups/build_flow_mockup.py`. Plan for the modular instrument platform:
`docs/design/SYNTHESIS_PLATFORM_PLAN.md`.

## September 2026

### No WAXS peak-finder on SAXS data → structure-factor interpretation

Operator rule: SAXS profiles were being auto-classified as WAXS ("sharp Bragg
peaks") and then overridden every turn — noisy and wrong. `route_modality` is now
detector-aware: a SAXS-detector curve is never voted WAXS; any peak is reported as
a structure-factor correlation (with its q). analysis_tier1 passes the detector,
keeps modality SAXS, and surfaces `structure_factor_peak_q`. The system prompt now
tells the assistant to interpret a mid-q SAXS peak as a possible structure factor
S(q) and recommend the matching sasmodels S(q) (hardsphere, hayter_msa, squarewell,
stickyhardsphere) as a product with the form factor — never as a WAXS Bragg peak.
SAXS peaks are further split into (a) a single broad structure-factor bump vs
(b) real SMALL-ANGLE LATTICE diffraction from a self-assembled mesophase (lipid
nanoparticles: lamellar 1:2:3, hexagonal 1:√3:√4:√7, cubic Pn3m/Im3m/Fd3m),
identified by the q-ratio sequence and fitted with lamellar / *_paracrystal
sasmodels — still SAXS, not WAXS.
Held by `test_saxs_data_is_not_rerouted_to_waxs` and
`test_analysis_guidelines.py::test_saxs_detector_is_never_classified_waxs`.

### Assistant robustness: contain tool failures + retry transient errors

Systematic hardening so a single tool bug can't fail a whole turn: the chat loop
now wraps every tool call — a tool that raises (bug, bad input, missing data) is
caught and fed back to the model as a "Tool error…" result to recover from,
instead of propagating and crashing the turn. The Anthropic client is configured
with max_retries=4 + a 120 s timeout so transient gateway errors (429/5xx/hangs)
retry with backoff rather than failing. Together with the empty-answer guarantee,
tool_use-by-content detection, thread-safe plotting, and the sandboxed run_python,
the assistant degrades gracefully instead of going silent or 500-ing. Held by
`test_assistant_never_empty.py::test_a_raising_tool_does_not_crash_the_turn`.

### Assistant: execute tool_use by content + forceful final answer

Some turns showed the "couldn't compose a summary" fallback. Root cause: the tool
loop only executed tools when `stop_reason == "tool_use"`, but a gateway can
return tool_use blocks with a different stop_reason ("end_turn"/"stop") — the loop
then treated that round as final, dropped the tool_use, and ended with no text.
Now tool_use is detected by CONTENT (any tool_use block runs), so the loop always
completes to a real answer. The forced-summary fallback calls also now append an
explicit "write your final answer now, no tools" instruction and use a generous
token budget, so recovery produces the actual reply instead of the placeholder.
Held by `test_assistant_never_empty.py::test_tool_use_with_wrong_stop_reason_is_still_executed`.

### Assistant never returns an empty answer + plot-kwarg robustness

The assistant sometimes ended a turn with no text ("no response"), and the Porod
plot branch raised on an unexpected `sigma` kwarg. Fixes: chat() now guarantees a
non-empty reply — if the tool loop ends with no text (model returned only tool
blocks, was cut off by max_tokens, or produced whitespace) it forces a tool-less
summary call and falls back to a plain message rather than silence; every plot
function tolerates extra kwargs the model passes (sigma/q_min/Rg…); and
generate_plot clips hand-sliced q/I/sigma to a common length instead of raising.
The streaming error event is also generic now (A3). Held by
`tests/test_assistant_never_empty.py`.

### Assistant plotting made thread-safe (fixes "Too many open files")

The assistant's plot tools failed under load with `matplotlib has no attribute
'get_data_path'` and then `[Errno 24] Too many open files`. Cause: pyplot keeps
global, non-thread-safe state, and the assistant plots on a threaded Flask
server — concurrent turns corrupted matplotlib and a figure orphaned by an error
leaked file descriptors until the process ran out. `src/ai/plots.py` now
serialises every plot entry point behind one lock and closes any half-built
figure on error; the assistant process also raises its file-descriptor soft
limit at startup. Verified: 200 concurrent plots leak no figures and no FDs. Held
by `tests/test_plots_thread_safety.py`.

### Mock SNR raised so the closed loop can converge

The autonomous loop never converged in mock mode even when a run hit the target
radius and PDI: convergence also requires the fit confidence ≥ 0.5, and the mock
subtracted curve was noisy enough at high q that a good fit scored only ~0.14.
Raised the simulator flux (1e6 → 2e7) so a normal acquisition (10×10 s) scores
~0.68 and clears the gate; the loop now converges on target instead of running
the whole budget. `simulate_frame` clip ceiling raised to match. Confidence still
scales with total counts (flux × exposure × frames), so very short acquisitions
stay (correctly) low-confidence. Held by `tests/test_mock_snr_confidence.py`.

### Hub waits for an app to be ready before reporting "Started"

Starting the reduction app showed a section failing to load in the tab and then
recovering a moment later. Cause: `_start_app` returned success the instant
`Popen` returned, but a sub-app isn't serving yet — it still has to import its
(for reduction, heavy: pyFAI/fabio) dependencies and bind the port. Anything that
opened the tab off that signal raced the still-initialising server. The hub now
polls `/api/health` after launch and only reports "Started" once the app answers
(bounded ~25 s; falls back to "still initialising" otherwise, and reports a
startup exit). Also: the reduction SSE indicator starts as "Connecting…" instead
of a false "Disconnected" flash on first load.

### Realistic mock counters + Timer (better demo plots)

The i0/bstop-vs-Timer metadata plot looked degenerate on simulated data: the
mock simulator wrote a flat 1,000,000-count i0 with a clean −0.2%/frame ramp,
`bstop = i0×0.62`, and no Timer, so every sample traced the same line and the
x-axis fell back to file timestamps. The simulator now writes per-sample i0
baseline variation (±1%), gentle beam decay + per-frame shot noise, a fixed
transmission (so bstop tracks i0 while bstop/i0 stays exact), and a real
per-frame `Timer` clock that flows through reduction into the `.dat` footer. The
beam-stability plot is meaningful in demos; real-data behaviour is unchanged.

### Flush no longer doubles in before-mode closed loops

Operator report: the flush after a synthesis ran ~2× the set duration. In
`background_when: "before"` the next condition isn't queued when synthesis ends
(closed loop), so the "flush doubles as the next blank" merge never fired — the
reactor did a full post-synthesis flush *and* then a full pre-synthesis blank
flush, two full flushes per cycle. Fixed: the line is already clean coming out of
the post-synthesis flush, so the pre-synthesis blank now does a short solvent
refresh (`flush.blank_rinse_s`, default 30 s) instead of a second full flush;
arming keeps the capillary clean while the background collection finishes. A dirty
line (cold start / post-abort) still does a full flush. Held by
`tests/test_flush_collapse.py`.

### Order-free reactor/optimiser startup (supersedes R28)

The reactor is now a **pure consumer**: it no longer clears its queue on boot
(shipped `run.clear_queue_on_restart: false`) and runs whatever is queued, in
order, whenever it comes up. The reactor and the optimiser can be started in
**either order** — a cold-start condition written before the reactor boots is
picked up when the watcher goes live, and a mid-campaign reactor restart resumes
the queue. Staleness moved to the producer: the optimiser sets aside leftover
conditions when it starts a NEW campaign
(`analyzer/app.py::_clear_conditions_for_new_campaign`). This fixes the stall
where starting the optimiser first got the first condition swept away as NOT RUN.
The old "every start begins empty" behaviour is still available as an opt-in
(`run.clear_queue_on_restart: true`). Held by `test_orderfree_*` in
`tests/test_reactor_audit_2026_09.py` and `tests/test_optimiser_new_campaign_clear.py`.

Also: the analyzer no longer starves when a stale/empty `Subtracted/Good/` folder
exists — auto gate mode keys on `Good/` having data, else reads the flat
`Subtracted/` folder (`tests/test_analyzer_gate_folder.py`).

### Reactor — deep audit and hardening

A full audit of the reactor app, `src/reactor/`, and `src/beamline/driver.py`
(`docs/audits/REACTOR_AUDIT.md`) found 25 issues plus later operator reports
R26–R29. **25 fixed, 1 accepted (R4), 1 deferred (R12).** Every fix is held by
a test in `tests/test_reactor_audit_2026_09.py`, run against the pre-fix commit
to confirm it catches the old behaviour. Highlights:

- **The rig is handed back on any exit (R1).** `shutdown()` — idle pumps, close
  shutter, release SPEC control — is now wired to SIGTERM/SIGINT as well as
  `atexit`, so stopping the app from the hub (which sends SIGTERM) no longer
  leaves pumps running unsupervised and SPEC locked.
- **Blank-flush recovery (R2).** Stop / E-stop / Vent during a pre-synthesis
  blank flush used to strand the staged condition and silently drop the
  background for every later condition. The staged recipe is now returned to
  the front of the queue.
- **Over-temperature interlock can no longer be blind indefinitely (R3).** The
  staleness alarm is suppressed only while a 2D acquisition is within its
  expected exposure × frames; a hung collect that overruns is reported.
- **Bounded run/collection settings (R8).** Zero and negative run duration,
  flush rate, flush duration and arm-wait are refused with a reason — closing
  the same class of "structurally valid, scientifically empty" hole as the
  Run20 zero-exposure bug.
- **Runtime pump-limit enforcement (R9), and a pump delivering ~nothing is a
  fault (R14).** On the real backend the app refuses to open ports while any
  `sensor_min` is 0.
- **Vent during a run writes the run record (R10); an arm timeout is reported
  and the queue continues (R11).**
- **Operator-facing surfacing:** a persistent fault banner for E-stop failures
  (R5); supervisor / temperature-source honesty on the page (R6); a
  disconnect indicator (R17); controls that say when they did nothing and
  disable when they can't work (R16).
- **Persistence:** saved pump limits and conditions folder load at startup
  (R7); run settings *and* the beamline data-collection settings (exposure,
  frames, trigger-before-end, tags, save folder) survive a restart (R29), and
  the "settings restored" banner names both sets.
- **R4 (accepted):** `read_refresh_cmd` (`ct 0.1`) is now throttled by its own
  `spec.refresh_min_interval_s`, separate from the read cadence. The operator
  kept it at `0.0` (count every read) for a live 1 Hz trace; `sauto off` or
  `read_source: "epics"` is the way to cut the dose. The read interval is back
  at 1 s so the temperature trace is smooth and the interlock reacts fast.

### Autonomous loop — pause, queue and restart semantics

Found by the operator after the audit closed:

- **Stopping autonomous mode now pauses the loop (R27).** `auto_run` was only
  read at intake, so a running campaign chained through the whole queue
  whatever the toggle said. Turning it off now lets the current condition
  finish and flush, then stops at `ready` with the queue kept. The button
  shows a distinct "Pausing after this condition" state.
- **The paused window is when you change beamline settings.** They unlock the
  moment the loop is genuinely stopped; re-arming resumes with the new values.
- **Condition files are the durable queue (R26).** They stay in the watched
  folder until the reactor is *finished* with a condition (ran, abandoned, or
  cleared), so turning autonomous off no longer silently consumes files, and a
  crash re-reads the queue instead of losing it. Intake ties break on filename.
- **A restart begins with an empty queue (R28)** by default
  (`run.clear_queue_on_restart: true`) — leftover files are set aside to
  `done/`, nothing deleted.

### Notifications consolidated

The reactor's "Leaving the beamline" notification card — backend and front end
— was removed. Auto Watch (port 5110) is the sole owner of every platform
notification; `docs/NOTIFICATIONS.md` and `reactor/knowledge.md` updated.

### Shared icon set across the apps and tabs

- A single SVG sprite (`assets/icons/`, built by `tools/build_icon_sprite.py`)
  now supplies each app's browser-tab favicon, its in-app wordmark, the hub
  cards, and in-UI glyphs (folder, start, stop, clear, warning, …). The build
  tool emits the sprite into every app's templates so `<use>` resolves locally.
- Tab favicons no longer cache for a day — they revalidate each load, so a
  rebuilt icon shows on the next tab load. Reduction adopted the alt-b mark.
- In-app emoji with a clean counterpart were converted; emoji with no matching
  glyph, and dynamic JS-built glyphs, were left as-is. The Assistant's inline
  chat was left untouched by request.

### Watchdog (Auto Watch)

- **Subtract ✓ boxes reset per condition.** "background average ✓ / sample
  average ✓" used to stay ticked for every condition after the first; they are
  now scoped to the condition in progress and fill as its own averages arrive.
- Left nav restyled to match the Subtraction app's flat left-accent rail; nav
  icons (Loop / Messages / Alerts) moved to the shared set; joined the shared
  layout spec (its 17 px wall-display base kept, deliberately).

### Average app — folder/path UI

- Folder path boxes now fill their row and show the whole path: fixed a flex
  `min-width:auto` floor, an `align-items:start` that stopped cells stretching,
  and made the folder cards span the full width. Browse became a compact icon
  button, matching Subtraction.
- Templates auto-reload, so UI edits show on a browser refresh without a full
  app restart.

### Subtraction — background scale (context)

The auto scale is a high-q weighted least-squares match (top 25 % window,
MAD-clipped), and the QC "under-subtraction" check reads the same window. Notes
on making the scale more robust for autonomous runs (monitor-anchored scale ≈ 1
with a bounded high-q correction, flatness/non-negativity objectives, and a
per-campaign scale-trajectory flag) are captured for future work — not yet
implemented.
