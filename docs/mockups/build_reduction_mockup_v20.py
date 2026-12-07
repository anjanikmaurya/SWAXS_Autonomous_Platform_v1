"""
docs/mockups/build_reduction_mockup_v20.py: the Reduction app with an instrument
choice on the left, runnable without the app (November 2026, brainstorm).

Layout (as in the reactor): the LEFT column chooses the instrument,
**SSRL BL 1-5** or **SAXSpoint 700**; the horizontal tabs are **Setup** and
**Run & monitor** for that instrument.

* SSRL BL 1-5 is the REAL page (reduction/templates/index.html), unchanged, with
  its backend stubbed out: nothing in the beamline path changes.
* v20: image rebinning renamed 'Coarser 2D grid', shown only when a 2D output is ticked and
  never applied to the 1D curve; explained in the step 6 Guide.
* v19: number of points automatic (radial pixels ÷ k, k = 2), or fixed width / number / log;
  1D rebinning by averaging or per decade, resampling marked display only; a log-binned
  copy for fitting; the reasoning in the step 6 Guide.
* v18: checked against SAXSanalysis and the literature: merge weights ∝ I/σ² (SAXSanalysis
  8.4); polarisation p = 0 by default (unpolarised source); Pauw step codes only where
  checked; q check cited to Pauw 2013; LaB6 and polygon masks marked as platform extras;
  log bins marked extra; counting error after the detector count-rate correction noted;
  partial absolute units as in SAXSanalysis 7.3.4.
* v17: each Guide also lists every input of its step: what it means, default, range or
  units, and its reference.
* v16: every step card has Settings | Guide tabs; the guide says what the step does, how
  to set it, the defaults and when to change them, what to watch out for, how to check it,
  and the references.
* v15: every integration type has a numbered schematic on a simulated 2D image (region
  used, beam centre, numbered marks) and a sketch of the output it gives.
* v14: the waiting rules sit with the step they affect (file complete: card 1; all tiles:
  card 7; all configurations: card 8); number boxes keep a short width.
* v13 (after the usability audit): masks in one card, provided or created as on the
  1-5 side; duplicates removed (mask column, dummy, error model, template, WAXS-module
  centre); 'Ready to watch' checklist and a 'Test on one file' button at the top; cards
  collapse to a one-line summary; plain labels; detector information folded into card 1;
  info-only rows in a Details fold; linked options (GISAXS, merge after background).
* v12: no 'Samples found' table: set up before the measurement, the app reduces each
  measurement as it arrives (Watch for new files), like the beamline; calibration standards
  skipped by name; panorama / configuration waits with time-outs; thickness and composition
  only with absolute units, one value or by sample name; pairing in the Background app.
* v11: every choice shows only its own options (select, tick or pill opens its settings);
  the SAXSanalysis tool settings completed from the manual and the reference templates
  (frame averager per-file output, mask shapes and unmask, threshold reset, beamline fit
  reflections / n0 / opening angle / Update overlay / Fit / Apply / Show calibration, beam
  centre recalculation, align fit or angle, Q transformation GISAXS projection, binning
  auto / fixed, Binning 2D combiner auto / manual grid and sum / average, SDD-range merge,
  export folders and name options, desmear profile preparation and iterations).
* v10: Run & monitor is the beamline tab itself; samples / background / thickness and
  'Test on one file' move into Setup; every kind of integration (radial, sectors, azimuthal,
  cake, q-map, line cuts, GISAXS; statistic per bin, pixel splitting, error model); audit
  fixes for the downstream apps (beamline file names with index and detector, beamline
  footer keys, Background at fixed scale 1.0, extra integrations in an extra/ folder).
* v9: every function of v2 to v8 (processing order strip; read and file contents;
  masks in one card; frames and counting error; detector flags; geometry with the
  beamline parameter fit and q check; normalisation per term with volume and mass units,
  T check, self-absorption; integration with 2D / 1D rebinning; panorama 1D and 2D
  outputs; merge and output with exports; literature), cards in the correction order of
  Pauw et al. 2017; Run & monitor with samples, files, last-file image / beam / T / 1D
  (your LaB6 files), corrections used, comparison with SAXSanalysis, report, log.
* v8: v7 without the 'After reduction' card: background subtraction and the analysis
  tools stay in the Background and Analysis apps, as for the beamline.
* v7: v6 without the Sample & beam card (the lab files carry flux and transmission): the
  source sits in the Detector and beam card, the Φ/T fallback in Advanced, thickness and
  background per sample in Run & monitor, composition and density only in the analysis rows
  that need them.
* v6: v5 plus every remaining SAXSanalysis option in its card (beamline parameter fit,
  align image, zero point by click, binning 2D / 1D, resampling, Phi/T fallback, matrix,
  WAXS-module merge, NeXus / Born Again export, desmear, absolute-scale check), an
  'After reduction' card for the SAXSanalysis tools that run in other apps, and in Run &
  monitor the files / background / thickness table, the beam and T check and the report.
* v5 (Dec 2026, after v4): SAXSpoint 700 now has exactly the beamline page's
  cards, order and controls (Directories, Calibration & mask files, Detector +
  Sample & beam, Processing options, Detector positions, pyFAI integration,
  Advanced, Save/load; Run & monitor: Controls + Live log). Every SAXSpoint and
  SAXSanalysis option sits inside the matching card; the reference data
  (Data_local/SAXSpoint700) give the defaults and the test input only.
* (v1 text) SAXSpoint 700 is new: every reduction and correction step of Anton Paar's
  SAXSanalysis (manual D21IB012EN-H, chapters 6.2 and 8) as numbered steps, with a
  simulated EIGER2 R 1M image and 1D preview, and a Run & monitor tab. The output
  is the same 1D .dat as the beamline, so the rest of the pipeline is unchanged.
  SAXSanalysis tools that belong to other apps (background subtraction, Guinier,
  Porod, size distribution, ...) are listed with where they live.

Where values sit inside a SAXSdrive file is NOT in the manuals: the mockup shows
them as "from the file" and the real file will fix the paths.

    python docs/mockups/build_reduction_mockup_v20.py  ->  docs/mockups/reduction_mockup_v20.html
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / "reduction" / "templates"
OUT = Path(__file__).with_name("reduction_mockup_v20.html")
PROJECT = "/Users/akmaurya/Desktop/Data_local/Auto_Run"

# ── stand-in backend for the real beamline page (no Flask) ───────────────────
FAKE = r"""
<script>
(function(){
  var P='%PROJECT%';
  var ans={'/api/project':{project_root:P},'/api/monitor/status':{monitoring:false}};
  window.fetch=function(u){var k=String(u).split('?')[0];
    var b=ans[k]||{ok:true,message:'mockup: nothing is saved or run'};
    return Promise.resolve({ok:true,status:200,json:function(){return Promise.resolve(b);},
                            text:function(){return Promise.resolve(JSON.stringify(b));}});};
  window.EventSource=function(){this.close=function(){};};
})();
</script>
""".replace("%PROJECT%", PROJECT)

# ── layout additions (instrument rail + top tabs) ─────────────────────────────
CSS = r"""
<style>
/* mockup: instrument rail on the left, Setup | Run & monitor on top */
#main .toptabbar{flex:none;padding:0 22px 0 48px}
.inst-sub{display:block;font-size:12px;font-weight:400;opacity:.8;margin-top:1px}
.mk-ribbon{background:#1d4ed8;color:#fff;font-size:13px;text-align:center;padding:3px 8px;flex:none}
/* SAXSpoint panels */
.sp-wrap{display:grid;grid-template-columns:minmax(0,1fr) 420px;gap:18px;align-items:start}
.sp-side{position:sticky;top:0;display:flex;flex-direction:column;gap:18px;max-width:460px}
@media (max-width:1250px){.sp-wrap{grid-template-columns:1fr}.sp-side{position:static}}
.sp-steps{font-size:14px;color:var(--muted);background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:10px 14px}
.sp-steps b{color:var(--txt)}
.stepno{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;
  background:var(--accent);color:#fff;font-size:12px;margin-right:6px;letter-spacing:0}
.fromfile{font-family:var(--mono);font-size:13px;color:var(--txt);background:var(--surface2);border:1px dashed var(--border-strong);
  border-radius:6px;padding:5px 9px}
.tagsrc{align-self:flex-start;display:inline-block;font-size:11px;font-weight:700;padding:1px 7px;border-radius:999px;border:1px solid var(--ok);color:var(--ok);margin:3px 0 0 6px;letter-spacing:0;text-transform:none}
.tagsrc.todo{border-color:var(--warn);color:var(--warn)}
.fromfile{align-self:flex-start}
.sp-tbl{width:100%;border-collapse:collapse;font-size:14px}
.sp-tbl th{text-align:left;font-weight:600;color:var(--muted);border-bottom:1px solid var(--border);padding:6px 6px}
.sp-tbl td{border-bottom:1px solid var(--border);padding:6px 6px;vertical-align:top}
.sp-tbl td.mono{font-family:var(--mono);font-size:13px}
.sp-chk{display:flex;flex-wrap:wrap;gap:6px 18px;padding-top:6px}
.sp-chk label{display:inline-flex;gap:6px;align-items:center;font-size:15px;color:var(--txt);font-weight:500;cursor:pointer}
.sp-eq{font-family:var(--mono);font-size:14px;background:var(--surface2);border-radius:6px;padding:8px 10px;margin-top:8px;color:var(--txt)}
.sp-sub{display:none;margin-top:8px}
.sp-sub.on{display:block}
canvas.sp-cv{width:100%;display:block;border-radius:8px;background:#000}
.sp-legend{font-size:13px;color:var(--muted);margin-top:6px;line-height:1.7}
.sp-legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 4px 0 10px;vertical-align:-1px}
#readyCard .card-hd,#testCard .card-hd{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
#tab-sp-setup .ir input[type=number]{flex:0 0 auto}
.itype{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px 18px;align-items:start;padding:10px 0;border-bottom:1px solid var(--border)}
.itype:last-of-type{border-bottom:0}
.ifig{display:flex;align-items:center;gap:4px;flex-wrap:wrap;width:290px}
.ifig svg{border-radius:6px;background:var(--surface2)}
.ifig-arrow{color:var(--muted);font-size:16px}
.ifig-cap{font-size:12px;line-height:1.45;color:var(--muted);width:280px}
@media (max-width:1100px){.itype{grid-template-columns:1fr}}
.ctabs{display:flex;gap:4px;margin:-6px 0 10px}
.ctab{border:1px solid var(--border-strong);background:transparent;color:var(--muted);border-radius:6px;padding:3px 12px;font:inherit;font-size:13px;cursor:pointer}
.ctab.on{background:var(--accent);border-color:var(--accent);color:#fff}
.card.closed .ctabs,.card.closed .cguide{display:none!important}
.cguide{font-size:14px;line-height:1.6;color:var(--txt);display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:4px 26px}
.cguide h4{margin:8px 0 4px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:var(--accent)}
.cguide p,.cguide ul,.cguide ol{margin:0 0 6px}.cguide ul,.cguide ol{padding-left:20px}
.cguide .gsec:first-child{grid-column:1/-1}
.cguide .ginputs{grid-column:1/-1}.gtbl td{font-size:13px;vertical-align:top}.gtbl td:first-child{white-space:nowrap}.cguide .gref{font-size:13px;color:var(--muted)}
.card.closed .fg{display:none}
.csum{font-size:13px;color:var(--muted);margin:-8px 0 10px;font-family:var(--mono)}
.card:not(.closed) .csum{display:none}
.subopt{margin:6px 0 2px 4px;padding:6px 10px;border-left:2px solid var(--accent);display:flex;flex-direction:column;gap:6px;background:rgba(127,127,127,.04);border-radius:0 6px 6px 0}
.subopt .subopt{border-left-color:var(--border-strong)}
.itype{margin:2px 0 6px}
.chain{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--border-strong);border-radius:999px;padding:3px 10px 3px 4px;font-size:13px;color:var(--txt);background:var(--surface2);cursor:pointer}
.chip .n{width:20px;height:20px;border-radius:50%;background:var(--accent);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700}
.where{font-size:11px;font-weight:700;padding:1px 8px;border-radius:999px;margin-left:8px;letter-spacing:0;text-transform:none;vertical-align:2px;border:1px solid}
.w2d{color:#7c3aed;border-color:#7c3aed}.w1d{color:#0e7490;border-color:#0e7490}
.sp-tbl input{width:100%;padding:6px 9px;font-size:14px}
.sp-logbox{flex:1;min-height:220px;font-family:var(--mono);font-size:13px;line-height:1.7;overflow:auto;background:var(--surface2);border-radius:8px;padding:10px 12px}
.sp-logbox .lg-ok{color:var(--ok)} .sp-logbox .lg-dim{color:var(--muted)}
.st-done{color:var(--ok);font-weight:700}.st-run{color:var(--warn);font-weight:700}.st-rev{color:var(--err);font-weight:700}
details.sp-more{margin-top:6px}details.sp-more summary{cursor:pointer;font-weight:600;color:var(--txt)}
</style>
"""

SIDEBAR = r"""
<nav id="sidebar">
  <div class="nav-section-label">Instrument</div>
  <button class="nav-btn active" data-inst="bl" onclick="pickInst('bl')"><span class="nav-icon"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-beam"/></svg></span>
    <span>SSRL BL 1-5<span class="inst-sub">SPEC · .raw + CSV/PDI</span></span></button>
  <button class="nav-btn" data-inst="sp" onclick="pickInst('sp')"><span class="nav-icon"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-flask"/></svg></span>
    <span>SAXSpoint 700<span class="inst-sub">SAXSdrive · .h5z (NeXus)</span></span></button>
  <div style="padding:14px 16px;font-size:13px;line-height:1.5;color:rgba(var(--sf),.75)">
    Follows the reactor's instrument (Instruments tab). Both write the same 1D .dat to
    <code>1D/SAXS/Reduction</code>, so Average, Background, Quality and Analysis work the same.</div>
</nav>
"""

TOPTABS = r"""
  <div class="toptabbar">
    <button class="toptab active" data-t="setup" onclick="pickTab('setup')">Setup</button>
    <button class="toptab" data-t="run" onclick="pickTab('run')">Run &amp; monitor</button>
    <span id="instNote" style="margin-left:auto;align-self:center;font-size:13px;color:var(--muted)">SSRL BL 1-5</span>
  </div>
"""

# ── SAXSpoint 700: Setup ──────────────────────────────────────────────────────

# ── v5: SAXSpoint 700 laid out exactly like the BL 1-5 page ───────────────────
# Same cards, same order, same form grid (.fg label | cell), same controls; the
# SAXSpoint options sit inside the matching card. Defaults are taken from the
# reference data (Data_local/SAXSpoint700, Ni zeolites, Oct-Nov 2026).
EXP = "/Users/akmaurya/Desktop/Data_local/SAXSpoint700/Ozge_Anjani/Ni_zeolites_10292026"


def ico(n):
    return f'<svg class="ico" aria-hidden="true"><use href="#swaxs-{n}"/></svg>'


def row(label, cell, note=""):
    n = f'<span class="fnote">{note}</span>' if note else ""
    return f'<label>{label}</label>\n        <div class="cell">{cell}{n}</div>\n'


def ir(inner):
    return f'<div class="ir">{inner}</div>'


def tog(id_, on, text):
    return (f'<div class="tog-wrap"><label class="tog"><input type="checkbox" id="{id_}"{" checked" if on else ""}>'
            f'<span class="tog-sl"></span></label><span style="font-size:14px;color:var(--muted);">{text}</span></div>')



# ── v9: everything from v2-v8, in the order of the literature, beamline layout ─
# Card order = correction order of Pauw et al. 2017 (DS read, MK mask, PU counting
# error, DT/DC/FL detector, geometry, TI/FF/TR/SA/PO normalisation, integration,
# combine, TH thickness), with the SAXSanalysis tool names (D21IB012EN-H).
DATA_SP = Path(__file__).with_name("data") / "saxspoint_preview.json"


def card(n, icon, title, code, body, cid=""):
    tag = {"2d": '<span class="where w2d">on 2D</span>', "21": '<span class="where w2d">2D → 1D</span>',
           "1d": '<span class="where w1d">on 1D</span>', "": ""}[code]
    num = f'<span class="stepno">{n}</span>' if n else ""
    return (f'\n    <div class="card"{f" id={chr(34)}{cid}{chr(34)}" if cid else ""}>\n      <div class="card-hd">{ico(icon)} {num}{title}{tag}</div>\n'
            f'      <div class="fg">\n{body}      </div>\n    </div>\n')


def chk(lbl, on=True, extra=""):
    return f'<label class="inline" style="gap:6px"><input type="checkbox"{" checked" if on else ""}{extra}><span>{lbl}</span></label>'


ORDER = """
    <div class="card"><div class="card-hd">{ico} Processing order</div>
      <div class="fnote" style="margin-bottom:8px">Each card below is one step, in the correction order of Pauw et al. (<i>J. Appl. Cryst.</i> 50, 1800, 2017) with the SAXSanalysis tool it replaces. Pixel corrections run on the 2D image before integration; combining and scaling run on 1D. Click a step to go to its card.</div>
      <div class="chain" id="spChain"></div></div>
""".replace("{ico}", ico("ui-bars"))

S1 = (row('Data directory (2D)', ir(f'<input type="text" value="{EXP}"><button class="btn btn-ghost btn-sm">Browse…</button>'),
          'SAXSdrive .h5z files, searched in subfolders (frames/&lt;sample&gt;/&lt;configuration&gt;/). Unpacked to a temporary copy (the .h5z is a zip); the original is never changed.')
      + row('Output directory (1D)', ir('<input type="text" placeholder="Blank = 1D/ of the hub project">'), '1D/SAXS/Reduction and 1D/WAXS/Reduction, as for the beamline.')
      + row('PONI directory', ir('<input type="text" placeholder="Blank = poni/ of the hub project"><button class="btn btn-ghost btn-sm">Browse…</button>'))
      + row('Files', ir('<input type="text" value="*_frames*.h5z"><input type="text" value="exclude: *averaged*, *_1D_*.dat, *.sasf*">'),
            'SAXSanalysis averaged files, exports and sessions are not raw data and are skipped.')
      + row('Experiment protocol', ir('<select><option>Use when present (sample names, sequence, T per measurement)</option><option>Ignore</option></select>'),
            '*.Protocol.xml / *.Experiment.xml / Samples.xml; else names and positions from the folder names.')
      + row('Samples found', '''<table class="sp-tbl"><tr><th>Use</th><th>Sample</th><th>Configurations</th><th>Role</th><th>Background</th><th>Thickness (mm)</th><th>Composition, density</th></tr>
        <tr><td><input type="checkbox" checked></td><td>FAU_C1</td><td>SAXS Cu · WAXS Cu · XWAXS Cu · XWAXS Mo (9 tiles each)</td><td><select><option>sample</option></select></td><td><select><option>Blank_C4</option></select></td><td><input placeholder="blank = relative"></td><td><input placeholder="only for mass units"></td></tr>
        <tr><td><input type="checkbox" checked></td><td>NiFAU_D1</td><td>4 configurations</td><td><select><option>sample</option></select></td><td><select><option>Blank_C4</option></select></td><td><input placeholder="blank = relative"></td><td><input placeholder="only for mass units"></td></tr>
        <tr><td><input type="checkbox" checked></td><td>Blank_C4</td><td>4 configurations</td><td><select><option>background</option></select></td><td>—</td><td>—</td><td>—</td></tr>
        <tr><td><input type="checkbox"></td><td>Lab6</td><td>478 mm, 59 mm</td><td><select><option>calibrant</option></select></td><td>—</td><td>—</td><td>—</td></tr>
        <tr><td colspan="7" class="fnote">… one row per sample folder; filled when the data directory is read. Autonomous runs take sample, background and thickness from the recipe instead.</td></tr></table>''')
      + row('What is read from a file', '<button class="btn btn-ghost btn-sm" type="button" onclick="document.getElementById(\'rfBox\').classList.toggle(\'on\')">Show the paths</button>'
            '<div id="rfBox" class="sp-sub"><div class="ir" style="margin:6px 0"><select id="rfSel" onchange="rfShow()" style="flex:1"></select></div>'
            '<table class="sp-tbl" id="rfMeta"></table><span class="fnote">Text fields are UTF-16 and are decoded; the beam images are stored upside down and are flipped.</span></div>'))

S2 = (row('Applied', '<div class="sp-chk">' + chk('Detector module gaps') + chk('Dead and hot pixels (pixel_mask from the file)') +
          chk('Pixels with value −1 (also flagged by SAXSdrive)') + chk('Beamstop shadow') + chk('Region mask file', False) + chk('Threshold', True) + '</div>')
      + row('Beamstop radius', ir('<input type="number" value="1.5" step="0.1" style="width:110px"><span class="hint">mm on the detector (file: beamstop 3 mm Ni or 1 mm W)</span>'))
      + row('Region mask file', ir('<input type="text" placeholder="per distance in step 4, or one for all"><button class="btn btn-ghost btn-sm">Browse…</button>'),
            'Boxes, pies, polygons (SAXSanalysis 6.2.5.1); draw in the Calibration app.')
      + row('Threshold', ir('<span class="hint">keep</span><input type="number" value="0" style="width:100px"><span class="hint">&lt; I &lt;</span><input type="number" value="1e100" style="width:120px">'),
            'SAXSanalysis 6.2.5.2; the values of the reference template.')
      + row('Direct beam in a panorama tile', ir('<select><option>Mask it (beam off the beamstop)</option><option>Leave the tile out</option></select>')))

S3 = (row('Counting error', '<span class="fromfile">σ² = counts, per pixel, from the raw counts</span>', 'Computed first and carried through every step (Pauw "PU").')
      + row('Combine frames', ir('<select><option>Average all</option><option>Average + median over N</option><option>Selected frames</option></select><input type="text" placeholder="N or frames, e.g. 1-8" style="width:150px">'),
            'SAXSanalysis frame averager (median 0 in the reference template).')
      + row('Reject outlier frames', ir('<input type="checkbox" checked style="flex:none"><span class="hint">total counts more than</span><input type="number" value="5" style="width:70px"><span class="hint">× MAD from the median</span>'))
      + row('Error bar', ir('<select><option>Larger of Poisson and frame spread</option><option>Poisson</option><option>Frame spread</option></select>'), 'The larger of the two, as Pauw advises.')
      + row('Per frame', tog('sp-perframe', False, 'also write each frame as its own .dat (time series)')))

S4 = (row('Dead time, flat field, pixel mask', '<span class="fromfile">applied by the detector (countrate / flatfield / pixel_mask _applied = 1)</span>', 'Read from each file; never applied twice. Dark current: none for a photon-counting EIGER2.')
      + row('Model', '<span class="fromfile">EIGER2 R 1M · 1062 × 1028 · 75 µm · Si 450 µm</span>')
      + row('Source', '<span class="fromfile">from each file: Cu Kα 0.15418 nm · Mo Kα 0.07107 nm</span>'))

S5 = (row('Geometry from', ir('<select><option>Calibration per distance (.poni)</option><option>SAXSanalysis calibration (.xml), imported</option><option>File geometry + offset</option><option>File geometry as stored</option></select>'),
          'The stored distance was 11.8 mm short at 59 and 478 mm (SAXSanalysis calibration files, LaB6 fit), so a calibration is the default.')
      + row('Calibration per distance', '''<table class="sp-tbl"><tr><th>Stored distance</th><th>Configuration</th><th>PONI</th><th>Mask</th></tr>
          <tr><td>1598 mm</td><td>SAXS · Cu</td><td><input value="SP700_SDD1598mm.poni"></td><td><input placeholder="blank = none"></td></tr>
          <tr><td>478 mm</td><td>WAXS · Cu</td><td><input value="SP700_SDD478mm.poni"></td><td><input placeholder="blank = none"></td></tr>
          <tr><td>59 mm</td><td>Extreme WAXS · Cu / Mo</td><td><input value="SP700_SDD59mm.poni"></td><td><input placeholder="blank = none"></td></tr></table>''')
      + row('Beamline parameter fit', ir('<select style="width:200px"><option>Silver behenate (AgBeh)</option><option>LaB6</option><option>Corundum (Al₂O₃)</option><option>Silicon (Si)</option></select><span class="hint">points n₀</span><input type="number" value="20" style="width:70px"><span class="hint">opening angle</span><input type="number" value="360" style="width:70px"><span class="hint">°</span><button class="btn btn-ghost btn-sm">Open in Calibration app</button>'),
            'SAXSanalysis 6.2.7: distance and meridional angle fitted to the rings (n = q·n₀ points per ring). Standards found: AgBeh 98, 525, 1645 mm; LaB6 478, 59 mm.')
      + row('Import SAXSanalysis calibration', ir('<input type="text" value="LaB6_4x5_Stage_Calibration_WAXS.xml, …_Extreme_WAXS.xml"><button class="btn btn-ghost btn-sm">Browse…</button>'), '478.34 → 490.10 mm, 58.84 → 70.65 mm.')
      + row('Between calibrated distances', tog('sp-interp', True, 'interpolate linearly with the stored distance (SAXSanalysis 6.2.7)'))
      + row('Distance offset', ir('<input type="number" value="11.8" step="0.1" style="width:110px"><span class="hint">mm, only for "File geometry + offset"</span>'))
      + row('Beam centre', ir('<select><option>From the file (detector position)</option><option>Refine by moments (box ± 9 mm)</option><option>Set by click</option><option>Manual (x, y)</option></select>'),
            'SAXSanalysis 6.2.4; the reference template refines by moments. x = −x_translation/px, y = −height/px.')
      + row('Tilt and rotation', '<span class="fromfile">meridional angle from the file (0.65 mrad)</span>' + '<div style="margin-top:6px">' + tog('sp-align', False, 'align image to beam: fit the rotation of a line-shaped beam (6.2.1); not needed for point collimation') + '</div>')
      + row('q check', ir('<select><option>Check against the calibration standard (ring positions)</option><option>Off</option></select><input type="number" value="0.5" style="width:70px"><span class="hint">% limit</span>'),
            'ISO 17867 asks for a calibrated q scale; the deviation is written to the report.'))

S6 = (row('Normalise by', '''<div class="norm-pills sp-pills" data-name="spnorm">
            <button type="button" class="norm-pill none-pill" data-v="none" title="Raw counts, as in the SAXSanalysis exports">None</button>
            <button type="button" class="norm-pill active" data-v="rel" title="I / (t I0 T dOmega)">I₀ · T · t (relative)</button>
            <button type="button" class="norm-pill" data-v="vol" title="also / thickness: cm-1">Absolute, volume (cm⁻¹)</button>
            <button type="button" class="norm-pill" data-v="mass" title="/ (t_eff rho): cm2/g">Absolute, mass (cm²/g)</button></div>
          <div class="sp-chk" style="margin-top:6px">''' + chk('÷ exposure t') + chk('÷ flux I₀') + chk('÷ transmission T') + chk('÷ solid angle ΔΩ') + '''</div>
          <div class="norm-eq-block" style="margin-top:6px">
            <div class="norm-eq-row" data-eq="none"><span class="eq-title">None</span>: <code class="eq-formula">I = counts</code> <span class="eq-desc">for comparison with SAXSanalysis exports only</span></div>
            <div class="norm-eq-row eq-active" data-eq="rel"><span class="eq-title">Relative</span> (default): <code class="eq-formula">I = counts / (t · I₀ · T · ΔΩ)</code> <span class="eq-desc">sample and Blank on one scale (SAXSanalysis 8.1)</span></div>
            <div class="norm-eq-row" data-eq="vol"><span class="eq-title">Volume</span>: <code class="eq-formula">I = counts / (t · I₀ · T · ΔΩ · d)</code> <span class="eq-desc">d per sample in Run &amp; monitor; without d the file stays relative</span></div>
            <div class="norm-eq-row" data-eq="mass"><span class="eq-title">Mass</span>: <code class="eq-formula">I = counts / (t · I₀ · T · ΔΩ · ρ · t_eff),  t_eff = −ln T / µ</code> <span class="eq-desc">composition and density per sample; µ from xraydb at the file's energy (SAXSanalysis 8.1.2)</span></div></div>''')
      + row('Transmission check', ir('<span class="hint">T over the beam spot varies by more than</span><input type="number" value="5" style="width:60px"><span class="hint">% · file T vs beam images</span><input type="number" value="1" style="width:60px"><span class="hint">% · I₀ vs recent files</span><input type="number" value="3" style="width:60px"><span class="hint">% · T between distances</span><input type="number" value="2" style="width:60px"><span class="hint">%</span>'),
            'From the two beam images in every file (Run &amp; monitor shows them). A failed check sends the file to Needs review.')
      + row('Self-absorption', ir('<input type="checkbox" checked style="flex:none"><span class="hint">above 2θ =</span><input type="number" value="5" style="width:70px"><span class="hint">°</span><select style="width:170px"><option>flat sample (holder)</option><option>capillary (as flat)</option></select>'),
            'Pauw "SA", after T: matters for Extreme WAXS.')
      + row('Polarization factor <i>p</i>', ir('<input type="number" placeholder="Blank = off (lab source)" step="0.01">'))
      + row('If a file has no Φ or T', ir('<input type="text" placeholder="Φ (photons/s)" style="width:150px"><input type="text" placeholder="T (0 to 1)" style="width:120px">'), 'SAXSanalysis 6.2.9; flagged in the report. Normally empty.')
      + row('Absolute-scale check', ir('<select style="width:270px"><option>None</option><option>Water, 20 °C (≈ 0.0163 cm⁻¹)</option><option>Glassy carbon (NIST SRM 3600)</option></select><input type="text" placeholder="file of the standard">'), 'Orthaber 2000; Allen 2017. Warns above 5 %.'))

S7 = (row('Integration types', '''<table class="sp-tbl"><tr><th>On</th><th>Type</th><th>What it gives</th><th>Settings</th><th>Written to</th></tr>
          <tr><td><input type="checkbox" checked disabled></td><td><b>Radial</b> (full azimuth)</td><td>I(q), the curve for the pipeline</td><td>—</td><td class="mono">1D/SAXS|WAXS/Reduction</td></tr>
          <tr><td><input type="checkbox"></td><td>Sectors</td><td>I(q) in wedges (parallel / perpendicular to flow, stretch, shear)</td><td><input value="0, 90" style="width:70px"> ° ± <input value="15" style="width:44px"> °</td><td class="mono">…/Reduction/extra/</td></tr>
          <tr><td><input type="checkbox"></td><td>Azimuthal</td><td>I(χ) in a q band: orientation, order parameter</td><td>q <input value="0.5" style="width:50px"> to <input value="0.8" style="width:50px"> nm⁻¹, <input value="360" style="width:50px"> χ bins</td><td class="mono">…/Reduction/extra/</td></tr>
          <tr><td><input type="checkbox"></td><td>Cake</td><td>I(q, χ) 2D map</td><td><input value="500" style="width:55px"> q × <input value="360" style="width:55px"> χ bins</td><td class="mono">…/Reduction/extra/</td></tr>
          <tr><td><input type="checkbox"></td><td>q-map</td><td>I(qx, qy) regridded image (SAXSanalysis 2D export)</td><td><input value="500" style="width:55px"> × <input value="500" style="width:55px"> bins</td><td class="mono">…/Reduction/extra/</td></tr>
          <tr><td><input type="checkbox"></td><td>Line cuts</td><td>horizontal / vertical I(q) through the beam (SAXSanalysis 6.2.6)</td><td>width <input value="5" style="width:50px"> px</td><td class="mono">…/Reduction/extra/</td></tr>
          <tr><td><input type="checkbox"></td><td>GISAXS</td><td>I(q_y) at the Yoneda band, I(q_z) at q_y = 0, with the incident angle</td><td>αᵢ <input placeholder="from file" style="width:80px"> °</td><td class="mono">…/Reduction/extra/</td></tr></table>''',
            'Only the radial curve goes into the pipeline folders; the others go to an extra/ subfolder so Average, Background and Quality never mix them in.')
      + row('Rebin the image first', ir('<select><option>No</option><option>2 × 2 (sum)</option><option>2 × 2 (average)</option><option>4 × 4 (sum)</option><option>Custom</option></select>'), 'SAXSanalysis Binning 2D, sequential.')
      + row('Statistic per bin', ir('<select><option>Mean (default)</option><option>Sigma-clipped mean (rejects spots, cosmic hits, crystallites)</option><option>Median</option></select><span class="hint">clip at</span><input type="number" value="3" style="width:60px"><span class="hint">σ,</span><input type="number" value="5" style="width:60px"><span class="hint">iterations</span>'),
            'pyFAI sigma_clip_ng / medfilt1d: robust against single bright pixels in a ring.')
      + row('Pixel splitting', ir('<select><option>Full pixel splitting (accurate, default)</option><option>Bounding box</option><option>Pseudo split</option><option>No splitting (fastest)</option></select><select><option>CSR</option><option>LUT</option><option>Histogram</option></select>'),
            'How a pixel is shared between bins (pyFAI method). Full splitting avoids aliasing when bins are finer than pixels.')
      + row('Output unit', ir('<select><option selected>q (nm⁻¹)</option><option>q (Å⁻¹)</option><option>2θ (degrees)</option><option>r (mm)</option></select>'))
      + row('Bins', ir('<input type="number" value="1000" style="width:110px"><select style="width:150px"><option>linear</option><option>logarithmic</option></select>'), '1000, as in the reference template.')
      + row('Error model', ir('<select><option>Larger of Poisson and frame spread (step 3)</option><option>Poisson</option><option>Azimuthal (spread within the ring)</option></select>'))
      + row('Solid angle correction', tog('sp-sa', True, 'cos³θ pixel solid angle (part of the normalisation in step 6). Leave on.'))
      + row('q range (min / max)', ir('<input type="number" placeholder="auto" style="width:110px"><span style="color:var(--muted);font-size:13px;padding:0 4px;">to</span><input type="number" placeholder="auto" style="width:110px">'), 'Clip axis 1D (6.1.9), per configuration.')
      + row('Azimuthal range χ', ir('<input type="number" placeholder="auto" style="width:110px"><span style="color:var(--muted);font-size:13px;padding:0 4px;">to</span><input type="number" placeholder="auto" style="width:110px"><span class="hint">°</span>'))
      + row('Dummy value', ir('<input type="number" value="-1" style="width:120px"><span class="hint">±</span><input type="number" value="0" style="width:100px">'))
      + row('Rebin the 1D', ir('<select><option>No</option><option>Binning 1D (fewer points)</option><option>Resampling 1D (display only)</option></select><input type="number" placeholder="points" style="width:110px">'), 'SAXSanalysis 6.1.10, 6.1.11.'))

S8 = (row('Gapless pairs', tog('sp-gapless', True, 'integrate the two shifted shots together'))
      + row('Panorama → 1D', tog('sp-pano1d', True, 'all tiles of a measurement into one I(q), each with its own geometry (pyFAI MultiGeometry)'), 'Tiles grouped by name (…_Pano00 to …_Pano22): every configuration in the reference data is a 3 × 3 panorama.')
      + row('Panorama → 2D', '<div class="sp-chk">' + chk('stitched image + σ + coverage map', False) + chk('2D q-map (qx, qy, I, σ)', False) + chk('cake I(q, χ)', False) + '</div>',
            'SAXSanalysis Binning 2D combiner (100 × 100 bins, sum, in the reference template). The 1D never comes from the stitched image.')
      + row('Seam check', ir('<span class="hint">flag when overlapping tiles differ by more than</span><input type="number" value="3" style="width:60px"><span class="hint">σ</span>'))
      + row('SAXS + WAXS module', tog('sp-waxsmod', False, 'merge a simultaneous WAXS-module image (SAXSanalysis 6.1.18)')))

S9 = (row('Output files', ir('''<select id="sp-split" onchange="spSplit()"><option value="split" selected>SAXS and WAXS, split at q</option><option value="ranges">Several q ranges</option>
              <option value="single">One merged curve</option><option value="sdd">One file per distance</option><option value="source">One file per source (Cu, Mo)</option><option value="sep">Each configuration separate</option></select>'''),
          '<span id="sp-split-note">Below the split: 1D/SAXS/Reduction/&lt;sample&gt;_SAXS.dat; above: 1D/WAXS/Reduction/&lt;sample&gt;_WAXS.dat.</span>')
      + '        <label class="sp-q">Split at q (nm⁻¹)</label><div class="cell sp-q">' + ir('<input type="number" value="7" step="0.5" style="width:120px">') + '<span class="fnote">Default 7 nm⁻¹.</span></div>\n'
      + '        <label class="sp-r" style="display:none">q boundaries (nm⁻¹)</label><div class="cell sp-r" style="display:none">' + ir('<input type="text" value="2, 7, 20" style="width:180px">') + '</div>\n'
      + row('When to merge', ir('<select><option>Here, before background (both sample and Blank merged the same way)</option><option>After background: subtract per configuration first, then merge</option></select>'),
            'With "Also keep each configuration" on, the second is always possible; it is the safer choice when the Blank differs strongly between distances.')
      + row('Mo source', ir('<select><option>Its own file (&lt;sample&gt;_WAXS_Mo.dat)</option><option>Merged with Cu on q</option></select>'))
      + row('Also keep', tog('sp-keep', True, 'each configuration (distance and source) as its own .dat'))
      + row('Merge weights', ir('<select><option>1/σ², by counts (SAXSanalysis 8.4)</option></select><span class="hint">overlap check</span><input type="number" value="10" style="width:60px"><span class="hint">% → Needs review, never rescaled silently</span>'))
      + row('File names', '<span class="fromfile">&lt;sample&gt;_0001_SAXS.dat · &lt;sample&gt;_0001_WAXS.dat · &lt;sample&gt;_Mo_0001_WAXS.dat</span>',
            'The beamline pattern: keyword, measurement index, detector. Average groups repeats by keyword and index; Quality reads SAXS / WAXS from the name. Autonomous: &lt;recipe_id&gt;_sample_0001_SAXS.dat.')
      + row('Metadata footer', '<span class="fromfile">i0 = flux entering · bstop = flux exiting · transmission · exposure · sdd (stored, used) · wavelength · source · normalisation · thickness</span>',
            'The same keys the beamline writes, so the Average I₀ filter and the other apps read them unchanged. Everything else goes to the manifest.')
      + row('Report', '<span class="fromfile">reports/&lt;sample&gt;_reduction.txt (+ PDF)</span>', 'Every step and value in processing order, the checks, and the comparison with SAXSanalysis (ISO 17867: method and settings reported).')
      + row('Also export', '<div class="sp-chk">' + chk('PDH (SAXSquant, GIFT)', False) + chk('ATSAS', False) + chk('NeXus (.h5)', False) + chk('2D ASCII', False) + chk('Born Again (GISAXS)', False) + '</div>', 'SAXSanalysis 6.1.15.')
      + row('Background', '<span class="fnote" style="padding-top:8px;display:block">Next, in the Background app on 1D, Blank per sample (card 1). Both are already ÷ their own I₀, T and t, so the Background app must use <b>fixed scale 1.0</b> for these files (its default "auto" scale would re-fit the high q and undo the transmission correction): the footer says normalisation = I₀·T·t and the app switches to fixed. For dispersions above about 1 vol %, the solvent is scaled by its volume share (Pauw 2017).</span>'))

S10 = (row('Compare with SAXSanalysis', tog('sp-cmp', True, 'when a SAXSanalysis 1D export of the same measurement is found, compare (ours ÷ theirs, counts mode): result in the live log and the report'))
       + row('Desmear (line collimation)', ir('<select><option>Off (point collimation)</option><option>Lake: length profile</option><option>Lake: length + width profile</option></select><input type="text" placeholder="beam profile file">'), 'SAXSanalysis 6.1.13, 6.1.14; Lake 1967. Also for USAXS.'))

LIT = """
    <div class="card"><div class="card-hd">{ico} Literature and standards this follows</div>
      <table class="sp-tbl">
        <tr><td>Correction order</td><td>B. R. Pauw et al., <i>J. Appl. Cryst.</i> 50, 1800 (2017)</td></tr>
        <tr><td>Corrections, errors</td><td>B. R. Pauw, Everything SAXS, <i>J. Phys.: Condens. Matter</i> 25, 383201 (2013); docs/ERROR_PROPAGATION.md</td></tr>
        <tr><td>Integration</td><td>G. Ashiotis et al., pyFAI, <i>J. Appl. Cryst.</i> 48, 510 (2015)</td></tr>
        <tr><td>Absolute scale</td><td>D. Orthaber, A. Bergmann, O. Glatter, <i>J. Appl. Cryst.</i> 33, 218 (2000) (water); A. J. Allen et al., <i>J. Appl. Cryst.</i> 50, 462 (2017) (glassy carbon)</td></tr>
        <tr><td>q calibration</td><td>AgBeh: T. C. Huang et al., <i>J. Appl. Cryst.</i> 26, 180 (1993); LaB6: NIST SRM 660 series</td></tr>
        <tr><td>Desmearing</td><td>J. A. Lake, <i>Acta Cryst.</i> 23, 191 (1967)</td></tr>
        <tr><td>Standards</td><td>ISO 17867:2020 (particle size by SAXS); ISO 20804:2022, ISO 23484:2023 (used by SAXSanalysis)</td></tr>
        <tr><td>Vendor</td><td>SAXSanalysis D21IB012EN-H; SAXSpoint 700 Reference Guide D21IB025EN-B; SAXSdrive Command Interface r05</td></tr></table></div>
""".replace("{ico}", ico("ui-book") if False else ico("ui-drive"))


TEST = """
    <div class="card" id="testCard" style="display:none"><div class="card-hd">{ico} Test on one file<button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="document.getElementById('testCard').style.display='none'">Close</button></div>
      <div class="ir" style="margin-bottom:8px"><select id="lfSel" onchange="lfShow()" style="flex:1"></select><button class="btn btn-ghost btn-sm">Reduce this file now</button></div>
      <div style="display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start">
        <div><div class="fnote">scattering image (log; grey = masked; + beam centre)</div><img id="lfImg" style="width:300px;border-radius:8px"></div>
        <div><div class="fnote">empty beam · through sample · T per pixel</div><div style="display:flex;gap:6px"><img id="lfD" style="width:96px;border-radius:6px"><img id="lfT" style="width:96px;border-radius:6px"><img id="lfM" style="width:96px;border-radius:6px"></div>
          <table class="sp-tbl" id="lfChk" style="margin-top:8px;width:auto;min-width:300px"></table></div>
        <div><div class="fnote">1D: stored distance (grey) vs calibrated (green); red = the standard's rings</div><canvas id="lf1d" class="sp-cv" width="420" height="240" style="background:var(--surface)"></canvas></div></div>
      <details class="sp-more" style="margin-top:8px"><summary>Corrections that would be used</summary><table class="sp-tbl" id="lfMeta"></table></details>
      <span class="fnote" style="display:block;margin-top:6px">Checks the settings on one file before the watch starts (shown here: your two LaB6 files). Draw masks or set the beam centre by click on this image.</span></div>
""".replace("{ico}", ico("ui-start"))

SAVE = f"""
    <div class="card">
      <div class="card-hd">{ico('ui-drive')} Save or load config (YAML)</div>
      <div class="fg">{row('Config file path', ir('<input type="text" placeholder="/path/to/config.yml"><button class="btn btn-ghost btn-sm">Browse…</button>'), 'The saxspoint: section of the same config.yml as the beamline settings.')}</div>
      <div style="margin-top:14px;" class="btn-grp"><button class="btn btn-primary">Save as YAML</button><button class="btn btn-ghost">Load from YAML</button><button class="btn btn-ghost">Start from a SAXSanalysis template (.sast)…</button></div>
    </div>
"""


# ── v11: every choice shows its own options; SAXSanalysis tool settings complete ──
# A block <div class="opt" data-show="ID:v1|v2"> is shown only while control ID has
# one of those values (select value; "on" for a ticked checkbox; pill:GROUP for pills).

def opt(ctrl, vals, inner):
    return f'<div class="opt" data-show="{ctrl}:{vals}">{inner}</div>'


def sel(id_, options, sel_v=None, width=""):
    o = "".join(f'<option value="{v}"{" selected" if v == sel_v else ""}>{t}</option>' for v, t in options)
    w = f' style="width:{width}"' if width else ""
    return f'<select id="{id_}"{w}>{o}</select>'


def cb(id_, label, on=True):
    return f'<label class="inline" style="gap:6px"><input type="checkbox" id="{id_}"{" checked" if on else ""}><span>{label}</span></label>'


def num(v, w="90px", ph=""):
    p = f' placeholder="{ph}"' if ph else ""
    return f'<input type="number" value="{v}" style="width:{w}"{p}>'


def txt(v="", w="", ph=""):
    st = f' style="width:{w}"' if w else ""
    p = f' placeholder="{ph}"' if ph else ""
    return f'<input type="text" value="{v}"{st}{p}>'


def h(t):
    return f'<span class="hint">{t}</span>'


def sub(*parts):
    return '<div class="subopt">' + "".join(parts) + "</div>"


# 1 Read ----------------------------------------------------------------------
S1 = (row('Data directory (2D)', ir(f'<input type="text" value="{EXP}"><button class="btn btn-ghost btn-sm">Browse…</button>'),
          'SAXSdrive .h5z files, searched in subfolders. Unpacked to a temporary copy (the .h5z is a zip); the original is never changed.')
      + row('Output directory (1D)', ir(txt(ph="Blank = 1D/ of the hub project")))
      + row('PONI directory', ir(txt(ph="Blank = poni/ of the hub project") + '<button class="btn btn-ghost btn-sm">Browse…</button>'))
      + row('Files', ir(txt("*_frames*.h5z") + txt("*averaged*, *_1D_*.dat, *.sasf*", ph="exclude")), 'SAXSanalysis averaged files, exports and sessions are skipped.')
      + row('Calibration standards', ir(txt("*AgBeh*, *LaB6*, *Lab6*", ph="name patterns")), 'Files matching these are not reduced as samples; they are listed in step 4 (geometry) to calibrate with.')
      + row('File complete', ir(h('read a file once its size has not changed for') + num(5, '70px') + h('s')), 'So a file SAXSdrive is still writing is never read half-written.')
      + row('As files arrive', '<span class="fnote" style="padding-top:8px;display:block">Set up before the measurement starts; Run &amp; monitor → <b>Watch for new files</b> then reduces each measurement as SAXSdrive writes it, like the beamline. Waiting for all tiles: step 7; for all configurations: step 8.</span>')
      + row('Experiment protocol', ir(sel('s1prot', [('use', 'Use when present'), ('file', 'Use this protocol file'), ('off', 'Ignore')], 'use'))
            + opt('s1prot', 'use', sub(h('reads *.Protocol.xml, *.Experiment.xml, Samples.xml next to the data: sample names, sequence, T per measurement')))
            + opt('s1prot', 'file', sub(ir(txt(ph="path to a .Protocol.xml") + '<button class="btn btn-ghost btn-sm">Browse…</button>')))
            + opt('s1prot', 'off', sub(h('names and positions come from the folder and file names'))))
      + row('Detector and corrections', '<span class="fromfile">EIGER2 R 1M · 1062 × 1028 · 75 µm · Cu Kα 0.15418 / Mo Kα 0.07107 nm · count rate, flat field, pixel mask already applied by the detector</span>',
            'Read from each file. A file that says a correction was not applied is flagged.')
      + row('What is read from a file', '<button class="btn btn-ghost btn-sm" type="button" onclick="document.getElementById(\'rfBox\').classList.toggle(\'on\')">Show the paths</button>'
            '<div id="rfBox" class="sp-sub"><div class="ir" style="margin:6px 0"><select id="rfSel" onchange="rfShow()" style="flex:1"></select></div>'
            '<table class="sp-tbl" id="rfMeta"></table><span class="fnote">Text fields are UTF-16 and are decoded; the beam images are stored upside down and are flipped.</span></div>'))

# 2 Masks ---------------------------------------------------------------------
S2 = (row('Mask', ir(sel('m_src', [('auto', 'Create automatically (detector + beamstop + threshold)'), ('file', 'Provide mask files (as on the 1-5 side)'), ('draw', 'Create by drawing')], 'auto'))
          + opt('m_src', 'file', sub('''<table class="sp-tbl"><tr><th>Distance</th><th>Mask filename (in the PONI directory)</th></tr>
              <tr><td>1598 mm</td><td><input placeholder="SP700_SDD1598mm_mask.edf (blank = automatic)"></td></tr>
              <tr><td>478 mm</td><td><input placeholder="blank = automatic"></td></tr>
              <tr><td>59 mm</td><td><input placeholder="blank = automatic"></td></tr></table>''', h('.edf, .npy or a SAXSanalysis mask; added to the detector mask of the file')))
          + opt('m_src', 'draw', sub(ir('<button class="btn btn-ghost btn-sm" onclick="openTest()">Draw on the test file</button><button class="btn btn-ghost btn-sm">Open in the Calibration app</button>'),
                                     ir(h('shapes') + sel('m_shape', [('box', 'rectangle'), ('pie', 'pie'), ('arc', 'arc'), ('poly', 'polygon (platform extra)')], 'box', '140px') + '<button class="btn btn-ghost btn-sm">Unmask all</button><button class="btn btn-ghost btn-sm">Save as .edf</button>'),
                                     h('every pixel inside a shape is masked; saved in the PONI directory per distance'))),
          'Whichever is chosen, the detector mask of the file is always applied.')
      + row('Detector mask', '<div class="sp-chk">' + cb('m_gap', 'module gaps') + cb('m_pix', 'dead and hot pixels') + cb('m_neg', 'pixels SAXSdrive set to −1') + '</div>', 'From each file.')
      + row('Beamstop', cb('m_bs', 'mask the beamstop shadow')
            + opt('m_bs', 'on', sub(ir(h('radius') + num(1.5, '90px') + h('mm (the file gives the beamstop: e.g. 3 mm Ni, 1 mm W)')),
                                     ir(h('shape') + sel('m_bsshape', [('circle', 'circle'), ('pie', 'circle + arm')], 'pie', '200px')))))
      + row('Threshold', cb('m_thr', 'mask by value', True)
            + opt('m_thr', 'on', sub(ir(h('keep') + num(0, '100px') + h('&lt; I &lt;') + num('1e100', '120px') + '<button class="btn btn-ghost btn-sm">Reset</button>'), h('the reference template uses 0 to 1e100'))))
      + row('Direct beam in a panorama tile', ir(sel('m_db', [('mask', 'mask it'), ('drop', 'leave the tile out'), ('keep', 'keep (diagnostics only)')], 'mask'))
            + opt('m_db', 'mask', sub(ir(h('radius') + num(2.0, '80px') + h('mm around the beam in that tile')))), 'Some tiles see the direct beam beside the beamstop.'))

# 3 Frames --------------------------------------------------------------------
S3 = (row('Counting error', '<span class="fromfile">σ² = counts per pixel, from the raw counts</span>', 'Computed first, from the raw counts, and carried through every step.')
      + row('Combine frames', ir(sel('f_mode', [('mean', 'Average all'), ('median', 'Average + median over N'), ('sel', 'Selected frames'), ('none', 'Keep every frame')], 'mean'))
            + opt('f_mode', 'median', sub(ir(h('median over') + num(3, '70px') + h('frames'))))
            + opt('f_mode', 'sel', sub(ir(h('frames') + txt('1-8', '140px') + h('(1 = first; e.g. 1-5, 8)'))))
            + opt('f_mode', 'none', sub(h('one .dat per frame (time series); no averaging')))
            + '<div style="margin-top:6px">' + cb('f_sep', 'separate output per input file (SAXSanalysis frame averager option)', False) + '</div>')
      + row('Reject outlier frames', cb('f_out', 'test each frame', True)
            + opt('f_out', 'on', sub(ir(h('total counts more than') + num(5, '70px') + h('× MAD from the median')), h('Catches bubbles, beam drops, a sample that changed.'))))
      + row('Error bar', ir(sel('f_err', [('max', 'Larger of counting error and frame spread'), ('poisson', 'Counting error (Poisson)'), ('spread', 'Frame spread'), ('azim', 'Spread within each ring (azimuthal)')], 'max'))
            + opt('f_err', 'spread|max', sub(h('frame spread needs 5 or more frames (the manual advice); with fewer, Poisson is used and the report says so')))))

# 4 Detector ------------------------------------------------------------------
S4 = (row('Detector corrections', '<span class="fromfile">count rate, flat field, pixel mask: applied by the detector (flags = 1 in each file)</span>',
          'Read per file; never applied twice. Dark current: none for a photon-counting EIGER2.')
      + row('If a file says not applied', ir(sel('d_na', [('apply', 'apply here (count rate, flat field)'), ('flag', 'flag the file'), ('stop', 'refuse the file')], 'flag'))
            + opt('d_na', 'apply', sub(ir(h('flat-field file') + txt(ph="from the detector vendor") + '<button class="btn btn-ghost btn-sm">Browse…</button>'))))
      + row('Model', '<span class="fromfile">EIGER2 R 1M · 1062 × 1028 · 75 µm · Si 450 µm</span>')
      + row('Source', '<span class="fromfile">from each file: Cu Kα 0.15418 nm · Mo Kα 0.07107 nm</span>'))

# 5 Geometry ------------------------------------------------------------------
PONI_TBL = '''<table class="sp-tbl"><tr><th>Stored distance</th><th>Configuration</th><th>Calibration file (.poni)</th><th></th></tr>
          <tr><td>1598 mm</td><td>SAXS · Cu</td><td><input placeholder="none yet"></td><td class="st-rev">missing</td></tr>
          <tr><td>478 mm</td><td>WAXS · Cu</td><td><input value="SP700_SDD478mm.poni"></td><td class="st-done">✓</td></tr>
          <tr><td>59 mm</td><td>Extreme WAXS · Cu / Mo</td><td><input value="SP700_SDD59mm.poni"></td><td class="st-done">✓</td></tr></table>'''
FIT = sub(ir(h('standard') + sel('g_std', [('agbeh', 'Silver behenate (AgBeh)'), ('lab6', 'LaB₆ (via pyFAI; not in the SAXSanalysis list)'), ('al2o3', 'Corundum (Al₂O₃)'), ('si', 'Silicon (Si)')], 'agbeh', '210px')
             + h('file') + sel('g_stdf', [('a', 'AgBeh_SDD1645mm.h5z (found)'), ('b', 'AgBeh_SDD525mm.h5z (found)'), ('c', 'AgBeh_SDD98mm.h5z (found)'), ('d', 'LaB6 SDD478mm (found)'), ('e', 'LaB6 SDD59mm (found)')], 'a', '240px')),
          ir(h('reflections') + '<span class="fromfile">001 · 002 · 003 · … (tick which to use)</span>'),
          ir(h('fit') + cb('g_fd', 'distance') + cb('g_fm', 'detector tilt', False)),
          ir(h('points per ring') + num(20, '70px') + h('× q · part of the ring used') + num(360, '70px') + h('°')),
          ir('<button class="btn btn-ghost btn-sm">Update overlay</button><button class="btn btn-ghost btn-sm">Fit</button><button class="btn btn-ghost btn-sm">Apply</button><button class="btn btn-ghost btn-sm">Show calibration</button>'),
          h('Fit at the distance used for samples, or at two distances and interpolate. Also in the Calibration app.'))
S5 = (row('Geometry from', ir(sel('g_src', [('poni', 'Calibration per distance (.poni)'), ('xml', 'SAXSanalysis calibration (.xml)'), ('fit', 'Fit now (beamline parameter fit)'),
                                            ('off', 'File geometry + offset'), ('raw', 'File geometry as stored')], 'poni'))
          + opt('g_src', 'poni', sub(PONI_TBL, '<div style="margin-top:6px">' + cb('g_int', 'interpolate between calibrated distances (SAXSanalysis 6.2.7)') + '</div>',
                                     ir(h('distance without a calibration') + sel('g_nocal', [('refuse', 'refuse (calibrate first)'), ('off', 'file geometry + offset')], 'refuse', '240px'))))
          + opt('g_src', 'xml', sub(ir(txt('LaB6_4x5_Stage_Calibration_WAXS.xml, …_Extreme_WAXS.xml') + '<button class="btn btn-ghost btn-sm">Browse…</button>'),
                                    h('Beamline Parameter Fit Applier files: 478.34 → 490.10 mm, 58.84 → 70.65 mm in the reference data.')))
          + opt('g_src', 'fit', FIT)
          + opt('g_src', 'off', sub(ir(h('add') + num(11.8, '90px') + h('mm to the stored distance (seen at 59 and 478 mm)'))))
          + opt('g_src', 'raw', sub('<span class="st-rev">The stored distance was 11.8 mm short in the reference data: q shifts by up to 20 %. For tests only.</span>')),
          'The stored distance is only a starting value.')
      + row('Beam centre', ir(sel('g_bc', [('file', 'From the file (detector position)'), ('mom', 'Refine by moments'), ('click', 'Set by click'), ('man', 'Manual (x, y)')], 'mom'))
            + opt('g_bc', 'file', sub(h('x = −x_translation / pixel, y = −height / pixel')))
            + opt('g_bc', 'mom', sub(ir(h('centre of mass in a box ±') + num(9, '70px') + h('mm around the beam')), cb('g_rec', 'recalculate for every file', True), h('as in the reference template')))
            + opt('g_bc', 'click', sub(h('click the beam on the test image (Test on one file); applied to every file'), h('SAXSanalysis 6.2.4.1')))
            + opt('g_bc', 'man', sub(ir(h('x') + num(509.2, '100px') + h('y') + num(56.1, '100px') + h('px')))))
      + row('Tilt', '<span class="fromfile">detector tilt from the file (0.65 mrad)</span>')
      + row('Align image to beam', cb('g_al', 'correct the image rotation (line-shaped beam)', False)
            + opt('g_al', 'on', sub(ir(sel('g_alm', [('fit', 'fit to the primary beam (box annotation)'), ('man', 'type the azimuthal angle')], 'fit', '280px')),
                                     opt('g_alm', 'man', ir(h('angle') + num(0, '90px') + h('°'))), h('SAXSanalysis 6.2.1. Not needed for point collimation.'))))
      + row('q-scale transformation', ir(sel('g_qt', [('std', 'Standard (transmission)'), ('gi', 'GISAXS projection (q_y, q_z)')], 'std'))
            + opt('g_qt', 'gi', sub(ir(h('incident angle αᵢ') + txt(ph="from the file", w="110px") + h('°')))), 'Set automatically when GISAXS is ticked in step 6.')
      + row('q check', ir(sel('g_qc', [('on', 'Check against the standard (ring positions)'), ('off', 'Off')], 'on'))
            + opt('g_qc', 'on', sub(ir(h('limit') + num(0.5, '70px') + h('%; result in the report'))))))

# 6 Normalisation ---------------------------------------------------------------
S6 = (row('Normalise by', '''<div class="norm-pills sp-pills" data-name="spnorm">
            <button type="button" class="norm-pill none-pill" data-v="none">None</button>
            <button type="button" class="norm-pill active" data-v="rel">I₀ · T · t (relative)</button>
            <button type="button" class="norm-pill" data-v="vol">Absolute, volume (cm⁻¹)</button>
            <button type="button" class="norm-pill" data-v="mass">Absolute, mass (cm²/g)</button></div>'''
          + opt('pill:spnorm', 'none', sub('<code class="eq-formula">I = counts</code>', h(' raw counts, as in the SAXSanalysis exports; for comparison only; Background cannot subtract these correctly')))
          + opt('pill:spnorm', 'rel|vol|mass', sub('<div class="sp-chk">' + cb('n_t', '÷ exposure t') + cb('n_i0', '÷ flux I₀') + cb('n_T', '÷ transmission T') + cb('n_sa', '÷ solid angle ΔΩ') + '</div>'))
          + opt('pill:spnorm', 'rel', sub('<code class="eq-formula">I = counts / (t · I₀ · T · ΔΩ)</code>', h(' sample and Blank on one scale (SAXSanalysis 8.1.1)')))
          + opt('pill:spnorm', 'vol', sub('<code class="eq-formula">I = counts / (t · I₀ · T · ΔΩ · d)</code>', ir(h('thickness d') + sel('n_dsrc', [('all', 'one value for all'), ('pat', 'by sample name'), ('prot', 'from the protocol / recipe')], 'all', '230px')),
              opt('n_dsrc', 'all', ir(num('', '100px', 'mm'))),
              opt('n_dsrc', 'pat', '<table class="sp-tbl"><tr><th>Sample name contains</th><th>Thickness (mm)</th></tr><tr><td><input value="FAU"></td><td><input placeholder="mm"></td></tr><tr><td><input value="MFI"></td><td><input placeholder="mm"></td></tr><tr><td><input placeholder="add a pattern"></td><td><input placeholder="mm"></td></tr></table>'),
              opt('n_dsrc', 'prot', h('the protocol sample thickness (0 in the reference data) or the recipe in autonomous runs')), h('without d a file stays relative and the report says so (SAXSanalysis 8.1.2, volume)')))
          + opt('pill:spnorm', 'mass', sub('<code class="eq-formula">I = counts / (t · I₀ · T · ΔΩ · ρ · t_eff),  t_eff = −ln T / µ</code>', ir(h('composition, density') + sel('n_msrc', [('all', 'one for all'), ('pat', 'by sample name')], 'all', '180px')),
              opt('n_msrc', 'all', ir(txt(ph="e.g. SiO2", w="120px") + num('', '90px', 'g/cm³'))),
              opt('n_msrc', 'pat', '<table class="sp-tbl"><tr><th>Sample name contains</th><th>Composition</th><th>Density (g/cm³)</th></tr><tr><td><input value="SiO2"></td><td><input value="SiO2"></td><td><input placeholder="g/cm³"></td></tr><tr><td><input placeholder="add a pattern"></td><td><input></td><td><input></td></tr></table>'),
              ir(h('thickness as for volume units')), h('µ from xraydb at the energy of each file (SAXSanalysis 8.1.2, mass)'))))
      + row('Transmission check', cb('n_tc', 'check the beam images of every file', True)
            + opt('n_tc', 'on', sub(ir(h('T over the beam spot varies by more than') + num(5, '60px') + h('%')), ir(h('file T vs the two beam images') + num(1, '60px') + h('%')),
                                    ir(h('I₀ vs recent files') + num(3, '60px') + h('%')), ir(h('T between distances of one sample') + num(2, '60px') + h('%')),
                                    ir(h('on failure') + sel('n_tcf', [('review', 'Needs review'), ('stop', 'do not write the file')], 'review', '200px')))))
      + row('Self-absorption', cb('n_sa2', 'correct', True)
            + opt('n_sa2', 'on', sub(ir(h('above 2θ =') + num(5, '70px') + h('°') + sel('n_sag', [('flat', 'flat sample (holder)'), ('cap', 'capillary (as flat)')], 'flat', '190px')), h('longer path through the sample at large angles; matters for Extreme WAXS'))))
      + row('Polarisation', ir(sel('n_pol', [('unpol', 'Unpolarised source, p = 0 (default)'), ('p', 'Factor p'), ('off', 'Off')], 'unpol'))
            + opt('n_pol', 'p', sub(ir(h('p') + num(0.0, '90px') + h('(+1 horizontal, −1 vertical, 0 unpolarised)')))))
      + row('Missing Φ or T', ir(sel('n_miss', [('flag', 'flag the file'), ('manual', 'use these values')], 'flag'))
            + opt('n_miss', 'manual', sub(ir(txt(ph="Φ (photons/s)", w="150px") + txt(ph="T (0 to 1)", w="120px")), h('SAXSanalysis 6.2.9: only when the file has none; flagged in the report.'))))
      + row('Absolute-scale check', ir(sel('n_std', [('none', 'None'), ('water', 'Water'), ('gc', 'Glassy carbon (NIST SRM 3600)')], 'none'))
            + opt('n_std', 'water', sub(ir(txt(ph="water file", w="200px") + txt(ph="empty capillary file", w="200px")), ir(h('expected') + num(0.0163, '90px') + h('cm⁻¹ at') + num(20, '60px') + h('°C (Orthaber 2000); warn above') + num(5, '60px') + h('%'))))
            + opt('n_std', 'gc', sub(ir(txt(ph="glassy carbon file", w="200px") + txt(ph="certified curve (.csv)", w="200px")), ir(h('warn above') + num(5, '60px') + h('% (Allen 2017)'))))))

# 7 Integration ---------------------------------------------------------------

# ── v15: a schematic per integration type, drawn on a simulated 2D pattern ────
# Each SVG shows a simulated detector image (rings, slightly anisotropic so
# sectors and I(chi) make sense), the beam centre, the region each type uses,
# numbered marks (1, 2, ...) and, beside it, a sketch of what comes out.
import math as _m


def _pattern(cx=70, cy=70, aniso=False, gi=False):
    """A simulated scattering pattern: diffuse centre, three rings, beamstop."""
    out = [f'<rect x="0" y="0" width="140" height="140" rx="6" fill="#120b1e"/>',
           f'<circle cx="{cx}" cy="{cy}" r="60" fill="url(#gD)"/>']
    for r, w, op in ((22, 3, .55), (38, 2.5, .45), (54, 2, .35)):
        if aniso:   # stronger along 0 and 180 degrees (flow / stretch direction)
            for a0 in (-35, 145):
                a1 = a0 + 70
                x0, y0 = cx + r * _m.cos(_m.radians(a0)), cy - r * _m.sin(_m.radians(a0))
                x1, y1 = cx + r * _m.cos(_m.radians(a1)), cy - r * _m.sin(_m.radians(a1))
                out.append(f'<path d="M{x0:.1f},{y0:.1f} A{r},{r} 0 0 0 {x1:.1f},{y1:.1f}" stroke="#fbbf24" stroke-width="{w + 1.5}" fill="none" opacity="{op + .3}"/>')
            out.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" stroke="#f59e0b" stroke-width="{w}" fill="none" opacity="{op * .5}"/>')
        elif not gi:
            out.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" stroke="#f59e0b" stroke-width="{w}" fill="none" opacity="{op}"/>')
    if gi:   # GISAXS: horizon, shadow of the sample below, rods and the Yoneda band
        out += [f'<rect x="0" y="{cy}" width="140" height="{140 - cy}" fill="#05030a"/>',
                f'<rect x="0" y="{cy - 12}" width="140" height="5" fill="#f59e0b" opacity=".55"/>',
                *[f'<rect x="{x}" y="10" width="3" height="{cy - 10}" fill="#fbbf24" opacity=".45"/>' for x in (46, 93)],
                f'<circle cx="{cx}" cy="{cy}" r="4" fill="#e11d48"/>']
    else:
        out += [f'<path d="M{cx - 4},{cy} L{cx - 4},0 L{cx + 4},0 L{cx + 4},{cy}" fill="#475569" opacity=".9"/>',
                f'<circle cx="{cx}" cy="{cy}" r="7" fill="#475569"/>']
    out.append(f'<path d="M{cx - 5},{cy} h10 M{cx},{cy - 5} v10" stroke="#22d3ee" stroke-width="1.5"/>')
    return "".join(out)


def _n(x, y, k):
    return (f'<circle cx="{x}" cy="{y}" r="7" fill="#e11d48"/>'
            f'<text x="{x}" y="{y + 3.5}" font-size="9" font-weight="700" fill="#fff" text-anchor="middle">{k}</text>')


def _wedge(cx, cy, r0, r1, a0, a1, fill, op=.38):
    p = lambda r, a: (cx + r * _m.cos(_m.radians(a)), cy - r * _m.sin(_m.radians(a)))
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p(r1, a0), p(r1, a1), p(r0, a1), p(r0, a0)
    big = 1 if (a1 - a0) % 360 > 180 else 0
    return (f'<path d="M{x0:.1f},{y0:.1f} A{r1},{r1} 0 {big} 0 {x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f} '
            f'A{r0},{r0} 0 {big} 1 {x3:.1f},{y3:.1f} Z" fill="{fill}" opacity="{op}" stroke="{fill}" stroke-width="1"/>')


def _plot(kind):
    """Small sketch of the output, 120 x 90, beside the image."""
    ax = '<path d="M14,6 V76 H116" stroke="#94a3b8" stroke-width="1" fill="none"/>'
    lab = lambda x, y, t, a="middle": f'<text x="{x}" y="{y}" font-size="9" fill="#94a3b8" text-anchor="{a}">{t}</text>'
    if kind == "radial":
        c = '<path d="M16,10 C40,14 50,40 62,46 S86,52 92,60 S108,66 114,70" stroke="#2563eb" stroke-width="2" fill="none"/>'
        return ax + c + lab(66, 88, "q") + lab(6, 40, "I", "start") + _n(44, 26, 1)
    if kind == "sectors":
        c1 = '<path d="M16,8 C40,12 52,36 64,42 S90,50 114,62" stroke="#e11d48" stroke-width="2" fill="none"/>'
        c2 = '<path d="M16,22 C40,26 52,48 64,54 S90,62 114,72" stroke="#16a34a" stroke-width="2" fill="none"/>'
        return ax + c1 + c2 + lab(66, 88, "q") + lab(6, 40, "I", "start") + _n(100, 50, 1) + _n(100, 82 - 12, 2)
    if kind == "azim":
        c = '<path d="M14,60 C24,60 26,20 34,20 S44,60 54,60 S62,60 70,60 C78,60 80,20 88,20 S98,60 108,60" stroke="#7c3aed" stroke-width="2" fill="none"/>'
        return ax + c + lab(66, 88, "χ (0 to 360°)") + lab(6, 40, "I", "start") + _n(34, 12, 1) + _n(88, 12, 2)
    if kind == "cake":
        g = "".join(f'<rect x="{16 + i * 20}" y="8" width="20" height="66" fill="#f59e0b" opacity="{op}"/>' for i, op in enumerate((.15, .5, .2, .4, .15)))
        st = '<rect x="16" y="8" width="100" height="66" fill="none" stroke="#94a3b8"/><path d="M16,30 H116 M16,52 H116" stroke="#0f172a" stroke-dasharray="2,2"/>'
        return g + st + lab(66, 88, "q →") + lab(8, 44, "χ", "start") + _n(36, 40, 1)
    if kind == "qmap":
        g = '<rect x="16" y="8" width="100" height="66" fill="#120b1e"/>' + "".join(f'<circle cx="66" cy="41" r="{r}" stroke="#f59e0b" fill="none" opacity=".6"/>' for r in (10, 20, 30))
        return g + '<path d="M16,41 H116 M66,8 V74" stroke="#22d3ee" stroke-width=".8"/>' + lab(66, 88, "q_x") + lab(6, 44, "q_y", "start") + _n(98, 20, 1)
    if kind == "cuts":
        c1 = '<path d="M16,40 C30,40 40,12 66,12 S100,40 114,40" stroke="#0891b2" stroke-width="2" fill="none"/>'
        c2 = '<path d="M16,62 C30,62 40,30 66,30 S100,62 114,62" stroke="#db2777" stroke-width="2" fill="none"/>'
        return ax + c1 + c2 + lab(66, 88, "q (through the beam)") + _n(100, 30, 1) + _n(100, 70, 2)
    if kind == "gi":
        c1 = '<path d="M16,50 C26,50 30,16 40,16 S52,50 66,50 S80,16 92,16 S106,50 114,50" stroke="#0891b2" stroke-width="2" fill="none"/>'
        c2 = '<path d="M16,66 C40,64 50,20 60,20 S84,60 114,70" stroke="#db2777" stroke-width="2" fill="none"/>'
        return ax + c1 + c2 + lab(66, 88, "q_y (1) · q_z (2)") + _n(40, 10, 1) + _n(62, 30, 2)
    return ""


def schematic(kind):
    cx, cy = 70, 70
    if kind == "radial":
        img = _pattern() + _wedge(cx, cy, 8, 62, -179.9, 179.9, "#2563eb", .25) + \
              f'<path d="M{cx},{cy} L{cx + 58},{cy - 30}" stroke="#93c5fd" stroke-width="1.5" marker-end="url(#aR)"/>' + \
              '<text x="126" y="34" font-size="10" fill="#93c5fd">q</text>' + _n(26, 26, 1)
        cap = "1 · every pixel at the same distance from the beam (a full ring) is averaged into one point of I(q)"
    elif kind == "sectors":
        img = _pattern(aniso=True) + _wedge(cx, cy, 8, 62, -15, 15, "#e11d48") + _wedge(cx, cy, 8, 62, 165, 195, "#e11d48") + \
              _wedge(cx, cy, 8, 62, 75, 105, "#16a34a") + _wedge(cx, cy, 8, 62, 255, 285, "#16a34a") + _n(126, 70, 1) + _n(70, 10, 2)
        cap = "1 · wedge at 0° (and 180°) ± 15°: parallel · 2 · wedge at 90° (and 270°) ± 15°: perpendicular; one I(q) each"
    elif kind == "azim":
        img = _pattern(aniso=True) + _wedge(cx, cy, 34, 42, -179.9, 179.9, "#7c3aed", .45) + \
              f'<path d="M{cx + 50},{cy - 18} A53,53 0 0 0 {cx + 18},{cy - 50}" stroke="#c4b5fd" stroke-width="1.5" fill="none" marker-end="url(#aR)"/>' + \
              '<text x="116" y="20" font-size="10" fill="#c4b5fd">χ</text>' + _n(112, 70, 1) + _n(28, 70, 2)
        cap = "one q band (q from 0.5 to 0.8 nm⁻¹) followed round the ring: 1 and 2 are the bright arcs, the peaks of I(χ)"
    elif kind == "cake":
        img = _pattern() + "".join(f'<path d="M{cx},{cy} L{cx + 62 * _m.cos(_m.radians(a)):.1f},{cy - 62 * _m.sin(_m.radians(a)):.1f}" stroke="#e2e8f0" stroke-width=".7" opacity=".7"/>' for a in range(0, 360, 30)) + \
              "".join(f'<circle cx="{cx}" cy="{cy}" r="{r}" stroke="#e2e8f0" stroke-width=".7" fill="none" opacity=".7"/>' for r in (20, 36, 52)) + _n(98, 50, 1)
        cap = "the image cut into q rings × χ wedges and unrolled: rings become straight lines (1), so changes with angle are easy to see"
    elif kind == "qmap":
        img = _pattern() + "".join(f'<path d="M{x},6 V134" stroke="#e2e8f0" stroke-width=".5" opacity=".5"/>' for x in range(14, 140, 14)) + \
              "".join(f'<path d="M6,{y} H134" stroke="#e2e8f0" stroke-width=".5" opacity=".5"/>' for y in range(14, 140, 14)) + \
              f'<path d="M6,{cy} H134 M{cx},6 V134" stroke="#22d3ee" stroke-width="1"/>' + _n(118, 22, 1)
        cap = "the image resampled on a regular q_x × q_y grid (1): the same picture, in q units instead of pixels"
    elif kind == "cuts":
        img = _pattern() + f'<rect x="6" y="{cy - 4}" width="128" height="8" fill="#0891b2" opacity=".45"/>' + \
              f'<rect x="{cx - 4}" y="6" width="8" height="128" fill="#db2777" opacity=".45"/>' + _n(122, 58, 1) + _n(84, 124, 2)
        cap = "1 · horizontal strip through the beam · 2 · vertical strip (width set in pixels); one I(q) along each"
    elif kind == "gi":
        img = _pattern(gi=True) + f'<rect x="6" y="{cy - 14}" width="128" height="8" fill="#0891b2" opacity=".5"/>' + \
              f'<rect x="{cx - 4}" y="6" width="8" height="{cy - 6}" fill="#db2777" opacity=".5"/>' + \
              '<text x="8" y="88" font-size="9" fill="#94a3b8">sample horizon</text>' + _n(122, 50, 1) + _n(84, 18, 2)
        cap = "grazing incidence: 1 · cut along the Yoneda band, I(q_y) · 2 · cut at q_y = 0, I(q_z); uses the incident angle αᵢ"
    else:
        return ""
    defs = ('<defs><radialGradient id="gD"><stop offset="0" stop-color="#fde68a" stop-opacity=".9"/><stop offset=".35" stop-color="#b45309" stop-opacity=".45"/>'
            '<stop offset="1" stop-color="#120b1e" stop-opacity="0"/></radialGradient>'
            '<marker id="aR" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#e2e8f0"/></marker></defs>')
    return (f'<div class="ifig"><svg viewBox="0 0 140 140" width="140" height="140">{defs}{img}</svg>'
            f'<span class="ifig-arrow">→</span><svg viewBox="0 0 120 92" width="120" height="92">{_plot(kind)}</svg>'
            f'<div class="ifig-cap">{cap}</div></div>')


SCHEM = {"i_rad": "radial", "i_sec": "sectors", "i_az": "azim", "i_cake": "cake", "i_qmap": "qmap", "i_cut": "cuts", "i_gi": "gi"}


def itype(id_, name, gives, settings, on=False, dis=False):
    d = " disabled" if dis else ""
    head = f'<label class="inline" style="gap:6px"><input type="checkbox" id="{id_}"{" checked" if on else ""}{d}><b>{name}</b> <span class="hint">{gives}</span></label>'
    return ('<div class="itype"><div class="itxt">' + head + (opt(id_, 'on', sub(*settings)) if settings else '') + '</div>'
            + schematic(SCHEM.get(id_, '')) + '</div>')


S7 = (row('Integration types', itype('i_rad', 'Radial', 'I(q) over the full azimuth: the curve for the pipeline (1D/SAXS or 1D/WAXS/Reduction)', [], True, True)
          + itype('i_sec', 'Sectors', 'I(q) in wedges: parallel / perpendicular to flow, stretch or shear', [ir(h('centres') + txt('0, 90', '90px') + h('° · half width') + num(15, '60px') + h('°')), ir(h('or a pie / arc annotation on the test image'))])
          + itype('i_az', 'Azimuthal', 'I(χ) in a q band: orientation, order parameter', [ir(h('q') + num(0.5, '70px') + h('to') + num(0.8, '70px') + h('nm⁻¹ · χ bins') + num(360, '70px'))])
          + itype('i_cake', 'Cake', 'I(q, χ) map', [ir(h('q bins') + num(500, '70px') + h('χ bins') + num(360, '70px'))])
          + itype('i_qmap', 'q-map', 'I(qx, qy): the image on a q grid (like the SAXSanalysis 2D export)', [ir(h('bins') + num(500, '70px') + h('×') + num(500, '70px'))])
          + itype('i_cut', 'Line cuts', 'a horizontal and / or vertical strip through the beam', [ir(sel('i_cutd', [('v', 'vertical'), ('h', 'horizontal'), ('b', 'both')], 'b', '140px') + h('width') + num(5, '60px') + h('px · offset') + num(0, '60px') + h('px'))])
          + itype('i_gi', 'GISAXS', 'I(q_y) at the Yoneda band, I(q_z) at q_y = 0 (sets the GISAXS q transformation in step 4)', [ir(h('Yoneda band q_z') + num('', '80px', 'auto') + h('width') + num(0.05, '70px') + h('nm⁻¹'))]),
          'Everything except Radial goes to …/Reduction/extra/, so Average, Background and Quality never mix it in. Ticking GISAXS sets the GISAXS q transformation in step 4.')
      + row('Number of points', ir(sel('i_auto', [('auto', 'Automatic: radial extent in pixels divided by k (default)'), ('width', 'Fixed bin width'), ('n', 'Fixed number'), ('log', 'Log-spaced number (platform extra)')], 'auto', '360px'))
            + opt('i_auto', 'auto', sub(ir(h('k =') + num(2, '60px') + h('pixels per bin (1 to 3)')),
                  '<table class="sp-tbl" style="width:auto"><tr><th>Configuration</th><th>Radial extent</th><th>Points (k = 2)</th><th>Bin width</th></tr>'
                  '<tr><td>SAXS · Cu, ~1610 mm, 9 tiles (q to 5 nm⁻¹)</td><td>≈ 2600 px</td><td>≈ 1300</td><td>≈ 0.004 nm⁻¹</td></tr>'
                  '<tr><td>WAXS · Cu, ~490 mm, 9 tiles (q to 12 nm⁻¹)</td><td>≈ 2000 px</td><td>≈ 1000</td><td>≈ 0.012 nm⁻¹</td></tr>'
                  '<tr><td>one tile (beam near the edge)</td><td>≈ 1130 px</td><td>≈ 560</td><td>2 px</td></tr></table>',
                  h('worked out per configuration from its geometry; shown here for the reference data, estimated from the q range of the SAXSanalysis exports')))
            + opt('i_auto', 'width', sub(ir(h('bin width') + num(2, '70px') + sel('i_wu', [('px', 'pixels'), ('q', 'nm⁻¹')], 'px', '120px')), h('the same width for every configuration; best for panoramas')))
            + opt('i_auto', 'n', sub(ir(num(1000, '100px') + h('points over the q range (1000 in the reference template)'))))
            + opt('i_auto', 'log', sub(ir(num(300, '90px') + h('points, equally spaced in log q; integrated directly, each pixel counted once')))),
            'More points than pixels along the radius add no information. See the Guide for the reasoning.')
      + row('Statistic per bin', ir(sel('i_st', [('mean', 'Mean (default)'), ('clip', 'Sigma-clipped mean'), ('med', 'Median')], 'mean'))
            + opt('i_st', 'clip', sub(ir(h('clip at') + num(3, '60px') + h('σ,') + num(5, '60px') + h('iterations')), h('drops single bright pixels in a ring (spots, cosmic hits, crystallites)')))
            + opt('i_st', 'med', sub(ir(h('percentile') + num(50, '60px')))))
      + row('Accuracy', ir(sel('i_split', [('full', 'Split pixels between bins (accurate, default)'), ('bbox', 'Approximate split (faster)'), ('no', 'No splitting (fastest)')], 'full')), 'How a pixel is shared between neighbouring q bins.')
      + row('Unit', ir(sel('i_unit', [('qnm', 'q (nm⁻¹)'), ('qa', 'q (Å⁻¹)'), ('tth', '2θ (°)'), ('r', 'r (mm)')], 'qnm')))
      + row('q range', cb('i_qr', 'limit (Clip axis 1D, 6.1.9)', False) + opt('i_qr', 'on', sub(ir(num('', '100px', 'min') + h('to') + num('', '100px', 'max') + h('nm⁻¹, per configuration')))))
      + row('Azimuthal range', cb('i_chr', 'limit', False) + opt('i_chr', 'on', sub(ir(num('', '100px', 'min') + h('to') + num('', '100px', 'max') + h('°')))))
      + '<label class="r2d">Coarser 2D grid (2D outputs only)</label><div class="cell r2d">' + ir(sel('i_rb2', [('no', 'No (full detector pixels)'), ('2s', '2 × 2 (sum)'), ('2a', '2 × 2 (average)'), ('4s', '4 × 4 (sum)'), ('c', 'Custom')], 'no', '300px'))
            + opt('i_rb2', 'c', sub(ir(h('bins x') + num(100, '70px') + h('y') + num(100, '70px') + cb('i_rbavg', 'average (else sum)', False))))
            + '<span class="fnote">Merges n × n pixels for the cake, q-map and stitched image only, to make faint 2D features visible. Never applied to the 1D curve (SAXSanalysis Binning 2D, sequential).</span></div>\n'
      + row('Rebin the 1D', ir(sel('i_rb1', [('no', 'No (keep the full-resolution curve)'), ('bin', 'Binning 1D: average every n bins'), ('logr', 'Log rebinning: n points per decade'), ('res', 'Resampling 1D: interpolate onto a new grid')], 'no', '360px'))
            + opt('i_rb1', 'bin', sub(ir(h('n =') + num(3, '60px') + h('bins → one, weighted by pixel counts; errors propagated (SAXSanalysis 6.1.10)'))))
            + opt('i_rb1', 'logr', sub(ir(num(60, '70px') + h('points per decade of q; bins merged by weighted average, never split'))))
            + opt('i_rb1', 'res', sub(ir(h('points') + num(500, '80px') + sel('i_resg', [('lin', 'linear grid'), ('log', 'log grid')], 'log', '140px')),
                  '<span class="st-rev">interpolates: points are correlated and can outnumber the data. For display and grid matching only, never for fitting (SAXSanalysis 6.1.11).</span>')))
      + row('Copy for fitting', cb('i_fitcopy', 'also write a log-binned copy for fitting', True)
            + opt('i_fitcopy', 'on', sub(ir(num(250, '80px') + h('points, log-spaced, by weighted averaging of the full-resolution curve')),
                  h('written next to it as &lt;name&gt;_log.dat in extra/; the full-resolution .dat stays the pipeline file'))))
      + row('Error bars', '<span class="fnote" style="padding-top:8px;display:block">Set in step 3.</span>'))

# 8 Detector positions ----------------------------------------------------------
S8 = (row('Panorama', cb('p_on', 'combine the tiles of a measurement (…_Pano00 to …_Pano22)', True)
          + opt('p_on', 'on', sub(ir(h('to 1D') + sel('p_1d', [('mg', 'one I(q) from all tiles, each with its own position')], 'mg', '380px')),
                                  ir(h('wait for all tiles of a measurement, at most') + num(10, '70px') + h('min; then reduce what is there and flag it')),
                                  cb('p_2d', 'also a stitched 2D image', False),
                                  opt('p_2d', 'on', sub(ir(sel('p_merge', [('auto', 'automatic grid (SAXSanalysis auto merge)'), ('man', 'manual grid')], 'auto', '300px')),
                                                         opt('p_merge', 'man', ir(h('2D grid size x') + num(100, '70px') + h('y') + num(100, '70px'))),
                                                         cb('p_avg', 'average in a bin (else sum, as the reference template)', False),
                                                         '<div class="sp-chk">' + cb('p_o1', 'image + σ + coverage map') + cb('p_o2', '2D q-map', False) + cb('p_o3', 'cake I(q, χ)', False) + '</div>')),
                                  ir(h('seam check: flag when overlaps differ by more than') + num(3, '60px') + h('σ')))))
      + row('Gapless pairs', cb('p_gap', 'integrate the two shifted shots together', True))
      + row('SAXS + WAXS module', cb('p_wm', 'merge a simultaneous WAXS-module image (6.1.18)', False)
            + opt('p_wm', 'on', sub(ir(h('module calibration') + txt(ph=".poni of the WAXS module") + '<button class="btn btn-ghost btn-sm">Browse…</button>'), cb('p_wmc', 'fit the module centre with the standard (step 4)', False)))))

# 9 Merge and output --------------------------------------------------------------
S9 = (row('Output files', ir(sel('o_mode', [('split', 'SAXS and WAXS, split at q'), ('ranges', 'Several q ranges'), ('single', 'One merged curve'), ('sdd', 'One file per distance'),
                                             ('source', 'One file per source (Cu, Mo)'), ('sddr', 'Distance ranges'), ('sep', 'Each configuration separate')], 'split'))
          + opt('o_mode', 'split', sub(ir(h('split at q =') + num(7, '80px') + h('nm⁻¹ (default 7)')), h('below: 1D/SAXS/Reduction/&lt;sample&gt;_0001_SAXS.dat; above: 1D/WAXS/Reduction/&lt;sample&gt;_0001_WAXS.dat')))
          + opt('o_mode', 'ranges', sub(ir(h('q boundaries for the output files') + txt('2, 7, 20', '160px') + h('nm⁻¹')), h('one file per range; ranges below 7 nm⁻¹ in 1D/SAXS, the others in 1D/WAXS')))
          + opt('o_mode', 'single', sub(h('one curve over the whole q range: 1D/SAXS/Reduction/&lt;sample&gt;_0001_SWAXS.dat')))
          + opt('o_mode', 'sdd', sub(h('one file per distance: …_1598mm (1D/SAXS), …_478mm and …_59mm (1D/WAXS)')))
          + opt('o_mode', 'source', sub(h('…_Cu (all Cu distances merged) and …_Mo')))
          + opt('o_mode', 'sddr', sub(ir(h('distance ranges (mm)') + txt('1000-2000, 300-600, 50-120', '260px')), h('SAXSanalysis SAXS WAXS merge: all data in one distance range are merged into one file')))
          + opt('o_mode', 'sep', sub(h('no merge: one file per configuration'))))
      + row('Wait for configurations', ir(h('merge a sample when all its configurations are there, at most') + num(60, '70px') + h('min; then merge what is there and flag it')),
            'A sample is measured at several distances and sources one after the other.')
      + row('Mo source', ir(sel('o_mo', [('own', 'Its own file (&lt;sample&gt;_Mo_0001_WAXS.dat)'), ('merge', 'Merged with Cu on q')], 'own')))
      + row('When to merge', ir(sel('o_when', [('before', 'Here, before background'), ('after', 'After background (subtract per configuration first)')], 'before'))
            + opt('o_when', 'after', sub(h('the Background app subtracts each configuration, then merges with the same weights'))))
      + row('Merge weights', ir(sel('o_w', [('F', '∝ I/σ², as SAXSanalysis 8.4 (summing photons)'), ('iv', 'inverse variance 1/σ²')], 'F', '300px') + h('overlap check') + num(10, '60px') + h('% → Needs review, never rescaled silently')))
      + row('Also keep', cb('o_keep', 'each configuration as its own .dat', True) + opt('o_when', 'after', sub(h('needed for "after background", so it stays on'))))
      + row('Also export', '<div class="sp-chk">' + cb('e_pdh', 'PDH', False) + cb('e_atsas', 'ATSAS', False) + cb('e_nx', 'NeXus (.h5)', False) + cb('e_2d', '2D ASCII', False) + cb('e_ba', 'Born Again', False) + '</div>'
            + opt('e_pdh', 'on', sub(ir(h('PDH folder') + txt(ph="blank = exports/pdh") + cb('e_pdhl', 'line profile for line focus', False))))
            + opt('e_atsas', 'on', sub(ir(h('ATSAS folder') + txt(ph="blank = exports/atsas") + cb('e_atl', 'beam profile file and AH / LH for line focus', False))))
            + opt('e_nx', 'on', sub(ir(h('NeXus folder') + txt(ph="blank = exports/nexus") + h('(zipped .h5z, as SAXSanalysis)'))))
            + opt('e_2d', 'on', sub(ir(h('4 columns: qx, qy, I, σ (or x, y in mm)'))))
            + opt('e_ba', 'on', sub(ir(h('.pro project + gzipped intensity (GISAXS)'))))
            + sub(ir(h('name: prefix') + txt(w='110px', ph="e.g. MFI_SAXS") + h('postfix') + txt(w='90px', ph="merge")),
                  '<div class="sp-chk">' + cb('e_n1', 'file name', False) + cb('e_n2', 'frame number', False) + cb('e_n3', 'number', False) + cb('e_n4', 'sample name', False) + cb('e_n5', 'SDD', False) + cb('e_n6', 'temperature', False) + cb('e_n7', 'sample X / Y', False) + cb('e_ow', 'overwrite', True) + '</div>',
                  h('the name options of SAXSanalysis Export ASCII / PDH / ATSAS; the platform .dat keeps the beamline name')))
      + row('Compare with SAXSanalysis', cb('a_cmp', 'when a SAXSanalysis 1D export of the same measurement is found', True)
           + opt('a_cmp', 'on', sub(ir(h('find exports by') + txt('*_1D_*merge_1D.dat', '220px')), ir(h('compare in') + sel('a_cmpm', [('counts', 'counts (like for like)'), ('norm', 'normalised')], 'counts', '200px') + h('pass within ±') + num(2, '60px') + h('%')), h('result in the live log and the report'))))
      + row('Report', '<span class="fromfile">reports/&lt;sample&gt;_reduction.txt (+ PDF)</span>', 'Every step and value in processing order, the checks, and the comparison (ISO 17867).')
      + '<label>Details</label><div class="cell"><details class="sp-more"><summary>File names, footer, background</summary><div class="fg" style="margin-top:6px">'
      + row('File names', '<span class="fromfile">&lt;sample&gt;_0001_SAXS.dat · &lt;sample&gt;_Mo_0001_WAXS.dat · autonomous: &lt;recipe_id&gt;_sample_0001_SAXS.dat</span>',
            'The beamline pattern (keyword, index, detector): Average and Quality read them unchanged.')
      + row('Metadata footer', '<span class="fromfile">i0 = flux entering · bstop = flux exiting · transmission · exposure · sdd (stored, used) · wavelength · source · normalisation · thickness</span>',
            'The beamline keys; the footer also tells the Background app to use fixed scale 1.0 (the data are already ÷ I₀, T, t).')
      + row('Background', '<span class="fnote" style="padding-top:8px;display:block">Next, in the Background app on 1D: one Blank for all samples or one per sample, at fixed scale 1.0. Dispersions above about 1 vol %: solvent scaled by its volume share.</span>')
      + '</div></details></div>\n')

# Advanced ------------------------------------------------------------------------
S10 = (
        row('Desmear (line collimation, USAXS)', ir(sel('a_des', [('off', 'Off (point collimation)'), ('len', 'Lake: length profile'), ('lw', 'Lake: length + width profile')], 'off'))
             + opt('a_des', 'len|lw', sub(ir(h('beam profile') + txt('BeamProfile.h5z', '180px') + '<button class="btn btn-ghost btn-sm">Browse…</button>'),
                                         ir(h('prepare: q range for centring') + num('', '80px', 'min') + h('to') + num('', '80px', 'max') + h('smoothing') + num(5, '60px') + h('points') + num(100, '70px')),
                                         ir(h('max iterations') + num(30, '70px') + h('(Lake 1967; it magnifies noise)')))))
        )



READY = """
    <div class="card" id="readyCard"><div class="card-hd">{ico} Ready to watch
      <span style="margin-left:auto;display:flex;gap:6px"><button class="btn btn-primary btn-sm" onclick="openTest()">Test on one file</button><button class="btn btn-ghost btn-sm" onclick="spAll(true)">Open all</button><button class="btn btn-ghost btn-sm" onclick="spAll(false)">Close all</button></span></div>
      <table class="sp-tbl">
        <tr><td class="st-done">✓</td><td>Data directory</td><td class="muted">Ni_zeolites_10292026 (read in place)</td></tr>
        <tr><td class="st-done">✓</td><td>Mask</td><td class="muted">automatic (detector + beamstop + threshold)</td></tr>
        <tr><td class="st-rev">✗</td><td>Calibration per distance</td><td class="muted">478 mm ✓ · 59 mm ✓ · <b>1598 mm missing</b> → step 4 (AgBeh at 525 and 1645 mm found)</td></tr>
        <tr><td class="st-done">✓</td><td>Normalisation</td><td class="muted">relative (I₀ · T · t): no thickness needed</td></tr>
        <tr><td class="st-done">✓</td><td>Output</td><td class="muted">split at q = 7 nm⁻¹ → 1D/SAXS and 1D/WAXS</td></tr></table>
      <span class="fnote" style="display:block;margin-top:6px">Watch for new files (Run &amp; monitor) starts only when every line is ✓.</span></div>
""".replace("{ico}", ico("ui-pass"))
SP_SETUP = ('\n  <div id="tab-sp-setup" class="tab-panel">\n' + ORDER + READY + TEST
            + card(1, 'ui-folder', 'Directories and files', '2d', S1, 'c1')
            + card(2, 'calibration', 'Masks', '2d', S2, 'c2')
            + card(3, 'ui-settings', 'Frames and error bars', '2d', S3, 'c3')
            + card(4, 'calibration', 'Geometry, beam centre and q calibration', '2d', S5, 'c4')
            + card(5, 'ui-settings', 'Normalisation and transmission', '2d', S6, 'c5')
            + card(6, 'ui-ruler', 'Integration', '21', S7, 'c6')
            + card(7, 'ui-ruler', 'Detector positions (panorama, gapless)', '21', S8, 'c7')
            + card(8, 'ui-settings', 'Merge and output', '1d', S9, 'c8')
            + card(0, 'ui-wrench', 'Advanced (keep defaults if unsure)', '', S10)
            + LIT + SAVE + '\n  </div><!-- /tab-sp-setup -->\n')

SP_RUN = ""   # v10: Run & monitor is the beamline tab itself (same controls, same log)

JS = r"""
<script>
/* mockup only */
var INST='bl', TAB='setup';
function pickInst(i){INST=i; document.querySelectorAll('#sidebar .nav-btn').forEach(function(b){b.classList.toggle('active',b.dataset.inst===i);});
  document.getElementById('instNote').textContent = i==='bl'?'SSRL BL 1-5':'SAXSpoint 700'; show();}
function pickTab(t){TAB=t; document.querySelectorAll('.toptab').forEach(function(b){b.classList.toggle('active',b.dataset.t===t);}); show();}
function show(){var id=(INST==='bl'||TAB==='run')?('tab-'+TAB):('tab-sp-'+TAB); document.querySelectorAll('.tab-panel').forEach(function(p){p.classList.toggle('active',p.id===id);});
  var n=document.getElementById('instNote'); if(n) n.textContent=(INST==='bl'?'SSRL BL 1-5':'SAXSpoint 700')+(TAB==='run'?' · the same Run & monitor for both':'');}
window.switchTab=function(n){pickTab(n);};
/* processing order strip */
(function(){var S=[['Read','','2D'],['Mask','','2D'],['Frames, error bars','','2D'],['Geometry, q','','2D'],['Normalise, T','','2D'],['Integrate','','2D→1D'],['Panorama, gapless','','2D→1D'],['Merge, output','','1D']], c=document.getElementById('spChain'); if(!c) return;
  S.forEach(function(s,i){var e=document.createElement('span'); e.className='chip'; e.innerHTML='<span class="n">'+(i+1)+'</span>'+s[0]+' · <b>'+s[2]+'</b> <span class="muted" style="font-size:11px">'+s[1]+'</span>';
    e.onclick=function(){var c=document.getElementById('c'+(i+1)); c.classList.remove('closed'); c.scrollIntoView({behavior:'smooth',block:'start'});}; c.appendChild(e);});
  var b=document.createElement('span'); b.className='chip'; b.innerHTML='<span class="n" style="background:var(--muted)">→</span>Background app · <b>1D</b> <span class="muted" style="font-size:11px">BG</span>'; c.appendChild(b);})();
document.querySelectorAll('.sp-pills').forEach(function(g){g.querySelectorAll('.norm-pill').forEach(function(b){b.onclick=function(){
  g.querySelectorAll('.norm-pill').forEach(function(x){x.classList.toggle('active',x===b);});
  document.querySelectorAll('#tab-sp-setup .norm-eq-row').forEach(function(r){r.classList.toggle('eq-active',r.dataset.eq===b.dataset.v);});};});});
function spSplit(){var v=document.getElementById('sp-split').value;
  document.querySelectorAll('.sp-q').forEach(function(e){e.style.display=v==='split'?'':'none';}); document.querySelectorAll('.sp-r').forEach(function(e){e.style.display=v==='ranges'?'':'none';});
  var N={split:'Below the split: 1D/SAXS/Reduction/&lt;sample&gt;_SAXS.dat; above: 1D/WAXS/Reduction/&lt;sample&gt;_WAXS.dat.',ranges:'One file per q range: &lt;sample&gt;_q0.dat, _q1.dat …; ranges below 7 nm⁻¹ in 1D/SAXS, the others in 1D/WAXS.',
    single:'One curve over the whole range: 1D/SAXS/Reduction/&lt;sample&gt;_SWAXS.dat.',sdd:'One file per distance: &lt;sample&gt;_1598mm.dat (1D/SAXS), _478mm.dat and _59mm.dat (1D/WAXS).',
    source:'&lt;sample&gt;_Cu.dat (all Cu distances merged) and &lt;sample&gt;_Mo.dat.',sep:'No merge: one file per configuration.'};
  document.getElementById('sp-split-note').innerHTML=N[v];}
/* real files (window.__SP: the two LaB6 files) */
(function(){var D=window.__SP||[]; ['rfSel','lfSel'].forEach(function(id){var s=document.getElementById(id); if(!s) return;
  D.forEach(function(r,i){var o=document.createElement('option'); o.value=i; o.textContent=r.name; s.appendChild(o);});}); rfShow(); lfShow();})();
function rfShow(){var r=(window.__SP||[])[+document.getElementById('rfSel').value]; if(!r) return;
  document.getElementById('rfMeta').innerHTML='<tr><th>Value</th><th>Path in the file</th><th>In this file</th></tr>'+r.meta.map(function(m){return '<tr><td>'+m[0]+'</td><td class="mono">'+m[1]+'</td><td>'+m[2]+'</td></tr>';}).join('');}
function lfShow(){var r=(window.__SP||[])[+document.getElementById('lfSel').value]; if(!r) return;
  document.getElementById('lfImg').src=r.img; document.getElementById('lfD').src=r.beam_direct; document.getElementById('lfT').src=r.beam_trans; document.getElementById('lfM').src=r.tmap;
  var c=r.check, fl=function(b){return b?'<span class="st-rev">⚠</span>':'<span class="st-done">✓</span>';}, dT=Math.abs(c.T_images-c.T_file)/c.T_file;
  document.getElementById('lfChk').innerHTML='<tr><td>T file / images</td><td>'+c.T_file.toFixed(3)+' / '+c.T_images.toFixed(3)+'</td><td>'+fl(dT>0.01)+'</td></tr>'+
    '<tr><td>T over the spot</td><td>'+c.spot_min.toFixed(2)+' to '+c.spot_max.toFixed(2)+'</td><td>'+fl(c.spread>0.05)+'</td></tr>'+
    '<tr><td>T left / right</td><td>'+c.left.toFixed(2)+' / '+c.right.toFixed(2)+'</td><td>'+fl(Math.abs(c.left-c.right)>0.05)+'</td></tr>'+
    '<tr><td>Verdict</td><td colspan="2">'+(c.spread>0.05?'<span class="st-rev">Needs review: beam partly blocked or sample uneven</span>':'<span class="st-done">T can be used</span>')+'</td></tr>';
  document.getElementById('lfMeta').innerHTML='<tr><th>Value</th><th>Path in the file</th><th>Used</th></tr>'+r.meta.map(function(m){return '<tr><td>'+m[0]+'</td><td class="mono">'+m[1]+'</td><td>'+m[2]+'</td></tr>';}).join('')
    +(r.fit?'<tr><td>Distance used</td><td class="mono">calibration (LaB6)</td><td><b>'+r.fit.L_mm+' mm</b> (stored '+r.sdd_mm+' mm)</td></tr>':'<tr><td>Distance used</td><td class="mono">calibration</td><td>needs AgBeh at this distance</td></tr>');
  var cv=document.getElementById('lf1d'), g=cv.getContext('2d'), W=cv.width, H=cv.height, m={l:40,r:8,t:8,b:24}; g.clearRect(0,0,W,H);
  var all=[].concat(r.curves.file[1], r.curves.fit?r.curves.fit[1]:[]).filter(function(v){return v>0;}), hi=Math.log10(Math.max.apply(null,all)), lo=Math.max(Math.log10(Math.max(1e-3,Math.min.apply(null,all))),hi-2.5), qm=r.qmax;
  var X=function(q){return m.l+q/qm*(W-m.l-m.r);}, Y=function(v){return m.t+(1-(Math.log10(Math.max(v,1e-3))-lo)/(hi-lo||1))*(H-m.t-m.b);};
  var mut=getComputedStyle(document.body).getPropertyValue('--muted')||'#888'; g.font='11px system-ui'; g.fillStyle=mut; for(var k=0;k<=4;k++){g.fillText((qm*k/4).toFixed(0),X(qm*k/4)-6,H-6);} g.fillText('q (nm⁻¹)',W-54,H-6);
  r.lab6_q.forEach(function(q){if(q<qm){g.globalAlpha=.5; g.strokeStyle='#e11d48'; g.setLineDash([3,3]); g.beginPath(); g.moveTo(X(q),m.t); g.lineTo(X(q),H-m.b); g.stroke(); g.setLineDash([]); g.globalAlpha=1;}});
  var line=function(c,col,w){g.strokeStyle=col; g.lineWidth=w; g.beginPath(); c[0].forEach(function(q,i){var x=X(q),y=Y(c[1][i]); i?g.lineTo(x,y):g.moveTo(x,y);}); g.stroke();};
  line(r.curves.file,'#94a3b8',1.1); if(r.curves.fit) line(r.curves.fit,'#16a34a',1.4);}

/* v11: show the options of the choice that is selected */
function evalShow(){document.querySelectorAll('.opt[data-show]').forEach(function(e){var p=e.dataset.show.split(':'), vals, v;
  if(p[0]==='pill'){vals=p[2].split('|'); var a=document.querySelector('.sp-pills[data-name="'+p[1]+'"] .norm-pill.active'); v=a?a.dataset.v:'';}
  else {vals=p[1].split('|'); var c=document.getElementById(p[0]); if(!c){return;} v=(c.type==='checkbox')?(c.checked?'on':'off'):c.value;}
  e.style.display=vals.indexOf(v)>=0?'':'none';});}
document.addEventListener('change',evalShow); document.addEventListener('click',function(){setTimeout(evalShow,0);}); evalShow();

/* v13: card summaries, open / close, linked options */
function val(id){var e=document.getElementById(id); if(!e) return ''; if(e.type==='checkbox') return e.checked; return e.options?e.options[e.selectedIndex].text:e.value;}
var SUMS={c1:function(){return 'data: Ni_zeolites_10292026 · standards skipped by name · waits for all tiles';},
  c2:function(){return 'mask: '+val('m_src').split(' (')[0].toLowerCase()+' · beamstop '+(val('m_bs')?'on':'off')+' · threshold '+(val('m_thr')?'on':'off');},
  c3:function(){return val('f_mode')+' · outliers '+(val('f_out')?'rejected':'kept')+' · error: '+val('f_err').toLowerCase();},
  c4:function(){return val('g_src')+' · beam centre: '+val('g_bc').toLowerCase()+' · q check '+(val('g_qc').indexOf('Off')===0?'off':'on');},
  c5:function(){var a=document.querySelector('.sp-pills[data-name="spnorm"] .active'); return (a?a.textContent:'')+' · T check '+(val('n_tc')?'on':'off')+' · self-absorption '+(val('n_sa2')?'on':'off');},
  c6:function(){var t=['i_rad','i_sec','i_az','i_cake','i_qmap','i_cut','i_gi'].filter(function(i){return val(i);}).map(function(i){return document.getElementById(i).parentNode.querySelector('b').textContent;}); return t.join(', ')+' · '+val('i_st').toLowerCase();},
  c7:function(){return 'panorama '+(val('p_on')?'combined':'off')+(val('p_2d')?' + 2D image':'')+' · gapless '+(val('p_gap')?'on':'off');},
  c8:function(){return val('o_mode')+' · Mo: '+val('o_mo').split(' (')[0].toLowerCase()+' · merge '+val('o_when').split(' (')[0].toLowerCase();}};
function spSum(){Object.keys(SUMS).forEach(function(id){var c=document.getElementById(id); if(!c) return; var s=c.querySelector('.csum');
  if(!s){s=document.createElement('div'); s.className='csum'; c.querySelector('.card-hd').after(s);} try{s.textContent=SUMS[id]();}catch(e){s.textContent='';}});}
function spOpen(c,on){c.classList.toggle('closed',!on);}
function spAll(on){Object.keys(SUMS).forEach(function(id){var c=document.getElementById(id); if(c) spOpen(c,on);});}
Object.keys(SUMS).forEach(function(id){var c=document.getElementById(id); if(!c) return; var hd=c.querySelector('.card-hd'); hd.style.cursor='pointer';
  hd.onclick=function(){spOpen(c,c.classList.contains('closed'));}; if(id!=='c1') spOpen(c,false);});
function openTest(){var t=document.getElementById('testCard'); t.style.display=''; t.scrollIntoView({behavior:'smooth',block:'start'});}
function spLinks(){var gi=document.getElementById('i_gi'), qt=document.getElementById('g_qt'); if(gi&&qt&&gi.checked&&qt.value!=='gi'){qt.value='gi';}
  var w=document.getElementById('o_when'), k=document.getElementById('o_keep'); if(w&&k){if(w.value==='after'){k.checked=true; k.disabled=true;} else k.disabled=false;}}
document.addEventListener('change',function(){spLinks(); evalShow(); spSum();}); document.addEventListener('click',function(){setTimeout(spSum,0);}); spSum();

/* v16: Settings | Guide tabs in each step card */
(function(){var G=window.__GUIDE||{}; Object.keys(G).forEach(function(id){var c=document.getElementById(id); if(!c) return;
  var hd=c.querySelector('.card-hd'), fg=c.querySelector(':scope > .fg'), bar=document.createElement('div'), g=document.createElement('div');
  bar.className='ctabs'; bar.innerHTML='<button type="button" class="ctab on" data-v="set">Settings</button><button type="button" class="ctab" data-v="guide">Guide</button>';
  g.className='cguide'; g.innerHTML=G[id]; g.style.display='none'; hd.after(bar); fg.after(g);
  bar.querySelectorAll('.ctab').forEach(function(b){b.onclick=function(ev){ev.stopPropagation(); bar.querySelectorAll('.ctab').forEach(function(x){x.classList.toggle('on',x===b);});
    var gd=b.dataset.v==='guide'; g.style.display=gd?'':'none'; fg.style.display=gd?'none':''; c.classList.remove('closed');};});});})();

/* v20: the coarser 2D grid only when a 2D output is ticked */
function show2d(){var on=['i_cake','i_qmap','p_2d'].some(function(id){var e=document.getElementById(id); return e&&e.checked;});
  document.querySelectorAll('.r2d').forEach(function(e){e.style.display=on?'':'none';});}
document.addEventListener('change',show2d); show2d();
/* simulated run on the reference names */
var RUN=[['FAU_C1 · SAXS Cu','9','1598 mm (cal. pending)','SAXS'],['FAU_C1 · WAXS Cu','9','490.1 mm','WAXS'],['FAU_C1 · Extreme WAXS Cu','9','70.65 mm','WAXS'],['FAU_C1 · Extreme WAXS Mo','9','70.65 mm','WAXS_Mo'],
  ['Blank_C4 · SAXS Cu','9','1598 mm (cal. pending)','SAXS'],['Blank_C4 · WAXS Cu','9','490.1 mm','WAXS']], spT=null, spI=0;
function spLog(s,c){var b=document.getElementById('spLog'); if(b.textContent==='Waiting for run…') b.innerHTML=''; b.innerHTML+='<div'+(c?' class="'+c+'"':'')+'>['+new Date().toTimeString().slice(0,8)+'] '+s+'</div>'; b.scrollTop=1e9;}
function spRow(i,st){var t=document.getElementById('spFiles'), r=RUN[i], e=document.getElementById('spr'+i); if(!e){e=t.insertRow(-1); e.id='spr'+i;}
  e.innerHTML='<td>'+r[0]+'</td><td>'+r[1]+'</td><td>'+r[2]+'</td><td>from file</td><td>from file</td><td>—</td><td class="mono">'+r[0].split(' ')[0]+'_'+r[3]+'.dat</td><td>'+st+'</td>';}
function spStep(){if(spI>=RUN.length){clearInterval(spT); spT=null; var bd=document.getElementById('spBadge'); bd.textContent='Ready'; bd.className='badge b-green';
    spLog('✓ FAU_C1 merged at q = 7 nm⁻¹ → 1D/SAXS/Reduction/FAU_C1_SAXS.dat, 1D/WAXS/Reduction/FAU_C1_WAXS.dat, FAU_C1_WAXS_Mo.dat (simulated)','lg-ok'); return;}
  spRow(spI,'<span class="st-run">reducing</span>'); spLog('▶ '+RUN[spI][0]+': 9 tiles · mask · frames · flags · geometry '+RUN[spI][2]+' · I₀ · T check · integrate · panorama'); var i=spI; setTimeout(function(){spRow(i,'<span class="st-done">✓</span>');},500); spI++;}
function spRun(){if(spT) return; spI=0; var bd=document.getElementById('spBadge'); bd.textContent='Running…'; bd.className='badge b-orange'; spT=setInterval(spStep,900); spStep();}
function spMonitor(){if(document.getElementById('spMon').checked){spLog('Watching the data directory every 10 s'); spRun();} else spLog('Watching stopped');}
</script>
"""



# ── v16: a Guide tab in every step card ──────────────────────────────────────
def _g(what, steps, defaults, watch, check, refs):
    li = lambda xs: "<ul>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>"
    return (f'<div class="gsec"><h4>What this step does</h4><p>{what}</p></div>'
            f'<div class="gsec"><h4>How to set it</h4><ol>' + "".join(f"<li>{x}</li>" for x in steps) + '</ol></div>'
            f'<div class="gsec"><h4>Defaults, and when to change them</h4>{li(defaults)}</div>'
            f'<div class="gsec"><h4>Watch out for</h4>{li(watch)}</div>'
            f'<div class="gsec"><h4>Check it</h4>{li(check)}</div>'
            f'<div class="gsec gref"><h4>References</h4>{li(refs)}</div>')


GUIDE = {
 "c1": _g("Tells the app where SAXSdrive writes its files and where the 1D files go. Set it once, before the measurement starts; with Watch for new files on, every new file is reduced as it arrives.",
   ["Point <b>Data directory</b> at the SAXSdrive experiment folder (or at the project's 2D/SAXS when the reactor copies the files).",
    "Leave <b>Output</b> and <b>PONI directory</b> blank to use the hub project folders.",
    "Open <b>What is read from a file</b> with the first file: check distance, wavelength, exposure, I₀ and T look right.",
    "Press <b>Test on one file</b> before starting the watch."],
   ["Files <code>*_frames*.h5z</code>: the raw SAXSdrive files. Change only if SAXSdrive names files differently.",
    "Calibration standards by name (AgBeh, LaB6): they are not reduced as samples but offered to step 4.",
    "File complete after 5 s of unchanged size: raise it (e.g. 15 s) for a slow network drive.",
    "Experiment protocol: used when present for sample names and the sequence."],
   ["Do not point the data directory at a SAXSanalysis <i>Processed</i> folder: those files are already averaged and would be processed twice (they are skipped by the exclude pattern).",
    "The .h5z is a zip; it is unpacked to a temporary copy and never changed.",
    "A file whose detector flags say a correction was not applied is flagged."],
   ["Ready to watch: the Data directory line is ✓.", "The live log lists each file as it is found."],
   ["SAXSanalysis manual D21IB012EN-H §2.1 (data files)", "SAXSpoint 700 Reference Guide §8.4–8.5 (experiment folders)"]),
 "c2": _g("Removes pixels that carry no valid signal: detector gaps and bad pixels, the beamstop and its arm, anything else that shades the detector.",
   ["Keep <b>Create automatically</b> unless something else shades the detector.",
    "If a holder, window or cell edge casts a shadow, <b>provide</b> or <b>draw</b> a mask once per distance and save it in the PONI directory (as on the 1-5 side).",
    "Set the <b>beamstop radius</b> so the stop and its edge are covered.",
    "Check on the test file: masked pixels are grey."],
   ["Detector mask from each file (gaps, dead and hot pixels, −1 pixels): always on.",
    "Beamstop 1.5 mm, circle + arm: enlarge if a bright rim shows round the stop.",
    "Threshold 0 to 1e100 (as the reference template): lower the upper limit only to remove isolated hot spots.",
    "Direct beam in a panorama tile: masked, because some tiles see the beam beside the stop."],
   ["Too small a beamstop mask leaks the stop edge into the lowest q: a sharp upturn or spike in I(q).",
    "Too large a mask costs q_min, the largest sizes you can see.",
    "A drawn mask belongs to one distance; the 59 mm and 1598 mm geometries need their own."],
   ["Test on one file: grey areas cover the stop, its arm and the gaps.", "The 1D has no spike at the lowest q."],
   ["SAXSanalysis §6.2.5 (masking)", "Pauw 2017 (masking, step MK): mask first, before any correction"]),
 "c3": _g("Combines the frames of one measurement and attaches an error bar to every point.",
   ["Keep <b>Average all</b> for stable samples.",
    "Use <b>Average + median</b> when single frames show spikes, <b>Selected frames</b> when the sample changed during the measurement, <b>Keep every frame</b> for a time series.",
    "Leave <b>Reject outlier frames</b> on."],
   ["Outlier test 5 × MAD on the total counts: catches bubbles, beam drops and a moving sample. Lower to 3 only with many frames.",
    "Error bar: the larger of counting error and frame spread (Pauw). Frame spread needs 5 or more frames; with fewer, counting error is used and the report says so.",
    "Spread within each ring (azimuthal): for samples where the ring itself varies."],
   ["With 2 frames (as in the reference data) the frame spread is not reliable: the counting error is used.",
    "Rejecting frames of a sample that changes on purpose (kinetics) loses the information: use Keep every frame instead.", "The detector has already corrected the count rate, so σ is estimated from corrected counts; at very high count rates it is slightly too small (Pauw 2017: estimate it before the dead-time correction)."],
   ["The log and report list frames kept and rejected per file."],
   ["SAXSanalysis §6.2.2 (frame averager)", "Pauw 2013 (error estimation); Pauw 2017 step PU", "docs/ERROR_PROPAGATION.md"]),
 "c4": _g("Turns pixels into q. This sets the accuracy of every size you will report: a wrong distance shifts all q values.",
   ["Measure a standard at every distance you use: <b>AgBeh</b> for long distances (first ring q = 1.076 nm⁻¹), <b>LaB₆</b> for short ones (first ring q = 15.1 nm⁻¹).",
    "Choose <b>Calibration per distance</b> and give each distance its .poni (Fit now, the Calibration app, or import the SAXSanalysis .xml).",
    "Keep the beam centre <b>refined by moments</b>, recalculated for every file.",
    "Leave the <b>q check</b> on: it compares the standard's rings with the geometry used."],
   ["The stored distance is only a starting value: in the reference data it was 11.8 mm short at 59 and 478 mm.",
    "Interpolating between calibrated distances is a fallback; calibrating at the exact distance is better.",
    "Tilt from the file (0.65 mrad); align image to beam only for a line-shaped beam.",
    "q check limit 0.5 %."],
   ["Using the stored distance uncorrected shifts q by up to 20 % at the shortest distance.",
    "At Extreme WAXS SAXSdrive moves the sample towards the detector: calibrate with the standard in the same position as the samples.",
    "LaB₆ has no ring at long distances (its first ring is beyond the detector): use AgBeh there.",
    "1598 mm has no calibration in the reference data yet: AgBeh at 525 and 1645 mm exists."],
   ["Ready to watch: every distance ✓.", "Test on one file: the standard's rings sit on the overlay; the q check is within the limit."],
   ["SAXSanalysis §6.2.3 (q transformation), §6.2.4 (zero point), §6.2.7–6.2.8 (beamline parameter fit)",
    "T. C. Huang et al., J. Appl. Cryst. 26, 180 (1993) (AgBeh); NIST SRM 660 (LaB₆); Pauw 2013 (q calibration with a standard)"]),
 "c5": _g("Puts every measurement on the same scale: divides by exposure time t, incident flux I₀, transmission T and pixel solid angle ΔΩ. Then sample and Blank can be subtracted directly.",
   ["Keep <b>I₀ · T · t (relative)</b> unless you need absolute units.",
    "For <b>cm⁻¹</b> choose Absolute, volume and give the thickness (one value, by sample name, or from the recipe).",
    "For <b>mass units</b> (specific surface) give composition and density too.",
    "Leave the <b>transmission check</b> on and look at its flags."],
   ["Relative units by default: powder thickness is rarely known well. SAXSanalysis also stops at partial absolute units in its reduction and converts fully inside its analysis tools (§7.3.4); here the full conversion is an output option.",
    "T check: spread over the beam spot 5 %, file vs images 1 %, I₀ vs recent files 3 %, between distances 2 %.",
    "Self-absorption above 2θ = 5°: matters at Extreme WAXS.",
    "Polarisation p = 0 (unpolarised): the factor (1 + cos²2θ)/2 is about 0.7 at 2θ = 50°, so it matters at Extreme WAXS and is negligible in SAXS.",
    "Absolute-scale check with water now and then (≈ 0.0163 cm⁻¹ at 20 °C)."],
   ["A flagged T usually means the beam was partly blocked or the sample is uneven (seen in the LaB₆ 59 mm file): the measurement goes to Needs review.",
    "T close to 1 (weak absorber): the Blank subtraction is sensitive; measure longer.",
    "T far below 0.1: the sample is too thick (multiple scattering); about 1/e ≈ 0.37 gives the best signal.",
    "The Background app must use a fixed scale of 1.0 for these files (the footer tells it)."],
   ["Test on one file: the T table shows ✓; the beam images look round and even."],
   ["SAXSanalysis §8.1 (data normalisation), §6.2.9 (absolute intensities)", "Pauw 2017 (time, flux, transmission, self-absorption and polarisation corrections)",
    "D. Orthaber et al., J. Appl. Cryst. 33, 218 (2000) (water); A. J. Allen et al., J. Appl. Cryst. 50, 462 (2017) (glassy carbon)"]),
 "c6": _g("Turns the 2D image into curves. Radial I(q) is the curve for the pipeline; the other types are extra views written to extra/.",
   ["Keep <b>Radial</b> (always on).",
    "Tick <b>Sectors</b> or <b>Azimuthal</b> for oriented samples (flow, shear, stretch, fibres), <b>Cake</b> to inspect a whole pattern, <b>Line cuts</b> or <b>GISAXS</b> for grazing incidence.",
    "Keep the automatic number of points (radial pixels ÷ 2); keep the log-binned copy for fitting."],
   ["Mean per bin; sigma-clipped mean removes single bright pixels (cosmic hits, dust).",
    "Split pixels between bins (accurate).",
    "q and azimuthal range: unlimited unless part of the detector is unusable."],
   ["More points than pixels along the radius add no information, only noise; resampled points are never for fitting.",
    "Do not sigma-clip strongly textured Bragg rings (spotty crystalline powders): it removes real intensity. Use the mean there.",
    "Only Radial goes into Average, Background and Quality."],
   ["Test on one file: the 1D looks smooth; the extra views appear in extra/."],
   ["SAXSanalysis §6.2.6 (data reduction modes)", "G. Ashiotis et al., J. Appl. Cryst. 48, 510 (2015) (pyFAI)"]),
 "c7": _g("Combines the images taken at several detector positions (panorama, gapless) into one measurement.",
   ["Keep <b>Panorama</b> on: tiles named …_Pano00 to …_Pano22 are one measurement.",
    "Leave the 1D as <b>one I(q) from all tiles</b>: each tile keeps its own position, nothing is stitched for the 1D.",
    "Tick the stitched 2D image only if you want to look at the whole pattern or draw masks on it."],
   ["Wait for all tiles at most 10 min; then reduce what is there and flag it.",
    "Seam check 3 σ: overlapping tiles must agree.",
    "Gapless pairs on: the shifted shot fills the module gaps."],
   ["A tile that sees the direct beam must be masked (step 2), or the curve gets a huge spike.",
    "Tiles of different measurements must not mix: they are grouped by name and time.",
    "Module gaps are filled only where tiles overlap; gapless fills them all."],
   ["The log says how many tiles each measurement used.", "With the 2D image: the coverage map has no unexpected holes."],
   ["SAXSanalysis §6.1.12 (Binning 2D combiner)", "SAXSpoint 700 Reference Guide §8.5 (panorama, gapless)"]),
 "c8": _g("Merges the distances and sources of a sample, or splits the q range, and writes the files the rest of the platform reads.",
   ["Keep <b>SAXS and WAXS, split at q = 7 nm⁻¹</b>: SAXS goes to 1D/SAXS, WAXS to 1D/WAXS, as for the beamline.",
    "Keep Mo as its own file unless you need one curve.",
    "Leave <b>Also keep each configuration</b> on.",
    "Choose <b>After background</b> if the Blank differs strongly between distances."],
   ["Weights ∝ I/σ², as SAXSanalysis 8.4: each dataset counts in proportion to the photons it carries (inverse variance 1/σ² as an option); overlap check 10 %: a mismatch is flagged, never rescaled silently.",
    "Wait for all configurations of a sample at most 60 min.",
    "File names follow the beamline pattern (&lt;sample&gt;_0001_SAXS.dat), so Average and Quality read them unchanged."],
   ["Configurations measured with a different sample position or a different T should not be merged blindly: the overlap check shows it.",
    "Rescaling to make overlaps meet hides a real problem (thickness, T, calibration).",
    "Background subtraction happens next, in the Background app, at fixed scale 1.0."],
   ["The report lists the overlap ratios; the files appear in 1D/SAXS and 1D/WAXS."],
   ["SAXSanalysis §6.1.18 (SAXS WAXS merge), §8.4 (merge I(q))", "ISO 17867:2020 (report the method and settings)"]),
}


# ── v17: every input of every step, explained, with its reference ─────────────
# (input, what it means, default, range or units, reference)
SA = "SAXSanalysis D21IB012EN-H"
RG = "SAXSpoint 700 Reference Guide D21IB025EN-B"
P17 = "Pauw et al., J. Appl. Cryst. 50, 1800 (2017)"
P13 = "Pauw, J. Phys.: Condens. Matter 25, 383201 (2013)"
FAI = "Ashiotis et al., J. Appl. Cryst. 48, 510 (2015); pyFAI documentation"
REF = "reference data (Ni zeolites, Oct–Nov 2026)"

INPUTS = {
 "c1": [
  ("Data directory (2D)", "Folder SAXSdrive writes into; searched in subfolders (frames/&lt;sample&gt;/&lt;configuration&gt;/).", "the hub project's 2D/SAXS", "a folder path", f"{RG} §8.4 (experiment folders)"),
  ("Output directory (1D)", "Where the .dat files go: 1D/SAXS/Reduction and 1D/WAXS/Reduction.", "blank = hub project 1D/", "a folder path", "platform layout (CLAUDE.md, Experiment Data Structure)"),
  ("PONI directory", "Folder of the calibration files (.poni) and masks (.edf), one per distance.", "blank = hub project poni/", "a folder path", "as on the 1-5 side"),
  ("Files (include / exclude)", "Name patterns of the raw files to read and of files to skip.", "*_frames*.h5z · exclude *averaged*, *_1D_*.dat, *.sasf*", "glob patterns", f"{SA} §2.1 (.h5z = zipped HDF5)"),
  ("Calibration standards", "Files matching these names are standards: not reduced as samples, offered to step 4.", "*AgBeh*, *LaB6*, *Lab6*", "glob patterns", "—"),
  ("File complete", "A file is read only after its size has not changed for this long, so a file still being written is never read.", "5 s", "1 to 120 s", "—"),
  ("Experiment protocol", "Uses *.Protocol.xml / *.Experiment.xml / Samples.xml for sample names, sequence and T per measurement.", "use when present", "use · this file · ignore", f"{RG} §8.4, §8.11 (names are in the protocol, not the file name)"),
  ("Detector and corrections", "Read from each file: detector, pixel size, wavelength, and whether count rate, flat field and pixel mask were applied.", "from the file", "—", "NeXus entry/instrument/detector (countrate_correction_applied, flatfield_applied, pixel_mask_applied)"),
 ],
 "c2": [
  ("Mask", "Where the mask comes from: created automatically, provided as files per distance, or drawn.", "create automatically", "automatic · files · drawn", f"{SA} §6.2.5"),
  ("Mask filename (per distance)", "A mask file in the PONI directory, added to the detector mask (as the 1-5 mask filename).", "blank = automatic", ".edf · .npy · SAXSanalysis mask", "as on the 1-5 side"),
  ("Shapes (drawing)", "Rectangle, pie or arc (the SAXSanalysis annotations), or a polygon (platform extra); every pixel inside is masked. Unmask all clears them.", "rectangle", "rectangle · pie · arc · polygon", f"{SA} §6.2.5.1 (region masking)"),
  ("Detector mask", "Module gaps, dead and hot pixels from pixel_mask, and pixels SAXSdrive set to −1.", "all on", "—", "NeXus pixel_mask; masking before any correction: Pauw 2017 step MK"),
  ("Beamstop radius", "Radius of the masked disc around the beam on the detector.", "1.5 mm", "0.5 to 5 mm (the file gives the beamstop: 1, 2, 3 mm)", f"{RG} §7.4.2 (beamstop settings)"),
  ("Beamstop shape", "Circle only, or circle plus the arm that holds the stop.", "circle + arm", "circle · circle + arm", f"{SA} §6.2.5.1 (pie annotation)"),
  ("Threshold (keep min &lt; I &lt; max)", "Pixels outside the limits are masked. Reset restores the defaults.", "0 to 1e100", "counts", f"{SA} §6.2.5.2; {REF} template"),
  ("Direct beam in a panorama tile", "A tile that sees the beam beside the stop: mask a disc round it, leave the tile out, or keep it.", "mask, 2 mm", "0.5 to 10 mm", f"{RG} §8.5 (panorama)"),
 ],
 "c3": [
  ("Counting error", "σ² = counts per pixel from the raw counts, carried through every step.", "always", "—", f"{P17} step PU; {P13}"),
  ("Combine frames", "Average all · average then median over N · selected frames · keep every frame.", "average all", "—", f"{SA} §6.2.2 (frame averager); {REF}: median 0"),
  ("Median over N", "Median over N frames after averaging: removes spikes in single frames.", "3", "3 to number of frames", f"{SA} §6.2.2"),
  ("Selected frames", "Only these frames are used, e.g. when the sample changed.", "1-8", "frame list, 1 = first", f"{SA} §6.2.2"),
  ("Separate output per input file", "One averaged result per file instead of one for all inputs.", "off", "—", f"{SA} §6.2.2 (tip)"),
  ("Reject outlier frames", "A frame whose total counts differ from the median by more than N × MAD is left out.", "on, 5 × MAD", "3 to 10", "robust statistics (median absolute deviation)"),
  ("Error bar", "Larger of counting error and frame spread · counting error · frame spread · spread within each ring.", "larger of the two", "—", f"{P13} (uncertainty estimates); docs/ERROR_PROPAGATION.md"),
 ],
 "c4": [
  ("Geometry from", "Calibration per distance (.poni) · SAXSanalysis calibration (.xml) · fit now · file geometry + offset · file geometry as stored.", "calibration per distance", "—", f"{SA} §6.2.7–6.2.8"),
  ("Calibration file per distance", "A .poni for each stored distance; matched to each file by its distance.", "—", ".poni (pyFAI)", f"{FAI}"),
  ("Interpolate between distances", "Calibrated values interpolated linearly with the stored distance.", "on", "—", f"{SA} §6.2.7"),
  ("Distance without a calibration", "Refuse the file, or use the file geometry plus the offset.", "refuse", "—", "—"),
  ("Standard (fit now)", "Calibrant whose rings are fitted.", "AgBeh", "AgBeh · Al₂O₃ · Si (SAXSanalysis list) · LaB₆ (pyFAI)", f"{SA} §6.2.7; Huang et al., J. Appl. Cryst. 26, 180 (1993) (AgBeh d₀₀₁ = 5.838 nm); NIST SRM 660 (LaB₆)"),
  ("Fit: distance, detector tilt", "Parameters adjusted to put the rings on their positions.", "distance", "—", f"{SA} §6.2.7"),
  ("Points per ring, part of the ring", "n = q·n₀ intensity points per ring, taken over this opening angle.", "n₀ = 20, 360°", "n₀ 5 to 100; 0 to 360°", f"{SA} §6.2.7"),
  ("Offset (file geometry + offset)", "Added to the stored distance.", "11.8 mm", "mm", f"{REF}: SAXSanalysis calibrations 478.34 → 490.10, 58.84 → 70.65 mm"),
  ("Beam centre", "From the file · refined by moments · by click · manual.", "refine by moments", "—", f"{SA} §6.2.4"),
  ("Moments box, recalculate", "Centre of mass of the beam in a box of ± this size, for every file.", "± 9 mm, every file", "1 to 20 mm", f"{SA} §6.2.4.2; {REF} template"),
  ("Manual centre x, y", "Beam position in pixels.", "509.2, 56.1 px (file)", "pixels", "x = −x_translation / pixel, y = −height / pixel (NeXus)"),
  ("Tilt", "Detector tilt from the file.", "0.65 mrad", "mrad", "NeXus meridional_angle"),
  ("Align image to beam", "Rotate the image so a line-shaped beam is horizontal: by fit, or a typed angle.", "off", "°", f"{SA} §6.2.1"),
  ("q-scale transformation", "Standard transmission, or GISAXS projection with the incident angle αᵢ.", "standard", "αᵢ in °", f"{SA} §6.2.3 (Q transformation)"),
  ("q check", "Compares the standard's ring positions with the geometry used.", "on, 0.5 %", "0.1 to 2 %", "Pauw 2013 (q calibration with a standard)"),
 ],
 "c5": [
  ("Normalise by", "None · relative (÷ t, I₀, T, ΔΩ) · absolute volume (also ÷ d) · absolute mass (also ÷ ρ·t_eff).", "relative", "—", f"{SA} §8.1.1–8.1.2"),
  ("÷ t, I₀, T, ΔΩ", "Exposure time, incident flux, transmission, pixel solid angle; each can be switched off for tests.", "all on", "—", f"{P17} (time, flux, transmission, solid angle); NeXus count_time, flux_entering_sample, transmittance"),
  ("Thickness d", "Sample thickness for cm⁻¹: one value, by sample name, or from the protocol / recipe.", "none (relative)", "mm", f"{SA} §8.1.2 (volume-weighted)"),
  ("Composition, density", "For mass units: µ from xraydb at each file's energy, t_eff = −ln T / µ.", "none", "formula; g/cm³", f"{SA} §8.1.2 (mass-weighted)"),
  ("Transmission check", "Checks T on the two beam images of every file; failure → Needs review or not written.", "on", "—", "platform check (beam images: NeXus direct_beam_image, transmitted_beam_image)"),
  ("T over the beam spot", "Largest allowed spread of T across the beam spot.", "5 %", "1 to 20 %", "—"),
  ("File T vs beam images", "Allowed difference between the file's T and the T from the images.", "1 %", "0.5 to 5 %", "—"),
  ("I₀ vs recent files", "Allowed change of the incident flux from the last files.", "3 %", "1 to 10 %", "—"),
  ("T between distances", "Allowed difference of T for one sample measured at several distances.", "2 %", "1 to 10 %", "—"),
  ("Self-absorption", "Longer path through the sample at large angles; corrected above this 2θ, flat or capillary.", "on, above 5°, flat", "0 to 30°", f"{P17} step SA; {P13}"),
  ("Polarisation", "Correction (1 + cos²2θ)/2 for an unpolarised source (p = 0), or a factor p (+1 horizontal, −1 vertical); off only for tests.", "p = 0", "−1 to +1", f"{P17} (polarisation); {FAI}"),
  ("Missing Φ or T", "Flag the file, or use typed values.", "flag", "Φ photons/s; T 0 to 1", f"{SA} §6.2.9"),
  ("Absolute-scale check", "Water (expected ≈ 0.0163 cm⁻¹ at 20 °C) or glassy carbon; warn above the limit.", "none", "limit 1 to 20 %", "Orthaber et al., J. Appl. Cryst. 33, 218 (2000); Allen et al., J. Appl. Cryst. 50, 462 (2017)"),
 ],
 "c6": [
  ("Radial", "Full-azimuth average I(q): the curve for the pipeline.", "always on", "—", f"{SA} §6.2.6 (radial mode)"),
  ("Sectors", "I(q) in wedges: centres and half width.", "off; 0, 90° ± 15°", "°", f"{SA} §6.2.6 (pie annotation)"),
  ("Azimuthal", "I(χ) in a q band.", "off; 0.5–0.8 nm⁻¹, 360 bins", "nm⁻¹; bins", f"{SA} §6.2.6 (azimuthal mode)"),
  ("Cake", "I(q, χ) map.", "off; 500 × 360", "bins", f"{FAI} (integrate2d)"),
  ("q-map", "Image on a q_x × q_y grid.", "off; 500 × 500", "bins", f"{SA} §6.1.15.1 (2D ASCII)"),
  ("Line cuts", "Horizontal and / or vertical strip through the beam.", "off; both, 5 px", "px", f"{SA} §6.2.6 (vertical / horizontal modes)"),
  ("GISAXS", "I(q_y) at the Yoneda band, I(q_z) at q_y = 0; sets the GISAXS q transformation.", "off", "nm⁻¹", f"{SA} §6.2.3, §6.2.6; {RG} §8.8"),
  ("Bins", "Number of q bins: automatic or fixed; linear or logarithmic spacing.", "1000, fixed, linear", "10 to 5000", f"{SA} §6.2.6, §7.4.1 (equally spaced bins); {REF} template (1000)"),
  ("Statistic per bin", "Mean · sigma-clipped mean (σ, iterations) · median (percentile).", "mean", "σ 2 to 5; 1 to 10 iterations", f"{FAI} (sigma_clip_ng, medfilt1d)"),
  ("Accuracy (pixel splitting)", "How a pixel is shared between neighbouring q bins.", "split pixels", "split · approximate · none", f"{FAI} (pixel splitting)"),
  ("Unit", "Radial unit of the .dat.", "q (nm⁻¹)", "nm⁻¹ · Å⁻¹ · 2θ · r", "platform default nm⁻¹"),
  ("q range, azimuthal range", "Limits of the integration, per configuration.", "unlimited", "nm⁻¹; °", f"{SA} §6.1.9 (clip axis 1D)"),
  ("Coarser 2D grid", "Sum or average n × n pixels for the 2D outputs (cake, q-map, stitched image) only; shown when one of them is ticked. The 1D curve always uses the full pixels.", "no", "2 × 2, 4 × 4, custom", f"{SA} §6.1.12.1 (binning 2D, sequential)"),
  ("Rebin the 1D", "Binning 1D (fewer points) or resampling 1D (new grid, display only).", "no", "points", f"{SA} §6.1.10, §6.1.11"),
 ],
 "c7": [
  ("Panorama", "Tiles …_Pano00 to …_Pano22 combined as one measurement.", "on", "—", f"{RG} §8.5; {SA} §6.1.12.2"),
  ("To 1D", "One I(q) from all tiles, each with its own position (no stitching for the 1D).", "on", "—", f"{FAI} (MultiGeometry)"),
  ("Wait for all tiles", "Reduce when all tiles are there, at most this long; then flagged.", "10 min", "1 to 120 min", "—"),
  ("Stitched 2D image", "Also an image: automatic or manual grid, sum or average; image + σ + coverage, q-map, cake.", "off", "grid bins", f"{SA} §6.1.12.2; {REF} template (100 × 100, sum)"),
  ("Seam check", "Overlapping tiles must agree within this many σ.", "3 σ", "1 to 10 σ", "—"),
  ("Gapless pairs", "Two shifted shots integrated together to fill the module gaps.", "on", "—", f"{RG} §8.5 (gapless mode)"),
  ("SAXS + WAXS module", "Merge a simultaneous WAXS-module image, with its calibration and centre fit.", "off", ".poni", f"{SA} §6.1.18"),
 ],
 "c8": [
  ("Output files", "Split at q · q ranges · one curve · per distance · per source · distance ranges · separate.", "split at q", "—", f"{SA} §6.1.18 (SAXS WAXS merge)"),
  ("Split at q", "q below → 1D/SAXS, above → 1D/WAXS.", "7 nm⁻¹", "nm⁻¹", "—"),
  ("q boundaries, distance ranges", "Edges of the output q ranges, or the distance ranges merged together.", "2, 7, 20 nm⁻¹", "nm⁻¹; mm", f"{SA} §6.1.18 (SDD ranges)"),
  ("Mo source", "Mo as its own file, or merged with Cu on q.", "own file", "—", f"{RG} §6.1 (dual source)"),
  ("When to merge", "Before background (here), or after (subtract each configuration first).", "before", "—", "—"),
  ("Merge weights, overlap check", "Weights ∝ I/σ² (the normalisation factor: equivalent to summing photons), or inverse variance 1/σ²; a scale mismatch above the limit is flagged, never rescaled.", "I/σ², 10 %", "1 to 50 %", f"{SA} §8.4 (merge I(q))"),
  ("Wait for configurations", "Merge when all configurations of a sample are there, at most this long.", "60 min", "1 to 600 min", "—"),
  ("Also keep", "Each configuration as its own .dat besides the merged ones.", "on", "—", "—"),
  ("Compare with SAXSanalysis", "Ours ÷ a SAXSanalysis export of the same measurement, in counts or normalised mode.", "on, counts, ± 2 %", "%", f"{REF} exports (*_1D_*merge_1D.dat)"),
  ("Also export", "PDH, ATSAS, NeXus, 2D ASCII, Born Again, with folders and name options.", "off", "—", f"{SA} §6.1.15"),
  ("Report", "Every step and value in processing order, the checks, the comparison.", "always", ".txt + PDF", "ISO 17867:2020 (method and settings reported)"),
 ],
}


def _inputs_html(rows):
    tr = "".join(f"<tr><td><b>{a}</b></td><td>{b}</td><td>{c}</td><td>{d}</td><td class='gref'>{e}</td></tr>" for a, b, c, d, e in rows)
    return ('<div class="gsec ginputs"><h4>Every input</h4><table class="sp-tbl gtbl"><tr><th>Input</th><th>What it means</th>'
            f'<th>Default</th><th>Range or units</th><th>Reference</th></tr>{tr}</table></div>')


INPUTS["c6"] = [r for r in INPUTS["c6"] if r[0] not in ("Bins", "Rebin the 1D")]
INPUTS["c6"][7:7] = [("Number of points", "Automatic (radial extent ÷ k) · fixed bin width · fixed number · log-spaced (direct).", "automatic, k = 2", "k 1 to 3; width 1 to 4 px; 200 to 2000 points", f"{SA} §6.2.6, §7.4.1; {P13}"),
                     ("Rebin the 1D", "Binning 1D (average n bins) · log rebinning (points per decade) · resampling (interpolation, display only).", "no", "n 2 to 10; 20 to 100 per decade", f"{SA} §6.1.10, §6.1.11"),
                     ("Copy for fitting", "A log-binned copy (_log.dat) next to the full-resolution file, made by weighted averaging.", "on, 250 points", "100 to 500 points", f"{P13} (binning)")]
for _k, _rows in INPUTS.items():
    GUIDE[_k] = GUIDE[_k] + _inputs_html(_rows)

GUIDE["c6"] = GUIDE["c6"] + (
 '<div class="gsec ginputs"><h4>Number of points, rebinning and resampling</h4>'
 '<p><b>Why there is an upper limit.</b> A 1D point is the average of every pixel in a thin ring. A ring narrower than one pixel adds nothing: neighbouring '
 'points share the same pixels, so they are not independent, and some bins hold almost no pixels and become noisy. The most independent points a tile can give '
 'is its radial extent in pixels, from the beam to the farthest corner (≈ 1130 px for the EIGER2 R 1M with the beam near the edge, as in the reference data).</p>'
 '<p><b>What is actually resolved.</b> The beam spot on the detector is ≈ 8 to 10 px wide (FWHM) in the reference files, so features narrower than that are '
 'smeared anyway. Two to three points per resolution element are enough, i.e. one point per 3 to 4 px. Hence the default: <b>k = 2 pixels per point</b>, between '
 'the pixel limit (k = 1) and the resolution (k ≈ 4). The SAXSanalysis export of FAU SAXS has 785 points from 0.11 to 5.0 nm⁻¹, a step of ≈ 0.006 nm⁻¹ ≈ 3 px: consistent.</p>'
 '<p><b>Counting statistics.</b> The error of a point is about 1/√(photons in its bin). At high q there are few photons per pixel, so fine bins there are mostly '
 'noise; wider bins at high q give better points.</p>'
 '<table class="sp-tbl gtbl" style="width:auto"><tr><th>Choice</th><th>Use it for</th><th>Rule</th></tr>'
 '<tr><td><b>Automatic (÷ k)</b></td><td>everything; the default</td><td>points = radial extent in px ÷ k, k = 1 to 3</td></tr>'
 '<tr><td><b>Fixed bin width</b></td><td>panoramas and comparing distances</td><td>1 px ≤ width ≤ ½ beam FWHM (≈ 1 to 4 px)</td></tr>'
 '<tr><td><b>Fixed number</b></td><td>matching an old SAXSanalysis result (1000)</td><td>check the width it gives is ≥ 1 px</td></tr>'
 '<tr><td><b>Log-spaced (direct)</b></td><td>a curve meant for fitting</td><td>200 to 300 points over the range; integrated from 2D, each pixel once</td></tr></table>'
 '<p><b>Rebinning the 1D</b> is common and fine when it averages: merging n neighbouring bins, weighted by their pixel counts (or 1/σ²), lowers σ by about √n and '
 'costs only resolution. Do it where the curve is smooth (high q, background), not across Bragg peaks or form-factor minima.</p>'
 '<p><b>Log rebinning for fitting.</b> With linear bins most points sit at high q, where the signal is weak and flat; a χ² fit then mostly fits the background. '
 'Equal spacing in log q gives each decade a similar weight. That is why the <b>copy for fitting</b> (250 log-spaced points) is written next to the full-resolution '
 'file: the full file stays the record, the copy is what the fit reads.</p>'
 '<p><b>Resampling is not rebinning.</b> Resampling interpolates onto a new grid: it can create more points than there are data, and the points are correlated, '
 'so their error bars overstate the information. Use it only to display or to put two curves on the same grid; never fit resampled data (SAXSanalysis 6.1.11).</p>'
 '<p><b>Best practice.</b> Integrate at full resolution once (the record), then make fewer points by averaging, or integrate a second time directly in log bins. '
 'Rebinning a 1D curve can only approximate direct integration, because it no longer knows exactly how many pixels each bin had; the platform keeps the pixel count '
 'per bin in the file so that weighted rebinning stays exact.</p>'
 '<p class="gref">References: SAXSanalysis D21IB012EN-H §6.2.6, §6.1.10 (binning 1D), §6.1.11 (resampling 1D), §7.4.1 (equally spaced bins); '
 'Pauw, J. Phys.: Condens. Matter 25, 383201 (2013) (binning and uncertainties); Ashiotis et al., J. Appl. Cryst. 48, 510 (2015) (pyFAI integration); docs/ERROR_PROPAGATION.md.</p></div>')
for _r in INPUTS["c6"]:
    pass
INPUTS_C6_EXTRA = [
 ("Number of points", "Automatic (radial extent ÷ k) · fixed bin width · fixed number · log-spaced (direct).", "automatic, k = 2", "k 1 to 3; width 1 to 4 px; 200 to 2000 points", "SAXSanalysis §6.2.6, §7.4.1; Pauw 2013"),
 ("Rebin the 1D", "Binning 1D (average n bins) · log rebinning (points per decade) · resampling (interpolation, display only).", "no", "n 2 to 10; 20 to 100 per decade", "SAXSanalysis §6.1.10, §6.1.11"),
 ("Copy for fitting", "A log-binned copy (_log.dat) next to the full-resolution file, made by weighted averaging.", "on, 250 points", "100 to 500 points", "Pauw 2013 (binning); fitting practice (equal weight per decade)"),
]


GUIDE["c6"] = GUIDE["c6"] + (
 '<div class="gsec ginputs"><h4>Coarser 2D grid (image rebinning)</h4>'
 '<p><b>What it is.</b> Neighbouring detector pixels are merged into bigger ones before a 2D output is made: with 2 × 2, every block of four pixels becomes one '
 '(1028 × 1062 → 514 × 531), holding their sum or average. In SAXSanalysis this is the Binning 2D tool in a sequential chain (§6.1.12.1); the detector can do the '
 'same in hardware (the reference files are 1 × 1, not binned).</p>'
 '<p><b>Where it helps.</b> Looking at a weak 2D pattern, 2D maps and fits (GISAXS, oriented samples, cake, q-map), and smaller files for long 2D series.</p>'
 '<p><b>Why not for the 1D curve.</b> Making I(q) already averages thousands of pixels per point, so 2D binning gives no extra noise reduction there. It only costs: '
 'resolution (bigger pixels blur the rings, most near the beam), mask precision (a big pixel half under the beamstop or a gap must be masked whole or lets bad signal in) '
 'and geometry (calibration and beam centre on a coarser grid). That is why this setting appears only when a 2D output is ticked and never touches the 1D.</p>'
 '<p><b>Not the panorama combiner.</b> The Binning 2D <i>combiner</i> of SAXSanalysis (in the reference templates) merges panorama tiles onto one grid; that is step 7.</p>'
 '<p class="gref">References: SAXSanalysis D21IB012EN-H §6.1.12.1 (sequential) and §6.1.12.2 (combiner); SAXSdrive Experiment.xml HardwareBinning.</p></div>')


import json as _jsonG


def main() -> None:
    page = (TPL / "index.html").read_text(encoding="utf-8")
    part = lambda n: (TPL / n).read_text(encoding="utf-8")
    tokens = (ROOT / "assets" / "icons" / "swaxs-tokens.css").read_text(encoding="utf-8")

    html = page.replace('<link rel="stylesheet" href="/static/swaxs-tokens.css">', f"<style>{tokens}</style>", 1)
    html = re.sub(r'\s*<link rel="icon" href="/app-icon">[^\n]*', "", html, count=1)
    for name in ("_theme_boot.html", "_icon_sprite.svg", "_app_mark.svg"):
        html = html.replace('{%% include "%s" %%}' % name, part(name))
    html = html.replace('{% include "_icon_helpers.html" %}', FAKE + part("_icon_helpers.html"), 1)
    assert "{%" not in html, "an include was left unresolved"

    # the left column: instrument, not Setup / Run
    i = html.index('<nav id="sidebar">'); j = html.index("</nav>", i) + len("</nav>")
    html = html[:i] + SIDEBAR + html[j:]
    # top tabs, then the SAXSpoint panels after the beamline ones
    html = html.replace('<div id="main">', '<div id="main">' + TOPTABS, 1)
    html = html.replace("</div><!-- /main -->", SP_SETUP + SP_RUN + "</div><!-- /main -->", 1)
    html = html.replace("</head>", CSS + "</head>", 1)
    sp = DATA_SP.read_text(encoding="utf-8") if DATA_SP.is_file() else "[]"
    html = html.replace("</body>", f"<script>window.__SP={sp};window.__GUIDE={_jsonG.dumps(GUIDE)};</script>" + JS + "</body>", 1)
    html = html.replace("<title>Reduction & Correction · SWAXS</title>",
                        "<title>Reduction · instruments (mockup v20)</title>", 1)
    ribbon = ('<div class="mk-ribbon">Mockup v20 · Reduction with an instrument choice · SSRL BL 1-5 is the real page; '
              'SAXSpoint 700 Setup in processing order, Run & monitor is the beamline tab itself; previews from your LaB6 files; nothing is saved</div>')
    html = html.replace('<body class="swaxs-shell">', '<body class="swaxs-shell">\n' + ribbon, 1)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(html) // 1024} kB)")


if __name__ == "__main__":
    main()
