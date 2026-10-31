# Mockups

Layout-only previews built from the real app templates. Nothing runs or saves.
Each version has its own builder; rebuild with `python docs/mockups/build_<app>_mockup_vN.py`.
A new version copies the latest builder to `_vN+1` and changes that copy only.

## Analyser (5107)

| Version | What changed |
|---|---|
| v4 (final) | Earlier versions v1 to v3 removed (October 2026). Summary: goal in the left column; tabs Setup · Fitting · Report · Knowledge · Guide; Setup steps 1 to 4 (folders, target and limits, fitting and next-recipe methods, knowledge for the campaign); Knowledge tab adds and lists cards. Audit fixes: score tolerance defined (diameter tolerance / 2, as the optimiser works in radius), ML regressor range stated as radius, AI Co-pilot and Pilot can be raced in Compare methods, tokens only for colours. AI Advisor suggestions apply automatically when inside the safety limits (else the AI is asked again, then the suggestion is dropped), or "ask me first"; measuring never stops for a review. Step 4 "Starting recipes": From knowledge 3 · Spread out 7 · Your own 0 (typed recipes), total 10 = `n_init` in `src/optimizer/campaign.py` (knowledge and own recipes are its seeds, Sobol fills the rest); warns below 5, above 20, or when fewer than half are spread out. Step 2 shows the search range read-only from `reactor/config.yml` (T 180 to 300 °C, F_tot 40 to 120 µL/min, fractions 0 to 0.3, sum ≤ 0.9); example flows corrected to lie inside it. Audit: `ANALYSER_MOCKUP_AUDIT.md` |

## Guinier (5109)

| Version | What changed |
|---|---|
| v1 | Guinier as the platform's agent. Left column: **Mode** (Read: looks at everything, changes nothing · Read-write: data-side changes you approve, no hardware · Operate: campaign and instruments in Simulation, every start approved with a one-time token, stopping always allowed) and five scripted **Demo** scenarios: what happened overnight, set up the data pipeline, run a closed-loop campaign, a step stalls mid-run, new to SAXS (guided step by step through the platform). Tabs: Chat (conversation with tool chips and approval cards, platform status, what this mode allows, Stop everything) · Action log · Permissions (each app's actions by level, and the rules). Scripted: no AI and no app is called. |

## Platform front door (brainstorm)

| Version | What changed |
|---|---|
| v3 | **The hub as a calm control room; each app keeps its own browser tab, as today** (v2 nested the apps in the page, which was too busy). After Start the hub shows only: the **live pipeline strip** (seven stage cards with counts, a status dot and Open ↗ for that stage's app; clicking a card shows its latest items below, Subtracted shows this run's 13 profiles); **Needs you** (held fits, drafts, a stalled step with Restart); the **campaign** (runs, best, status, convergence plot, Open Autonomous Analyser ↗); the **latest recipes** (each recipe's story opens in its own tab: curves, each app's step, checks, provenance); the **apps** as chips that open their tabs; **Guinier** on the right, closable. Today's app names kept; user levels dropped. Front door and setup check as in v1. **The room follows the path**: the autonomous paths (Autonomous, Rehearse) show the campaign as above; Standard and Learn show only data processing (strip Frames on disk → Reduced → Averaged → Subtracted → Graded → Analysed, **Your samples** with Rg, model, D, PDI and each sample's story in its own tab, Needs you for NeedsReview and unanalysed samples, only that path's apps, data-processing questions for Guinier; no reactor, campaign or Stop everything). **Going home**: ← Home (top of the room) or the SWAXS logo returns to the front door without stopping anything; the front door then lists each running path with Return to it / Stop, and the path pill in the top bar also returns to it. Starting a second path says which path keeps running and which apps are shared (not started twice). |
| v2 | **The real app pages open in the middle** (each rendered from its own template, as the app serves it; no backend in the mockup, so lists are empty). Embedded, an app hides its own top bar; a header line says it is the real page, its port, and that it keeps running if the window closes. Subtraction has two sub-tabs (Background subtraction · Quality grading). **The pipeline strip is clickable**: Subtracted opens this run's 13 profiles (overlay plot and table, with grade, background scale, D and PDI); the other stages open their app. **This run** in the left column lists the newest recipes. **One recipe's story** (e.g. Run4_r013): averaged sample with background, subtracted with the fit and residuals, what each app did and when (each links to the app), accuracy checks (qRg, residuals, shape, transmission, same capillary), provenance (calibration, mask, normalisation, fitter, design loop, knowledge base, software version) and its place in the campaign. Guinier: "Overlay r010 to r013" draws the plot in the dock. Curves are made with the simulator's own sphere model. |
| v1 | The whole platform made friendlier; the hub stays underneath as the supervisor. **Front door** "What do you want to do?": Process data I have · Run an autonomous campaign · Rehearse in Simulation · Learn SAXS with my data, each starting only the apps it needs; presets; recent projects; a desktop launcher (idea). **One setup check** before anything starts (project, config.yml, .poni, mask, conditions folder, reactor mode, knowledge base, AI login), each with its fix; red items block Start. **User level**: Student hides advanced settings, Scientist, Beamline staff. **One window**: pipeline steps in the left column with live dots and simpler names (Average, Subtraction incl. the Quality Gate, Analysis, Design loop, Synthesis, Watch); each app opens in the same page. **Live pipeline strip** frames → reduced → averaged → subtracted → graded → fitted → next recipe, a stalled stage turns red. **Guinier docked** on the right, aware of the open step, explains the stall and offers the fix. **One inbox** for alerts, held results and drafts. **Stop everything** always visible. |

## Others

| File | What |
|---|---|
| `synthesis_flow_mockup.html` (`build_flow_mockup.py`, `_fake_reactor_backend.js`) | Synthesis app flow |
| `hub_layout_mockup.html` (`build_hub_mockup.py`) | Hub layout, on hold |
