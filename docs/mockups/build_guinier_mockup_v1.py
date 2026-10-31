#!/usr/bin/env python3
"""
docs/mockups/build_guinier_mockup_v1.py: Guinier as the platform's agent, with
three permission modes. A clickable, scripted mockup: no AI, no app is called,
nothing runs or saves.

    Left column   MODE: Read · Read-write · Operate (what Guinier may do)
                  DEMO: five scripted scenarios
    Tabs          Chat (conversation + platform status + what this mode allows)
                  · Action log (every action, its level, who approved it)
                  · Permissions (each app's actions by level)

    Read          look at everything: status, logs, manifest, data, plots
    Read-write    data-side changes that can be undone, no hardware; each one
                  shown as a card and approved
    Operate       campaign and instruments, Simulation first; every start is
                  approved with a one-time token; stopping is always allowed

Scenarios: what happened overnight (Read) · set up the data pipeline
(Read-write) · run a closed-loop campaign (Operate) · a stalled step (fault) ·
a new SAXS user, guided step by step through the whole platform (any mode).

Uses the REAL Guinier page's styles, top bar and partials and the shared
stylesheet, so the look is the app's own.

    python docs/mockups/build_guinier_mockup_v1.py  →  docs/mockups/guinier_mockup_v1.html
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / "assistant" / "templates"
OUT = Path(__file__).with_name("guinier_mockup_v1.html")


def _ico(i: str) -> str:
    return f'<svg class="ico" aria-hidden="true"><use href="#{i}"/></svg>'


def _esc(s) -> str:
    return html.escape(str(s or ""))


def _inline(text: str) -> str:
    for name in ("_theme_boot.html", "_icon_sprite.svg", "_icon_helpers.html", "_app_mark.svg"):
        p = TPL / name
        text = text.replace('{%% include "%s" %%}' % name, p.read_text() if p.exists() else "")
    css = (ROOT / "assets" / "icons" / "swaxs-tokens.css").read_text()
    text = text.replace('<link rel="stylesheet" href="/static/swaxs-tokens.css">', f"<style>{css}</style>")
    text = text.replace('<link rel="icon" href="/app-icon">', "")
    # the offline renderers (marked, KaTeX, Plotly) are not needed here
    text = re.sub(r'<script src="/static/vendor/[^"]+"></script>\s*', "", text)
    text = re.sub(r'<link rel="stylesheet" href="/static/vendor/[^"]+">\s*', "", text)
    return text


# ── a small chart for the overnight summary: diameter per run ───────────────
def _chart_svg() -> str:
    rng = np.random.default_rng(7)
    n = 22
    d = np.r_[rng.uniform(5.2, 10.6, 10), 8 + (rng.uniform(-1, 1, 12) * np.linspace(1.6, 0.15, 12))]
    d[16] = 7.94
    w, h, x0, y0, pw, ph = 460, 170, 40, 12, 400, 125
    lo, hi = 4.5, 11.0
    X = lambda i: x0 + i * pw / (n - 1)
    Y = lambda v: y0 + ph - (v - lo) / (hi - lo) * ph
    band = f'<rect x="{x0}" y="{Y(8.6):.1f}" width="{pw}" height="{Y(7.4) - Y(8.6):.1f}" fill="var(--ok)" opacity=".13"/>'
    pts = "".join(
        f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="{5 if i == 16 else 3.2}" '
        f'fill="{"var(--ok)" if i == 16 else ("var(--muted)" if i < 10 else "var(--accent)")}"/>'
        for i, v in enumerate(d))
    line = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(d))
    ticks = "".join(f'<text x="{x0 - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" font-size="10" fill="var(--muted)">{v}</text>'
                    for v in (5, 7, 8, 9, 11))
    xt = "".join(f'<text x="{X(i):.1f}" y="{y0 + ph + 14}" text-anchor="middle" font-size="10" fill="var(--muted)">{i + 1}</text>'
                 for i in (0, 4, 9, 14, 16, 21))
    return (f'<svg class="gchart" viewBox="0 0 {w} {h}" role="img" aria-label="Diameter per run, Run3">{band}'
            f'<polyline points="{line}" fill="none" stroke="var(--border-strong)" stroke-width="1"/>{pts}{ticks}{xt}'
            f'<text x="{x0 + pw}" y="{Y(8.6) - 4:.1f}" text-anchor="end" font-size="10" fill="var(--ok-text,var(--ok))">target 8 ± 0.6 nm</text>'
            f'<text x="{x0 + pw / 2}" y="{h - 1}" text-anchor="middle" font-size="10" fill="var(--muted)">run (grey: cold start, red: GP + EI, green: in spec)</text></svg>')


MODES = [
    ("read", "Read", "swaxs-ui-eye", "Looks at everything. Changes nothing."),
    ("rw", "Read-write", "swaxs-ui-edit", "Data-side changes you approve: folders, monitors, analyses, notes. No hardware."),
    ("operate", "Operate", "swaxs-ui-mode-autonomous", "Campaign and instruments, in Simulation. Every start needs your approval; stopping never does."),
]
LEVEL = {"read": 0, "rw": 1, "operate": 2}
SCEN = [
    ("overnight", "What happened overnight?", "swaxs-ui-timer", "read"),
    ("pipeline", "Set up the data pipeline", "swaxs-ui-flow", "rw"),
    ("campaign", "Run a closed-loop campaign", "swaxs-ui-start", "operate"),
    ("fault", "A step stalls mid-run", "swaxs-ui-warning", "rw"),
    ("newuser", "New to SAXS: guide me", "swaxs-ui-info", "read"),
]

# app id, name, icon, initial status
APPS = [
    ("calibration", "Calibration", "swaxs-calibration", "idle"),
    ("reduction", "Reduction", "swaxs-reduction", "stopped"),
    ("average", "Visualisation & Average", "swaxs-visualisation", "stopped"),
    ("background", "Background Subtraction", "swaxs-subtraction", "stopped"),
    ("quality", "Quality Gate", "swaxs-quality", "running"),
    ("analysis", "Data Analysis", "swaxs-analysis", "idle"),
    ("analyzer", "Autonomous Analyser", "swaxs-autofit", "idle"),
    ("reactor", "Autonomous Synthesis", "swaxs-synthesis", "idle"),
    ("watchdog", "Autonomous Watch", "swaxs-watch", "running"),
]

# each app's actions by level (Permissions tab)
PERMS = [
    ("Hub", "status of every app, logs", "start or restart an app", ""),
    ("Calibration", "geometry, .poni files", "make a .poni from a standard", ""),
    ("Reduction", "settings, processed files", "set folders, start / stop the watcher", ""),
    ("Visualisation & Average", "profiles, plots", "set frames per average, start / stop auto-average", ""),
    ("Background Subtraction", "subtracted profiles, QC", "set keywords, start / stop auto-subtract", ""),
    ("Quality Gate", "grades, reports", "re-grade a profile, move it to Good / NeedsReview", ""),
    ("Data Analysis", "fits, results", "run Guinier, Porod, p(r), model fits", ""),
    ("Autonomous Analyser", "campaign, fits, knowledge", "judge a fit, add notes and cards", "start / pause / abort a campaign, accept a held result"),
    ("Autonomous Synthesis", "state, flows, temperature", "", "run autonomously, collect now, queue a recipe; stop and pause always allowed"),
    ("Autonomous Watch", "alerts, liveness", "acknowledge an alert", ""),
    ("Guinier itself", "memory, knowledge", "notes, quality flags, SOP drafts", ""),
]


def sidebar() -> str:
    modes = "".join(
        f'<button class="nav-btn{" active" if m == "read" else ""}" data-mode="{m}" onclick="setMode(\'{m}\')">'
        f'<span class="nav-icon">{_ico(i)}</span><span class="nb-t"><b>{_esc(l)}</b><span class="nb-d">{_esc(d)}</span></span></button>'
        for m, l, i, d in MODES)
    scen = "".join(
        f'<button class="nav-btn scen" data-scen="{s}" onclick="play(\'{s}\')"><span class="nav-icon">{_ico(i)}</span>'
        f'<span class="nb-t">{_esc(l)}<span class="lvl lv-{lv}">{dict((m, l) for m, l, _i, _d in MODES)[lv]}</span></span></button>'
        for s, l, i, lv in SCEN)
    return (f'<div id="app"><nav id="sidebar"><div class="nav-section-label">Mode</div>{modes}'
            f'<div class="nav-hint" id="modeHint"></div>'
            f'<div class="nav-section-label">Demo</div>{scen}'
            f'<div class="nav-hint">Scripted examples. Nothing here calls an app; it shows what Guinier would say and do.</div>'
            f'<div id="sidebar-foot"><div class="sim-pill">{_ico("swaxs-ui-flask")} Simulation</div>'
            f'<div class="sub2">Operate on the real rig stays off until you arm it in the hub.</div></div></nav>')


def page_chat() -> str:
    apps = "".join(
        f'<div class="ps-row" id="ps-{a}">{_ico(i)}<span class="ps-n">{_esc(n)}</span>'
        f'<span class="ps-s st-{s}">{s}</span></div>' for a, n, i, s in APPS)
    return f'''<section class="page active" id="page-chat"><div class="chat-grid">
  <div class="conv card">
    <div class="steps-bar" id="stepsBar" style="display:none"></div>
    <div class="messages" id="messages">
      <div class="msg assistant"><div class="msg-label">Guinier</div><div class="bubble">
        I am Guinier, the agent for the whole platform. In <b>Read</b> mode I look at every app and
        your data and change nothing. In <b>Read-write</b> I can set up the data side once you approve
        each change. In <b>Operate</b> I can run a campaign and the reactor, in Simulation, and every
        start waits for your click. I can always pause or stop.<br><br>
        Pick a demo on the left, or ask me something.</div></div>
    </div>
    <div class="input-area"><div class="input-row">
      <textarea id="msg" rows="1" placeholder="Ask Guinier, or tell it what to do…"></textarea>
      <button class="send-btn" title="Send (mockup)">↑</button></div>
      <div class="input-meta"><span class="input-hint">Mode: <b id="modeName">Read</b> · <span id="modeLine"></span></span></div>
    </div>
  </div>
  <div class="side">
    <div class="card"><div class="card-hd">{_ico("swaxs-ui-gauge")} Platform</div>
      <div id="psList">{apps}</div>
      <div class="ps-loop" id="psLoop">Loop: no campaign running</div>
      <button class="btn stopall" onclick="stopAll()" title="Always allowed, in every mode">{_ico("swaxs-ui-stop-all")} Stop everything</button>
      <div class="sub2">Pause the campaign and stop the pumps safely. Always allowed, never needs approval.</div>
    </div>
    <div class="card"><div class="card-hd">{_ico("swaxs-ui-lock")} In this mode Guinier</div>
      <ul class="can" id="canList"></ul></div>
  </div>
</div></section>'''


def page_log() -> str:
    return '''<section class="page" id="page-log"><div class="card">
  <div class="card-hd">Action log <span class="sub2">every action Guinier took or asked for, with its level and who approved it</span></div>
  <table class="atbl"><thead><tr><th>Time</th><th>Level</th><th>App · action</th><th>Details</th><th>Approved by</th><th>Result</th></tr></thead>
  <tbody id="logRows"><tr><td colspan="6" class="sub2">Nothing yet. Play a demo.</td></tr></tbody></table>
  <div class="sub2" style="margin-top:8px">Kept in <code>logs/agent_actions.jsonl</code> (planned). A read action is listed once per question, not per call.</div>
</div></section>'''


def page_perms() -> str:
    rows = "".join(f"<tr><td><b>{_esc(a)}</b></td><td>{_esc(r)}</td><td>{_esc(w) or '<span class=sub2>-</span>'}</td>"
                   f"<td>{_esc(o) or '<span class=sub2>-</span>'}</td></tr>" for a, r, w, o in PERMS)
    return f'''<section class="page" id="page-perms"><div class="card">
  <div class="card-hd">Permissions <span class="sub2">what each mode unlocks, app by app</span></div>
  <table class="atbl"><thead><tr><th>App</th><th><span class="lvl lv-read">Read</span></th><th><span class="lvl lv-rw">Read-write</span></th><th><span class="lvl lv-operate">Operate</span></th></tr></thead>
  <tbody>{rows}</tbody></table>
  <ul class="rules">
    <li><b>Stopping is always allowed, starting never is.</b> Guinier may pause or stop anything at any time; it never starts flow, heat or beam without your click.</li>
    <li><b>Approval is enforced by the app, not by the AI.</b> Your click creates a one-time token; the app refuses an operate action without it.</li>
    <li><b>Safety limits live in the apps.</b> Temperature and flow caps, pump windows and the search range are enforced by the reactor and the Analyser. Guinier cannot change them.</li>
    <li><b>Simulation first.</b> Operate on the real rig is off until you arm it in the hub; the beamline staff should agree first.</li>
    <li><b>Everything is logged</b>, and the AI safety net applies: a pause after repeated failures, a call budget, timeouts.</li>
  </ul>
</div></section>'''


CSS = r"""
body.swaxs-shell #main{overflow:hidden}
#sidebar .nav-btn{align-items:flex-start}
#sidebar .nb-t{display:flex;flex-direction:column;gap:2px;min-width:0}
#sidebar .nb-d{font-size:12.5px;font-weight:400;line-height:1.35;color:rgba(var(--sf),.62)}
#sidebar .scen .nb-t{flex-direction:row;flex-wrap:wrap;gap:6px;align-items:center}
.lvl{display:inline-block;font-size:11px;font-weight:700;padding:1px 7px;border-radius:999px;border:1px solid currentColor;line-height:1.5}
.lv-read{color:var(--info-text,var(--info))}.lv-rw{color:var(--warn-text,var(--warn))}.lv-operate{color:var(--err-text,var(--err))}
.sim-pill{display:inline-flex;gap:6px;align-items:center;font-weight:700;color:var(--ok-text,var(--ok));margin-bottom:4px}
.sub2{font-size:var(--fs-xs,12px);color:var(--muted);line-height:1.45}
.mwrap{flex:1;min-height:0;overflow:auto;padding:18px 22px}
.page{display:none}.page.active{display:block}
.chat-grid{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:16px;height:calc(100vh - 150px);min-height:480px}
@media (max-width:980px){.chat-grid{grid-template-columns:1fr;height:auto}}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 16px;margin-bottom:14px}
.card-hd{font-weight:700;display:flex;gap:8px;align-items:center;margin-bottom:10px;flex-wrap:wrap}
.conv{display:flex;flex-direction:column;padding:0;overflow:hidden;margin:0}
.conv .messages{padding:18px 20px}
.conv .input-area{border-top:1px solid var(--border)}
.side{overflow:auto}
.ps-row{display:flex;align-items:center;gap:8px;padding:4px 0;font-size:var(--fs-sm,14px)}
.ps-n{flex:1}.ps-s{font-size:12px;font-weight:700;padding:1px 8px;border-radius:999px;background:var(--surface2);color:var(--muted)}
.st-running{background:color-mix(in srgb,var(--ok) 18%,transparent);color:var(--ok-text,var(--ok))}
.st-stopped{background:color-mix(in srgb,var(--err) 15%,transparent);color:var(--err-text,var(--err))}
.st-busy{background:color-mix(in srgb,var(--warn) 20%,transparent);color:var(--warn-text,var(--warn))}
.ps-loop{margin:8px 0;font-size:13px;color:var(--muted)}
.stopall{width:100%;justify-content:center;border-color:var(--err);color:var(--err-text,var(--err));font-weight:700;margin:4px 0}
.can{margin:0 0 0 18px;font-size:13.5px;line-height:1.5}.can li{margin:3px 0}.can li.no{color:var(--muted);list-style:"✕  "}.can li.yes{list-style:"✓  "}
.tools{display:flex;flex-wrap:wrap;gap:6px;align-self:flex-start}
.tchip{font-family:var(--mono);font-size:12px;padding:2px 8px;border-radius:6px;background:var(--surface2);border:1px solid var(--border);color:var(--muted)}
.tchip b{color:var(--info-text,var(--info));font-weight:700}.tchip.w b{color:var(--warn-text,var(--warn))}.tchip.o b{color:var(--err-text,var(--err))}
.acard{align-self:stretch;border:2px solid var(--warn);border-radius:10px;padding:12px 14px;background:var(--surface);max-width:720px}
.acard.op{border-color:var(--err)}
.acard h4{margin:0 0 6px;font-size:15px;display:flex;gap:8px;align-items:center}
.acard ol{margin:6px 0 8px 20px;font-size:14px}.acard li{margin:3px 0}
.acard .safe{font-size:13px;color:var(--muted);border-left:3px solid var(--ok);padding:4px 8px;margin:6px 0}
.acard .btns{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.acard.done{opacity:.75}.acard .verdict{font-weight:700;margin-top:6px}
.blocked{border:1px dashed var(--border-strong);border-radius:10px;padding:10px 12px;max-width:640px;font-size:14px}
.stream{font-family:var(--mono);font-size:12.5px;line-height:1.6;background:var(--surface2);border:1px solid var(--border);border-radius:8px;padding:8px 10px;align-self:stretch;max-height:220px;overflow:auto}
.stream .ok{color:var(--ok-text,var(--ok))}.stream .warn{color:var(--warn-text,var(--warn))}
.gchart{width:100%;max-width:460px;height:auto;display:block;margin:6px 0}
.followups{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.fu{font-size:13px;padding:4px 10px;border-radius:999px;border:1px solid var(--border-strong);background:var(--surface);color:var(--text);cursor:pointer}
.steps-bar{display:flex;gap:4px;flex-wrap:wrap;padding:10px 14px;border-bottom:1px solid var(--border);background:var(--surface2)}
.sb{font-size:12.5px;padding:3px 9px;border-radius:999px;border:1px solid var(--border);color:var(--muted);background:var(--surface)}
.sb.done{border-color:var(--ok);color:var(--ok-text,var(--ok))}.sb.now{border-color:var(--accent);color:var(--accent-text,var(--accent));font-weight:700}
.chk{list-style:none;margin:6px 0}.chk li{margin:3px 0}.chk .y::before{content:"✓ ";color:var(--ok)}.chk .n::before{content:"✕ ";color:var(--err)}.chk .q::before{content:"• ";color:var(--warn)}
.atbl{width:100%;border-collapse:collapse;font-size:14px}.atbl th,.atbl td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--border);vertical-align:top}
.rules{margin:12px 0 0 18px;font-size:14px;line-height:1.55}.rules li{margin:4px 0}
.typing{color:var(--muted);font-style:italic;font-size:13px}
"""


SCRIPT = r"""
const MODES=%(modes)s, LEVEL=%(level)s, SCEN=%(scen)s;
const CAN={
 read:[['yes','Read the status, logs and settings of every app'],['yes','Read the manifest, profiles, fits and campaigns'],['yes','Plot, compare and explain'],['no','Change any setting or start anything'],['yes','Stop or pause, always']],
 rw:[['yes','Everything in Read'],['yes','Set folders and keywords, start or stop the data monitors'],['yes','Run analyses, judge fits, add notes, flag quality'],['yes','Restart a data app'],['no','Start a campaign, the reactor or the beam'],['yes','Stop or pause, always']],
 operate:[['yes','Everything in Read-write'],['yes','Start, pause or abort a campaign'],['yes','Run the reactor and collect data, in Simulation'],['no','Change safety limits (they live in the apps)'],['no','Operate the real rig until you arm it'],['yes','Stop or pause, always']]};
let mode='read', busy=false;
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;');
function setMode(m){ mode=m;
  document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===m));
  const d=MODES.find(x=>x[0]===m); $('modeName').textContent=d[1]; $('modeLine').textContent=d[3];
  $('modeHint').textContent=''; $('canList').innerHTML=CAN[m].map(([c,t])=>`<li class="${c}">${esc(t)}</li>`).join('');
  document.querySelectorAll('.acard [data-need]').forEach(b=>{ b.disabled = LEVEL[mode] < LEVEL[b.dataset.need]; });
}
function showTab(t){ document.querySelectorAll('.toptab').forEach(b=>b.classList.toggle('active',b.dataset.tab===t));
  document.querySelectorAll('.page').forEach(p=>p.classList.toggle('active',p.id==='page-'+t)); }
function now(){ const d=new Date(); return d.toTimeString().slice(0,5); }
const M=$('messages');
function scroll(){ M.scrollTop=M.scrollHeight; }
function add(html, who){ const d=document.createElement('div'); d.className='msg '+(who||'assistant');
  d.innerHTML=(who==='user'?'<div class="msg-label">You</div>':(who==='raw'?'':'<div class="msg-label">Guinier</div>'))+(who==='raw'?html:'<div class="bubble">'+html+'</div>');
  if(who==='raw') d.className='msg assistant raw'; M.appendChild(d); scroll(); return d; }
function tools(list){ const d=document.createElement('div'); d.className='tools';
  d.innerHTML=list.map(([lv,t])=>`<span class="tchip ${lv==='rw'?'w':lv==='operate'?'o':''}"><b>${lv==='rw'?'write':lv==='operate'?'operate':'read'}</b> ${esc(t)}</span>`).join('');
  M.appendChild(d); scroll(); }
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function typing(ms){ const t=add('<span class="typing">Guinier is working…</span>'); await sleep(ms); t.remove(); }
let logN=0;
function log(lv,act,det,by,res){ const tb=$('logRows'); if(!logN) tb.innerHTML=''; logN++;
  const tr=document.createElement('tr'); tr.innerHTML=`<td>${now()}</td><td><span class="lvl lv-${lv}">${{read:'Read',rw:'Read-write',operate:'Operate'}[lv]}</span></td><td><code>${esc(act)}</code></td><td>${esc(det)}</td><td>${esc(by)}</td><td>${esc(res)}</td>`; tb.prepend(tr); }
function st(app,s){ const e=document.querySelector('#ps-'+app+' .ps-s'); if(e){ e.textContent=s; e.className='ps-s st-'+s; } }
function card(opts){ // returns a promise resolved with 'approve' | 'reject'
  return new Promise(res=>{ const d=document.createElement('div'); d.className='acard'+(opts.level==='operate'?' op':'');
    const lv={rw:'Read-write',operate:'Operate'}[opts.level];
    d.innerHTML=`<h4><span class="lvl lv-${opts.level}">${lv}</span> ${opts.title}</h4><ol>${opts.steps.map(s=>'<li>'+s+'</li>').join('')}</ol>`
      +(opts.safe?`<div class="safe">${opts.safe}</div>`:'')
      +`<div class="btns"><button class="btn btn-accent" data-need="${opts.level}">${opts.ok||'Approve'}</button><button class="btn btn-ghost" data-k="edit">Edit</button><button class="btn btn-ghost" data-k="no">Reject</button></div>`
      +`<div class="sub2 need" style="margin-top:6px"></div>`;
    M.appendChild(d); scroll();
    const ok=d.querySelector('[data-need]'), need=d.querySelector('.need');
    const upd=()=>{ const blocked=LEVEL[mode]<LEVEL[opts.level]; ok.disabled=blocked;
      need.innerHTML=blocked?`Needs <b>${lv}</b> mode. <a href="#" class="sw">Switch to ${lv}</a> to approve; in ${MODES.find(x=>x[0]===mode)[1]} Guinier can only propose this.`
        :(opts.level==='operate'?'Approving creates a one-time token (valid 5 min); the app refuses the start without it.':'Each step is logged; you can undo it from the app.');
      const a=need.querySelector('.sw'); if(a) a.onclick=e=>{e.preventDefault(); setMode(opts.level); upd();}; };
    upd(); document.addEventListener('modechange',upd);
    const fin=(v,txt)=>{ d.classList.add('done'); d.querySelector('.btns').remove(); need.remove();
      d.insertAdjacentHTML('beforeend',`<div class="verdict">${txt}</div>`); res(v); };
    ok.onclick=()=>fin('approve','✓ Approved by you, '+now());
    d.querySelector('[data-k=no]').onclick=()=>fin('reject','✕ Rejected. Nothing was changed.');
    d.querySelector('[data-k=edit]').onclick=()=>{ alert('Mockup: here you would change the values before approving.'); };
  });
}
const _setMode=setMode; setMode=function(m){ _setMode(m); document.dispatchEvent(new Event('modechange')); };
function fu(list){ const d=document.createElement('div'); d.className='followups';
  d.innerHTML=list.map(t=>`<button class="fu">${esc(t)}</button>`).join(''); M.appendChild(d); scroll(); }
function stopAll(){ add('<b>Stop everything</b>: campaign paused, reactor pumps stopped and flushing safely, shutter closed. Allowed in every mode, no approval needed.','assistant');
  log(mode,'reactor.stop · analyzer.pause','Stop everything (operator button)','not needed','done'); st('reactor','idle'); $('psLoop').textContent='Loop: paused by you'; }

/* ── scenarios ─────────────────────────────────────────────────────────── */
const PLAY={};
PLAY.overnight=async()=>{
  add('What happened overnight?','user'); await typing(700);
  tools([['read','hub.status'],['read','analyzer.campaign Run3'],['read','reactor.history'],['read','watchdog.alerts'],['read','quality.report Run3']]);
  log('read','hub.status, analyzer.campaign, reactor.history, watchdog.alerts, quality.report','Run3, 21:40 to 06:10','not needed','5 reads');
  await typing(900);
  add(`<h3>Run3, last night (21:40 to 06:10)</h3>
   <p><b>Converged at 04:52</b> after 17 of 30 runs: <b>Run3_r017</b>, D = 7.94 nm, PDI 0.08 (sphere, confidence 0.93), target 8 ± 0.6 nm, PDI ≤ 0.10.
   Recipe: T 241 °C, F_tot 78 µL/min, x_ODE 0.19, x_TOP 0.15, x_oley 0.02.</p>${CHART}
   <p>Since then the reactor flushed and has been idle; nothing is queued.</p>
   <h4>Needs your look</h4><ul>
   <li><b>Run3_r011 is held</b>: fitted as a cylinder, not a sphere. It counts against the budget but did not steer the search. Accept it or leave it, in Analyser, Fitting.</li>
   <li><b>2 profiles in NeedsReview</b> (r006, r013): transmission dropped 12 % mid-frame, probably a bubble. Both were re-measured fine.</li></ul>
   <p>No stalls, no Watch alerts, no AI fallbacks.</p>`);
  fu(['Show the fit of Run3_r017','Why was r011 a cylinder?','Write the campaign report']);
};
PLAY.pipeline=async()=>{
  add('Set up the data pipeline for project Pd_Oct30.','user'); await typing(700);
  tools([['read','hub.status'],['read','project files'],['read','reduction.config'],['read','reactor.spec (frames per shot)']]);
  log('read','hub.status, project files, reduction.config, reactor.spec','Pd_Oct30','not needed','4 reads');
  await typing(800);
  add(`<p>Project <code>Pd_Oct30</code> checked:</p><ul class="chk">
   <li class="y">config.yml: SWAXS, 12 keV, normalisation bstop</li><li class="y">poni/atT_SAXS.poni and the mask are there</li>
   <li class="y">The reactor collects 10 frames per shot</li><li class="n">Reduction, Average and Background Subtraction are not watching yet</li></ul>
   <p>To start the pipeline I need to make three changes:</p>`);
  const v=await card({level:'rw',title:'Start the data pipeline',steps:[
   '<b>Reduction</b>: watch <code>2D/</code> for new frames (every 10 s)',
   '<b>Visualisation &amp; Average</b>: frames per average N = 10 (the reactor\'s frames per shot), start auto-average',
   '<b>Background Subtraction</b>: sample keyword <code>sample</code>, background <code>bkg</code>, start auto-subtract'],
   safe:'Data side only: no pump, heater or beam is touched. Each monitor can be stopped again from its app.',ok:'Approve all 3'});
  if(v!=='approve'){ add('OK, I left everything as it was.'); return; }
  for(const [app,act,det] of [['reduction','reduction.watch','2D/, every 10 s'],['average','average.auto_start','N = 10'],['background','background.auto_start','sample / bkg']]){
    await sleep(500); tools([['rw',act]]); st(app,'running'); log('rw',act,det,'you, '+now(),'running'); }
  await typing(600);
  add('<p>The pipeline is running: Reduction, Average and Background Subtraction are all watching.</p><p>To check it end to end, collect one test frame. That is an Operate action (the beam and detector are used): switch to Operate, or press <b>Collect now</b> in Synthesis yourself.</p>');
  fu(['Collect one test frame','What does N = 10 mean?']);
};
PLAY.campaign=async()=>{
  add('Run a closed-loop campaign for Pd particles, 8 nm diameter, PDI below 0.1.','user'); await typing(700);
  tools([['read','hub.status'],['read','reactor.mode'],['read','analyzer.search_range'],['read','analyzer.knowledge'],['read','ai.status']]);
  log('read','hub.status, reactor.mode, analyzer.search_range, analyzer.knowledge, ai.status','readiness check','not needed','5 reads');
  ['reduction','average','background'].forEach(a=>st(a,'running'));
  await typing(900);
  add(`<p>Ready check:</p><ul class="chk"><li class="y">Data pipeline running (Reduction, Average, Background Subtraction)</li>
   <li class="y">Synthesis is in <b>Simulation</b></li><li class="y">The Analyser and the reactor use the same Conditions folder</li>
   <li class="y">Knowledge base <b>Pd nanoparticles</b> v6 matches chemistry.yml</li><li class="y">AI login works (Sonnet 4.6, 0.8 s)</li>
   <li class="q">Search range from the reactor: T 180 to 300 °C, F_tot 40 to 120 µL/min</li></ul>`);
  const v=await card({level:'operate',title:'Start campaign Run4 and the reactor',steps:[
   '<b>Analyser</b>: target D 8 ± 0.6 nm, PDI ≤ 0.10, at most 30 runs; expected shape sphere only; Catalogue + BIC fitting; GP + EI design loop; knowledge base Pd nanoparticles; cold start 10 (3 from knowledge, 7 spread)',
   '<b>Synthesis</b>: Run autonomously in Simulation; synthesis 10 min, flush 5 min'],
   safe:'The reactor enforces T ≤ 320 °C and F_tot ≤ 150 µL/min and the pump windows; I cannot change them. I will pause or stop if Watch raises an alarm, and you can press Stop everything at any time.',ok:'Approve and start'});
  if(v!=='approve'){ add('Not started. The plan is kept; say "start it" when you are ready.'); return; }
  tools([['operate','analyzer.campaign.start (token 7f3a…)'],['operate','reactor.run_autonomously (token 7f3a…)']]);
  log('operate','analyzer.campaign.start','Run4: 8 ± 0.6 nm, PDI ≤ 0.10, 30 runs','you, '+now(),'started');
  log('operate','reactor.run_autonomously','Simulation, 10 / 5 min','you, '+now(),'running');
  st('analyzer','running'); st('reactor','running'); $('psLoop').textContent='Loop: Run4 running, 0 of 30';
  const s=add('<div class="stream" id="strm"></div>','raw'); const S=s.querySelector('.stream');
  const lines=[['','r001 made (T 236 °C, F 70) → D 7.1 nm, PDI 0.12 (sphere, 0.91) · cold start'],
   ['','r002 made (T 288 °C, F 52) → D 10.3 nm, PDI 0.09 · cold start'],['','r003 … r010 cold start done: 10 runs, D 5.4 to 10.8 nm'],
   ['','r011 GP + EI → T 244 °C, F 76 · D 8.6 nm, PDI 0.10'],['','r012 GP + EI → T 241 °C, F 79 · D 8.3 nm, PDI 0.09'],
   ['ok','r013 GP + EI → T 240 °C, F 78 · D 8.03 nm, PDI 0.07 · IN SPEC']];
  for(let i=0;i<lines.length;i++){ await sleep(650); S.insertAdjacentHTML('beforeend',`<div class="${lines[i][0]}">${now()}  ${esc(lines[i][1])}</div>`); S.scrollTop=S.scrollHeight;
    $('psLoop').textContent='Loop: Run4 running, '+[1,2,10,11,12,13][i]+' of 30'; scroll(); }
  st('analyzer','idle'); st('reactor','idle'); $('psLoop').textContent='Loop: Run4 converged at run 13';
  log('read','analyzer.campaign','Run4 converged','not needed','r013 in spec');
  await typing(700);
  add('<p><b>Run4 converged at run 13</b>: D 8.03 nm, PDI 0.07, at T 240 °C, F_tot 78 µL/min. The reactor flushed and is idle. The report is drafted (target, convergence plot, every run, the methods paragraph).</p>');
  fu(['Open the report','Repeat r013 three times as a check','Map the in-spec region next']);
};
PLAY.fault=async()=>{
  st('reduction','running'); st('average','running'); st('analyzer','running'); st('reactor','running'); st('background','stopped');
  $('psLoop').textContent='Loop: Run4 running, 7 of 30';
  add('<b>⚠ Autonomous Watch, 02:14</b>: no subtracted profile for Run4_r007 for 6 min; Background Subtraction is not answering.','system');
  await typing(800);
  tools([['read','hub.status background'],['read','background.log (last 50 lines)'],['read','average.output Run4_r007'],['read','reactor.state']]);
  log('read','hub.status, background.log, average.output, reactor.state','Watch alert 02:14','not needed','4 reads');
  await typing(900);
  add(`<p><b>What stopped:</b> Background Subtraction. Its process exited at 02:08 (exit code 1). The last log line is a lost event-bus connection after the hub restarted; the app did not reconnect.</p>
   <p><b>What is waiting:</b> the averaged profile <code>Run4_r007_sample</code> (02:09) and its background. Nothing is lost.</p>
   <p><b>The rest:</b> the reactor finished r007 and is idling between recipes; the Analyser is waiting for r007. No hardware problem.</p>`);
  const v=await card({level:'rw',title:'Restart Background Subtraction',steps:[
   'Restart the app from the hub', 'Start auto-subtract again with the same keywords (<code>sample</code> / <code>bkg</code>)',
   'It then subtracts r007, and the loop continues by itself'],
   safe:'Data side only. The reactor and the campaign are not touched.',ok:'Approve restart'});
  if(v!=='approve'){ add('Left as it is. The loop waits until Background Subtraction runs again.'); return; }
  tools([['rw','hub.restart background'],['rw','background.auto_start']]); st('background','running');
  log('rw','hub.restart background · background.auto_start','sample / bkg','you, '+now(),'running');
  await typing(900);
  add('<p>Back at 02:19: Run4_r007 subtracted (D 7.8 nm, PDI 0.09), the Analyser learned it and queued r008. The loop lost 11 minutes.</p><p>I added a note to the run log. Suggestion: the apps should reconnect to the bus by themselves after a hub restart; shall I file it as a defect?</p>');
  $('psLoop').textContent='Loop: Run4 running, 8 of 30';
  fu(['File it as a defect','Show the Watch timeline']);
};
const STEPS=['Calibration','Reduction','Average','Subtraction','Quality','Analysis','Autonomous loop'];
function stepsBar(now){ const b=$('stepsBar'); b.style.display='flex';
  b.innerHTML=STEPS.map((s,i)=>`<span class="sb ${i<now?'done':i===now?'now':''}">${i+1} ${s}</span>`).join(''); }
PLAY.newuser=async()=>{
  stepsBar(0);
  add('I am new to SAXS and to this platform. How do I get from my detector images to a particle size?','user'); await typing(700);
  tools([['read','project files'],['read','calibration.status']]); log('read','project files, calibration.status','where is the user?','not needed','2 reads');
  await typing(800);
  add(`<p>I will walk you through it one step at a time, and check your project at each step. The path has seven steps (bar above). You are at <b>step 1, Calibration</b>.</p>
   <ul class="chk"><li class="y">You have 124 detector images in <code>2D/SAXS/</code></li><li class="n">There is no calibration file (<code>.poni</code>) yet</li></ul>
   <p><b>Why it matters:</b> the detector records pixels. To turn pixels into the scattering vector q (nm⁻¹), the software needs the exact sample-to-detector distance, the beam centre and the tilt. A <b>calibration</b> measures them once, from a standard with known rings (silver behenate or LaB₆), and saves them in a <code>.poni</code> file.</p>
   <p><b>What to do:</b> open <b>Calibration</b>, load the standard's image, click two or three rings, and save. It takes about five minutes.</p>`);
  fu(['Open Calibration','Explain q in one picture','I did it, check again']);
  const fl=M.querySelectorAll('.followups'); const b=fl[fl.length-1].querySelector('.fu:last-child');
  await new Promise(r=>{ b.onclick=r; });
  add('I did it, check again.','user'); await typing(700); tools([['read','poni/']]); stepsBar(1);
  add(`<ul class="chk"><li class="y"><code>atT_SAXS.poni</code>: distance 3.02 m, beam centre (512, 488), energy 12 keV. That looks right for this beamline.</li></ul>
   <p>Step 2, <b>Reduction</b>: each 2D image becomes a 1D curve, I(q). Two choices matter:</p>
   <ul><li><b>Mask</b>: hides the beamstop and dead pixels, so they do not count as zeros.</li>
   <li><b>Normalisation</b>: <code>bstop</code> (default) divides by the beam that went through the sample, so curves from different exposures and transmissions are comparable.</li></ul>
   <p>In <b>Reduction</b>, check that the mask is set, then press <b>Reduce all</b>. I will look at the first curves with you and tell you whether they look healthy.</p>`);
  fu(['Open Reduction','What is a mask?','What if I do not know the thickness?']);
  add('<p class="sub2">…and so on through averaging, background subtraction, the quality check, analysis (Guinier, Porod, a model fit) and, when you are ready, the autonomous loop. At every step: what it does, why, what to click, and a check of your own data. Ask me anything along the way.</p>');
};
async function play(s){ if(busy) return; busy=true; showTab('chat');
  document.querySelectorAll('.scen').forEach(b=>b.classList.toggle('active',b.dataset.scen===s));
  if(s!=='newuser') $('stepsBar').style.display='none';
  M.innerHTML=''; try{ await PLAY[s](); } finally { busy=false; } }
setMode('read');
"""


def build(out: Path | None = None) -> Path:
    src = (TPL / "index.html").read_text()
    head = src[:src.index("</head>")]
    t0, t1 = src.index('<header class="topbar">'), src.index("</header>") + len("</header>")
    top = src[t0:t1].replace("Connecting…", "Mockup: scripted, no AI calls")
    tabs = ('<div class="toptabbar"><button class="toptab active" data-tab="chat" onclick="showTab(\'chat\')">Chat</button>'
            '<button class="toptab" data-tab="log" onclick="showTab(\'log\')">Action log</button>'
            '<button class="toptab" data-tab="perms" onclick="showTab(\'perms\')">Permissions</button></div>')
    data = {"modes": json.dumps(MODES), "level": json.dumps(LEVEL), "scen": json.dumps(SCEN)}
    body = SCRIPT
    for k, v in data.items():
        body = body.replace("%%(%s)s" % k, v)
    js = "<script>const CHART=" + json.dumps(_chart_svg()) + ";\n" + body + "</script>"
    page = (head + f"<style>{CSS}</style></head>\n<body class=\"swaxs-shell\">\n"
            '{% include "_icon_sprite.svg" %}\n{% include "_icon_helpers.html" %}\n' + top
            + sidebar() + '<div id="main">' + tabs + '<div class="mwrap">' + page_chat() + page_log() + page_perms()
            + "</div></div></div>" + js + "</body></html>\n")
    out = out or OUT
    out.write_text(_inline(page), encoding="utf-8")
    return out


if __name__ == "__main__":
    p = build(OUT)
    print(p.relative_to(ROOT), p.stat().st_size // 1024, "KB")
