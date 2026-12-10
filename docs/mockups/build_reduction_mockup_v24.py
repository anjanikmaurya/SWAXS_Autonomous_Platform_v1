"""
docs/mockups/build_reduction_mockup_v24.py: the Reduction app with an instrument
choice on the left, runnable without the app (November 2026, brainstorm).

* v24 (December 2026, brainstorm): SSRL BL 1-5 Setup redone as step cards like the SAXSpoint
  700 (Settings | Guide tabs), with the steps the beamline side lacks: frame checks (beam off,
  ramps), diode dark per second from the _dark scans, transmission against the Air scan,
  automatic detector-gap mask, q check on AgBeh / LaB6, WAXS per-pixel corrections, frame and
  position combining, background (Air or substrate) and absolute scale from glassy carbon,
  SAXS + WAXS merge. Numbers in the cards are read from Demo_Data (Membrane, May 2026).
  SAXSpoint 700 is v23 unchanged.

Layout (as in the reactor): the LEFT column chooses the instrument,
**SSRL BL 1-5** or **SAXSpoint 700**; the horizontal tabs are **Setup** and
**Run & monitor** for that instrument.

* SSRL BL 1-5 is the REAL page (reduction/templates/index.html), unchanged, with
  its backend stubbed out: nothing in the beamline path changes.
* v23 (final audit before integration): sample name from the measurement folder (the file's
  sample_name is the experiment name); waits counted from the last file, merged files rewritten
  as later configurations arrive; absolute units applied after background; transmission checks
  per source, Extreme WAXS excluded between distances; detector efficiency (Mo); absolute ΔΩ;
  beam centre from the direct-beam image; .poni per distance and source, no interpolation by
  default; Background must be set to Fixed 1.0 (it defaults to auto); footer = beamline keys only.
* v22: two v21 corrections undone: the Reference Guide is edition -B (the PDF file name says -A,
  every page says -B), and 5 or more frames is its own advice (§8.4 tip, p. 55); Mo absorber ×55.
* v21 (audit): Guide cut to what / do / watch out / check, every reference a link (DOIs,
  ISO, NIST, the vendor manuals by page); fixes: threshold keeps zero counts (0 <= I),
  beamstop radius from the file + margin, counting error from the file counts, mass units
  need composition only (no thickness, density cancels), I0 is counts in the file (open
  point), LaB6 has no ring at 478 mm, distance error 17 % not 20 %, Reference Guide -A.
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

    python docs/mockups/build_reduction_mockup_v23.py  ->  docs/mockups/reduction_mockup_v23.html
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / "reduction" / "templates"
OUT = Path(__file__).with_name("reduction_mockup_v24.html")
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
.cguide .ginputs{grid-column:1/-1}.gtbl td{font-size:13px;vertical-align:top}.cguide a,.sp-tbl a{color:var(--accent)}.gtbl td:first-child{white-space:nowrap}.cguide .gref{font-size:13px;color:var(--muted)}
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
.w2d{color:#7c3aed;border-color:#7c3aed}
.new-tag{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:10px;font-size:11px;font-weight:600;background:rgba(177,4,14,.10);color:var(--accent);letter-spacing:0;text-transform:none}.w1d{color:#0e7490;border-color:#0e7490}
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
      + row('Threshold', ir('<span class="hint">keep</span><input type="number" value="0" style="width:100px"><span class="hint">≤ I ≤</span><input type="number" value="1e100" style="width:120px">'),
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
        <tr><td>Correction order</td><td><a href="https://doi.org/10.1107/S1600576717015096" target="_blank" rel="noopener">B. R. Pauw et al., <i>J. Appl. Cryst.</i> 50, 1800 (2017)</a></td></tr>
        <tr><td>Corrections, errors</td><td><a href="https://doi.org/10.1088/0953-8984/25/38/383201" target="_blank" rel="noopener">B. R. Pauw, Everything SAXS, <i>J. Phys.: Condens. Matter</i> 25, 383201 (2013)</a>; <a href="../ERROR_PROPAGATION.md" target="_blank" rel="noopener">ERROR_PROPAGATION.md</a></td></tr>
        <tr><td>Integration</td><td><a href="https://doi.org/10.1107/S1600576715004306" target="_blank" rel="noopener">G. Ashiotis et al., pyFAI, <i>J. Appl. Cryst.</i> 48, 510 (2015)</a></td></tr>
        <tr><td>Absolute scale</td><td><a href="https://doi.org/10.1107/S0021889899015216" target="_blank" rel="noopener">D. Orthaber, A. Bergmann, O. Glatter, <i>J. Appl. Cryst.</i> 33, 218 (2000)</a> (water); <a href="https://doi.org/10.1107/S1600576717001972" target="_blank" rel="noopener">A. J. Allen et al., <i>J. Appl. Cryst.</i> 50, 462 (2017)</a> (glassy carbon, <a href="https://tsapps.nist.gov/srmext/certificates/3600.pdf" target="_blank" rel="noopener">SRM 3600</a>)</td></tr>
        <tr><td>q calibration</td><td>AgBeh: <a href="https://doi.org/10.1107/S0021889892009762" target="_blank" rel="noopener">T. C. Huang et al., <i>J. Appl. Cryst.</i> 26, 180 (1993)</a>; LaB6: NIST SRM 660 series</td></tr>
        <tr><td>Desmearing</td><td><a href="https://doi.org/10.1107/S0365110X67002440" target="_blank" rel="noopener">J. A. Lake, <i>Acta Cryst.</i> 23, 191 (1967)</a></td></tr>
        <tr><td>Standards</td><td><a href="https://www.iso.org/standard/69213.html" target="_blank" rel="noopener">ISO 17867:2020</a> (particle size by SAXS); ISO 20804:2022, ISO 23484:2023 (used by SAXSanalysis)</td></tr>
        <tr><td>Vendor</td><td><a href="../../manuals/SAXSpoint700/vendor_docs/D21IB012EN-H_InstrManual_SAXSanalysis.pdf" target="_blank" rel="noopener">SAXSanalysis D21IB012EN-H</a>; <a href="../../manuals/SAXSpoint700/vendor_docs/D21IB025EN-A_InstrManual_SAXSpoint%20700%20Reference%20Guide.pdf" target="_blank" rel="noopener">SAXSpoint 700 Reference Guide D21IB025EN-B</a>; SAXSdrive Command Interface r05</td></tr></table></div>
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
      + row('Calibration standards', ir(txt("*AgBeh*, *LaB6*, *Lab6*", ph="name patterns")), 'Files or folders matching these (e.g. frames/Lab6/) are not reduced as samples; they are listed in step 4 (geometry) to calibrate with.')
      + row('Sample name', ir(sel('s1name', [('folder', 'From the measurement folder (default)'), ('prot', 'From the protocol'), ('file', 'From the file (entry/sample/sample_name)')], 'folder', '320px'))
            + opt('s1name', 'folder', sub(h('frames/FAU_C1/FAU_C1_000_SAXS_CuSource/ → FAU_C1; the configuration part (_000_SAXS_CuSource) is dropped')))
            + opt('s1name', 'file', sub('<span class="st-rev">In the reference data every file says NizeolitesSWAXS (the experiment name): samples would be mixed.</span>')),
            'Index _0001 follows the protocol sequence, else the order of measurement; the SAXSdrive file suffix (_0008, _0011) is not used.')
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
            + opt('m_bs', 'on', sub(ir(h('radius') + num(1.8, '90px') + h('mm: half the stop in the file (3 mm Ni → 1.5) + 0.3 mm margin for the shadow edge')),
                                     ir(h('shape') + sel('m_bsshape', [('circle', 'circle'), ('pie', 'circle + arm')], 'pie', '200px')))))
      + row('Threshold', cb('m_thr', 'mask by value', True)
            + opt('m_thr', 'on', sub(ir(h('keep') + num(0, '100px') + h('≤ I ≤') + num('1e100', '120px') + '<button class="btn btn-ghost btn-sm">Reset</button>'), h('0 ≤ I keeps zero-count pixels (valid at high q); the −1 pixels are masked by the detector mask; template 0 to 1e100'))))
      + row('Direct beam in a panorama tile', ir(sel('m_db', [('mask', 'mask it'), ('drop', 'leave the tile out'), ('keep', 'keep (diagnostics only)')], 'mask'))
            + opt('m_db', 'mask', sub(ir(h('radius') + num(2.0, '80px') + h('mm around the beam in that tile')))), 'Some tiles see the direct beam beside the beamstop.'))

# 3 Frames --------------------------------------------------------------------
S3 = (row('Counting error', '<span class="fromfile">σ² = counts per pixel, from the counts in the file</span>', 'Computed first, before any normalisation, and carried through every step. The detector has already applied count rate and flat field.')
      + row('Combine frames', ir(sel('f_mode', [('mean', 'Average all'), ('median', 'Average + median over N'), ('sel', 'Selected frames'), ('none', 'Keep every frame')], 'mean'))
            + opt('f_mode', 'median', sub(ir(h('median over') + num(3, '70px') + h('frames'))))
            + opt('f_mode', 'sel', sub(ir(h('frames') + txt('1-8', '140px') + h('(1 = first; e.g. 1-5, 8)'))))
            + opt('f_mode', 'none', sub(h('one .dat per frame (time series); no averaging')))
            + '<div style="margin-top:6px">' + cb('f_sep', 'separate output per input file (SAXSanalysis frame averager option)', False) + '</div>')
      + row('Reject outlier frames', cb('f_out', 'test each frame', True)
            + opt('f_out', 'on', sub(ir(h('total counts more than') + num(5, '70px') + h('× MAD from the median (MAD scaled to σ)')), h('Catches bubbles, beam drops, a sample that changed. Needs 3 or more frames: with 2 it cannot tell which one is wrong.'))))
      + row('Error bar', ir(sel('f_err', [('max', 'Larger of counting error and frame spread'), ('poisson', 'Counting error (Poisson)'), ('spread', 'Frame spread'), ('azim', 'Spread within each ring (azimuthal)')], 'max'))
            + opt('f_err', 'spread|max', sub(h('frame spread needs 5 or more frames (Reference Guide §8.4: at least 5 frames for the error bar); with fewer, Poisson is used and the report says so')))))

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
          <tr><td>478 mm</td><td>WAXS · Cu</td><td><input placeholder="AgBeh needed"></td><td class="st-rev">missing (LaB₆ has no ring here)</td></tr>
          <tr><td>59 mm</td><td>Extreme WAXS · Cu</td><td><input value="SP700_SDD59mm_Cu.poni"></td><td class="st-done">✓</td></tr>
          <tr><td>59 mm</td><td>Extreme WAXS · Mo</td><td><input placeholder="LaB₆ with Mo"></td><td class="st-rev">missing</td></tr></table>
          <div class="hint" style="margin-top:4px">One calibration per distance <b>and source</b>: Cu and Mo differ in wavelength and beam centre (509.2, 56.1 vs 509.6, 54.6 px).</div>'''
FIT = sub(ir(h('standard') + sel('g_std', [('agbeh', 'Silver behenate (AgBeh)'), ('lab6', 'LaB₆ (via pyFAI; not in the SAXSanalysis list)'), ('al2o3', 'Corundum (Al₂O₃)'), ('si', 'Silicon (Si)')], 'agbeh', '210px')
             + h('file') + sel('g_stdf', [('a', 'AgBeh_SDD1645mm.h5z (found)'), ('b', 'AgBeh_SDD525mm.h5z (found)'), ('c', 'AgBeh_SDD98mm.h5z (found)'), ('d', 'LaB6 SDD478mm (found; no ring: q ≤ 7 nm⁻¹ here, first ring 15.1)'), ('e', 'LaB6 SDD59mm (found)')], 'a', '240px')),
          ir(h('reflections') + '<span class="fromfile">001 · 002 · 003 · … (tick which to use)</span>'),
          ir(h('fit') + cb('g_fd', 'distance') + cb('g_fm', 'detector tilt', False)),
          ir(h('points per ring') + num(20, '70px') + h('× q · part of the ring used') + num(360, '70px') + h('°')),
          ir('<button class="btn btn-ghost btn-sm">Update overlay</button><button class="btn btn-ghost btn-sm">Fit</button><button class="btn btn-ghost btn-sm">Apply</button><button class="btn btn-ghost btn-sm">Show calibration</button>'),
          h('Fit at the distance used for samples, or at two distances and interpolate. Also in the Calibration app.'))
S5 = (row('Geometry from', ir(sel('g_src', [('poni', 'Calibration per distance (.poni)'), ('xml', 'SAXSanalysis calibration (.xml)'), ('fit', 'Fit now (beamline parameter fit)'),
                                            ('off', 'File geometry + offset'), ('raw', 'File geometry as stored')], 'poni'))
          + opt('g_src', 'poni', sub(PONI_TBL, '<div style="margin-top:6px">' + cb('g_int', 'interpolate between calibrated distances (SAXSanalysis 6.2.7; a fallback, off by default)', False) + '</div>',
                                     ir(h('distance without a calibration') + sel('g_nocal', [('refuse', 'refuse (calibrate first)'), ('off', 'file geometry + offset')], 'refuse', '240px'))))
          + opt('g_src', 'xml', sub(ir(txt('LaB6_4x5_Stage_Calibration_WAXS.xml, …_Extreme_WAXS.xml') + '<button class="btn btn-ghost btn-sm">Browse…</button>'),
                                    h('Beamline Parameter Fit Applier files: 478.34 → 490.10 mm, 58.84 → 70.65 mm in the reference data.')))
          + opt('g_src', 'fit', FIT)
          + opt('g_src', 'off', sub(ir(h('add') + num(11.8, '90px') + h('mm to the stored distance (seen at 59 and 478 mm)'))))
          + opt('g_src', 'raw', sub('<span class="st-rev">The stored distance was 11.8 mm short in the reference data: q is off by about 17 % at 59 mm and 2.4 % at 478 mm. For tests only.</span>')),
          'The stored distance is only a starting value.')
      + row('Beam centre', ir(sel('g_bc', [('file', 'From the file (detector position)'), ('mom', 'Refine by moments'), ('click', 'Set by click'), ('man', 'Manual (x, y)')], 'mom'))
            + opt('g_bc', 'file', sub(h('x = −x_translation / pixel, y = −height / pixel')))
            + opt('g_bc', 'mom', sub(ir(h('centre of mass of the direct-beam image, box ±') + num(3, '70px') + h('mm')), cb('g_rec', 'recalculate for every measurement', True),
                                    h('The beam image is taken at the centre position; the centre of every panorama tile follows from its detector translation. The beam is 4 mm from the detector edge, so the template box of ±9 mm would be cut off.')))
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
          + opt('pill:spnorm', 'rel', sub('<code class="eq-formula">I = counts / (t · I₀ · T · ΔΩ)</code>', h(' sample and Blank on one scale (SAXSanalysis 8.1.1). ΔΩ is absolute: pixel area · cos³2θ / L², so distances agree. I₀ in the file is counts of the attenuated beam measurement (×57), used as a relative flux; its absolute meaning is checked against a SAXSanalysis absolute export.')))
          + opt('pill:spnorm', 'vol|mass', sub('<span class="st-rev">Applied after the Blank is subtracted (Background app), as SAXSanalysis 7.3.4 and Pauw 2017: the reduced files stay relative and carry d or the composition to the Background app.</span>'))
          + opt('pill:spnorm', 'vol', sub('<code class="eq-formula">I = (I_sample − I_Blank) / d</code>', ir(h('thickness d') + sel('n_dsrc', [('all', 'one value for all'), ('pat', 'by sample name'), ('prot', 'from the protocol / recipe')], 'all', '230px')),
              opt('n_dsrc', 'all', ir(num('', '100px', 'mm'))),
              opt('n_dsrc', 'pat', '<table class="sp-tbl"><tr><th>Sample name contains</th><th>Thickness (mm)</th></tr><tr><td><input value="FAU"></td><td><input placeholder="mm"></td></tr><tr><td><input value="MFI"></td><td><input placeholder="mm"></td></tr><tr><td><input placeholder="add a pattern"></td><td><input placeholder="mm"></td></tr></table>'),
              opt('n_dsrc', 'prot', h('the protocol sample thickness (0 in the reference data) or the recipe in autonomous runs')), h('without d a file stays relative and the report says so (SAXSanalysis 8.1.2, volume)')))
          + opt('pill:spnorm', 'mass', sub('<code class="eq-formula">I = (I_sample − I_Blank) / (ρ · t_eff),  ρ · t_eff = −ln(T / T_Blank) / (µ/ρ)</code>', ir(h('composition') + sel('n_msrc', [('all', 'one for all'), ('pat', 'by sample name')], 'all', '180px')),
              opt('n_msrc', 'all', ir(txt(ph="e.g. SiO2", w="120px"))),
              opt('n_msrc', 'pat', '<table class="sp-tbl"><tr><th>Sample name contains</th><th>Composition</th></tr><tr><td><input value="FAU"></td><td><input placeholder="e.g. Na2Al2Si4O12"></td></tr><tr><td><input placeholder="add a pattern"></td><td><input></td></tr></table>'),
              h('µ/ρ from xraydb at the energy of each file. No thickness and no density: t_eff comes from T of the sample alone (T ÷ T of the Blank holder), and ρ cancels (SAXSanalysis 8.1.2, mass). Refused when T / T_Blank ≥ 0.99: −ln of a number near 1 is too uncertain.'))))
      + row('Transmission check', cb('n_tc', 'check the beam images of every file', True)
            + opt('n_tc', 'on', sub(ir(h('T over the beam spot varies by more than') + num(5, '60px') + h('%')), ir(h('file T vs the two beam images') + num(1, '60px') + h('%')),
                                    ir(h('I₀ vs recent files of the same source') + num(5, '60px') + h('%')), ir(h('T between SAXS and WAXS of one sample') + num(2, '60px') + h('%')),
                                    h('Extreme WAXS is not compared: its T differs in the reference data (FAU 0.46 vs 0.37) and I₀ is 2.4 % lower there. A T above 1 (the Blank at 59 mm: 1.026) is always flagged.'),
                                    ir(h('on failure') + sel('n_tcf', [('review', 'Needs review'), ('stop', 'do not write the file')], 'review', '200px')))))
      + row('Detector efficiency', cb('n_de', 'correct for the sensor absorption (Si 450 µm)', True)
            + opt('n_de', 'on', sub(h('absorbed fraction 1 − exp(−µ·d/cos 2θ): Cu ≈ 1.00 at all angles; Mo 0.50 at 0°, 0.75 at 60°, 0.87 at 70°. Needed for Mo, and before Mo is merged with Cu.'))))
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


_schem0 = schematic


def schematic(kind):
    out = _schem0(kind)
    for a in ("gD", "aR"):
        out = out.replace(f'id="{a}"', f'id="{a}_{kind}"').replace(f"url(#{a})", f"url(#{a}_{kind})")
    return out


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
                  h('written as extra/&lt;name&gt;_log.dat, so no app mistakes it for a sample; the full-resolution .dat stays the pipeline file'))))
      + row('Error bars', '<span class="fnote" style="padding-top:8px;display:block">Set in step 3.</span>'))

# 8 Detector positions ----------------------------------------------------------
S8 = (row('Panorama', cb('p_on', 'combine the tiles of a measurement (…_Pano00 to …_Pano22)', True)
          + opt('p_on', 'on', sub(ir(h('to 1D') + sel('p_1d', [('mg', 'one I(q) from all tiles, each with its own position')], 'mg', '380px')),
                                  ir(h('wait for all tiles: up to') + num(30, '70px') + h('min after the last tile arrived; then reduce what is there and flag it')), h('A 9-tile panorama took 18 to 22 min in the reference data.'),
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
      + row('Later configurations', ir(sel('o_late', [('rewrite', 'Rewrite the merged file when another configuration arrives (default)'), ('wait', 'Wait for the configurations the protocol lists')], 'rewrite', '420px'))
            + opt('o_late', 'rewrite', sub(h('the old file is kept as …_v1, the new one replaces it, and Average, Background and Quality are told to redo that sample')))
            + opt('o_late', 'wait', sub(h('needs the protocol; without one, falls back to rewrite'))),
            'Configurations may come hours apart: in the reference data all samples were measured at SAXS and WAXS on 29 Oct, Extreme WAXS Cu and Mo the next day (27 h in all).')
      + row('Mo source', ir(sel('o_mo', [('own', 'Its own file (&lt;sample&gt;_Mo_0001_WAXS.dat)'), ('merge', 'Merged with Cu on q')], 'own')))
      + row('When to merge', ir(sel('o_when', [('before', 'Here, before background'), ('after', 'After background (subtract per configuration first)')], 'before'))
            + opt('o_when', 'after', sub('<span class="st-rev">The Background app subtracts each configuration; merging there is not built yet (to add before this option is offered).</span>')))
      + row('Merge weights', ir(sel('o_w', [('F', '∝ normalisation factor (= I/σ² for counting errors), as SAXSanalysis 8.4'), ('iv', 'inverse variance 1/σ²')], 'F', '300px') + h('overlap check') + num(10, '60px') + h('% → Needs review, never rescaled silently')))
      + row('Also keep', cb('o_keep', 'each configuration as its own .dat', True) + opt('o_when', 'after', sub(h('needed for "after background", so it stays on'))))
      + row('Also export', '<div class="sp-chk">' + cb('e_pdh', 'PDH', False) + cb('e_atsas', 'ATSAS', False) + cb('e_nx', 'NeXus (.h5)', False) + cb('e_2d', '2D ASCII', False) + cb('e_ba', 'Born Again', False) + '</div>'
            + opt('e_pdh', 'on', sub(ir(h('PDH folder') + txt(ph="blank = exports/pdh") + cb('e_pdhl', 'line profile for line focus', False))))
            + opt('e_atsas', 'on', sub(ir(h('ATSAS folder') + txt(ph="blank = exports/atsas") + cb('e_atl', 'beam profile file and AH / LH for line focus', False))))
            + opt('e_nx', 'on', sub(ir(h('NeXus folder') + txt(ph="blank = exports/nexus") + h('(zipped .h5z, as SAXSanalysis)'))))
            + opt('e_2d', 'on', sub(ir(h('4 columns: qx, qy, I, variance (or x, y in mm), as SAXSanalysis'))))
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
      + row('Metadata footer', '<span class="fromfile">i0 = flux entering · bstop = flux exiting · exposure · sdd · wavelength_nm · source (Cu 1, Mo 2)</span>',
            'Raw beamline values only, as numbers (the parser keeps numbers only), like the 1-5 footer. T, ΔΩ, normalisation, thickness and the calibration used go to the manifest.')
      + row('Background', '<span class="fnote" style="padding-top:8px;display:block">Next, in the Background app on 1D: one Blank for all samples or one per sample, at fixed scale 1.0: <b>choose Fixed scale = 1.0 in the Background app</b> (it defaults to auto, which would rescale these already-normalised data). Mo is paired with the Mo Blank. Dispersions above about 1 vol %: solvent scaled by its volume share.</span>')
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
        <tr><td class="st-rev">✗</td><td>Calibration per distance and source</td><td class="muted">59 mm Cu ✓ · <b>1598 mm, 478 mm, 59 mm Mo missing</b> → step 4 (measure AgBeh; LaB₆ with Mo)</td></tr>
        <tr><td class="st-done">✓</td><td>Sample names</td><td class="muted">from the measurement folder (FAU_C1, Blank, …)</td></tr>
        <tr><td class="st-done">✓</td><td>Normalisation</td><td class="muted">relative (I₀ · T · t): no thickness needed</td></tr>
        <tr><td class="st-done">✓</td><td>Output</td><td class="muted">split at q = 7 nm⁻¹ → 1D/SAXS and 1D/WAXS</td></tr>
        <tr><td class="st-run">!</td><td>Background app</td><td class="muted">set Fixed scale = 1.0 there before the run</td></tr></table>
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
function show(){var id=TAB==='run'?'tab-run':(INST==='bl'?'tab-bl-setup':'tab-sp-setup'); document.querySelectorAll('.tab-panel').forEach(function(p){p.classList.toggle('active',p.id===id);});
  var n=document.getElementById('instNote'); if(n) n.textContent=(INST==='bl'?'SSRL BL 1-5':'SAXSpoint 700')+(TAB==='run'?' · the same Run & monitor for both':'');}
window.switchTab=function(n){pickTab(n);};
setTimeout(show,0);   /* v24: open on the BL 1-5 step cards */
/* v24: BL 1-5 processing order strip */
(function(){var S=['Files, roles','Frame checks','Diode dark','T vs Air','Masks','Geometry, q check','Per-pixel','Integrate, combine','Background, K','Merge, output'], c=document.getElementById('blChain'); if(!c) return;
  S.forEach(function(s,i){var e=document.createElement('span'); e.className='chip'; e.innerHTML='<span class="n">'+(i+1)+'</span>'+s;
    e.onclick=function(){var k=document.getElementById('b'+(i+1)); k.classList.remove('closed'); k.scrollIntoView({behavior:'smooth',block:'start'});}; c.appendChild(e);});})();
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
    spLog('✓ FAU_C1 merged at q = 7 nm⁻¹ → 1D/SAXS/Reduction/FAU_C1_0001_SAXS.dat, 1D/WAXS/Reduction/FAU_C1_0001_WAXS.dat, FAU_C1_Mo_0001_WAXS.dat (simulated)','lg-ok'); return;}
  spRow(spI,'<span class="st-run">reducing</span>'); spLog('▶ '+RUN[spI][0]+': 9 tiles · mask · frames · flags · geometry '+RUN[spI][2]+' · I₀ · T check · integrate · panorama'); var i=spI; setTimeout(function(){spRow(i,'<span class="st-done">✓</span>');},500); spI++;}
function spRun(){if(spT) return; spI=0; var bd=document.getElementById('spBadge'); bd.textContent='Running…'; bd.className='badge b-orange'; spT=setInterval(spStep,900); spStep();}
function spMonitor(){if(document.getElementById('spMon').checked){spLog('Watching the data directory every 10 s'); spRun();} else spLog('Watching stopped');}
</script>
"""



# ── v21: a short Guide per step, every reference a link ──────────────────────
_MAN = "../../manuals/SAXSpoint700/vendor_docs/"
_SA_PDF = _MAN + "D21IB012EN-H_InstrManual_SAXSanalysis.pdf"
_RG_PDF = _MAN + "D21IB025EN-A_InstrManual_SAXSpoint%20700%20Reference%20Guide.pdf"
_URL = {
 "P17": ("Pauw et al. 2017", "https://doi.org/10.1107/S1600576717015096"),
 "P13": ("Pauw 2013", "https://doi.org/10.1088/0953-8984/25/38/383201"),
 "FAI": ("pyFAI (Ashiotis 2015)", "https://doi.org/10.1107/S1600576715004306"),
 "FAID": ("pyFAI docs", "https://pyfai.readthedocs.io"),
 "HUANG": ("Huang 1993 (AgBeh)", "https://doi.org/10.1107/S0021889892009762"),
 "ORT": ("Orthaber 2000 (water)", "https://doi.org/10.1107/S0021889899015216"),
 "ALLEN": ("Allen 2017 (glassy carbon)", "https://doi.org/10.1107/S1600576717001972"),
 "SRM3600": ("NIST SRM 3600", "https://tsapps.nist.gov/srmext/certificates/3600.pdf"),
 "ISO": ("ISO 17867:2020", "https://www.iso.org/standard/69213.html"),
 "LAKE": ("Lake 1967 (desmearing)", "https://doi.org/10.1107/S0365110X67002440"),
 "ERR": ("ERROR_PROPAGATION.md", "../ERROR_PROPAGATION.md"),
}
# SAXSanalysis section -> page in D21IB012EN-H; Reference Guide section -> page in D21IB025EN-A
_SA_PG = {"2.1": 7, "6.1.9": 21, "6.1.10": 21, "6.1.11": 21, "6.1.12.1": 21, "6.1.12.2": 22, "6.1.15": 23,
          "6.1.18": 26, "6.2.1": 27, "6.2.2": 27, "6.2.3": 27, "6.2.4": 27, "6.2.5": 27, "6.2.6": 28,
          "6.2.7": 29, "6.2.8": 30, "6.2.9": 30, "7.3.4": 32, "7.4.1": 32, "8.1": 33, "8.1.1": 33, "8.1.2": 34, "8.4": 37}
_RG_PG = {"6.1": 19, "7.4.2": 53, "8.4": 55, "8.5": 56, "8.8": 57, "8.11": 61}


def L(key):
    t, u = _URL[key]
    return f'<a href="{u}" target="_blank" rel="noopener">{t}</a>'


def SA(*secs):
    return "SAXSanalysis " + ", ".join(f'<a href="{_SA_PDF}#page={_SA_PG[x]}" target="_blank">§{x}</a>' for x in secs)


def RG(*secs):
    return "Reference Guide " + ", ".join(f'<a href="{_RG_PDF}#page={_RG_PG[x]}" target="_blank">§{x}</a>' for x in secs)


def _g(what, do, watch, check, refs):
    li = lambda xs: "<ul>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>"
    return (f'<div class="gsec"><h4>What it does</h4><p>{what}</p></div>'
            f'<div class="gsec"><h4>Do</h4>{li(do)}</div>'
            f'<div class="gsec"><h4>Watch out</h4>{li(watch)}</div>'
            f'<div class="gsec"><h4>Check</h4><p>{check}</p></div>'
            f'<div class="gsec gref"><h4>References</h4><p>{" · ".join(refs)}</p></div>')


GUIDE = {
 "c1": _g("Where SAXSdrive writes and where the 1D files go. Set once before the measurement; Watch for new files then reduces each file as it arrives.",
   ["Data directory: the SAXSdrive experiment folder (or the project's 2D/SAXS when the reactor copies files).",
    "Leave Output and PONI blank to use the hub project folders.",
    "Open <b>What is read from a file</b>: distance, wavelength, exposure, I₀, T look right."],
   ["Never point at a SAXSanalysis <i>Processed</i> folder: already averaged (skipped by the exclude pattern).",
    "Sample names come from the measurement folder: the file's own sample_name is the experiment name in the reference data.",
    "Slow network drive: raise File complete from 5 s to 15 s.",
    "A file whose detector flags say a correction was not applied is flagged."],
   "Ready to watch shows ✓ for the data directory; the live log lists each new file.",
   [SA("2.1"), RG("8.4", "8.5")]),
 "c2": _g("Masks pixels without valid signal: module gaps, bad pixels, the beamstop and its arm, any shadow.",
   ["Keep <b>Create automatically</b>; provide or draw a mask only for a holder or window shadow, one per distance.",
    "Beamstop radius = half the stop in the file + about 0.3 mm (3 mm stop → 1.8 mm).",
    "Threshold 0 ≤ I: zero counts are real data at high q; lower the upper limit only for hot spots."],
   ["Too small a beamstop mask: a spike at the lowest q. Too large: lost q_min.",
    "A drawn mask fits one distance only.",
    "Panorama tiles that see the direct beam must be masked."],
   "Test on one file: grey covers the stop, arm and gaps; no spike at the lowest q.",
   [SA("6.2.5"), L("P17") + " (mask first)"]),
 "c3": _g("Combines the frames of one measurement and gives every point an error bar.",
   ["Keep <b>Average all</b> and <b>Reject outlier frames</b> (5 × MAD on total counts; needs 3 or more frames).",
    "Spikes in single frames: Average + median. Sample changed: Selected frames. Time series: Keep every frame."],
   ["σ comes from the counts in the file, which the detector already corrected for count rate; at very high rates σ is slightly low.",
    "Frame spread needs 5 or more frames (Reference Guide §8.4 advises at least 5); with 2, as in the reference data, the counting error is used.",
    "Do not reject frames of a sample that changes on purpose."],
   "The report lists frames kept and rejected per file.",
   [SA("6.2.2"), RG("8.4"), L("P13"), L("P17"), L("ERR")]),
 "c4": _g("Turns pixels into q. A wrong distance shifts every size you report.",
   ["Calibrate every distance: <b>AgBeh</b> (first ring 1.076 nm⁻¹) at long distances, <b>LaB₆</b> (15.1 nm⁻¹) only where q reaches it.",
    "Give each distance <b>and source</b> its .poni (Fit now or the Calibration app). A SAXSanalysis .xml stores the detector at x = 0, height = 0: take only its distance.",
    "Keep the beam centre from the direct-beam image (moments, ±3 mm) and the q check on (0.5 %)."],
   ["The stored distance is a start only: 11.8 mm short in the reference data, 17 to 20 % in q at 59 mm.",
    "LaB₆ has no ring at 478 or 1598 mm (q ≤ 7 nm⁻¹ there): use AgBeh.",
    "1598 mm, 478 mm and Mo at 59 mm have no calibration yet; measure AgBeh (LaB₆ with Mo)."],
   "Test on one file: the standard's rings sit on the overlay; q check within the limit.",
   [SA("6.2.3", "6.2.4", "6.2.7", "6.2.8"), L("HUANG"), L("FAI")]),
 "c5": _g("Puts every file on one scale, I = counts / (t · I₀ · T · ΔΩ), so sample and Blank subtract directly.",
   ["Keep <b>relative</b>; SAXSanalysis also stops at partial absolute units in reduction (§7.3.4). Absolute units are applied after the Blank is subtracted.",
    "cm⁻¹: give the thickness. cm²/g: give the composition only (needs T of the Blank holder).",
    "Keep the detector-efficiency correction on: it matters for Mo (up to 74 % across the angles).",
    "Keep the transmission check on."],
   ["T is compared per source, and Extreme WAXS is not compared with SAXS/WAXS. A flagged T means a partly blocked beam or an uneven sample (seen in LaB₆ 59 mm): Needs review.",
    "Best T ≈ 1/e ≈ 0.37; T near 1 makes the Blank subtraction sensitive; T below 0.1 is too thick.",
    "I₀ and T are measured for every file with the beam attenuated (×57 Cu, ×55 Mo): fine as a relative flux; the absolute factor is still open. T above 1 (the Blank at 59 mm, 1.026) is flagged.",
    "Polarisation (p = 0) and self-absorption matter only at large angles (Extreme WAXS)."],
   "Test on one file: T table ✓, beam images round and even. Now and then measure water (0.0163 cm⁻¹ at 20 °C).",
   [SA("8.1", "8.1.2", "6.2.9", "7.3.4"), L("P17"), L("ORT"), L("ALLEN"), L("SRM3600")]),
 "c6": _g("Turns the image into curves. Radial I(q) feeds the pipeline; other types go to extra/.",
   ["Keep <b>Radial</b>. Oriented samples: Sectors or Azimuthal. Whole pattern: Cake. Grazing incidence: Line cuts or GISAXS.",
    "Keep the automatic number of points (radial pixels ÷ 2) and the log copy for fitting."],
   ["More points than radial pixels add only noise; resampled points are for display, never for fitting.",
    "Do not sigma-clip spotty Bragg rings: it removes real intensity.",
    "Only Radial goes to Average, Background and Quality."],
   "Test on one file: a smooth 1D; extra views in extra/.",
   [SA("6.2.6", "7.4.1", "6.1.9"), L("FAI"), L("FAID")]),
 "c7": _g("Combines images from several detector positions (panorama, gapless) into one measurement.",
   ["Keep <b>Panorama</b> (…_Pano00 to …_Pano22 = one measurement) and <b>one I(q) from all tiles</b>: each tile keeps its own geometry.",
    "Tick the stitched 2D image only to look at the pattern or draw masks."],
   ["Tiles that see the direct beam must be masked (step 2).",
    "Overlaps must agree within 3 σ; a mismatch is flagged.",
    "A panorama takes about 20 min: the wait counts from the last tile.",
    "Without gapless, module gaps are filled only where tiles overlap."],
   "The log gives the tiles used per measurement.",
   [SA("6.1.12.2"), RG("8.5"), L("FAI") + " (MultiGeometry)"]),
 "c8": _g("Merges distances and sources per sample, splits the q range, and writes the files the platform reads.",
   ["Keep <b>split at q = 7 nm⁻¹</b>: below → 1D/SAXS, above → 1D/WAXS, named &lt;sample&gt;_0001_SAXS.dat as on the beamline.",
    "Keep Mo as its own file and <b>Also keep each configuration</b> on.",
    "Blank very different between distances: merge after background."],
   ["Weights ∝ I/σ² (SAXSanalysis 8.4); an overlap mismatch over 10 % is flagged, never rescaled.",
    "Rescaling to make overlaps meet hides a thickness, T or calibration error.",
    "In the Background app choose Fixed scale = 1.0: its default (auto) would rescale these data.",
    "Later configurations (hours later) rewrite the merged file; downstream apps redo that sample."],
   "The report lists overlap ratios; files appear in 1D/SAXS and 1D/WAXS.",
   [SA("6.1.18", "8.4", "6.1.15"), L("ISO")]),
}

# Every input: (input, meaning, default, range, reference html)
INPUTS = {
 "c1": [
  ("Data directory (2D)", "SAXSdrive folder, searched in subfolders.", "project 2D/SAXS", "path", RG("8.4")),
  ("Output, PONI directory", "1D files; calibrations and masks.", "project 1D/, poni/", "path", "platform layout"),
  ("Files", "Include and exclude patterns.", "*_frames*.h5z", "globs", SA("2.1")),
  ("Calibration standards", "Not reduced as samples; offered to step 4.", "*AgBeh*, *LaB6*", "globs", "platform"),
  ("File complete", "Read once the size is unchanged this long.", "5 s", "1 to 120 s", "platform"),
  ("Sample name", "Measurement folder · protocol · file field.", "folder", "—", "reference data layout"),
  ("Experiment protocol", "Sample names, sequence, T per measurement.", "use when present", "use · file · ignore", RG("8.4")),
  ("Detector and corrections", "Detector, pixel, wavelength, applied corrections.", "from the file", "—", "NeXus entry/instrument/detector"),
 ],
 "c2": [
  ("Mask", "Automatic, files per distance, or drawn.", "automatic", "—", SA("6.2.5")),
  ("Mask filename", "Added to the file's detector mask.", "blank", ".edf · .npy", "as on the 1-5 side"),
  ("Shapes", "Rectangle, pie, arc; polygon is a platform extra.", "rectangle", "—", SA("6.2.5")),
  ("Detector mask", "Gaps, dead and hot pixels, −1 pixels.", "on", "—", "NeXus pixel_mask; " + L("P17")),
  ("Beamstop radius, shape", "Disc (+ arm) masked round the beam.", "1.8 mm, + arm", "0.5 to 5 mm", RG("7.4.2")),
  ("Threshold", "Keep min ≤ I ≤ max.", "0 to 1e100", "counts", SA("6.2.5")),
  ("Direct beam in a tile", "Mask, leave out, or keep.", "mask, 2 mm", "0.5 to 10 mm", RG("8.5")),
 ],
 "c3": [
  ("Counting error", "σ² = counts, before any normalisation.", "always", "—", L("P13") + ", " + L("P17")),
  ("Combine frames", "Average · + median over N · selected · every frame.", "average all", "N 3 or more", SA("6.2.2")),
  ("Reject outlier frames", "Total counts off the median by N × MAD (scaled to σ); 3 or more frames.", "on, 5", "3 to 10", "robust statistics"),
  ("Error bar", "Larger of counting and frame spread, or either alone.", "larger", "≥ 5 frames for spread", L("P13") + ", " + L("ERR")),
 ],
 "c4": [
  ("Geometry from", ".poni per distance · SAXSanalysis .xml · fit now · file + offset · file.", ".poni per distance", "—", SA("6.2.7", "6.2.8")),
  ("Standard", "AgBeh, Al₂O₃, Si; LaB₆ via pyFAI.", "AgBeh", "—", SA("6.2.7") + ", " + L("HUANG")),
  ("Fit, points per ring", "Distance (and tilt); n = q · n₀ points per ring.", "distance, n₀ 20, 360°", "n₀ 5 to 100", SA("6.2.7")),
  ("Interpolate distances", "Linear in the stored distance; a fallback.", "off", "—", SA("6.2.7")),
  ("Offset", "Added to the stored distance (file + offset only).", "11.8 mm", "mm", "reference SAXSanalysis calibrations"),
  ("Beam centre", "File · moments on the direct-beam image · click · manual.", "moments, ± 3 mm", "1 to 20 mm", SA("6.2.4")),
  ("Tilt, align image", "Tilt from the file; rotation only for a line beam.", "0.65 mrad; off", "mrad; °", SA("6.2.1")),
  ("q transformation", "Standard, or GISAXS with αᵢ.", "standard", "αᵢ °", SA("6.2.3")),
  ("q check", "Ring positions vs the geometry used.", "on, 0.5 %", "0.1 to 2 %", L("P13")),
 ],
 "c5": [
  ("Normalise by", "None · relative · absolute volume · absolute mass.", "relative", "—", SA("8.1")),
  ("÷ t, I₀, T, ΔΩ", "Exposure, flux, transmission, solid angle.", "all on", "—", SA("8.1.1") + ", " + L("P17")),
  ("Thickness d (volume)", "One value, by name, or protocol / recipe; applied after background.", "none", "mm", SA("7.3.4", "8.1.2")),
  ("Detector efficiency", "Sensor absorption, Si 450 µm; matters for Mo.", "on", "—", L("P17")),
  ("Composition (mass)", "Gives µ/ρ; t_eff from T; ρ cancels.", "none", "formula", SA("8.1.2")),
  ("Transmission check", "Spot spread 5 %, file vs images 1 %, I₀ drift 5 % per source, SAXS vs WAXS 2 %; T > 1 flagged.", "on", "1 to 20 %", "platform check"),
  ("Self-absorption", "Above 2θ, flat or capillary.", "on, 5°, flat", "0 to 30°", L("P17")),
  ("Polarisation", "(1 + cos²2θ)/2 for p = 0, or a factor p.", "p = 0", "−1 to +1", L("P17") + ", " + L("FAID")),
  ("Missing Φ or T", "Flag, or typed values.", "flag", "—", SA("6.2.9")),
  ("Absolute-scale check", "Water 0.0163 cm⁻¹ at 20 °C, or glassy carbon.", "none", "1 to 20 %", L("ORT") + ", " + L("SRM3600")),
 ],
 "c6": [
  ("Types", "Radial (always) · sectors · azimuthal · cake · q-map · line cuts · GISAXS.", "radial", "—", SA("6.2.6")),
  ("Number of points", "Automatic (radial px ÷ k) · width · number · log.", "auto, k = 2", "k 1 to 3", SA("6.2.6", "7.4.1")),
  ("Statistic per bin", "Mean · sigma-clipped mean · median.", "mean", "σ 2 to 5", L("FAID")),
  ("Pixel splitting", "How a pixel is shared between bins.", "split", "—", L("FAI")),
  ("Unit, ranges", "q in nm⁻¹; q and azimuth limits.", "nm⁻¹, unlimited", "—", SA("6.1.9")),
  ("Coarser 2D grid", "n × n pixels, 2D outputs only.", "no", "2, 4, custom", SA("6.1.12.1")),
  ("Rebin the 1D", "Average n bins · per decade · resample (display only).", "no", "n 2 to 10", SA("6.1.10", "6.1.11")),
  ("Copy for fitting", "Log-binned extra/&lt;name&gt;_log.dat.", "on, 250", "100 to 500", L("P13")),
 ],
 "c7": [
  ("Panorama, to 1D", "Tiles as one measurement; one I(q), each tile its own geometry.", "on", "—", RG("8.5") + ", " + L("FAI")),
  ("Wait for all tiles", "Counted from the last tile; then reduce what is there and flag it.", "30 min", "1 to 120 min", "platform"),
  ("Stitched 2D image", "Grid, sum or average; image, σ, coverage.", "off", "bins", SA("6.1.12.2")),
  ("Seam check", "Overlaps agree within N σ.", "3 σ", "1 to 10 σ", "platform"),
  ("Gapless pairs", "Two shifted shots fill the gaps.", "on", "—", RG("8.5")),
  ("SAXS + WAXS module", "Simultaneous WAXS-module image.", "off", ".poni", SA("6.1.18")),
 ],
 "c8": [
  ("Output files", "Split at q · q ranges · one curve · per distance / source · separate.", "split at 7 nm⁻¹", "nm⁻¹", SA("6.1.18")),
  ("Mo source", "Own file, or merged with Cu.", "own file", "—", RG("6.1")),
  ("When to merge", "Before or after background.", "before", "—", "platform"),
  ("Weights, overlap check", "Normalisation factor (= I/σ² for counting errors) or 1/σ²; mismatch flagged.", "I/σ², 10 %", "1 to 50 %", SA("8.4")),
  ("Later configurations", "Rewrite the merged file (old kept as _v1), or wait for the protocol list.", "rewrite", "—", "platform"),
  ("Compare with SAXSanalysis", "Ours ÷ its export.", "on, ± 2 %", "%", "reference exports"),
  ("Also export", "PDH, ATSAS, NeXus, 2D ASCII, Born Again.", "off", "—", SA("6.1.15")),
  ("Report", "Every step, value and check.", "always", ".txt + PDF", L("ISO")),
 ],
}


def _inputs_html(rows):
    tr = "".join(f"<tr><td><b>{a}</b></td><td>{b}</td><td>{c}</td><td>{d}</td><td class='gref'>{e}</td></tr>" for a, b, c, d, e in rows)
    return ('<div class="gsec ginputs"><h4>Every input</h4><table class="sp-tbl gtbl"><tr><th>Input</th><th>Meaning</th>'
            f'<th>Default</th><th>Range</th><th>Reference</th></tr>{tr}</table></div>')


for _k, _rows in INPUTS.items():
    GUIDE[_k] = GUIDE[_k] + _inputs_html(_rows)

GUIDE["c6"] += (
 '<div class="gsec ginputs"><h4>Number of points</h4><ul>'
 '<li><b>Upper limit:</b> one point per radial pixel (beam to farthest corner, ≈ 1130 px for one tile). Finer bins share pixels and add noise.</li>'
 '<li><b>Resolution:</b> the beam is ≈ 8 to 10 px wide (15 to 17 px at 1598 mm); 2 to 3 points per beam width would be 3 to 5 px per point. k = 2 keeps a margin for the sharpest peaks; k = 3 is also fine.</li>'
 '<li><b>Rebinning</b> (averaging n bins) lowers σ by ≈ √n at the cost of resolution; do it on smooth parts, not across peaks or minima.</li>'
 '<li><b>For fitting</b> use the log copy (250 points): linear bins put most points at high q, where a fit then mostly fits background.</li>'
 '<li><b>Resampling</b> interpolates: points are correlated and can outnumber the data. Display only.</li>'
 '<li><b>Coarser 2D grid</b> helps only 2D views (faint patterns, smaller files); for the 1D it costs resolution and mask precision, so it is never applied there.</li>'
 f'</ul><p class="gref">{SA("6.1.10", "6.1.11", "6.1.12.1", "7.4.1")} · {L("P13")} · {L("ERR")}</p></div>')


# ══ v24: SSRL BL 1-5 Setup as step cards (brainstorm) ═════════════════════════
DEMO = ROOT / "Demo_Data" / "2D"


def _bl_stats():
    """Per scan group of Demo_Data: diode readings with beam and with the shutter closed (_dark),
    per second, raw and corrected transmission against the Air scan, and the scans with a beam drop."""
    import glob as _glob
    import numpy as _np
    import pandas as _pd
    groups = {}
    for f in sorted(_glob.glob(str(DEMO / "*.csv"))):
        d = _pd.read_csv(f); d.columns = [c.strip() for c in d.columns]
        name = re.sub(r"_x-?[\d.]+_y.*", "", Path(f).name.replace("Run1_", ""))
        groups.setdefault(name, []).append(d)
    st = {}
    for name, ds in groups.items():
        d = _pd.concat(ds)
        st[name] = {"i0_s": float((d.i0 / d.Seconds).median()), "bs_s": float((d.bstop / d.Seconds).median()),
                    "files": len(ds), "frames": int(len(d)), "sec": float(d.Seconds.median())}
    drops = []
    for f in sorted(_glob.glob(str(DEMO / "*.csv"))):
        d = _pd.read_csv(f); d.columns = [c.strip() for c in d.columns]
        if "_dark" in Path(f).name or "Standards" in Path(f).name:
            continue
        if len(d) > 2 and (d.i0.max() - d.i0.min()) > 0.05 * d.i0.median():
            drops.append((Path(f).name, [round(x, 2) for x in d.i0.tolist()]))
    out = []
    air, aird = st.get("Air"), st.get("Air_dark")
    for name in sorted(n for n in st if not n.endswith("_dark") and not n.startswith("Standards")):
        b, k = st[name], st.get(name + "_dark")
        if not k or not air or not aird:
            continue
        raw = b["bs_s"] / b["i0_s"]
        cor = (b["bs_s"] - k["bs_s"]) / (b["i0_s"] - k["i0_s"])
        air_cor = (air["bs_s"] - aird["bs_s"]) / (air["i0_s"] - aird["i0_s"])
        out.append((name, b["files"], b["frames"], b["i0_s"], k["i0_s"], b["bs_s"], k["bs_s"], raw, cor, cor / air_cor))
    return out, drops


try:
    _BL, _DROPS = _bl_stats()
except Exception as _e:                                                # Demo_Data missing: the cards still build
    _BL, _DROPS = [], []

_BL_TBL = ('<table class="sp-tbl"><tr><th>Scan</th><th>Frames</th><th>i0 / s<br>beam · dark</th><th>bstop / s<br>beam · dark</th>'
           '<th>bstop / i0<br>raw</th><th>dark subtracted</th><th>T vs Air</th></tr>'
           + "".join(f'<tr><td>{n}</td><td>{fr}</td><td>{i0:.3f} · {i0d:.3f}</td><td>{bs:.4f} · {bsd:.4f}</td>'
                     f'<td>{r:.3f}</td><td>{c:.3f}</td><td><b>{t:.3f}</b></td></tr>'
                     for n, fi, fr, i0, i0d, bs, bsd, r, c, t in _BL)
           + '</table>') if _BL else '<span class="hint">Demo_Data not found</span>'
_DROP_TBL = ('<table class="sp-tbl"><tr><th>Scan (10 frames)</th><th>i0 per frame</th><th>Verdict</th></tr>'
             + "".join(f'<tr><td class="mono">{n[:46]}…</td><td class="mono">{" ".join(str(x) for x in v)}</td><td>'
                       + ('<span class="st-rev">beam off: frames with i0 at dark level rejected</span>' if min(v) < 0.2 * max(v)
                          else '<span class="st-run">ramp: kept, flagged (each frame normalised by its own i0)</span>')
                       + '</td></tr>' for n, v in _DROPS[:4])
             + '</table>') if _DROPS else ''

BL_ORDER = """
    <div class="card"><div class="card-hd">{ico} Processing order (BL 1-5)</div>
      <div class="fnote" style="margin-bottom:8px">Each card is one step, in the correction order of Pauw et al. 2017; what is new against the
      current beamline reduction is marked <span class="new-tag">new</span>. The frame checks and the diode dark come first because every
      normalisation below divides by i0 and bstop.</div>
      <div class="chain" id="blChain"></div></div>
""".replace("{ico}", ico("ui-bars"))


def _new():
    return ' <span class="new-tag">new</span>'


B1 = (row('Data directory (2D)', ir(txt("~/Desktop/Membrane/2D") + '<button class="btn btn-ghost btn-sm">Browse…</button>'),
          'SAXS/ and WAXS/ subfolders with *.raw and *.raw.pdi; the scan CSVs one level up (2D/).')
      + row('Detectors', '<span class="fromfile">SAXS Pilatus 1M 1043 × 981 · WAXS Pilatus 100K 195 × 487 · 172 µm</span>',
            'From the image size; the .pdi gives the wavelength (LAMBDA = 1.03319 Å, 12.0 keV).')
      + row('File names', ir(h('SAXS prefix') + txt("sone_", "120px") + h('WAXS prefix') + txt("b_tassone_", "120px")),
            'The 4-digit index (_0003) is the row of the scan CSV.')
      + row('Metadata' , ir(sel('b_meta', [('csv', 'scan CSV (one row per frame)'), ('pdi', '.pdi next to each image')], 'csv', '260px')),
            'Columns used: Seconds, i0, bstop, i1, mon, CTEMP.')
      + row('Scan roles' + _new(), ir(h('dark') + txt("_dark", "90px") + h('empty beam') + txt("Air", "90px")
                                       + h('substrate') + txt("PES_support", "130px") + h('standards') + txt("AgBeh, LaB6, GC", "150px")),
            'Matched in the scan name. Each sample is paired with its _dark scan (same name), the nearest Air scan in time, and its substrate.')
      + row('File complete', ir(num(5, "70px") + h('s, and its CSV row present (waits for the scan CSV, as now)'))))

B2 = (row('Beam off' + _new(), ir(h('reject a frame when i0 is below') + num(50, "70px") + h('% of the scan median, or below') + num(3, "60px") + h('× its dark reading')),
          'The frame has no beam (dump, top-up, shutter): divided by a dark i0 it becomes a large false curve.')
      + row('Ramp', ir(h('flag when i0 changes by more than') + num(5, "60px") + h('% within a scan')),
            'Kept (each frame is normalised by its own i0 and bstop), but flagged.')
      + row('Sample moved', ir(h('flag when bstop / i0 changes by more than') + num(2, "60px") + h('% within a scan')),
            'A bubble, a hole, or the sample slipping.')
      + row('In the demo data', _DROP_TBL or h('no beam drops in Demo_Data')))

B3 = (row('Diode dark' + _new(), ir(sel('b_dark', [('scan', 'from the _dark scan of each sample (default)'), ('near', 'nearest _dark scan in time'), ('fixed', 'fixed values below'), ('off', 'none (as now: offsets 0)')], 'scan', '330px')),
          'Readings with the shutter closed, per second, × Seconds of each frame: the dark scales with the count time '
          '(i0 0.795 at 10 s, 4.88 at 60 s), so one fixed offset is wrong as soon as times differ.')
      + row('Fixed values', ir(h('i0') + num(0.063, "90px") + h('/s · bstop') + num(0.0042, "90px") + h('/s')))
      + row('Detector dark', ir(cb('b_ddark', 'subtract the _dark image too', False)),
            'Pilatus counts photons: its dark image is ~0.02 counts per pixel per 30 s (vs 3.4 on Air); off by default.')
      + row('In the demo data', _BL_TBL, 'Dark i0 is ~9 % of i0 with beam and varies 1.77 to 2.19 per 30 s between scans.'))

B4 = (row('Transmission' + _new(), '<code class="eq-formula">T = [(bstop − dark) / (i0 − dark)] ÷ [same for Air]</code>',
          'Without the Air scan T is only the ratio of two diodes with different gains (~0.41 here), not a transmission.')
      + row('Air scan', ir(sel('b_air', [('near', 'nearest Air scan in time (default)'), ('first', 'first Air scan of the run'), ('typed', 'typed bstop / i0')], 'near', '300px')))
      + row('Checks', ir(cb('b_t1', 'T ≤ 1 (else flagged)') + cb('b_tpos', 'T over the positions of one sample within') + num(2, "60px") + h('%')))
      + row('Thickness from T', ir(h('only with a composition (sample table, step 9)')),
            'As on the SAXSpoint: m = −ln T / (µ/ρ) per sample; never one compound for the whole run.'))

B5 = (row('Detector gaps' + _new(), ir(cb('b_neg', 'mask every pixel below 0 (Pilatus gaps −1, bad −2)')),
          '73,599 such pixels in every SAXS frame of the demo data; today they are masked only if the mask file covers them.')
      + row('Mask file', ir(h('SAXS') + txt("RT_SAXS_mask_03.edf", "200px") + h('WAXS') + txt("RT_WAXS_mask.edf", "200px")))
      + row('Beamstop', ir(h('radius') + num(1.5, "70px") + h('mm + arm, at the .poni centre')), 'Drawn or from the mask file.')
      + row('Threshold', ir(h('keep') + num(0, "70px") + h('≤ I ≤') + num("1e7", "90px"))))

B6 = (row('Geometry', ir(h('SAXS') + txt("SAXS.poni", "150px") + h('WAXS') + txt("WAXS.poni", "150px")), 'pyFAI .poni per detector, as now.')
      + row('Energy check' + _new(), ir(cb('b_lam', 'wavelength in the .poni = LAMBDA in the .pdi within') + num(0.1, "60px") + h('%')))
      + row('q check' + _new(), ir(cb('b_qchk', 'ring positions of AgBeh (and LaB6 on WAXS) within') + num(0.5, "60px") + h('%')),
            'Run on the standards of the run (Standards_02/03 in the demo data); a wrong .poni is flagged before samples are reduced.'))

B7 = (row('Solid angle', ir(cb('b_sa', 'ΔΩ from the .poni (cos³2θ / L²)'))) +
      row('Polarisation', ir(h('p =') + num(0.95, "70px") + h('(+1 horizontal, synchrotron)')), 'Check the sign convention against an isotropic standard (water, GC).')
      + row('Sensor efficiency' + _new(), ir(cb('b_eff', 'Si 450 µm at 12 keV: 1 − exp(−µd / cos α)')), '~0.67 at normal incidence; matters on the tilted WAXS detector.')
      + row('Parallax' + _new(), ir(cb('b_par', 'WAXS: depth of interaction shifts q', False)), 'Small at 12 keV (~0.1 % in q at the WAXS angles); off by default.')
      + row('Self-absorption' + _new(), ir(cb('b_selfa', 'flat sample, above 2θ =') + num(5, "60px") + h('°'))))

B8 = (row('Integration', ir(h('points') + num(1000, "80px") + h('· error') + sel('b_err', [('poisson', 'Poisson (from the counts)'), ('azim', 'azimuthal spread')], 'poisson', '220px')))
      + row('Frames' + _new(), ir(cb('b_mad', 'reject a frame off the median of its scan by') + num(5, "60px") + h('× MAD')), 'After the frame checks of step 2.')
      + row('Positions' + _new(), ir(cb('b_pos', 'average the positions of one sample (x, y, dy), outliers off by') + num(5, "60px") + h('× MAD')),
            '9 positions × 10 frames per sample in the demo data; today Average does this, without the frame checks.'))

B9 = (row('Background' + _new(), ir(sel('b_bg', [('sub', 'substrate scan (PES_support) for membranes on it'), ('air', 'Air (empty beam)'), ('app', 'in the Background app (as now)')], 'sub', '360px')),
          'Same detector and scale 1, after steps 3 and 4 put both on I = counts / (t·i0·T·ΔΩ).')
      + row('Absolute scale' + _new(), '<div class="norm-pills"><button class="norm-pill active" type="button">Off</button><button class="norm-pill" type="button">Per mass (cm²/g)</button><button class="norm-pill" type="button">Per volume (cm⁻¹)</button></div>',
            'Sample table (CSV / Excel) with composition, density, thickness per sample, as on the SAXSpoint.')
      + row('K from glassy carbon' + _new(), ir(txt("GC", "90px") + h('scan · certified curve') + txt("", "200px", "NIST SRM 3600 .csv") + '<button class="btn btn-ghost btn-sm">Run the check</button>'),
            'The demo data has GC scans with their darks: K from ∫ over 1-2 nm⁻¹ of measured / certified.'))

B10 = (row('Merge' + _new(), ir(sel('b_merge', [('one', 'SAXS + WAXS in one curve'), ('split', 'SAXS and WAXS files, split at q'), ('sep', 'separate (as now)')], 'sep', '280px')),
           'Same rules as the SAXSpoint: SAXS to its reliable end, then WAXS; the factor at the join from integrated intensities, no step.')
       + row('Output', '<span class="fromfile">1D/SAXS/Reduction/&lt;stem&gt;_SAXS.dat · 1D/WAXS/Reduction/&lt;stem&gt;_WAXS.dat</span>',
             'Unchanged names and footer, so Average, Background, Quality and Analysis read them as now.')
       + row('Report' + _new(), ir(h('per sample: frames kept / rejected, dark, T, background, K, flags'))))

BL_SETUP = ('\n  <div id="tab-bl-setup" class="tab-panel">\n' + BL_ORDER
            + card(1, 'ui-folder', 'Files, metadata and scan roles', '2d', B1, 'b1')
            + card(2, 'ui-settings', 'Frame checks (beam off, ramps)', '2d', B2, 'b2')
            + card(3, 'ui-settings', 'Diode dark per second', '2d', B3, 'b3')
            + card(4, 'ui-settings', 'Transmission against Air', '2d', B4, 'b4')
            + card(5, 'calibration', 'Masks', '2d', B5, 'b5')
            + card(6, 'calibration', 'Geometry, energy and q check', '2d', B6, 'b6')
            + card(7, 'ui-settings', 'Per-pixel corrections', '2d', B7, 'b7')
            + card(8, 'ui-ruler', 'Integrate and combine frames, positions', '21', B8, 'b8')
            + card(9, 'ui-settings', 'Background and absolute scale', '1d', B9, 'b9')
            + card(10, 'ui-settings', 'Merge and output', '1d', B10, 'b10')
            + '\n  </div><!-- /tab-bl-setup -->\n')

_BLG = {
 "b1": _g("Finds each frame's image, metadata row and its partner scans (dark, Air, substrate, standards).",
          ["Keep the CSV next to SAXS/ and WAXS/ (2D/).", "Name scans with the role words: _dark, Air, the substrate name, AgBeh, LaB6, GC."],
          ["A frame waits until its scan CSV is written (end of the scan)."], "The log lists each frame with its dark, Air and substrate partner.", [L("P17")]),
 "b2": _g("Rejects frames without beam and flags ramps or a moving sample, before anything divides by i0.",
          ["Keep 50 % of the median and 3 × dark."], ["Top-up and beam dumps give frames at the dark level; they would become large false curves."],
          "The report lists rejected frames per scan.", [L("P13")]),
 "b3": _g("Subtracts the diode readings with the shutter closed, scaled by each frame's count time.",
          ["Measure a _dark scan with each sample (as in the demo data).", "Use the same count time, or rely on the per-second scaling."],
          ["Without it T is ~8 % low and normalisation differs by 1-2 % between samples."], "Dark i0 per second is stable within a few % over the run.", [L("P17")]),
 "b4": _g("Turns two diode readings into the sample's transmission by dividing by the same ratio on Air.",
          ["Measure Air at least once per run, ideally every few hours."], ["T > 1 or T changing over the positions of one sample is flagged."],
          "T between 0.3 and 1; for these membranes ~0.97.", [L("P17")]),
 "b5": _g("Masks gaps, bad pixels, the beamstop and pixels outside the threshold.", ["Keep the gap mask on."], ["An old mask file can miss a dead module."],
          "Inspect: grey covers gaps and stop.", [L("P17")]),
 "b6": _g("Sets q from the .poni and checks it on the standards of the run.", ["Calibrate with AgBeh (SAXS) and LaB6 (WAXS)."],
          ["A .poni from another energy or distance shifts every size."], "q check within 0.5 %.", [L("HUANG"), L("FAI")]),
 "b7": _g("Per-pixel factors: solid angle, polarisation, sensor efficiency, self-absorption.", ["Keep p = 0.95 unless measured."],
          ["Polarisation and efficiency change WAXS by several %; SAXS by much less."], "GC or water flat after correction.", [L("P17"), L("FAID")]),
 "b8": _g("Integrates each frame, rejects outliers, and averages frames and positions of one sample.", ["Keep 5 × MAD."],
          ["A position on a defect differs from the others: it is flagged, not averaged in."], "The report gives frames and positions kept.", [L("P13")]),
 "b9": _g("Subtracts the substrate or Air at scale 1, then puts the curve on a per-mass or per-volume scale with K from GC.",
          ["Membranes on PES: subtract PES_support.", "Measure GC once per run for K."], ["Fixed scale 1 only works after steps 3 and 4."],
          "GC within 5 % of its certified curve.", [L("SRM3600"), L("ALLEN")]),
 "b10": _g("Merges SAXS and WAXS (optional) and writes the files the platform reads.", ["Keep separate files until the merge is checked."],
           ["A different illuminated area between detectors is a level step: matched at the join."], "No step at the join.", [L("P17")]),
}
GUIDE.update(_BLG)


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
    # v24: the app page now carries the built SAXSpoint panel and its own tab row; the mockup brings its own
    for name in ("_saxspoint_panel.html", "_saxspoint_inspect.html", "_saxspoint_js.html"):
        html = html.replace('{%% include "%s" %%}' % name, "")
    i = html.find('<div class="toptabbar">')
    if i >= 0:
        j = html.index("</div>", i) + len("</div>")
        html = html[:i] + html[j:]
    assert "{%" not in html, "an include was left unresolved"

    # the left column: instrument, not Setup / Run
    i = html.index('<nav id="sidebar">'); j = html.index("</nav>", i) + len("</nav>")
    html = html[:i] + SIDEBAR + html[j:]
    # top tabs, then the SAXSpoint panels after the beamline ones
    html = html.replace('<div id="main">', '<div id="main">' + TOPTABS, 1)
    html = html.replace("</div><!-- /main -->", BL_SETUP + SP_SETUP + SP_RUN + "</div><!-- /main -->", 1)
    html = html.replace("</head>", CSS + "</head>", 1)
    sp = DATA_SP.read_text(encoding="utf-8") if DATA_SP.is_file() else "[]"
    html = html.replace("</body>", f"<script>window.__SP={sp};window.__GUIDE={_jsonG.dumps(GUIDE)};</script>" + JS + "</body>", 1)
    html = html.replace("<title>Reduction & Correction · SWAXS</title>",
                        "<title>Reduction · instruments (mockup v24)</title>", 1)
    ribbon = ('<div class="mk-ribbon">Mockup v24 · SSRL BL 1-5 Setup as step cards (brainstorm; numbers from Demo_Data) · '
              'SAXSpoint 700 as v23 · nothing is saved</div>')
    html = html.replace('<body class="swaxs-shell">', '<body class="swaxs-shell">\n' + ribbon, 1)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(html) // 1024} kB)")


if __name__ == "__main__":
    main()
