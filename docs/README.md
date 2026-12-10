# Docs index

Every doc under `docs/` and each app's `knowledge.md`, one line each. Install and
first run: [../QUICKSTART.md](../QUICKSTART.md). What the platform is:
[../README.md](../README.md). Developer guide: [../CLAUDE.md](../CLAUDE.md).

## Start here

- [CHANGELOG.md](CHANGELOG.md): notable changes, newest first; read this to catch up.
- [ARCHITECTURE.md](ARCHITECTURE.md): the system as built (hub, event bus and every event type, manifest, `src/` map).
- [INTEGRATING_YOUR_OWN_CODE.md](INTEGRATING_YOUR_OWN_CODE.md): plug your own program (e.g. your own ML) into the pipeline through folders and condition files.
- [SIMULATED_2D_DATA.md](SIMULATED_2D_DATA.md): rehearse the whole closed loop on a laptop with synthetic `.raw` frames.
- [../hub/knowledge.md](../hub/knowledge.md): the hub (port 5100), project folder, Operator, app cards.

## Operating the rig

- [AUTONOMOUS_RUN_STEPS.md](AUTONOMOUS_RUN_STEPS.md): operator runbook for a closed-loop run.
- [audits/PRE_BEAMTIME_READINESS.md](audits/PRE_BEAMTIME_READINESS.md): go / no-go checklist before a run.
- [REACTOR_SETUP.md](REACTOR_SETUP.md): reactor app software setup and first run (Instruments tab, config).
- [REACTOR_HARDWARE_SETUP.md](REACTOR_HARDWARE_SETUP.md): the physical rig (pumps, flow sensors, heater, flow cell, beamline parts).
- [REACTOR_MAP.md](REACTOR_MAP.md): reactor code map and troubleshooting.
- [PUMP_FLOW_CALIBRATION.md](PUMP_FLOW_CALIBRATION.md): per-pump flow calibration of the Mitos sensors.
- [SAXSPOINT_COMMANDS.md](SAXSPOINT_COMMANDS.md): every SAXSdrive command sent to the SAXSpoint 700 and how its files reach the project.
- [design/SAXSPOINT_REDUCTION_SPEC.md](design/SAXSPOINT_REDUCTION_SPEC.md): what to build for SAXSpoint 700 reduction (from mockup v23): modules, order, file contract, changes in other apps, real-data test plan.
- [../tools/BEAMLINE_TESTING.md](../tools/BEAMLINE_TESTING.md): bench-test the SPEC beamline link before a run.
- [NOTIFICATIONS.md](NOTIFICATIONS.md): Slack alerts from Autonomous Watch.
- [../manuals/README.md](../manuals/README.md): vendor manuals, one folder per instrument (not yet in git).
- [../reactor/knowledge.md](../reactor/knowledge.md): Autonomous Synthesis (5108).
- [../watchdog/knowledge.md](../watchdog/knowledge.md): Autonomous Watch (5110).

## Pipeline science

- [ERROR_PROPAGATION.md](ERROR_PROPAGATION.md): how σ(q) is estimated and propagated, checked against the literature.
- [PARAMETER_SPACE_AND_CONVERGENCE.md](PARAMETER_SPACE_AND_CONVERGENCE.md): the optimiser's recipe space, prediction and convergence.
- [benchmarks/FITTER_BENCHMARK_2026-10.md](benchmarks/FITTER_BENCHMARK_2026-10.md): structure-fitter benchmark on shapes with known truth.
- [figures/](figures/): campaign figures (PNG) and their `campaign.json`.
- [../calibration/knowledge.md](../calibration/knowledge.md): Geometry Calibration (5101).
- [../reduction/knowledge.md](../reduction/knowledge.md): Reduction & Correction (5102), normalization derivation.
- [../average/knowledge.md](../average/knowledge.md): Visualisation & Average (5103).
- [../background/knowledge.md](../background/knowledge.md): Background Subtraction (5104).
- [../quality/knowledge.md](../quality/knowledge.md): Quality Gate (5105).
- [../analysis/knowledge.md](../analysis/knowledge.md): Data Analysis (5106).
- [../analyzer/knowledge.md](../analyzer/knowledge.md): Autonomous Analyser (5107).
- [../assistant/knowledge.md](../assistant/knowledge.md): Guinier, the AI assistant (5109).

## Design and plans

- [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md): shared UI tokens (one colour source, no grey text) and per-app conformance.
- [AUTOFIT_REDESIGN.md](AUTOFIT_REDESIGN.md): the Autonomous Analyser redesign (built, a few optional arms not started).
- [ASSISTANT_FUNCTIONAL_SPEC.md](ASSISTANT_FUNCTIONAL_SPEC.md): Guinier functional spec (built, a few items open).
- [CONTINUOUS_RUN_HARDENING_PLAN.md](CONTINUOUS_RUN_HARDENING_PLAN.md): defects that threaten a multi-day run, with Done / Open status.
- [design/SYNTHESIS_PLATFORM_PLAN.md](design/SYNTHESIS_PLATFORM_PLAN.md): modular Synthesis app plan (phase 0 built).
- [design/DESIGN_HARNESS_PLAN.md](design/DESIGN_HARNESS_PLAN.md): AI next-recipe agent harness (built, not yet measured with the real AI).
- [design/LLM_FITTER_PLAN.md](design/LLM_FITTER_PLAN.md): LLM-assisted structure fitting (phases 1 to 4 built).
- [design/AUTOPILOT_PIPELINE_DESIGN.md](design/AUTOPILOT_PIPELINE_DESIGN.md): autopilot orchestrator (never built).

## Audits

- [audits/README.md](audits/README.md): index of all audits.
- [audits/OPEN_DEFECTS.md](audits/OPEN_DEFECTS.md): the single register of open defects.
- [audits/SYNTHESIS_DEEP_AUDIT_2026_11.md](audits/SYNTHESIS_DEEP_AUDIT_2026_11.md): reactor after the instrument choice (RC, RA, RU, RX; all 35 fixed).
- [audits/BL15_REDUCTION_AUDIT_2026_12.md](audits/BL15_REDUCTION_AUDIT_2026_12.md): BL 1-5 corrections against the literature (per-steradian solid angle, count rate; all 3 fixed).
- [audits/REACTOR_AUDIT.md](audits/REACTOR_AUDIT.md): reactor deep audit, September 2026 (R1 to R28).
- [audits/BEAMLINE_SAFETY_AUDIT.md](audits/BEAMLINE_SAFETY_AUDIT.md): every SPEC command the platform issues.
- [audits/ANALYZER_QUICK_AUDIT_2026_10.md](audits/ANALYZER_QUICK_AUDIT_2026_10.md): Analyser quick audit (AN1 to AN14).
- [audits/AUTOFIT_AUDIT.md](audits/AUTOFIT_AUDIT.md): Analyser stability and correctness audit (A1 to A9).
- [audits/PLATFORM_QUICK_AUDIT_2026_10.md](audits/PLATFORM_QUICK_AUDIT_2026_10.md): platform quick audit (Q1 to Q37).
- [audits/ASSISTANT_AUDIT.md](audits/ASSISTANT_AUDIT.md): Guinier audit (A1 to A10).
- [audits/AUTO_WATCH_AUDIT.md](audits/AUTO_WATCH_AUDIT.md): Autonomous Watch audit (W1 to W25).

## Mockups

- [mockups/README.md](mockups/README.md): layout-only HTML previews (instrument, platform, Guinier, Analyser, hub) and their builders.
- [mockups/ANALYSER_MOCKUP_AUDIT.md](mockups/ANALYSER_MOCKUP_AUDIT.md): audit of the Analyser mockup v4.

## Archive

- [archive/README.md](archive/README.md): history only, nothing here describes the platform today.
- [archive/mockups/](archive/mockups/): superseded mockups (platform v1 to v5, instrument v1 to v6).
- [archive/AUTOFIT_METHODS_REFACTOR.md](archive/AUTOFIT_METHODS_REFACTOR.md): the Analyser methods refactor plan, replaced by AUTOFIT_REDESIGN.
