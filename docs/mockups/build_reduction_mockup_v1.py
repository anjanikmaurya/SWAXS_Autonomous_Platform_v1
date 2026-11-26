"""
docs/mockups/build_reduction_mockup_v1.py: the Reduction app with an instrument
choice on the left, runnable without the app (November 2026, brainstorm).

Layout (as in the reactor): the LEFT column chooses the instrument,
**SSRL BL 1-5** or **SAXSpoint 700**; the horizontal tabs are **Setup** and
**Run & monitor** for that instrument.

* SSRL BL 1-5 is the REAL page (reduction/templates/index.html), unchanged, with
  its backend stubbed out: nothing in the beamline path changes.
* SAXSpoint 700 is new: every reduction and correction step of Anton Paar's
  SAXSanalysis (manual D21IB012EN-H, chapters 6.2 and 8) as numbered steps, with a
  simulated EIGER2 R 1M image and 1D preview, and a Run & monitor tab. The output
  is the same 1D .dat as the beamline, so the rest of the pipeline is unchanged.
  SAXSanalysis tools that belong to other apps (background subtraction, Guinier,
  Porod, size distribution, ...) are listed with where they live.

Where values sit inside a SAXSdrive file is NOT in the manuals: the mockup shows
them as "from the file" and the real file will fix the paths.

    python docs/mockups/build_reduction_mockup_v1.py  ->  docs/mockups/reduction_mockup_v1.html
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / "reduction" / "templates"
OUT = Path(__file__).with_name("reduction_mockup_v1.html")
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
def pills(name: str, opts: list[tuple[str, str, str]], on: str) -> str:
    b = "".join(f'<button type="button" class="norm-pill{" active" if v == on else ""}" data-v="{v}" '
                f'title="{t}">{lab}</button>' for v, lab, t in opts)
    return f'<div class="norm-pills sp-pills" data-name="{name}">{b}</div>'


SP_SETUP = f"""
  <div id="tab-sp-setup" class="tab-panel">
   <div class="sp-steps"><b>SAXSpoint 700 reduction</b>, the steps of SAXSanalysis in order:
     <b>1</b> Files · <b>2</b> Geometry · <b>3</b> Beam centre · <b>4</b> Frames · <b>5</b> Masks ·
     <b>6</b> Normalisation · <b>7</b> Integration · <b>8</b> Combine · <b>9</b> Output.
     Values marked <span class="tagsrc">from the file</span> are read from each SAXSdrive file;
     <span class="tagsrc todo">to confirm</span> means its place in the file is still to be checked on a real file.</div>
   <div class="sp-wrap"><div style="display:flex;flex-direction:column;gap:18px">

    <div class="card"><div class="card-hd"><span class="stepno">1</span>Files</div>
      <div class="fg">
        <label>Data folder</label><div class="cell"><div class="ir"><input value="{PROJECT}/2D/SAXS"><button class="btn btn-ghost btn-sm">Browse…</button></div>
          <span class="fnote">Where the reactor copies the SAXSdrive files (Instruments → 3, data files). For a manual run, any experiment folder.</span></div>
        <label>Files</label><div class="cell"><div class="ir"><input value="*.h5z, *.h5, *.nxs"></div>
          <span class="fnote">.h5z is SAXSdrive's zip container around the HDF5 file (SAXSanalysis p. 6): unpacked to a temporary copy, the original is never changed.</span></div>
        <label>Experiment protocol</label><div class="cell"><div class="ir"><input value="(found in the experiment folder)"></div>
          <span class="fnote">Sample names and settings SAXSdrive keeps outside the file name (well-plate runs: only the position is in the name).</span></div>
        <label>Detector</label><div class="cell"><span class="fromfile">EIGER2 R 1M · 1028 × 1062 px · 75 µm</span><span class="tagsrc todo">to confirm</span></div>
        <label>Acquisition</label><div class="cell"><span class="fromfile">Frame mode · 10 frames × 30 s</span><span class="tagsrc">from the file</span>
          <span class="fnote">Frame, Integrative, Gapless or Panorama, as set in the Automatic Experiment.</span></div>
      </div></div>

    <div class="card"><div class="card-hd"><span class="stepno">2</span>Geometry and source</div>
      <div class="fg">
        <label>X-ray source</label><div class="cell"><span class="fromfile">Cu Kα · λ = 0.15418 nm (8.04 keV)</span><span class="tagsrc">from the file</span>
          <span class="fnote">Primux 100 micro, Cu or Mo (dual source): the wavelength is taken per file.</span></div>
        <label>Geometry from</label><div class="cell">{pills('geom', [('file','The file (SAXSdrive)','Distance, beam centre and detector position from the NeXus transformations'),
            ('poni','Calibration per distance (.poni)','A pyFAI calibration from a standard at each distance'),('fit','Beamline parameter fit','SAXSanalysis 6.2.7: fit the setup from the rings of a standard')], 'file')}
          <div class="sp-sub" data-for="geom" data-v="poni"><table class="sp-tbl"><tr><th>Distance</th><th>Calibration</th><th>Mask</th></tr>
            <tr><td>SAXS (max)</td><td class="mono">poni/SP700_SAXS_1100mm.poni</td><td class="mono">poni/SP700_mask.edf</td></tr>
            <tr><td>MAXS</td><td class="mono">poni/SP700_MAXS_560mm.poni</td><td class="mono">poni/SP700_mask.edf</td></tr>
            <tr><td>WAXS (min)</td><td class="mono">poni/SP700_WAXS_117mm.poni</td><td class="mono">poni/SP700_mask.edf</td></tr></table>
            <label style="display:inline-flex;gap:6px;margin-top:8px;font-weight:500;color:var(--txt)"><input type="checkbox" checked> Interpolate between calibrated distances (SAXSanalysis 6.2.7)</label></div>
          <div class="sp-sub" data-for="geom" data-v="fit"><div class="ir"><select><option>Silver behenate (AgBeh)</option><option>LaB₆</option><option>Glassy carbon</option></select>
            <button class="btn btn-ghost btn-sm">Open in Calibration app</button></div>
            <span class="fnote">Fit at the distance used for samples, or at two distances and interpolate.</span></div></div>
        <label>Distance (SDD)</label><div class="cell"><span class="fromfile">1100.0 mm · detector height 0 · sideways 0</span><span class="tagsrc">from the file</span></div>
        <label>Detector tilt</label><div class="cell"><span class="fromfile">polar 0° · azimuthal 0°</span><span class="tagsrc todo">to confirm</span>
          <span class="fnote">From the NeXus coordinate transformations (SAXSanalysis 2.2).</span></div>
      </div></div>

    <div class="card"><div class="card-hd"><span class="stepno">3</span>Beam centre (zero point)</div>
      <div class="fg">
        <label>Beam centre from</label><div class="cell">{pills('zero', [('file','The file','SAXSdrive determines the primary-beam position each shot (semi-transparent beamstop)'),
            ('moments','By moments','SAXSanalysis 6.2.4.2: first moment in a box around the beam'),('manual','Manual','SAXSanalysis 6.2.4.1: type or click the position')], 'file')}
          <div class="sp-sub on" data-for="zero" data-v="file"><span class="fromfile">x 512.4 px · y 530.8 px</span><span class="tagsrc">from the file</span></div>
          <div class="sp-sub" data-for="zero" data-v="moments"><div class="ir"><span class="hint">box around the beam ±</span><input type="number" value="12" style="width:80px"><span class="hint">px, on the first frame of each file</span></div></div>
          <div class="sp-sub" data-for="zero" data-v="manual"><div class="ir"><span class="hint">x</span><input type="number" value="512.4" style="width:100px"><span class="hint">y</span><input type="number" value="530.8" style="width:100px"><span class="hint">px</span></div></div></div>
        <label>Align image to beam</label><div class="cell"><label style="display:inline-flex;gap:6px;font-weight:500;color:var(--txt)"><input type="checkbox"> Fit and correct the image rotation (line-shaped beam, SAXSanalysis 6.2.1)</label></div>
      </div></div>

    <div class="card"><div class="card-hd"><span class="stepno">4</span>Frames</div>
      <div class="fg">
        <label>Combine frames</label><div class="cell">{pills('frames', [('mean','Average all','SAXSanalysis frame averager'),('sel','Average selected','Only some frames, e.g. when the sample changed'),
            ('median','Average + median','Average, then a median over N frames (rejects spikes)')], 'mean')}
          <div class="sp-sub" data-for="frames" data-v="sel"><div class="ir"><span class="hint">frames</span><input value="1-8" style="width:120px"><span class="hint">(1 = first)</span></div></div>
          <div class="sp-sub" data-for="frames" data-v="median"><div class="ir"><span class="hint">median over</span><input type="number" value="3" style="width:80px"><span class="hint">frames</span></div></div></div>
        <label>Reject outlier frames</label><div class="cell"><div class="ir"><input type="checkbox" checked style="flex:none"><span class="hint">a frame whose total counts differ from the median by more than</span><input type="number" value="5" style="width:70px"><span class="hint">σ (bubbles, beam drops)</span></div></div>
        <label>One 1D per frame</label><div class="cell"><label style="display:inline-flex;gap:6px;font-weight:500;color:var(--txt)"><input type="checkbox"> Also write each frame as its own .dat (time series)</label></div>
        <label>Error bars</label><div class="cell"><span class="fnote">From the spread between frames when there are 5 or more (the manual's advice), else Poisson.</span></div>
      </div></div>

    <div class="card"><div class="card-hd"><span class="stepno">5</span>Masks</div>
      <div class="fg">
        <label>Applied</label><div class="cell"><div class="sp-chk">
          <label><input type="checkbox" checked data-ov="gaps"> Detector module gaps</label>
          <label><input type="checkbox" checked> Dead and hot pixels (detector pixel mask from the file)</label>
          <label><input type="checkbox" checked data-ov="bs"> Beamstop shadow</label>
          <label><input type="checkbox"> Region mask file</label>
          <label><input type="checkbox"> Threshold</label></div></div>
        <label>Region mask file</label><div class="cell"><div class="ir"><input value="poni/SP700_mask.edf"><button class="btn btn-ghost btn-sm">Browse…</button></div>
          <span class="fnote">Boxes, pies and polygons as in SAXSanalysis 6.2.5.1; draw it once in the Calibration app.</span></div>
        <label>Threshold</label><div class="cell"><div class="ir"><span class="hint">keep</span><input type="number" value="0" style="width:90px"><span class="hint">&lt; I &lt;</span><input type="number" value="1e7" style="width:110px"><span class="hint">counts (6.2.5.2)</span></div></div>
      </div></div>

    <div class="card"><div class="card-hd"><span class="stepno">6</span>Normalisation (SAXSanalysis 8.1)</div>
      <div class="fg">
        <label>Divide by</label><div class="cell"><div class="sp-chk">
          <label><input type="checkbox" checked> I₀ primary beam <span class="tagsrc">from the file</span></label>
          <label><input type="checkbox" checked> Transmission T <span class="tagsrc">from the file</span></label>
          <label><input type="checkbox" checked> Solid angle ΔΩ</label>
          <label><input type="checkbox" checked> Exposure time t</label></div>
          <div class="sp-eq">I<sub>norm</sub>(q) = I<sub>measured</sub>(q) / (I₀ · T · ΔΩ · t)</div>
          <span class="fnote">Done before background subtraction (as SAXSanalysis), so sample and background are on the same scale.</span></div>
        <label>Absolute scale</label><div class="cell">{pills('abs', [('none','Relative','Stop after the line above (comparable between runs)'),
            ('vol','Volume (cm⁻¹)','÷ sample thickness: dΣ/dΩ per illuminated volume'),('mass','Mass (cm²/g)','÷ effective thickness from T and µ, and density')], 'vol')}
          <div class="sp-sub on" data-for="abs" data-v="vol"><div class="ir"><span class="hint">thickness t<sub>s</sub></span><input type="number" value="1.0" style="width:90px"><span class="hint">mm (capillary diameter)</span></div></div>
          <div class="sp-sub" data-for="abs" data-v="mass"><div class="ir"><span class="hint">compound</span><input value="C2H4" style="width:110px"><span class="hint">density</span><input type="number" value="0.92" style="width:80px"><span class="hint">g/cm³ · µ from xraydb at the file's energy</span></div></div></div>
        <label>Polarisation</label><div class="cell"><div class="ir"><select><option>None (lab source, unpolarised)</option><option>Factor…</option></select></div></div>
      </div></div>

    <div class="card"><div class="card-hd"><span class="stepno">7</span>Integration (Q transformation and data reduction)</div>
      <div class="fg">
        <label>Mode</label><div class="cell">{pills('red', [('radial','Radial I(q)','Full azimuthal average (the default)'),('azim','Azimuthal I(χ)','Intensity against angle, e.g. orientation'),
            ('vert','Vertical cut','GISAXS / line cut'),('horz','Horizontal cut','GISAXS / line cut')], 'radial')}
          <span class="fnote">The four reduction modes of SAXSanalysis 6.2.6. Only Radial feeds the closed loop.</span></div>
        <label>q unit and bins</label><div class="cell"><div class="ir"><select style="width:140px"><option>q (nm⁻¹)</option><option>q (Å⁻¹)</option><option>2θ (°)</option></select>
          <input type="number" value="1000" style="width:100px"><span class="hint">bins</span><select style="width:150px"><option>linear</option><option>logarithmic</option></select></div>
          <span class="fnote">nm⁻¹ matches the beamline .dat files (and Average, Analysis).</span></div>
        <label>q range</label><div class="cell"><div class="ir"><span class="hint">from</span><input placeholder="auto" style="width:110px"><span class="hint">to</span><input placeholder="auto" style="width:110px"><span class="hint">nm⁻¹ (Clip axis 1D)</span></div></div>
        <label>Azimuth range</label><div class="cell"><div class="ir"><span class="hint">from</span><input placeholder="all" style="width:110px"><span class="hint">to</span><input placeholder="all" style="width:110px"><span class="hint">°</span></div></div>
        <label>Error model</label><div class="cell"><div class="ir"><select><option>From frames, else Poisson</option><option>Poisson</option><option>Azimuthal</option></select></div></div>
        <label>Rebin after</label><div class="cell"><div class="ir"><select><option>No</option><option>Binning 1D (fewer points)</option><option>Resampling 1D (new q grid)</option></select></div></div>
      </div></div>

    <div class="card"><div class="card-hd"><span class="stepno">8</span>Combine (gapless, panorama, distances, sources)</div>
      <div class="fg">
        <label>Gapless pairs</label><div class="cell"><label style="display:inline-flex;gap:6px;font-weight:500;color:var(--txt)"><input type="checkbox" checked> Integrate the two shifted shots together, so the detector gaps are filled</label></div>
        <label>Panorama</label><div class="cell"><label style="display:inline-flex;gap:6px;font-weight:500;color:var(--txt)"><input type="checkbox" checked> Integrate all detector positions (up to 9) into one profile</label>
          <span class="fnote">Done in one step with each position's own geometry (pyFAI MultiGeometry), not by stitching images (SAXSanalysis Binning 2D combiner).</span></div>
        <label>Several distances</label><div class="cell">{pills('merge', [('merged','Merged only','One .dat from all distances'),('both','Merged + each distance','Also keep each distance as its own .dat'),('each','Each distance only','No merge')], 'both')}
          <div class="ir" style="margin-top:8px"><span class="hint">weights</span><select style="width:330px"><option>By counts, 1/σ² (SAXSanalysis 8.4)</option></select></div>
          <div class="ir" style="margin-top:6px"><span class="hint">check the overlap: scale differs by more than</span><input type="number" value="10" style="width:70px"><span class="hint">% → flag "Needs review", never rescaled silently</span></div></div>
        <label>Cu and Mo</label><div class="cell"><div class="ir"><select><option>Keep separate (one .dat per source)</option><option>Merge on q</option></select></div></div>
        <label>SAXS + WAXS module</label><div class="cell"><label style="display:inline-flex;gap:6px;font-weight:500;color:var(--txt)"><input type="checkbox"> Merge a simultaneous WAXS-module image with the SAXS detector (SAXSanalysis 6.1.18)</label></div>
      </div></div>

    <div class="card"><div class="card-hd"><span class="stepno">9</span>Output</div>
      <div class="fg">
        <label>1D files</label><div class="cell"><span class="fromfile">{PROJECT}/1D/SAXS/Reduction/</span>
          <span class="fnote">The same .dat as the beamline: q, I, σ columns + the metadata footer. Names keep <code>&lt;recipe_id&gt;_&lt;keyword&gt;</code>, so Average and Background pair them.</span></div>
        <label>Example name</label><div class="cell"><span class="fromfile">Run6_r021_sample_SAXS_merged.dat · Run6_r021_sample_SAXS_1100mm.dat</span><span class="tagsrc todo">to confirm</span></div>
        <label>Corrections record</label><div class="cell"><span class="fnote">I₀, T, thickness, distance, source, frames used and rejected go to the manifest, as for the beamline.</span></div>
        <label>Also export</label><div class="cell"><div class="sp-chk">
          <label><input type="checkbox"> 2D q-map (.dat, 4 columns)</label><label><input type="checkbox"> PDH (SAXSquant, GIFT)</label>
          <label><input type="checkbox"> ATSAS</label><label><input type="checkbox"> NeXus (.h5)</label></div>
          <span class="fnote">The export formats of SAXSanalysis 6.1.15, for use outside the platform.</span></div>
      </div></div>

    <div class="card"><div class="card-hd">Where the other SAXSanalysis tools live</div>
      <table class="sp-tbl">
        <tr><th>SAXSanalysis</th><th>On this platform</th></tr>
        <tr><td>Align, frame averager, Q transformation, zero point, masking, data reduction, beamline parameter fit, absolute intensities, binning, clip, resampling, SAXS WAXS merge, multi-distance merge, exports</td><td><b>Here</b>, steps 1 to 9</td></tr>
        <tr><td>Background assignment and subtraction, Multi sub</td><td>Background app (5104)</td></tr>
        <tr><td>Guinier, Porod, Porod volume, invariant, molecular weight, specific surface, size distribution, concentration</td><td>Analysis app (5106), Analyser (5107)</td></tr>
        <tr><td>Formula 1D / 2D, range parameters, parameter table</td><td>Analysis app; the Assistant can compute any formula</td></tr>
        <tr><td>Desmear, prepare length / width profile (line collimation)</td><td>Later (the SAXSpoint 700 is point collimation)</td></tr>
        <tr><td>Export Born Again (GISAXS)</td><td>Later</td></tr>
        <tr><td>Run external command</td><td>Not needed: the platform is the pipeline</td></tr>
      </table></div>

    <div class="card"><div class="card-hd">Save or load these settings</div>
      <div class="btn-grp"><button class="btn btn-primary">Save to config.yml (saxspoint: section)</button><button class="btn btn-ghost">Load from YAML</button>
        <button class="btn btn-ghost">Test on one file</button></div>
      <span class="fnote" style="display:block;margin-top:8px">Saved next to the beamline settings in the project's config.yml, so one project can hold both.</span></div>

   </div><div class="sp-side">
    <div class="card"><div class="card-hd">Preview · one file</div>
      <div class="ir" style="margin-bottom:8px"><select id="spFile" onchange="spDraw()" style="flex:1">
        <option value="0">Run6_r021_sample · SAXS 1100 mm</option><option value="1">Run6_r021_sample · MAXS 560 mm</option>
        <option value="2">Run6_r021_sample · WAXS 117 mm</option><option value="3">Run6_r021_bkg · SAXS 1100 mm</option></select></div>
      <canvas id="spImg" class="sp-cv" width="400" height="412"></canvas>
      <div class="sp-legend"><i style="background:#fff;opacity:.5"></i>module gaps<i style="background:#e11d48"></i>beam centre<i style="background:#38bdf8"></i>q rings (nm⁻¹)</div>
      <div class="fnote" style="margin-top:4px">Simulated EIGER2 R 1M image (log scale). The real file will replace it.</div></div>
    <div class="card"><div class="card-hd">1D preview</div>
      <canvas id="sp1d" class="sp-cv" width="400" height="260" style="background:var(--surface)"></canvas>
      <div class="sp-legend"><i style="background:#2563eb"></i>SAXS<i style="background:#16a34a"></i>MAXS<i style="background:#d97706"></i>WAXS<i style="background:#e11d48"></i>merged (×0.3 for clarity)</div></div>
   </div></div>
  </div>
"""

SP_RUN = f"""
  <div id="tab-sp-run" class="tab-panel">
    <div class="card"><div class="card-hd">Controls</div>
      <div id="run-bar"><button class="btn btn-primary" onclick="spRun()"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-start"/></svg> Run now</button>
        <span id="spBadge" class="badge b-green">Ready</span><div class="vdiv"></div>
        <div class="tog-wrap"><label class="tog"><input type="checkbox" id="spMon" onchange="spMonitor()"><span class="tog-sl"></span></label>
          <span style="font-weight:600;">Watch for new files</span></div>
        <div class="inline"><span class="hint">every</span><input type="number" value="10" style="width:60px;padding:5px 8px"><span class="hint">seconds</span></div>
        <div class="vdiv"></div><label class="inline" style="gap:6px"><input type="checkbox"><span class="hint">Reprocess existing files</span></label>
        <label class="inline" style="gap:6px"><input type="checkbox" checked><span class="hint">Wait for all distances of a measurement before merging</span></label></div></div>
    <div class="sp-wrap"><div style="display:flex;flex-direction:column;gap:18px">
      <div class="card"><div class="card-hd">Files</div>
        <table class="sp-tbl" id="spFiles"><tr><th>File</th><th>Recipe · role</th><th>Distance</th><th>Frames</th><th>I₀</th><th>T</th><th>Status</th></tr></table>
        <span class="fnote" style="display:block;margin-top:6px">A measurement at several distances is merged once all its files are here (or after the wait time, then flagged).</span></div>
      <div class="card" style="flex:1;display:flex;flex-direction:column"><div class="card-hd" style="margin-bottom:10px">Live log</div>
        <div id="spLog" style="font-family:var(--mono);font-size:13px;line-height:1.6;max-height:260px;overflow:auto">Waiting for run…</div></div>
    </div><div class="sp-side">
      <div class="card"><div class="card-hd">Last reduced</div><canvas id="spLast" class="sp-cv" width="400" height="260" style="background:var(--surface)"></canvas>
        <div class="fnote" id="spLastNote" style="margin-top:6px">—</div></div>
      <div class="card"><div class="card-hd">Corrections used</div><table class="sp-tbl" id="spCorr"><tr><td>—</td></tr></table></div>
    </div></div>
  </div>
"""

JS = r"""
<script>
/* mockup only: instrument + tab switching, simulated SAXSpoint image, 1D and run */
var INST='bl', TAB='setup';
function pickInst(i){INST=i; document.querySelectorAll('#sidebar .nav-btn').forEach(function(b){b.classList.toggle('active',b.dataset.inst===i);});
  document.getElementById('instNote').textContent = i==='bl'?'SSRL BL 1-5':'SAXSpoint 700'; show();}
function pickTab(t){TAB=t; document.querySelectorAll('.toptab').forEach(function(b){b.classList.toggle('active',b.dataset.t===t);}); show();}
function show(){var id=INST==='bl'?('tab-'+TAB):('tab-sp-'+TAB);
  document.querySelectorAll('.tab-panel').forEach(function(p){p.classList.toggle('active',p.id===id);});
  if(INST==='sp'){spDraw();}}
window.switchTab=function(n){pickTab(n);};
document.querySelectorAll('.sp-pills').forEach(function(g){g.querySelectorAll('.norm-pill').forEach(function(b){b.onclick=function(){
  g.querySelectorAll('.norm-pill').forEach(function(x){x.classList.toggle('active',x===b);});
  document.querySelectorAll('.sp-sub[data-for="'+g.dataset.name+'"]').forEach(function(s){s.classList.toggle('on',s.dataset.v===b.dataset.v);});};});
  var a=g.querySelector('.active'); if(a) a.onclick();});
document.querySelectorAll('[data-ov]').forEach(function(c){c.onchange=spDraw;});

/* sphere form factor, polydisperse-ish, plus a small structure peak and background */
function Iq(q,bkg){var R=4.0, s=0; for(var k=-2;k<=2;k++){var r=R*(1+0.06*k), x=q*r, f=x<1e-4?1:3*(Math.sin(x)-x*Math.cos(x))/(x*x*x); s+=Math.exp(-k*k/2)*f*f*Math.pow(r/R,6);}
  return (bkg?0:2000*s/2.5) + 0.4 + 0.02/Math.pow(q,2);}
var SDD=[{n:'SAXS',L:1100,c:'#2563eb'},{n:'MAXS',L:560,c:'#16a34a'},{n:'WAXS',L:117,c:'#d97706'}], LAM=0.15418, PX=0.075;
function qAt(rpx,L){var th=Math.atan(rpx*PX/L)/2; return 4*Math.PI*Math.sin(th)/LAM;}
function spDraw(){var cv=document.getElementById('spImg'); if(!cv) return; var g=cv.getContext('2d'), W=cv.width, H=cv.height;
  var sel=+document.getElementById('spFile').value, L=SDD[Math.min(sel,2)].L, bkg=sel===3, sc=1028/W;
  var img=g.createImageData(W,H), cx=W*0.498, cy=H*0.5;
  var gaps=document.querySelector('[data-ov="gaps"]').checked, bs=document.querySelector('[data-ov="bs"]').checked;
  var V=new Float32Array(W*H), lo=1e9, hi=-1e9;
  for(var y=0;y<H;y++)for(var x=0;x<W;x++){var r=Math.hypot(x-cx,y-cy)*sc, q=qAt(Math.max(r,0.5),L), v=Iq(q,bkg)*(0.92+0.16*Math.random());
    if(r<14) v=v*0.002;                       /* semi-transparent beamstop: attenuated direct beam */
    var lv=Math.log10(Math.max(v,1e-3)); V[y*W+x]=lv; if(r>=14){ if(lv<lo)lo=lv; if(lv>hi)hi=lv; }}
  for(var y=0;y<H;y++)for(var x=0;x<W;x++){var r=Math.hypot(x-cx,y-cy)*sc;
    var gap=(Math.abs(y-H/2)<4)||(x%Math.round(W/2)<2&&x>5);   /* module and chip gaps */
    var t=Math.max(0,Math.min(1,(V[y*W+x]-lo)/(hi-lo||1))), i=(y*W+x)*4;
    if(r<14&&bs){img.data[i]=40;img.data[i+1]=40;img.data[i+2]=60;img.data[i+3]=255;continue;}
    if(gap&&gaps){img.data[i]=img.data[i+1]=img.data[i+2]=230;img.data[i+3]=120;continue;}
    img.data[i]=255*Math.min(1,t*1.6); img.data[i+1]=255*Math.max(0,t*1.4-0.4); img.data[i+2]=255*Math.max(0,t*2-1.5)+40*(1-t); img.data[i+3]=255;}
  g.putImageData(img,0,0);
  g.strokeStyle='#38bdf8'; g.fillStyle='#38bdf8'; g.font='12px system-ui'; g.lineWidth=1;
  [0.5,1,2,5,10,20].forEach(function(qq){var th=2*Math.asin(qq*LAM/(4*Math.PI)), rp=L*Math.tan(th)/PX/sc; if(rp<W*0.7&&rp>12){g.beginPath();g.arc(cx,cy,rp,0,2*Math.PI);g.stroke();g.fillText(qq,cx+rp*0.71+2,cy-rp*0.71);}});
  g.strokeStyle='#e11d48'; g.lineWidth=2; g.beginPath(); g.moveTo(cx-7,cy); g.lineTo(cx+7,cy); g.moveTo(cx,cy-7); g.lineTo(cx,cy+7); g.stroke();
  plot1d('sp1d', true);}
function curve(L){var out=[], rmax=Math.hypot(514,531); for(var r=14;r<rmax;r*=1.03){var q=qAt(r,L); out.push([q,Iq(q)*(1+0.03*(Math.random()-0.5))]);} return out;}
function plot1d(id, all, only){var cv=document.getElementById(id); if(!cv) return; var g=cv.getContext('2d'), W=cv.width, H=cv.height, m={l:44,r:10,t:10,b:28};
  g.clearRect(0,0,W,H); var X=function(q){return m.l+(Math.log10(q)+1.7)/(1.7+1.6)*(W-m.l-m.r);}, Y=function(v){return m.t+(1-(Math.log10(v)+0.6)/(3.9+0.6))*(H-m.t-m.b);};
  var mut=getComputedStyle(document.body).getPropertyValue('--muted')||'#888'; g.strokeStyle=mut; g.fillStyle=mut; g.font='11px system-ui'; g.globalAlpha=.35;
  [0.02,0.1,1,10,30].forEach(function(q){g.beginPath();g.moveTo(X(q),m.t);g.lineTo(X(q),H-m.b);g.stroke();}); g.globalAlpha=1;
  [0.1,1,10].forEach(function(q){g.fillText(q,X(q)-6,H-12);}); [1,10,100,1000].forEach(function(v){g.fillText(v,6+ (v<10?12:v<100?6:v<1000?0:-4),Y(v)+4);}); g.fillText('q (nm⁻¹)',W-60,H-12); g.save(); g.translate(12,H/2+20); g.rotate(-Math.PI/2); g.fillText('I (cm⁻¹)',0,0); g.restore();
  var line=function(pts,c,w){g.strokeStyle=c; g.lineWidth=w; g.beginPath(); pts.forEach(function(p,i){var x=X(p[0]),y=Y(p[1]); i?g.lineTo(x,y):g.moveTo(x,y);}); g.stroke();};
  var cs=SDD.map(function(s){return curve(s.L);});
  if(all){for(var k=cs.length-1;k>=0;k--) line(cs[k],SDD[k].c,1.4);}   /* short distance first, so each range shows */
  var merged=[].concat.apply([],cs).sort(function(a,b){return a[0]-b[0];});
  var f=all?0.3:1;   /* in the preview the merged curve is shown ×0.3, below the per-distance ones */
  line(merged.filter(function(p,i){return i%3===0;}).map(function(p){return [p[0],p[1]*f];}),'#e11d48',only?2:1.6);}
/* run & monitor simulation */
var FILES=[['SP_Auto_0001_Run6_r021_bkg','Run6_r021 · background','1100 mm'],['SP_Auto_0002_Run6_r021_bkg','Run6_r021 · background','117 mm'],
  ['SP_Auto_0003_Run6_r021_sample','Run6_r021 · sample','1100 mm'],['SP_Auto_0004_Run6_r021_sample','Run6_r021 · sample','560 mm'],['SP_Auto_0005_Run6_r021_sample','Run6_r021 · sample','117 mm']];
var spT=null, spI=0;
function spLog(s){var b=document.getElementById('spLog'); if(b.textContent==='Waiting for run…') b.textContent=''; var d=new Date().toTimeString().slice(0,8); b.innerHTML+='['+d+'] '+s+'<br>'; b.scrollTop=1e9;}
function spRow(i,st){var t=document.getElementById('spFiles'), f=FILES[i], id='spr'+i, r=document.getElementById(id);
  if(!r){r=t.insertRow(-1); r.id=id;}
  r.innerHTML='<td class="mono">'+f[0]+'.h5z</td><td>'+f[1]+'</td><td>'+f[2]+'</td><td>10 / 10</td><td>1.21e7</td><td>'+(f[0].indexOf('bkg')>0?'0.712':'0.648')+'</td><td>'+st+'</td>';}
function spStep(){if(spI>=FILES.length){clearInterval(spT); spT=null; document.getElementById('spBadge').textContent='Ready'; document.getElementById('spBadge').className='badge b-green';
    spLog('✓ Run6_r021_sample: 3 distances merged → Run6_r021_sample_SAXS_merged.dat (overlap scale 1.03, within 10 %)'); return;}
  var f=FILES[spI]; spRow(spI,'<span class="st-run">reducing</span>'); spLog('📥 '+f[0]+'.h5z: unpacked, 10 frames, '+f[2]+', Cu Kα');
  var i=spI; setTimeout(function(){spRow(i,'<span class="st-done">✓ done</span>'); spLog('   frames 10/10 kept · I₀ 1.21e7 · T '+(f[0].indexOf('bkg')>0?'0.712':'0.648')+' · → 1D/SAXS/Reduction/'+f[0].split('_').slice(3).join('_')+'_SAXS_'+f[2].replace(' ','')+'.dat');
    plot1d('spLast',false,true); document.getElementById('spLastNote').textContent=f[0]+' · '+f[2];
    document.getElementById('spCorr').innerHTML='<tr><td>I₀ (primary beam)</td><td class="mono">1.21e7 cps</td></tr><tr><td>Transmission</td><td class="mono">'+(f[0].indexOf('bkg')>0?'0.712':'0.648')+'</td></tr><tr><td>Exposure</td><td class="mono">10 × 30 s</td></tr><tr><td>Thickness</td><td class="mono">1.0 mm</td></tr><tr><td>Distance</td><td class="mono">'+f[2]+'</td></tr><tr><td>Beam centre</td><td class="mono">512.4, 530.8 px (file)</td></tr>';},700);
  spI++;}
function spRun(){if(spT) return; spI=0; document.getElementById('spBadge').textContent='Running…'; document.getElementById('spBadge').className='badge b-orange'; spT=setInterval(spStep,1400); spStep();}
function spMonitor(){if(document.getElementById('spMon').checked){spLog('👁 watching 2D/SAXS for new SAXSdrive files every 10 s'); spRun();} else spLog('watching stopped');}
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
                        "<title>Reduction · instruments (mockup v1)</title>", 1)
    ribbon = ('<div class="mk-ribbon">Mockup v1 · Reduction with an instrument choice · SSRL BL 1-5 is the real page; '
              'SAXSpoint 700 is simulated (no file read, nothing saved)</div>')
    html = html.replace('<body class="swaxs-shell">', '<body class="swaxs-shell">\n' + ribbon, 1)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(html) // 1024} kB)")


if __name__ == "__main__":
    main()
