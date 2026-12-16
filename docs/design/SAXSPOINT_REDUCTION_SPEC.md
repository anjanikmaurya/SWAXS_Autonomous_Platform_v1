# SAXSpoint 700 reduction: what to build

> **Status (December 2026): BUILT.** This was the original build spec; the app now does all of it and more. Current behaviour is in `reduction/knowledge.md` (SAXSpoint 700 section) and `docs/CHANGELOG.md`; keep this file as history. Built since this spec: merge after background (default), per-mass / per-volume units after background, absolute scale without a standard (primary-beam method), level at the joins (keep absolute / fit / ratio round the join) and fixed joins (`join_q`), each setting in its own file, and the 8-section report in every .dat header (`report_header.py`). Still open: §4.2 (Background app fixed-scale hint, Mo pairing), §4.4 fit_context, §4.5 backlog window.

Build spec for the SAXSpoint 700 side of the Reduction app, from mockup v23
(its builder now `tools/saxspoint_panel_source.py`; the HTML mockups were removed December 2026). The SSRL BL 1-5
path does not change.

Reference data: `Desktop/Data_local/SAXSpoint700/Ozge_Anjani/Ni_zeolites_10292026/`
(read only). Manuals: `manuals/SAXSpoint700/vendor_docs/` (SAXSanalysis D21IB012EN-H,
Reference Guide D21IB025EN-B).

## 1. Code layout

All logic goes in `src/`. `reduction/app.py` only adds routes and the instrument switch.

| Module | Does |
|---|---|
| `src/reduction/saxspoint/reader.py` | Open `.h5z` (zip → temporary HDF5, never modify the original); return frames, count_time, I₀, I_exit, T, beam images (flipped: stored upside down), pixel_mask, geometry, wavelength, source, sample folder, file time. Decode UTF-16 text. |
| `src/reduction/saxspoint/naming.py` | Sample name from the measurement folder (`FAU_C1_000_SAXS_CuSource` → `FAU_C1`), configuration (`SAXS`/`WAXS`/`ExtremeWAXS`, `Cu`/`Mo`), panorama tile (`Pano00`–`Pano22`), index from the protocol or order of arrival. |
| `src/reduction/saxspoint/geometry.py` | `.poni` per (distance, source); beam centre from the direct-beam image (moments, ±3 mm); tile geometry from the detector translations; q check against the standard. |
| `src/reduction/saxspoint/correct.py` | Mask, frame combine + outlier test, σ, normalisation (partial absolute), detector efficiency, self-absorption, polarisation, transmission checks. |
| `src/reduction/saxspoint/integrate.py` | pyFAI: radial with MultiGeometry over tiles; extra types to `extra/`; number of points; log copy. |
| `src/reduction/saxspoint/merge.py` | Split at q = 7 nm⁻¹ (default) and the other output modes; weights; overlap check; rewrite on later configurations. |
| `src/reduction/saxspoint/pipeline.py` | One measurement → .dat files + manifest entry + report; the watcher calls this. |

## 2. Processing order (per measurement)

1. **Read** the file. Refuse if `countrate/flatfield/pixel_mask_applied` ≠ 1, unless the user overrides.
2. **Mask**: pixel_mask, −1 pixels, beamstop disc (half the stop size + 0.3 mm) + arm, threshold `0 ≤ I ≤ 1e100` (zero counts are kept), user mask per distance.
3. **Frames**: average. Use median when chosen. Outlier test 5 × scaled MAD on total counts, only with ≥ 3 frames.
4. **σ** = √counts from the file counts, before any normalisation. The larger of counting and frame spread when ≥ 5 frames (Reference Guide §8.4 tip).
5. **Geometry**: `.poni` for (distance, source). Refuse if missing (no silent interpolation).
6. **Normalise**: I = counts / (t · I₀ · T · ΔΩ_abs). ΔΩ_abs = pixel area · cos³2θ / L², not pyFAI's relative solid angle (otherwise SAXS and WAXS differ by (L₁/L₂)²).
7. **Detector efficiency**: divide by 1 − exp(−µ_Si · 0.045 cm / cos 2θ). Mo: 0.50 → 0.87 over 0–70°; Cu ≈ 1.
8. **Self-absorption** (flat sample, above 2θ = 5°) and **polarisation** (p = 0).
9. **Integrate**: radial, pixel splitting, points = radial extent in px ÷ 2; plus extra types.
10. **Merge / split** and write the files (§3).
11. **Checks**:
    - T over the beam spot: 5 %.
    - File T vs the two beam images: 1 %.
    - I₀ vs recent files of the same source: 5 %.
    - T between SAXS and WAXS: 2 % (Extreme WAXS is not compared).
    - T > 1 is always flagged.
    - A failure sends the file to Needs review.

Absolute units are **not** applied here. Thickness (cm⁻¹) or composition (cm²/g) is carried to the manifest. The conversion happens after the Blank is subtracted. In mass units T_sample = T / T_Blank, refused when T_sample ≥ 0.99.

## 3. File contract (what downstream apps read)

| Item | Value |
|---|---|
| Folders | `1D/SAXS/Reduction/`, `1D/WAXS/Reduction/`; extra views and `_log.dat` only in `…/Reduction/extra/` (consumers glob non-recursively, so extra/ is never mistaken for samples) |
| Names | `<sample>_0001_SAXS.dat`, `<sample>_0001_WAXS.dat`, `<sample>_Mo_0001_WAXS.dat`; autonomous: `<recipe_id>_sample_0001_SAXS.dat` (matches Average `_IDX_RE` and Quality `detector_of`) |
| Columns | q (nm⁻¹), I, σ |
| Footer (numbers only; the parser drops text) | i0 = flux entering · bstop = flux exiting · exposure · sdd · wavelength_nm · source (1 Cu, 2 Mo) |
| Manifest `files` | T, ΔΩ, normalisation, detector efficiency, calibration used, checks, thickness or composition, configurations merged, version |
| Later configuration | Rewrite the merged file and keep the old one as `…_v1`; emit an event so Average, Background and Quality redo that sample |

## 4. Changes needed outside the reduction app

1. **`src/beamline/saxspoint_transfer.py`** keeps the subfolders (`frames/<sample>/<config>/`). Today it copies flat and renames clashes to `__2`, which loses the sample name.
2. **Background**:
   - Until it reads a footer key, the operator sets **Fixed scale = 1.0**. The default "auto" rescales data that are already normalised.
   - Add a footer or manifest hint (`scale_hint`) so it picks Fixed automatically.
   - Pair Mo samples with the Mo Blank by source, not by name-token overlap.
3. **Background merge after subtraction**: does not exist yet. The "after background" merge option stays hidden until it is built.
4. **`src/analysis/fit_context.py:97`** reads the 1-5 `config.yml` (bstop, 12 keV). It must read the instrument and wavelength from the manifest for SAXSpoint data.
5. **`src/backlog.py`** `CRASH_GAP_WINDOW_S = 600`: a sample whose configurations come hours apart must not be treated as history after a restart.
6. **Absolute units after background**: Background (or Analysis) divides by d, or by ρ·t_eff, from the manifest.

## 5. Test plan on the real data

| # | Test | Pass |
|---|---|---|
| 1 | Reader on every file in `frames/` | All open; Cu λ 0.15418, Mo 0.07107 nm; beam centre (509.2, 56.1) Cu, (509.6, 54.6) Mo |
| 2 | Naming | 11 samples + Blank found from folders; Lab6 offered as a standard and Test skipped, neither reduced as samples |
| 3 | Calibration | LaB₆ 59 mm Cu: fitted L ≈ 70.6 mm (SAXSanalysis 70.65); q check < 0.5 % |
| 4 | FAU SAXS Cu, one panorama | Ours ÷ the SAXSanalysis `FAU_SAXS_…merge_1D.dat` export is flat (shape within 2 %) over 0.11–5 nm⁻¹ |
| 5 | FAU WAXS + Extreme WAXS Cu | Same comparison; overlap with SAXS at 7 nm⁻¹ within 10 % |
| 6 | Mo Extreme WAXS | With and without detector efficiency: the change follows 1/(1 − e^(−µd/cos2θ)) |
| 7 | Checks | Blank at 59 mm (T = 1.026) is flagged; FAU passes SAXS vs WAXS T (0.367 / 0.369) |
| 8 | Downstream | Average groups FAU_C1 only with FAU_C1; Background (Fixed 1.0) subtracts the Blank; Quality grades SAXS and WAXS with the right thresholds |
| 9 | Watch mode | Copy the files in, in the original time order; each sample's merged file is rewritten when Extreme WAXS arrives |

Write unit tests (`tests/test_saxspoint_*.py`) on small synthetic NeXus files and keep the real-data checks as a tool (`tools/saxspoint_check.py`) that reads the reference folder, because that folder is not in git.

## 6. Open points (need data or a decision)

- **×57 / ×55 attenuator and the I₀ units ("cts"):** settled (December 2026): I₀ is used as stored, not × the absorber factor; the scale is then absolute without a standard (SAXSanalysis §6.2.9, §8.1.2), confirmed on fumed SiO₂ within about 10 %. Water or glassy carbon remains an optional cross-check.
- **Missing calibrations:** AgBeh at 1598 mm and 478 mm, and LaB₆ with Mo at 59 mm. LaB₆ has no ring on one tile at 478 or 1598 mm (q ≤ 7 nm⁻¹ there).
- **Extreme WAXS T:** it differs from SAXS/WAXS (FAU 0.46 vs 0.37). The cause (sample position, illuminated spot) is unknown; ask Anton Paar.
- **Zeolite well-plate protocol file:** needed for sample names and sequence, if the folder names change.

## 7. Decisions made while building (December 2026, on the reference data)

| What | Decision | Evidence |
|---|---|---|
| Beamstop | Moves with the detector: one shadow (disc + arm to the top edge) on the same pixels in every tile; the arm direction is found automatically | FAU SAXS panorama: the shadow sits at rows 0-76, cols 492-531 in the centre tile, and is absent at that lab position in Pano21 |
| Direct beam | Masked (2 mm) in a tile whose beam falls on or within 2 mm of it (Pano21: 16 px beyond the bottom edge) | |
| Beam centre | Moments on the direct-beam image (taken at the centre position, identical in all tiles), carried to every tile by the translations | (55.2, 508.1) vs file (56.1, 509.2) |
| Solid angle | pyFAI MultiGeometry already multiplies by pixel area / L² | applying it again gave SAXS/WAXS = 10.7 = (1610/490)²; now 0.99 |
| Holder shadow | Automatic mask for isotropic samples above 2θ = 10°: smoothed pixels < 0.8 × the bright end of their ring (3σ noise test); data cut above the first 2θ where ≥ 75 % of the ring is shadow | Extreme WAXS tiles differ up to 60× at one 2θ; FAU Cu/Mo agree to ~1 at q 24-32 after the mask; cut at 2θ = 44° |
| Curve ends | Bins with < 5 % of the median pixel count (or < 10 pixels) dropped | |
| Overlaps | Default "finest wins" (the longest distance where it has data); the SAXSanalysis weighted average is an option | the configurations differ in resolution (Bragg peaks) and in the illuminated spot (Extreme WAXS T 0.46 vs 0.37) |
| Superseded files | Moved to `Reduction/superseded/` (not `_v1` next to them, which Average would read as a sample) | |
| Distances | Calibrations as offsets from the SAXSanalysis XMLs (+11.76 mm, +11.81 mm); 1598 mm and Mo use them with a note until AgBeh / Mo LaB₆ exist | ours (1598 mm) / SAXSanalysis WAXS export = 0.0931 vs (490/1610)² = 0.0927; FAU (111) at 4.475 nm⁻¹ in both |
| SAXSanalysis SAXS export | Not used as the reference: its shape differs from SAXSanalysis's own WAXS export by up to 2× and it misses the (111) peak | |

Still open from the real data: Mo exceeds Cu by up to 2× below q ≈ 20 nm⁻¹ after Blank subtraction (Mo stays its own file); the Blank is 55-65 % of the FAU signal at q = 10 nm⁻¹.
