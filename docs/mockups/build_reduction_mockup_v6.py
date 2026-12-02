"""
docs/mockups/build_reduction_mockup_v6.py: the Reduction app with an instrument
choice on the left, runnable without the app (November 2026, brainstorm).

Layout (as in the reactor): the LEFT column chooses the instrument,
**SSRL BL 1-5** or **SAXSpoint 700**; the horizontal tabs are **Setup** and
**Run & monitor** for that instrument.

* SSRL BL 1-5 is the REAL page (reduction/templates/index.html), unchanged, with
  its backend stubbed out: nothing in the beamline path changes.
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

    python docs/mockups/build_reduction_mockup_v6.py  ->  docs/mockups/reduction_mockup_v6.html
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / "reduction" / "templates"
OUT = Path(__file__).with_name("reduction_mockup_v6.html")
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


SP_SETUP = f"""
  <div id="tab-sp-setup" class="tab-panel">

    <div class="card">
      <div class="card-hd">{ico('ui-folder')} Directories</div>
      <div class="fg">
        {row('Data directory (2D)', ir(f'<input type="text" id="sp-data-dir" value="{EXP}"><button class="btn btn-ghost btn-sm">Browse…</button>'),
             'Folder with the SAXSdrive .h5z files, searched in subfolders (frames/&lt;sample&gt;/&lt;configuration&gt;/). Read in place, never changed.')}
        {row('Output directory (1D)', ir('<input type="text" id="sp-out-dir" placeholder="Blank = 1D/ folder of the hub project">'),
             'SAXS files go to 1D/SAXS/Reduction, WAXS files to 1D/WAXS/Reduction, as for the beamline.')}
        {row('PONI directory', ir('<input type="text" id="sp-poni-dir" placeholder="Blank = poni/ of the hub project"><button class="btn btn-ghost btn-sm">Browse…</button>'),
             'Folder with the .poni calibrations (one per distance), masks, and imported SAXSanalysis calibration files.')}
      </div>
    </div>

    <div class="card">
      <div class="card-hd">{ico('calibration')} Calibration &amp; mask files</div>
      <div class="fg">
        {row('Calibration per distance', '''<table class="sp-tbl"><tr><th>Distance (stored)</th><th>Configuration</th><th>PONI filename</th><th>Mask filename</th></tr>
          <tr><td>1598 mm</td><td>SAXS · Cu</td><td><input value="SP700_SDD1598mm.poni"></td><td><input placeholder="blank = no extra mask"></td></tr>
          <tr><td>478 mm</td><td>WAXS · Cu</td><td><input value="SP700_SDD478mm.poni"></td><td><input placeholder="blank = no extra mask"></td></tr>
          <tr><td>59 mm</td><td>Extreme WAXS · Cu / Mo</td><td><input value="SP700_SDD59mm.poni"></td><td><input placeholder="blank = no extra mask"></td></tr></table>''',
             'Matched to each file by its stored distance. Make them in the Calibration app from AgBeh (long distances) or LaB6 (short), or import below.')}
        {row('Import SAXSanalysis calibration', ir('<input type="text" value="LaB6_4x5_Stage_Calibration_WAXS.xml, LaB6_4x5_Stage_Calibration_Extreme_WAXS.xml"><button class="btn btn-ghost btn-sm">Browse…</button>'),
             'Beamline Parameter Fit files: 478.34 → 490.10 mm, 58.84 → 70.65 mm in the reference data.')}
        {row('Beamline parameter fit', ir('<select style="width:210px"><option>Silver behenate (AgBeh)</option><option>LaB6</option><option>Corundum (Al2O3)</option><option>Silicon (Si)</option></select><span class="hint">ring points n0</span><input type="number" value="20" style="width:70px"><span class="hint">opening angle</span><input type="number" value="360" style="width:70px"><span class="hint">°</span>'),
             'SAXSanalysis 6.2.7: fit distance (and meridional angle) to the rings, n = q·n0 points per ring; the WAXS-module centre too. Opens the Calibration app; the result is one .poni per distance.')}
        {row('Calibration standards found', '<span class="fromfile">AgBeh_SDD98mm, AgBeh_SDD525mm, AgBeh_SDD1645mm · LaB6 SDD478mm, SDD59mm</span>')}
        {row('Between calibrated distances', tog('sp-interp', True, 'interpolate the calibrated values linearly with the stored distance (SAXSanalysis 6.2.7)'))}
        {row('Distance without a calibration', ir('<select id="sp-nocal"><option>Refuse (calibrate first)</option><option>File geometry + offset below</option><option>File geometry as stored</option></select>'),
             'The stored distance was 11.8 mm short at both calibrated distances; using it uncorrected shifts q by up to 20 %.')}
        {row('Distance offset (mm)', ir('<input type="number" id="sp-sdd-off" value="11.8" step="0.1" style="width:120px">'),
             'Added to the stored distance only when "File geometry + offset" is chosen.')}
        {row('Dark frame / flat field', '<span class="fnote" style="padding-top:8px;display:block">Not needed: the files say count-rate, flat-field and pixel-mask corrections were applied by the detector (EIGER2).</span>')}
      </div>
    </div>

    <div class="two-col">
      <div class="card">
        <div class="card-hd">{ico('ui-ruler')} Detector (from the file)</div>
        <div class="fg">
          {row('Model', '<span class="fromfile">EIGER2 R 1M · Si 450 µm</span>')}
          {row('Rows × columns', '<span class="fromfile">1062 × 1028</span>')}
          {row('Pixel size', '<span class="fromfile">75 × 75 µm</span>')}
          {row('Beam centre', ir('<select><option>From the file (detector position)</option><option>Refine by moments (box ± 9 mm)</option><option>Set by click on the image</option><option>Manual (x, y)</option></select>'),
               'The template used in the reference data refines it by moments, as SAXSanalysis does.')}
          {row('Align image to beam', tog('sp-align', False, 'fit the image rotation (polar angle) for a line-shaped beam; or type the angle'),
               'SAXSanalysis 6.2.1. Not needed for point collimation (the files say point, Kratky block).')}
          {row('Detector tilt', '<span class="fromfile">meridional angle from the file (0.65 mrad)</span>')}
        </div>
      </div>
      <div class="card">
        <div class="card-hd">{ico('ui-flask')} Sample &amp; beam</div>
        <div class="fg">
          {row('Source', '<span class="fromfile">from each file: Cu Kα 0.15418 nm · Mo Kα 0.07107 nm</span>')}
          {row('Compound formula', ir('<input type="text" placeholder="only for mass units or self-absorption, e.g. SiO2">'))}
          {row('Density (g/cm³)', ir('<input type="number" placeholder="optional" step="0.01">'))}
          {row('Thickness (m)', ir('<input type="text" id="sp-thick" placeholder="Blank = relative units">'),
               'In metres. Used only when given (here, per sample in Run &amp; monitor, or in the recipe); the file stores 0.')}
          {row('If the file has no Φ or T', ir('<input type="text" placeholder="Φ (photons/s)" style="width:150px"><input type="text" placeholder="T (0 to 1)" style="width:120px">'),
               'Used only when the file has none (SAXSanalysis 6.2.9); flagged in the report.')}
          {row('Matrix', ir('<select><option>Vacuum (powder)</option><option>Water</option><option>Other solvent…</option></select>'), 'As SAXSanalysis 7.3.2; used for mass units and the analysis tools.')}
          {row('Background', ir('<input type="text" value="Blank*">'),
               'Name pattern of the background measurement. Blank (the empty holder position) for every sample; subtracted in the Background app.')}
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-hd">{ico('ui-settings')} Processing options</div>
      <div class="fg">
        {row('Output files', ir('''<select id="sp-split" onchange="spSplit()">
              <option value="split" selected>SAXS and WAXS, split at q</option><option value="ranges">Several q ranges</option>
              <option value="single">One merged curve</option><option value="sdd">One file per distance</option>
              <option value="source">One file per source (Cu, Mo)</option><option value="sep">Each configuration separate</option></select>'''),
             '<span id="sp-split-note">Below the split: 1D/SAXS/Reduction/&lt;sample&gt;_SAXS.dat; above: 1D/WAXS/Reduction/&lt;sample&gt;_WAXS.dat.</span>')}
        <label class="sp-q">Split at q (nm⁻¹)</label><div class="cell sp-q">{ir('<input type="number" id="sp-qsplit" value="7" step="0.5" style="width:120px">')}<span class="fnote">Default 7 nm⁻¹.</span></div>
        <label class="sp-r" style="display:none">q boundaries (nm⁻¹)</label><div class="cell sp-r" style="display:none">{ir('<input type="text" value="2, 7, 20" style="width:180px">')}</div>
        {row('Mo source', ir('<select><option>Its own file (&lt;sample&gt;_WAXS_Mo.dat)</option><option>Merged with Cu on q</option></select>'))}
        {row('Also keep', tog('sp-keep', True, 'each configuration (distance and source) as its own .dat, besides the merged ones'))}
        {row('Merge weights', ir('<select><option>1/σ², by counts (SAXSanalysis 8.4)</option></select>'),
             'Overlaps are checked: scales that differ by more than 10 % are flagged Needs review, never rescaled silently.')}
        {row('Frames', ir('<select><option>Average all</option><option>Average + median over N</option><option>Selected frames</option></select><span class="hint">reject frames off by more than</span><input type="number" value="5" style="width:70px"><span class="hint">× MAD</span>'))}
        {row('Radial bins (npt)', ir('<input type="number" value="1000" min="10">'), 'Per configuration before merging. 1000, as in the reference template.')}
        {row('Error model', ir('<select><option>Larger of Poisson and frame spread</option><option>Poisson</option><option>Frame spread</option></select>'))}
        {row('Normalise 1D by', '''<div class="norm-pills sp-pills" data-name="spnorm">
            <button type="button" class="norm-pill none-pill" data-v="none" title="Raw integrated counts (what the SAXSanalysis exports contain)">None</button>
            <button type="button" class="norm-pill active" data-v="rel" title="I / (t · I0 · T · dOmega)">I₀ · T · t</button>
            <button type="button" class="norm-pill" data-v="abs" title="also divided by the thickness: cm-1">Absolute</button></div>
          <div class="norm-eq-label">What each mode computes</div>
          <div class="norm-eq-block">
            <div class="norm-eq-row" data-eq="none"><span class="eq-title">None</span>: raw counts<br><code class="eq-formula">I(q) = counts(q)</code>
              <div class="eq-desc">As in the SAXSanalysis ASCII exports of the reference data; for comparison only.</div></div>
            <div class="norm-eq-row eq-active" data-eq="rel"><span class="eq-title">I₀ · T · t</span>: relative (default)<br><code class="eq-formula">I(q) = counts(q) / (t · I₀ · T · ΔΩ)</code>
              <div class="eq-desc">Flux, transmission and time from each file. Sample and Blank on the same scale, so Background subtracts them directly. <strong>Default.</strong></div></div>
            <div class="norm-eq-row" data-eq="abs"><span class="eq-title">Absolute</span>: cm⁻¹<br><code class="eq-formula">I(q) = counts(q) / (t · I₀ · T · ΔΩ · d)</code>
              <div class="eq-desc">Needs the thickness d. Without one the file is written relative and the report says so.</div></div></div>''')}
        {row('Absolute-scale check', ir('<select style="width:270px"><option>None</option><option>Water, 20 °C (≈ 0.0163 cm⁻¹)</option><option>Glassy carbon (NIST SRM 3600)</option></select><input type="text" placeholder="file of the standard">'),
             'Compares the transmission-based absolute scale with a standard; warns above 5 % (Orthaber 2000; Allen 2017).')}
        {row('Transmission check', ir('<span class="hint">flag when T over the beam spot varies by more than</span><input type="number" value="5" style="width:60px"><span class="hint">%, or file T and beam images differ by more than</span><input type="number" value="1" style="width:60px"><span class="hint">%</span>'),
             'Uses the two beam images stored in every file. A flagged file goes to Needs review.')}
      </div>
    </div>

    <div class="card">
      <div class="card-hd">{ico('ui-ruler')} Detector positions (panorama, gapless)</div>
      <div class="fg">
        {row('Panorama → 1D', tog('sp-pano1d', True, 'all tiles of a measurement integrated together, each with its own geometry (pyFAI MultiGeometry)'),
             'Tiles are grouped by name (…_Pano00 to …_Pano22). In the reference data every configuration is a 3 × 3 panorama.')}
        {row('Panorama → 2D', tog('sp-pano2d', False, 'also write the stitched image, its coverage map and a 2D q-map'))}
        {row('Direct beam in a tile', ir('<select><option>Mask it (beam off the beamstop)</option><option>Leave the tile out</option></select>'),
             'Some tiles see the direct beam: their counts are orders of magnitude higher.')}
        {row('Gapless pairs', tog('sp-gapless', True, 'integrate the two shifted shots together'))}
        {row('SAXS + WAXS module', tog('sp-waxsmod', False, 'merge a simultaneous WAXS-module image with the SAXS detector (SAXSanalysis 6.1.18)'))}
        {row('Seam check', ir('<span class="hint">flag when overlapping tiles differ by more than</span><input type="number" value="3" style="width:60px"><span class="hint">σ</span>'))}
      </div>
    </div>

    <div class="card">
      <div class="card-hd">{ico('ui-ruler')} pyFAI integration</div>
      <div class="fg">
        {row('Output unit', ir('<select><option selected>q (nm⁻¹)</option><option>q (Å⁻¹)</option><option>2θ (degrees)</option></select>'), 'nm⁻¹, as the beamline and the other apps.')}
        {row('Integration mode', ir('<select><option>Radial I(q)</option><option>Sectors I(q) (oriented samples)</option><option>Azimuthal I(χ)</option><option>Vertical / horizontal cut (GISAXS)</option></select>'))}
        {row('Rebin the image first', ir('<select><option>No</option><option>2 × 2 (sum)</option><option>2 × 2 (average)</option><option>4 × 4 (sum)</option><option>Custom bins x × y</option></select>'),
             'SAXSanalysis Binning 2D (sequential); hardware binning 1 × 1 in the reference files.')}
        {row('Solid angle correction', tog('sp-sa', True, 'Corrects the cos³θ pixel solid angle. Leave on.'))}
        {row('Polarization factor <i>p</i>', ir('<input type="number" placeholder="Blank = off" step="0.01"><button class="btn btn-ghost btn-xs">Clear (off)</button>'),
             'Off for the lab source (Cu or Mo with a multilayer mirror is close to unpolarised).')}
        {row('q range (min / max)', ir('<input type="number" placeholder="auto" style="width:110px"><span style="color:var(--muted);font-size:13px;padding:0 4px;">to</span><input type="number" placeholder="auto" style="width:110px">'), 'Per configuration, before merging.')}
        {row('Azimuthal range χ (min / max)', ir('<input type="number" placeholder="auto" style="width:110px"><span style="color:var(--muted);font-size:13px;padding:0 4px;">to</span><input type="number" placeholder="auto" style="width:110px"><span style="font-size:13px;color:var(--muted);margin-left:4px;">°</span>'))}
        {row('Rebin the 1D', ir('<select><option>No</option><option>Binning 1D (fewer points)</option><option>Resampling 1D (new grid, display only)</option></select><input type="number" placeholder="points" style="width:110px">'),
             'SAXSanalysis 6.1.10 and 6.1.11. Resampling interpolates (it can add points), so it is never used for fitting.')}
        {row('Dummy value', ir('<input type="number" value="-1" style="width:130px"><span style="font-size:13px;color:var(--muted);margin-left:4px;">±</span><input type="number" value="0" style="width:120px">'),
             'SAXSdrive writes −1 into masked pixels; they are also in the pixel mask of the file.')}
      </div>
    </div>

    <div class="card">
      <div class="card-hd">{ico('ui-wrench')} Advanced (keep defaults if unsure)</div>
      <div class="fg">
        {row('Beamstop mask radius', ir('<input type="number" value="1.5" step="0.1" style="width:120px"><span class="hint">mm (file: beamstop size, e.g. 3 mm Ni)</span>'))}
        {row('Threshold mask', ir('<span class="hint">keep</span><input type="number" value="0" style="width:100px"><span class="hint">&lt; I &lt;</span><input type="number" value="1e100" style="width:120px">'), 'As in the reference template.')}
        {row('Self-absorption', ir('<input type="checkbox" checked style="flex:none"><span class="hint">correct above 2θ =</span><input type="number" value="5" style="width:70px"><span class="hint">° (flat sample)</span>'), 'Matters for Extreme WAXS (59 mm).')}
        {row('Dead time, flat field', '<span class="fnote" style="padding-top:8px;display:block">Read from the file (applied by the detector); never applied twice.</span>')}
        {row('File filter', ir('<input type="text" placeholder="include, e.g. *_Pano*_frames*.h5z"><input type="text" placeholder="exclude, e.g. *averaged*">'), 'SAXSanalysis "averaged" files and exports are ignored by default.')}
        {row('Compare with SAXSanalysis', tog('sp-cmp', True, 'when a SAXSanalysis 1D export of the same measurement is found, log the ratio (ours / theirs)'))}
        {row('Also export', ir('<select><option>No</option><option>PDH (SAXSquant, GIFT)</option><option>ATSAS</option><option>2D ASCII (4 columns)</option><option>NeXus (.h5)</option><option>Born Again (GISAXS)</option></select>'), 'SAXSanalysis 6.1.15. The platform .dat is always written.')}
        {row('Desmear (line collimation)', ir('<select><option>Off (point collimation)</option><option>Lake method: length profile</option><option>Lake method: length + width profile</option></select><input type="text" placeholder="beam profile file (BeamProfile.h5z)">'), 'SAXSanalysis 6.1.13 and 6.1.14 (Lake 1967). Also for USAXS.')}
      </div>
    </div>


    <div class="card">
      <div class="card-hd">{ico('ui-start')} After reduction (the other SAXSanalysis tools)</div>
      <div class="fg">
        <label>Run automatically</label>
        <div class="cell"><table class="sp-tbl">
          <tr><th>On</th><th>SAXSanalysis tool</th><th>Done by</th><th>Setting</th></tr>
          <tr><td><input type="checkbox" checked></td><td>Background assignment and subtraction (7.3.3), Multi sub (6.1.17)</td><td>Background app</td><td>Blank for every sample, per configuration</td></tr>
          <tr><td><input type="checkbox" checked></td><td>Standard operations 1D: normalise, subtract, scale (6.1.6)</td><td>Background app</td><td>sample − Blank (both I₀·T·t)</td></tr>
          <tr><td><input type="checkbox"></td><td>Formula 1D / 2D (6.1.1, 6.1.3)</td><td>Analysis app</td><td><input placeholder="e.g. v0/v0_Imax"></td></tr>
          <tr><td><input type="checkbox"></td><td>Range parameters 1D / 2D: Imax, centre of gravity, variance, area (6.1.4, 6.1.5)</td><td>Analysis app</td><td><input placeholder="q range, e.g. 0.5 to 2"></td></tr>
          <tr><td><input type="checkbox" checked></td><td>Guinier: I(0), Rg; checks Rg·qmax &lt; 1.3 (6.1.7)</td><td>Analysis app</td><td>auto range</td></tr>
          <tr><td><input type="checkbox" checked></td><td>Porod: Porod constant, background (6.1.8)</td><td>Analysis app</td><td>q⁴ (point collimation)</td></tr>
          <tr><td><input type="checkbox"></td><td>Porod volume, invariant, volume of correlation (6.1.19)</td><td>Analysis app</td><td>cut-off 8/Rg</td></tr>
          <tr><td><input type="checkbox"></td><td>Molecular weight, Rambo–Tainer (6.1.20)</td><td>Analysis app</td><td><select><option>protein</option><option>RNA</option></select></td></tr>
          <tr><td><input type="checkbox"></td><td>Specific surface, ISO 20804 (6.1.2, 7.4.2)</td><td>Analysis app</td><td>needs composition, density, thickness</td></tr>
          <tr><td><input type="checkbox"></td><td>Size distribution of spheres (7.4.3, 8.3)</td><td>Analysis app / Analyser</td><td><select><option>volume</option><option>number</option><option>mass</option></select></td></tr>
          <tr><td><input type="checkbox"></td><td>Concentration, ISO 23484 (7.4.4)</td><td>Analysis app</td><td>needs sample and buffer composition, density, thickness</td></tr>
          <tr><td><input type="checkbox"></td><td>Parameter table export (5.6.4)</td><td>Analysis app</td><td>.xlsx</td></tr>
          <tr><td><input type="checkbox" disabled></td><td>Run external command (6.1.16)</td><td>not needed</td><td>the platform is the pipeline (any external program: docs/INTEGRATING_YOUR_OWN_CODE.md)</td></tr>
        </table></div>
        {row('How they run', '<span class="fnote" style="padding-top:8px;display:block">Each written .dat is announced on the event bus; the ticked tools run in their own app with these settings, and their results come back to the reduction report.</span>')}
      </div>
    </div>
    <div class="card">
      <div class="card-hd">{ico('ui-drive')} Save or load config (YAML)</div>
      <div class="fg">
        {row('Config file path', ir('<input type="text" placeholder="/path/to/config.yml"><button class="btn btn-ghost btn-sm">Browse…</button>'),
             'SAXSpoint settings are saved in the saxspoint: section of the same config.yml as the beamline settings.')}
      </div>
      <div style="margin-top:14px;" class="btn-grp"><button class="btn btn-primary">Save as YAML</button><button class="btn btn-ghost">Load from YAML</button></div>
    </div>

  </div><!-- /tab-sp-setup -->
"""

SP_RUN = """
  <div id="tab-sp-run" class="tab-panel">
    <div class="card">
      <div class="card-hd">Controls</div>
      <div id="run-bar">
        <button class="btn btn-primary" onclick="spRun()"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-start"/></svg> Run now</button>
        <span id="spBadge" class="badge b-green">Ready</span>
        <div class="vdiv"></div>
        <div class="tog-wrap"><label class="tog"><input type="checkbox" id="spMon" onchange="spMonitor()"><span class="tog-sl"></span></label>
          <span style="font-weight:600;">Watch for new files</span></div>
        <div class="inline"><span class="hint">every</span><input type="number" value="10" min="1" style="width:60px;padding:5px 8px;"><span class="hint">seconds</span></div>
        <div class="vdiv"></div>
        <label class="inline" style="gap:6px;cursor:pointer;" title="Off (default): only new measurements are reduced."><input type="checkbox"><span class="hint">Reprocess existing files</span></label>
        <div style="margin-left:auto;" class="btn-grp">
          <button class="btn btn-ghost btn-sm" onclick="document.getElementById('spLog').innerHTML='Waiting for run…'">Clear log</button>
          <button class="btn btn-ghost btn-sm">↻ Retry failed</button></div>
      </div>
    </div>

    <div class="card"><div class="card-hd">Files, background and thickness</div>
      <div class="ir" style="margin-bottom:8px;flex-wrap:wrap"><span class="hint" style="font-weight:600">Mode</span>
        <select style="width:260px"><option>Manual: the files below</option><option>Autonomous: files from the reactor</option></select>
        <span class="hint">sample names from the protocol when present, else from the folder names</span></div>
      <table class="sp-tbl"><tr><th>Use</th><th>Sample</th><th>Configurations found</th><th>Role</th><th>Background</th><th>Thickness (mm)</th></tr>
        <tr><td><input type="checkbox" checked></td><td>FAU_C1</td><td>SAXS Cu · WAXS Cu · XWAXS Cu · XWAXS Mo (9 tiles each)</td><td><select><option>sample</option></select></td><td><select><option>Blank_C4</option></select></td><td><input placeholder="blank = relative" style="width:110px"></td></tr>
        <tr><td><input type="checkbox" checked></td><td>NiFAU_D1</td><td>4 configurations</td><td><select><option>sample</option></select></td><td><select><option>Blank_C4</option></select></td><td><input placeholder="blank = relative" style="width:110px"></td></tr>
        <tr><td><input type="checkbox" checked></td><td>Blank_C4</td><td>4 configurations</td><td><select><option>background</option></select></td><td>—</td><td>—</td></tr>
        <tr><td><input type="checkbox"></td><td>Lab6</td><td>478 mm, 59 mm</td><td><select><option>calibrant</option></select></td><td>—</td><td>—</td></tr>
        <tr><td colspan="6" class="fnote">… one row per sample folder (13 in the reference experiment)</td></tr></table></div>
    <div class="card"><div class="card-hd">Beam and transmission check (last file)</div>
      <table class="sp-tbl"><tr><th>Check</th><th>Value</th><th>Limit</th><th></th></tr>
        <tr><td>T in the file vs from the two beam images</td><td>—</td><td>1 %</td><td></td></tr>
        <tr><td>T spread over the beam spot</td><td>—</td><td>5 %</td><td></td></tr>
        <tr><td>Beam position and size vs the empty beam</td><td>—</td><td>2 px</td><td></td></tr>
        <tr><td>I₀ vs recent files</td><td>—</td><td>3 %</td><td></td></tr>
        <tr><td>T between distances of one sample</td><td>—</td><td>2 %</td><td></td></tr>
        <tr><td>Direct beam in a panorama tile</td><td>—</td><td>masked</td><td></td></tr></table>
      <span class="fnote" style="display:block;margin-top:6px">A failed check sends the measurement to Needs review; the beam images and T map open from the log.</span></div>
    <div class="card" style="flex:1; display:flex; flex-direction:column;">
      <div class="card-hd" style="margin-bottom:10px;">Live log</div>
      <div id="spLog" class="sp-logbox">Waiting for run…</div>
    </div>

    <div class="card"><div class="card-hd">Reduction report</div>
      <div class="btn-grp"><button class="btn btn-ghost btn-sm">Open the report of the last sample</button><button class="btn btn-ghost btn-sm">Save as PDF</button><button class="btn btn-ghost btn-sm">Save as text</button></div>
      <span class="fnote" style="display:block;margin-top:6px">Per sample: files and tiles used, calibration per distance, masks, frames kept, I₀ / T / t, checks, merge overlaps, units, outputs, and the comparison with SAXSanalysis (ISO 17867: method and settings reported).</span></div>
  </div><!-- /tab-sp-run -->
"""

JS = r"""
<script>
/* mockup only: instrument + tab switching, pills, and a simulated run on the reference data's names */
var INST='bl', TAB='setup';
function pickInst(i){INST=i; document.querySelectorAll('#sidebar .nav-btn').forEach(function(b){b.classList.toggle('active',b.dataset.inst===i);});
  document.getElementById('instNote').textContent = i==='bl'?'SSRL BL 1-5':'SAXSpoint 700'; show();}
function pickTab(t){TAB=t; document.querySelectorAll('.toptab').forEach(function(b){b.classList.toggle('active',b.dataset.t===t);}); show();}
function show(){var id=INST==='bl'?('tab-'+TAB):('tab-sp-'+TAB);
  document.querySelectorAll('.tab-panel').forEach(function(p){p.classList.toggle('active',p.id===id);});}
window.switchTab=function(n){pickTab(n);};
document.querySelectorAll('.sp-pills').forEach(function(g){g.querySelectorAll('.norm-pill').forEach(function(b){b.onclick=function(){
  g.querySelectorAll('.norm-pill').forEach(function(x){x.classList.toggle('active',x===b);});
  document.querySelectorAll('#tab-sp-setup .norm-eq-row').forEach(function(r){r.classList.toggle('eq-active',r.dataset.eq===b.dataset.v);});};});});
function spSplit(){var v=document.getElementById('sp-split').value;
  document.querySelectorAll('.sp-q').forEach(function(e){e.style.display=v==='split'?'':'none';});
  document.querySelectorAll('.sp-r').forEach(function(e){e.style.display=v==='ranges'?'':'none';});
  var N={split:'Below the split: 1D/SAXS/Reduction/&lt;sample&gt;_SAXS.dat; above: 1D/WAXS/Reduction/&lt;sample&gt;_WAXS.dat.',
    ranges:'One file per q range: &lt;sample&gt;_q0.dat, _q1.dat …; ranges below 7 nm⁻¹ in 1D/SAXS, the others in 1D/WAXS.',
    single:'One curve over the whole range: 1D/SAXS/Reduction/&lt;sample&gt;_SWAXS.dat.',
    sdd:'One file per distance: &lt;sample&gt;_1598mm.dat (1D/SAXS), _478mm.dat and _59mm.dat (1D/WAXS).',
    source:'&lt;sample&gt;_Cu.dat (all Cu distances merged) and &lt;sample&gt;_Mo.dat.',
    sep:'No merge: one file per configuration (distance and source).'};
  document.getElementById('sp-split-note').innerHTML=N[v];}
var RUN=[['FAU_C1','SAXS · Cu','1598 mm'],['FAU_C1','WAXS · Cu','478 mm'],['FAU_C1','Extreme WAXS · Cu','59 mm'],['FAU_C1','Extreme WAXS · Mo','59 mm'],
  ['Blank_C4','SAXS · Cu','1598 mm'],['Blank_C4','WAXS · Cu','478 mm']], spT=null, spI=0;
function spLog(s,c){var b=document.getElementById('spLog'); if(b.textContent==='Waiting for run…') b.innerHTML=''; var d=new Date().toTimeString().slice(0,8);
  b.innerHTML+='<div'+(c?' class="'+c+'"':'')+'>['+d+'] '+s+'</div>'; b.scrollTop=1e9;}
function spStep(){if(spI>=RUN.length){clearInterval(spT); spT=null; var bd=document.getElementById('spBadge'); bd.textContent='Ready'; bd.className='badge b-green';
    spLog('✓ FAU_C1 merged (split at q = 7 nm⁻¹) → 1D/SAXS/Reduction/FAU_C1_SAXS.dat, 1D/WAXS/Reduction/FAU_C1_WAXS.dat, FAU_C1_WAXS_Mo.dat','lg-ok');
    spLog('   overlaps: 1598/478 mm scale 1.02, 478/59 mm 0.99 (within 10 %) · compared with the SAXSanalysis export (simulated line: the numbers in this log are made up)'); return;}
  var r=RUN[spI]; spLog('▶ '+r[0]+' · '+r[1]+' ('+r[2]+'): 9 panorama tiles · T from the file, beam check · geometry SP700_SDD'+r[2].replace(' ','')+'.poni');
  spLog('   → '+r[0]+'_'+r[1].replace(/ · /g,'_').replace('Extreme WAXS','XWAXS').replace(/ /g,'')+'.dat (I₀ · T · t, relative)','lg-dim'); spI++;}
function spRun(){if(spT) return; spI=0; var bd=document.getElementById('spBadge'); bd.textContent='Running…'; bd.className='badge b-orange'; spT=setInterval(spStep,900); spStep();}
function spMonitor(){if(document.getElementById('spMon').checked){spLog('Watching the data directory for new SAXSdrive files every 10 s'); spRun();} else spLog('Watching stopped');}
</script>
"""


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
    html = html.replace("</body>", JS + "</body>", 1)
    html = html.replace("<title>Reduction & Correction · SWAXS</title>",
                        "<title>Reduction · instruments (mockup v6)</title>", 1)
    ribbon = ('<div class="mk-ribbon">Mockup v6 · Reduction with an instrument choice · SSRL BL 1-5 is the real page; '
              'SAXSpoint 700 has the same cards and controls (defaults from your reference data); the run is simulated, nothing is saved</div>')
    html = html.replace('<body class="swaxs-shell">', '<body class="swaxs-shell">\n' + ribbon, 1)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(html) // 1024} kB)")


if __name__ == "__main__":
    main()
