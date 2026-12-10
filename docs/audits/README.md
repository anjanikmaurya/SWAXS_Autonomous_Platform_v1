# Audits

One register, one operator checklist, and the completed audit write-ups. Open
items from every audit are carried into [`OPEN_DEFECTS.md`](OPEN_DEFECTS.md), so
that is the only file to read when deciding what to fix next. Older
point-in-time reports were consolidated into it and remain in git history
(`git log --diff-filter=D -- docs/audits/`).

## Living documents

| File | What it is | Read it when |
|---|---|---|
| [`OPEN_DEFECTS.md`](OPEN_DEFECTS.md) | **The single register of known open defects**, grouped by owner, each with a severity and status. Also keeps three rationale blocks recorded nowhere else: the temperature-interlock trade-off, why mock mode has no time compression, and the frames-vs-batch averaging deadlock. | Deciding what to fix next, or checking whether a symptom is already known. |
| [`PRE_BEAMTIME_READINESS.md`](PRE_BEAMTIME_READINESS.md) | Operator go/no-go checklist: what to verify before arming an autonomous run, and the data-path checks where a run silently goes nowhere. | Before every beamtime, and before pressing **Run autonomously**. |

## Completed audits

Kept as written; each starts with a status block. Do not update the body, file
new findings in the register instead.

| File | Scope | When | Result |
|---|---|---|---|
| [`ANALYZER_QUICK_AUDIT_2026_10.md`](ANALYZER_QUICK_AUDIT_2026_10.md) | analyzer after the Phase 1 to 4 rebuild, AI levels and knowledge bases (AN1 to AN14; AN15 was added to the register only, 2026-10-28) | 2026-10-25 | AN1 to AN9 and AN15 fixed (AN2 = O7); **AN10 to AN14 open** (all LOW) |
| [`SYNTHESIS_DEEP_AUDIT_2026_11.md`](SYNTHESIS_DEEP_AUDIT_2026_11.md) | reactor app, page, `src/reactor/`, `src/beamline/` incl. SAXSpoint and transfer (RC1 to RC6, RA1 to RA10, RU1 to RU12, RX1 to RX7) | 2026-11-25 | all 35 fixed (RX7, RU12: small remainder) |
| [`BL15_REDUCTION_AUDIT_2026_12.md`](BL15_REDUCTION_AUDIT_2026_12.md) | SSRL BL 1-5 reduction corrections (SAXS and WAXS) against Pauw 2013 / 2017, ISO 17867, pyFAI (A1 to A3) | 2026-12-10 | all 3 fixed |
| [`PLATFORM_QUICK_AUDIT_2026_10.md`](PLATFORM_QUICK_AUDIT_2026_10.md) | every app and the shared platform code (Q1 to Q37) | 2026-10-14 | all 37 fixed the same day; one residual |
| [`REACTOR_AUDIT.md`](REACTOR_AUDIT.md) | reactor app, `src/reactor/`, `src/beamline/` (R1 to R28) | Sept 2026 | 25 of 27 fixed, R4 accepted, **R12 open** |
| [`AUTO_WATCH_AUDIT.md`](AUTO_WATCH_AUDIT.md) | watchdog app, `src/watchdog/` (W1 to W25) | 2026-09-11 | 14 fixed, **11 open** |
| [`ASSISTANT_AUDIT.md`](ASSISTANT_AUDIT.md) | assistant app, `src/ai/` (A1 to A10) | Sept 2026, two passes | 6 fixed, A4 accepted, A10 by design, **A9 open** |
| [`AUTOFIT_AUDIT.md`](AUTOFIT_AUDIT.md) | analyzer app and its `src/` deps (A1 to A9) | Oct 2026 | all 9 fixed; **L1, L2 open** (LOW) |
| [`BEAMLINE_SAFETY_AUDIT.md`](BEAMLINE_SAFETY_AUDIT.md) | every SPEC/bServer command the platform issues | 2026 (date not recorded) | 1 gap found and fixed, nothing open |

## Audits kept only in the register

These have no write-up file; their findings, status and fixes are sections of
[`OPEN_DEFECTS.md`](OPEN_DEFECTS.md).

| Section of the register | Scope | When | Result (as the register states it) |
|---|---|---|---|
| Reactor and Analyser quick audit (RQ1 to RQ4, AQ1 to AQ5) | reactor temperature handling and API; analyser units, resume, Continue, Start checks | 2026-11-13 | all 9 fixed |
| Fixed, history (items 1 to 13) | whole hub and apps: redundancy, brokenness, logic errors | by 2026-08-27 (first in git then) | all fixed; kept for three rationale blocks |
| Reactor and beamline, 8 residual risks (July R1 to R8; not the September R numbers) | reactor safety | 2026-07-28, re-checked Oct 2026 | all 8 closed (R2 mostly fixed) |
| `N` (July code audit), `O` (platform audit), `C`/`U` (subtraction audit), `D` (June pipeline audit), Ops/UI/docs | pipeline apps, manifest, optimizer, subtraction UI | June to July 2026 | open per the register's status line (2026-10-14): N5, N6 (mostly fixed), N8 to N16, O3, O4, O9, O10, O15, O18, C4, C5, U3, U5, U6, D1, D4, plus the unnumbered Ops/UI rows |

Numbering in `OPEN_DEFECTS.md` is historical: gaps mean fixed, and an old
reference to `N7`, `O4`, `C5` or `D3` still resolves there. The assistant and
analyzer audits both use `A` numbers; the register names the audit with each one.
