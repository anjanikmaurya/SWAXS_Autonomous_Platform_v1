#!/usr/bin/env python3
"""
docs/mockups/build_platform_mockup_v2.py: a friendlier front door for the whole
platform (brainstorm, October 2026). v2: the REAL app pages open in the middle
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

    python docs/mockups/build_platform_mockup_v2.py  →  docs/mockups/platform_mockup_v2.html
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
OUT = Path(__file__).with_name("platform_mockup_v2.html")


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
  <h2 class="hello">What do you want to do?</h2>
  <div class="sub2">Pick a way in. Only the apps it needs are started, in the right order.</div>
  <div class="ways">{cards}</div>
  <div class="sec-h">Your presets</div><div class="presets">{presets}
    <button class="preset ghost" onclick="alert('Mockup: saves the current setup as a preset.')"><b>+ Save the current setup</b><span>folders, target, methods, knowledge base</span></button></div>
  <div class="sec-h">Recent projects</div>
  <div class="recent"><span>{_ico("swaxs-ui-folder")} Pd_Oct30 <i>yesterday · campaign Run3 converged</i></span>
    <span>{_ico("swaxs-ui-folder")} AgBe_cal_Oct28 <i>calibration</i></span></div>
  <div class="launcher">{_ico("swaxs-ui-mark")}<div><b>Desktop launcher (idea)</b><div class="sub2">One icon on the Mac or Windows desktop starts the platform and opens this page; no terminal.</div></div></div>
</section>'''


def setup_view() -> str:
    return f'''<section class="view" id="view-setup">
  <button class="back" onclick="go('home')">← Back</button>
  <h2 class="hello" id="setupTitle">Setup check</h2>
  <div class="sub2" id="setupSub"></div>
  <div class="setup-grid">
    <div class="card"><div class="card-hd">{_ico("swaxs-ui-pass")} Before anything starts</div><ul class="checks" id="checks"></ul></div>
    <div class="card"><div class="card-hd">{_ico("swaxs-ui-ports")} Apps this starts, in order</div><ol class="bundle" id="bundle"></ol>
      <div class="sub2">The hub still starts, watches and stops them; you never see ports or tabs.</div>
      <div class="sec-h" style="margin-top:12px">Who is using it</div>
      <div class="levels" id="levelPick"></div>
      <div class="sub2">Student shows the essential settings, Scientist adds the advanced ones, Beamline staff adds hardware and SPEC.</div>
      <button class="btn btn-accent bigstart" id="startBtn" onclick="startWork()">{_ico("swaxs-ui-start")} Start</button>
    </div>
  </div>
</section>'''


def work_view() -> str:
    runs = "".join(f'<button class="nav-btn rec" data-rec="{r[0]}" onclick="openRecipe(\'{r[0]}\')">'
                   f'<span class="nb-t">Run4_{r[0]}<span class="nb-d">D {r[6]:.2f} nm · PDI {r[7]:.2f}</span></span></button>'
                   for r in RUN[::-1][:5])
    views = stage_views() + "".join(recipe_view(r[0]) for r in RUN)
    side = "".join(
        f'<button class="nav-btn step" data-step="{s}" onclick="openApp(\'{s}\')"><span class="nav-icon">{_ico(i)}</span>'
        f'<span class="nb-t">{_esc(n)}{f"<span class=nb-d>was {_esc(o)}</span>" if o else ""}</span><span class="sdot" id="dot-{s}"></span></button>'
        for s, n, o, i in STEPS)
    stages = "".join(f'<button class="stage" id="stg-{k}" onclick="openStage(\'{k}\')" title="Open this run\'s {_esc(l).lower()} data"><b id="cnt-{k}">0</b><span>{_esc(l)}</span></button>'
                     + ('<span class="arr">→</span>' if k != "next" else "") for k, l in STAGES)
    return f'''<section class="view" id="view-work"><div class="work">
  <nav class="wcol"><div class="nav-section-label" id="pathLabel">Pipeline</div>{side}
    <div class="nav-hint" id="pathHint"></div>
    <div class="nav-section-label">This run · Run4</div>
    {runs}
    <button class="nav-btn rec" onclick="openStage('subtracted')"><span class="nb-t">All 13 profiles →</span></button>
    <div class="wfoot"><button class="btn stopall" onclick="stopAll()">{_ico("swaxs-ui-stop-all")} Stop everything</button>
      <button class="btn btn-ghost" onclick="go('home')" style="width:100%;justify-content:center;margin-top:6px">Change what I am doing</button></div></nav>
  <div class="wmain">
    <div class="strip" id="strip">{stages}</div>
    <div class="panewrap" id="panewrap"><div class="panehd" id="paneHd"></div>
      <div class="subtabs" id="subTabs"></div>
      <iframe id="appFrame" title="app page" sandbox="allow-scripts allow-same-origin"></iframe></div>
    {views}
  </div>
  <aside class="dock" id="dock">
    <div class="dock-hd"><img src="" alt="" class="gface">{_ico("swaxs-guinier-ai")} <b>Guinier</b><span class="sub2" id="dockCtx"></span>
      <button class="x" onclick="toggleDock()" title="Hide">×</button></div>
    <div class="dock-msgs" id="dockMsgs"></div>
    <div class="dock-in"><input placeholder="Ask about this step, or say what to do…"><button class="btn btn-accent">↑</button></div>
  </aside>
</div></section>'''


CSS = r"""
html body.swaxs-shell{overflow:hidden}
.vwrap{flex:1;min-height:0;overflow:auto}
.view{display:none;padding:18px 22px}.view.active{display:block}
#view-work{padding:0;height:100%}
.hello{font-size:26px;margin:6px 0 4px}
.sub2{font-size:13px;color:var(--muted);line-height:1.45}
.sec-h{font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:22px 0 8px}
.ways{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin-top:16px}
.way{display:flex;flex-direction:column;gap:6px;text-align:left;padding:18px;border-radius:12px;border:1px solid var(--border);background:var(--surface);color:var(--text);cursor:pointer;min-height:170px}
.way:hover{border-color:var(--accent)}
.way-i .ico{width:34px;height:34px;color:var(--accent)}
.way b{font-size:18px}.way-d{font-size:14px;color:var(--muted);line-height:1.45}
.way-apps{margin-top:auto;font-size:12px;color:var(--muted)}
.presets{display:flex;gap:10px;flex-wrap:wrap}
.preset{display:flex;flex-direction:column;gap:3px;text-align:left;padding:10px 14px;border-radius:10px;border:1px solid var(--border-strong);background:var(--surface2);color:var(--text);cursor:pointer;min-width:220px}
.preset span{font-size:12.5px;color:var(--muted)}.preset.ghost{border-style:dashed;background:transparent}
.recent{display:flex;gap:18px;flex-wrap:wrap;font-size:14px}.recent span{display:inline-flex;gap:6px;align-items:center}.recent i{color:var(--muted);font-style:normal}
.launcher{display:flex;gap:12px;align-items:center;margin-top:24px;padding:12px 14px;border:1px dashed var(--border-strong);border-radius:10px;max-width:640px}
.launcher .ico{width:34px;height:34px;color:var(--accent)}
.back{background:none;border:none;color:var(--accent-text,var(--accent));cursor:pointer;font-size:14px;padding:0}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 16px;margin-bottom:14px}
.card-hd{font-weight:700;display:flex;gap:8px;align-items:center;margin-bottom:10px}
.setup-grid{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:16px;margin-top:14px}
@media (max-width:900px){.setup-grid{grid-template-columns:1fr}}
.checks{list-style:none;margin:0;padding:0}
.checks li{display:flex;gap:10px;align-items:flex-start;padding:7px 0;border-bottom:1px solid var(--border);font-size:14px}
.checks .m{width:18px;flex:none;font-weight:700}.checks .ok .m{color:var(--ok)}.checks .warn .m{color:var(--warn)}.checks .bad .m{color:var(--err)}
.checks .t{flex:1}.checks .fix{font-size:12.5px}
.bundle{margin:0 0 6px 20px;font-size:14px;line-height:1.8}
.levels{display:flex;gap:6px;flex-wrap:wrap}
.lv{padding:5px 12px;border-radius:999px;border:1px solid var(--border-strong);background:var(--surface);color:var(--text);cursor:pointer;font-size:13.5px}
.lv.on{border-color:var(--accent);color:var(--accent-text,var(--accent));font-weight:700}
.bigstart{width:100%;justify-content:center;margin-top:14px;font-size:16px;padding:10px}
.bigstart:disabled{opacity:.5}
.work{display:grid;grid-template-columns:236px minmax(0,1fr) 320px;height:calc(100vh - 64px)}
.work.nodock{grid-template-columns:236px minmax(0,1fr) 0}
.work.nodock .dock{display:none}
.wcol{background:var(--sidebar);border-right:1px solid var(--border);display:flex;flex-direction:column;overflow:auto;padding-top:6px}
.wcol .nav-btn{display:flex;align-items:center;gap:10px;width:100%;padding:10px 16px;border:none;border-left:3px solid transparent;background:transparent;color:rgba(var(--sf),.82);font-size:15.5px;text-align:left;cursor:pointer}
.wcol .nav-btn.active{background:var(--sidebar-active-bg);color:var(--sidebar-active-fg);border-left-color:var(--accent);font-weight:700}
.wcol .nav-btn.off{opacity:.38}
.wcol .nb-t{display:flex;flex-direction:column;flex:1;min-width:0}.wcol .nb-d{font-size:11.5px;font-weight:400;color:rgba(var(--sf),.55)}
.sdot{width:9px;height:9px;border-radius:50%;background:rgba(var(--sf),.25);flex:none}
.sdot.run{background:var(--ok);box-shadow:0 0 6px var(--ok)}.sdot.bad{background:var(--err);box-shadow:0 0 6px var(--err)}
.wfoot{margin-top:auto;padding:12px 16px;border-top:1px solid rgba(var(--sf),.12)}
.stopall{width:100%;justify-content:center;border-color:var(--err);color:var(--err-text,var(--err));font-weight:700}
.wmain{overflow:auto;padding:18px 22px;min-width:0}
.strip{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.stage{display:flex;flex-direction:column;align-items:center;min-width:78px;padding:6px 8px;border-radius:9px;border:1px solid var(--border);background:var(--surface)}
.stage b{font-size:18px}.stage span{font-size:11.5px;color:var(--muted)}
.stage.live{border-color:var(--ok)}.stage.stall{border-color:var(--err);background:color-mix(in srgb,var(--err) 12%,var(--surface))}
.arr{color:var(--muted)}
.pane h3{margin:0 0 4px;display:flex;gap:8px;align-items:center}
.set{display:grid;grid-template-columns:minmax(130px,220px) minmax(0,1fr);gap:8px 14px;margin-top:12px;font-size:14px}
.set .k{color:var(--muted)}.set .adv{}.hide-adv .adv{display:none}
.lvtag{font-size:11px;border:1px solid var(--border-strong);border-radius:999px;padding:0 6px;margin-left:6px;color:var(--muted)}
.embed{margin-top:14px;padding:14px;border:1px dashed var(--border-strong);border-radius:8px;color:var(--muted);font-size:13.5px}
.dock{border-left:1px solid var(--border);background:var(--surface);display:flex;flex-direction:column;min-height:0}
.dock-hd{display:flex;gap:8px;align-items:center;padding:12px 14px;border-bottom:1px solid var(--border)}
.dock-hd .gface{display:none}.dock-hd .x{margin-left:auto;background:none;border:none;color:var(--muted);font-size:20px;cursor:pointer}
.dock-msgs{flex:1;overflow:auto;padding:12px 14px;display:flex;flex-direction:column;gap:10px}
.dm{font-size:13.5px;line-height:1.5;padding:8px 10px;border-radius:9px;background:var(--surface2);border:1px solid var(--border)}
.dm.me{align-self:flex-end;background:color-mix(in srgb,var(--accent) 14%,var(--surface))}
.dm.alert{border-color:var(--err)}
.qs{display:flex;flex-direction:column;gap:6px}
.q{text-align:left;font-size:13px;padding:6px 10px;border-radius:8px;border:1px solid var(--border-strong);background:var(--surface);color:var(--text);cursor:pointer}
.dock-in{display:flex;gap:6px;padding:10px 12px;border-top:1px solid var(--border)}
.dock-in input{flex:1;background:var(--surface2);border:1px solid var(--border);border-radius:8px;padding:7px 9px;color:var(--text)}
.inbox-btn{position:relative;display:inline-flex;align-items:center;gap:6px}
.inbox-n{min-width:18px;height:18px;border-radius:9px;background:var(--err);color:#fff;font-size:11px;font-weight:700;display:none;align-items:center;justify-content:center;padding:0 5px}
.inbox{position:fixed;right:18px;top:62px;width:380px;max-height:60vh;overflow:auto;z-index:50;background:var(--surface);border:1px solid var(--border-strong);border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.35);padding:12px;display:none}
.inbox.open{display:block}
.ib{padding:8px 0;border-bottom:1px solid var(--border);font-size:13.5px}.ib b{display:block}.ib .row{display:flex;gap:6px;margin-top:5px}
.wcol .nav-section-label{padding:14px 16px 5px;font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:rgba(var(--sf),.55)}
.wcol .nav-hint{padding:8px 16px;font-size:12.5px;line-height:1.45;color:rgba(var(--sf),.65)}
@media (max-width:1100px){
  .work{grid-template-columns:200px minmax(0,1fr)}
  .work .dock{position:fixed;right:0;top:64px;bottom:0;width:min(320px,80vw);z-index:40;box-shadow:-6px 0 18px rgba(0,0,0,.35)}
  .work.nodock{grid-template-columns:200px minmax(0,1fr)}
  .stage{min-width:64px}
}

.panewrap{display:flex;flex-direction:column;height:calc(100vh - 200px);min-height:520px;border:1px solid var(--border);border-radius:10px;overflow:hidden;background:var(--surface)}
.panehd{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:8px 12px;border-bottom:1px solid var(--border);font-size:13px}
.panehd b{font-size:15px}.panehd .rob{color:var(--muted);flex:1;min-width:260px}
.subtabs{display:none;gap:4px;padding:6px 10px;border-bottom:1px solid var(--border)}
.subtabs button{font-size:13px;padding:3px 10px;border-radius:999px;border:1px solid var(--border-strong);background:var(--surface);color:var(--text);cursor:pointer}
.subtabs button.on{border-color:var(--accent);color:var(--accent-text,var(--accent));font-weight:700}
#appFrame{flex:1;width:100%;border:0;background:var(--bg)}
button.stage{cursor:pointer;color:var(--text);font:inherit}button.stage:hover{border-color:var(--accent)}
.stagev,.recv{border:1px solid var(--border);border-radius:10px;padding:14px 16px;background:var(--surface)}
.vh{display:flex;gap:12px;align-items:baseline;flex-wrap:wrap;margin-bottom:10px}.vh b{font-size:17px}
.bigres{font-weight:700;font-size:15px;margin-left:auto}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;align-items:start}
@media (max-width:1200px){.two{grid-template-columns:1fr}}
.plot{width:100%;height:auto;display:block}
.atbl{width:100%;border-collapse:collapse;font-size:13px}.atbl th,.atbl td{text-align:left;padding:4px 6px;border-bottom:1px solid var(--border)}
.okt{color:var(--ok-text,var(--ok))}.warnt{color:var(--warn-text,var(--warn))}
.tl{margin:0 0 0 18px;font-size:13.5px;line-height:1.55}.tl li{margin:4px 0}.tl .tt{font-family:var(--mono);color:var(--muted);margin-right:6px}
.chk{list-style:none;margin:0;padding:0;font-size:13.5px}.chk li{margin:3px 0}.chk .y::before{content:"✓ ";color:var(--ok)}
.prov{font-size:12.5px;border-collapse:collapse;width:100%}.prov td{padding:3px 6px;border-bottom:1px solid var(--border);vertical-align:top}.prov td:first-child{color:var(--muted);white-space:nowrap}
.wcol .rec{padding:6px 16px}.wcol .rec .nb-t{font-size:13.5px}
.dm svg{background:var(--surface);border-radius:6px}
.pathpill{font-size:13px;font-weight:700;padding:3px 10px;border-radius:999px;border:1px solid var(--accent);color:var(--accent-text,var(--accent));white-space:nowrap}
"""


SCRIPT = r"""
const PATHS=%(paths)s, STEPS=%(steps)s, STAGES=%(stages)s, PANES=%(panes)s, APP_OF=%(appof)s, PORT_OF=%(portof)s;
const OVERLAY=%(overlay)s;
function pageOf(app){ const t=document.getElementById('page-'+app); return t?t.textContent.replace(/<\\\/script/g,'</script'):'<p>missing</p>'; }
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;');
let path=null, level='scientist', timer=null, stalled=false, inbox=[];
const LEVELS=[['student','Student'],['scientist','Scientist'],['staff','Beamline staff']];
function go(v){ document.querySelectorAll('.view').forEach(x=>x.classList.toggle('active',x.id==='view-'+v));
  if(v!=='work'&&timer){ clearInterval(timer); timer=null; } }
function choose(p, preset){ path=PATHS.find(x=>x[0]===p);
  $('setupTitle').textContent=path[1]+(preset?' · '+preset:'');
  $('setupSub').textContent=path[3];
  const sim=p==='rehearse', auto=p==='autonomous'||sim;
  const C=[['ok','Project folder','Pd_Oct30 · 210 GB free'],
   ['ok','config.yml','SWAXS, 12 keV, normalisation bstop'],
   ['ok','Calibration','poni/atT_SAXS.poni, distance 3.02 m'],
   [p==='learn'?'bad':'ok','Mask', p==='learn'?'no mask yet: <a href="#" onclick="fixMask(this);return false" class="fix">make one in Calibration (2 min)</a>':'RT_SAXS_mask_03.edf']];
  if(auto){ C.push(['ok','Conditions folder','the design loop and the reactor use the same folder']);
            C.push([sim?'ok':'warn','Reactor mode', sim?'Simulation: no reagent, no beam':'REAL rig: the beamline staff must agree; checks below run first']);
            C.push(['ok','Knowledge base','Pd nanoparticles v6 matches chemistry.yml']);
            C.push(['warn','AI login','found, not tested yet: <a href="#" class="fix" onclick="this.parentElement.parentElement.className=\'ok\';this.parentElement.parentElement.querySelector(\'.m\').textContent=\'✓\';this.parentElement.innerHTML=\'connected (Sonnet 4.6, 0.8 s)\';return false">test now</a>']); }
  $('checks').innerHTML=C.map(([c,k,t])=>`<li class="${c}"><span class="m">${c==='ok'?'✓':c==='warn'?'!':'✕'}</span><span class="t"><b>${esc(k)}</b><br><span class="sub2">${t}</span></span></li>`).join('');
  $('bundle').innerHTML=path[4].map(s=>{ const st=STEPS.find(x=>x[0]===s); return `<li>${esc(st[1])}${st[2]?' <span class="sub2">(was '+esc(st[2])+')</span>':''}</li>`; }).join('')+'<li>Guinier, docked on every page</li>';
  $('levelPick').innerHTML=LEVELS.map(([k,l])=>`<button class="lv ${k===level?'on':''}" onclick="setLevel('${k}')">${l}</button>`).join('');
  $('startBtn').disabled = C.some(x=>x[0]==='bad');
  $('startBtn').title = $('startBtn').disabled ? 'Fix the red items first' : '';
  go('setup'); }
function fixMask(a){ const li=a.closest('li'); li.className='ok'; li.querySelector('.m').textContent='✓';
  a.parentElement.innerHTML='mask_SAXS_01.edf made (beamstop and dead pixels)'; $('startBtn').disabled=false; }
function setLevel(k){ level=k; document.querySelectorAll('.lv').forEach(b=>b.classList.toggle('on',b.textContent===LEVELS.find(x=>x[0]===k)[1]));
  const p=$('pane'); if(p) p.classList.toggle('hide-adv', level==='student'); }
function startWork(){ go('work'); $('pathLabel').textContent=path[1];
  $('pathHint').textContent = path[0]==='learn' ? 'Guinier explains each step and checks your files before you move on.' : 'Greyed steps are not part of this path; click one to add it.';
  document.querySelectorAll('.step').forEach(b=>{ const on=path[4].includes(b.dataset.step); b.classList.toggle('off',!on);
    $('dot-'+b.dataset.step).className='sdot'+(on?' run':''); });
  $('topPath').textContent=path[1]; $('topPath').style.display='';
  openApp(path[4][0]==='calibration'&&path[0]!=='learn'?'reduction':path[4][0]);
  if(window.innerWidth<1100) document.querySelector('.work').classList.add('nodock');   // the dock opens over the page
  startStrip(); }
function showOnly(id){ ['panewrap','stage-subtracted'].concat([...document.querySelectorAll('.recv')].map(e=>e.id)).forEach(x=>{ const e=$(x); if(e) e.style.display = x===id?(x==='panewrap'?'flex':'block'):'none'; }); }
function loadApp(app){ $('appFrame').srcdoc=pageOf(app); }
function openApp(s){ document.querySelectorAll('.step').forEach(b=>b.classList.toggle('active',b.dataset.step===s));
  document.querySelectorAll('.rec').forEach(b=>b.classList.remove('active'));
  const st=STEPS.find(x=>x[0]===s), P=PANES[s], app=APP_OF[s];
  if(!path[4].includes(s)){ path[4].push(s); $('dot-'+s).className='sdot run';
    document.querySelector('[data-step="'+s+'"]').classList.remove('off'); dock(`Started <b>${esc(st[1])}</b> for you (added to this session).`); }
  showOnly('panewrap');
  $('paneHd').innerHTML=`<b>${esc(st[1])}</b><span class="rob" title="Its own top bar is hidden here: the front page has the project, operator and theme. If this window closes, the app and the loop keep going, and localhost:${PORT_OF[app]} still opens it.">Real app page · port ${PORT_OF[app]} · keeps running if this window closes</span><button class="btn btn-ghost btn-sm" onclick="alert('Opens localhost:${PORT_OF[app]} in its own tab')">Open on its own ↗</button>`;
  const tabs=$('subTabs');
  if(s==='subtraction'){ tabs.style.display='flex'; tabs.innerHTML='<button class="on" data-a="background">Background subtraction</button><button data-a="quality">Quality grading</button>';
    tabs.querySelectorAll('button').forEach(b=>b.onclick=()=>{ tabs.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b)); loadApp(b.dataset.a); }); }
  else { tabs.style.display='none'; tabs.innerHTML=''; }
  loadApp(app);
  $('dockCtx').textContent='· '+st[1];
  $('dockMsgs').innerHTML='';
  dock(path[0]==='learn'?`<b>${esc(st[1])}</b>: ${esc(learnLine(s))}`:`Ask me about <b>${esc(st[1])}</b>, or tell me what to do. What you change here and what I change go to the same settings, in this page.`);
  const q=document.createElement('div'); q.className='qs';
  const Qs=P[1].concat([['Overlay r010 to r013', '__overlay__']]);
  q.innerHTML=Qs.map(([qq],i)=>`<button class="q" data-i="${i}">${esc(qq)}</button>`).join('');
  q.querySelectorAll('.q').forEach(b=>b.onclick=()=>{ const [qq,a]=Qs[+b.dataset.i]; dock(esc(qq),'me');
    setTimeout(()=>dock(a==='__overlay__' ? OVERLAY+'<div class="sub2">Subtracted profiles of Run4, log-log. <a href="#" onclick="openStage(\'subtracted\');return false">Open in Subtraction</a></div>' : esc(a)),400); });
  $('dockMsgs').appendChild(q); }
const STAGE_APP={frames:'synthesis',reduced:'reduction',averaged:'average',graded:'subtraction',fitted:'designloop',next:'designloop'};
function openStage(k){ if(k!=='subtracted'){ openApp(STAGE_APP[k]); return; }
  document.querySelectorAll('.step').forEach(b=>b.classList.toggle('active',b.dataset.step==='subtraction'));
  showOnly('stage-subtracted'); $('dockCtx').textContent='· Subtracted, Run4'; }
function openRecipe(rid){ document.querySelectorAll('.step').forEach(b=>b.classList.remove('active'));
  document.querySelectorAll('.rec').forEach(b=>b.classList.toggle('active',b.dataset.rec===rid));
  showOnly('recipe-'+rid); $('dockCtx').textContent='· Run4_'+rid;
  $('dockMsgs').innerHTML=''; dock(`Everything about <b>Run4_${rid}</b> in one place: the curves, each app's step, the checks and the settings that produced the number. Click an app name to open it there.`); }
function learnLine(s){ return ({calibration:'turns detector pixels into q. You need it once per detector setup.',reduction:'turns each 2D image into a 1D curve I(q).',average:'averages the frames of one shot, to beat the noise.',subtraction:'removes the solvent and capillary, and grades each curve.',analysis:'reads size and shape from the curve: Guinier, Porod, a model fit.',designloop:'picks the next recipe from what has been measured.',synthesis:'makes the recipe and takes the X-ray shots.',watch:'keeps an eye on the loop and tells you if something stops.'})[s]||''; }
function dock(h,who){ const d=document.createElement('div'); d.className='dm'+(who?' '+who:''); d.innerHTML=h; $('dockMsgs').appendChild(d); $('dockMsgs').scrollTop=1e9; return d; }
function toggleDock(){ document.querySelector('.work').classList.toggle('nodock'); }
function startStrip(){ const auto=path[0]==='autonomous'||path[0]==='rehearse';
  const n={frames:0,reduced:0,averaged:0,subtracted:0,graded:0,fitted:0,next:0}; let t=0; stalled=false;
  STAGES.forEach(([k])=>{ $('stg-'+k).className='stage'; $('cnt-'+k).textContent='0'; });
  if(!auto){ STAGES.forEach(([k],i)=>{ if(i<6){ $('cnt-'+k).textContent=String([124,124,12,12,12,3][i]); $('stg-'+k).className='stage live'; } }); $('cnt-next').textContent='-'; return; }
  timer=setInterval(()=>{ t++;
    n.frames+=10; n.reduced=n.frames; n.averaged=Math.floor(n.frames/10);
    if(!stalled){ n.subtracted=n.averaged; n.graded=n.subtracted; n.fitted=n.graded; n.next=n.fitted+1; }
    STAGES.forEach(([k])=>{ $('cnt-'+k).textContent=String(n[k]); if(!stalled) $('stg-'+k).className='stage live'; });
    if(t===5 && !stalled){ stalled=true; $('stg-subtracted').className='stage stall'; $('dot-subtraction').className='sdot bad';
      ['graded','fitted','next'].forEach(k=>$('stg-'+k).className='stage');
      addInbox('alert','Subtraction stalled','No subtracted profile for 6 min; Background Subtraction is not answering. Guinier has a fix.');
      const d=dock('<b>⚠ Subtraction stalled.</b> The app exited at 02:08 after the hub restarted (it lost the event bus). The averaged profile for r005 is waiting; nothing is lost.<br><button class="btn btn-accent" style="margin-top:6px" onclick="fixStall(this)">Restart it (approve)</button>','alert'); }
  },1300);
  addInbox('held','Run3_r011 is held','Fitted as a cylinder, not a sphere. Accept it or leave it.');
  addInbox('draft','2 drafted fitter notes','From your Right / Wrong-model calls. Approve them in Knowledge.');
}
function fixStall(b){ b.disabled=true; b.textContent='Approved'; stalled=false; $('dot-subtraction').className='sdot run';
  dock('Restarted Background Subtraction with the same keywords. r005 is being subtracted; the loop goes on.'); inbox=inbox.filter(x=>x[0]!=='alert'); renderInbox(); }
function addInbox(kind,t,d){ inbox.push([kind,t,d]); renderInbox(); }
function renderInbox(){ const n=$('inboxN'); n.textContent=inbox.length; n.style.display=inbox.length?'inline-flex':'none';
  $('inbox').innerHTML='<b>Inbox</b><div class="sub2">Alerts, held results, drafts and approvals from every app, in one place.</div>'
   +(inbox.map(([k,t,d])=>`<div class="ib"><b>${k==='alert'?'⚠ ':''}${esc(t)}</b>${esc(d)}<div class="row"><button class="btn btn-ghost btn-sm" onclick="this.closest('.ib').remove()">Open</button><button class="btn btn-ghost btn-sm" onclick="this.closest('.ib').remove()">Dismiss</button></div></div>`).join('')||'<div class="sub2" style="margin-top:8px">Nothing waiting.</div>'); }
function toggleInbox(){ $('inbox').classList.toggle('open'); }
function stopAll(){ if(timer){ clearInterval(timer); timer=null; } document.querySelectorAll('.sdot').forEach(d=>{ if(d.classList.contains('run')) d.className='sdot'; });
  dock('<b>Stop everything</b>: campaign paused, pumps stopped and flushing, shutter closed. Always allowed.'); }
renderInbox();
"""


def build(out: Path | None = None) -> Path:
    src = (TPL / "index.html").read_text()
    head = src[:src.index("</head>")]
    t0, t1 = src.index('<header class="topbar">'), src.index("</header>") + len("</header>")
    top = src[t0:t1]
    extra = (f'<span class="pathpill" id="topPath" style="display:none"></span>'
             f'<button class="btn inbox-btn" onclick="toggleInbox()" title="Inbox">{_ico("swaxs-ui-bell")} Inbox <span class="inbox-n" id="inboxN"></span></button>'
             f'<button class="btn" onclick="toggleDock()" title="Show or hide Guinier">{_ico("swaxs-guinier-ai")} Guinier</button>')
    top = top.replace('<div class="topbar-spacer"></div>', '<div class="topbar-spacer"></div>' + extra, 1)
    top = top.replace("No project selected. Click to choose.", "Pd_Oct30")
    data = {"paths": json.dumps(PATHS), "steps": json.dumps(STEPS), "stages": json.dumps(STAGES),
            "panes": json.dumps(PANES, ensure_ascii=False), "appof": json.dumps(APP_OF),
            "portof": json.dumps(PORT_OF), "overlay": json.dumps(overlay_svg())}
    pages = _real_pages()
    # each real page sits in an inert <script type="text/plain"> block; the frame
    # gets it as srcdoc when its step opens (one page live at a time)
    blocks = "".join('<script type="text/plain" id="page-%s">%s</script>' % (a, h.replace("</script", "<\\/script"))
                     for a, h in pages.items())
    body = SCRIPT
    for k, v in data.items():
        body = body.replace("%%(%s)s" % k, v)
    page = (head + f"<style>{CSS}</style></head>\n<body class=\"swaxs-shell\">\n"
            '{% include "_icon_sprite.svg" %}\n{% include "_icon_helpers.html" %}\n'
            + top + '<div class="inbox" id="inbox"></div><div class="vwrap">' + front_door() + setup_view() + work_view()
            + "</div>" + blocks + "<script>" + body + "</script></body></html>\n")
    out = out or OUT
    out.write_text(_inline(page), encoding="utf-8")
    return out


if __name__ == "__main__":
    p = build(OUT)
    print(p.relative_to(ROOT), p.stat().st_size // 1024, "KB")
