# BL 1-5 reduction: correction audit against the literature (December 2026)

Scope: the SSRL BL 1-5 path of the Reduction app (`src/reduction/core.py`, `src/reduction/bl15/`), SAXS
(Pilatus 1M, about 2.86 m) and WAXS (Pilatus 100K, about 0.17 m, tilted 27°), checked step by step against
the correction sequence of Pauw et al. 2017 (J. Appl. Cryst. 50, 1800) and Pauw 2013 (J. Phys. Condens.
Matter 25, 383201), ISO 17867:2020 and the pyFAI 2025.1 source. Numbers are from `Demo_Data/` (Run1, 12 keV).

## Found and fixed

| # | Step | Finding | Effect | Fix |
|---|---|---|---|---|
| A1 | 5 SA | pyFAI's `correctSolidAngle` divides by the solid angle **relative to the PONI pixel** (cos³; `Geometry.solidAngleArray(absolute=False)`), not by pixel area / distance². SAXS and WAXS sit 17 × apart in distance. | WAXS read (2.864 / 0.1695)² ≈ 285 × too high against SAXS; no per-steradian scale, K from a standard on one detector could not be used on the other. PES support: SAXS end 0.13, WAXS start 41 (a jump of 300); now 1.3 × 10⁷ and 1.9 × 10⁷ sr⁻¹ (the rising amorphous halo). | `bl15.solid_angle_absolute` (on): the normalisation factor × pixel area / dist² of the .poni used; manifest `solid_angle_sr`, `intensity_units`. Shape-only results unchanged (Guinier Rg, Porod n, background scales and quality identical in the regression test; I0 and K scale by Ω⁻¹). |
| A2 | 3 | No check of the Pilatus count-rate range. | A leaking direct beam or a strong Bragg spot above ~10⁶ counts/s/pixel reads low without notice: the dead time after each hit matters above about 10⁶ photons/s/pixel (Trueb 2012). | `bl15.count_rate_limit` (1 × 10⁶): the frame is flagged, logged once per detector; `max_count_rate` in the manifest. Demo maximum: 1.7 × 10⁴ counts/s (LaB₆ WAXS spot). |
| A3 | 2 | A `.edf` mask is 0 / 1 integers; `~mask` on it (count-rate check, new code) indexed with −1 / −2. | WAXS frames failed in the new check (found by the audit run). | The mask is cast to bool once, in `_pixel_inputs`. |

## Checked and correct

| Step | Literature | Implementation | Check |
|---|---|---|---|
| 1 metadata | one monitor reading per exposure | CSV row = frame index; column map | T over 90 frames of one sample: ± 0.3 % |
| 2 mask | gaps, bad pixels, beamstop masked before anything else (Pauw 2017 MK) | pixels < 0 every frame, mask file, optional hot pixels | 34 089 masked pixels on the 1M (3.3 %: module gaps and the beamstop of the mask file) |
| 3 frames | reject exposures without beam before normalising | i0/s below 50 % of the scan's 90th percentile | Demo: 6 frames without beam left out, T of PES 0.966 ± 0.004 after (was ± 0.11) |
| 4 geometry | calibrate on a standard, check rings | .poni per detector, energy check, q check | AgBeh SAXS within 0.08 %, LaB₆ WAXS within 0.12 % |
| 5 dark (diodes) | subtract the dark reading of each monitor (Pauw 2013 §3) | dark per second × count time from the dark scan | dark = 9 % of i0 at BL 1-5; T of the empty beam itself 0.999 |
| 5 transmission | T = transmitted / incident, each against the empty beam | (bstop/i0)_sample ÷ (bstop/i0)_empty, both dark corrected | GC 0.80, PES 0.955-0.970, LaB₆ 0.58 |
| 5 normalisation | I = counts / (I₀ T t ΔΩ ε A P) | one factor bstop_corr (∝ I₀ T t) per frame into pyFAI | ratio of sums per bin (pyFAI `integrate1d_ng`), statistically weighted |
| 5 solid angle shape | cos³ of the incidence on a flat detector, tilt included | pyFAI `diffSolidAngle` (order 3), now absolute (A1) | 0.873-1.0 on the tilted WAXS detector |
| 5 polarisation | P = ½[1 + cos²2θ − p cos 2χ sin²2θ], p ≈ 0.95 horizontal at a bending magnet | pyFAI `polarization(factor=p)` | pyFAI equals the formula to 3 × 10⁻⁸; WAXS (horizontal, in the plane of polarisation) P = 0.60-0.96: the largest WAXS correction |
| 5 detector efficiency | η = 1 − exp(−µd / cos α) relative to normal incidence | Si 450 µm, µ from xraydb at the .poni energy | µd = 2.1 at 12 keV (η = 0.88 normal); WAXS ≤ +1.3 % |
| 5 self-absorption | flat plate: (e^(−x/cos2θ) − e^(−x)) / (x (1 − 1/cos2θ)) / e^(−x), x = −ln T (Pauw 2013, self-absorption) | `saxspoint.correct.self_absorption_flat` (derived again, same expression); capillary option; only with a true T | +10 % at 2θ = 37°, T = 0.45, as computed by hand |
| 5 air path | exp(−µ_air d (1/cos α − 1)) for a detector in air | optional per detector | 0.1 % for 200 mm at 12 keV |
| 6 errors | Poisson on the raw counts, propagated through every factor | pyFAI poisson, σ² = max(1, counts); pixel path the same | |
| 6 bins | no bins from a few pixels (curve ends) | 0.05 × the median pixels per bin, same for every frame | the three beamstop-edge bins (I up to 2 × 10⁴ from a few pixels) gone |
| 7 combining | weighted mean, outliers by robust statistics | MAD on level and shape; σ = √Σσ² / n, or max with the spread | |
| 8 background | subtract after transmission normalisation, at scale 1 (Pauw 2017 BG) | both per transmitted beam; T_s = T / T_background | |
| 8 absolute | per areal mass −ln T / (µ/ρ) or per thickness, × K from a primary standard | `saxspoint.absolute.scale_for`; K typed | per-steradian scale now makes K one number for both detectors (A1) |

## Checked, not corrected (below the accuracy that matters, or not reduction)

- **Parallax** in the 450 µm sensor: at 12 keV the absorption length is 215 µm; on the WAXS detector
  (incidence ≤ 17°) the mean depth shifts a ring by ≤ 0.3 pixel, Δq/q ≤ 0.04 %, and the LaB₆ calibration on the
  same detector absorbs most of it. pyFAI's parallax model is not used.
- **Pilatus dead time and flat field**: done in the detector (rate correction, trimming); no dark current.
- **Lorentz factor**: not part of reducing ring-averaged intensities (it belongs to crystallographic structure factors).
- **Fluorescence** (Cu, Ni, Zn ... at 12 keV): a flat background the detector threshold reduces; subtract a
  constant in Analysis.
- **Forward scattering into the beamstop diode**: a strongly scattering sample can read T a little high; the
  empty-beam reference and the frame checks do not see it. Use thin samples or a smaller diode aperture.
- **Displaced solvent** in background subtraction (1 − φ): negligible for dilute samples, not applied.

## References

- Pauw, Smith, Snow, Terrill, Thünemann (2017), The modular small-angle X-ray scattering data correction
  sequence, J. Appl. Cryst. 50, 1800-1811, https://doi.org/10.1107/S1600576717015096
- Pauw (2013), Everything SAXS, J. Phys. Condens. Matter 25, 383201, https://doi.org/10.1088/0953-8984/25/38/383201
- Trueb et al. (2012), Improved count rate corrections for highest data quality with PILATUS detectors,
  J. Synchrotron Rad. 19, 347-351, https://doi.org/10.1107/S0909049512003950
- Ashiotis et al. (2015), The fast azimuthal integration Python library: pyFAI, J. Appl. Cryst. 48, 510-519,
  https://doi.org/10.1107/S1600576715004306
- ISO 17867:2020, Particle size analysis: small-angle X-ray scattering (SAXS)

Tests: `tests/test_bl15_steps.py`, the BL 1-5 tests in `tests/test_demo_pipeline_regression.py` (golden
reference regenerated for A1: only the intensity scale changed).
