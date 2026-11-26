"""
docs/mockups/build_instrument_mockup_v2.py: where a lab SAXSpoint 700 fits, as
an alternative to beamline 1-5 (brainstorm, November 2026). No code in the app
changes; this is only a picture to discuss.

Built from the REAL Synthesis page (reactor/templates/index.html) with the same
in-page simulator as build_flow_mockup.py, then adds:

  * "3 · Measurement instrument": choose Beamline 1-5 (SPEC), SAXSpoint 700
    (lab) or Simulation. Exactly one is active; switching is allowed only when
    idle with an empty queue, and the other driver is disconnected.
  * For the SAXSpoint: read-only checks, the short list of what the platform may
    do, and the longer list of what it never does (X-ray source, vacuum,
    alignment, detector settings stay with the operator in SAXSdrive).
  * v2: the HEATER is its own choice, for every instrument: through the X-ray
    instrument (SPEC at the beamline, SAXSdrive on the SAXSpoint), a separate
    controller, or none (room temperature only). Same safety in every case;
    tested before use; a recipe above room temperature is refused otherwise.
  * Data collection settings for the SAXSpoint (processing pipeline: later).

    python docs/mockups/build_instrument_mockup_v2.py  →  docs/mockups/instrument_mockup_v2.html
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import build_flow_mockup as bf          # noqa: E402

OUT = Path(__file__).with_name("instrument_mockup_v2.html")


def _ico(i: str) -> str:
    return f'<svg class="ico" aria-hidden="true"><use href="#{i}"/></svg>'


def base_page() -> str:
    """The flow mockup's page (real template + simulator), as a string."""
    tpl = bf.TPL
    page = (tpl / "index.html").read_text(encoding="utf-8")
    part = lambda n: (tpl / n).read_text(encoding="utf-8")
    tokens = (ROOT / "assets" / "icons" / "swaxs-tokens.css").read_text(encoding="utf-8")
    fake = (Path(__file__).with_name("_fake_reactor_backend.js")).read_text(encoding="utf-8")
    html = page.replace('<link rel="stylesheet" href="/static/swaxs-tokens.css">', f"<style>{tokens}</style>", 1)
    html = re.sub(r'\s*<link rel="icon" href="/app-icon">[^\n]*', "", html, count=1)
    for name in ("_theme_boot.html", "_icon_sprite.svg", "_app_mark.svg"):
        html = html.replace('{%% include "%s" %%}' % name, part(name))
    html = html.replace('{% include "_icon_helpers.html" %}',
                        f"<script>window.__REACTOR_CFG={json.dumps(bf.reactor_settings())};</script>\n"
                        f"<script>{fake}</script>\n" + part("_icon_helpers.html"), 1)
    assert "{%" not in html, "an include was left unresolved"
    return html


SELECT_CARD = f'''
          <div class="card instr-card" id="instrCard">
            <div class="card-hd">{_ico("swaxs-ui-beam")} 3 · Measurement instrument
              <span class="instr-now" id="instrNow">Beamline 1-5</span></div>
            <div class="instr-pick" role="radiogroup">
              <button class="ipick on" data-i="beamline" onclick="pickInstr('beamline')">
                <b>Beamline 1-5</b><span>SSRL · SPEC bServer · SAXS/WAXS</span></button>
              <button class="ipick" data-i="saxspoint" onclick="pickInstr('saxspoint')">
                <b>SAXSpoint 700</b><span>lab · Anton Paar SAXSdrive · SAXS/WAXS</span></button>
              <button class="ipick" data-i="sim" onclick="pickInstr('sim')">
                <b>Simulation</b><span>no X-rays · simulated frames</span></button>
            </div>
            <div class="muted" style="margin-top:6px">Exactly one instrument is active. The others are
              not connected at all, so nothing can reach them. Switching is allowed only when the reactor is
              idle and the queue is empty, and is saved with the project and every run record.</div>
            <div class="instr-msg" id="instrMsg"></div>
          </div>
          <div class="card instr-only" data-for="saxspoint" style="display:none">
            <div class="card-hd">{_ico("swaxs-ui-beam")} 3a · SAXSpoint 700: connection and checks</div>
            <div class="sp-conn"><span class="dot ok"></span> SAXSdrive bridge on the instrument PC
              <code>saxspoint-pc.lab:8765</code> <span class="muted">· SAXSdrive 4.x · remote control enabled by the operator</span></div>
            <table class="chk-table sp-checks"><tbody id="spChecks"></tbody></table>
            <div class="btn-row" style="align-items:center">
              <button class="btn btn-accent" onclick="spRunChecks()">Run instrument checks</button>
              <button class="btn btn-ghost" onclick="spTestShot()">{_ico("swaxs-ui-collect")} Test measurement (10 s, idle only)</button>
              <span class="sub" id="spMsg"></span></div>
            <div class="muted" style="margin-top:5px">Read only, except the test measurement. The checks ask SAXSdrive for its
              state and change nothing.</div>
            <div class="two-lists">
              <div><div class="sec-h ok-h">The platform may</div><ul class="may">
                <li>read the instrument state (source, vacuum, interlock, detector, sample stage)</li>
                <li>go to <b>one</b> named sample position: <code>flow_cell</code> (from the config)</li>
                <li>start a measurement: exposure × frames, sample name</li>
                <li>wait for it, and abort the measurement <b>it</b> started</li>
                <li>read where SAXSdrive wrote the file</li>
                <li id="mayHeat" style="display:none">set the <b>stage temperature</b>, only within the reactor's limits (heater through the SAXSpoint)</li></ul></div>
              <div><div class="sec-h no-h">The platform never</div><ul class="never">
                <li>switches the X-ray generator on or off, or changes kV / mA</li>
                <li>pumps or vents the vacuum, opens the housing</li>
                <li>moves to any other position, aligns, or calibrates</li>
                <li>changes detector settings, geometry or the beam stop</li>
                <li>runs any other SAXSdrive script or command</li>
                <li id="neverHeat">sets any temperature (heater is not through the SAXSpoint)</li>
                <li>overrides an interlock, or measures when the operator has remote control off</li></ul></div>
            </div>
          </div>
          <div class="card heater-card" id="heaterCard">
            <div class="card-hd">{_ico("swaxs-ui-thermometer")} 3b · Reactor heater
              <span class="instr-now" id="heaterNow">through Beamline 1-5</span></div>
            <div class="instr-pick" role="radiogroup">
              <button class="hpick on" data-h="instrument" onclick="pickHeater('instrument')">
                <b>Through the X-ray instrument</b><span id="hInstrSub">Beamline 1-5: SPEC sets and reads it (as today)</span></button>
              <button class="hpick" data-h="separate" onclick="pickHeater('separate')">
                <b>Separate controller</b><span>the reactor app talks to the heater itself, in the lab or at the beamline</span></button>
              <button class="hpick" data-h="none" onclick="pickHeater('none')">
                <b>None</b><span>room temperature only: any heated recipe is refused</span></button>
            </div>
            <div class="sep-row" id="sepRow" style="display:none">
              <label>Controller <select><option>(model to be confirmed)</option><option>PID controller over USB serial</option><option>PID controller over RS-485 (Modbus)</option></select></label>
              <label>Port <input value="/dev/tty.usbserial-0001" style="width:200px"></label></div>
            <table class="chk-table"><tbody id="heaterChecks"></tbody></table>
            <div class="btn-row" style="align-items:center">
              <button class="btn btn-accent" onclick="testHeater()">Test the heater (read only)</button>
              <button class="btn btn-ghost" onclick="tryRecipe(240)">Try a 240 °C recipe</button>
              <button class="btn btn-ghost" onclick="tryRecipe(25)">Try a 25 °C recipe</button>
              <span class="sub" id="heaterMsg"></span></div>
            <div class="muted" style="margin-top:6px">The same safety whichever source is chosen: the pumps wait until the
              temperature is reached, T_max stops the run, a reading that stops changing is a fault, and the background is
              measured at the sample's temperature. Chosen only when idle with an empty queue, saved with every run record.
              The test reads the heater and must see a live, changing number; until it passes, any recipe above room
              temperature is refused.</div>
          </div>'''

SP_DATA = '''
          <div class="card instr-only" data-for="saxspoint" style="display:none">
            <div class="card-hd">3 · Data collection (SAXSpoint 700)</div>
            <div class="form2"><div class="grid2">
              <div><label>Exposure (s per frame)</label><input type="number" value="60" step="1" min="1"></div>
              <div><label>Number of frames</label><input type="number" value="5" step="1" min="1"></div>
              <div><label>Sample position</label><input type="text" value="flow_cell" disabled title="The only position the platform may use (config)"></div>
              <div><label>Trigger before end (s)</label><input type="number" value="330" step="1" min="0"></div>
              <div><label>Sample keyword</label><input type="text" value="sample"></div>
              <div><label>Background keyword</label><input type="text" value="bkg"></div>
            </div>
            <div class="field-row span2"><label>Save folder (SAXSdrive output, copied into the project)</label>
              <input type="text" style="width:100%" value="\\\\saxspoint-pc\\SAXSdrive\\Data\\Auto_Run  →  <project>/2D/SAXS/"></div></div>
            <div class="muted" style="margin-top:6px">A lab source is about 1,000 times weaker than the beamline: minutes per profile,
              not seconds, so the run time and the trigger are set for that. The processing of SAXSpoint files
              (calibration, normalisation, transmission) is a later step; for now the frames are only collected and copied.</div>
          </div>'''

CSS = '''
.instr-card .card-hd{display:flex;align-items:center;gap:8px}
.instr-now{margin-left:auto;font-size:12px;font-weight:700;padding:2px 10px;border-radius:999px;border:1px solid var(--accent);color:var(--accent)}
.instr-pick{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px}
.ipick{display:flex;flex-direction:column;gap:2px;text-align:left;padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--surface2);color:var(--text);cursor:pointer}
.hpick{display:flex;flex-direction:column;gap:2px;text-align:left;padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--surface2);color:var(--text);cursor:pointer}
.hpick span{font-size:12px;color:var(--muted)}.hpick.on{border-color:var(--accent);outline:2px solid var(--accent);outline-offset:-1px}
.sep-row{display:flex;gap:14px;flex-wrap:wrap;margin:10px 0}.heater-card .chk-table{margin-top:10px}
.ipick span{font-size:12px;color:var(--muted)}.ipick.on{border-color:var(--accent);outline:2px solid var(--accent);outline-offset:-1px}
.instr-msg{margin-top:8px;font-size:13px}.instr-msg:empty{display:none}.instr-msg.warn{color:var(--warn)}.instr-msg.err{color:var(--err)}
.sp-conn{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px;font-size:14px}
.dot{width:9px;height:9px;border-radius:50%;background:var(--border-strong);display:inline-block}.dot.ok{background:var(--ok)}
.two-lists{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:10px}
@media (max-width:900px){.two-lists{grid-template-columns:1fr}}
.two-lists ul{margin:4px 0 0 18px;padding:0;font-size:13.5px;line-height:1.6}
.ok-h{color:var(--ok)}.no-h{color:var(--err)}
.heater-row{margin:10px 0}.heater-row select{margin-left:8px}
.instr-badge{font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px;border:1px solid var(--accent);color:var(--accent);white-space:nowrap}
'''

JS = r'''
let INSTR='beamline', HEATER='instrument', HTESTED=false;
const HVIA={beamline:'Beamline 1-5: SPEC sets and reads it (as today)',saxspoint:'SAXSpoint 700: SAXSdrive sets and reads the stage temperature',sim:'Simulation: a simulated ramp'};
function heaterLabel(){ return HEATER==='none'?'none (room temperature)':HEATER==='separate'?'separate controller':'through '+INAME[INSTR]; }
function heaterRefresh(){
  document.querySelectorAll('.hpick').forEach(b=>b.classList.toggle('on',b.dataset.h===HEATER));
  document.getElementById('hInstrSub').textContent=HVIA[INSTR];
  document.getElementById('heaterNow').textContent=heaterLabel();
  document.getElementById('sepRow').style.display=HEATER==='separate'?'':'none';
  const sp=INSTR==='saxspoint'&&HEATER==='instrument';
  document.getElementById('mayHeat').style.display=sp?'':'none'; document.getElementById('neverHeat').style.display=sp?'none':'';
  const b=document.getElementById('instrBadge'); if(b) b.textContent='Measuring with: '+INAME[INSTR]+' · Heater: '+heaterLabel();
  const t=[...document.querySelectorAll('#page-test .muted')].find(e=>/Ramps to the recipe temperature/.test(e.textContent));
  if(t) t.textContent = HEATER==='none' ? 'No heater: only room-temperature recipes run.'
     : `Ramps to the recipe temperature (${HEATER==='separate'?'separate controller':'via '+(INSTR==='beamline'?'SPEC':INSTR==='saxspoint'?'SAXSdrive':'the simulator')}) and holds the pumps until it is reached.`;
  renderHeaterChecks(); }
function renderHeaterChecks(){ const rows=[];
  if(HEATER==='none') rows.push(['–','Heater','none chosen: heated recipes are refused']);
  else { rows.push([HTESTED?'✓':'!','Live reading', HTESTED?'24.9 °C → 25.3 °C over 10 s (changing, fresh)':'not tested yet']);
         rows.push([HTESTED?'✓':'!','Safety', HTESTED?'arming gate, T_max cut-out, stale-reading fault: active':'inactive until the test passes']); }
  document.getElementById('heaterChecks').innerHTML=rows.map(([m,k,v])=>`<tr><td>${m}</td><td><b>${k}</b></td><td class="muted">${v}</td></tr>`).join(''); }
function pickHeater(h){ if(h===HEATER) return; const st=_stateNow(), m=document.getElementById('heaterMsg');
  if(!['idle','ready'].includes(st)){ m.textContent=`Refused: the reactor is ${st}. Change the heater only when idle with an empty queue.`; return; }
  HEATER=h; HTESTED=false; m.textContent=h==='none'?'Heater off: room-temperature recipes only.':'Changed: test the heater before a heated run.'; heaterRefresh(); spRenderChecks(null); }
function testHeater(){ const m=document.getElementById('heaterMsg');
  if(HEATER==='none'){ m.textContent='Nothing to test: no heater chosen.'; return; }
  HTESTED=true; m.textContent='Test passed: a live, changing reading.'; renderHeaterChecks(); }
function tryRecipe(T){ const m=document.getElementById('heaterMsg'), heated=T>30;
  if(!heated){ m.textContent=`${T} °C: accepted (room temperature, any heater setting).`; return; }
  if(HEATER==='none'){ m.textContent=`${T} °C: REFUSED, no heater chosen.`; return; }
  if(!HTESTED){ m.textContent=`${T} °C: REFUSED, the heater has not passed its test.`; return; }
  m.textContent=`${T} °C: accepted, heater ${heaterLabel()}; the pumps wait until it is reached.`; }
const INAME={beamline:'Beamline 1-5',saxspoint:'SAXSpoint 700',sim:'Simulation'};
function _stateNow(){ return (document.getElementById('state')||{}).textContent||'idle'; }
function pickInstr(i){
  if(i===INSTR) return;
  const st=_stateNow(), m=document.getElementById('instrMsg');
  if(!['idle','ready'].includes(st)){ m.className='instr-msg err';
    m.textContent=`Refused: the reactor is ${st}. Switch instruments only when idle with an empty queue.`; return; }
  if(!confirm(`Switch the measurement instrument to ${INAME[i]}?\n\n${INAME[INSTR]} is disconnected first. Nothing can be sent to it until you switch back.`)) return;
  INSTR=i; document.querySelectorAll('.ipick').forEach(b=>b.classList.toggle('on',b.dataset.i===i));
  document.querySelectorAll('.instr-only').forEach(c=>c.style.display=c.dataset.for===i?'':'none');
  document.querySelectorAll('.spec-only').forEach(c=>c.style.display=i==='saxspoint'?'none':'');
  document.getElementById('instrNow').textContent=INAME[i];
  m.className='instr-msg'; m.textContent=`${INAME[i]} active. ${i==='saxspoint'?'Run the instrument checks and test the heater before a run.':''}`;
  const h=document.getElementById('routeHint'); if(h) h.textContent = i==='saxspoint'
    ? 'Continuous flow, five pumps, SAXS/WAXS on the lab SAXSpoint 700.' : 'Continuous flow, five pumps, SAXS/WAXS at the beamline.';
  HTESTED=false; spRenderChecks(null); heaterRefresh();
}
const SPCHK=[['SAXSdrive reachable','bridge answered in 40 ms','ok'],
  ['Remote control enabled in SAXSdrive','by the operator, 09:12','ok'],
  ['X-ray source','ON, 50 kV / 1 mA, stable (read only)','ok'],
  ['Vacuum','0.6 mbar (read only)','ok'],
  ['Housing and shutter interlock','closed, OK','ok'],
  ['Sample stage','at flow_cell','ok'],
  ['Detector','ready, 1.2 TB free','ok']];
function spRenderChecks(res){ const t=document.getElementById('spChecks'); if(!t) return;
  if(!res){ t.innerHTML='<tr><td class="muted">Not run yet.</td></tr>'; return; }
  t.innerHTML=res.map(([k,v,c])=>`<tr><td>${c==='ok'?'✓':c==='warn'?'!':'✕'}</td><td><b>${k}</b></td><td class="muted">${v}</td></tr>`).join(''); }
function spRunChecks(){ const r=SPCHK.map(x=>[...x]);
  if(HEATER==='instrument') r.push(['Stage temperature (heater)', HTESTED?'reads 24.9 °C, changing':'not tested yet: Test the heater below', HTESTED?'ok':'warn']);
  spRenderChecks(r); document.getElementById('spMsg').textContent=r.some(x=>x[2]==='bad')?'a check failed: runs are refused until it passes':'all checks passed'; }
function spTestShot(){ const st=_stateNow(), m=document.getElementById('spMsg');
  if(!['idle','ready'].includes(st)){ m.textContent='Refused: only when idle.'; return; }
  m.textContent='Test measurement: go to flow_cell, 1 × 10 s … done: test_20261113_101500.tiff written, copied to 2D/SAXS/'; }
function heaterPick_unused(v){ const m=document.getElementById('heaterMsg');
  if(!v){ m.className='instr-msg warn'; m.textContent='Not wired: temperature arming and the T_max cut-out cannot work. Runs above room temperature are refused until a heater source is chosen and tested.'; return; }
  m.className='instr-msg'; m.textContent=v==='serial'?'Local controller: the reactor sets and reads the heater over serial, with the same arming gate and T_max cut-out as at the beamline. Test it in the checks.'
    :'SAXSpoint sample-stage temperature: only if the flow cell sits in a temperature stage the SAXSpoint controls. This adds one command to the allowed list (set the stage temperature), within the reactor limits.'; }
document.addEventListener('DOMContentLoaded',()=>{ spRenderChecks(null); heaterRefresh(); });
'''


def build() -> Path:
    html = base_page()
    # the SPEC test-shot card and the SPEC data card become "beamline only"
    old_probe = '<div class="card">\n            <div class="card-hd"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-beam"/></svg> 3 · Probe: SAXS/WAXS beamline (SPEC)</div>'
    assert html.count(old_probe) == 1
    html = html.replace(old_probe, SELECT_CARD + '\n          <div class="card spec-only">\n            <div class="card-hd"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-beam"/></svg> 3a · Beamline 1-5: test shot (SPEC)</div>', 1)
    old_data = '<div class="card">\n            <div class="card-hd"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-beam"/></svg> 3 · Data collection (probe: SAXS/WAXS, SPEC)</div>'
    assert html.count(old_data) == 1
    html = html.replace(old_data, SP_DATA + '\n          <div class="card spec-only">\n            <div class="card-hd"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-beam"/></svg> 3 · Data collection (Beamline 1-5, SPEC)</div>', 1)
    html = html.replace('<b>3.</b> Beamline test shot', '<b>3.</b> Measurement instrument', 1)
    # a badge next to the state pill says which instrument is live
    html = html.replace('<span class="state-pill" id="state">idle</span>',
                        '<span class="state-pill" id="state">idle</span> <span class="instr-badge" id="instrBadge">Measuring with: Beamline 1-5 · Heater: through Beamline 1-5</span>', 1)
    html = html.replace("</style>", CSS + "</style>", 1)
    html = html.replace("</body>", f"<script>{JS}</script></body>", 1)
    html = html.replace("<title>Autonomous Synthesis · SWAXS</title>",
                        "<title>Measurement instrument · mockup</title>", 1)
    ribbon = ('<div style="background:#1d4ed8;color:#fff;font-size:13px;text-align:center;padding:3px 8px;flex:none">'
              "Mockup v2 · SAXSpoint 700 next to beamline 1-5, heater chosen separately · simulated, nothing is sent anywhere</div>")
    html = html.replace('<body class="swaxs-shell">', '<body class="swaxs-shell">\n' + ribbon, 1)
    OUT.write_text(html, encoding="utf-8")
    return OUT


if __name__ == "__main__":
    p = build()
    print(p.relative_to(ROOT), p.stat().st_size // 1024, "KB")
