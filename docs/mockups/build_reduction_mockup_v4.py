"""
docs/mockups/build_reduction_mockup_v4.py: the Reduction app with an instrument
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

v4 (after v3): the real Ni-zeolite experiment (Data_local/SAXSpoint700, inventory by
make_saxspoint_experiment_preview.py): the experiment table (positions x
configurations, Blank as background), SAXSanalysis templates mapped onto the
steps, the SAXSanalysis distance calibrations (+11.8 mm offset), merge and split
(SAXS | WAXS at q = 7 nm-1 by default; q ranges, one curve, by distance, by
source, separate; Mo separate or merged), relative units by default (thickness
used when given), the platform project folder, and an experiment batch.

v3 (after v2): built on the REAL SAXSdrive file layout, from two LaB6 files
(478 mm, 59 mm; previews made by make_saxspoint_preview.py into data/): a card of
every value the reduction reads with its path, the beam and T check on the real
beam images, the stored distance against the LaB6 ring fit (calibration per
distance is the default), detector flags read from the file, a literature card.

v2 (after v1): the steps follow the correction order of Pauw et al. 2017 with
a chain strip (each step on/off, done on 2D or 1D); Poisson error from raw counts,
dead time, dark / flat field, self-absorption, a standards check (water, glassy
carbon), beamstop radius, Phi/T fallback, calibrants AgBeh / Al2O3 / Si, 2D
rebinning, panorama stitched in 2D (coverage, seams, q-map), a comparison with
SAXSanalysis, and in Run & monitor a Manual mode and a reduction report.

Where values sit inside a SAXSdrive file is NOT in the manuals: the mockup shows
them as "from the file" and the real file will fix the paths.

    python docs/mockups/build_reduction_mockup_v4.py  ->  docs/mockups/reduction_mockup_v4.html
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / "reduction" / "templates"
OUT = Path(__file__).with_name("reduction_mockup_v4.html")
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


CSS_EXTRA = r"""
<style>
/* v2: calculation chain, 2D / 1D tags, panorama, report */
.chain{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--border-strong);border-radius:999px;padding:3px 10px 3px 4px;
  font-size:13px;color:var(--txt);background:var(--surface2);cursor:pointer}
.chip .n{width:20px;height:20px;border-radius:50%;background:var(--accent);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700}
.chip.off{opacity:.45}.chip.off .n{background:var(--muted)}
.chip input{margin:0}
.where{font-size:11px;font-weight:700;padding:1px 8px;border-radius:999px;margin-left:8px;letter-spacing:0;text-transform:none;vertical-align:2px;border:1px solid}
.w2d{color:#7c3aed;border-color:#7c3aed}.w1d{color:#0e7490;border-color:#0e7490}.wx{color:var(--muted);border-color:var(--border-strong)}
.lit{font-size:12px;color:var(--muted);font-style:italic}
.seg{flex:none;display:flex;gap:0;border:1px solid var(--border-strong);border-radius:8px;overflow:hidden;width:max-content}
.seg button{border:0;background:transparent;color:var(--txt);padding:5px 12px;font:inherit;font-size:14px;cursor:pointer}
.seg button.on{background:var(--accent);color:#fff}
.rep{font-size:14px}.rep td{padding:4px 6px;border-bottom:1px solid var(--border);vertical-align:top}
.rep td:first-child{white-space:nowrap;color:var(--muted)}
</style>
"""


def where(k: str) -> str:
    lab = {"2d": "on 2D, per pixel", "1d": "on 1D", "x": "scalar: 2D or 1D", "21": "2D → 1D"}[k]
    cls = {"2d": "w2d", "1d": "w1d", "x": "wx", "21": "w2d"}[k]
    return f'<span class="where {cls}">{lab}</span>'


def chk(label: str, on: bool = True, extra: str = "") -> str:
    return (f'<label style="display:inline-flex;gap:6px;font-weight:500;color:var(--txt)">'
            f'<input type="checkbox"{" checked" if on else ""}{extra}> {label}</label>')


def build_setup(pills, PROJECT):
    W = where
    return f"""
  <div id="tab-sp-setup" class="tab-panel">
   <div class="sp-steps"><b>SAXSpoint 700 reduction</b>: the correction order of Pauw et al. (J. Appl. Cryst. 50, 1800, 2017),
     with the tools of SAXSanalysis. Pixel-dependent corrections run <b>on the 2D image</b>; combining and scaling run <b>on 1D</b>.
     <span class="tagsrc">from the file</span> read from each SAXSdrive file · <span class="tagsrc todo">to confirm</span> its place in the file is still to be checked.
     Click a step to jump to it; untick to skip it (a skipped step is written in the report).
     <div class="chain" id="chain"></div></div>
   <div class="sp-wrap"><div style="display:flex;flex-direction:column;gap:18px">

    <div class="card" id="st1"><div class="card-hd"><span class="stepno">1</span>Read the files{W('2d')}</div>
      <div class="fg">
        <label>Data folder</label><div class="cell"><div class="ir"><input value="{PROJECT}/2D/SAXS"><button class="btn btn-ghost btn-sm">Browse…</button></div>
          <span class="fnote">Autonomous: where the reactor copies the SAXSdrive files. Manual: any experiment folder (Run &amp; monitor → Manual).</span></div>
        <label>Files</label><div class="cell"><div class="ir"><input value="*.h5z, *.h5, *.nxs"></div>
          <span class="fnote">.h5z is a zip container around the HDF5 file (SAXSanalysis p. 6): unpacked to a temporary copy, the original is never changed.</span></div>
        <label>Experiment protocol</label><div class="cell"><div class="ir"><input value="(found in the experiment folder)"></div>
          <span class="fnote">Sample names and stage values SAXSdrive keeps outside the file name.</span></div>
        <label>Detector</label><div class="cell"><span class="fromfile">EIGER2 R 1M · 1028 × 1062 px · 75 µm</span><span class="tagsrc todo">to confirm</span></div>
        <label>Acquisition</label><div class="cell"><span class="fromfile">Frame mode · 10 frames × 30 s · beamstop 2 mm</span><span class="tagsrc">from the file</span></div>
      </div><div class="lit">Pauw 2017 "DS": undo storage quirks before any correction.</div></div>

    <div class="card" id="st2"><div class="card-hd"><span class="stepno">2</span>Masks{W('2d')}</div>
      <div class="fg">
        <label>Applied</label><div class="cell"><div class="sp-chk">
          <label><input type="checkbox" checked data-ov="gaps"> Detector module gaps</label>
          <label><input type="checkbox" checked> Dead and hot pixels (detector pixel mask from the file)</label>
          <label><input type="checkbox" checked data-ov="bs"> Beamstop shadow</label>
          <label><input type="checkbox"> Region mask file</label>
          <label><input type="checkbox"> Threshold</label></div></div>
        <label>Beamstop radius</label><div class="cell"><div class="ir"><input type="number" value="1.2" step="0.1" style="width:90px"><span class="hint">mm on the detector (the file gives the beamstop: 1, 2 or 3 mm); enlarge to hide its edge</span></div></div>
        <label>Region mask file</label><div class="cell"><div class="ir"><input value="poni/SP700_mask.edf"><button class="btn btn-ghost btn-sm">Browse…</button></div>
          <span class="fnote">Boxes, pies, polygons (SAXSanalysis 6.2.5.1); draw it once in the Calibration app, or on the stitched panorama.</span></div>
        <label>Threshold</label><div class="cell"><div class="ir"><span class="hint">keep</span><input type="number" value="0" style="width:90px"><span class="hint">&lt; I &lt;</span><input type="number" value="1e7" style="width:110px"><span class="hint">counts (6.2.5.2)</span></div></div>
      </div><div class="lit">Pauw 2017 "MK": masked pixels take part in no later step.</div></div>

    <div class="card" id="st3"><div class="card-hd"><span class="stepno">3</span>Uncertainty and frames{W('2d')}</div>
      <div class="fg">
        <label>Counting error</label><div class="cell"><span class="fromfile">σ² = counts, per pixel, from the raw counts</span>
          <span class="fnote">Computed first and carried through every step (Pauw 2017 "PU": before dead time, dark or flat field change the counts).</span></div>
        <label>Combine frames</label><div class="cell">{pills('frames', [('mean','Average all','SAXSanalysis frame averager'),('sel','Average selected','Only some frames, e.g. when the sample changed'),
            ('median','Average + median','Average, then a median over N frames (rejects spikes)')], 'mean')}
          <div class="sp-sub" data-for="frames" data-v="sel"><div class="ir"><span class="hint">frames</span><input value="1-8" style="width:120px"><span class="hint">(1 = first)</span></div></div>
          <div class="sp-sub" data-for="frames" data-v="median"><div class="ir"><span class="hint">median over</span><input type="number" value="3" style="width:80px"><span class="hint">frames</span></div></div></div>
        <label>Reject outlier frames</label><div class="cell"><div class="ir"><input type="checkbox" checked style="flex:none"><span class="hint">total counts more than</span><input type="number" value="5" style="width:70px"><span class="hint">× MAD from the median (bubbles, beam drops)</span></div></div>
        <label>Final error bar</label><div class="cell"><div class="ir"><select><option>The larger of Poisson and frame spread</option><option>Poisson only</option><option>Frame spread only</option></select></div>
          <span class="fnote">The larger of the two estimates, as Pauw advises; the frame spread needs 5 or more frames (the manual's advice).</span></div>
        <label>Per frame</label><div class="cell">{chk('Also write each frame as its own .dat (time series)', False)}</div>
      </div></div>

    <div class="card" id="st4"><div class="card-hd"><span class="stepno">4</span>Detector corrections{W('2d')}</div>
      <div class="fg">
        <label>Dead time (count rate)</label><div class="cell"><span class="fromfile">done by the detector</span><span class="tagsrc todo">to confirm</span>
          <div style="margin-top:6px">{chk('Apply here only if the file says it was not done', False)}</div>
          <span class="fnote">EIGER detectors correct their count rate themselves; it must never be applied twice.</span></div>
        <label>Dark current</label><div class="cell">{chk('Subtract a dark image', False)}<span class="fnote">Almost zero for a photon-counting detector.</span></div>
        <label>Flat field</label><div class="cell">{chk('Divide by a flat-field image', False)}<span class="fnote">The detector applies its own; off unless the file asks.</span></div>
      </div><div class="lit">Pauw 2017 "DT", "DC", "FL".</div></div>

    <div class="card" id="st5"><div class="card-hd"><span class="stepno">5</span>Geometry, beam centre and q calibration{W('2d')}</div>
      <div class="fg">
        <label>X-ray source</label><div class="cell"><span class="fromfile">Cu Kα · λ = 0.15418 nm (8.04 keV)</span><span class="tagsrc">from the file</span>
          <span class="fnote">Cu or Mo (dual source): the wavelength is taken per file.</span></div>
        <label>Geometry from</label><div class="cell">{pills('geom', [('file','The file (SAXSdrive)','Distance, beam centre and detector position from the NeXus transformations'),
            ('poni','Calibration per distance (.poni)','A pyFAI calibration from a standard at each distance'),('fit','Beamline parameter fit','SAXSanalysis 6.2.7: fit the setup from the rings of a standard')], 'file')}
          <div class="sp-sub" data-for="geom" data-v="poni"><table class="sp-tbl"><tr><th>Distance</th><th>Calibration</th><th>Mask</th></tr>
            <tr><td>SAXS (max)</td><td class="mono">poni/SP700_SAXS_1100mm.poni</td><td class="mono">poni/SP700_mask.edf</td></tr>
            <tr><td>MAXS</td><td class="mono">poni/SP700_MAXS_560mm.poni</td><td class="mono">poni/SP700_mask.edf</td></tr>
            <tr><td>WAXS (min)</td><td class="mono">poni/SP700_WAXS_117mm.poni</td><td class="mono">poni/SP700_mask.edf</td></tr></table>
            <div style="margin-top:8px">{chk('Interpolate between calibrated distances (SAXSanalysis 6.2.7)')}</div></div>
          <div class="sp-sub" data-for="geom" data-v="fit"><div class="ir"><span class="hint">standard</span><select style="width:200px"><option>Silver behenate (AgBeh)</option><option>Corundum (Al₂O₃)</option><option>Silicon (Si)</option></select>
            <span class="hint">points n₀</span><input type="number" value="20" style="width:70px"><span class="hint">opening angle</span><input type="number" value="360" style="width:70px"><span class="hint">°</span></div>
            <div class="ir" style="margin-top:6px"><span class="hint">fit</span>{chk('distance', True)}{chk('meridional angle', False)}<button class="btn btn-ghost btn-sm">Open in Calibration app</button></div>
            <span class="fnote">n = q·n₀ points per ring; fit at the sample distance, or at two distances and interpolate.</span></div></div>
        <label>Distance (SDD)</label><div class="cell"><span class="fromfile">1100.0 mm · detector height 0 · sideways 0</span><span class="tagsrc">from the file</span></div>
        <label>Beam centre</label><div class="cell">{pills('zero', [('file','From the file','SAXSdrive measures the primary-beam position every shot'),
            ('moments','By moments','SAXSanalysis 6.2.4.2: x0 = sum(x I) / sum(I) in a box'),('manual','Manual','SAXSanalysis 6.2.4.1')], 'file')}
          <div class="sp-sub on" data-for="zero" data-v="file"><span class="fromfile">x 512.4 px · y 530.8 px</span><span class="tagsrc">from the file</span></div>
          <div class="sp-sub" data-for="zero" data-v="moments"><div class="ir"><span class="hint">box ±</span><input type="number" value="12" style="width:80px"><span class="hint">px, first frame of each file</span></div></div>
          <div class="sp-sub" data-for="zero" data-v="manual"><div class="ir"><span class="hint">x</span><input type="number" value="512.4" style="width:100px"><span class="hint">y</span><input type="number" value="530.8" style="width:100px"><span class="hint">px</span></div></div></div>
        <label>Tilt and rotation</label><div class="cell"><span class="fromfile">polar 0° · azimuthal 0°</span><span class="tagsrc todo">to confirm</span>
          <div style="margin-top:6px">{chk('Fit the image rotation (line-shaped beam, SAXSanalysis 6.2.1)', False)}</div></div>
        <label>q check</label><div class="cell"><span class="fnote">ISO 17867 needs a calibrated q scale: the AgBeh ring positions are checked against the geometry used, and the result goes in the report.</span></div>
      </div></div>

    <div class="card" id="st6"><div class="card-hd"><span class="stepno">6</span>Normalisation{W('2d')}</div>
      <div class="fg">
        <label>Divide by</label><div class="cell"><div class="sp-chk">
          <label><input type="checkbox" checked> Exposure time t</label>
          <label><input type="checkbox" checked> I₀ primary beam <span class="tagsrc">from the file</span></label>
          <label><input type="checkbox" checked> Transmission T <span class="tagsrc">from the file</span></label>
          <label><input type="checkbox" checked> Solid angle ΔΩ (per pixel)</label></div>
          <div class="sp-eq">I<sub>norm</sub> = I / (t · I₀ · T · ΔΩ) &nbsp; (SAXSanalysis 8.1, partial absolute units)</div></div>
        <label>If the file has no value</label><div class="cell"><div class="ir"><span class="hint">Φ</span><input placeholder="photons/s" style="width:120px"><span class="hint">T</span><input placeholder="0 to 1" style="width:90px"></div>
          <span class="fnote">Used only when the file has none (SAXSanalysis 6.2.9), and flagged in the report.</span></div>
        <label>Self-absorption</label><div class="cell"><div class="ir"><input type="checkbox" checked style="flex:none"><span class="hint">above 2θ =</span><input type="number" value="5" style="width:70px"><span class="hint">°</span>
          <select style="width:170px"><option>flat sample</option><option>capillary (as flat)</option></select></div>
          <span class="fnote">Rays leaving at large angle cross more sample (Pauw "SA", after T). Negligible in SAXS, a few % in WAXS.</span></div>
        <label>Polarisation</label><div class="cell"><div class="ir"><select><option>None (lab Cu source with mirror)</option><option>Factor…</option></select></div></div>
      </div><div class="lit">Pauw 2017 "TI", "FF", "TR", "SA", "SP"; all before integration.</div></div>

    <div class="card" id="st7"><div class="card-hd"><span class="stepno">7</span>Integration{W('21')}</div>
      <div class="fg">
        <label>Rebin the image first</label><div class="cell"><div class="ir"><select style="width:220px"><option>No</option><option>2 × 2</option><option>4 × 4</option></select><span class="hint">SAXSanalysis Binning 2D; for display or very weak data</span></div></div>
        <label>Mode</label><div class="cell">{pills('red', [('radial','Radial I(q)','Full azimuthal average (the default)'),('sect','Sectors I(q)','Parallel and perpendicular to flow or stretch'),
            ('azim','Azimuthal I(χ)','Intensity against angle'),('vert','Vertical cut','GISAXS / line cut'),('horz','Horizontal cut','GISAXS / line cut')], 'radial')}
          <span class="fnote">SAXSanalysis 6.2.6. Only Radial feeds the closed loop.</span></div>
        <label>q unit and bins</label><div class="cell"><div class="ir"><select style="width:140px"><option>q (nm⁻¹)</option><option>q (Å⁻¹)</option><option>2θ (°)</option></select>
          <input type="number" value="1000" style="width:100px"><span class="hint">bins</span><select style="width:150px"><option>linear</option><option>logarithmic</option></select></div>
          <span class="fnote">nm⁻¹ matches the beamline .dat files.</span></div>
        <label>q and azimuth range</label><div class="cell"><div class="ir"><span class="hint">q</span><input placeholder="auto" style="width:90px"><span class="hint">to</span><input placeholder="auto" style="width:90px"><span class="hint">nm⁻¹ · χ</span><input placeholder="all" style="width:80px"><span class="hint">to</span><input placeholder="all" style="width:80px"><span class="hint">°</span></div></div>
        <label>Rebin after</label><div class="cell"><div class="ir"><select><option>No</option><option>Binning 1D (fewer points)</option><option>Resampling 1D (new grid, display only)</option></select></div>
          <span class="fnote">Resampling invents points: never used for fitting.</span></div>
      </div></div>

    <div class="card" id="st8"><div class="card-hd"><span class="stepno">8</span>Combine{W('21')}</div>
      <div class="fg">
        <label>Gapless pairs</label><div class="cell">{chk('Integrate the two shifted shots together (fills the module gaps)')}</div>
        <label>Panorama → 1D</label><div class="cell">{chk('One I(q) from all positions, each with its own geometry (pyFAI MultiGeometry)')}
          <span class="fnote">The 1D always comes from the original tiles, never from the stitched image (no double interpolation).</span></div>
        <label>Panorama → 2D</label><div class="cell">{chk('Stitch the tiles into one image', True, ' id="stitchOn" onchange="panoDraw()"')}
          <div class="sp-chk" style="padding-top:4px"><label><input type="checkbox" checked> stitched image + σ + coverage map</label><label><input type="checkbox" checked> 2D q-map (qx, qy, I, σ)</label><label><input type="checkbox"> cake I(q, χ)</label></div>
          <span class="fnote">Each tile corrected on its own first (steps 2 to 6), placed by its detector position (<span class="tagsrc todo">to confirm</span>), overlaps averaged with 1/σ² weights. A tile's module gaps are filled only where another tile overlaps; combine with Gapless to fill them all.</span>
          <div class="ir" style="margin-top:6px"><span class="hint">seam check: flag when overlaps differ by more than</span><input type="number" value="3" style="width:60px"><span class="hint">σ</span></div></div>
        <label>Several distances</label><div class="cell">{pills('merge', [('merged','Merged only','One .dat from all distances'),('both','Merged + each distance','Also keep each distance'),('each','Each distance only','No merge')], 'both')}
          <div class="ir" style="margin-top:8px"><span class="hint">weights</span><select style="width:330px"><option>By counts, 1/σ² (SAXSanalysis 8.4)</option></select></div>
          <div class="ir" style="margin-top:6px"><span class="hint">overlap check: scale differs by more than</span><input type="number" value="10" style="width:70px"><span class="hint">% → Needs review, never rescaled silently</span></div></div>
        <label>Cu and Mo</label><div class="cell"><div class="ir"><select><option>Keep separate (one .dat per source)</option><option>Merge on q</option></select></div></div>
        <label>WAXS module</label><div class="cell">{chk('Merge a simultaneous WAXS-module image with the SAXS detector (SAXSanalysis 6.1.18)', False)}</div>
      </div></div>

    <div class="card" id="st9"><div class="card-hd"><span class="stepno">9</span>Absolute scale and standards{W('1d')}</div>
      <div class="fg">
        <label>Scale</label><div class="cell">{pills('abs', [('none','Relative','Stop after step 6'),
            ('vol','Volume (cm⁻¹)','÷ thickness: dΣ/dΩ per illuminated volume'),('mass','Mass (cm²/g)','÷ effective thickness from T and µ, and density')], 'vol')}
          <div class="sp-sub on" data-for="abs" data-v="vol"><div class="ir"><span class="hint">thickness t<sub>s</sub></span><input type="number" value="1.0" style="width:90px"><span class="hint">mm (capillary or flow-cell path; per sample in Manual)</span></div></div>
          <div class="sp-sub" data-for="abs" data-v="mass"><div class="ir"><span class="hint">compound</span><input value="C2H4" style="width:110px"><span class="hint">density</span><input type="number" value="0.92" style="width:80px"><span class="hint">g/cm³ · t<sub>eff</sub> = −ln T / µ, µ from xraydb</span></div></div>
          <div class="sp-eq">I<sub>abs</sub> = I<sub>norm</sub> / t<sub>s</sub> &nbsp; (no calibrant needed: I₀ and T are measured every shot)</div></div>
        <label>Check with a standard</label><div class="cell"><div class="ir"><select style="width:260px"><option>Water, 20 °C (≈ 0.0163 cm⁻¹)</option><option>Glassy carbon (certified curve)</option></select>
          <input placeholder="file of the standard" style="flex:1"><button class="btn btn-ghost btn-sm">Check</button></div>
          <span class="fnote">Measured now and then; the ratio to the expected value goes in the report and warns above 5 %.</span></div>
      </div><div class="lit">Pauw 2017 "TH"; done after the merge so every .dat is in cm⁻¹.</div></div>

    <div class="card" id="st10"><div class="card-hd"><span class="stepno">10</span>Output and report{W('1d')}</div>
      <div class="fg">
        <label>1D files</label><div class="cell"><span class="fromfile">{PROJECT}/1D/SAXS/Reduction/</span>
          <span class="fnote">The same .dat as the beamline: q, I, σ + metadata footer; names keep <code>&lt;recipe_id&gt;_&lt;keyword&gt;</code>.</span></div>
        <label>Example name</label><div class="cell"><span class="fromfile">Run6_r021_sample_SAXS_merged.dat · Run6_r021_sample_SAXS_1100mm.dat</span><span class="tagsrc todo">to confirm</span></div>
        <label>Record</label><div class="cell"><span class="fnote">Every value used (I₀, T, t, thickness, distance, λ, beam centre, frames kept and rejected, steps skipped) to the manifest and a reduction report, as ISO 17867 asks the method and settings to be reported.</span></div>
        <label>Also export</label><div class="cell"><div class="sp-chk">
          <label><input type="checkbox"> PDH (SAXSquant, GIFT)</label><label><input type="checkbox"> ATSAS</label><label><input type="checkbox"> NeXus (.h5)</label><label><input type="checkbox"> 2D ASCII (4 columns)</label></div></div>
        <label>Background</label><div class="cell"><span class="fnote">Subtracted next, in the Background app, on 1D: both are already ÷ their own T, so no extra scaling. For dispersions above about 1 vol %, the solvent is scaled by its volume share (Pauw 2017, dispersions).</span></div>
      </div></div>

    <div class="card"><div class="card-hd">Check against SAXSanalysis</div>
      <div class="ir"><input placeholder="SAXSanalysis ASCII export of the same shot (.dat / .csv)" style="flex:1"><button class="btn btn-ghost btn-sm">Browse…</button><button class="btn btn-ghost btn-sm" onclick="cmpDraw()">Compare</button></div>
      <canvas id="spCmp" class="sp-cv" width="600" height="160" style="background:var(--surface);margin-top:8px"></canvas>
      <div class="fnote" id="cmpNote">Ours ÷ SAXSanalysis against q. Within ±2 % over the trusted q range = the reduction agrees.</div></div>

    <div class="card"><div class="card-hd">Where the other SAXSanalysis tools live</div>
      <table class="sp-tbl">
        <tr><th>SAXSanalysis</th><th>On this platform</th></tr>
        <tr><td>Frame averager, masking, zero point, align, Q transformation, data reduction, beamline parameter fit, absolute intensities, binning 1D/2D, clip, resampling, SAXS WAXS merge, Binning 2D combiner (panorama), exports</td><td><b>Here</b>, steps 1 to 10</td></tr>
        <tr><td>Background assignment and subtraction, Multi sub</td><td>Background app (5104)</td></tr>
        <tr><td>Guinier, Porod, Porod volume, invariant, molecular weight, specific surface, size distribution, concentration</td><td>Analysis app (5106), Analyser (5107)</td></tr>
        <tr><td>Formula 1D / 2D, range parameters, parameter table</td><td>Analysis app; the Assistant</td></tr>
        <tr><td>Desmear, length / width profile (line collimation, USAXS)</td><td>Later</td></tr>
        <tr><td>Export Born Again (GISAXS)</td><td>Later</td></tr>
      </table></div>

    <div class="card"><div class="card-hd">Save or load these settings</div>
      <div class="btn-grp"><button class="btn btn-primary">Save to config.yml (saxspoint: section)</button><button class="btn btn-ghost">Load from YAML</button>
        <button class="btn btn-ghost">Test on one file</button></div></div>

   </div><div class="sp-side">
    <div class="card"><div class="card-hd">Preview · one file</div>
      <div class="ir" style="margin-bottom:8px"><select id="spFile" onchange="spDraw()" style="flex:1">
        <option value="0">Run6_r021_sample · SAXS 1100 mm</option><option value="1">Run6_r021_sample · MAXS 560 mm</option>
        <option value="2">Run6_r021_sample · WAXS 117 mm</option><option value="3">Run6_r021_bkg · SAXS 1100 mm</option></select></div>
      <div class="fnote" id="stageNote" style="margin-bottom:6px">After step 2 (masks)</div>
      <canvas id="spImg" class="sp-cv" width="400" height="412"></canvas>
      <div class="sp-legend"><i style="background:#888"></i>masked<i style="background:#e11d48"></i>beam centre<i style="background:#38bdf8"></i>q rings (nm⁻¹)</div></div>
    <div class="card"><div class="card-hd">Panorama · 3 × 3 stitched</div>
      <div class="seg" id="panoSeg"><button class="on" data-m="img" onclick="panoMode('img')">Image</button><button data-m="cov" onclick="panoMode('cov')">Coverage</button><button data-m="seam" onclick="panoMode('seam')">Seams</button></div>
      <canvas id="spPano" class="sp-cv" width="400" height="400" style="margin-top:8px"></canvas>
      <div class="fnote" id="panoNote" style="margin-top:6px">9 positions, about 12 % overlap. Seam check: largest difference 1.1 σ (ok).</div></div>
    <div class="card"><div class="card-hd">1D preview</div>
      <canvas id="sp1d" class="sp-cv" width="400" height="260" style="background:var(--surface)"></canvas>
      <div class="sp-legend"><i style="background:#2563eb"></i>SAXS<i style="background:#16a34a"></i>MAXS<i style="background:#d97706"></i>WAXS<i style="background:#e11d48"></i>merged (×0.3 for clarity)</div></div>
   </div></div>
  </div>
"""


def build_run(PROJECT):
    return f"""
  <div id="tab-sp-run" class="tab-panel">
    <div class="card"><div class="card-hd">Controls</div>
      <div class="ir" style="margin-bottom:12px;flex-wrap:wrap"><span class="hint" style="font-weight:600">Mode</span>
        <div class="seg" id="runSeg"><button class="on" data-m="auto" onclick="runMode('auto')">Autonomous</button><button data-m="man" onclick="runMode('man')">Manual</button></div>
        <span class="hint" id="runHint">Files arrive from the reactor; sample and background are paired by recipe id.</span></div>
      <div id="run-bar"><button class="btn btn-primary" onclick="spRun()"><svg class="ico" aria-hidden="true"><use href="#swaxs-ui-start"/></svg> Run now</button>
        <span id="spBadge" class="badge b-green">Ready</span><div class="vdiv"></div>
        <span class="auto-only" style="display:inline-flex;gap:10px;align-items:center"><div class="tog-wrap"><label class="tog"><input type="checkbox" id="spMon" onchange="spMonitor()"><span class="tog-sl"></span></label>
          <span style="font-weight:600;">Watch for new files</span></div>
        <div class="inline"><span class="hint">every</span><input type="number" value="10" style="width:60px;padding:5px 8px"><span class="hint">seconds</span></div></span>
        <div class="vdiv"></div><label class="inline" style="gap:6px"><input type="checkbox"><span class="hint">Reprocess existing files</span></label>
        <label class="inline" style="gap:6px"><input type="checkbox" checked><span class="hint">Wait for all distances / tiles of a measurement</span></label>
        <button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="showReport()">Reduction report</button></div></div>

    <div class="card man-only" style="display:none"><div class="card-hd">Manual: files, background, thickness</div>
      <table class="sp-tbl"><tr><th>Use</th><th>File</th><th>Sample</th><th>Background</th><th>Thickness (mm)</th></tr>
        <tr><td><input type="checkbox" checked></td><td class="mono">AgBeh_0001.h5z</td><td>AgBeh (q check)</td><td><select><option>none</option></select></td><td><input value="1.0" style="width:70px"></td></tr>
        <tr><td><input type="checkbox" checked></td><td class="mono">Water_20C_0002.h5z</td><td>water (absolute check)</td><td><select><option>EmptyCap_0003</option></select></td><td><input value="1.0" style="width:70px"></td></tr>
        <tr><td><input type="checkbox" checked></td><td class="mono">PdNP_batch7_0004.h5z</td><td>Pd NPs in ODE</td><td><select><option>ODE_cap_0005</option><option>EmptyCap_0003</option></select></td><td><input value="1.0" style="width:70px"></td></tr>
        <tr><td><input type="checkbox" checked></td><td class="mono">Film_A_0006.h5z</td><td>polymer film</td><td><select><option>Empty camera</option><option>Tape ×2</option></select></td><td><input value="0.25" style="width:70px"></td></tr></table>
      <span class="fnote" style="display:block;margin-top:6px">Background types as in SAXSanalysis 7.3.3: solvent-filled capillary, empty cell, tape (same number of layers), or empty camera. Names and thickness can also come from the protocol file.</span></div>

    <div class="sp-wrap"><div style="display:flex;flex-direction:column;gap:18px">
      <div class="card"><div class="card-hd">Files</div>
        <table class="sp-tbl" id="spFiles"><tr><th>File</th><th>Recipe · role</th><th>Distance</th><th>Frames</th><th>I₀</th><th>T</th><th>Status</th></tr></table></div>
      <div class="card" id="repCard" style="display:none"><div class="card-hd">Reduction report · Run6_r021_sample</div><table class="rep" id="repTbl"></table>
        <div class="btn-grp" style="margin-top:8px"><button class="btn btn-ghost btn-sm">Save as PDF</button><button class="btn btn-ghost btn-sm">Save as text</button></div></div>
      <div class="card" style="flex:1;display:flex;flex-direction:column"><div class="card-hd" style="margin-bottom:10px">Live log</div>
        <div id="spLog" style="font-family:var(--mono);font-size:13px;line-height:1.6;max-height:260px;overflow:auto">Waiting for run…</div></div>
    </div><div class="sp-side">
      <div class="card"><div class="card-hd">Last reduced</div><canvas id="spLast" class="sp-cv" width="400" height="260" style="background:var(--surface)"></canvas>
        <div class="fnote" id="spLastNote" style="margin-top:6px">—</div></div>
      <div class="card"><div class="card-hd">Corrections used</div><table class="sp-tbl" id="spCorr"><tr><td>—</td></tr></table></div>
    </div></div>
  </div>
"""


JS_EXTRA = r"""
<script>
/* v2: chain strip, stage note, panorama stitching, comparison, manual mode, report */
var STEPS=[['Read','2D'],['Masks','2D'],['Uncertainty, frames','2D'],['Detector','2D'],['Geometry, q','2D'],['Check T, normalise','2D'],
  ['Integrate','2D→1D'],['Combine','2D→1D'],['Absolute','1D'],['Output','1D']], STAGE=2;
(function(){var c=document.getElementById('chain'); STEPS.forEach(function(s,i){var e=document.createElement('span'); e.className='chip';
  e.innerHTML='<span class="n">'+(i+1)+'</span><input type="checkbox" checked '+(i===0||i===6||i===9?'disabled':'')+'> '+s[0]+' · <b>'+s[1]+'</b>';
  e.querySelector('input').onclick=function(ev){ev.stopPropagation(); e.classList.toggle('off',!this.checked);};
  e.onclick=function(){STAGE=i+1; document.getElementById('st'+(i+1)).scrollIntoView({behavior:'smooth',block:'start'}); spDraw();};
  c.appendChild(e);});})();
var _spDraw1=spDraw;
spDraw=function(){_spDraw1(); var n=document.getElementById('stageNote'); if(n) n.textContent='After step '+STAGE+' ('+STEPS[STAGE-1][0]+')'+(STAGE>=7?': the 1D below is the result':''); panoDraw(); cmpDraw();};
var PANO='img';
function panoMode(m){PANO=m; document.querySelectorAll('#panoSeg button').forEach(function(b){b.classList.toggle('on',b.dataset.m===m);}); panoDraw();}
function panoDraw(){var cv=document.getElementById('spPano'); if(!cv) return; var g=cv.getContext('2d'), W=cv.width, H=cv.height;
  var on=document.getElementById('stitchOn'); if(on&&!on.checked){g.clearRect(0,0,W,H); g.fillStyle='#888'; g.fillText('Stitching off',W/2-30,H/2); return;}
  var tw=W/2.6, th=H/2.6, step=tw*0.88, x0=(W-(tw+2*step))/2, tiles=[];
  for(var j=0;j<3;j++)for(var i=0;i<3;i++) tiles.push([x0+i*step, x0+j*step]);
  var img=g.createImageData(W,H), cx=W/2, cy=H/2, L=1100, sc=(1028*3*0.88)/W;
  for(var y=0;y<H;y++)for(var x=0;x<W;x++){var cov=0; tiles.forEach(function(t){var lx=x-t[0], ly=y-t[1];
      if(lx>=0&&ly>=0&&lx<tw&&ly<th){var gap=Math.abs(ly-th/2)<2||Math.abs(lx-tw/2)<1; if(!gap) cov++;}});
    var k=(y*W+x)*4; if(!cov){img.data[k]=img.data[k+1]=img.data[k+2]=25;img.data[k+3]=255;continue;}
    if(PANO==='cov'){var v=40+cov*50; img.data[k]=v;img.data[k+1]=v;img.data[k+2]=v+20;img.data[k+3]=255;continue;}
    var r=Math.hypot(x-cx,y-cy)*sc, q=qAt(Math.max(r,1),L), lv=Math.log10(Iq(q)*(1+(Math.random()-0.5)*0.3/Math.sqrt(cov))), t=Math.max(0,Math.min(1,(lv+0.4)/3.8));
    if(r<14){img.data[k]=40;img.data[k+1]=40;img.data[k+2]=60;img.data[k+3]=255;continue;}
    img.data[k]=255*Math.min(1,t*1.6); img.data[k+1]=255*Math.max(0,t*1.4-0.4); img.data[k+2]=255*Math.max(0,t*2-1.5)+40*(1-t); img.data[k+3]=255;}
  g.putImageData(img,0,0);
  if(PANO==='seam'){g.setLineDash([4,3]); g.strokeStyle='#38bdf8'; g.lineWidth=1; tiles.forEach(function(t,n){g.strokeRect(t[0]+.5,t[1]+.5,tw,th); g.fillStyle='#38bdf8'; g.fillText(n+1,t[0]+4,t[1]+12);}); g.setLineDash([]);}
  var note=document.getElementById('panoNote'); if(note) note.textContent = PANO==='cov'?'Coverage: brighter = more tiles over that pixel; dark lines = module gaps no other tile covers (use Gapless to fill them).'
     : PANO==='seam'?'Tile outlines. Seam check: overlaps agree within 1.1 σ (flag above 3 σ).':'9 positions, about 12 % overlap, each corrected on its own, averaged with 1/σ² weights.';}
function cmpDraw(){var cv=document.getElementById('spCmp'); if(!cv) return; var g=cv.getContext('2d'), W=cv.width, H=cv.height, m=40;
  g.clearRect(0,0,W,H); var mut=getComputedStyle(document.body).getPropertyValue('--muted')||'#888';
  var X=function(q){return m+(Math.log10(q)+1.7)/3.3*(W-m-10);}, Y=function(r){return H/2-(r-1)/0.06*(H/2-14);};
  g.strokeStyle=mut; g.fillStyle=mut; g.font='11px system-ui'; [0.98,1,1.02].forEach(function(r){g.globalAlpha=r===1?.6:.3; g.beginPath(); g.moveTo(m,Y(r)); g.lineTo(W-10,Y(r)); g.stroke(); g.globalAlpha=1; g.fillText(r.toFixed(2),4,Y(r)+4);});
  [0.1,1,10].forEach(function(q){g.fillText(q,X(q)-6,H-4);});
  g.strokeStyle='#e11d48'; g.lineWidth=1.3; g.beginPath(); for(var q=0.03,i=0;q<25;q*=1.03,i++){var r=1+0.006*Math.sin(q*3)+(Math.random()-0.5)*(q<0.06||q>15?0.04:0.01); i?g.lineTo(X(q),Y(r)):g.moveTo(X(q),Y(r));} g.stroke();}
function runMode(m){document.querySelectorAll('#runSeg button').forEach(function(b){b.classList.toggle('on',b.dataset.m===m);});
  document.querySelectorAll('.man-only').forEach(function(e){e.style.display=m==='man'?'':'none';});
  document.querySelectorAll('.auto-only').forEach(function(e){e.style.display=m==='man'?'none':'inline-flex';});
  document.getElementById('runHint').textContent = m==='man'?'Choose files, their background and thickness; nothing waits for the reactor.':'Files arrive from the reactor; sample and background are paired by recipe id.';}
function showReport(){var c=document.getElementById('repCard'); c.style.display=c.style.display==='none'?'':'none';
  var R=[['Instrument','SAXSpoint 700 · EIGER2 R 1M · Cu Kα λ 0.15418 nm'],['Files','SP_Auto_0003/4/5_Run6_r021_sample.h5z (3 distances)'],
   ['Masks','module gaps · pixel mask (file) · beamstop 1.2 mm · threshold off'],['Frames','10 / 10 kept (outlier test 5 × MAD) · error = max(Poisson, frame spread)'],
   ['Detector','dead time by the detector (file) · dark off · flat field off'],['Geometry','from the file · SDD 1100.0 / 560.0 / 117.0 mm · beam centre 512.4, 530.8 px · AgBeh check 0.2 %'],
   ['Normalisation','÷ t (300 s) · ÷ I₀ (1.21e7 cps) · ÷ T (0.648) · ÷ ΔΩ · self-absorption above 5° (flat) · polarisation none'],
   ['Integration','radial · 1000 bins · nm⁻¹ · pyFAI'],['Combine','3 distances merged, 1/σ² weights · overlap scale 1.03 (within 10 %)'],
   ['Absolute','÷ 1.0 mm → cm⁻¹ · last water check 0.0161 cm⁻¹ (−1.2 %)'],['Skipped','none'],['Output','1D/SAXS/Reduction/Run6_r021_sample_SAXS_merged.dat + each distance'],
   ['Software','platform reduction (pyFAI) · settings saved in config.yml']];
  document.getElementById('repTbl').innerHTML=R.map(function(r){return '<tr><td>'+r[0]+'</td><td>'+r[1]+'</td></tr>';}).join('');}
setTimeout(function(){panoDraw(); cmpDraw();},50);
</script>
"""


SP_SETUP = build_setup(pills, PROJECT)
SP_RUN = build_run(PROJECT)

# ── v3: built on the real SAXSdrive file layout (two LaB6 files, Nov 2026) ───
import json as _json

DATA = Path(__file__).with_name("data") / "saxspoint_preview.json"

REAL_FILE_CARD = """
    <div class="card" id="realCard"><div class="card-hd">Your file: what the reduction reads<span class="where w2d">real SAXSdrive file</span></div>
      <div class="ir" style="margin-bottom:8px"><select id="rfSel" onchange="rfShow()" style="flex:1"></select></div>
      <table class="sp-tbl" id="rfMeta"><tr><td>—</td></tr></table>
      <div class="fnote" style="margin-top:8px">Read from <code>entry/…</code> of the HDF5 inside the .h5z (zip). The same values also appear in
        <code>entry/sample</code> and <code>entry/instrument</code>; the reader uses one place. Text fields are UTF-16 and are decoded.</div>
      <div class="sp-chk" style="margin-top:8px">
        <span class="tagsrc">beam images flipped (stored upside down)</span>
        <span class="tagsrc">mask = pixel_mask ≠ 0 OR data &lt; 0 (2 pixels only in the data)</span>
        <span class="tagsrc todo">attenuator 57: is I₀ already corrected? (check with a SAXSanalysis absolute export)</span>
        <span class="tagsrc todo">thickness 0 in the file: taken from the platform</span></div></div>
"""

BEAM_CHECK = """
        <label>Beam and T check</label><div class="cell">
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-start">
            <div><div class="fnote">empty beam</div><img id="bcD" style="width:120px;border-radius:6px"></div>
            <div><div class="fnote">through sample</div><img id="bcT" style="width:120px;border-radius:6px"></div>
            <div><div class="fnote">T per pixel</div><img id="bcM" style="width:120px;border-radius:6px"></div>
            <table class="sp-tbl" id="bcTbl" style="width:auto;min-width:260px"></table></div>
          <span class="fnote">Run on every file before T is used (both beam images are in each file). Thresholds:
            T spread over the spot &gt; 5 %, file T vs images &gt; 1 %, I₀ change &gt; 3 % from recent files, T between distances of one sample &gt; 2 %.
            A flag sends the measurement to Needs review (never to the Analyser).</span></div>
"""

GEOM_TABLE = """
          <div style="margin-top:10px"><b style="color:var(--txt)">Your files: stored distance vs calibration</b>
          <table class="sp-tbl" id="geoTbl"></table>
          <div style="display:flex;gap:10px;align-items:flex-start;margin-top:8px"><img id="geoRings" style="width:260px;border-radius:6px;display:none">
            <span class="fnote" id="geoNote"></span></div></div>
"""

LIT_CARD = """
    <div class="card"><div class="card-hd">Literature and standards this follows</div>
      <table class="sp-tbl">
        <tr><td>Correction order</td><td>B. R. Pauw et al., The modular small-angle X-ray scattering data correction sequence, <i>J. Appl. Cryst.</i> 50, 1800 (2017)</td></tr>
        <tr><td>Corrections and errors</td><td>B. R. Pauw, Everything SAXS, <i>J. Phys.: Condens. Matter</i> 25, 383201 (2013); this platform's docs/ERROR_PROPAGATION.md</td></tr>
        <tr><td>Integration</td><td>G. Ashiotis et al., The fast azimuthal integration Python library: pyFAI, <i>J. Appl. Cryst.</i> 48, 510 (2015)</td></tr>
        <tr><td>Absolute scale (water)</td><td>D. Orthaber, A. Bergmann, O. Glatter, SAXS experiments on absolute scale with Kratky systems using water as a secondary standard, <i>J. Appl. Cryst.</i> 33, 218 (2000)</td></tr>
        <tr><td>Absolute scale (glassy carbon)</td><td>A. J. Allen et al., NIST SRM 3600, <i>J. Appl. Cryst.</i> 50, 462 (2017)</td></tr>
        <tr><td>q calibration</td><td>AgBeh: T. C. Huang et al., <i>J. Appl. Cryst.</i> 26, 180 (1993); LaB6: NIST SRM 660 series (a = 0.41569 nm)</td></tr>
        <tr><td>Desmearing (line focus, later)</td><td>J. A. Lake, <i>Acta Cryst.</i> 23, 191 (1967)</td></tr>
        <tr><td>Standards</td><td>ISO 17867:2020 particle size by SAXS (method and settings reported); ISO 20804:2022 specific surface; ISO 23484:2023 concentration (both used by SAXSanalysis)</td></tr>
        <tr><td>Vendor</td><td>SAXSanalysis D21IB012EN-H; SAXSpoint 700 Reference Guide D21IB025EN-B; SAXSdrive Command Interface r05</td></tr>
      </table></div>
"""

JS_V3 = r"""
<script>
/* v3: the real files (window.__SP) drive the file card, the beam check, the geometry table and a real 1D */
(function(){var D=window.__SP||[]; var s=document.getElementById('rfSel'); if(!s) return;
  D.forEach(function(r,i){var o=document.createElement('option'); o.value=i; o.textContent=r.name+' ('+r.frames+' frame'+(r.frames>1?'s':'')+')'; s.appendChild(o);});
  var g=document.getElementById('geoTbl');
  g.innerHTML='<tr><th>File</th><th>Stored</th><th>From rings</th><th>Use</th></tr>'+D.map(function(r){
    var f=r.fit?('<b>'+r.fit.L_mm+' mm</b> (LaB6, |Δq| '+r.fit.dq+' nm⁻¹)'):'no LaB6 ring on the detector (q max '+r.qmax.toFixed(1)+' nm⁻¹)';
    var u=r.fit?'<span class="st-rev">calibrate: stored distance '+(((r.fit.L_mm/r.sdd_mm)-1)*100).toFixed(0)+' % off</span>':'<span class="st-run">needs AgBeh at this distance</span>';
    return '<tr><td class="mono">'+r.sdd_mm+' mm file</td><td>'+r.sdd_mm+' mm</td><td>'+f+'</td><td>'+u+'</td></tr>';}).join('');
  var rr=D.filter(function(r){return r.rings;})[0]; if(rr){var im=document.getElementById('geoRings'); im.src=rr.rings; im.style.display='';
    document.getElementById('geoNote').textContent='LaB6 rings (100) to (210): dashed cyan = stored distance '+rr.sdd_mm+' mm, green = fitted '+rr.fit.L_mm+' mm. The fit (centre from the file) is rough; refine distance, centre and tilt with pyFAI-calib2, one .poni per distance.';}
  /* calibration per distance is the default once a stored distance has been seen to be off */
  var p=document.querySelector('.sp-pills[data-name="geom"] .norm-pill[data-v="poni"]'); if(p) p.onclick();
  rfShow();})();
function rfShow(){var D=window.__SP||[]; var r=D[+document.getElementById('rfSel').value]; if(!r) return;
  document.getElementById('rfMeta').innerHTML='<tr><th>Value</th><th>Path</th><th>In this file</th></tr>'+r.meta.map(function(m){return '<tr><td>'+m[0]+'</td><td class="mono">'+m[1]+'</td><td>'+m[2]+'</td></tr>';}).join('');
  ['bcD','bcT','bcM'].forEach(function(id,k){document.getElementById(id).src=[r.beam_direct,r.beam_trans,r.tmap][k];});
  var c=r.check, fl=function(b){return b?'<span class="st-rev">⚠ flag</span>':'<span class="st-done">✓</span>';};
  var dT=Math.abs(c.T_images-c.T_file)/c.T_file;
  document.getElementById('bcTbl').innerHTML=
    '<tr><td>T in the file</td><td>'+c.T_file.toFixed(3)+'</td><td></td></tr>'+
    '<tr><td>T from the two images</td><td>'+c.T_images.toFixed(3)+'</td><td>'+fl(dT>0.01)+'</td></tr>'+
    '<tr><td>T over the beam spot</td><td>'+c.spot_min.toFixed(2)+' to '+c.spot_max.toFixed(2)+' (σ '+c.spread.toFixed(2)+')</td><td>'+fl(c.spread>0.05)+'</td></tr>'+
    '<tr><td>T left / right half</td><td>'+c.left.toFixed(2)+' / '+c.right.toFixed(2)+'</td><td>'+fl(Math.abs(c.left-c.right)>0.05)+'</td></tr>'+
    '<tr><td>I₀ (flux entering)</td><td>'+c.flux_in.toExponential(3)+'</td><td>'+fl(false)+'</td></tr>'+
    '<tr><td>Verdict</td><td colspan="2">'+(c.spread>0.05?'<span class="st-rev">Needs review: beam partly blocked or sample uneven</span>':'<span class="st-done">T can be used</span>')+'</td></tr>';
  var img=document.getElementById('rfImg'); if(img) img.src=r.img; rfPlot(r);}
function rfPlot(r){var cv=document.getElementById('rf1d'); if(!cv) return; var g=cv.getContext('2d'), W=cv.width, H=cv.height, m={l:44,r:10,t:10,b:26};
  g.clearRect(0,0,W,H); var all=[].concat(r.curves.file[1], r.curves.fit?r.curves.fit[1]:[]).filter(function(v){return v>0;});
  var hi=Math.log10(Math.max.apply(null,all)), lo=Math.max(Math.log10(Math.max(1e-3,Math.min.apply(null,all))),hi-2.5), qm=r.qmax;
  var X=function(q){return m.l+q/qm*(W-m.l-m.r);}, Y=function(v){return m.t+(1-(Math.log10(Math.max(v,1e-3))-lo)/(hi-lo||1))*(H-m.t-m.b);};
  var mut=getComputedStyle(document.body).getPropertyValue('--muted')||'#888'; g.font='11px system-ui'; g.fillStyle=mut; g.strokeStyle=mut;
  for(var k=0;k<=4;k++){var q=qm*k/4; g.fillText(q.toFixed(0),X(q)-6,H-8);} g.fillText('q (nm⁻¹)',W-56,H-8);
  r.lab6_q.forEach(function(q){if(q<qm){g.globalAlpha=.5; g.strokeStyle='#e11d48'; g.setLineDash([3,3]); g.beginPath(); g.moveTo(X(q),m.t); g.lineTo(X(q),H-m.b); g.stroke(); g.setLineDash([]); g.globalAlpha=1;}});
  var line=function(c,col,w){g.strokeStyle=col; g.lineWidth=w; g.beginPath(); c[0].forEach(function(q,i){var x=X(q), y=Y(c[1][i]); i?g.lineTo(x,y):g.moveTo(x,y);}); g.stroke();};
  line(r.curves.file,'#94a3b8',1.1); if(r.curves.fit) line(r.curves.fit,'#16a34a',1.4);
  document.getElementById('rf1dNote').innerHTML = r.curves.fit
    ? 'Grey: geometry stored in the file ('+r.sdd_mm+' mm). Green: fitted distance '+r.fit.L_mm+' mm. Red dashes: LaB6 ring positions. Only the green curve lines up.'
    : 'Geometry stored in the file ('+r.sdd_mm+' mm). No LaB6 ring reaches this distance (first at 15.1 nm⁻¹); calibrate with AgBeh.';}
</script>
"""

REAL_SIDE = """
    <div class="card"><div class="card-hd">Your file · image and 1D</div>
      <img id="rfImg" style="width:100%;border-radius:8px">
      <div class="sp-legend">grey = masked (gaps, bad pixels, beamstop arm) · + = beam centre from the file</div>
      <canvas id="rf1d" class="sp-cv" width="400" height="230" style="background:var(--surface);margin-top:8px"></canvas>
      <div class="fnote" id="rf1dNote" style="margin-top:4px"></div></div>
"""


def v3_setup(html: str) -> str:
    """Apply the v3 changes to the v2 SAXSpoint Setup markup."""
    a = '    <div class="card" id="st1">'
    assert a in html
    html = html.replace(a, REAL_FILE_CARD + a, 1)
    a = '<label>Divide by</label><div class="cell"><div class="sp-chk">\n          <label><input type="checkbox" checked> Exposure time t</label>'
    assert a in html
    html = html.replace(a, BEAM_CHECK.strip() + "\n        " + a, 1)
    a = '        <label>Distance (SDD)</label>'
    assert a in html
    html = html.replace(a, '        <label>Your files</label><div class="cell">' + GEOM_TABLE + '</div>\n' + a, 1)
    # step 4: the file says what the detector already did
    a = '<span class="fromfile">done by the detector</span><span class="tagsrc todo">to confirm</span>'
    assert a in html
    html = html.replace(a, '<span class="fromfile">done by the detector (countrate_correction_applied = 1)</span><span class="tagsrc">from the file</span>', 1)
    html = html.replace('<span class="fnote">The detector applies its own; off unless the file asks.</span>',
                        '<span class="fnote">flatfield_applied = 1 in the file: already done, so off.</span>', 1)
    html = html.replace('<span class="fromfile">EIGER2 R 1M · 1028 × 1062 px · 75 µm</span><span class="tagsrc todo">to confirm</span>',
                        '<span class="fromfile">EIGER2 R 1M · 1028 × 1062 px · 75 µm · Si 450 µm</span><span class="tagsrc">from the file</span>', 1)
    html = html.replace('<span class="fromfile">polar 0° · azimuthal 0°</span><span class="tagsrc todo">to confirm</span>',
                        '<span class="fromfile">meridional angle 0.65 mrad</span><span class="tagsrc">from the file</span>', 1)
    html = html.replace('<span class="fromfile">x 512.4 px · y 530.8 px</span><span class="tagsrc">from the file</span>',
                        '<span class="fromfile">x = −x_translation / px, y = −height / px → 509.2, 56.1 px</span><span class="tagsrc">from the file</span>', 1)
    html = html.replace('<span class="fromfile">1100.0 mm · detector height 0 · sideways 0</span><span class="tagsrc">from the file</span>',
                        '<span class="fromfile">instrument/detector/distance (a starting value only)</span><span class="tagsrc todo">calibrate</span>', 1)
    html = html.replace('<span class="fromfile">Frame mode · 10 frames × 30 s · beamstop 2 mm</span>',
                        '<span class="fromfile">frames × 60 s · beamstop 3 mm · point collimation, Kratky block</span>', 1)
    # literature card before "Where the other SAXSanalysis tools live"
    a = '    <div class="card"><div class="card-hd">Where the other SAXSanalysis tools live</div>'
    assert a in html
    html = html.replace(a, LIT_CARD + a, 1)
    # side column: the real file first
    a = '   </div><div class="sp-side">\n    <div class="card"><div class="card-hd">Preview · one file</div>'
    assert a in html
    html = html.replace(a, '   </div><div class="sp-side">' + REAL_SIDE +
                        '\n    <div class="card"><div class="card-hd">Simulated preview (distances, merge)</div>', 1)
    return html

SP_SETUP = v3_setup(SP_SETUP)

# ── v4: the real Ni-zeolite experiment (Data_local/SAXSpoint700) ─────────────
DATA_EXP = Path(__file__).with_name("data") / "saxspoint_experiment.json"
EXP_PATH = "/Users/akmaurya/Desktop/Data_local/SAXSpoint700/Ozge_Anjani/Ni_zeolites_10292026"
PROJ_PATH = "/Users/akmaurya/Desktop/Data_local/SAXSpoint700_project"

EXP_CARD = f"""
    <div class="card" id="expCard"><div class="card-hd">Experiment<span class="where w2d">your SAXSdrive folder</span></div>
      <div class="fg">
        <label>Experiment folder</label><div class="cell"><div class="ir"><input id="expPath" value="{EXP_PATH}"><button class="btn btn-ghost btn-sm">Browse…</button><button class="btn btn-ghost btn-sm">Load</button></div>
          <span class="fnote">Read in place, never copied or changed. Samples come from the protocol when it is there, else from the folder and file names.</span></div>
      </div>
      <table class="sp-tbl" id="expTbl" style="margin-top:8px"></table>
      <div class="fnote" id="expNote" style="margin-top:6px"></div></div>
"""

TEMPLATE_CARD = """
    <div class="card" id="tplCard"><div class="card-hd">Start from a SAXSanalysis template</div>
      <div class="ir"><select id="tplSel" onchange="tplShow()" style="flex:1"></select><button class="btn btn-ghost btn-sm">Apply to the steps below</button></div>
      <table class="sp-tbl" id="tplTbl" style="margin-top:8px"></table>
      <div class="fnote" style="margin-top:6px">Each SAXSanalysis tool and its saved setting, and the step here that does the same. Applying copies the settings; you can change any step afterwards.</div></div>
"""

CAL_FILES = """
          <div style="margin-top:12px"><b style="color:var(--txt)">Calibrations found with the experiment</b>
          <table class="sp-tbl" id="calTbl"></table>
          <span class="fnote" id="calNote"></span></div>
"""

MERGE = """
        <label>Merge and split</label><div class="cell">
          <div class="norm-pills sp-pills" data-name="mrg">
            <button type="button" class="norm-pill active" data-v="split" title="Two files: SAXS below and WAXS above a q you choose">SAXS | WAXS at q</button>
            <button type="button" class="norm-pill" data-v="ranges" title="Several q ranges you give">q ranges</button>
            <button type="button" class="norm-pill" data-v="single" title="One curve over the whole q range">One merged curve</button>
            <button type="button" class="norm-pill" data-v="sdd" title="One file per sample-detector distance">By distance</button>
            <button type="button" class="norm-pill" data-v="source" title="One file per source: all Cu, all Mo">By source</button>
            <button type="button" class="norm-pill" data-v="sep" title="Every configuration on its own, no merge">Separate</button></div>
          <div class="ir" style="margin-top:8px;flex-wrap:wrap">
            <span class="hint mrg-split">split at q =</span><input id="mrgQ" class="mrg-split" type="number" value="7" step="0.5" style="width:80px" oninput="mrgShow()"><span class="hint mrg-split">nm⁻¹ (default 7)</span>
            <span class="hint mrg-ranges" style="display:none">boundaries</span><input id="mrgR" class="mrg-ranges" value="2, 7, 20" style="width:150px;display:none" oninput="mrgShow()"><span class="hint mrg-ranges" style="display:none">nm⁻¹</span>
            <label class="inline" style="gap:6px"><input type="checkbox" id="mrgMo" onchange="mrgShow()"><span class="hint">merge Mo with Cu (else Mo is its own file)</span></label>
            <label class="inline" style="gap:6px"><input type="checkbox" id="mrgEach" checked><span class="hint">also keep each configuration</span></label></div>
          <div class="ir" style="margin-top:6px"><span class="hint">sample for the preview</span><select id="mrgSample" onchange="mrgShow()" style="width:220px"></select></div>
          <canvas id="mrgCv" class="sp-cv" width="640" height="250" style="background:var(--surface);margin-top:8px"></canvas>
          <div class="sp-legend" id="mrgLeg"></div>
          <table class="sp-tbl" id="mrgTbl" style="margin-top:6px"></table>
          <span class="fnote">Curves shown: SAXSanalysis exports of this sample (counts, not normalised, so they do not lie on top of each other). The merge itself uses the normalised curves: weights 1/σ² (SAXSanalysis 8.4), overlap check, Needs review if the scales differ by more than 10 %. Files go to <code>1D/SAXS/Reduction</code> or <code>1D/WAXS/Reduction</code>, so Average, Background, Quality and Analysis treat them as the beamline's SAXS and WAXS.</span></div>
"""

PROJECT_CARD = f"""
    <div class="card" id="projCard"><div class="card-hd">Project folder (the platform layout)</div>
      <div class="fg"><label>Project</label><div class="cell"><div class="ir"><input value="{PROJ_PATH}"></div>
        <span class="fnote">Set as the hub project folder, so every app finds it. The raw SAXSdrive data stay where they are, listed in <code>2D/SAXS/sources.yml</code>; nothing is copied.</span></div></div>
<pre style="font-family:var(--mono);font-size:13px;line-height:1.5;background:var(--surface2);border-radius:8px;padding:10px 12px;margin-top:8px;overflow:auto">SAXSpoint700_project/
├── config.yml                  reduction settings (saxspoint: section)
├── 2D/SAXS/sources.yml         where the raw files are (the experiment folder above)
├── poni/                       one .poni per distance (from AgBeh / LaB6) + masks
│   └── saxsanalysis/           the imported SAXSanalysis calibration files (.xml)
├── 1D/
│   ├── SAXS/Reduction/         FAU_C1_SAXS.dat …   (q below the split)
│   ├── SAXS/Averaged/ Subtracted/ Analysed/ Results/      (the other apps, as now)
│   ├── WAXS/Reduction/         FAU_C1_WAXS.dat, FAU_C1_WAXS_Mo.dat …
│   └── WAXS/…                  same tree
├── manifest.db  manifest.json  every file's corrections and provenance
└── reports/                    one reduction report per sample</pre></div>
"""

BATCH = """
    <div class="card man-only" style="display:none"><div class="card-hd">Experiment batch: Ni zeolites (13 positions × 4 configurations)</div>
      <table class="sp-tbl" id="batchTbl"></table>
      <span class="fnote" style="display:block;margin-top:6px">Background: <b>Blank_C4</b> for every sample (empty holder position), subtracted in the Background app per configuration.
        Relative units unless a thickness is given. Calibrants and tests are not reduced as samples.</span></div>
"""

JS_V4 = r"""
<script>
/* v4: the real experiment (window.__EXP) */
var EXPD=window.__EXP||{samples:[],configs:[]}, CFGK=['SAXS_Cu','WAXS_Cu','XWAXS_Cu','XWAXS_Mo'],
  CFGL={SAXS_Cu:'SAXS · Cu',WAXS_Cu:'WAXS · Cu',XWAXS_Cu:'Extreme WAXS · Cu',XWAXS_Mo:'Extreme WAXS · Mo'},
  CFGC={SAXS_Cu:'#2563eb',WAXS_Cu:'#16a34a',XWAXS_Cu:'#d97706',XWAXS_Mo:'#7c3aed'},
  NOMQ={SAXS_Cu:[0.1,5],WAXS_Cu:[0.1,12],XWAXS_Cu:[1,32],XWAXS_Mo:[2,58]};
function cfgQ(c,k){var r=c&&c.ref; return r&&!r.flag?[r.qmin,r.qmax]:NOMQ[k];}
function v4init(){var t=document.getElementById('expTbl'); if(!t) return;
  var roles={sample:'sample',background:'background',calibrant:'calibrant',test:'test (skip)'};
  t.innerHTML='<tr><th>Position · sample</th><th>Role</th>'+CFGK.map(function(k){return '<th>'+CFGL[k]+'</th>';}).join('')+'</tr>'+
    EXPD.samples.map(function(s){return '<tr><td><b>'+s.name+'</b> '+(s.pos||'')+'</td><td><select style="width:130px">'+Object.keys(roles).map(function(r){return '<option'+(r===s.role?' selected':'')+'>'+roles[r]+'</option>';}).join('')+'</select></td>'+
      CFGK.map(function(k){var c=s.configs[k]; if(!c) return '<td class="muted">'+(s.loose_files.length?s.loose_files.length+' files':'—')+'</td>';
        var ref=c.ref?(c.ref.flag?'<span class="st-rev" title="'+c.ref.flag+'">⚠ ref</span>':'<span class="st-done">ref ✓</span>'):'<span class="muted">no ref</span>';
        return '<td>'+c.tiles+' tiles · '+c.sdd_mm+' mm<br>'+ref+'</td>';}).join('')+'</tr>';}).join('');
  var nref=EXPD.samples.reduce(function(a,s){return a+Object.values(s.configs).filter(function(c){return c.ref;}).length;},0);
  var fl=[]; EXPD.samples.forEach(function(s){Object.keys(s.configs).forEach(function(k){var c=s.configs[k]; if(c.ref&&c.ref.flag) fl.push(s.name+' '+CFGL[k]+': '+c.ref.flag);});});
  document.getElementById('expNote').innerHTML='Every configuration is a 3 × 3 panorama (9 tiles). "ref" = SAXSanalysis 1D export found ('+nref+' of '+EXPD.samples.filter(function(s){return s.role==='sample'||s.role==='background';}).length*4+'), used to check our reduction. '
    +EXPD.averaged_files+' SAXSanalysis averaged files (frames averaged per tile) are in "Processed Arturas Averaged". '
    +'Protocols found: '+EXPD.protocols.map(function(p){return p.file.split('/').pop()+' ('+p.series+' series, '+p.started.slice(0,10)+')';}).join(', ')+'. The protocol of the well-plate run itself is not in the folder, so names and positions come from the folder names.'
    +(fl.length?'<br><span class="st-rev">⚠ '+fl.join('; ')+'</span>':'');
  /* calibrations */
  var c=document.getElementById('calTbl'); if(c){var off=EXPD.calibrations.map(function(x){return x.offset_mm;});
    c.innerHTML='<tr><th>File</th><th>Stored</th><th>Calibrated</th><th>Offset</th></tr>'+EXPD.calibrations.map(function(x){return '<tr><td class="mono">'+x.file+'</td><td>'+x.stored_mm+' mm</td><td><b>'+x.calibrated_mm+' mm</b></td><td>+'+x.offset_mm+' mm</td></tr>';}).join('')+
      '<tr><td class="mono">(SAXS 1598 mm)</td><td>1598 mm</td><td class="st-run">none yet</td><td>+'+(off.reduce(function(a,b){return a+b;},0)/Math.max(1,off.length)).toFixed(1)+' mm if the same offset holds</td></tr>';
    document.getElementById('calNote').innerHTML='The same offset (≈ +11.8 mm) at 59 and 478 mm: the stored distance misses a constant. AgBeh files for the SAXS distances: '+EXPD.agbeh.map(function(a){return a.file+' ('+a.sdd_mm+' mm)';}).join(', ')+'. None is at 1598 mm: calibrate at 1645 and 525 mm and interpolate, then check the offset.';}
  /* templates */
  var ts=document.getElementById('tplSel'); if(ts){EXPD.templates.forEach(function(t,i){var o=document.createElement('option'); o.value=i; o.textContent=t.file; ts.appendChild(o);}); tplShow();}
  /* merge preview */
  var ms=document.getElementById('mrgSample'); if(ms){EXPD.samples.filter(function(s){return s.role!=='test'&&s.role!=='calibrant';}).forEach(function(s){var o=document.createElement('option'); o.value=s.id; o.textContent=s.name+' '+s.pos; ms.appendChild(o);}); ms.value='FAU_C1';}
  document.querySelectorAll('.sp-pills[data-name="mrg"] .norm-pill').forEach(function(b){var f=b.onclick; b.onclick=function(){if(f) f.call(b); mrgShow();};});
  var a=document.querySelector('.sp-pills[data-name="abs"] .norm-pill[data-v="none"]'); if(a) a.onclick();
  mrgShow(); batchShow();}
var TPLMAP={'Frame Averager':['3 Uncertainty and frames',function(s){return 'median over '+(s.MedianFrames||'0')+' frames (0 = plain average)';}],
  'Binning 2D combiner':['8 Combine (panorama 2D)',function(s){return s.NumBinsX+' × '+s.NumBinsY+' bins, '+(s.Average==='False'?'sum':'average')+', automatic merge '+s.AutoMerge+' (here: MultiGeometry for 1D, stitch for 2D)';}],
  'Zero point by moments':['5 Beam centre: by moments',function(s){return 'recalculated per file: '+(s.Recalculate||'');}],
  'Beamline Parameter Fit Applier':['5 Geometry: calibration per distance',function(){return 'the stored → calibrated distances below';}],
  'Masking':['2 Masks',function(s){return 'threshold '+s.MinVal+' to '+s.MaxVal+', beamstop pie and boxes';}],
  'Q Transformation':['5 / 7 q transformation',function(s){return 'type '+(s.TransformationType||'0');}],
  'Data Reduction':['7 Integration',function(s){return 'mode '+(s.ReductionMode==='1'?'radial':s.ReductionMode)+', '+s.NumBinsName+' bins, automatic '+s.AutoBinningName;}],
  'Export ASCII':['10 Output',function(s){return 'prefix "'+(s.Prefix||'')+'", conversion '+(s.ExportConversion||'none')+' (here: platform .dat)';}]};
function tplShow(){var t=EXPD.templates[+document.getElementById('tplSel').value]; if(!t) return;
  document.getElementById('tplTbl').innerHTML='<tr><th>#</th><th>SAXSanalysis tool</th><th>Saved setting</th><th>Here</th></tr>'+t.tools.map(function(x,i){var m=TPLMAP[x.tool]||['—',function(){return '';}];
    return '<tr><td>'+(i+1)+'</td><td>'+x.tool+'</td><td>'+m[1](x.settings)+'</td><td>'+m[0]+'</td></tr>';}).join('')+
    '<tr><td></td><td class="muted">not in the template</td><td class="muted">T check, absolute scale, self-absorption, merge of distances</td><td>6, 9, 8</td></tr>';}
function mrgMode(){var a=document.querySelector('.sp-pills[data-name="mrg"] .active'); return a?a.dataset.v:'split';}
function mrgOutputs(s){var mode=mrgMode(), qs=+document.getElementById('mrgQ').value||7, mo=document.getElementById('mrgMo').checked, id=s.id, K=CFGK.filter(function(k){return s.configs[k];});
  var cu=K.filter(function(k){return k!=='XWAXS_Mo';}), hasMo=K.indexOf('XWAXS_Mo')>=0, out=[];
  var rng=function(ks,lo,hi){var a=Math.max(lo,Math.min.apply(null,ks.map(function(k){return cfgQ(s.configs[k],k)[0];}))), b=Math.min(hi,Math.max.apply(null,ks.map(function(k){return cfgQ(s.configs[k],k)[1];}))); return [a,b];};
  var inr=function(ks,lo,hi){return ks.filter(function(k){var q=cfgQ(s.configs[k],k); return q[1]>lo&&q[0]<hi;});};
  if(mode==='split'){var src=mo?K:cu; var lo=inr(src,0,qs), hi=inr(src,qs,1e9);
    if(lo.length) out.push({f:id+'_SAXS.dat',dir:'1D/SAXS/Reduction',from:lo,q:rng(lo,0,qs)});
    if(hi.length) out.push({f:id+'_WAXS.dat',dir:'1D/WAXS/Reduction',from:hi,q:rng(hi,qs,1e9)});
    if(!mo&&hasMo) out.push({f:id+'_WAXS_Mo.dat',dir:'1D/WAXS/Reduction',from:['XWAXS_Mo'],q:cfgQ(s.configs.XWAXS_Mo,'XWAXS_Mo')});}
  else if(mode==='ranges'){var b=[0].concat(document.getElementById('mrgR').value.split(',').map(Number).filter(function(x){return x>0;})).concat([1e9]); var src2=mo?K:cu;
    for(var i=0;i<b.length-1;i++){var ks=inr(src2,b[i],b[i+1]); if(ks.length) out.push({f:id+'_q'+i+'.dat',dir:b[i+1]<=7?'1D/SAXS/Reduction':'1D/WAXS/Reduction',from:ks,q:rng(ks,b[i],b[i+1])});}
    if(!mo&&hasMo) out.push({f:id+'_WAXS_Mo.dat',dir:'1D/WAXS/Reduction',from:['XWAXS_Mo'],q:cfgQ(s.configs.XWAXS_Mo,'XWAXS_Mo')});}
  else if(mode==='single'){var src3=mo?K:cu; out.push({f:id+'_SWAXS.dat',dir:'1D/SAXS/Reduction',from:src3,q:rng(src3,0,1e9)}); if(!mo&&hasMo) out.push({f:id+'_WAXS_Mo.dat',dir:'1D/WAXS/Reduction',from:['XWAXS_Mo'],q:cfgQ(s.configs.XWAXS_Mo,'XWAXS_Mo')});}
  else if(mode==='sdd'){var by={}; K.forEach(function(k){var d=s.configs[k].sdd_mm+'mm'+(k==='XWAXS_Mo'?'_Mo':''); (by[d]=by[d]||[]).push(k);});
    Object.keys(by).forEach(function(d){out.push({f:id+'_'+d+'.dat',dir:by[d][0]==='SAXS_Cu'?'1D/SAXS/Reduction':'1D/WAXS/Reduction',from:by[d],q:rng(by[d],0,1e9)});});}
  else if(mode==='source'){out.push({f:id+'_Cu.dat',dir:'1D/SAXS/Reduction',from:cu,q:rng(cu,0,1e9)}); if(hasMo) out.push({f:id+'_Mo.dat',dir:'1D/WAXS/Reduction',from:['XWAXS_Mo'],q:cfgQ(s.configs.XWAXS_Mo,'XWAXS_Mo')});}
  else {K.forEach(function(k){out.push({f:id+'_'+k+'.dat',dir:k==='SAXS_Cu'?'1D/SAXS/Reduction':'1D/WAXS/Reduction',from:[k],q:cfgQ(s.configs[k],k)});});}
  return out;}
function mrgShow(){var mode=mrgMode(); document.querySelectorAll('.mrg-split').forEach(function(e){e.style.display=mode==='split'?'':'none';});
  document.querySelectorAll('.mrg-ranges').forEach(function(e){e.style.display=mode==='ranges'?'':'none';});
  var s=EXPD.samples.filter(function(x){return x.id===document.getElementById('mrgSample').value;})[0]; if(!s) return;
  var out=mrgOutputs(s);
  document.getElementById('mrgTbl').innerHTML='<tr><th>Output file</th><th>Folder</th><th>From</th><th>q range (nm⁻¹)</th></tr>'+out.map(function(o){return '<tr><td class="mono">'+o.f+'</td><td class="mono">'+o.dir+'</td><td>'+o.from.map(function(k){return CFGL[k]+' ('+s.configs[k].sdd_mm+' mm)';}).join(' + ')+'</td><td>'+o.q[0].toFixed(2)+' to '+o.q[1].toFixed(1)+'</td></tr>';}).join('');
  var cv=document.getElementById('mrgCv'), g=cv.getContext('2d'), W=cv.width, H=cv.height, m={l:46,r:10,t:10,b:28}; g.clearRect(0,0,W,H);
  var refs=CFGK.filter(function(k){return s.configs[k]&&s.configs[k].ref;}); var all=[]; refs.forEach(function(k){all=all.concat(s.configs[k].ref.I);});
  if(!all.length){g.fillStyle='#888'; g.fillText('No SAXSanalysis export for this sample',W/2-90,H/2); document.getElementById('mrgLeg').innerHTML=''; return;}
  var hi=Math.log10(Math.max.apply(null,all)), lo=Math.max(Math.log10(Math.min.apply(null,all)),hi-7), qlo=-1.1, qhi=Math.log10(70);
  var X=function(q){return m.l+(Math.log10(q)-qlo)/(qhi-qlo)*(W-m.l-m.r);}, Y=function(v){return m.t+(1-(Math.log10(v)-lo)/(hi-lo))*(H-m.t-m.b);};
  var mut=getComputedStyle(document.body).getPropertyValue('--muted')||'#888'; g.font='11px system-ui'; g.fillStyle=mut; g.strokeStyle=mut;
  [0.1,1,10,50].forEach(function(q){g.globalAlpha=.3; g.beginPath(); g.moveTo(X(q),m.t); g.lineTo(X(q),H-m.b); g.stroke(); g.globalAlpha=1; g.fillText(q,X(q)-6,H-10);}); g.fillText('q (nm⁻¹)',W-58,H-10);
  out.forEach(function(o,i){g.fillStyle=i%2?'rgba(148,163,184,.10)':'rgba(37,99,235,.07)'; g.fillRect(X(Math.max(o.q[0],0.08)),m.t,X(o.q[1])-X(Math.max(o.q[0],0.08)),H-m.t-m.b); g.fillStyle=mut; g.fillText(o.f.replace(s.id+'_',''),X(Math.max(o.q[0],0.08))+3,m.t+10+(i%2)*12);});
  refs.forEach(function(k){var r=s.configs[k].ref; g.strokeStyle=CFGC[k]; g.lineWidth=1.3; g.beginPath(); r.q.forEach(function(q,i){var x=X(q),y=Y(Math.max(r.I[i],1e-12)); i?g.lineTo(x,y):g.moveTo(x,y);}); g.stroke();});
  if(mode==='split'){var qs=+document.getElementById('mrgQ').value||7; g.strokeStyle='#e11d48'; g.setLineDash([5,4]); g.lineWidth=1.5; g.beginPath(); g.moveTo(X(qs),m.t); g.lineTo(X(qs),H-m.b); g.stroke(); g.setLineDash([]); g.fillStyle='#e11d48'; g.fillText('q = '+qs,X(qs)+4,H-m.b-6);}
  document.getElementById('mrgLeg').innerHTML=refs.map(function(k){return '<i style="background:'+CFGC[k]+'"></i>'+CFGL[k]+' ('+s.configs[k].sdd_mm+' mm)';}).join('');}
function batchShow(){var t=document.getElementById('batchTbl'); if(!t) return;
  t.innerHTML='<tr><th>Sample</th><th>Role</th><th>Configurations</th><th>Output files (current merge choice)</th><th>Status</th></tr>'+EXPD.samples.map(function(s){
    var outs=(s.role==='sample'||s.role==='background')?mrgOutputs(s).map(function(o){return o.f;}).join(', '):'—';
    return '<tr><td><b>'+s.name+'</b> '+(s.pos||'')+'</td><td>'+s.role+'</td><td>'+Object.keys(s.configs).length+'</td><td class="mono" style="font-size:12px">'+outs+'</td><td>'+(s.role==='test'?'skip':s.role==='calibrant'?'used in step 5':'<span class="muted">waiting</span>')+'</td></tr>';}).join('');}
var _rm=window.runMode; window.runMode=function(m){_rm(m); batchShow();};
v4init();
</script>
"""


def v4_setup(html: str) -> str:
    a = '    <div class="card" id="realCard">'
    assert a in html
    html = html.replace(a, EXP_CARD + TEMPLATE_CARD + a, 1)
    # calibration files under the geometry table
    a = '        <label>Distance (SDD)</label>'
    assert a in html
    html = html.replace(a, '        <label>Calibrations</label><div class="cell">' + CAL_FILES + '</div>\n' + a, 1)
    # merge and split replaces the v2 rows "Several distances" and "Cu and Mo"
    i = html.index('        <label>Several distances</label>'); j = html.index('        <label>WAXS module</label>')
    html = html[:i] + MERGE + "\n" + html[j:]
    # absolute scale: relative by default, thickness used when it is known
    html = html.replace("('none','Relative','Stop after step 6')", "('none','Relative (default)','Stop after step 6: thickness is rarely known for powders')", 1)
    html = html.replace('<span class="hint">mm (capillary or flow-cell path; per sample in Manual)</span>',
                        '<span class="hint">mm; used only when given (here, per sample in Manual, or in the recipe); else the file stays relative</span>', 1)
    # project folder card before "Check against SAXSanalysis"
    a = '    <div class="card"><div class="card-hd">Check against SAXSanalysis</div>'
    assert a in html
    html = html.replace(a, PROJECT_CARD + a, 1)
    html = html.replace('placeholder="SAXSanalysis ASCII export of the same shot (.dat / .csv)"',
                        'value="found with each sample: …_1D_…_merge_1D.dat (see the Experiment table)"', 1)
    return html


def v4_run(html: str) -> str:
    a = '    <div class="card man-only" style="display:none"><div class="card-hd">Manual: files, background, thickness</div>'
    assert a in html
    return html.replace(a, BATCH + a, 1)

SP_SETUP = v4_setup(SP_SETUP)
SP_RUN = v4_run(SP_RUN)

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
    html = html.replace("</head>", CSS + CSS_EXTRA + "</head>", 1)
    sp = DATA.read_text(encoding="utf-8") if DATA.is_file() else "[]"
    ex = DATA_EXP.read_text(encoding="utf-8") if DATA_EXP.is_file() else "{}"
    html = html.replace("</body>", f"<script>window.__SP={sp};window.__EXP={ex};</script>" + JS + JS_EXTRA + JS_V3 + JS_V4 + "</body>", 1)
    html = html.replace("<title>Reduction & Correction · SWAXS</title>",
                        "<title>Reduction · instruments (mockup v4)</title>", 1)
    ribbon = ('<div class="mk-ribbon">Mockup v4 · Reduction with an instrument choice · SSRL BL 1-5 is the real page; '
              'SAXSpoint 700 uses your Ni-zeolite experiment and LaB6 files where marked, the rest is simulated; nothing is saved</div>')
    html = html.replace('<body class="swaxs-shell">', '<body class="swaxs-shell">\n' + ribbon, 1)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(html) // 1024} kB)")


if __name__ == "__main__":
    main()
