#!/usr/bin/env python3
"""
docs/mockups/build_platform_mockup_v1.py: a friendlier front door for the whole
platform (brainstorm, October 2026). Clickable and scripted: nothing starts,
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

    python docs/mockups/build_platform_mockup_v1.py  →  docs/mockups/platform_mockup_v1.html
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / "hub" / "templates"
OUT = Path(__file__).with_name("platform_mockup_v1.html")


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
    side = "".join(
        f'<button class="nav-btn step" data-step="{s}" onclick="openApp(\'{s}\')"><span class="nav-icon">{_ico(i)}</span>'
        f'<span class="nb-t">{_esc(n)}{f"<span class=nb-d>was {_esc(o)}</span>" if o else ""}</span><span class="sdot" id="dot-{s}"></span></button>'
        for s, n, o, i in STEPS)
    stages = "".join(f'<div class="stage" id="stg-{k}"><b id="cnt-{k}">0</b><span>{_esc(l)}</span></div>'
                     + ('<span class="arr">→</span>' if k != "next" else "") for k, l in STAGES)
    return f'''<section class="view" id="view-work"><div class="work">
  <nav class="wcol"><div class="nav-section-label" id="pathLabel">Pipeline</div>{side}
    <div class="nav-hint" id="pathHint"></div>
    <div class="wfoot"><button class="btn stopall" onclick="stopAll()">{_ico("swaxs-ui-stop-all")} Stop everything</button>
      <button class="btn btn-ghost" onclick="go('home')" style="width:100%;justify-content:center;margin-top:6px">Change what I am doing</button></div></nav>
  <div class="wmain">
    <div class="strip" id="strip">{stages}</div>
    <div class="pane card" id="pane"></div>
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
.pathpill{font-size:13px;font-weight:700;padding:3px 10px;border-radius:999px;border:1px solid var(--accent);color:var(--accent-text,var(--accent));white-space:nowrap}
"""


SCRIPT = r"""
const PATHS=%(paths)s, STEPS=%(steps)s, STAGES=%(stages)s, PANES=%(panes)s;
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
function openApp(s){ document.querySelectorAll('.step').forEach(b=>b.classList.toggle('active',b.dataset.step===s));
  const st=STEPS.find(x=>x[0]===s), P=PANES[s];
  if(!path[4].includes(s)){ path[4].push(s); $('dot-'+s).className='sdot run';
    document.querySelector('[data-step="'+s+'"]').classList.remove('off'); dock(`Started <b>${esc(st[1])}</b> for you (added to this session).`); }
  $('pane').innerHTML=`<h3><svg class="ico"><use href="#${st[3]}"/></svg> ${esc(st[1])}${st[2]?'<span class="lvtag">was '+esc(st[2])+'</span>':''}</h3>
    <div class="sub2">The real app opens here, inside the same window. Settings shown for: <b>${esc(LEVELS.find(x=>x[0]===level)[1])}</b>${level==='student'?' (advanced ones hidden)':''}.</div>
    <div class="set">${P[0].map(([k,v,adv])=>`<span class="k ${adv?'adv':''}">${esc(k)}${adv?'<span class="lvtag">advanced</span>':''}</span><span class="${adv?'adv':''}">${esc(v)}</span>`).join('')}</div>
    <div class="embed">[ ${esc(st[1])}'s page: plots, tables and controls, as today ]</div>`;
  $('pane').classList.toggle('hide-adv', level==='student');
  $('dockCtx').textContent='· '+st[1];
  $('dockMsgs').innerHTML='';
  dock(path[0]==='learn'?`<b>${esc(st[1])}</b>: ${esc(learnLine(s))}`:`Ask me about <b>${esc(st[1])}</b>, or tell me what to do.`);
  const q=document.createElement('div'); q.className='qs';
  q.innerHTML=P[1].map(([qq],i)=>`<button class="q" data-i="${i}">${esc(qq)}</button>`).join('');
  q.querySelectorAll('.q').forEach(b=>b.onclick=()=>{ const [qq,a]=P[1][+b.dataset.i]; dock(esc(qq),'me'); setTimeout(()=>dock(esc(a)),400); });
  $('dockMsgs').appendChild(q); }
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
            "panes": json.dumps(PANES, ensure_ascii=False)}
    body = SCRIPT
    for k, v in data.items():
        body = body.replace("%%(%s)s" % k, v)
    page = (head + f"<style>{CSS}</style></head>\n<body class=\"swaxs-shell\">\n"
            '{% include "_icon_sprite.svg" %}\n{% include "_icon_helpers.html" %}\n'
            + top + '<div class="inbox" id="inbox"></div><div class="vwrap">' + front_door() + setup_view() + work_view()
            + "</div><script>" + body + "</script></body></html>\n")
    out = out or OUT
    out.write_text(_inline(page), encoding="utf-8")
    return out


if __name__ == "__main__":
    p = build(OUT)
    print(p.relative_to(ROOT), p.stat().st_size // 1024, "KB")
