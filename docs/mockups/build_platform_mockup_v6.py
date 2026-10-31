#!/usr/bin/env python3
"""
docs/mockups/build_platform_mockup_v6.py: a friendlier front door for the whole
platform (brainstorm, October 2026). v6 = v5, but in Standard and Learn the work
is done IN EACH APP: the hub shows "Your steps", one row per app in order, what
you do there, its status, and Open <app>; the next step is highlighted. No
pipeline dashboard for hands-on work. v5 = v4 plus BUILD MY OWN: tick the steps
you want; the hub keeps the chain valid (a missing step is fine when its output
is already on disk, never in a closed loop), shows each step's settings in one
line with Settings opening that app, then the usual setup check; save it as a
preset. v4 = v3 plus OUTSIDE PROGRAMS: your own
program or agent takes over a step (here the Design loop) through the same
folders and checks; the hub registers it, tests it, watches its heartbeat,
holds what fails the checks and can switch the step back. v3: the hub is a calm CONTROL ROOM and each
app keeps its own browser tab, as today (v2 opened the apps inside the page,
which was too busy). The control room shows only: the live pipeline strip (each
stage opens its app in its own tab), what needs you, the campaign, the latest
recipes (each recipe's story opens in its own tab), the apps, and Guinier.
Kept from v2: the REAL app pages open in the middle
(rendered from their templates, no backend, so their lists are empty); the
pipeline strip opens this run's data; every recipe has one view of its story
across the apps, with its checks and provenance. Clickable and scripted: nothing starts,
nothing is called, nothing saves.

Ideas shown, in the order a user meets them:

  1. Front door: "What do you want to do?" with four ways in: Standard (process
     data I have) · Autonomous (run a campaign) · Rehearse (Simulation) · Learn
     (guided). Each starts only the apps it needs. Saved presets below.
  2. One setup check: project, config.yml, .poni, mask, conditions folder, AI
     login, Simulation or real, each with its fix, before anything starts.
  3. One window: the pipeline steps in the left column, each app opens inside
     the same page (no tabs, no ports).
  4. Live pipeline strip on every page: frames → reduced → averaged →
     subtracted → graded → fitted → next recipe, with counts; a stalled stage
     turns red.
  5. Guinier docked on the right, aware of the open app; also the place where a
     stall is explained and a fix proposed.
  6. One inbox: alerts, held fits, drafts, approvals.
  7. User level: Student · Scientist · Beamline staff shows fewer or more settings.
  8. Simpler names (Analysis, Design loop; Quality becomes part of Subtraction).
  9. A desktop launcher instead of the terminal.

The hub stays underneath as the supervisor (start, stop, ports, liveness); this
is only its face. Uses the real hub page's styles, partials and the shared
stylesheet.

    python docs/mockups/build_platform_mockup_v6.py  →  docs/mockups/platform_mockup_v6.html
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys as _sys
_sys.path.insert(0, str(ROOT))
TPL = ROOT / "hub" / "templates"
OUT = Path(__file__).with_name("platform_mockup_v6.html")


def _ico(i: str) -> str:
    return f'<svg class="ico" aria-hidden="true"><use href="#{i}"/></svg>'


def _esc(s) -> str:
    return html.escape(str(s or ""))


def _inline(text: str) -> str:
    for name in ("_theme_boot.html", "_icon_sprite.svg", "_icon_helpers.html"):
        p = TPL / name
        text = text.replace('{%% include "%s" %%}' % name, p.read_text() if p.exists() else "")
    css = (ROOT / "assets" / "icons" / "swaxs-tokens.css").read_text()
    text = text.replace('<link rel="stylesheet" href="/static/swaxs-tokens.css">', f"<style>{css}</style>")
    return text.replace('<link rel="icon" href="/app-icon">', "")


# the four ways in: id, title, icon, one line, apps it starts
PATHS = [
    ("standard", "Process data I already have", "swaxs-ui-mode-standard",
     "Calibrate, reduce, average, subtract and analyse, step by step.",
     ["calibration", "reduction", "average", "subtraction", "analysis"]),
    ("autonomous", "Run an autonomous campaign", "swaxs-ui-mode-autonomous",
     "The closed loop: the reactor makes a recipe, the pipeline measures it, the design loop picks the next.",
     ["reduction", "average", "subtraction", "designloop", "synthesis", "watch"]),
    ("rehearse", "Rehearse in Simulation", "swaxs-ui-flask",
     "The same loop with simulated frames: no beam, no reagent. Try a setup before the beamtime.",
     ["reduction", "average", "subtraction", "designloop", "synthesis", "watch"]),
    ("learn", "Learn SAXS with my data", "swaxs-ui-info",
     "Guinier walks you through every step on your own files and checks each one.",
     ["calibration", "reduction", "average", "subtraction", "analysis"]),
]
# pipeline steps in the left column: id, new name, old name, icon
STEPS = [
    ("calibration", "Calibration", "", "swaxs-calibration"),
    ("reduction", "Reduction", "", "swaxs-reduction"),
    ("average", "Average", "Visualisation & Average", "swaxs-visualisation"),
    ("subtraction", "Subtraction", "Background Subtraction + Quality Gate", "swaxs-subtraction"),
    ("analysis", "Analysis", "Data Analysis", "swaxs-analysis"),
    ("designloop", "Design loop", "Autonomous Analyser", "swaxs-autofit"),
    ("synthesis", "Synthesis", "Autonomous Synthesis", "swaxs-synthesis"),
    ("watch", "Watch", "Autonomous Watch", "swaxs-watch"),
]
STAGES = [("frames", "Frames"), ("reduced", "Reduced"), ("averaged", "Averaged"), ("subtracted", "Subtracted"),
          ("graded", "Graded"), ("fitted", "Fitted"), ("next", "Next recipe")]
PRESETS = [("Pd nanoparticles, 8 nm", "autonomous", "Pd_Oct30 · GP + EI · knowledge base Pd nanoparticles"),
           ("AgBe calibration", "standard", "detector distance and beam centre"),
           ("Au seeds, Simulation", "rehearse", "budget 15 · AI Co-pilot")]
# per app: a few settings (basic | advanced), Guinier suggestions (question, answer)
PANES = {
    "calibration": ([("Standard", "Silver behenate (AgBe)", 0), ("Energy", "12 keV", 0), ("Ring picking", "automatic, 3 rings", 1), ("Detector tilt refinement", "on", 1)],
                    [("What is a .poni file?", "It stores the detector geometry: distance, beam centre, tilt and energy. Reduction needs it to turn pixels into q."),
                     ("Is my distance plausible?", "3.02 m with beam centre (512, 488) matches this beamline's SAXS setup.")]),
    "reduction": ([("Watch for new frames", "on, every 10 s", 0), ("Normalisation", "bstop (transmission-corrected)", 0), ("Mask", "RT_SAXS_mask_03.edf", 0), ("Radial points", "1000", 1), ("Error model", "Poisson", 1), ("Polarisation factor", "none", 1)],
                  [("What does bstop normalisation do?", "It divides each frame by the beam that went through the sample, so curves from different exposures and transmissions can be compared."),
                   ("Why are some frames skipped?", "Frames whose corrected i0 or bstop is zero or negative are skipped: no beam reached the detector.")]),
    "average": ([("Frames per average", "10 (the reactor's frames per shot)", 0), ("Keywords", "all samples", 0), ("I0 filter", "off", 1), ("Truncate q-range", "off", 1)],
                [("Why 10 frames?", "It matches the reactor's frames per shot, so each recipe gives one averaged profile."),
                 ("What does the I0 filter remove?", "Frames whose incident flux drops below a percentage of the median, for example during a beam dump.")]),
    "subtraction": ([("Sample / background keywords", "sample / bkg", 0), ("Scale", "automatic (high-q match)", 0), ("Quality grading", "automatic: Good / NeedsReview", 0), ("Rebin and truncate", "off", 1)],
                    [("Is my background scale reasonable?", "1.02 for transmission-normalised data is normal; above 1.3 usually means the background was measured differently."),
                     ("Why did r013 go to NeedsReview?", "Its transmission dropped 12 % mid-shot, which usually means a bubble. The repeat measurement was fine.")]),
    "analysis": ([("Workup", "Guinier · Porod · Kratky · p(r)", 0), ("Model fit", "sphere (Schulz)", 0), ("Structure factor", "none", 1), ("Fit range", "q 0.08 to 2.5 nm⁻¹", 1)],
                 [("Is the Guinier range valid?", "qRg max 1.21 for Run3_r017: inside the 1.3 limit, R² 0.998. Rg = 3.07 nm."),
                  ("Which model fits best?", "Sphere wins on BIC; core-shell is 14 BIC units worse, so the data do not support a shell.")]),
    "designloop": ([("Goal", "Hit a size: 8 ± 0.6 nm, PDI ≤ 0.10", 0), ("Design loop", "GP + EI", 0), ("Knowledge base", "Pd nanoparticles", 0), ("Fitting", "Catalogue + BIC", 1), ("Cold start", "3 from knowledge, 7 spread", 1)],
                   [("Why did it pick this recipe?", "GP + EI expects the biggest improvement there: predicted D 8.1 ± 0.4 nm at T 240 °C, F_tot 78 µL/min."),
                    ("How close are we?", "Best so far D 8.3 nm, PDI 0.09 at run 12, one run from the target band.")]),
    "synthesis": ([("Mode", "Simulation", 0), ("Synthesis / flush", "10 min / 5 min", 0), ("Safety limits", "T ≤ 320 °C, F_tot ≤ 150 µL/min", 0), ("Pump windows", "per pump, from the calibration", 1), ("SPEC macro", "default collect", 1)],
                  [("Is it safe to start?", "All checks pass: pumps primed, temperature reached, shutter closed, Simulation mode."),
                   ("Why is the reactor idle?", "It finished r012 and flushed; it is waiting for the design loop's next recipe.")]),
    "watch": ([("Notifications", "Slack, errors and stalls", 0), ("Stall alarm after", "6 min without a new profile", 0), ("Quiet hours", "off", 1)],
              [("Is everything alive?", "All 8 apps answer; the last profile came 40 s ago."),
               ("What happened overnight?", "Run3 converged at 04:52 after 17 runs; no alarms.")]),
}


# ══ v2: real app pages, data views, one recipe's story ══════════════════════

import importlib.util
import os
import sys

import numpy as np

#: step -> the app whose REAL page opens in the middle (rendered from its template)
APP_OF = {"calibration": "calibration", "reduction": "reduction", "average": "average",
          "subtraction": "background", "analysis": "analysis", "designloop": "analyzer",
          "synthesis": "reactor", "watch": "watchdog"}
PORT_OF = {"calibration": 5101, "reduction": 5102, "average": 5103, "background": 5104, "quality": 5105,
           "analysis": 5106, "analyzer": 5107, "reactor": 5108, "watchdog": 5110}

#: inside each embedded page: no backend in a mockup, so calls answer "{}" and the
#: live stream stays quiet (the page shows its controls and empty states)
STUB = ("<script>window.fetch=function(){return Promise.resolve(new Response('{}',{status:200,"
        "headers:{'Content-Type':'application/json'}}))};window.EventSource=function(){this.close=function(){}};"
        "window.alert=function(){};window.confirm=function(){return false};</script>"
        # embedded in the one window, an app shows no top bar of its own (the
        # front page has the project, operator and theme); planned as ?embed=1
        "<style>.topbar,header.topbar{display:none!important}</style>")


def _real_pages() -> dict:
    """Each app's real page, as the app serves it (Jinja rendered by Flask)."""
    os.environ.update(SWAXS_NO_WATCH="1", SWAXS_NO_BUS="1", SWAXS_SLACK_WEBHOOK_URL="",
                      SWAXS_NO_RESUME="1")
    proj = Path("/tmp/swaxs_mockup_project")
    proj.mkdir(parents=True, exist_ok=True)
    os.environ["SWAXS_PROJECT"] = str(proj)
    sys.path.insert(0, str(ROOT))
    css = (ROOT / "assets" / "icons" / "swaxs-tokens.css").read_text()
    out = {}
    for app in sorted(set(APP_OF.values()) | {"quality"}):
        try:
            spec = importlib.util.spec_from_file_location(f"mock_{app}", ROOT / app / "app.py")
            m = importlib.util.module_from_spec(spec)
            sys.modules[f"mock_{app}"] = m
            spec.loader.exec_module(m)
            h = m.app.test_client().get("/").get_data(as_text=True)
        except Exception as exc:                                    # noqa: BLE001
            h = f"<p style='font:14px sans-serif;padding:20px'>Could not render {app}: {exc}</p>"
        h = h.replace('<link rel="stylesheet" href="/static/swaxs-tokens.css">', f"<style>{css}</style>")
        h = re.sub(r'<script src="(/static/vendor|https?:)[^"]+"></script>', "", h)
        h = re.sub(r'<link rel="stylesheet" href="/static/vendor[^"]+">', "", h)
        h = h.replace("<head>", "<head>" + STUB, 1)
        out[app] = h
    return out


# ── one run, made up but physically consistent (Pd, target D 8 nm) ──────────
Q = np.geomspace(0.06, 3.0, 160)


def _sphere(q, R, pdi):
    from src.simulator.pattern import iq_curve
    return iq_curve(q, R, pdi, scale=1000.0)


def _bkg(q):
    from src.simulator.pattern import background_curve
    return background_curve(q, solvent_bkg=1.6, capillary=4.0)


#        rid,  T,   F,  xODE, xTOP, xoley, D,    PDI,  grade,         scale, by
RUN = [("r001", 236, 70, .12, .10, .05, 7.10, .12, "Good", 1.01, "cold start (knowledge)"),
       ("r002", 288, 52, .20, .05, .08, 10.3, .09, "Good", 1.02, "cold start (spread)"),
       ("r003", 205, 96, .08, .22, .01, 5.40, .15, "Good", 0.99, "cold start (spread)"),
       ("r004", 261, 61, .25, .12, .11, 9.20, .11, "Good", 1.03, "cold start (spread)"),
       ("r005", 219, 110, .15, .27, .04, 6.10, .13, "NeedsReview", 1.31, "cold start (spread)"),
       ("r006", 247, 83, .18, .17, .02, 8.60, .10, "Good", 1.01, "cold start (knowledge)"),
       ("r007", 274, 44, .05, .08, .19, 10.8, .14, "Good", 1.02, "cold start (spread)"),
       ("r008", 232, 66, .22, .19, .06, 7.40, .09, "Good", 1.00, "cold start (knowledge)"),
       ("r009", 296, 102, .11, .02, .14, 9.80, .17, "Good", 1.02, "cold start (spread)"),
       ("r010", 213, 58, .27, .14, .09, 5.90, .12, "Good", 1.01, "cold start (spread)"),
       ("r011", 244, 76, .19, .15, .03, 8.60, .10, "Good", 1.01, "GP + EI"),
       ("r012", 241, 79, .19, .16, .02, 8.30, .09, "Good", 1.00, "GP + EI"),
       ("r013", 240, 78, .19, .15, .02, 8.03, .07, "Good", 1.02, "GP + EI")]


def _svg_curves(series, w=520, h=230, ylog=True, title="", ylabel="I(q)", resid=None, xlab="q (nm⁻¹)"):
    """series: (q, I, colour, label, dashed). log-log I(q)."""
    x0, y0, pw, ph = 52, 14, w - 70, h - (80 if resid is not None else 48)
    allI = np.concatenate([np.asarray(s[1])[np.asarray(s[1]) > 0] for s in series])
    ylo, yhi = (np.log10(allI.min()) - .1, np.log10(allI.max()) + .1) if ylog else (0, allI.max() * 1.05)
    xlo, xhi = np.log10(Q[0]), np.log10(Q[-1])
    X = lambda q: x0 + (np.log10(q) - xlo) / (xhi - xlo) * pw
    Y = lambda v: y0 + ph - ((np.log10(np.maximum(v, 1e-12)) if ylog else v) - ylo) / (yhi - ylo) * ph
    g = [f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" fill="none" stroke="var(--border)"/>']
    for d in range(int(np.ceil(ylo)), int(np.floor(yhi)) + 1):
        yy = Y(10.0 ** d)
        g.append(f'<line x1="{x0}" x2="{x0 + pw}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="var(--border)" stroke-width=".5"/>'
                 f'<text x="{x0 - 5}" y="{yy + 4:.1f}" font-size="10" text-anchor="end" fill="var(--muted)">10<tspan dy="-4" font-size="8">{d}</tspan></text>')
    for qv in (0.1, 0.3, 1, 3):
        xx = X(qv)
        g.append(f'<text x="{xx:.1f}" y="{y0 + ph + 13}" font-size="10" text-anchor="middle" fill="var(--muted)">{qv:g}</text>')
    for i, (q, I, col, lab, dash) in enumerate(series):
        pts = " ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in zip(q, I) if b > 0)
        da = ' stroke-dasharray="4 3"' if dash else ""
        g.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="{1.2 if dash else 1.8}"{da}/>')
        g.append(f'<rect x="{x0 + pw - 150}" y="{y0 + 6 + i * 14}" width="12" height="3" fill="{col}"/>'
                 f'<text x="{x0 + pw - 134}" y="{y0 + 10 + i * 14}" font-size="10.5" fill="var(--text)">{lab}</text>')
    if resid is not None:
        ry0, rh = y0 + ph + 20, 34
        g.append(f'<rect x="{x0}" y="{ry0}" width="{pw}" height="{rh}" fill="none" stroke="var(--border)"/>'
                 f'<line x1="{x0}" x2="{x0 + pw}" y1="{ry0 + rh / 2}" y2="{ry0 + rh / 2}" stroke="var(--muted)" stroke-width=".6"/>'
                 f'<text x="{x0 - 5}" y="{ry0 + rh / 2 + 4}" font-size="9.5" text-anchor="end" fill="var(--muted)">Δ/σ</text>')
        pts = " ".join(f"{X(a):.1f},{ry0 + rh / 2 - max(-3, min(3, r)) * rh / 6:.1f}" for a, r in zip(Q, resid))
        g.append(f'<polyline points="{pts}" fill="none" stroke="var(--muted)" stroke-width="1"/>')
    g.append(f'<text x="{x0 + pw / 2}" y="{h - 4}" font-size="10.5" text-anchor="middle" fill="var(--muted)">{xlab}</text>')
    if title:
        g.append(f'<text x="{x0}" y="{y0 - 3}" font-size="11" font-weight="700" fill="var(--text)">{title}</text>')
    return f'<svg class="plot" viewBox="0 0 {w} {h}" role="img" aria-label="{_esc(title or ylabel)}">{"".join(g)}</svg>'


def _svg_conv(w=520, h=190, mark="r013"):
    x0, y0, pw, ph = 40, 14, w - 56, h - 44
    D = [r[6] for r in RUN]
    lo, hi = 4.5, 11.5
    X = lambda i: x0 + i * pw / (len(RUN) - 1)
    Y = lambda v: y0 + ph - (v - lo) / (hi - lo) * ph
    g = [f'<rect x="{x0}" y="{Y(8.6):.1f}" width="{pw}" height="{Y(7.4) - Y(8.6):.1f}" fill="var(--ok)" opacity=".13"/>',
         f'<polyline points="{" ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(D))}" fill="none" stroke="var(--border-strong)"/>']
    for i, r in enumerate(RUN):
        c = "var(--ok)" if r[0] == mark else ("var(--muted)" if r[10].startswith("cold") else "var(--accent)")
        g.append(f'<circle cx="{X(i):.1f}" cy="{Y(r[6]):.1f}" r="{6 if r[0] == mark else 3.3}" fill="{c}"><title>{r[0]}: D {r[6]} nm</title></circle>')
    for v in (5, 8, 11):
        g.append(f'<text x="{x0 - 5}" y="{Y(v) + 4:.1f}" font-size="10" text-anchor="end" fill="var(--muted)">{v}</text>')
    g.append(f'<text x="{x0 + pw / 2}" y="{h - 4}" font-size="10.5" text-anchor="middle" fill="var(--muted)">run · D (nm), band = target 8 ± 0.6 nm · grey cold start, red GP + EI, green this recipe</text>')
    return f'<svg class="plot" viewBox="0 0 {w} {h}" role="img" aria-label="Convergence">{"".join(g)}</svg>'


def _curves_for(rid):
    r = next(x for x in RUN if x[0] == rid)
    rng = np.random.default_rng(int(rid[1:]))
    part = _sphere(Q, r[6] / 2, r[7])
    b = _bkg(Q)
    sample = part + b
    sig = 0.02 * sample + 0.02
    sample_n = sample + rng.normal(0, sig)
    b_n = b + rng.normal(0, 0.02 * b + 0.02)
    sub = sample_n - r[9] * b_n
    fit = _sphere(Q, r[6] / 2, r[7])
    resid = (sub - fit) / np.sqrt(sig ** 2 + (0.02 * b + 0.02) ** 2)
    return sample_n, b_n, sub, fit, resid


def stage_views() -> str:
    """What a click on a pipeline stage opens: this run's files at that stage."""
    rows = "".join(f'<tr><td><a href="#" onclick="openRecipe(\'{r[0]}\');return false">Run4_{r[0]}</a></td>'
                   f'<td>02:{11 + i * 3:02d}</td><td>{r[9]:.2f}</td>'
                   f'<td class="{"okt" if r[8] == "Good" else "warnt"}">{r[8]}</td><td>{r[6]:.2f}</td><td>{r[7]:.2f}</td></tr>'
                   for i, r in enumerate(RUN))
    series = [(Q, _curves_for(r[0])[2], c, f"Run4_{r[0]}", False)
              for r, c in zip(RUN[-4:], ("var(--muted)", "var(--info)", "var(--warn)", "var(--ok)"))]
    return f'''<div class="stagev" id="stage-subtracted" style="display:none">
  <div class="vh"><b>Subtracted · Run4</b><span class="sub2">13 profiles, newest last · from Subtraction (port 5104)</span>
    <button class="btn btn-ghost btn-sm" onclick="openApp('subtraction')">Open in Subtraction ↗</button></div>
  <div class="two"><div>{_svg_curves(series, title="Last 4 subtracted profiles")}</div>
  <table class="atbl"><thead><tr><th>Profile</th><th>Time</th><th>Bkg scale</th><th>Grade</th><th>D (nm)</th><th>PDI</th></tr></thead><tbody>{rows}</tbody></table></div>
  <div class="sub2">Click a profile for its whole story across the apps.</div></div>'''


def recipe_view(rid="r013") -> str:
    r = next(x for x in RUN if x[0] == rid)
    sample, b, sub, fit, resid = _curves_for(rid)
    p1 = _svg_curves([(Q, sample, "var(--info)", "sample (averaged, 10 frames)", False),
                      (Q, b, "var(--muted)", "background (same capillary)", True)], title="1 · Averaged sample and background")
    p2 = _svg_curves([(Q, np.maximum(sub, 1e-3), "var(--text)", "subtracted", False),
                      (Q, fit, "var(--accent)", "sphere fit (Schulz)", False)], title="2 · Subtracted, with the fit", resid=resid)
    steps = [("02:31", "Design loop", "designloop", "queued by GP + EI: predicted D 8.1 ± 0.4 nm, expected improvement 0.31"),
             ("02:33", "Synthesis", "synthesis", "made in Simulation: T 240 °C, F_tot 78 µL/min, 10 min; background shot first"),
             ("02:43", "Reduction", "reduction", "10 frames → 10 curves; mask RT_SAXS_mask_03; normalisation bstop; T = 0.81"),
             ("02:44", "Average", "average", "10 frames averaged (I0 filter off); σ propagated"),
             ("02:45", "Subtraction", "subtraction", "background scale 1.02 (high-q match); graded Good (0.94)"),
             ("02:45", "Design loop", "designloop", "fitted: sphere wins on BIC (core-shell +14); learned; r014 queued")]
    tl = "".join(f'<li><span class="tt">{t}</span><b><a href="#" onclick="openApp(\'{s}\');return false">{_esc(a)}</a></b> {_esc(d)}</li>'
                 for t, a, s, d in steps)
    return f'''<div class="recv" id="recipe-{rid}" style="display:none">
  <div class="vh"><b>Run4_{rid}</b><span class="sub2">T {r[1]} °C · F_tot {r[2]} µL/min · x_ODE {r[3]} · x_TOP {r[4]} · x_oley {r[5]} · chosen by {r[10]}</span>
    <span class="okt bigres">D {r[6]:.2f} ± 0.05 nm · PDI {r[7]:.2f} · in spec</span></div>
  <div class="two"><div>{p1}</div><div>{p2}</div></div>
  <div class="two">
    <div class="card"><div class="card-hd">What happened, app by app</div><ol class="tl">{tl}</ol></div>
    <div class="card"><div class="card-hd">Checks (accuracy)</div><ul class="chk">
      <li class="y">Guinier region valid: qRg max 1.21 (≤ 1.3), R² 0.998, Rg 3.11 nm</li>
      <li class="y">Residuals flat: reduced χ² 1.04, no trend with q</li>
      <li class="y">Shape as expected (sphere only); core-shell 14 BIC units worse</li>
      <li class="y">Transmission stable within 1 % over the 10 frames</li>
      <li class="y">Background measured in the same capillary, 9 min earlier</li></ul>
      <div class="card-hd" style="margin-top:10px">Provenance (what produced this number)</div>
      <table class="prov"><tr><td>Calibration</td><td>atT_SAXS.poni, distance 3.02 m, 12 keV</td></tr>
        <tr><td>Reduction</td><td>mask RT_SAXS_mask_03.edf · bstop · 1000 points · Poisson errors</td></tr>
        <tr><td>Fitting</td><td>Catalogue + BIC · Schulz over ±6σ · fit q 0.08 to 2.5 nm⁻¹</td></tr>
        <tr><td>Design loop</td><td>GP + EI · knowledge base Pd nanoparticles v6 · campaign Run4</td></tr>
        <tr><td>Software</td><td>commit 3050d66 · all settings saved with the result</td></tr></table></div>
  </div>
  <div class="card"><div class="card-hd">Where it sits in the campaign</div>{_svg_conv()}</div>
</div>'''


def overlay_svg() -> str:
    series = [(Q, np.maximum(_curves_for(r[0])[2], 1e-3), c, f"r{r[0][1:]} · {r[6]:.1f} nm", False)
              for r, c in zip(RUN[-4:], ("var(--muted)", "var(--info)", "var(--warn)", "var(--ok)"))]
    return _svg_curves(series, w=300, h=200, title="r010 to r013")


def overlay_std_svg() -> str:
    series = [(Q, np.maximum(_curves_for(x[1])[2], 1e-3), c, x[0], False)
              for x, c in zip(SAMPLES[:4], ("var(--muted)", "var(--info)", "var(--warn)", "var(--ok)"))]
    return _svg_curves(series, w=300, h=200, title="Subtracted: Pd_A1, Pd_A2, Pd_B1, Pd_B2")


def front_door() -> str:
    cards = "".join(
        f'<button class="way" data-path="{p}" onclick="choose(\'{p}\')"><span class="way-i">{_ico(i)}</span>'
        f'<b>{_esc(t)}</b><span class="way-d">{_esc(d)}</span>'
        f'<span class="way-apps">Starts: {" · ".join(n for s, n, _o, _i in STEPS if s in apps)}</span></button>'
        for p, t, i, d, apps in PATHS)
    presets = "".join(
        f'<button class="preset" onclick="choose(\'{p}\', \'{_esc(n)}\')"><b>{_esc(n)}</b><span>{_esc(d)}</span></button>'
        for n, p, d in PRESETS)
    return f'''<section class="view active" id="view-home">
  <div class="runnow" id="runNow" style="display:none"></div>
  <h2 class="hello">What do you want to do?</h2>
  <div class="sub2">Only the apps it needs are started.</div>
  <div class="ways">{cards}
    <button class="way" data-path="custom" onclick="openBuild()"><span class="way-i">{_ico("swaxs-ui-sliders")}</span>
      <b>Build my own</b><span class="way-d">Tick the steps you want, set each one in its own app, save it as a preset.</span>
      <span class="way-apps">Starts: only what you tick</span></button></div>
  <div class="again"><span class="sub2">Presets:</span><span class="presets" id="presets">{presets}</span></div>
  <div class="again"><span class="sub2">Recent:</span>
    <span class="recent"><span>{_ico("swaxs-ui-folder")} Pd_Oct30 <i>yesterday · campaign Run3 converged</i></span>
    <span>{_ico("swaxs-ui-folder")} AgBe_cal_Oct28 <i>calibration</i></span></span></div>
</section>'''


def setup_view() -> str:
    return f'''<section class="view" id="view-setup">
  <button class="back" onclick="go(path&&path[0]==='custom'?'build':'home')">← Back</button>
  <h2 class="hello" id="setupTitle">Setup check</h2>
  <div class="sub2" id="setupSub"></div>
  <div class="alongside" id="alongside" style="display:none"></div>
  <div class="setup-grid">
    <div class="card"><div class="card-hd">{_ico("swaxs-ui-pass")} Before anything starts</div><ul class="checks" id="checks"></ul></div>
    <div class="card"><div class="card-hd">{_ico("swaxs-ui-ports")} Apps this starts, in order</div><ol class="bundle" id="bundle"></ol>
      <div class="sub2">The hub still starts, watches and stops them; you never see ports or tabs.</div>
      <div class="sec-h" style="margin-top:12px">Who is using it</div>
      <div class="levels" id="levelPick"></div>
      <div class="sub2">Student shows the essential settings, Scientist adds the advanced ones, Beamline staff adds hardware and SPEC.</div>
      <button class="btn btn-accent bigstart" id="startBtn" onclick="startWork()">{_ico("swaxs-ui-start")} Start</button>
    </div>
    <details class="card whodoes" id="whoDoes"><summary class="card-hd">{_ico("swaxs-ui-flow")} Who does each step <span class="sub2">optional: hand a step to your own program</span></summary>
      <div class="sub2">Every step is a built-in app unless you hand it to an outside program. The hub does not care who does a step,
        only that it reads and writes the same folders and passes the same checks.</div>
      <table class="who"><tbody>
        <tr><td>Fitting</td><td><select disabled><option>Built-in: Catalogue + BIC</option></select></td><td class="sub2">in the Autonomous Analyser</td></tr>
        <tr><td>Design loop</td><td><select id="dlWho" onchange="setWho(this.value)"><option value="">Built-in: Autonomous Analyser (GP + EI)</option></select></td>
          <td class="sub2" id="dlWhoNote">reads Subtracted/Good/, writes Conditions/</td></tr>
        <tr><td>Synthesis</td><td><select disabled><option>Built-in: Autonomous Synthesis</option></select></td><td class="sub2">hardware: never handed to an outside program</td></tr>
      </tbody></table>
      <button class="btn btn-ghost btn-sm" onclick="openConnect()">+ Connect a program</button>
    </details>
  </div>
  <div class="modal" id="connect"><div class="mcard">
    <div class="card-hd">{_ico("swaxs-ui-ports")} Connect a program <button class="x" style="margin-left:auto" onclick="closeConnect()">×</button></div>
    <div class="sub2">Saved in the hub's registry, like apps.yml. Nothing runs until you choose it for a step and press Start.</div>
    <div class="form">
      <label>Name<input id="cfName" value="my_ml v2.3"></label>
      <label>What it does<select id="cfRole"><option value="designloop">Takes over a step: Design loop (proposes the next recipe)</option>
        <option value="after">Adds a step after Data Analysis (e.g. a peak finder)</option><option value="advise">Advises only: reads, writes nothing the pipeline uses</option></select></label>
      <label>Reads from<input value="1D/SAXS/Subtracted/Good/  (+ event file.subtracted)"></label>
      <label>Writes to<input value="1D/SAXS/Conditions/  (condition file, same format as the Analyser's)"></label>
      <label>How the hub knows it is alive<select><option>Heartbeat file .swaxs_state/ext/my_ml.alive, every 30 s</option><option>Health URL http://localhost:7001/health</option><option>Event bus: ext.heartbeat</option></select></label>
      <label>Quiet for longer than<input value="5 min  (then the step shows as stalled)"></label>
      <label>Permission<select><option>Read-write: writes outputs, the hub checks them</option><option>Read: data and status only</option>
        <option disabled>Operate: start and stop apps (asks you every time)</option></select></label>
      <label>Budget (for an AI agent)<input value="60 calls per hour · 10 min per recipe · 3 failures in a row pause it"></label>
      <label>Its own page (optional)<input value="http://localhost:7001"></label>
    </div>
    <div class="sec-h">Test before saving</div><ul class="checks" id="cfTests"><li class="warn"><span class="m">!</span><span class="t">not tested yet</span></li></ul>
    <div class="row" style="gap:8px;display:flex"><button class="btn btn-ghost" onclick="testConnect()">Test it</button>
      <button class="btn btn-accent" id="cfSave" disabled onclick="saveConnect()">Save</button></div>
  </div></div>
</section>'''



# ══ v3: the hub as a calm control room; each app keeps its own tab ══════════

#: v3 keeps today's app names (renaming dropped after v2)
STEPS = [
    ("calibration", "Calibration", "", "swaxs-calibration"),
    ("reduction", "Reduction", "", "swaxs-reduction"),
    ("average", "Visualisation & Average", "", "swaxs-visualisation"),
    ("subtraction", "Background Subtraction", "", "swaxs-subtraction"),
    ("quality", "Quality Gate", "", "swaxs-quality"),
    ("analysis", "Data Analysis", "", "swaxs-analysis"),
    ("designloop", "Autonomous Analyser", "", "swaxs-autofit"),
    ("synthesis", "Autonomous Synthesis", "", "swaxs-synthesis"),
    ("watch", "Autonomous Watch", "", "swaxs-watch"),
]
def _with_quality(apps):
    out = []
    for a in apps:
        out.append(a)
        if a == "subtraction":
            out.append("quality")          # the Quality Gate grades what Subtraction writes
    return out


PATHS = [(p, t, i, d, _with_quality(apps)) for p, t, i, d, apps in PATHS]
PORTS = {"calibration": 5101, "reduction": 5102, "average": 5103, "subtraction": 5104, "quality": 5105,
         "analysis": 5106, "designloop": 5107, "synthesis": 5108, "watch": 5110}
#: each pipeline stage: which app holds it
STAGE_APP = {"frames": "synthesis", "reduced": "reduction", "averaged": "average", "subtracted": "subtraction",
             "graded": "quality", "fitted": "designloop", "next": "designloop"}


#: Standard and Learn paths: processing data you already have (no reactor, no campaign)
STD_STAGES = [("s_raw", "Frames on disk", "reduction"), ("s_red", "Reduced", "reduction"),
              ("s_avg", "Averaged", "average"), ("s_sub", "Subtracted", "subtraction"),
              ("s_grd", "Graded", "quality"), ("s_ana", "Analysed", "analysis")]
#        name,     curve from, grade,         Rg,   model,     D,    PDI, status
SAMPLES = [("Pd_A1", "r001", "Good", 2.79, "sphere", 7.10, .12, "analysed"),
           ("Pd_A2", "r006", "Good", 3.35, "sphere", 8.60, .10, "analysed"),
           ("Pd_B1", "r003", "Good", 2.11, "sphere", 5.40, .15, "analysed"),
           ("Pd_B2", "r005", "NeedsReview", None, "", None, None, "check the subtraction first"),
           ("AgBe_std", "r002", "Good", None, "", None, None, "calibrant: not analysed")]


def sample_view(name: str) -> str:
    sm = next(x for x in SAMPLES if x[0] == name)
    sample, b, sub, fit, resid = _curves_for(sm[1])
    p1 = _svg_curves([(Q, sample, "var(--info)", "sample (averaged)", False),
                      (Q, b, "var(--muted)", "background", True)], title="1 · Averaged sample and background")
    series = [(Q, np.maximum(sub, 1e-3), "var(--text)", "subtracted", False)]
    if sm[3]:
        series.append((Q, fit, "var(--accent)", "sphere fit (Schulz)", False))
    p2 = _svg_curves(series, title="2 · Subtracted" + (", with the fit" if sm[3] else ""), resid=resid if sm[3] else None)
    res = (f'<span class="okt bigres">Rg {sm[3]:.2f} nm · D {sm[5]:.2f} nm · PDI {sm[6]:.2f} ({sm[4]})</span>' if sm[3]
           else f'<span class="warnt bigres">{_esc(sm[7])}</span>')
    steps = [("Reduction", "reduction", "10 frames → 10 curves; mask RT_SAXS_mask_03; normalisation bstop; T = 0.81"),
             ("Average", "average", "10 frames averaged; σ propagated"),
             ("Subtraction", "subtraction", "background scale 1.02 (high-q match)" if sm[2] == "Good"
              else "background scale 1.31: higher than usual, the transmission dropped mid-shot"),
             ("Quality Gate", "quality", f"graded {sm[2]}"),
             ("Data Analysis", "analysis", "Guinier, Porod, Kratky; sphere fit wins on BIC" if sm[3] else "not analysed yet")]
    tl = "".join(f'<li><b><a href="#" onclick="openTab(\'{s_}\');return false">{_esc(a)}</a></b> {_esc(d)}</li>' for a, s_, d in steps)
    chk = ('<li class="y">Guinier region valid: qRg max 1.2, R² 0.998</li><li class="y">Residuals flat: reduced χ² 1.05</li>'
           '<li class="y">Transmission stable within 1 %</li>') if sm[3] else \
          '<li class="y">Reduced and averaged</li><li class="n">Subtraction flagged for review: look at the overlay before analysing</li>'
    return f'''<div class="recv" id="sample-{name}" style="display:none">
  <div class="vh"><b>{_esc(name)}</b><span class="sub2">project Pd_Oct30 · 2D/SAXS/{_esc(name)}_*.raw</span>{res}</div>
  <div class="two"><div>{p1}</div><div>{p2}</div></div>
  <div class="two"><div class="card"><div class="card-hd">What happened, app by app</div><ol class="tl">{tl}</ol></div>
    <div class="card"><div class="card-hd">Checks (accuracy)</div><ul class="chk">{chk}</ul>
      <div class="card-hd" style="margin-top:10px">Provenance</div>
      <table class="prov"><tr><td>Calibration</td><td>atT_SAXS.poni, distance 3.02 m, 12 keV</td></tr>
        <tr><td>Reduction</td><td>mask RT_SAXS_mask_03.edf · bstop · 1000 points</td></tr>
        <tr><td>Analysis</td><td>Guinier · Porod · Kratky · sphere (Schulz, ±6σ)</td></tr></table></div></div>
</div>'''


def build_view() -> str:
    return f'''<section class="view" id="view-build">
  <button class="back" onclick="go('home')">← Back</button>
  <h2 class="hello">Build my own workflow</h2>
  <div class="sub2">Tick the steps you want. The hub keeps the chain valid and starts only what you tick. Settings stay in each app.</div>
  <div class="bstart">Start from <select id="bFrom" onchange="bFromPath(this.value)"><option value="">a blank list</option></select></div>
  <div class="card"><ol class="bsteps" id="bSteps"></ol></div>
  <div class="bmsgs" id="bMsgs"></div>
  <div class="bfoot"><label>Name <input id="bName" value="Reduce, subtract, my own analysis"></label>
    <button class="btn btn-ghost" onclick="bSave()">Save as preset</button>
    <button class="btn btn-accent" id="bGo" onclick="bContinue()">{_ico("swaxs-ui-next")} Continue to the setup check</button></div>
</section>'''


def control_room() -> str:
    stages = "".join(
        f'<div class="sc" id="stg-{k}" onclick="openStage(\'{k}\')" title="Show the latest {_esc(l).lower()}">'
        f'<div class="sc-top"><span class="sc-n" id="cnt-{k}">0</span><span class="sc-dot" id="sd-{k}"></span></div>'
        f'<div class="sc-l">{_esc(l)}</div><div class="sc-t" id="st-{k}">waiting</div>'
        f'<button class="sc-open" onclick="event.stopPropagation();openTab(\'{STAGE_APP[k]}\')">Open ↗</button></div>'
        + ('<div class="sc-arr">→</div>' if k != "next" else "") for k, l in STAGES)
    recent = "".join(
        f'<button class="rr" onclick="openRecipe(\'{r[0]}\')"><b>Run4_{r[0]}</b><span>D {r[6]:.2f} nm · PDI {r[7]:.2f}</span>'
        f'<span class="{"okt" if abs(r[6] - 8) <= .6 and r[7] <= .1 else "sub2"}">{"in spec" if abs(r[6] - 8) <= .6 and r[7] <= .1 else r[10]}</span></button>'
        for r in RUN[::-1][:4])
    views = "".join(recipe_view(r[0]) for r in RUN) + "".join(sample_view(x[0]) for x in SAMPLES)
    sstages = "".join(
        f'<div class="sc" id="stg-{k}" onclick="openStage(\'{k}\')" title="Show the latest {_esc(l).lower()}">'
        f'<div class="sc-top"><span class="sc-n" id="cnt-{k}">0</span><span class="sc-dot"></span></div>'
        f'<div class="sc-l">{_esc(l)}</div><div class="sc-t" id="st-{k}">waiting</div>'
        f'<button class="sc-open" onclick="event.stopPropagation();openTab(\'{a}\')">Open ↗</button></div>'
        + ('<div class="sc-arr">→</div>' if k != "s_ana" else "") for k, l, a in STD_STAGES)
    srows = "".join(
        f'<tr onclick="openSample(\'{x[0]}\')" class="clk"><td><b>{_esc(x[0])}</b></td>'
        f'<td class="{"okt" if x[2] == "Good" else "warnt"}">{x[2]}</td>'
        f'<td>{"" if x[3] is None else f"{x[3]:.2f}"}</td><td>{_esc(x[4])}</td>'
        f'<td>{"" if x[5] is None else f"{x[5]:.2f}"}</td><td>{"" if x[6] is None else f"{x[6]:.2f}"}</td>'
        f'<td class="sub2">{_esc(x[7])}</td></tr>' for x in SAMPLES)
    return f'''<section class="view" id="view-work"><div class="room nodock" id="room">
  <div class="rmain" id="rmain">
    <button class="back" onclick="goHome()">← Home</button>
    <div class="rhead"><div><div class="sub2" id="pathLabel"></div><h2 class="hello" style="margin:2px 0 0" id="roomTitle">Run4 · Pd, 8 nm</h2></div>
      <div class="rh-r"><span class="sub2" id="loopLine">starting…</span>
        <details class="appsmenu"><summary class="btn btn-ghost btn-sm">Apps ▾</summary><div class="appspop">
          <div class="sub2">Each opens in its own tab, as today.</div><div id="appChips"></div></div></details>
        <button class="btn stopall auto-only" onclick="stopAll()">{_ico("swaxs-ui-stop-all")} Stop everything</button></div></div>
    <div class="strip2 auto-only" id="strip">{stages}</div>
    <div class="strip2" id="stripStd" style="display:none">{sstages}</div>
    <div class="card std-only stdsteps"><div class="card-hd">{_ico("swaxs-ui-flow")} Your steps</div>
      <div class="sub2" style="margin:-4px 0 6px">You do each step in its own app. The hub keeps track and points to the next.</div><ol id="stdSteps"></ol></div>
    <div class="detail" id="detail"></div>
    <div class="cols">
      <div class="card needscard" id="needsCard"><div class="card-hd">{_ico("swaxs-ui-bell")} Needs you <span class="cnt" id="needN"></span></div><div id="needs"></div></div>
      <div class="card std-only"><div class="card-hd">{_ico("swaxs-ui-bars")} Your samples
        <button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="openTab('analysis')">Open Data Analysis ↗</button></div>
        <table class="atbl"><thead><tr><th>Sample</th><th>Grade</th><th>Rg (nm)</th><th>Model</th><th>D (nm)</th><th>PDI</th><th></th></tr></thead><tbody>{srows}</tbody></table>
        <div class="sub2" style="margin-top:6px">Click a sample for its whole story, in its own tab.</div></div>
      <div class="card auto-only"><div class="card-hd">{_ico("swaxs-ui-chart")} Campaign
        <button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="openTab('designloop')">Open Autonomous Analyser ↗</button></div>
        <div class="kv"><span>Runs</span><b id="kvRuns">13 of 30</b><span>Best</span><b>D 8.03 nm · PDI 0.07 (r013)</b><span>Status</span><b class="okt">in spec at run 13</b></div>
        {_svg_conv(w=520, h=170)}
        <div class="sec-h" style="margin-top:10px">Latest recipes <span class="sub2">click one for its whole story</span></div>
        <div class="recent2">{recent}</div></div>
    </div>
    <div class="card extcard" id="extCard" style="display:none"><div class="card-hd">{_ico("swaxs-ui-ports")} Outside program
        <span class="xbadge">external</span><b id="extName" style="margin-left:6px"></b>
        <button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="openExt()">Open its page ↗</button></div>
      <div class="kv"><span>Does</span><b>Design loop: proposes each next recipe</b>
        <span>Heartbeat</span><b id="extBeat" class="okt">12 s ago</b>
        <span>Last output</span><b id="extLast">Conditions/Run4_r014.yml at 02:59</b>
        <span>Checks</span><b id="extChecks">13 passed · 0 held</b>
        <span>Budget</span><b id="extBudget">14 of 60 calls this hour</b></div>
      <div class="row" style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px">
        <button class="btn btn-ghost btn-sm" onclick="extSwitchBack()">Hand the step back to the built-in Analyser</button></div>
      <div class="sub2" style="margin-top:6px">A switch takes effect between recipes, never in the middle of one.</div>
      <div class="tryrow"><span class="sub2">Mockup, try:</span>
        <button class="btn btn-ghost btn-sm" onclick="extQuiet()">it goes quiet</button>
        <button class="btn btn-ghost btn-sm" onclick="extBad()">it proposes an out-of-limits recipe</button></div></div>
  </div>
  <aside class="gpanel" id="dock">
    <div class="dock-hd">{_ico("swaxs-guinier-ai")} <b>Guinier</b><span class="sub2">· the whole platform</span>
      <button class="x" onclick="toggleDock()" title="Hide">×</button></div>
    <div class="dock-msgs" id="dockMsgs"></div>
    <div class="dock-in"><input placeholder="Ask, or say what to do…"><button class="btn btn-accent">↑</button></div>
  </aside>
</div></section>
<section class="view" id="view-recipe"><div class="fake-tab"><span class="ft">{_ico("swaxs-ui-mark")} <b id="tabTitle">Run4_r013</b> · a new browser tab</span>
  <button class="btn btn-ghost btn-sm" onclick="go('work')">Close tab ✕</button></div><div class="rv">{views}</div></section>
<div class="toast" id="toast"></div>'''


CSS3 = r"""
html body.swaxs-shell{overflow:hidden}
.vwrap{flex:1;min-height:0;overflow:auto}
.view{display:none;padding:18px 22px}.view.active{display:block}
#view-work{padding:0}
.hello{font-size:26px;margin:6px 0 4px}
.sub2{font-size:13px;color:var(--muted);line-height:1.45}
.sec-h{font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:22px 0 8px}
.ways{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin-top:16px}
.way{display:flex;flex-direction:column;gap:6px;text-align:left;padding:18px;border-radius:12px;border:1px solid var(--border);background:var(--surface);color:var(--text);cursor:pointer;min-height:170px}
.way:hover{border-color:var(--accent)}.way-i .ico{width:34px;height:34px;color:var(--accent)}
.way b{font-size:18px}.way-d{font-size:14px;color:var(--muted);line-height:1.45}.way-apps{margin-top:auto;font-size:12px;color:var(--muted)}
.presets{display:flex;gap:10px;flex-wrap:wrap}
.preset{display:flex;flex-direction:column;gap:3px;text-align:left;padding:10px 14px;border-radius:10px;border:1px solid var(--border-strong);background:var(--surface2);color:var(--text);cursor:pointer;min-width:220px}
.preset span{font-size:12.5px;color:var(--muted)}.preset.ghost{border-style:dashed;background:transparent}
.recent{display:flex;gap:18px;flex-wrap:wrap;font-size:14px}.recent span{display:inline-flex;gap:6px;align-items:center}.recent i{color:var(--muted);font-style:normal}
.launcher{display:flex;gap:12px;align-items:center;margin-top:24px;padding:12px 14px;border:1px dashed var(--border-strong);border-radius:10px;max-width:640px}
.launcher .ico{width:34px;height:34px;color:var(--accent)}
.back{background:none;border:none;color:var(--accent-text,var(--accent));cursor:pointer;font-size:14px;padding:0}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 16px;margin-bottom:14px}
.card-hd{font-weight:700;display:flex;gap:8px;align-items:center;margin-bottom:10px;flex-wrap:wrap}
.setup-grid{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:16px;margin-top:14px}
@media (max-width:900px){.setup-grid{grid-template-columns:1fr}}
.checks{list-style:none;margin:0;padding:0}
.checks li{display:flex;gap:10px;align-items:flex-start;padding:7px 0;border-bottom:1px solid var(--border);font-size:14px}
.checks .m{width:18px;flex:none;font-weight:700}.checks .ok .m{color:var(--ok)}.checks .warn .m{color:var(--warn)}.checks .bad .m{color:var(--err)}
.checks .t{flex:1}.checks .fix{font-size:12.5px}
.bundle{margin:0 0 6px 20px;font-size:14px;line-height:1.8}
.levels,#view-setup .sec-h,#view-setup .levels+.sub2{display:none}
.bigstart{width:100%;justify-content:center;margin-top:14px;font-size:16px;padding:10px}.bigstart:disabled{opacity:.5}
.room{display:grid;grid-template-columns:minmax(0,1fr) 340px;height:calc(100vh - 64px)}
.room.nodock{grid-template-columns:minmax(0,1fr) 0}.room.nodock .gpanel{display:none}
@media (max-width:1100px){.room{grid-template-columns:minmax(0,1fr)}.room .gpanel{position:fixed;right:0;top:64px;bottom:0;width:min(330px,85vw);z-index:40;box-shadow:-6px 0 18px rgba(0,0,0,.35)}}
.rmain{overflow:auto;padding:18px 22px;min-width:0}
.rhead{display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap;margin-bottom:14px}
.rh-r{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.stopall{justify-content:center;border-color:var(--err);color:var(--err-text,var(--err));font-weight:700}
.strip2{display:flex;align-items:stretch;gap:6px;overflow-x:auto;padding-bottom:4px}
.sc{flex:1 1 0;min-width:104px;display:flex;flex-direction:column;gap:2px;padding:10px 10px 8px;border-radius:12px;border:1px solid var(--border);background:var(--surface);cursor:pointer}
.sc:hover{border-color:var(--border-strong)}
.sc-top{display:flex;align-items:center;justify-content:space-between}.sc-n{font-size:24px;font-weight:700}
.sc-dot{width:10px;height:10px;border-radius:50%;background:var(--border-strong)}
.sc-l{font-weight:700;font-size:13.5px}.sc-t{font-size:12px;color:var(--muted)}
.sc-open{margin-top:6px;align-self:flex-start;font-size:12px;padding:2px 8px;border-radius:6px;border:1px solid var(--border-strong);background:transparent;color:var(--text);cursor:pointer}
.sc.live .sc-dot{background:var(--ok);box-shadow:0 0 6px var(--ok)}
.sc.stall{border-color:var(--err);background:color-mix(in srgb,var(--err) 10%,var(--surface))}.sc.stall .sc-dot{background:var(--err);box-shadow:0 0 6px var(--err)}.sc.stall .sc-t{color:var(--err-text,var(--err));font-weight:700}
.sc.sel{outline:2px solid var(--accent);outline-offset:1px}
.sc-arr{align-self:center;color:var(--muted)}
.detail{margin:10px 0 14px}.detail:empty{display:none}
.cols{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:14px}
@media (max-width:1200px){.cols{grid-template-columns:1fr}}
.cnt{min-width:20px;height:20px;border-radius:10px;background:var(--err);color:#fff;font-size:12px;display:inline-flex;align-items:center;justify-content:center;padding:0 6px}
.cnt:empty{display:none}
.need{padding:9px 0;border-bottom:1px solid var(--border);font-size:14px}.need:last-child{border-bottom:0}
.need b{display:block}.need .row{display:flex;gap:6px;margin-top:6px;flex-wrap:wrap}.need.alert b{color:var(--err-text,var(--err))}
.kv{display:grid;grid-template-columns:auto 1fr auto 1fr;gap:4px 12px;font-size:13.5px;margin-bottom:6px}.kv span{color:var(--muted)}
.recent2{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:8px}
.rr{display:flex;flex-direction:column;gap:2px;text-align:left;padding:8px 10px;border-radius:9px;border:1px solid var(--border);background:var(--surface2);color:var(--text);cursor:pointer;font-size:13px}
.rr:hover{border-color:var(--accent)}
#appChips{display:flex;gap:8px;flex-wrap:wrap}
.chip{display:inline-flex;gap:7px;align-items:center;padding:5px 10px;border-radius:999px;border:1px solid var(--border);background:var(--surface2);font-size:13px;cursor:pointer;color:var(--text)}
.chip .d{width:8px;height:8px;border-radius:50%;background:var(--border-strong)}.chip.run .d{background:var(--ok)}.chip.bad .d{background:var(--err)}.chip.off{opacity:.55}
.gpanel{border-left:1px solid var(--border);background:var(--surface);display:flex;flex-direction:column;min-height:0}
.dock-hd{display:flex;gap:8px;align-items:center;padding:12px 14px;border-bottom:1px solid var(--border)}
.dock-hd .x{margin-left:auto;background:none;border:none;color:var(--muted);font-size:20px;cursor:pointer}
.dock-msgs{flex:1;overflow:auto;padding:12px 14px;display:flex;flex-direction:column;gap:10px}
.dm{font-size:13.5px;line-height:1.5;padding:8px 10px;border-radius:9px;background:var(--surface2);border:1px solid var(--border)}
.dm.me{align-self:flex-end;background:color-mix(in srgb,var(--accent) 14%,var(--surface))}.dm.alert{border-color:var(--err)}
.qs{display:flex;flex-direction:column;gap:6px}
.q{text-align:left;font-size:13px;padding:6px 10px;border-radius:8px;border:1px solid var(--border-strong);background:var(--surface);color:var(--text);cursor:pointer}
.dock-in{display:flex;gap:6px;padding:10px 12px;border-top:1px solid var(--border)}
.dock-in input{flex:1;background:var(--surface2);border:1px solid var(--border);border-radius:8px;padding:7px 9px;color:var(--text)}
.inbox-btn{position:relative;display:inline-flex;align-items:center;gap:6px}
.inbox-n{min-width:18px;height:18px;border-radius:9px;background:var(--err);color:#fff;font-size:11px;font-weight:700;display:none;align-items:center;justify-content:center;padding:0 5px}
.inbox{display:none}
.pathpill{font-size:13px;font-weight:700;padding:3px 10px;border-radius:999px;border:1px solid var(--accent);color:var(--accent-text,var(--accent));white-space:nowrap}
.fake-tab{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 12px;margin-bottom:12px;border-radius:8px;background:var(--surface2);border:1px solid var(--border)}
.ft{display:inline-flex;gap:8px;align-items:center}
.rv .recv{display:none}
.stagev,.recv{border:1px solid var(--border);border-radius:10px;padding:14px 16px;background:var(--surface)}
.vh{display:flex;gap:12px;align-items:baseline;flex-wrap:wrap;margin-bottom:10px}.vh b{font-size:17px}
.bigres{font-weight:700;font-size:15px;margin-left:auto}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;align-items:start}
@media (max-width:1100px){.two{grid-template-columns:1fr}}
.plot{width:100%;height:auto;display:block}
.atbl{width:100%;border-collapse:collapse;font-size:13px}.atbl th,.atbl td{text-align:left;padding:4px 6px;border-bottom:1px solid var(--border)}
.okt{color:var(--ok-text,var(--ok))}.warnt{color:var(--warn-text,var(--warn))}
.tl{margin:0 0 0 18px;font-size:13.5px;line-height:1.55}.tl li{margin:4px 0}.tl .tt{font-family:var(--mono);color:var(--muted);margin-right:6px}
.chk{list-style:none;margin:0;padding:0;font-size:13.5px}.chk li{margin:3px 0}.chk .y::before{content:"✓ ";color:var(--ok)}
.prov{font-size:12.5px;border-collapse:collapse;width:100%}.prov td{padding:3px 6px;border-bottom:1px solid var(--border);vertical-align:top}.prov td:first-child{color:var(--muted);white-space:nowrap}
.toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);background:var(--surface);border:1px solid var(--border-strong);border-radius:10px;padding:10px 14px;font-size:14px;box-shadow:0 8px 24px rgba(0,0,0,.35);display:none;z-index:60;max-width:90vw}
.toast.on{display:block}
.sc-open{display:none}
.stdsteps ol{list-style:none;margin:0;padding:0;counter-reset:st}
.stdsteps li{display:grid;grid-template-columns:30px minmax(0,1fr) auto;gap:2px 12px;align-items:center;padding:10px 6px;border-bottom:1px solid var(--border);counter-increment:st}
.stdsteps li:last-child{border-bottom:0}
.stdsteps li::before{content:counter(st);grid-row:1/4;align-self:start;margin-top:2px;width:24px;height:24px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:13px;font-weight:700;border:1px solid var(--border-strong);grid-row:1/3}
.stdsteps li.done::before{content:"✓";background:var(--ok);border-color:var(--ok);color:#fff}
.stdsteps li.next{background:color-mix(in srgb,var(--accent) 8%,transparent);border-radius:10px}
.stdsteps li.next::before{border-color:var(--accent);color:var(--accent)}
.stdsteps li.turn::before{content:"!";border-color:var(--warn);color:var(--warn)}
.stdsteps li.later{opacity:.6}
.stdsteps .sn{font-weight:700}.stdsteps .sd{font-size:13px;color:var(--muted);grid-column:2}
.stdsteps .ss{font-size:12.5px;font-weight:700}.stdsteps li.done .ss{color:var(--ok)}.stdsteps li.turn .ss{color:var(--warn)}.stdsteps li.next .ss{color:var(--accent)}
.stdsteps .so{grid-row:1/4;grid-column:3}
@media (max-width:640px){.stdsteps li{grid-template-columns:30px minmax(0,1fr)}.stdsteps .so{grid-row:auto;grid-column:2;justify-self:start;margin-top:4px}}
/* calm hub: the top bar keeps logo, what is running, Needs you (only when something waits), Guinier, project, theme */
.topbar .extras{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding-left:10px;border-left:1px solid var(--border)}
.way{min-height:0;padding:14px 16px}.way b{font-size:16.5px}.way-d{font-size:13.5px}
.ways{grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px}
.again{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:18px}.again .presets{display:flex;gap:8px;flex-wrap:wrap}
.again .preset{padding:6px 12px;border-radius:10px}.again .recent{display:flex;gap:14px;flex-wrap:wrap}
.bstart{margin:12px 0;font-size:14px}.bsteps{list-style:none;margin:0;padding:0}
.bsteps li{display:grid;grid-template-columns:28px minmax(0,1fr) auto;gap:4px 10px;align-items:start;padding:10px 4px;border-bottom:1px solid var(--border)}
.bsteps li:last-child{border-bottom:0}.bsteps li.off .bn,.bsteps li.off .bset{opacity:.5}
.bsteps input[type=checkbox]{width:18px;height:18px;margin-top:2px}
.bn{font-weight:700}.bio{font-size:12.5px;color:var(--muted)}.bset{font-size:13px;margin-top:2px}
.bsteps .need-in{grid-column:2/4;font-size:13px;padding:6px 10px;border-radius:8px;background:var(--surface2);border-left:3px solid var(--info)}
.bsteps .need-in.bad{border-left-color:var(--err)}.bsteps .need-in .btn{margin-left:6px}
.bmsgs{margin:12px 0;display:flex;flex-direction:column;gap:6px}.bmsg{font-size:13.5px;padding:8px 12px;border-radius:8px;border-left:3px solid var(--err);background:var(--surface2)}
.bmsg.ok{border-left-color:var(--ok)}.bmsg.safe{border-left-color:var(--warn)}
.bfoot{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:6px}.bfoot input{min-width:280px}
.sc.skip{opacity:.45;border-style:dashed}
@media (max-width:760px){.kv{grid-template-columns:auto 1fr}}
#extName{text-transform:none;letter-spacing:0}
.cols{grid-template-columns:1fr!important}.needscard.empty{display:none}
.appsmenu{position:relative}.appsmenu summary{list-style:none;cursor:pointer}.appsmenu summary::-webkit-details-marker{display:none}
.appspop{position:absolute;right:0;top:calc(100% + 6px);z-index:30;width:min(420px,80vw);padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--surface);box-shadow:0 8px 22px rgba(0,0,0,.3)}
.appspop #appChips{margin-top:6px}
.tryrow{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:10px;padding-top:8px;border-top:1px dashed var(--border)}
.btn.unread{position:relative}.btn.unread::after{content:"";position:absolute;top:4px;right:4px;width:8px;height:8px;border-radius:50%;background:var(--accent)}
details.whodoes summary{cursor:pointer;list-style:none}details.whodoes summary::-webkit-details-marker{display:none}
.whodoes{grid-column:1/-1}.who{width:100%;border-collapse:collapse;margin:8px 0}.who td{padding:6px 8px;border-bottom:1px solid var(--border);font-size:14px}
.who td:first-child{font-weight:700;width:120px}.who select{width:100%;max-width:360px}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.45);display:none;align-items:center;justify-content:center;z-index:50}.modal.on{display:flex}
.mcard{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:16px 18px;width:min(640px,94vw);max-height:90vh;overflow:auto}
.form{display:grid;gap:8px;margin:10px 0}.form label{display:grid;gap:3px;font-size:13px;color:var(--muted)}.form input,.form select{font-size:14px}
.xbadge{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.5px;padding:1px 7px;border-radius:999px;border:1px solid var(--info);color:var(--info)}
.sc .xbadge{display:inline-block;margin-top:2px}.extcard{border-color:var(--info)}
.runnow{display:flex;flex-direction:column;gap:8px;margin-bottom:16px}
.runrow{display:flex;align-items:center;gap:10px;padding:10px 14px;border:1px solid var(--ok);border-radius:10px;background:var(--surface2)}
.runrow .d{width:9px;height:9px;border-radius:50%;background:var(--ok)}.runrow .sp{flex:1}
.alongside{margin:8px 0 4px;padding:8px 12px;border-left:3px solid var(--info);background:var(--surface2);border-radius:6px;font-size:13px}
.pathpill{cursor:pointer}.topbar-logo{cursor:pointer}
.room.mode-std .auto-only,.room.mode-auto .std-only{display:none!important}
tr.clk{cursor:pointer}tr.clk:hover td{background:var(--surface2)}
.chk .n::before{content:"! ";color:var(--warn)}
"""


SCRIPT3 = r"""
const PATHS=%(paths)s, STEPS=%(steps)s, STAGES=%(stages)s, PORTS=%(ports)s, STAGE_APP=%(stageapp)s;
const OVERLAY=%(overlay)s, OVERLAY_STD=%(overlaystd)s, SUBV=%(subv)s;
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;');
let path=null, timer=null, stalled=false, needs=[], running=[];
// outside programs registered with the hub (a registry like apps.yml); ext = the one doing the Design loop now
let progs=[{name:'my_ml v2.3', role:'designloop', page:'http://localhost:7001'}], ext=null, extHeld=0, extOk=13, extBeatT=null, extStall=false;
function fillWho(){ const s=$('dlWho'), v=ext?ext.name:''; s.innerHTML='<option value="">Built-in: Autonomous Analyser (GP + EI)</option>'
  + progs.filter(p=>p.role==='designloop').map(p=>`<option value="${esc(p.name)}">Outside program: ${esc(p.name)}</option>`).join(''); s.value=v; }
function setWho(v){ ext = v ? progs.find(p=>p.name===v) : null;
  $('dlWhoNote').innerHTML = ext ? `<span class="xbadge">external</span> ${esc(ext.name)} reads Subtracted/Good/, writes Conditions/; every recipe it writes passes the reactor-limit and starting-recipe checks first`
                                 : 'reads Subtracted/Good/, writes Conditions/';
  if(path) choose(path[0]); }
function openConnect(){ $('connect').classList.add('on'); }
function closeConnect(){ $('connect').classList.remove('on'); }
function testConnect(){ const T=[['ok','Reachable','heartbeat file updated 8 s ago'],['ok','Folders','reads 1D/SAXS/Subtracted/Good/ (13 profiles), can write 1D/SAXS/Conditions/'],
   ['ok','Test recipe','it answered a test profile in 41 s; its condition file parsed and passed the reactor limits (T 180 to 300 °C, F_tot 40 to 120 µL/min)'],
   ['ok','Permission','Read-write: it cannot start, stop or drive any app or hardware']];
  $('cfTests').innerHTML=T.map(([c,k,t])=>`<li class="${c}"><span class="m">✓</span><span class="t"><b>${k}</b><br><span class="sub2">${t}</span></span></li>`).join(''); $('cfSave').disabled=false; }
function saveConnect(){ const n=$('cfName').value.trim()||'my program', r=$('cfRole').value;
  if(!progs.find(p=>p.name===n)) progs.push({name:n, role:r, page:'http://localhost:7001'});
  closeConnect(); fillWho(); toast(`Saved <b>${esc(n)}</b> in the hub's registry.`+(r==='designloop'?' Choose it for the Design loop above.':'')); }
function openExt(){ toast(`Opens <b>${esc(ext.name)}</b>'s own page (${esc(ext.page)}) in its own tab. The hub shows only its heartbeat, outputs and checks.`); }
function extOn(){ return !!ext && isAuto(); }
function extQuiet(){ if(!extOn()||extStall) return; extStall=true; clearInterval(extBeatT);
  $('extBeat').className='errt'; $('extBeat').textContent='no heartbeat for 6 min';
  setStage('next','stall','no answer 6 min'); openStage('next'); $('chip-ext').className='chip bad'; $('loopLine').textContent='Loop waiting: '+ext.name+' stopped answering';
  needsAdd('alert',ext.name+' stopped answering','No heartbeat and no condition file for 6 min. r014 is measured and waiting; the reactor idles between recipes, which is safe.',
    [['Use the built-in Analyser for the next recipe','js:extSwitchBack'],['Wait 10 more min','js:extResume'],['Open its page','js:openExt']]);
  dock(`<b>⚠ ${esc(ext.name)} stopped answering</b> at 03:01. Nothing unsafe: no recipe was sent, the reactor idles between recipes. You can hand the next recipe to the built-in Analyser (it has learned every profile so far) or wait.`,'alert'); }
function extResume(){ if(!extStall) return; extStall=false; $('extBeat').className='okt'; beat(); setStage('next','live','just now'); $('chip-ext').className='chip run';
  needs=needs.filter(x=>x[0]!=='alert'); renderNeeds(); $('loopLine').textContent='Loop running · 14 of 30';
  dock(esc(ext.name)+' is back: heartbeat at 03:08, Conditions/Run4_r015.yml written and passed the checks.'); }
function extBad(){ if(!extOn()) return; extHeld++; $('extChecks').textContent=`${extOk} passed · ${extHeld} held`;
  needsAdd('held','A recipe from '+ext.name+' is held','Conditions/Run4_r015.yml asks for T 320 °C; the reactor limit is 300 °C. It was not sent to the reactor and was moved to Conditions/Held/.',
    [['Ask it for another','js:extRetry'],['Use the built-in Analyser for this one','js:extSwitchBack']]);
  dock(`<b>Held:</b> ${esc(ext.name)} proposed T 320 °C (limit 300 °C). The hub checks every outside recipe exactly as it checks the Analyser's, so it never reached the reactor.`); }
function extRetry(){ needs=needs.filter(x=>x[0]!=='held'||!x[1].includes(ext.name)); renderNeeds(); extOk++; $('extChecks').textContent=`${extOk} passed · ${extHeld} held`;
  dock(`Asked ${esc(ext.name)} again (event ext.retry): Run4_r015 at T 288 °C, F_tot 74 µL/min, passed the checks and was sent.`); }
function extSwitchBack(){ if(!ext) return; const n=ext.name; ext=null; clearInterval(extBeatT); extStall=false;
  needs=needs.filter(x=>!x[1].includes(n)); renderNeeds(); applyExt(); setStage('next','live','just now'); $('loopLine').textContent='Loop running · 14 of 30';
  dock(`The Design loop is back with the built-in Autonomous Analyser from the next recipe on. It has every profile, including those ${esc(n)} chose. ${esc(n)} stays registered; choose it again in Setup.`); }
function beat(){ clearInterval(extBeatT); let s=12; extBeatT=setInterval(()=>{ s=(s+1)%30; if(!extStall) $('extBeat').textContent=s+' s ago'; },1000); }
function applyExt(){ const on=extOn(); parkExt();
  const L=$('stg-next').querySelector('.sc-l'); L.innerHTML = on ? `Next recipe<br><span class="xbadge">${esc(ext.name)}</span>` : 'Next recipe';
  const F=$('stg-fitted').querySelector('.sc-l'); F.textContent='Fitted';
  const c=$('chip-ext'); if(c) c.remove();
  if(on){ $('extName').textContent=ext.name; $('extBeat').className='okt'; extHeld=0; extOk=13; $('extChecks').textContent='13 passed · 0 held'; beat();
    const b=document.createElement('button'); b.className='chip run'; b.id='chip-ext'; b.innerHTML=`<span class="d"></span>${esc(ext.name)} (external) ↗`; b.onclick=openExt; $('appChips').appendChild(b); }
  // each recipe's story says who proposed it
  document.querySelectorAll('.recv .tl li').forEach(li=>{ const a=li.querySelector('b a'); if(!a||!/Design loop/.test(a.textContent)) return;
    if(!li.dataset.orig) li.dataset.orig=li.innerHTML;
    if(on && /queued by/.test(li.dataset.orig)) li.innerHTML=`<span class="tt">02:31</span><b><a href="#" onclick="openExt();return false">Design loop · ${esc(ext.name)}</a></b> <span class="xbadge">external</span> wrote Conditions/Run4_r013.yml; passed the reactor limits and the starting-recipe checks`;
    else li.innerHTML=li.dataset.orig; });
  document.querySelectorAll('.prov td').forEach(td=>{ if(td.textContent==='Design loop'){ const v=td.nextElementSibling; if(!v.dataset.orig) v.dataset.orig=v.textContent;
    v.textContent = on ? ext.name+' (external, Read-write) · checked by the hub · campaign Run4' : v.dataset.orig; } }); }
function go(v){ document.querySelectorAll('.view').forEach(x=>x.classList.toggle('active',x.id==='view-'+v)); }
function nameOf(s){ return (STEPS.find(x=>x[0]===s)||[s,s])[1]; }
function toast(t){ const e=$('toast'); e.innerHTML=t; e.classList.add('on'); clearTimeout(e._t); e._t=setTimeout(()=>e.classList.remove('on'),2600); }
function openTab(s){ toast(`Opens <b>${esc(nameOf(s))}</b> in its own browser tab (localhost:${PORTS[s]}), or switches to it if it is already open.`); }
function choose(p, preset){ path=PATHS.find(x=>x[0]===p);
  $('setupTitle').textContent=path[1]+(preset?' · '+preset:''); $('setupSub').textContent=path[3];
  const sim=p==='rehearse', auto=isAutoP(path);
  const C=[['ok','Project folder','Pd_Oct30 · 210 GB free'],['ok','config.yml','SWAXS, 12 keV, normalisation bstop'],
   ['ok','Calibration','poni/atT_SAXS.poni, distance 3.02 m'],
   [p==='learn'?'bad':'ok','Mask', p==='learn'?'no mask yet: <a href="#" onclick="fixMask(this);return false" class="fix">make one in Calibration (2 min)</a>':'RT_SAXS_mask_03.edf']];
  if(auto){ C.push(['ok','Conditions folder','the Analyser and the reactor use the same folder']);
            C.push([sim?'ok':'warn','Reactor mode', sim?'Simulation: no reagent, no beam':'REAL rig: the beamline staff must agree; checks run first']);
            C.push(['ok','Knowledge base','Pd nanoparticles v6 matches chemistry.yml']);
            if(ext) C.push(['ok','Outside program: '+ext.name,'heartbeat 8 s ago · folders reachable · test recipe passed the reactor limits']);
            C.push(['warn','AI login','found, not tested yet: <a href="#" class="fix" onclick="okIt(this,\'connected (Sonnet 4.6, 0.8 s)\');return false">test now</a>']); }
  if(p==='custom'){ Object.keys(bUse).filter(k=>bUse[k]&&bSel.has(k)).forEach(k=>{ const up=BSTEPS.find(x=>x[0]===k)[1], U=BSTEPS.find(x=>x[0]===up);
      C.push(['ok','Existing data for '+nameOf(k), U[3]+' · '+U[4]]); }); }
  $('checks').innerHTML=C.map(([c,k,t])=>`<li class="${c}"><span class="m">${c==='ok'?'✓':c==='warn'?'!':'✕'}</span><span class="t"><b>${esc(k)}</b><br><span class="sub2">${t}</span></span></li>`).join('');
  $('bundle').innerHTML=path[4].map(s=>`<li>${esc(nameOf(s))}${auto&&ext&&s==='designloop'?` <span class="sub2">(fits only; ${esc(ext.name)} proposes the recipes)</span>`:''}</li>`).join('')
    +(auto&&ext?`<li>${esc(ext.name)} <span class="xbadge">external</span> <span class="sub2">the hub watches it; you start it yourself</span></li>`:'')+'<li>Guinier, in the hub</li>';
  $('whoDoes').style.display=auto?'':'none'; fillWho();
  const others=running.filter(x=>x!==p), A=$('alongside');
  if(others.length){ const mine=new Set(path[4]), shared=[...new Set(others.flatMap(o=>PATHS.find(x=>x[0]===o)[4]))].filter(s=>mine.has(s));
    A.innerHTML=`<b>${others.map(o=>esc(PATHS.find(x=>x[0]===o)[1])).join(', ')}</b> ${others.length>1?'keep':'keeps'} running. `
      +(shared.length?`Shared apps are not started twice: ${shared.map(s=>esc(nameOf(s))).join(', ')}.`:'No apps in common.');
    A.style.display=''; } else A.style.display='none';
  $('startBtn').textContent = running.includes(p) ? 'Return to it' : 'Start';
  $('startBtn').disabled = C.some(x=>x[0]==='bad'); go('setup'); }
function okIt(a,txt){ const li=a.closest('li'); li.className='ok'; li.querySelector('.m').textContent='✓'; a.parentElement.innerHTML=txt; }
function fixMask(a){ okIt(a,'mask_SAXS_01.edf made (beamstop and dead pixels)'); $('startBtn').disabled=false; }
function setLevel(){}
function goHome(){ renderRunning(); go('home'); }
function renderRunning(){ const R=$('runNow');
  R.innerHTML=running.map(id=>{ const P=PATHS.find(x=>x[0]===id);
    return `<div class="runrow"><span class="d"></span><span class="sp"><b>Running: ${esc(P[1])}</b> <span class="sub2">· Pd_Oct30 · ${P[4].length} apps</span></span>
      <button class="btn btn-accent btn-sm" onclick="returnTo('${id}')">Return to it</button>
      <button class="btn btn-ghost btn-sm" onclick="stopPath('${id}')">Stop</button></div>`; }).join('');
  R.style.display=running.length?'flex':'none'; }
function returnTo(id){ path=PATHS.find(x=>x[0]===id); startWork(); }
function stopPath(id){ running=running.filter(x=>x!==id); if(path&&path[0]===id&&timer){ clearInterval(timer); timer=null; }
  if(!running.length){ $('topPath').style.display='none'; }
  toast(`Stopped <b>${esc(PATHS.find(x=>x[0]===id)[1])}</b>: its apps close unless another running path still uses them.`); renderRunning(); }
function isAutoP(p){ return p[0]==='autonomous'||p[0]==='rehearse'||(p[0]==='custom'&&p[4].includes('synthesis')); }
function isAuto(){ return isAutoP(path); }
// Build my own: each step, what it reads (the step before), what it writes, what is already on disk, its settings in one line
const BSTEPS=[
 ['calibration',null,'poni/*.poni','poni/','poni/atT_SAXS.poni (3.02 m, 12 keV)','AgBe · 3 rings · tilt refined'],
 ['reduction','calibration','1D/SAXS/Reduction/','1D/SAXS/Reduction/','50 curves','mask RT_SAXS_mask_03 · bstop · 1000 points · nm⁻¹'],
 ['average','reduction','1D/SAXS/Averaged/','1D/SAXS/Averaged/','5 profiles','all frames · I0 filter off · σ propagated'],
 ['subtraction','average','1D/SAXS/Subtracted/','1D/SAXS/Subtracted/','5 profiles','auto scale (high-q) · keyword blank'],
 ['quality','subtraction','Subtracted/Good/ and NeedsReview/','1D/SAXS/Subtracted/Good/','4 profiles','AI grading off · rules: negatives < 5 %, high-q flat'],
 ['analysis','subtraction','1D/SAXS/Analysed/','',null,'Guinier · Porod · Kratky · p(r) · sphere model'],
 ['designloop','subtraction','1D/SAXS/Conditions/','',null,'Catalogue + BIC · GP + EI · knowledge base Pd nanoparticles'],
 ['synthesis','designloop','2D/SAXS/ (new frames)','',null,'Simulation backend · limits T 180 to 300 °C, F_tot 40 to 120 µL/min'],
 ['watch',null,'notifications','',null,'Slack on · quiet 23:00 to 07:00 · stall after 10 min']];
let bSel=new Set(['reduction','average','subtraction','quality','analysis']), bUse={}, customPresets=[];
function openBuild(){ const f=$('bFrom'); if(f.options.length<2) f.innerHTML+=PATHS.filter(p=>p[0]!=='custom').map(p=>`<option value="${p[0]}">${esc(p[1])}</option>`).join('');
  renderBuild(); go('build'); }
function bFromPath(id){ if(!id){ bSel=new Set(); } else { bSel=new Set(PATHS.find(p=>p[0]===id)[4]); } bUse={}; renderBuild(); }
function bToggle(id,on){ on?bSel.add(id):bSel.delete(id); renderBuild(); }
function bAdd(ids){ ids.split(',').forEach(i=>bSel.add(i)); renderBuild(); }
function bUseExisting(id){ bUse[id]=true; renderBuild(); }
function bProblems(){ const loop=bSel.has('synthesis'), P=[];  // [stepId, kind, html]
  BSTEPS.forEach(([id,up,,disk,n])=>{ if(!bSel.has(id)||!up||bSel.has(up)) return;
    const U=BSTEPS.find(x=>x[0]===up);
    if(id==='designloop' && progs.some(p=>p.role==='designloop') && false) return;
    if(loop && id!=='reduction') P.push([id,'bad',`${esc(nameOf(id))} needs <b>${esc(nameOf(up))}</b> running: in a closed loop every step must be live, files on disk are not enough. <button class="btn btn-sm" onclick="bAdd('${up}')">Add ${esc(nameOf(up))}</button>`]);
    else if(U[3] && U[4]) P.push([id, bUse[id]?'ok':'info', bUse[id]
      ? `Reads the existing <b>${esc(U[3])}</b> (${esc(U[4])}): ${esc(nameOf(up))} will not run.`
      : `${esc(nameOf(id))} reads what ${esc(nameOf(up))} writes. ${esc(nameOf(up))} is not ticked, but <b>${esc(U[3])}</b> already has ${esc(U[4])}. <button class="btn btn-sm" onclick="bUseExisting('${id}')">Use those</button><button class="btn btn-sm" onclick="bAdd('${up}')">Add ${esc(nameOf(up))}</button>`]);
    else P.push([id,'bad',`${esc(nameOf(id))} has nothing to read: tick <b>${esc(nameOf(up))}</b>. <button class="btn btn-sm" onclick="bAdd('${up}')">Add ${esc(nameOf(up))}</button>`]); });
  return P; }
function renderBuild(){ const P=bProblems();
  const rows=BSTEPS.map(([id,up,writes,,,set])=>{ const on=bSel.has(id), p=P.find(x=>x[0]===id);
    return `<li class="${on?'':'off'}"><input type="checkbox" ${on?'checked':''} onchange="bToggle('${id}',this.checked)">
      <div title="${up?'reads '+esc(nameOf(up))+' output, ':''}writes ${esc(writes)}"><div class="bn">${esc(nameOf(id))}</div><div class="bio">${up?'reads '+esc(nameOf(up))+' output → ':''}writes ${esc(writes)}</div><div class="bset">${esc(set)}</div></div>
      <button class="btn btn-ghost btn-sm" onclick="openTab('${id}')">Settings ↗</button>
      ${on&&p?`<div class="need-in ${p[1]==='bad'?'bad':''}">${p[2]}</div>`:''}</li>`; }).join('')
    + progs.map(p=>`<li><input type="checkbox" disabled ${ext&&ext.name===p.name?'checked':''}><div><div class="bn">${esc(p.name)} <span class="xbadge">external</span></div>
      <div class="bio">${p.role==='designloop'?'can take over the Design loop: choose it in the setup check':'adds a step after Data Analysis'}</div></div>
      <button class="btn btn-ghost btn-sm" onclick="toast('Opens ${esc(p.name)}\'s own page.')">Its page ↗</button></li>`).join('');
  $('bSteps').innerHTML=rows;
  const M=[], bad=P.filter(x=>x[1]==='bad').length;
  if(!bSel.size) M.push(['','Tick at least one step.']);
  if(bSel.has('synthesis')){ M.push(['safe','<b>Synthesis drives the reactor.</b> The same safety as the autonomous path applies: reactor limits, the hardware checklist before Start, and Stop everything always on screen.']);
    if(!bSel.has('watch')) M.push(['','A closed loop runs for hours: add <b>Autonomous Watch</b> so a stalled step reaches you. <button class="btn btn-sm" onclick="bAdd(\'watch\')">Add it</button>']); }
  if(bad) M.push(['',`${bad} step${bad>1?'s have':' has'} nothing to read yet (see above).`]);
  if(!M.length||M.every(m=>m[0]==='safe')) M.push(['ok',`Ready: ${bSel.size} app${bSel.size>1?'s':''} start, in pipeline order.`]);
  $('bMsgs').innerHTML=M.map(([c,t])=>`<div class="bmsg ${c}">${t}</div>`).join('');
  $('bGo').disabled = !bSel.size || bad>0 || (bSel.has('synthesis')&&!bSel.has('watch')); }
function bPath(){ const apps=STEPS.map(x=>x[0]).filter(s=>bSel.has(s)), n=$('bName').value.trim()||'My workflow';
  const p=['custom',n,'swaxs-ui-sliders','Your own workflow: '+apps.map(nameOf).join(' → ')+'.',apps];
  const i=PATHS.findIndex(x=>x[0]==='custom'); if(i>=0) PATHS[i]=p; else PATHS.push(p); return p; }
function bContinue(){ if($('bGo').disabled) return; bPath(); choose('custom'); }
function bSave(){ if(!bSel.size) return; const n=$('bName').value.trim()||'My workflow', apps=[...bSel], i=customPresets.length;
  customPresets.push([n,apps,{...bUse}]);
  const b=document.createElement('button'); b.className='preset'; b.onclick=()=>{ bSel=new Set(customPresets[i][1]); bUse={...customPresets[i][2]}; $('bName').value=customPresets[i][0]; openBuild(); };
  b.innerHTML=`<b>${esc(n)}</b><span>${apps.length} steps · your own</span>`; $('presets').appendChild(b);
  toast(`Saved <b>${esc(n)}</b> as a preset: it is on the front door next time.`); }
function startWork(){ if(!running.includes(path[0])) running.push(path[0]); go('work'); $('pathLabel').textContent=path[1]; $('topPath').textContent=path[1]; $('topPath').style.display='';
  const R=$('room'); R.classList.toggle('mode-auto',isAuto()); R.classList.toggle('mode-std',!isAuto());
  $('roomTitle').textContent = isAuto() ? (path[0]==='rehearse'?'Run4 · Pd, 8 nm (Simulation)':'Run4 · Pd, 8 nm')
                                        : (path[0]==='learn'?'Pd_Oct30 · learning, step 2 of 6: Reduction':path[0]==='custom'?'Pd_Oct30 · '+path[1]:'Pd_Oct30 · processing your data');
  // only the apps of this path: nothing autonomous in Standard or Learn
  $('appChips').innerHTML=STEPS.filter(([s])=>path[4].includes(s)).map(([s,n])=>`<button class="chip run" id="chip-${s}" onclick="openTab('${s}')"><span class="d"></span>${esc(n)} ↗</button>`).join('');
  if(window.innerWidth<1100) $('room').classList.add('nodock');
  $('dockMsgs').innerHTML='';
  if(isAuto()){
    dock('I watch every app for you. Ask what is going on, or tell me what to do; I open the right app when you need it.');
    qs([['What needs me right now?','Two things: a held fit (Run3_r011, fitted as a cylinder) and two drafted fitter notes to approve. Nothing is stalled.'],
        ['How close is the campaign?','In spec at run 13: D 8.03 nm, PDI 0.07. The Analyser will confirm with one more recipe nearby.'],
        ['Overlay r010 to r013','__overlay__']]);
  } else {
    dock(path[0]==='learn'
      ? '<b>Step 2 of 6, Reduction</b>: it turns each 2D image into a 1D curve I(q). Your calibration is done (✓ atT_SAXS.poni). In <b>Reduction</b>, check the mask is set and press <b>Reduce all</b>; I will look at the first curves with you.'
      : 'Your data so far: 5 samples reduced, averaged and subtracted; 3 analysed. Ask me about any of them.');
    qs([['Which samples look odd?','Pd_B2: its background scale is 1.31 and the transmission dropped mid-shot, probably a bubble. Check its subtraction before analysing it.'],
        ['Run the standard workup on Pd_A2','Done in Data Analysis: Rg 3.35 nm (qRg 1.2, valid), Porod n 3.9, Kratky globular; a sphere fits best, D 8.60 nm, PDI 0.10.'],
        ['Overlay the subtracted curves','__overlay__']]);
  }
  startStrip(); applyExt();
  if(extOn()) qs([['What is '+ext.name+' doing?',ext.name+' proposes each next recipe. It wrote 13 so far; all passed the reactor limits. Its last heartbeat was a few seconds ago; it has used 14 of its 60 calls this hour.']]); }
function qs(list){ const q=document.createElement('div'); q.className='qs';
  q.innerHTML=list.map(([t],i)=>`<button class="q" data-i="${i}">${esc(t)}</button>`).join('');
  q.querySelectorAll('.q').forEach(b=>b.onclick=()=>{ const [t,a]=list[+b.dataset.i]; dock(esc(t),'me');
    setTimeout(()=>dock(a==='__overlay__'?(isAuto()?OVERLAY:OVERLAY_STD)+'<div class="sub2"><a href="#" onclick="openTab(\'subtraction\');return false">Open in Background Subtraction ↗</a></div>':esc(a)),400); });
  $('dockMsgs').appendChild(q); }
function dock(h,who){ if($('room').classList.contains('nodock')&&who!=='me'){ const g=$('guinBtn'); if(g) g.classList.add('unread'); }
  const d=document.createElement('div'); d.className='dm'+(who?' '+who:''); d.innerHTML=h; $('dockMsgs').appendChild(d); $('dockMsgs').scrollTop=1e9; return d; }
function toggleDock(){ $('room').classList.toggle('nodock'); const g=$('guinBtn'); if(g) g.classList.remove('unread'); }
const STD={s_raw:['reduction','5 samples in 2D/SAXS/, 10 frames each, the newest Pd_B2 at 14:02'],s_red:['reduction','50 curves, mask RT_SAXS_mask_03, normalisation bstop'],
  s_avg:['average','5 averaged profiles, one per sample'],s_sub:['subtraction','5 subtracted; Pd_B2 used a background scale of 1.31'],
  s_grd:['quality','4 Good, 1 NeedsReview (Pd_B2)'],s_ana:['analysis','Pd_A1, Pd_A2, Pd_B1 analysed; Pd_B2 and AgBe_std not yet']};
function parkExt(){ const x=$('extCard'); if(x.parentElement.id==='detail'){ x.style.display='none'; $('rmain').appendChild(x); } }
function openStage(k){ document.querySelectorAll('.sc').forEach(c=>c.classList.toggle('sel',c.id==='stg-'+k)); parkExt();
  if(k==='next'&&extOn()){ const x=$('extCard'); $('detail').innerHTML=''; $('detail').appendChild(x); x.style.display=''; return; }
  if(STD[k]){ const [app,txt]=STD[k]; $('detail').innerHTML=`<div class="card"><div class="card-hd">${esc($('stg-'+k).querySelector('.sc-l').textContent)}: latest <button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="openTab('${app}')">Open ${esc(nameOf(app))} ↗</button></div><div class="sub2">${esc(txt)}</div></div>`; return; }
  const app=STAGE_APP[k], d=$('detail');
  if(k==='subtracted'){ d.innerHTML=SUBV; const v=d.querySelector('.stagev'); v.style.display='block';
    v.querySelectorAll('a[onclick^="openRecipe"]').forEach(a=>{}); v.querySelectorAll('button[onclick^="openApp"]').forEach(b=>b.setAttribute('onclick',"openTab('subtraction')")); return; }
  const last={frames:'Run4_r014: 10 frames at 02:58 (Simulation)',reduced:'10 curves from Run4_r014, mask RT_SAXS_mask_03, bstop',averaged:'Run4_r014: 10 frames averaged at 02:59',
    graded:'Run4_r013: Good (0.94) · r005 NeedsReview (transmission drop)',fitted:'Run4_r013: sphere, D 8.03 nm, PDI 0.07, confidence 0.93',next:'Run4_r014: T 239 °C, F_tot 80 µL/min, chosen by GP + EI'}[k];
  d.innerHTML=`<div class="card"><div class="card-hd">${esc(STAGES.find(x=>x[0]===k)[1])}: latest <button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="openTab('${app}')">Open ${esc(nameOf(app))} ↗</button></div><div class="sub2">${esc(last)}</div></div>`; }
function openRecipe(rid){ go('recipe'); $('tabTitle').textContent='Run4_'+rid;
  document.querySelectorAll('.rv .recv').forEach(e=>e.style.display = e.id==='recipe-'+rid?'block':'none'); }
function openApp(s){ openTab(s); }
function openSample(n){ go('recipe'); $('tabTitle').textContent=n;
  document.querySelectorAll('.rv .recv').forEach(e=>e.style.display = e.id==='sample-'+n?'block':'none'); }
function setStage(k,cls,txt){ if(cls==='warnst'){ cls='live'; } const c=$('stg-'+k), sel=c.classList.contains('sel'); c.className='sc'+(cls?' '+cls:'')+(sel?' sel':''); $('st-'+k).textContent=txt; }
// Standard and Learn: what you do in each app, and where you are (status: done | turn | next | later)
const STDDO={calibration:'Fit the AgBe rings to make the .poni; draw the mask',reduction:'Check the mask and normalisation, press Reduce all',
  average:'Look at the frames, drop outliers, average each sample',subtraction:'Pick the background, check the scale, subtract',
  quality:'Look at the flagged profiles: accept or reject',analysis:'Guinier, Porod, Kratky, p(r) and a model fit, per sample'};
const STDST={standard:{calibration:['done','poni/atT_SAXS.poni · mask RT_SAXS_mask_03'],reduction:['done','50 curves'],average:['done','5 profiles'],
   subtraction:['done','5 subtracted'],quality:['turn','Pd_B2 needs a look'],analysis:['next','3 of 5 analysed']},
  learn:{calibration:['done','poni/atT_SAXS.poni'],reduction:['next','Guinier is with you on this step'],average:['later',''],subtraction:['later',''],quality:['later',''],analysis:['later','']}};
function renderStdSteps(){ const st=STDST[path[0]]||STDST.standard;
  $('stdSteps').innerHTML=path[4].filter(a=>STDDO[a]).map(a=>{ const [c,t]=st[a]||(bUse&&Object.keys(bUse).length?['done','existing data']:['next','']);
    const lab={done:'Done',turn:'Your turn',next:'Next',later:'Later'}[c];
    return `<li class="${c}"><span class="sn">${esc(nameOf(a))}</span><span class="sd">${esc(STDDO[a])}</span>
      <span class="ss" style="grid-column:2">${lab}${t?' · '+esc(t):''}</span>
      <button class="btn ${c==='next'||c==='turn'?'btn-accent':'btn-ghost'} btn-sm so" onclick="openTab('${a}')">Open ${esc(nameOf(a))} ↗</button></li>`; }).join(''); }
function skipStages(){ if(path[0]!=='custom') return;
  const SA={s_raw:'reduction',s_red:'reduction',s_avg:'average',s_sub:'subtraction',s_grd:'quality',s_ana:'analysis'};
  Object.entries(SA).forEach(([k,a])=>{ if(path[4].includes(a)) return; const c=$('stg-'+k); if(!c) return;
    c.className='sc skip'; $('st-'+k).textContent = bUse[BSTEPS.find(x=>x[1]===a)?.[0]]?'existing data':'not in this workflow'; }); }
function startStrip(){ if(timer){ clearInterval(timer); timer=null; } needs=[]; renderNeeds(); parkExt(); $('detail').innerHTML='';
  const auto=isAuto();
  const n={frames:130,reduced:130,averaged:13,subtracted:13,graded:13,fitted:13,next:14}; let t=0; stalled=false;
  if(!auto){ const v={s_raw:50,s_red:50,s_avg:5,s_sub:5,s_grd:5,s_ana:3}, tx={s_raw:'5 samples, 10 frames each',s_red:'all done',s_avg:'all done',s_sub:'all done',s_grd:'4 Good, 1 NeedsReview',s_ana:'3 of 5'};
    Object.keys(v).forEach(k=>{ $('cnt-'+k).textContent=String(v[k]); setStage(k, k==='s_grd'?'warnst':(k==='s_ana'?'':'live'), tx[k]); });
    $('loopLine').textContent = path[0]==='learn' ? 'Guinier walks you through each step' : 'Watching 2D/ for new frames';
    needsAdd('held','Pd_B2 needs a look','Graded NeedsReview: background scale 1.31, transmission dropped mid-shot. Check the subtraction before analysing it.',[['Open Quality Gate','quality']]);
    needsAdd('draft','2 samples not analysed yet','Pd_B2 (after the check) and AgBe_std (a calibrant, usually skipped).',[['Open Data Analysis','analysis']]);
    skipStages(); renderStdSteps(); return; }
  const put=()=>STAGES.forEach(([k])=>$('cnt-'+k).textContent=String(n[k]));
  put(); STAGES.forEach(([k])=>setStage(k,'live','just now')); $('loopLine').textContent='Loop running · 13 of 30 · last profile 40 s ago';
  needsAdd('held','Run3_r011 is held','Fitted as a cylinder, not a sphere: accept it, or leave it out of the search.',[['Open in Analyser','designloop']]);
  needsAdd('draft','2 drafted fitter notes','From your Right / Wrong-model calls; used only after you approve them.',[['Review','designloop']]);
  timer=setInterval(()=>{ t++; n.frames+=10; n.reduced=n.frames; if(t%2===0) n.averaged++;
    if(!stalled&&!extStall){ n.subtracted=n.averaged; n.graded=n.subtracted; n.fitted=n.graded; n.next=n.fitted+1; }
    put();
    if(t===4&&!stalled&&!extOn()){ stalled=true; setStage('subtracted','stall','stalled 6 min'); ['graded','fitted','next'].forEach(k=>setStage(k,'','waiting'));
      $('chip-subtraction').className='chip bad'; $('loopLine').textContent='Loop waiting: Background Subtraction stopped';
      needsAdd('alert','Background Subtraction stopped','No subtracted profile for 6 min. Nothing is lost: the averaged profile of r014 is waiting.',[['Restart it','__fix__'],['Open it','subtraction']]);
      dock('<b>⚠ Background Subtraction stopped</b> at 02:58: its process exited after the hub restarted (it lost the event bus). The averaged profile of r014 is waiting; the reactor is idling between recipes.<br><button class="btn btn-accent" style="margin-top:6px" onclick="fixStall()">Restart it (approve)</button>','alert'); }
  },1300); }
function fixStall(){ if(!stalled) return; stalled=false; $('chip-subtraction').className='chip run';
  ['subtracted','graded','fitted','next'].forEach(k=>setStage(k,'live','just now'));
  $('loopLine').textContent='Loop running · 14 of 30'; needs=needs.filter(x=>x[0]!=='alert'); renderNeeds();
  dock('Restarted Background Subtraction with the same keywords; r014 is subtracted and the loop goes on. 7 minutes lost.'); }
function needsAdd(kind,t,d,acts){ needs.push([kind,t,d,acts]); renderNeeds(); }
function renderNeeds(){ $('needN').textContent=needs.length||'';  $('needsCard').classList.toggle('empty',!needs.length); const n=$('inboxN'); n.textContent=needs.length; n.style.display=needs.length?'inline-flex':'none';
  $('needs').innerHTML=needs.map(([k,t,d,acts],i)=>`<div class="need ${k}"><b>${k==='alert'?'⚠ ':''}${esc(t)}</b><span class="sub2">${esc(d)}</span><div class="row">${acts.map(([l,a])=>`<button class="btn btn-ghost btn-sm" onclick="${a==='__fix__'?'fixStall()':a.startsWith('js:')?a.slice(3)+'()':`openTab('${a}')`}">${esc(l)}${a==='__fix__'||a.startsWith('js:')?'':' ↗'}</button>`).join('')}<button class="btn btn-ghost btn-sm" onclick="needs.splice(${i},1);renderNeeds()">Dismiss</button></div></div>`).join('')
   || '<div class="sub2">Nothing waiting for you.</div>'; }
function toggleInbox(){ go('work'); $('needs').scrollIntoView({behavior:'smooth',block:'center'}); }
function stopAll(){ if(timer){ clearInterval(timer); timer=null; } STAGES.forEach(([k])=>setStage(k,'','stopped'));
  $('loopLine').textContent='Stopped by you: campaign paused, pumps stopped and flushing';
  dock('<b>Stop everything</b>: campaign paused, pumps stopped and flushing, shutter closed. Always allowed.'); }
renderNeeds();
"""


def build(out: Path | None = None) -> Path:
    src = (TPL / "index.html").read_text()
    head = src[:src.index("</head>")]
    t0, t1 = src.index('<header class="topbar">'), src.index("</header>") + len("</header>")
    top = src[t0:t1]
    extra = (f'<span class="extras"><span class="pathpill" id="topPath" style="display:none" title="Back to what is running" onclick="path&&returnTo(path[0])"></span>'
             f'<button class="btn inbox-btn" onclick="toggleInbox()" title="What needs you">{_ico("swaxs-ui-bell")} Needs you <span class="inbox-n" id="inboxN"></span></button>'
             f'<button class="btn" id="guinBtn" onclick="toggleDock()" title="Show or hide Guinier">{_ico("swaxs-guinier-ai")} Guinier</button>')
    extra += '</span>'
    # the original hub top bar, unchanged; the new controls are added after it, before the theme toggle
    assert '<button class="theme-toggle"' in top
    top = top.replace('<button class="theme-toggle"', extra + '<button class="theme-toggle"', 1)
    top = top.replace("No project selected. Click to choose.", "Pd_Oct30")
    top = top.replace('<div class="topbar-logo">', '<div class="topbar-logo" onclick="goHome()" title="Home">', 1)
    data = {"paths": json.dumps(PATHS), "steps": json.dumps(STEPS), "stages": json.dumps(STAGES),
            "ports": json.dumps(PORTS), "stageapp": json.dumps(STAGE_APP),
            "overlay": json.dumps(overlay_svg()), "overlaystd": json.dumps(overlay_std_svg()), "subv": json.dumps(stage_views())}
    body = SCRIPT3
    for k, v in data.items():
        body = body.replace("%%(%s)s" % k, v)
    sv = setup_view().replace("The hub still starts, watches and stops them; you never see ports or tabs.",
                              "The hub starts, watches and stops them. Each opens in its own tab when you need it, as today.")
    page = (head + f"<style>{CSS3}</style></head>\n<body class=\"swaxs-shell\">\n"
            '{% include "_icon_sprite.svg" %}\n{% include "_icon_helpers.html" %}\n'
            + top + '<div class="inbox" id="inbox"></div><div class="vwrap">' + front_door() + build_view() + sv + control_room()
            + "</div><script>" + body + "</script></body></html>\n")
    out = out or OUT
    out.write_text(_inline(page), encoding="utf-8")
    return out


if __name__ == "__main__":
    p = build(OUT)
    print(p.relative_to(ROOT), p.stat().st_size // 1024, "KB")
