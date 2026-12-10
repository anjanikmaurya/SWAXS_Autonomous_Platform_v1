"""
docs/mockups/build_reduction_mockup_v25.py: the SSRL BL 1-5 side of the Reduction app as nine step
cards, the same steps as the SAXSpoint 700 pipeline (December 2026, brainstorm, not built).

The page is the real app page (reduction/templates/index.html): its BL 1-5 Setup is replaced by
the step cards below; Run & monitor is the real one, its backend stubbed. Nothing runs or saves.
General for any measurement at BL 1-5 (any sample, detector sizes, metadata columns, scan names);
the values shown are defaults, not one experiment's numbers.

What BL 1-5 has that the SAXSpoint does not, and is handled per step:
  * flux and transmission from two diodes (i0 ion chamber, bstop diode in the beamstop), integrated
    over the count time, not from beam images: their dark readings (shutter closed) are subtracted
    per second, and T is taken against an empty-beam scan (step 5);
  * one CSV row (or .pdi) per frame: beam-off and ramp checks per frame (step 3);
  * several positions (x, y) and scans per sample instead of panorama tiles (step 7);
  * two detectors (Pilatus 1M SAXS, Pilatus 100K WAXS) at fixed geometry, merged in step 9.

Build:  python docs/mockups/build_reduction_mockup_v25.py   ->  docs/mockups/reduction_mockup_v25.html
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / "reduction" / "templates"
OUT = Path(__file__).with_name("reduction_mockup_v25.html")

FAKE = r"""
<script>
(function(){
  var ans={'/api/project':{project_root:'~/Desktop/Data_local/<project>'},'/api/monitor/status':{monitoring:false}};
  window.fetch=function(u){var k=String(u).split('?')[0]; var b=ans[k]||{ok:true,message:'mockup: nothing is saved or run'};
    return Promise.resolve({ok:true,status:200,json:function(){return Promise.resolve(b);},text:function(){return Promise.resolve(JSON.stringify(b));}});};
  window.EventSource=function(){this.close=function(){};};
  window.spSetInstrument=function(){};
})();
</script>
"""

CSS = r"""
<style>
.mk-ribbon{background:#1d4ed8;color:#fff;font-size:13px;text-align:center;padding:3px 8px;flex:none}
.stepno{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;background:var(--accent);color:#fff;font-size:12px;margin-right:6px}
.where{font-size:11px;font-weight:700;padding:1px 8px;border-radius:999px;margin-left:8px;vertical-align:2px;border:1px solid}
.w2d{color:#7c3aed;border-color:#7c3aed}.w1d{color:#0e7490;border-color:#0e7490}
.new-tag{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:10px;font-size:11px;font-weight:600;background:rgba(177,4,14,.10);color:var(--accent)}
.chain{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--border-strong);border-radius:999px;padding:3px 10px 3px 4px;font-size:13px;color:var(--txt);background:var(--surface2);cursor:pointer}
.chip .n{width:20px;height:20px;border-radius:50%;background:var(--accent);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700}
.ctabs{display:flex;gap:4px;margin:-6px 0 10px}
.ctab{border:1px solid var(--border-strong);background:transparent;color:var(--muted);border-radius:6px;padding:3px 12px;font:inherit;font-size:13px;cursor:pointer}
.ctab.on{background:var(--accent);border-color:var(--accent);color:#fff}
.cguide{font-size:14px;line-height:1.6;color:var(--txt);display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:4px 26px}
.cguide h4{margin:8px 0 4px;font-size:13px;color:var(--accent)}
.cguide ul{margin:0 0 6px;padding-left:20px}.cguide p{margin:0 0 6px}
.cguide .gsec:first-child{grid-column:1/-1}.cguide .gref{font-size:13px;color:var(--muted)}.cguide a{color:var(--accent)}
.card.closed .fg,.card.closed .ctabs,.card.closed .cguide{display:none!important}
.subopt{margin:6px 0 2px 4px;padding:6px 10px;border-left:2px solid var(--accent);display:flex;flex-direction:column;gap:6px;background:rgba(127,127,127,.04);border-radius:0 6px 6px 0}
.sp-tbl{width:100%;border-collapse:collapse;font-size:14px}
.sp-tbl th{text-align:left;font-weight:600;color:var(--muted);border-bottom:1px solid var(--border);padding:6px}
.sp-tbl td{border-bottom:1px solid var(--border);padding:6px;vertical-align:top}
.sp-tbl input,.sp-tbl select{width:100%;padding:5px 8px;font-size:14px}
.fromfile{font-family:var(--mono);font-size:13px;background:var(--surface2);border:1px dashed var(--border-strong);border-radius:6px;padding:5px 9px;align-self:flex-start}
.eq{font-family:var(--mono);font-size:14px;background:var(--surface2);border-radius:6px;padding:8px 10px;align-self:flex-start}
.sp-chk{display:flex;flex-wrap:wrap;gap:6px 18px}
.sp-chk label{display:inline-flex;gap:6px;align-items:center;cursor:pointer}
#tab-setup .ir input[type=number]{flex:0 0 auto}
</style>
"""


# ── small builders ────────────────────────────────────────────────────────────
def ico(n):
    return f'<svg class="ico" aria-hidden="true"><use href="#swaxs-{n}"/></svg>'


def row(label, cell, note="", new=False):
    tag = ' <span class="new-tag">new</span>' if new else ""
    n = f'<span class="fnote">{note}</span>' if note else ""
    return f'<label>{label}{tag}</label><div class="cell">{cell}{n}</div>\n'


def ir(*x):
    return '<div class="ir">' + "".join(x) + "</div>"


def h(t):
    return f'<span class="hint">{t}</span>'


def sel(options, v=None, w="300px"):
    o = "".join(f'<option{" selected" if k == v else ""}>{t}</option>' for k, t in options)
    return f'<select style="width:{w}">{o}</select>'


def num(v, w="80px"):
    return f'<input type="number" value="{v}" style="width:{w}">'


def txt(v="", w="", ph=""):
    return f'<input type="text" value="{v}"' + (f' style="width:{w}"' if w else "") + (f' placeholder="{ph}"' if ph else "") + ">"


def cb(label, on=True):
    return f'<label class="inline" style="gap:6px"><input type="checkbox"{" checked" if on else ""}><span>{label}</span></label>'


def chk(*items):
    return '<div class="sp-chk">' + "".join(items) + "</div>"


def sub(*x):
    return '<div class="subopt">' + "".join(x) + "</div>"


def browse(v, ph=""):
    return ir(txt(v, ph=ph), '<button class="btn btn-ghost btn-sm" type="button">Browse…</button>')


def card(n, icon, title, where, body, cid):
    tag = {"2d": '<span class="where w2d">on 2D</span>', "21": '<span class="where w2d">2D → 1D</span>',
           "1d": '<span class="where w1d">on 1D</span>'}[where]
    return (f'<div class="card" id="{cid}"><div class="card-hd">{ico(icon)} <span class="stepno">{n}</span>{title}{tag}</div>'
            f'<div class="fg">\n{body}</div></div>\n')


URL = {
    "P17": ("Pauw et al. 2017", "https://doi.org/10.1107/S1600576717015096"),
    "P13": ("Pauw 2013", "https://doi.org/10.1088/0953-8984/25/38/383201"),
    "FAI": ("pyFAI (Ashiotis 2015)", "https://doi.org/10.1107/S1600576715004306"),
    "HUANG": ("Huang 1993 (AgBeh)", "https://doi.org/10.1107/S0021889892009762"),
    "ORT": ("Orthaber 2000 (water)", "https://doi.org/10.1107/S0021889899015216"),
    "ALLEN": ("Allen 2017 (glassy carbon)", "https://doi.org/10.1107/S1600576717001972"),
    "SRM": ("NIST SRM 3600", "https://www-s.nist.gov/srmors/view_detail.cfm?srm=3600"),
    "ISO": ("ISO 17867:2020", "https://www.iso.org/standard/71881.html"),
    "ERR": ("ERROR_PROPAGATION.md", "/repo/docs/ERROR_PROPAGATION.md"),
}


def L(k):
    t, u = URL[k]
    return f'<a href="{u}" target="_blank" rel="noopener">{t}</a>'


def guide(what, do, watch, check, refs):
    li = lambda xs: "<ul>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>"   # noqa: E731
    return (f'<div class="gsec"><h4>What it does</h4><p>{what}</p></div><div class="gsec"><h4>Do</h4>{li(do)}</div>'
            f'<div class="gsec"><h4>Watch out</h4>{li(watch)}</div><div class="gsec"><h4>Check</h4><p>{check}</p></div>'
            f'<div class="gsec gref"><h4>References</h4><p>{" · ".join(L(r) for r in refs)}</p></div>')


# ── 1 Files, metadata and scan roles ─────────────────────────────────────────
DET = ('<table class="sp-tbl"><tr><th>Detector</th><th>Folder</th><th>File prefix</th><th>Rows × columns</th>'
       '<th>Pixel (µm)</th><th>Sensor (µm Si)</th></tr>'
       f'<tr><td>SAXS (Pilatus 1M)</td><td>{txt("SAXS")}</td><td>{txt("", ph="e.g. sone_")}</td><td>{txt("1043 × 981")}</td><td>{txt("172")}</td><td>{txt("450")}</td></tr>'
       f'<tr><td>WAXS (Pilatus 100K)</td><td>{txt("WAXS")}</td><td>{txt("", ph="e.g. b_tassone_")}</td><td>{txt("195 × 487")}</td><td>{txt("172")}</td><td>{txt("450")}</td></tr></table>')
COLS = ('<table class="sp-tbl"><tr><th>Value</th><th>Column (CSV) / counter (.pdi)</th><th>Also accepted</th></tr>'
        f'<tr><td>Count time (s)</td><td>{txt("Seconds")}</td><td>Seconds, sec, time</td></tr>'
        f'<tr><td>Incident flux (ion chamber)</td><td>{txt("i0")}</td><td>i0, I0, Ion0</td></tr>'
        f'<tr><td>Transmitted flux (beamstop diode)</td><td>{txt("bstop")}</td><td>bstop, Bstop, bs</td></tr>'
        f'<tr><td>Upstream monitor (beam present)</td><td>{txt("mon")}</td><td>mon, i1 (blank = not used)</td></tr>'
        f'<tr><td>Sample temperature</td><td>{txt("CTEMP")}</td><td>CTEMP, TEMP (−1 = not measured)</td></tr></table>')
ROLES = ('<table class="sp-tbl"><tr><th>Role</th><th>Scan name contains</th><th>Used in</th></tr>'
         f'<tr><td>Dark (shutter closed)</td><td>{txt("_dark")}</td><td>step 5: diode dark per second</td></tr>'
         f'<tr><td>Empty beam</td><td>{txt("Air, empty")}</td><td>step 5: transmission</td></tr>'
         f'<tr><td>Background</td><td>{txt("", ph="e.g. buffer, capillary, substrate name")}</td><td>step 8</td></tr>'
         f'<tr><td>q standards</td><td>{txt("AgBeh, LaB6, Si")}</td><td>step 4: q check</td></tr>'
         f'<tr><td>Absolute standard</td><td>{txt("GC, glassy, water")}</td><td>step 8: K</td></tr>'
         f'<tr><td>Not reduced</td><td>{txt("test, align")}</td><td>skipped</td></tr></table>')
S1 = (row("Data directory (2D)", browse("", "<project>/2D (SAXS/ and WAXS/ inside)"), "Raw images with their .pdi; the scan CSVs one level up, in 2D/.")
      + row("Output, PONI directory", ir(txt("", ph="<project>/1D"), txt("", ph="<project>/poni")), "Blank: the hub project's 1D/ and poni/.")
      + row("Detectors", DET, "Defaults for BL 1-5; checked against the size of each .raw (int32). A different detector: change the size here.")
      + row("Metadata", ir(sel([("csv", "scan CSV: one row per frame, row = file index (default)"), ("pdi", ".pdi next to each image")], "csv", "420px")),
            "The CSV is written at the end of a scan: a frame waits for its row (step 7 sets how long).")
      + row("Columns", COLS, "Names are matched in any case, spaces trimmed; a missing value is reported with the columns found.", new=True)
      + row("Energy", ir(sel([("pdi", "from the .pdi (LAMBDA, Å)"), ("typed", "typed")], "pdi", "220px"), num(12.0), h("keV if typed")),
            "Must match the .poni; step 4 checks it.", new=True)
      + row("Sample name", ir(sel([("stem", "file name without prefix, index, position and scan tokens (default)"), ("re", "pattern (regular expression)")], "stem", "460px")),
            "e.g. sone_Run1_FAU_x-12.3_y4.5_dy0_ctr0_scan1_0003.raw → Run1_FAU; x, y, dy kept as the position (step 7).", new=True)
      + row("Scan roles", ROLES, "Each sample is paired with its dark scan (same name + _dark, else the nearest in time), the empty beam nearest in time, and its background.", new=True)
      + row("File complete", ir(h("read a file once its size is unchanged for"), num(5, "60px"), h("s and its metadata row exists"))))

# ── 2 Masks ───────────────────────────────────────────────────────────────────
S2 = (row("Detector gaps", chk(cb("mask every pixel below 0 (Pilatus gaps −1, bad pixels −2)")), "Read from each frame, so a new dead module is masked without a new mask file.", new=True)
      + row("Mask files", ir(h("SAXS"), txt("", "220px", ".edf / .npy"), h("WAXS"), txt("", "220px", ".edf / .npy")), "From the Calibration app or drawn; added to the gap mask.")
      + row("Beamstop", ir(chk(cb("mask the stop and its arm")), h("radius"), num(1.5, "70px"), h("mm, at the .poni beam centre")), "In the mask file when drawn there.")
      + row("Hot pixels", ir(chk(cb("mask pixels above")), num(50, "70px"), h("× the median of their ring, in the first frame of each run")), "Pilatus pixels stuck high; checked once per run.", new=True)
      + row("Threshold", ir(h("keep"), num(0, "70px"), h("≤ I ≤"), txt("1e7", "100px")), "Zero counts are data at high q; keep them."))

# ── 3 Frames and error bars ───────────────────────────────────────────────────
S3 = (row("One frame", '<span class="fromfile">one .raw per frame; its CSV row gives t, i0, bstop</span>')
      + row("Beam off", ir(h("reject a frame when i0 is below"), num(50, "60px"), h("% of its scan median, or the monitor shows no beam")),
            "Top-up, beam dump or a closed shutter: divided by a dark-level i0 the frame becomes a large false curve.", new=True)
      + row("Ramp", ir(h("flag when i0 changes by more than"), num(5, "60px"), h("% within a scan")), "Kept: each frame is normalised by its own i0 and bstop.", new=True)
      + row("Sample moved", ir(h("flag when bstop / i0 changes by more than"), num(2, "60px"), h("% within a scan")), "A bubble, a hole, the sample drifting.", new=True)
      + row("Outlier frames", ir(chk(cb("reject a frame off the median of its scan by")), num(5, "60px"), h("× MAD (integrated counts); 3 or more frames")), new=True)
      + row("Error bars", ir(sel([("p", "Poisson from the counts, σ² = counts (default)"), ("max", "larger of Poisson and frame spread (5 or more frames)"), ("az", "spread around each ring")], "p", "420px")),
            "Set before any normalisation and carried through every step."))

# ── 4 Geometry, energy and q calibration ──────────────────────────────────────
S4 = (row("Geometry", ir(h("SAXS"), txt("", "200px", "SAXS.poni"), h("WAXS"), txt("", "200px", "WAXS.poni")),
          "pyFAI .poni per detector from the Calibration app: distance, beam centre, tilt and the WAXS detector's angle.")
      + row("Energy check", ir(chk(cb("the .poni wavelength matches the energy of the frame within")), num(0.1, "60px"), h("%")),
            "A .poni from another energy shifts every q.", new=True)
      + row("q check", ir(chk(cb("ring positions of the q standards of the run within")), num(0.5, "60px"), h("%")),
            "AgBeh at the SAXS detector, LaB₆ or Si at the WAXS detector; reduced like samples, flagged before samples are reduced.", new=True)
      + row("Geometry per run", ir(sel([("one", "one .poni per detector for the whole run (default)"), ("bydate", "the .poni valid at the time of the frame")], "one", "420px")),
            "When the detector or energy moved during the run.", new=True))

# ── 5 Normalisation and transmission ──────────────────────────────────────────
S5 = (row("Normalise by", '<div class="norm-pills"><button class="norm-pill none-pill" type="button">None</button>'
          '<button class="norm-pill active" type="button">bstop (I₀ · T, default)</button><button class="norm-pill" type="button">i0 only</button></div>'
          + sub('<span class="eq">I = (counts / ΔΩ / η / A / P) / (bstop − d_bs · t)</span>',
                h("bstop is the transmitted flux integrated over the count time t, so it carries I₀, T and t at once. i0 only: no T correction."))
          , "Absolute units (per mass or volume, K): step 8.")
      + row("Diode dark", ir(sel([("scan", "per second from the sample's dark scan (default)"), ("near", "per second from the nearest dark scan in time"), ("fixed", "fixed values per second"), ("off", "none")], "scan", "420px")),
            "Readings with the shutter closed scale with the count time: subtracted as dark/s × t, so frames of different count times stay consistent.", new=True)
      + row("Fixed dark", ir(h("i0"), num("0", "90px"), h("/s · bstop"), num("0", "90px"), h("/s")))
      + row("Transmission", '<span class="eq">T = [(bstop − d_bs·t) / (i0 − d_i0·t)] ÷ [the same for the empty beam]</span>'
            + ir(sel([("near", "empty beam: nearest scan in time (default)"), ("first", "first of the run"), ("typed", "typed bstop / i0 ratio")], "near", "360px")),
            "Without the empty beam T is only the ratio of two diodes of different gain.", new=True)
      + row("Checks", chk(cb("T ≤ 1"), cb("T over the positions of a sample within 2 %"), cb("i0 / s within 10 % of the run median")), new=True)
      + row("Per-pixel factors", chk(cb("solid angle ΔΩ"), cb("polarisation, p ="), cb("sensor efficiency (Si, from step 1)"), cb("self-absorption, flat sample"), cb("air path (WAXS in air)", False))
            + ir(h("p"), num(0.95, "70px"), h("(+1 horizontal; synchrotron)")),
            "Sensor efficiency and self-absorption change WAXS by a few %; the air path only matters for a detector outside vacuum."))

# ── 6 Integration ─────────────────────────────────────────────────────────────
S6 = (row("Types", chk(cb("radial I(q): the pipeline curve"), cb("sectors", False), cb("azimuthal I(χ)", False), cb("cake (q, χ)", False), cb("q-map", False)),
          "Everything except radial goes to …/Reduction/extra/.")
      + row("Number of points", ir(sel([("auto", "automatic: radial pixels ÷ 2 (default)"), ("n", "fixed number"), ("log", "log-spaced")], "auto", "320px"), num(1000), h("if fixed")),
            "More points than radial pixels add no information.", new=True)
      + row("Unit, ranges", ir(sel([("nm", "q in nm⁻¹ (platform default)"), ("A", "q in Å⁻¹"), ("tth", "2θ in degrees")], "nm", "220px"), h("q"), txt("", "90px", "min"), txt("", "90px", "max"), h("χ"), txt("", "80px", "min"), txt("", "80px", "max")))
      + row("Pixel splitting", ir(sel([("split", "split pixels between bins (default)"), ("bbox", "bounding box (faster)")], "split", "300px")))
      + row("Curve ends", ir(h("drop bins with fewer than"), num(0.05, "70px"), h("× the median pixels per bin")), new=True)
      + row("Copy for fitting", chk(cb("log-binned extra/&lt;name&gt;_log.dat, 250 points")), new=True))

# ── 7 Positions, scans and repeats ────────────────────────────────────────────
S7 = (row("One measurement", ir(sel([("name", "all frames and positions with the same sample name (default)"), ("scan", "each scan on its own"), ("frame", "every frame on its own (time or temperature series)")], "name", "460px")),
          "The SAXSpoint panorama's counterpart: the parts of one measurement are combined into one I(q).", new=True)
      + row("Combine", ir(sel([("avg", "average frames, then positions (default)"), ("sum", "sum"), ("med", "median")], "avg", "320px")),
            "Weighted by counts; each position also kept in extra/.", new=True)
      + row("Outlier positions", ir(chk(cb("leave out a position whose curve is off the others by")), num(5, "60px"), h("× MAD (shape over its q range)")),
            "A position on a defect, an edge or a bubble.", new=True)
      + row("Wait for", ir(h("the scan CSV, then all positions: until"), num(30, "60px"), h("min after the last frame; then reduce what is there and flag it")), new=True)
      + row("Series", ir(chk(cb("keep every frame as well, with its time and temperature (CTEMP)", False))), "For kinetics or heating ramps."))

# ── 8 Background and absolute scale ───────────────────────────────────────────
BGT = ('<table class="sp-tbl"><tr><th>Sample name contains</th><th>Background scan name contains</th></tr>'
       f'<tr><td>{txt("", ph="e.g. _NP_")}</td><td>{txt("", ph="e.g. buffer")}</td></tr>'
       f'<tr><td>{txt("", ph="add a pattern")}</td><td>{txt("")}</td></tr></table>')
S8 = (row("Background", ir(sel([("here", "subtract here, after steps 5 and 7 (default)"), ("app", "in the Background app (as before)")], "here", "380px"))
          + sub(ir(sel([("role", "the background role of step 1, nearest in time"), ("table", "by sample name (table)"), ("empty", "the empty beam")], "role", "360px")), BGT,
                h("Same detector, scale 1: both are already on I = counts / (bstop − dark) / ΔΩ. A sample without its background is left out of the subtracted files.")), new=True)
      + row("Absolute scale", '<div class="norm-pills"><button class="norm-pill active" type="button">Off</button><button class="norm-pill" type="button">Per mass (cm²/g)</button><button class="norm-pill" type="button">Per volume (cm⁻¹)</button></div>'
            + sub(ir(h("sample table"), txt("", "240px", "samples.csv or .xlsx"), '<button class="btn btn-ghost btn-sm" type="button">Browse…</button><button class="btn btn-ghost btn-sm" type="button">Check</button>'),
                  h("One row per sample: composition (formula), density, thickness; m = −ln T / (µ/ρ) from step 5's T; blank = relative.")),
            "As on the SAXSpoint: optional per sample, never the background or standards.", new=True)
      + row("K (absolute factor)", ir(sel([("gc", "glassy carbon scan + certified curve (NIST SRM 3600)"), ("water", "water + empty capillary (0.0163 cm⁻¹, 20 °C)"), ("typed", "typed"), ("none", "none")], "gc", "420px"),
                                      '<button class="btn btn-ghost btn-sm" type="button">Run the check</button>'),
            "The standard reduced like a sample, then K = certified ÷ measured over its flat range; stored per detector.", new=True))

# ── 9 Merge and output ────────────────────────────────────────────────────────
S9 = (row("SAXS + WAXS", ir(sel([("sep", "separate files (as before)"), ("split", "merged, then split at q"), ("one", "one merged curve")], "sep", "300px")),
          "Merge rules as on the SAXSpoint: SAXS to its reliable end, then WAXS; no step at the join (scale from integrated intensities, chained from SAXS).", new=True)
      + row("Reliable end", ir(h("outer"), num(3, "60px"), h("% of a range left to the other detector; noisy tail above"), num(15, "60px"), h("% relative error")), new=True)
      + row("Output", '<span class="fromfile">1D/SAXS/Reduction/&lt;stem&gt;_SAXS.dat · 1D/WAXS/Reduction/&lt;stem&gt;_WAXS.dat · Subtracted/…_sub.dat</span>',
            "Names and footer as before, so Average, Background, Quality and Analysis read them unchanged; each frame and position in extra/.")
      + row("2D images", chk(cb("detector image", False), cb("q-map", False), cb("cake (q, χ)", False)) + ir(h("PNG / PDF / TIF; arrays NPZ / EDF")), new=True)
      + row("Report", ir(h("per sample: frames kept and rejected, dark, T, background, K, flags (.txt + manifest)")), new=True))

GUIDE = {
    "c1": guide("Finds each frame, its metadata row, and the scans it is paired with (dark, empty beam, background, standards).",
                ["Keep the scan CSVs in 2D/, next to SAXS/ and WAXS/.", "Name scans with the role words of the table (e.g. _dark, Air, buffer, AgBeh, GC).",
                 "Check the column names once against a CSV of the run."],
                ["A frame waits until its scan CSV is written.", "A changed detector size is caught by the file size; change it in the table."],
                "The live log lists each frame with its dark, empty-beam and background partner.", ["P17"]),
    "c2": guide("Masks pixels without valid signal: detector gaps and bad pixels, the beamstop and its arm, hot pixels.",
                ["Keep the gap mask on; add a mask file only for shadows and the stop."], ["An old mask file can miss a dead module; the gap mask cannot."],
                "Inspect: grey covers gaps and stop; no spike at the lowest q.", ["P17"]),
    "c3": guide("Checks every frame before anything divides by its i0: beam off, ramps, a moving sample, outliers; sets the counting errors.",
                ["Keep 50 % of the scan median for beam off.", "Keep 5 × MAD for outliers."],
                ["Do not reject frames of a sample that changes on purpose (series: step 7)."], "The report lists frames kept and rejected per scan.", ["P13", "ERR"]),
    "c4": guide("Turns pixels into q with the .poni of each detector and checks it on the standards of the run.",
                ["Calibrate AgBeh (SAXS) and LaB₆ or Si (WAXS) at the start of every run."],
                ["A .poni from another energy or distance shifts every size you report."], "q check within 0.5 %; energy check passes.", ["HUANG", "FAI"]),
    "c5": guide("Puts every frame on one scale, I = counts / (bstop − dark) / ΔΩ / η / A / P, and gives the transmission against the empty beam.",
                ["Measure a dark scan (shutter closed) and an empty-beam scan in every run.", "Keep bstop normalisation."],
                ["Diode darks of several % of the beam reading bias T and the normalisation unless subtracted.", "T above 1 means a wrong dark or empty beam."],
                "T between 0.1 and 1, stable over the positions of a sample.", ["P17", "P13"]),
    "c6": guide("Integrates each frame to I(q); other integration types go to extra/.", ["Keep radial and the automatic number of points."],
                ["More points than radial pixels only add noise."], "A smooth 1D curve; no empty bins at the ends.", ["FAI"]),
    "c7": guide("Combines the frames, scans and positions of one sample into one curve, leaving out positions that differ.",
                ["Measure several positions on uneven samples.", "Keep every frame for series."],
                ["Averaging a position on a defect hides it: it is flagged and left out."], "The report gives frames and positions used.", ["P13"]),
    "c8": guide("Subtracts the background at scale 1 and, when asked, puts the curve on a per-mass or per-volume scale with K from a standard.",
                ["Measure the background in the same holder and detector setting.", "Measure glassy carbon once per run for K."],
                ["Scale 1 is right only after steps 5 and 7."], "Glassy carbon within 5 % of its certified curve.", ["SRM", "ALLEN", "ORT"]),
    "c9": guide("Merges SAXS and WAXS when asked and writes the files the platform reads.", ["Keep separate files until the merge is checked on a few samples."],
                ["A step at the join means a different illuminated area or a T error, not a merge problem."], "No step at the join; files in 1D/SAXS and 1D/WAXS.", ["P17", "ISO"]),
}

ORDER = ('<div class="card"><div class="card-hd">' + ico("ui-bars") + ' Processing order (SSRL BL 1-5)</div>'
         '<div class="fnote" style="margin-bottom:8px">The same nine steps as the SAXSpoint 700, in the correction order of Pauw et al. 2017. '
         'Steps 3 and 5 come before anything else divides by i0 and bstop. <span class="new-tag">new</span> marks what the beamline reduction did not do before.</div>'
         '<div class="chain" id="blChain"></div></div>\n')

SETUP = ('<div id="tab-setup" class="tab-panel active">\n' + ORDER
         + card(1, "ui-folder", "Files, metadata and scan roles", "2d", S1, "c1")
         + card(2, "calibration", "Masks", "2d", S2, "c2")
         + card(3, "ui-settings", "Frames and error bars", "2d", S3, "c3")
         + card(4, "calibration", "Geometry, energy and q calibration", "2d", S4, "c4")
         + card(5, "ui-settings", "Normalisation and transmission", "2d", S5, "c5")
         + card(6, "ui-ruler", "Integration", "21", S6, "c6")
         + card(7, "ui-ruler", "Positions, scans and repeats", "21", S7, "c7")
         + card(8, "ui-settings", "Background and absolute scale", "1d", S8, "c8")
         + card(9, "ui-settings", "Merge and output", "1d", S9, "c9")
         + "</div><!-- /tab-setup (v25) -->\n")

JS = r"""
<script>
(function(){var S=['Files, roles','Masks','Frames, errors','Geometry, q','Normalise, T','Integrate','Positions, repeats','Background, K','Merge, output'], c=document.getElementById('blChain');
  if(c) S.forEach(function(s,i){var e=document.createElement('span'); e.className='chip'; e.innerHTML='<span class="n">'+(i+1)+'</span>'+s;
    e.onclick=function(){var k=document.getElementById('c'+(i+1)); k.classList.remove('closed'); k.scrollIntoView({behavior:'smooth',block:'start'});}; c.appendChild(e);});
  var G=window.__GUIDE||{}; Object.keys(G).forEach(function(id){var k=document.getElementById(id); if(!k) return;
    var hd=k.querySelector('.card-hd'), fg=k.querySelector('.fg'), bar=document.createElement('div'), g=document.createElement('div');
    bar.className='ctabs'; bar.innerHTML='<button type="button" class="ctab on" data-v="set">Settings</button><button type="button" class="ctab" data-v="guide">Guide</button>';
    g.className='cguide'; g.innerHTML=G[id]; g.style.display='none'; hd.after(bar); fg.after(g);
    bar.querySelectorAll('.ctab').forEach(function(b){b.onclick=function(ev){ev.stopPropagation(); bar.querySelectorAll('.ctab').forEach(function(x){x.classList.toggle('on',x===b);});
      var gd=b.dataset.v==='guide'; g.style.display=gd?'':'none'; fg.style.display=gd?'none':''; k.classList.remove('closed');};});
    hd.style.cursor='pointer'; hd.onclick=function(){k.classList.toggle('closed');}; if(id!=='c1') k.classList.add('closed');});
  document.querySelectorAll('#tab-setup .norm-pills').forEach(function(p){p.querySelectorAll('.norm-pill').forEach(function(b){b.onclick=function(){
    p.querySelectorAll('.norm-pill').forEach(function(x){x.classList.toggle('active',x===b);});};});});
})();
</script>
"""


def main() -> None:
    page = (TPL / "index.html").read_text(encoding="utf-8")
    part = lambda n: (TPL / n).read_text(encoding="utf-8")                    # noqa: E731
    tokens = (ROOT / "assets" / "icons" / "swaxs-tokens.css").read_text(encoding="utf-8")
    html = page.replace('<link rel="stylesheet" href="/static/swaxs-tokens.css">', f"<style>{tokens}</style>", 1)
    html = re.sub(r'\s*<link rel="icon" href="/app-icon">[^\n]*', "", html, count=1)
    for name in ("_theme_boot.html", "_icon_sprite.svg", "_app_mark.svg"):
        html = html.replace('{%% include "%s" %%}' % name, part(name))
    html = html.replace('{% include "_icon_helpers.html" %}', FAKE + part("_icon_helpers.html"), 1)
    for name in ("_saxspoint_panel.html", "_saxspoint_inspect.html", "_saxspoint_js.html",    # the SAXSpoint side and
                 "_inspect_plot.html", "_bl15_inspect.html", "_choice_pills.html"):                              #   the Inspect tabs are built
        html = html.replace('{%% include "%s" %%}' % name, "")
    # the BL 1-5 Setup: the nine step cards of this mockup (the app now includes its built version)
    html = html.replace('{% include "_bl15_setup.html" %}', SETUP, 1)
    assert "{%" not in html, "an include was left unresolved"
    html = html.replace("</head>", CSS + "</head>", 1)
    html = html.replace("</body>", f"<script>window.__GUIDE={json.dumps(GUIDE)};</script>" + JS + "</body>", 1)
    html = re.sub(r"<title>.*?</title>", "<title>Reduction · SSRL BL 1-5 (mockup v25)</title>", html, count=1)
    ribbon = ('<div class="mk-ribbon">Mockup v25 · SSRL BL 1-5 Setup in the nine SAXSpoint 700 steps · general for any BL 1-5 measurement · '
              'Run &amp; monitor is the real tab · nothing is saved or run</div>')
    html = html.replace('<body class="swaxs-shell">', '<body class="swaxs-shell">\n' + ribbon, 1)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(html) // 1024} kB)")


if __name__ == "__main__":
    main()
