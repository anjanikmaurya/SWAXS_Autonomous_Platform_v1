"""
docs/mockups/build_instrument_mockup_v7.py: where a lab SAXSpoint 700 fits, as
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
  * v3: the SAXSpoint part follows the REAL vendor workflow (SAXSdrive Command
    Interface, Rev. 04): the operator starts an Automatic Experiment with a
    Trigger sequence; the platform connects, pings and sends "start" with the
    recipe id as file postfix; SAXSdrive answers finished / failed / canceled.
    Trigger only: three values may be sent (ping, start, stop), exposure and
    positions are set in SAXSdrive, and the heater cannot go "through" a
    trigger-only SAXSpoint. Same behaviour as src/beamline/saxspoint.py.
  * v4: Simulation is a MODE, not an instrument. The Simulation | Hardware
    switch at the top decides real or simulated for everything at once; the
    instrument is Beamline 1-5 or SAXSpoint 700, and in Simulation it is that
    instrument's simulated twin. Cards in order: 3 instrument, 3a its card,
    3b heater, 4 temperature. Messages no longer outlive the choice they were about.
  * v5: the first tab is "Instruments" (was "Hardware test", easy to confuse
    with the Simulation | Hardware switch): choose and check what is connected.
    "Autonomous setup" opens with a summary of that choice, and Start is refused
    until the chosen instrument and heater have passed their checks.
  * v6: no grey body text: secondary text uses the main text colour (near
    black in the light theme, near white in the dark one).
  * v7: how SAXSdrive's files reach the project, two setups with the same rules
    (src/beamline/saxspoint_transfer.py): Local folder (platform on the
    SAXSpoint PC) or SFTP (another PC, the calibration app's connection).
    Read only on the instrument side; copied once the size settles; linked to
    "finished".
  * Data collection settings for the SAXSpoint (processing pipeline: later).

    python docs/mockups/build_instrument_mockup_v7.py  →  docs/mockups/instrument_mockup_v7.html
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import build_flow_mockup as bf          # noqa: E402

OUT = Path(__file__).with_name("instrument_mockup_v7.html")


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
            </div>
            <div class="mode-note" id="modeNote"></div>
            <div class="muted" style="margin-top:6px">One instrument is chosen; the other is not connected at all.
              Switching is allowed only when the reactor is idle and the queue is empty, and is saved with the
              project and every run record.</div>
            <div class="instr-msg" id="instrMsg"></div>
          </div>
          <div class="card instr-only" data-for="saxspoint" style="display:none">
            <div class="card-hd">{_ico("swaxs-ui-beam")} 3a · SAXSpoint 700: SAXSdrive Command Interface (trigger only)</div>
            <div class="sp-steps"><div class="sec-h">Operator, in SAXSdrive (manual p. 4 to 5)</div><ol>
              <li>New automatic experiment; the <b>Trigger sequence first</b></li>
              <li>Trigger settings: IP <code>192.168.100.1</code>, port <code>12345</code>, a timeout, a delay (0 = none)</li>
              <li>Add the measurement sequences: exposure, frames, sample position, temperature</li>
              <li>Final sequence: "Leave the temperature controller in current state" if the sample must stay at temperature</li>
              <li>Press <b>Start</b>: SAXSdrive now waits for a trigger</li></ol>
              <button class="btn btn-ghost btn-sm op" onclick="spOpStart()">Operator: start the Automatic Experiment</button>
              <button class="btn btn-ghost btn-sm op" onclick="spOpStop()">Operator: press stop in SAXSdrive</button>
              <button class="btn btn-ghost btn-sm op" onclick="spFailNext()">Mockup: the next measurement fails</button></div>
            <div class="sp-conn"><span class="dot" id="spDot"></span> <b id="spState">Experiment not running</b>
              <span class="muted" id="spSub">the platform cannot connect until the operator starts it</span></div>
            <table class="chk-table sp-checks"><tbody id="spChecks"></tbody></table>
            <div class="btn-row" style="align-items:center">
              <button class="btn btn-accent" onclick="spPing()">Ping (read only)</button>
              <button class="btn btn-ghost" onclick="spTestShot()">{_ico("swaxs-ui-collect")} Test trigger (postfix test_001, idle only)</button>
              <button class="btn btn-ghost" onclick="spSendStop()">Send stop</button>
              <span class="sub" id="spMsg"></span></div>
            <div class="sec-h" style="margin-top:10px">Messages on the wire (exactly as sent and received)</div>
            <pre class="sp-wire" id="spWire">(nothing yet)</pre>
            <div class="two-lists">
              <div><div class="sec-h ok-h">The platform may send (3 values)</div><ul class="may">
                <li><code>ping</code>: connection test, SAXSdrive answers <code>pong</code></li>
                <li><code>start</code> with the file postfix <code>&lt;recipe_id&gt;_sample</code> or <code>_bkg</code>: runs the operator's measurement sequences once</li>
                <li><code>stop</code>: only when you press Send stop; finishes the current sequences, then ends the experiment</li>
                <li>and it listens for <code>finished</code>, <code>failed</code>, <code>canceled</code>, with its own timeout (SAXSdrive's is unreliable, p. 7)</li></ul></div>
              <div><div class="sec-h no-h">The platform never</div><ul class="never">
                <li>sends anything else: the driver refuses any other value</li>
                <li>moves the detector, sample, beam stop, absorber or slits (pysaxsdrive is not used)</li>
                <li>sets exposure, frames, positions or a temperature: all in the operator's experiment</li>
                <li>switches the X-ray source, kV / mA, vacuum, or overrides an interlock</li>
                <li>sends stop by itself, on a timeout, or when the app closes</li></ul></div>
            </div>
          </div>
'''

HEATER_CARD = f'''
          <div class="card heater-card" id="heaterCard">
            <div class="card-hd">{_ico("swaxs-ui-thermometer")} 3b · Reactor heater
              <span class="instr-now" id="heaterNow">through Beamline 1-5</span></div>
            <div class="instr-pick" role="radiogroup">
              <button class="hpick on" data-h="instrument" onclick="pickHeater('instrument')">
                <b id="hInstrTitle">Through the beamline (SPEC)</b><span id="hInstrSub">SPEC sets and reads it, as today</span></button>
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

SUMMARY_CARD = '''<div class="card run-summary" id="runSummary">
            <div class="rs-row"><span class="rs-k">Measuring with</span><b id="rsInstr"></b>
              <span class="rs-k">Heater</span><b id="rsHeater"></b>
              <span class="rs-k">Checks</span><b id="rsChecks"></b>
              <button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="goInstruments()">Change in Instruments</button></div>
            <div class="rs-msg" id="rsMsg"></div></div>'''

SP_DATA = '''
          <div class="card instr-only" data-for="saxspoint" style="display:none">
            <div class="card-hd">3 · Data collection (SAXSpoint 700, trigger only)</div>
            <div class="muted" style="margin-bottom:8px">Exposure, frames and the sample position are set by the operator in the
              SAXSdrive Automatic Experiment. The platform only says <b>when</b> (start) and <b>what to call it</b> (the postfix).</div>
            <div class="form2"><div class="grid2">
              <div><label>Measurement time of the experiment (s)</label><input type="number" id="spExp" value="300" step="10" min="1" oninput="spPostfix()"></div>
              <div><label>Our timeout margin (s)</label><input type="number" id="spMargin" value="120" step="10" min="10" oninput="spPostfix()"></div>
              <div><label>Sample keyword</label><input type="text" id="spSTag" value="sample" oninput="spPostfix()"></div>
              <div><label>Background keyword</label><input type="text" id="spBTag" value="bkg" oninput="spPostfix()"></div>
              <div><label>Trigger before the run ends (s)</label><input type="number" value="420" step="10" min="0"></div>
            </div>
            <div class="postfix" id="spPostfixOut"></div>
            </div>
            <div class="sec-h" style="margin-top:12px">How the data files reach the project</div>
            <div class="instr-pick" role="radiogroup">
              <button class="tpick on" data-t="local" onclick="pickTransfer('local')">
                <b>Local folder</b><span>the platform runs on the SAXSpoint PC (first test)</span></button>
              <button class="tpick" data-t="sftp" onclick="pickTransfer('sftp')">
                <b>SFTP</b><span>the platform runs on another PC: the calibration app's SFTP connection</span></button>
            </div>
            <div class="form2 tr-fields" data-for="local"><div class="grid2">
              <div class="span2"><label>SAXSdrive data folder (on this PC)</label><input type="text" value="D:\\SAXSdrive\\Data\\Auto_Run" style="width:100%"></div></div></div>
            <div class="form2 tr-fields" data-for="sftp" style="display:none"><div class="grid2">
              <div><label>Host (the SAXSpoint PC)</label><input type="text" value="192.168.100.1"></div>
              <div><label>Port</label><input type="number" value="22"></div>
              <div><label>Username</label><input type="text" value="saxs_readonly"></div>
              <div><label>Key file (or a password, asked each session, never saved)</label><input type="text" value="~/.ssh/saxspoint_ed25519"></div>
              <div class="span2"><label>Remote SAXSdrive data folder</label><input type="text" value="/D:/SAXSdrive/Data/Auto_Run" style="width:100%"></div></div></div>
            <div class="form2"><div class="grid2">
              <div class="span2"><label>Into the project</label><input type="text" value="<project>/2D/SAXS/" style="width:100%" disabled></div>
              <div><label>Wait for the file after "finished" (s)</label><input type="number" value="120" min="10"></div>
              <div><label>Size unchanged before copying (s)</label><input type="number" value="3" min="1"></div></div></div>
            <div class="btn-row" style="align-items:center"><button class="btn btn-ghost" onclick="testTransfer()">Test the data source (read only)</button>
              <span class="sub" id="trMsg"></span></div>
            <ul class="tr-rules">
              <li><b>Read only</b> on the SAXSpoint PC: files are listed and read, never moved, renamed or deleted there.</li>
              <li>A file is copied only once its size has stopped changing, as <code>.part</code> then renamed: the pipeline never sees half a file.</li>
              <li>"finished" counts only when the file with that postfix has arrived; none within the wait time is an alert.</li>
              <li>Copying into the SAXSdrive folder itself is refused. Switching Local / SFTP changes nothing downstream.</li></ul></div>
            <div class="muted" style="margin-top:6px">A lab source is about 1,000 times weaker than the beamline: minutes per profile.
              Processing the NeXus files (calibration, normalisation, transmission) is a later step.</div>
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
.sp-steps{padding:8px 12px;border:1px dashed var(--border-strong);border-radius:10px;margin-bottom:10px}
.sp-steps ol{margin:4px 0 8px 18px;padding:0;font-size:13.5px;line-height:1.6}.sp-steps .op{margin:2px 6px 2px 0}
.sp-wire{font-size:12px;background:var(--surface2);border:1px solid var(--border);border-radius:8px;padding:8px 10px;max-height:170px;overflow:auto;white-space:pre-wrap}
.dot.warn{background:var(--warn)}.dot.busy{background:var(--info)}.dot.bad{background:var(--err)}
.postfix{margin:8px 0;font-size:13px}.hpick:disabled{opacity:.5;cursor:not-allowed}
/* v6: no grey text. The shared tokens make secondary text grey (--muted, --faint);
   here they take the main text colour, per theme. */
html:root:not([data-theme="dark"]){--muted:#111827;--faint:#1f2937;--txt:#111827}
html:root[data-theme="dark"]{--muted:#e7e9ee;--faint:#d7dbe2}
html:root:not([data-theme="dark"]){--sf:17,24,39}
html body #sidebar .nav-section-label,html body #sidebar .nav-btn,html body #sidebar .nav-hint,
html body #logo-sub{color:rgb(var(--sf))!important}
#sidebar .nav-btn.soon{opacity:1}
.run-summary{border-color:var(--accent)}.rs-row{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;font-size:14px}
.rs-k{color:var(--muted);font-size:12.5px}.rs-msg{margin-top:6px;font-size:13px;color:var(--muted)}.rs-msg:empty{display:none}.rs-msg.err{color:var(--err)}
.okt{color:var(--ok)}.warnt{color:var(--warn)}
.tpick{display:flex;flex-direction:column;gap:2px;text-align:left;padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--surface2);color:var(--text);cursor:pointer}
.tpick span{font-size:12px;color:var(--muted)}.tpick.on{border-color:var(--accent);outline:2px solid var(--accent);outline-offset:-1px}
.tr-fields{margin-top:10px}.tr-rules{margin:8px 0 0 18px;padding:0;font-size:13px;line-height:1.6}
.mode-note{margin-top:8px;font-size:13px;padding:7px 10px;border-radius:8px;border-left:3px solid var(--info);background:var(--surface2)}
.mode-note.real{border-left-color:var(--err)}
.heater-row{margin:10px 0}.heater-row select{margin-left:8px}
.instr-badge{font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px;border:1px solid var(--accent);color:var(--accent);white-space:nowrap}
'''

JS = r'''
let INSTR='beamline', HEATER='instrument', HTESTED=false;
function modeNow(){ return (window._backend||'mock')==='real'?'Hardware':'Simulation'; }
function heaterLabel(){ return HEATER==='none'?'none (room temperature)':HEATER==='separate'?'separate controller':'through SPEC'; }
// what "Simulation" means for the chosen instrument
const TWIN={beamline:'Simulation: a simulated Beamline 1-5. No X-rays and no SPEC: the reactor\'s own simulator writes synthetic 2D frames for each recipe, seconds per shot, with a simulated SPEC temperature ramp.',
  saxspoint:'Simulation: a simulated SAXSpoint 700. No X-rays and no SAXSdrive: a simulated SAXSdrive Command Interface (src/beamline/saxspoint.py) answers ping / start / stop exactly as the manual describes, minutes per measurement.'};
const REAL={beamline:'Hardware: the real Beamline 1-5 through the SPEC bServer.',saxspoint:'Hardware: the real SAXSpoint 700 through SAXSdrive at 192.168.100.1:12345, trigger only.'};
function modeRefresh(){ const n=document.getElementById('modeNote'); if(n){ n.textContent=(modeNow()==='Simulation'?TWIN:REAL)[INSTR]; n.className='mode-note '+(modeNow()==='Simulation'?'sim':'real'); }
  const b=document.getElementById('instrBadge'); if(b) b.textContent=`${modeNow()} · ${INAME[INSTR]} · Heater: ${heaterLabel()}`;
  const h=document.getElementById('routeHint'); if(h) h.textContent='Continuous flow, five pumps, SAXS/WAXS on '+(INSTR==='saxspoint'?'the lab SAXSpoint 700':'beamline 1-5')+(modeNow()==='Simulation'?' (simulated).':'.'); }
setInterval(modeRefresh, 700);
let TRANSFER='local';
function pickTransfer(t){ TRANSFER=t; document.querySelectorAll('.tpick').forEach(b=>b.classList.toggle('on',b.dataset.t===t));
  document.querySelectorAll('.tr-fields').forEach(f=>f.style.display=f.dataset.for===t?'':'none'); document.getElementById('trMsg').textContent=''; }
function testTransfer(){ const m=document.getElementById('trMsg');
  m.textContent = TRANSFER==='local' ? '✓ local folder D:\\SAXSdrive\\Data\\Auto_Run: 37 file(s) visible (nothing copied)'
    : '✓ sftp://saxs_readonly@192.168.100.1/D:/SAXSdrive/Data/Auto_Run: 37 file(s) visible (nothing copied)'; }
function readiness(){ const why=[];
  if(INSTR==='saxspoint' && SP.last!=='pong') why.push('SAXSpoint: the operator starts the Automatic Experiment, then Ping must answer');
  if(HEATER!=='none' && !HTESTED) why.push('heater: run Test the heater');
  return why; }
function summaryRefresh(){ const i=document.getElementById('rsInstr'); if(!i) return;
  i.textContent=`${INAME[INSTR]} (${modeNow()==='Simulation'?'simulated':'real'})`;
  document.getElementById('rsHeater').textContent=heaterLabel()+(HEATER==='none'?', room-temperature recipes only':(HTESTED?', tested ✓':', not tested'));
  const why=readiness(), c=document.getElementById('rsChecks');
  c.textContent=why.length?`${why.length} to do`:'passed ✓'; c.className=why.length?'warnt':'okt';
  const m=document.getElementById('rsMsg'); if(!m.dataset.sticky) m.textContent=why.length?'Before Start: '+why.join('; ')+'.':''; }
setInterval(summaryRefresh, 700);
function goInstruments(){ const t=document.querySelector('.toptab[data-tab="test"]'); if(t) t.click(); }
(function(){ const orig=window.startClicked;
  window.startClicked=function(){ const why=readiness();
    if(why.length){ const m=document.getElementById('rsMsg'); m.dataset.sticky='1';
      m.textContent='Start refused: '+why.join('; ')+'. Fix it in Instruments.'; m.className='rs-msg err';
      setTimeout(()=>{ delete m.dataset.sticky; m.className='rs-msg'; summaryRefresh(); },4000); return; }
    return orig && orig.apply(this, arguments); }; })();
function heaterRefresh(){
  spSyncHeater();
  document.querySelectorAll('.hpick').forEach(b=>b.classList.toggle('on',b.dataset.h===HEATER));
  if(INSTR!=='saxspoint') document.getElementById('hInstrSub').textContent='SPEC sets and reads it, as today'+(modeNow()==='Simulation'?' (simulated ramp in Simulation)':'');
  document.getElementById('heaterNow').textContent=heaterLabel();
  document.getElementById('sepRow').style.display=HEATER==='separate'?'':'none';
  modeRefresh();
  const t=[...document.querySelectorAll('#page-test .muted')].find(e=>/Ramps to the recipe temperature/.test(e.textContent));
  if(t) t.textContent = HEATER==='none' ? 'No heater: only room-temperature recipes run.'
     : `Ramps to the recipe temperature (${HEATER==='separate'?'separate controller':'via SPEC'}${modeNow()==='Simulation'?', simulated':''}) and holds the pumps until it is reached.`;
  renderHeaterChecks(); }
function renderHeaterChecks(){ const rows=[];
  if(HEATER==='none') rows.push(['–','Heater','none chosen: heated recipes are refused']);
  else { rows.push([HTESTED?'✓':'!','Live reading', HTESTED?'24.9 °C → 25.3 °C over 10 s (changing, fresh)':'not tested yet']);
         rows.push([HTESTED?'✓':'!','Safety', HTESTED?'arming gate, T_max cut-out, stale-reading fault: active':'inactive until the test passes']); }
  document.getElementById('heaterChecks').innerHTML=rows.map(([m,k,v])=>`<tr><td>${m}</td><td><b>${k}</b></td><td class="muted">${v}</td></tr>`).join(''); }
function pickHeater(h){ if(h===HEATER) return; const st=_stateNow(), m=document.getElementById('heaterMsg');
  if(!['idle','ready'].includes(st)){ m.textContent=`Refused: the reactor is ${st}. Change the heater only when idle with an empty queue.`; return; }
  HEATER=h; HTESTED=false; m.textContent=h==='none'?'Heater off: room-temperature recipes only.':'Changed: test the heater before a heated run.'; heaterRefresh(); spRenderChecks(); }
function testHeater(){ const m=document.getElementById('heaterMsg');
  if(HEATER==='none'){ m.textContent='Nothing to test: no heater chosen.'; return; }
  HTESTED=true; m.textContent='Test passed: a live, changing reading.'; renderHeaterChecks(); spRenderChecks(); }
function tryRecipe(T){ const m=document.getElementById('heaterMsg'), heated=T>30;
  if(!heated){ m.textContent=`${T} °C: accepted (room temperature, any heater setting).`; return; }
  if(HEATER==='none'){ m.textContent=`${T} °C: REFUSED, no heater chosen.`; return; }
  if(!HTESTED){ m.textContent=`${T} °C: REFUSED, the heater has not passed its test.`; return; }
  m.textContent=`${T} °C: accepted, heater ${heaterLabel()}; the pumps wait until it is reached.`; }
const INAME={beamline:'Beamline 1-5',saxspoint:'SAXSpoint 700'};
function _stateNow(){ return (document.getElementById('state')||{}).textContent||'idle'; }
function pickInstr(i){
  if(i===INSTR) return;
  const st=_stateNow(), m=document.getElementById('instrMsg');
  if(!['idle','ready'].includes(st)){ m.className='instr-msg err';
    m.textContent=`Refused: the reactor is ${st}. Switch instruments only when idle with an empty queue.`; return; }
  if(!confirm(`Switch the measurement instrument to ${INAME[i]}?\n\n${INAME[INSTR]} is disconnected first. Nothing can be sent to it until you switch back.`)) return;
  document.getElementById('heaterMsg').textContent='';     // a message never outlives its choice
  INSTR=i; document.querySelectorAll('.ipick').forEach(b=>b.classList.toggle('on',b.dataset.i===i));
  document.querySelectorAll('.instr-only').forEach(c=>c.style.display=c.dataset.for===i?'':'none');
  document.querySelectorAll('.spec-only').forEach(c=>c.style.display=i==='saxspoint'?'none':'');
  document.getElementById('instrNow').textContent=INAME[i];
  m.className='instr-msg'; m.textContent=`${INAME[i]} active. ${i==='saxspoint'?'The operator starts the Automatic Experiment in SAXSdrive, then Ping. Heated runs need a separate heater controller.':''}`;
  HTESTED=false; heaterRefresh(); spRender(); spRenderChecks(); modeRefresh();
}
// a simulated SAXSdrive, the same behaviour as src/beamline/saxspoint.py (SaxsdriveSim)
let SP={ae:'stopped', conn:false, failNext:false, timer:null, postfix:'', last:''};
const SPST={stopped:['Experiment not running','the platform cannot connect until the operator starts it','bad'],
  waiting:['Waiting for a trigger','Automatic Experiment running · Trigger sequence · 192.168.100.1:12345','ok'],
  measuring:['Measuring','the operator\'s sequences are running','busy']};
function wire(dir, value, postfix, exc){ const w=document.getElementById('spWire'); if(w.textContent==='(nothing yet)') w.textContent='';
  w.textContent+=`${dir==='out'?'→ sent    ':'← received'} {"NexusFilePostfix": "${postfix||''}", "Value": "${value}", "ExceptionText": "${exc||''}"}\n`; w.scrollTop=1e9; }
function spRender(){ const [a,b,c]=SPST[SP.ae==='measuring'?'measuring':SP.ae];
  document.getElementById('spState').textContent=SP.ae==='measuring'?`Measuring ${SP.postfix}`:a;
  document.getElementById('spSub').textContent=b+(SP.conn?' · connected':'');
  document.getElementById('spDot').className='dot '+c; }
function spRenderChecks(res){ const t=document.getElementById('spChecks'); if(!t) return;
  const exp=+(document.getElementById('spExp')||{value:300}).value, mar=+(document.getElementById('spMargin')||{value:120}).value;
  const rows=[['Automatic Experiment running', SP.ae==='stopped'?'no: the operator starts it in SAXSdrive':'yes, waiting in the Trigger sequence', SP.ae==='stopped'?'bad':'ok'],
    ['SAXSdrive answers ping', SP.last==='pong'?'pong ✓':'not checked yet: press Ping', SP.last==='pong'?'ok':'warn'],
    ['Our own timeout', `${exp+mar} s (measurement ${exp} s + margin ${mar} s)`, 'ok'],
    ['Heater', HEATER==='none'?'none: room-temperature recipes only':HEATER==='separate'?(HTESTED?'separate controller, tested':'separate controller, not tested yet'):'not possible with a trigger-only SAXSpoint', HEATER==='separate'&&!HTESTED?'warn':HEATER==='instrument'?'bad':'ok']];
  t.innerHTML=rows.map(([k,v,c])=>`<tr><td>${c==='ok'?'✓':c==='warn'?'!':'✕'}</td><td><b>${k}</b></td><td class="muted">${v}</td></tr>`).join(''); }
function spRunChecks(){ spRenderChecks(); }
function spConnect(){ if(SP.ae==='stopped'){ spMsg('Cannot connect: start the Automatic Experiment in SAXSdrive first (manual p. 5).'); return false; } SP.conn=true; return true; }
function spMsg(t){ document.getElementById('spMsg').textContent=t; }
function spOpStart(){ if(SP.ae!=='stopped') return; SP.ae='waiting'; SP.conn=false; SP.last=''; spMsg('The operator started the experiment: SAXSdrive opened port 12345.'); spRender(); spRenderChecks(); }
function spOpStop(){ if(SP.ae==='stopped') return; clearTimeout(SP.timer);
  if(SP.conn) wire('in','canceled',SP.ae==='measuring'?SP.postfix:'','canceled');
  SP.ae='stopped'; SP.conn=false; SP.last=''; spMsg('Operator pressed stop: canceled; the experiment and the connection are closed.'); spRender(); spRenderChecks(); }
function spFailNext(){ SP.failNext=true; spMsg('The next measurement will end "failed".'); }
function spPing(){ if(!spConnect()) return; wire('out','ping'); wire('in','pong'); SP.last='pong'; spMsg('pong: connected and answering.'); spRender(); spRenderChecks(); }
function spTrigger(postfix, done){ if(!spConnect()) return;
  if(SP.ae==='measuring'){ spMsg('Already measuring: the platform waits for "finished" before the next trigger.'); return; }
  SP.ae='measuring'; SP.postfix=postfix; wire('out','start',postfix); spRender();
  SP.timer=setTimeout(()=>{ if(SP.ae!=='measuring') return;
    if(SP.failNext){ SP.failNext=false; wire('in','failed',postfix,'detector not ready'); SP.ae='stopped'; SP.conn=false;
      spMsg(`failed: "detector not ready". The experiment stopped; the run is held and you are alerted. The operator restarts it.`); spRender(); spRenderChecks(); return; }
    wire('in','finished',postfix); SP.ae='waiting'; spMsg(done||`finished: waiting for the file ending in ${postfix} (${TRANSFER==='local'?'local folder':'SFTP'}) … copied to 2D/SAXS/ once its size settled (exact name pattern to confirm on the instrument)`); spRender(); }, 1800); }
function spTestShot(){ const st=_stateNow(); if(!['idle','ready'].includes(st)){ spMsg('Refused: a test trigger only when the reactor is idle.'); return; } spTrigger('test_001'); }
function spSendStop(){ if(!SP.conn){ spMsg('Not connected: nothing to stop.'); return; }
  if(!confirm('Send "stop" to SAXSdrive?\n\nThe current sequences finish, then the Automatic Experiment ends and the connection closes. The operator must start it again before the next measurement.')) return;
  wire('out','stop'); clearTimeout(SP.timer); SP.ae='stopped'; SP.conn=false; SP.last='';
  spMsg('stop sent: the experiment ends after the current sequences; no status message comes back after stop (p. 2).'); spRender(); spRenderChecks(); }
function spPostfix(){ const o=document.getElementById('spPostfixOut'); if(!o) return;
  const s=document.getElementById('spSTag').value, b=document.getElementById('spBTag').value;
  const ok=v=>/^[A-Za-z0-9_\-]{1,32}$/.test(v), ex=[`Run4_r013_${s}`,`Run4_r013_${b}`];
  o.innerHTML='File postfix: '+ex.map(v=>`<code>${v}</code> (${v.length} characters${ok(v)?(v.length>12?', longer than the 12 the manual recommends':''):', NOT allowed: file-name characters only'})`).join(' · ');
  spRenderChecks(); }
function spSyncHeater(){ const b=document.querySelector('.hpick[data-h="instrument"]'); if(!b) return;
  const sp=INSTR==='saxspoint'; b.disabled=sp;
  if(sp){ document.getElementById('hInstrTitle').textContent='Through the X-ray instrument';
    document.getElementById('hInstrSub').textContent='not possible with a trigger-only SAXSpoint: the experiment holds its own temperature, the platform cannot set or read it';
    if(HEATER==='instrument'){ HEATER='none'; HTESTED=false; document.getElementById('heaterMsg').textContent='Heater set to None: a trigger-only SAXSpoint cannot run the heater. Choose a separate controller for heated runs.'; } }
  else { document.getElementById('hInstrTitle').textContent='Through the beamline (SPEC)'; } }
document.addEventListener('DOMContentLoaded',()=>{ spRender(); spPostfix(); spRenderChecks(); heaterRefresh(); modeRefresh(); });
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
    html = html.replace('<b>3.</b> Beamline test shot', '<b>3.</b> Measurement instrument and heater', 1)
    tab = '<button class="toptab active" data-tab="test">Hardware test</button>'
    assert html.count(tab) == 1
    html = html.replace(tab, '<button class="toptab active" data-tab="test" title="Choose and check what is connected: pumps, X-ray instrument, heater">Instruments</button>', 1)
    auto = '<section class="page" id="page-auto">'
    assert html.count(auto) == 1
    html = html.replace(auto, auto + "\n          " + SUMMARY_CARD, 1)
    temp = '<div class="card">\n      <div class="card-hd"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-thermometer"/></svg> 4 · Reactor temperature</div>'
    assert html.count(temp) == 1
    html = html.replace(temp, HEATER_CARD + "\n          " + temp, 1)
    # a badge next to the state pill says which instrument is live
    html = html.replace('<span class="state-pill" id="state">idle</span>',
                        '<span class="state-pill" id="state">idle</span> <span class="instr-badge" id="instrBadge">Simulation · Beamline 1-5 · Heater: through SPEC</span>', 1)
    html = html.replace("</style>", CSS + "</style>", 1)
    html = html.replace("</body>", f"<script>{JS}</script></body>", 1)
    html = html.replace("<title>Autonomous Synthesis · SWAXS</title>",
                        "<title>Measurement instrument · mockup</title>", 1)
    ribbon = ('<div style="background:#1d4ed8;color:#fff;font-size:13px;text-align:center;padding:3px 8px;flex:none">'
              "Mockup v7 · data by Local folder or SFTP · Instruments tab: choose and check what is connected · Autonomous setup: the run · nothing is sent anywhere</div>")
    html = html.replace('<body class="swaxs-shell">', '<body class="swaxs-shell">\n' + ribbon, 1)
    OUT.write_text(html, encoding="utf-8")
    return OUT


if __name__ == "__main__":
    p = build()
    print(p.relative_to(ROOT), p.stat().st_size // 1024, "KB")
