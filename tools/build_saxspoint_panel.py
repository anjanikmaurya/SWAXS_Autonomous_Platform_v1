"""
tools/build_saxspoint_panel.py: build the Reduction app's SAXSpoint 700 Setup panel from the
agreed mockup (docs/mockups/build_reduction_mockup_v23.py), so the app and the mockup have
the same layout, cards, options, Guide text and show/hide logic.

    python tools/build_saxspoint_panel.py            # writes reduction/templates/_saxspoint_panel.html
    python tools/build_saxspoint_panel.py --ids      # prints every control id (for the wiring map)

What changes from the mockup:
* every control without an id gets a stable one: <card>-<row label>-<n> (e.g. c2-beamstop-0),
  so reduction/templates/_saxspoint_js.html can map it to a setting;
* the demo content is replaced by real hooks: the Ready-to-watch table (filled by
  /api/saxspoint/scan), the Test card (/api/saxspoint/test), 'What is read from a file'
  (/api/saxspoint/fileinfo), the calibration table (/api/saxspoint/calibration);
* options the backend does not do yet are left in place, greyed out and tagged
  "not built yet" (the list is NOT_BUILT below), never faked.
Edit the mockup builder or this file, then rerun; do not edit the generated template by hand.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
MOCK = ROOT / "docs" / "mockups" / "build_reduction_mockup_v23.py"
OUT = ROOT / "reduction" / "templates" / "_saxspoint_panel.html"

# Options the backend does not do yet (control ids, after id assignment). Each is shown
# greyed out with a "not built yet" tag; see docs/design/SAXSPOINT_REDUCTION_SPEC.md.
NOT_BUILT = {
    # step 7
    "p_wm": "SAXS + WAXS module (no module data or file format yet)",
    # step 8
    "e_ba": "Born Again export (its .pro format is not documented here)",
    "e_pdhl": "line profile in the PDH file for line focus (no line-collimation data to check it on)",
    "e_atl": "beam profile in the ATSAS file for line focus (no line-collimation data to check it on)",
}
# Built in December 2026 (no longer tagged): detector tilt fit, points per ring, part of the ring,
# T spread over the beam core, desmearing with length + width / beam profile file, frame number
# and sample X / Y in export names.


# Always applied (shown ticked and locked, as information)
ALWAYS = ["m_gap", "m_pix", "m_neg", "g_rec", "o_keep", "p_on", "i_rad", "g_fd"]

# Inputs the built tools need that the mockup did not have: (after this id, html)
INSERT = [
    ("a_des", '<span class="hint">slit half length</span><input type="number" id="sp-des-len" step="0.01" style="width:80px">'
              '<span class="hint">nm⁻¹ (rectangular slit-length profile)</span>'),
    ("n_i0", '<label class="inline" style="gap:6px"><input type="checkbox" id="sp-i0abs"><span>× the beam absorber '
             '(57 Cu, 55 Mo, from the file): Cu and Mo on one flux scale</span></label>'),
    ("n_tcf", '<div class="ir"><span class="hint">T relative to the Blank of the same configuration</span>'
              '<select id="sp-tblank" style="width:300px"><option value="auto">auto: where the Blank\'s T is off 1 (Extreme WAXS)</option>'
              '<option value="always">always</option><option value="off">off (T as in the file)</option></select></div>'
              '<span class="hint">At 59 mm the holder and windows sit next to the detector and add counts round the beam in the '
              'transmitted-beam image: the Blank reads T = 1.026 (Cu), 1.019 (Mo); 1.000 at 478 and 1598 mm. T is divided by '
              'the Blank\'s T (the Blank sample from step 8). A beam-core T was tried and is not robust: the beam moves up to '
              '1.2 px with the sample in and its core holds only 15-30 % of the beam.</span>'),
    ("n_std", '<button class="btn btn-ghost btn-sm" type="button" onclick="spAbsCheck()">Run the check</button>'
              '<span id="sp-abs-res" class="hint"></span>'),
]

# Rows the real-data check added (December 2026); not in the mockup
ADDED = {
    "c2": ("Holder shadow", '<div class="ir">'
           + '<span id="sp-shadowcfg" style="display:contents"></span>'
           + '<span class="hint">others</span><select id="sp-shadow" style="width:250px"><option value="auto">find it</option>'
           '<option value="bright">find it + brightest directions only</option><option value="off">off</option></select></div>'
           '<div class="ir"><span class="hint">brightest directions only: above 2θ =</span><input type="number" id="sp-brf" step="1" style="width:60px">'
           '<span class="hint">°, keep within</span><input type="number" id="sp-brr" step="0.01" style="width:60px"><span class="hint">× the brightest direction of the ring</span></div>'
           '<div class="ir"><span class="hint">mask below</span>'
           '<input type="number" id="sp-shr" step="0.05" style="width:70px"><span class="hint">× the bright end of the ring; cut where ≥</span>'
           '<input type="number" id="sp-shc" step="0.05" style="width:70px"><span class="hint">of the ring is shadow</span></div>',
           "Per configuration. Searched above 2θ = 10° (isotropic samples; off for oriented ones), on the image divided by its "
           "mean round each ring, so a sharp Bragg ring is not taken for a shadow. Reference zeolites: Extreme WAXS shadowed "
           "(57-59 % of the pixels, cut at 2θ = 44-46°), WAXS not (0.01 %). At 59 mm the sample sits in the holder's countersunk "
           "hole: from 2θ ≈ 20-25° (short distances, sample next to the detector) each ring also loses 10-30 % smoothly with direction (left and top most, the same on the Blank), "
           "too mild to be found as a shadow; brightest directions only (Extreme WAXS default) keeps the part of each ring "
           "within 5 % of its brightest 10° wedge: +3 to +11 % at 2θ 24-44° on the reference samples, error bars ×1.1-1.7. "
           "<b>Anisotropic samples</b> (fibres, films, oriented gels, textured powders, flow-aligned particles): set every "
           "configuration to off. Both the search and the brightest directions assume the same intensity round a ring, and would "
           "mask the real anisotropy as shadow."),
    "c6": ("Curve ends", '<div class="ir"><span class="hint">drop bins with fewer than</span><input type="number" id="sp-minfrac" step="0.01" style="width:70px">'
           '<span class="hint">× the median pixels per bin</span></div>', "A bin fed by a few corner pixels is not a measurement."),
    "c8": ("Overlaps", '<div class="ir"><select id="sp-ov" style="width:340px">'
           '<option value="crossover">lowest error wins, switch at the crossover (default)</option>'
           '<option value="finest">the finest configuration wins</option>'
           '<option value="weighted">weighted average (SAXSanalysis 8.4; uses the weights above)</option></select></div>'
           '<div class="ir"><span class="hint">keep the finer configuration while its error is within</span>'
           '<input type="number" id="sp-pf" step="0.1" style="width:60px"><span class="hint">× the best</span></div>'
           '<div class="ir"><span class="hint">finest / weighted: drop points noisier than</span>'
           '<input type="number" id="sp-trim" step="0.5" style="width:60px"><span class="hint">× the best other configuration</span></div>'
           '<div class="ir"><label class="inline" style="gap:6px"><input type="checkbox" id="sp-wsm"><span>weighted: average only where the curve is smooth (peaks: lowest error)</span></label></div>'
           '<div class="ir"><label class="inline" style="gap:6px"><input type="checkbox" id="sp-holes"><span>fill a configuration\'s gaps (module gaps, holder shadow) from the next one</span></label></div>'
           '<div class="ir"><span class="hint">scale</span><select id="sp-scale" style="width:330px">'
           '<option value="none">none: report the overlap ratios (default)</option>'
           '<option value="match">match each configuration to the finer ones</option></select></div>',
           "Errors are compared per unit q (σ/I × √bin width, over ±3 % in q), so a coarse configuration does not win just by "
           "having wider bins. Each point comes from one measurement, so Bragg peaks keep their resolution; the q ranges used "
           "are written in the file header. Scaling corrects a real difference (Extreme WAXS sees another spot: T 0.46 vs 0.37 "
           "for FAU, about 10 % lower in the reference zeolites): use it knowingly."),
}


# Guide sentences that described the reference data as if every user had it (December 2026)
GUIDE_GENERAL = [
    ("1598 mm, 478 mm and Mo at 59 mm have no calibration yet; measure AgBeh (LaB\u2086 with Mo).",
     "Every distance and source needs its own calibration: measure a standard at each (AgBeh at long distances, LaB\u2086 or Si at short ones)."),
    ("1598 mm, 478 mm and Mo at 59 mm have no calibration yet; measure AgBeh (LaB₆ with Mo).",
     "Every distance and source needs its own calibration: measure a standard at each (AgBeh at long distances, LaB₆ or Si at short ones)."),
    ("LaB₆ has no ring at 478 or 1598 mm (q ≤ 7 nm⁻¹ there)", "LaB₆ has no ring below q = 15 nm⁻¹, so it cannot calibrate long distances (use AgBeh there)"),
    ("LaB\u2086 has no ring at 478 or 1598 mm (q \u2264 7 nm\u207b\u00b9 there)", "LaB\u2086 has no ring below q = 15 nm\u207b\u00b9, so it cannot calibrate long distances (use AgBeh there)"),
    ("(seen in LaB₆ 59 mm)", "(seen on LaB₆ at 59 mm in the reference data)"),
    ("(15 to 17 px at 1598 mm)", "(wider at long distances: 15 to 17 px at 1598 mm in the reference data)"),
]


# What each Browse… opens: a folder or a file (by the input before it)
BROWSE_KIND = {"c1-data-directory-2d-0": "dir", "c1-output-directory-1d-0": "dir", "c1-poni-directory-0": "dir",
               "c1-experiment-protocol-0": "file", "c4-geometry-from-4": "file", "c7-saxs-waxs-module-0": "file",
               "advanced-desmear-line-collimation-0": "file", "save-or--config-file-path-0": "file"}


def _load_mock():
    spec = importlib.util.spec_from_file_location("mock_v23", MOCK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:24] or "x"


def assign_ids(soup) -> list[tuple[str, str, str]]:
    out = []
    for card in soup.select("div.card"):
        cid = card.get("id") or _slug(card.select_one(".card-hd").get_text(" ", strip=True))[:8]
        for lab in card.select(".fg > label"):
            cell = lab.find_next_sibling()
            if cell is None:
                continue
            n = 0
            for e in cell.select("input, select, textarea"):
                if not e.get("id"):
                    e["id"] = f"{cid}-{_slug(lab.get_text(' ', strip=True))}-{n}"
                    n += 1
                out.append((cid, lab.get_text(" ", strip=True), e["id"]))
    return out


def _lock_dependents(soup, cid: str, val: str = "") -> None:
    """Disable the inputs that only matter for a not-built control or option."""
    for blk in soup.select(".opt[data-show]"):
        ctrl, _, vals = blk["data-show"].partition(":")
        if ctrl != cid:
            continue
        vs = vals.split("|")
        if (not val and vs != ["off"]) or (val and vs == [val]):
            for e in blk.select("input, select, textarea, button"):
                e["disabled"] = "disabled"


def mark_not_built(soup) -> None:
    for key, what in NOT_BUILT.items():
        cid, _, val = key.partition("=")
        _lock_dependents(soup, cid, val)
        el = soup.find(id=cid)
        if el is None:
            print(f"  not found (mock changed?): {key}", file=sys.stderr)
            continue
        tag = soup.new_tag("span", attrs={"class": "nb-tag", "title": f"Not built yet: {what}"})
        tag.string = "not built yet"
        if val:                                   # one option of a select
            o = el.find("option", attrs={"value": val})
            if o is not None:
                o["disabled"] = "disabled"
                o.string = (o.string or "") + "  (not built yet)"
            continue
        el["disabled"] = "disabled"
        el["data-nb"] = what
        holder = el.find_parent("label") or el
        holder.insert_after(tag)


def replace_demo(soup, mod) -> None:
    # data directory: no reference path
    for e in soup.select("input"):
        if e.get("value", "").startswith(mod.EXP):
            e["value"] = ""
            e["placeholder"] = "SAXSdrive experiment folder (searched in subfolders)"
    # Ready to watch checklist: removed on request (December 2026). Its buttons stay, in a slim bar;
    # sp-ready is one line, shown only when something stops the reduction (no data, missing calibration)
    rc = soup.find(id="readyCard")
    rc.decompose()                                # the whole bar removed on request (December 2026)
    # Test card: real images and curve
    lf = soup.find(id="lfSel")
    lf["onchange"] = "spTest()"
    btn = lf.find_next_sibling("button")
    btn["onclick"] = "spTest()"
    # What is read from a file
    rf = soup.find(id="rfSel")
    rf["onchange"] = "spFileInfo()"
    # calibration table (the mock's .poni table) -> the real table + add / import
    for tb in soup.find_all("table"):
        if "Calibration file (.poni)" in tb.get_text():
            tb.replace_with(BeautifulSoup(
                '<table class="sp-tbl" id="sp-cal"></table>'
                '<div class="ir" style="margin-top:6px"><input type="number" id="sp-cal-sdd" placeholder="stored mm" style="width:100px">'
                '<select id="sp-cal-src"><option>Cu</option><option>Mo</option></select>'
                '<input type="text" id="sp-cal-poni" placeholder=".poni in the PONI directory" style="width:200px">'
                '<span class="hint">or distance</span><input type="number" id="sp-cal-dist" step="0.01" placeholder="mm" style="width:90px">'
                '<span class="hint">or offset</span><input type="number" id="sp-cal-off" step="0.01" placeholder="mm" style="width:80px">'
                '<button class="btn btn-ghost btn-sm" type="button" onclick="spCalAdd()">Add</button></div>', "html.parser"))
            break
    # buttons the mockup left inert
    for b in soup.select("button"):
        txt = b.get_text(" ", strip=True)
        if txt.startswith("Save as YAML"):
            b["onclick"], b["type"] = "spConfig('save')", "button"
        elif txt.startswith("Load from YAML"):
            b["onclick"], b["type"] = "spConfig('load')", "button"
            grp = b.find_parent("div")
            grp.insert_after(BeautifulSoup('<div id="sp-cfg-status" class="fnote" style="margin-top:8px"></div>', "html.parser"))
        elif txt.startswith("Start from a SAXSanalysis template"):
            b["onclick"], b["type"] = "spTemplate()", "button"
        elif txt.startswith("Browse"):
            prev = b.find_previous_sibling("input")
            if prev is not None and prev.get("id") and not b.get("onclick"):
                b["onclick"] = f"openBrowser('{prev['id']}','{BROWSE_KIND.get(prev['id'], 'dir')}')"
                b["type"] = "button"


# Rows added later, after a given label (December 2026)
ADDED_AFTER = [
    ("c7", "Gapless pairs", ("Tiles used", '<div id="sp-tilerule" style="display:flex;flex-wrap:wrap;gap:18px"></div>',
        "Untick a tile to leave it out of the 1D curve of that configuration in every measurement (the panorama as seen from "
        "the sample: top row 20-22, centre 11). The centre tile is always used; the tile beside the direct beam is left out by "
        "step 2. For one measurement only, use Inspect → Tiles. A change makes the next pass reduce those measurements again. "
        "Full panorama: blank = automatic (the grey number: the most tiles any measurement of that kind has in the data folder; "
        "while the newest tile is under 5 min old a measurement waits, since more may come); a number fixes it for that "
        "configuration, source and distance.")),
    ("c8", "Also export", ("2D images", '<div class="sp-chk">'
        '<label class="inline" style="gap:6px"><input type="checkbox" id="sp-im-det"><span>detector image (tiles stitched, mm)</span></label>'
        '<label class="inline" style="gap:6px"><input type="checkbox" id="sp-im-q"><span>q-map (q<sub>x</sub>, q<sub>y</sub>, transmission)</span></label></div>'
        '<div class="ir"><span class="hint">figures</span>'
        + "".join(f'<label class="inline" style="gap:4px"><input type="checkbox" id="sp-imf-{f}"><span>{f.upper()}</span></label>'
                  for f in ("png", "jpg", "tif", "pdf", "svg"))
        + '<span class="hint">· arrays</span>'
        + "".join(f'<label class="inline" style="gap:4px"><input type="checkbox" id="sp-imd-{f}"><span>{lab}</span></label>'
                  for f, lab in (("npz", "NPZ (with axes)"), ("tif", "TIFF 32-bit"), ("edf", "EDF")))
        + '</div><div class="ir"><span class="hint">folder</span><input type="text" id="sp-im-folder" style="width:220px">'
        '<span class="hint">inside the output folder, e.g. SAXS/Reduction/2D</span></div>',
        "Counts per pixel summed over the frames used; every measured pixel shown (the holder shadow is left in, as a check "
        "of the 2θ cut); overlaps from one tile; colour scale from the data. Names: &lt;sample&gt;_&lt;config&gt;_&lt;source&gt;_0001_detector.png, _qmap.png.")),
]


def add_rows(soup) -> None:
    for cid, after, (label, cell, note) in ADDED_AFTER:
        fg = soup.find(id=cid).select_one(":scope > .fg")
        frag = BeautifulSoup(f'<label>{label} <span class="new-tag">added December 2026</span></label>'
                             f'<div class="cell">{cell}<span class="fnote">{note}</span></div>', "html.parser")
        lab = next((x for x in fg.find_all("label", recursive=False) if x.get_text(strip=True).startswith(after)), None)
        (lab.find_next_sibling() if lab is not None else fg.contents[-1]).insert_after(frag)
    for cid, (label, cell, note) in ADDED.items():
        fg = soup.find(id=cid).select_one(":scope > .fg")
        n = f'<span class="fnote">{note}</span>' if note else ""
        frag = BeautifulSoup(f'<label>{label} <span class="new-tag">added after the real-data check</span></label>'
                             f'<div class="cell">{cell}{n}</div>', "html.parser")
        anchor = None
        if cid == "c8":                           # after "Merge weights"
            for lab in fg.find_all("label", recursive=False):
                if lab.get_text(strip=True).startswith("Merge weights"):
                    anchor = lab.find_next_sibling()
        if anchor is not None:
            anchor.insert_after(frag)
        else:
            fg.append(frag)


def lock_always(soup) -> None:
    for i in ALWAYS:
        e = soup.find(id=i)
        if e is not None:
            e["checked"] = "checked"
            e["disabled"] = "disabled"
            e["data-always"] = "1"


def add_msplit(soup) -> None:
    """Output files: 'merge first, then split at q' (asked for December 2026): the option, its
    q values and the keep-the-merged-curve box, shown only when chosen."""
    sel = soup.find(id="o_mode")
    if sel is None or sel.find("option", attrs={"value": "msplit"}):
        return
    after = sel.find("option", attrs={"value": "ranges"})
    o = soup.new_tag("option", value="msplit")
    o.string = "One merged curve, then split at q (merge first)"
    after.insert_after(o)
    blk = BeautifulSoup(
        '<div class="opt" data-show="o_mode:msplit"><div class="subopt"><div class="ir"><span class="hint">split the merged curve at q =</span>'
        '<input type="text" id="sp-msplit-q" style="width:160px" placeholder="7  or  2, 7, 20"><span class="hint">nm⁻¹</span>'
        '<label class="inline" style="gap:6px"><input type="checkbox" id="sp-msplit-full"><span>also keep the merged curve (Reduction/extra/&lt;sample&gt;_0001_merged.dat)</span></label></div>'
        '<span class="hint">All configurations are merged once over the whole q range (overlaps decided there), then that one curve is cut. '
        'One value gives the usual &lt;sample&gt;_0001_SAXS.dat (below) and _WAXS.dat (above); several give &lt;sample&gt;_q0_0001_SAXS.dat, _q1_… '
        '(below 7 nm⁻¹ in 1D/SAXS, above in 1D/WAXS). With the point-by-point merge used here the numbers equal those of '
        '"split at q"; this choice fixes the order (merge, then cut), allows several cuts, and keeps the merged curve.</span>'
        '<span class="new-tag">added December 2026</span></div></div>', "html.parser")
    cell = sel.find_parent("div", class_="cell")
    cell.find("div", class_="ir").insert_after(blk)


def insert_inputs(soup) -> None:
    for after, html in INSERT:
        e = soup.find(id=after)
        if e is not None:
            (e.find_parent("label") or e).insert_after(BeautifulSoup(html, "html.parser"))
    # Fit now: a dynamic list of standard files, a result line, and the buttons
    f = soup.find(id="g_stdf")
    if f is not None:
        for o in f.find_all("option"):
            o.decompose()
    for b in soup.select("button"):
        t = b.get_text(strip=True)
        on = {"Update overlay": "spFitTest()", "Fit": "spFit(false)", "Apply": "spFit(true)",
              "Show calibration": "spShowCal()", "Draw on the test file": "spDrawStart()",
              "Open in the Calibration app": "window.open('http://localhost:5101','_blank')",
              "Unmask all": "spDrawClear()", "Save as .edf": "spDrawSave()"}.get(t)
        if on:
            b["onclick"], b["type"] = on, "button"
            if t == "Apply":
                b.insert_after(BeautifulSoup('<span id="sp-fit-res" class="hint" style="display:block;margin-top:4px"></span>', "html.parser"))
    # a drawing layer over the Test image
    img = soup.find(id="lfImg")
    if img is not None:
        wrap = BeautifulSoup('<div id="lfWrap" style="position:relative;display:inline-block"></div>', "html.parser").div
        img.wrap(wrap)
        wrap.append(BeautifulSoup('<canvas id="lfDraw" style="position:absolute;left:0;top:0;width:100%;height:100%;cursor:crosshair;display:none"></canvas>', "html.parser"))


def test_image_button(soup) -> None:
    """The bar with 'Test on one file' is gone: the beam-by-click option opens the test image itself."""
    for blk in soup.select('.opt[data-show="g_bc:click"] .subopt'):
        blk.append(BeautifulSoup('<button class="btn btn-ghost btn-sm" type="button" onclick="openTest()">Open the test image</button>', "html.parser"))


def mask_table_from_data(soup) -> None:
    """Mask files per distance: rows are built from the distances in the data folder (users differ)."""
    e = soup.find(id="c2-mask-0")
    if e is None:
        return
    tb = e.find_parent("table")
    tb.replace_with(BeautifulSoup('<table class="sp-tbl" id="sp-maskfiles"></table>', "html.parser"))


def update_wording(soup) -> None:
    """Wording for the options built after mockup v23 (December 2026)."""
    def hint_after(el_id, text):
        e = soup.find(id=el_id)
        if e is not None:
            h = soup.new_tag("span", attrs={"class": "hint"}); h.string = text
            (e.find_parent("label") or e).insert_after(h)
    # step 4: tilt
    for lab in soup.select(".fg > label"):
        if lab.get_text(strip=True) == "Tilt":
            cell = lab.find_next_sibling()
            cell.clear()
            cell.append(BeautifulSoup(
                '<span class="fromfile">from the calibration: 0 unless a geometry fit with "detector tilt" or a .poni gave one</span>'
                '<span class="fnote">The file\'s meridional_angle (0.65 mrad in the reference data) is shown in step 1 but not '
                'applied: it moves q by less than 0.1 %. A fitted tilt is kept only when it lowers the ring rms by 10 % or more.</span>', "html.parser"))
    hint_after("g_fm", "(refines distance, beam centre and tilt on ring points, pyFAI; needs wide angles, e.g. LaB₆ at the WAXS position)")
    # step 5: T spread
    e = soup.find(id="c5-transmission-check-0")
    if e is not None:
        e["value"] = "0"
        nxt = e.find_next_sibling("span", class_="hint")
        if nxt is not None and nxt.get_text(strip=True) == "%":
            nxt.decompose()
        hint_after("c5-transmission-check-0", "% (0 = off; strongly scattering samples spread it: LaB₆ about 120 %, FAU 10 %)")
    # advanced: desmearing
    sel = soup.find(id="a_des")
    if sel is not None:
        for o in sel.find_all("option"):
            if o.get("value") == "lw":
                o.string = "Lake: length + width profile (needs a beam profile file)"
            if o.get("value") == "len":
                o.string = "Lake: length profile (slit length, or the file's)"
    e = soup.find(id="advanced-desmear-line-collimation-0")
    if e is not None:
        e["value"], e["placeholder"] = "", "blank = rectangular slit length"
        hint_after("advanced-desmear-line-collimation-0",
                   "text: x (mm on the detector), weight along the slit, [weight across]; or a SAXSdrive .h5z of the beam")
    for lab in soup.find_all("span", class_="hint"):
        if lab.get_text(strip=True).startswith("prepare: q range for centring"):
            lab.string = "prepare: centre on offsets from"
    hint_after("advanced-desmear-line-collimation-2", "mm (blank = all)")
    # step 8: merge after background (built December 2026, here rather than in the Background app)
    sel = soup.find(id="o_when")
    if sel is not None:
        for o in sel.find_all("option"):
            if o.get("value") == "after":
                o.string = "After background: subtract each configuration's Blank, then merge"
        blk = soup.find("div", attrs={"data-show": "o_when:after"})
        if blk is not None:
            blk.clear()
            blk.append(BeautifulSoup(
                '<div class="subopt"><div class="ir"><span class="hint">Blank sample name contains</span>'
                '<input type="text" id="sp-blank" style="width:120px"></div>'
                '<span class="hint">Each configuration minus the Blank\'s same configuration and source, at scale 1 (both are '
                'already divided by t, I₀, T and ΔΩ), then merged with the rules below: 1D/SAXS/Subtracted/&lt;sample&gt;_0001_SAXS_sub.dat '
                'and _WAXS_sub.dat. The merged Reduction files are still written. A configuration without its Blank is left out '
                '(logged); samples are redone when a new Blank arrives. Do not run the Background app on these samples as well.</span>'
                '<span class="new-tag">added December 2026</span></div>', "html.parser"))
    # defaults of December 2026 (the page shows them until the settings load)
    sel = soup.find(id="m_db")
    if sel is not None:
        for o in sel.find_all("option"):
            if o.has_attr("selected"):
                del o["selected"]
            if o.get("value") == "drop":
                o["selected"] = ""
                o.string = "leave the tile out (default)"
    e = soup.find(id="c2-direct-beam-in-a-panoram-0")
    if e is not None:
        e["value"] = "20"
    e = soup.find(id="c8-compare-with-saxsanalysi-1")
    if e is not None:
        e["value"] = "5"
    sel = soup.find(id="o_when")
    if sel is not None:
        for o in sel.find_all("option"):
            if o.get("value") == "after":
                o["selected"] = ""
            elif o.has_attr("selected"):
                del o["selected"]
    # step 8: name parts
    for i, t in (("e_n2", "(per-frame exports, with \"each frame\" in step 3)"), ("e_n7", "(mm, from the sample stage)")):
        e = soup.find(id=i)
        lab = e.find_parent("label") if e is not None else None
        if lab is not None:
            h = soup.new_tag("span", attrs={"class": "hint"}); h.string = t
            lab.append(h)


def retire_stitched_block(soup) -> None:
    """Step 7's 'stitched 2D image' block repeated what step 8 (2D images: pictures and arrays) and
    step 6 (q-map, cake) do: replaced by a pointer (December 2026 audit)."""
    cb = soup.find(id="p_2d")
    if cb is None:
        return
    lab = cb.find_parent("label")
    blk = lab.find_next_sibling("div", attrs={"data-show": "p_2d:on"})
    note = BeautifulSoup('<span class="hint" style="display:block;margin-top:4px">2D pictures of the panorama and their '
                         'arrays: step 8, 2D images (detector image and q-map). Corrected q-map and cake data: step 6, '
                         'Integration types.</span>', "html.parser")
    lab.replace_with(note)
    if blk is not None:
        blk.decompose()


GUIDE_BACKGROUND = (
    '<div class="gsec"><h4>What it does</h4><p>Per configuration and source: subtracts the Blank measured in that '
    'configuration, then, if asked, divides by the sample\'s areal mass (or thickness) from Beer-Lambert and multiplies '
    'by K from the absolute-scale check. The merge (step 9) then works on these curves.</p></div>'
    '<div class="gsec"><h4>Do</h4><ul><li>Keep <b>Absolute scale: off</b> unless the sample\'s composition is known. '
    'It is optional per sample: samples without a composition (or a thickness) stay relative, and so do the Blank and the standards.</li>'
    '<li><b>Mass (cm²/g)</b> for powders and pellets: needs only the composition. The areal mass m = −ln(T/T<sub>Blank</sub>) / (µ/ρ) '
    'comes from each configuration\'s own T, so each spot gets its own m.</li>'
    '<li><b>Volume (cm⁻¹)</b> for liquids in a capillary: a thickness (capillary diameter), or a density to turn m into t.</li>'
    '<li>Run the absolute-scale check (water or glassy carbon) to get K; without it the units are per mass or per cm but relative.</li></ul></div>'
    '<div class="gsec"><h4>Watch out</h4><ul><li>T/T<sub>Blank</sub> at or above 0.99: −ln T is too uncertain, the sample stays relative (the header says why).</li>'
    '<li>The areal mass from Cu and from Mo at the same distance should agree within 5 %; when they do not, the composition '
    '(µ/ρ) or the spot is wrong, and the files say so.</li>'
    '<li>The composition is a chemical formula (SiO2, Na2Al2Si4O12, H2O); include water or template if the sample holds them.</li>'
    '<li>With "Here (before background)" the files stay relative: the scale needs the Blank subtracted.</li></ul></div>'
    '<div class="gsec"><h4>Check</h4><p>The header of each *_sub.dat lists the units and, per configuration, T/T<sub>Blank</sub>, '
    'µ/ρ, m (with its error) or t, and K; the same goes to the manifest and the Inspect tab.</p></div>'
    '<div class="gsec gref"><h4>References</h4><p>SAXSanalysis <a href="/repo/manuals/SAXSpoint700/vendor_docs/D21IB012EN-H_InstrManual_SAXSanalysis.pdf#page=36" target="_blank">§8.1.2</a> · '
    'Pauw 2013, J. Phys.: Condens. Matter 25, 383201 · µ/ρ: xraydb (Elam, Ravel, Sieber 2002).</p></div>')


def background_step(soup) -> None:
    """Step 8, Background and absolute scale (December 2026): the Blank subtraction (When to merge),
    the units (from step 5's volume / mass pills) and the absolute-scale check move here, before the merge,
    which becomes step 9."""
    c5, c8 = soup.find(id="c5"), soup.find(id="c8")
    if c5 is None or c8 is None or soup.find(id="c8a") is not None:
        return
    hd = c8.select_one(".card-hd")
    card = BeautifulSoup('<div class="card" id="c8a"><div class="card-hd"></div><div class="fg"></div></div>', "html.parser").div
    new_hd = card.select_one(".card-hd")
    for ch in list(hd.children):
        new_hd.append(ch.__copy__() if hasattr(ch, "__copy__") else ch)
    new_hd.select_one(".stepno").string = "8"
    for t in new_hd.find_all(string=True):
        if t.strip() == "Merge and output":
            t.replace_with("Background and absolute scale")
    hd.select_one(".stepno").string = "9"
    fg = card.select_one(".fg")

    def take(cardel, label):
        f = cardel.select_one(":scope > .fg")
        lab = next(x for x in f.find_all("label", recursive=False) if x.get_text(strip=True).startswith(label))
        cell = lab.find_next_sibling()
        return lab.extract(), cell.extract()

    lab, cell = take(c8, "When to merge")
    lab.string = "Background"
    fg.append(lab); fg.append(cell)
    # units: the volume / mass blocks of step 5 under a select
    norm_cell = next(x for x in c5.select(":scope > .fg > label") if x.get_text(strip=True).startswith("Normalise")).find_next_sibling()
    for b in norm_cell.select(".norm-pill"):
        if b.get("data-v") in ("vol", "mass"):
            b.decompose()
    vol = norm_cell.find("div", attrs={"data-show": "pill:spnorm:vol"}).extract()
    mass = norm_cell.find("div", attrs={"data-show": "pill:spnorm:mass"}).extract()
    norm_cell.find("div", attrs={"data-show": "pill:spnorm:vol|mass"}).decompose()
    norm_cell.find("div", attrs={"data-show": "pill:spnorm:rel|vol|mass"})["data-show"] = "pill:spnorm:rel"
    norm_cell.append(BeautifulSoup('<span class="hint" style="display:block;margin-top:4px">Absolute scale (per mass or '
                                   'per volume, Beer-Lambert, × K): step 8, after the Blank is subtracted.</span>', "html.parser"))
    vol["data-show"], mass["data-show"] = "sp-units:volume", "sp-units:mass|volume"
    code = vol.find("code")
    if code is not None:
        code.string = "I = K · (I_sample − I_Blank) / t"
    # one place per sample: the sample table (December 2026). The page keeps only one thickness for all
    # (a capillary) and the protocol's; per-sample thickness, density and composition are table columns.
    sel = vol.find(id="n_dsrc")
    if sel is not None:
        for o in sel.find_all("option"):
            if o.get("value") == "pat":
                o.decompose()
    pat = vol.find("div", attrs={"data-show": "n_dsrc:pat"})
    if pat is not None:
        pat.decompose()
    for h in vol.select(".hint"):
        if h.get_text(strip=True).startswith("without d a file stays relative"):
            h.string = ("one thickness for all (a capillary), or the protocol's; per sample: the thickness_mm column of the "
                        "sample table; without a thickness, t = m / density from the table; without either the sample stays relative")
    blk = mass.find("select", id="n_msrc")
    if blk is not None:
        blk.find_parent("div", class_="ir").decompose()
    for v in ("n_msrc:all", "n_msrc:pat"):
        d = mass.find("div", attrs={"data-show": v})
        if d is not None:
            d.decompose()
    code = mass.find("code")
    if code is not None:
        code.string = "I = K · (I_sample − I_Blank) / m,  m = −ln(T / T_Blank) / (µ/ρ)"
    for h in mass.select(".hint"):
        if h.get_text(strip=True).startswith("µ/ρ from xraydb"):
            h.string = ("µ/ρ from xraydb at the energy of each file; m from each configuration's own T (its own spot), "
                        "error from the T error. Refused (relative) when T / T_Blank ≥ 0.99. Samples without a composition stay relative.")
    units = BeautifulSoup(
        '<label>Absolute scale <span class="new-tag">added December 2026</span></label><div class="cell"><div class="ir">'
        '<select id="sp-units" style="width:280px"><option value="relative" selected>off (keep step 5\'s units, default)</option>'
        '<option value="mass">per mass (cm²/g): powders, pellets</option><option value="volume">per volume (cm⁻¹): liquids, films</option></select></div>'
        '<span class="fnote">On top of step 5\'s normalisation (t, I₀, T, ΔΩ). Optional, per sample: only samples with a composition '
        '(or a thickness) are scaled; the Blank and the standards never are. Only with Background = After background.</span></div>', "html.parser")
    ucell = units.select_one(".cell")
    table = BeautifulSoup(
        '<div class="opt" data-show="sp-units:mass|volume"><div class="subopt">'
        '<div class="ir" style="flex-wrap:wrap"><span class="hint" style="white-space:nowrap">sample table</span><input type="text" id="sp-stable" style="width:240px;flex:0 1 240px" '
        'placeholder="e.g. samples.csv or samples.xlsx">'
        '<button class="btn btn-ghost btn-sm" type="button" onclick="openBrowser(\'sp-stable\',\'file\')">Browse…</button>'
        '<button class="btn btn-ghost btn-sm" type="button" onclick="spTableCheck()">Check</button></div>'
        '<div id="sp-stable-res"></div>'
        '<span class="hint">A CSV or Excel file, one row per sample (or part of a name, any case; the longest match wins): '
        '<b>sample</b>, <b>composition</b> (chemical formula), and for volume units <b>density_g_cm3</b> or <b>thickness_mm</b>; '
        'blank = not given, other columns ignored. Check shows what each sample will use. Read again whenever it changes, '
        'also during a run.</span><span class="new-tag">added December 2026</span></div></div>', "html.parser")
    ucell.insert(1, table); ucell.insert(2, vol); ucell.insert(3, mass)
    fg.append(units)
    lab, cell = take(c5, "Absolute-scale check")
    lab.string = "Absolute-scale check (K)"
    fg.append(lab); fg.append(cell)
    # the absolute scale and its K only with Background = After background (the default)
    for lab in fg.find_all("label", recursive=False):
        if lab.get_text(strip=True).startswith("Absolute"):
            lab["data-row-show"] = lab.find_next_sibling()["data-row-show"] = "o_when:after"
    c8.insert_before(card)


def build() -> str:
    mod = _load_mock()
    soup = BeautifulSoup(mod.SP_SETUP, "html.parser")
    assign_ids(soup)
    replace_demo(soup, mod)
    mark_not_built(soup)
    lock_always(soup)
    add_rows(soup)
    insert_inputs(soup)
    add_msplit(soup)
    update_wording(soup)
    retire_stitched_block(soup)
    mask_table_from_data(soup)
    test_image_button(soup)
    background_step(soup)
    # step 4, SAXSanalysis .xml: an Import button next to the path
    x = soup.find(id="c4-geometry-from-4")
    if x is not None:
        x.insert_after(BeautifulSoup('<button class="btn btn-ghost btn-sm" type="button" onclick="spCalXml()">Import for the distance and source below</button>', "html.parser"))
    css = mod.CSS.replace("</style>", """
.new-tag{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:10px;font-size:11px;font-weight:600;
  background:rgba(var(--accent-rgb,59,130,246),.12);color:var(--accent);white-space:nowrap;text-transform:none;letter-spacing:0}
.nb-tag{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:10px;font-size:11px;font-weight:600;
  background:rgba(var(--sf),.08);color:var(--muted);border:1px dashed var(--border);white-space:nowrap}
#tab-sp-setup [disabled]{opacity:.55;cursor:not-allowed}
/* one size for the text of a setting (as the boxes, .9375rem in every app); a tick box never stretches */
#tab-sp-setup label.inline,#tab-sp-setup .sp-chk label{font-size:.9375rem;font-weight:500;color:var(--txt)}
#tab-sp-setup .cell>label.inline{flex-wrap:nowrap;align-items:flex-start}
#tab-sp-setup .ir>label.inline{flex:0 0 auto;flex-wrap:nowrap}
#tab-sp-setup .ir:has(>label.inline){flex-wrap:wrap}
#sp-stable-res{font-size:14px;line-height:1.45}
#sp-stable-res .warn{color:var(--warn-text)}
#sp-stable-res .st-done{color:var(--ok-text)}
#tab-sp-setup .cell>label.inline>input{margin-top:3px}
#tab-sp-setup label.inline>input[type=checkbox],#tab-sp-setup label.inline>input[type=radio]{flex:0 0 auto}
</style>""")
    gd = dict(mod.GUIDE)
    for a, b in GUIDE_GENERAL:
        gd = {k: v.replace(a, b) for k, v in gd.items()}
    gd["c8a"] = GUIDE_BACKGROUND
    gd["c8"] = gd["c8"].replace("<li>Blank very different between distances: merge after background.</li>",
                                "<li>Blank subtraction and units: step 8, before this merge.</li>")
    guide = json.dumps(gd)
    page = str(soup)
    # wording decided after mockup v23 (December 2026): SAXSpoint files sit in <project>/2D, no 2D/SAXS
    for a, b in (("the project's 2D/SAXS when the reactor copies files", "the project's 2D folder when the reactor copies files"),
                 ("project 2D/SAXS", "project 2D"),
                 (">also a stitched 2D image<", ">also the stitched image as arrays in extra/ (the pictures: step 8, 2D images)<"),
                 ("Mask, leave out, or keep.</td><td>mask, 2 mm</td><td>0.5 to 10 mm</td>",
                  "Leave out (default), mask a disc, or keep. In the tile beside the stop the beam is not behind the beamstop: on the Blank that tile reads 1.3-3.4x the centre tile at every q they share, so a disc is not enough. The other tiles measure the same q.</td><td>leave the tile out</td><td>or a disc of 2 to 30 mm</td>"),
                 ("when a SAXSanalysis 1D export of the same measurement is found",
                  "when a SAXSanalysis 1D export of the same measurement is found (WAXS and Extreme WAXS; its SAXS exports are not in counts)"),
                 ("<h4>Check</h4><p>Test on one file:", "<h4>Check</h4><p>In the Inspect tab after a run (or the test image, step 4):"),
                 ("click the beam on the test image (Test on one file)", "click the beam on the test image (Open the test image below)"),
                 ("Tick the stitched 2D image only to look at the pattern or draw masks.",
                  "To look at the pattern use the 2D images of step 8 (detector and q-map, on by default); the stitched image here only adds its arrays to extra/."),
                 ("In the Background app choose Fixed scale = 1.0: its default (auto) would rescale these data.",
                  "Merging here (before background): in the Background app choose Fixed scale = 1.0, its default (auto) would rescale these data. With After background the subtracted files are written here: do not also run the Background app on these samples."),
                 ("Next, in the Background app on 1D: one Blank for all samples or one per sample, at fixed scale 1.0:",
                  "With When to merge = Here (before background), next in the Background app on 1D: one Blank for all samples or one per sample, at fixed scale 1.0:"),
                 ("Pixel corrections run on the 2D image before integration;",
                  "In a run the geometry (step 4) is worked out first, since the beamstop and holder-shadow masks of step 2 need the beam centre and 2θ; pixel corrections then run on the 2D image before integration;"),
                 ("Ready to watch shows \\u2713 for the data directory; the live log lists each new file",
                  "no warning above the steps; the live log lists each new file")):
        guide, page = guide.replace(a, b), page.replace(a, b)
    # links relative to docs/mockups/ -> the app's read-only /repo/ route (manuals/, docs/)
    for a, b in (("../../manuals/", "/repo/manuals/"), ("../ERROR_PROPAGATION.md", "/repo/docs/ERROR_PROPAGATION.md")):
        guide, page = guide.replace(a, b), page.replace(a, b)
    return ("{# GENERATED by tools/build_saxspoint_panel.py from docs/mockups/build_reduction_mockup_v23.py. "
            "Do not edit by hand. #}\n{% raw %}\n" + css + "\n" + page +
            f"\n<script>window.__GUIDE={guide};</script>\n{{% endraw %}}\n")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--ids" in argv:
        mod = _load_mock()
        soup = BeautifulSoup(mod.SP_SETUP, "html.parser")
        for cid, lab, i in assign_ids(soup):
            e = soup.find(id=i)
            kind = e.name + (f"[{e.get('type')}]" if e.name == "input" else "")
            vals = "|".join(o.get("value", "") for o in e.find_all("option")) if e.name == "select" else e.get("value", "")
            print(f"{cid:6} {lab[:28]:28} {i:34} {kind:16} {vals[:60]}")
        return 0
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
