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
MOCK = ROOT / "tools" / "saxspoint_panel_source.py"   # was docs/mockups/build_reduction_mockup_v23.py
OUT = ROOT / "reduction" / "templates" / "_saxspoint_panel.html"

# Options the backend does not do yet (control ids, after id assignment). Each is shown
# greyed out with a "not built yet" tag; see docs/design/SAXSPOINT_REDUCTION_SPEC.md.
NOT_BUILT = {
    # step 7
    "p_wm": "SAXS + WAXS module (no module data or file format yet)",
    # step 8
    "e_ba": "BornAgain export (its .pro format is not documented here)",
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
           '<div class="ir"><span class="hint">join at q</span>'
           + ''.join(f'<input type="number" id="sp-jq{n}" step="0.1" min="0" placeholder="auto" style="width:72px">' for n in range(1, 6))
           + '<span class="hint">nm⁻¹, in q order, e.g. 4.5 · 15 · 35 (SAXS→WAXS · WAXS→Extreme WAXS Cu · Cu→Mo); blank = automatic</span></div>'
           '<div class="ir"><span class="hint">level at the joins</span><select id="sp-scale" style="width:340px">'
           '<option value="none" data-pill="Keep the absolute scale">keep the absolute scale: every configuration × 1, the factor only reported (default)</option>'
           '<option value="match" data-pill="Scale to match">scale each configuration to match the one before it</option></select></div>'
           '<div class="opt" data-show="sp-scale:match"><div class="ir"><span class="hint">match by</span><select id="sp-mover" style="width:340px">'
           '<option value="fit" data-pill="Fit over the overlap">fit over the whole overlap: weighted least squares, peaks left out (Irena, NIST)</option>'
           '<option value="join" data-pill="Ratio round the join">ratio just round each join, 6 % in q: no step there even where the shapes differ</option></select></div>'
           '<div class="ir opt" data-show="sp-mover:fit"><span class="hint">fit within ±</span><input type="number" id="sp-fitw" step="1" min="0" style="width:60px">'
           '<span class="hint">% of q round each join (0 = the whole overlap)</span>'
           '<label class="inline" style="gap:6px"><input type="checkbox" id="sp-fitbg">'
           '<span>also fit a flat background (offset) of the next configuration</span></label></div></div>'
           '<div class="ir"><span class="hint">warn when the overlap is narrower than</span><input type="number" id="sp-minov" step="0.1" min="0" style="width:60px">'
           '<span class="hint">nm⁻¹, or the levels differ by more than the overlap check above</span></div>',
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
        elif txt.startswith("Start from a SAXSanalysis template"):     # not needed (December 2026)
            b.decompose()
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
        '<label class="inline" style="gap:6px"><input type="checkbox" id="sp-im-q"><span>q-map (q<sub>x</sub>, q<sub>y</sub>, transmission)</span></label>'
        '<label class="inline" style="gap:6px"><input type="checkbox" id="sp-im-cake"><span>cake (q vs azimuthal angle χ)</span></label></div>'
        '<div class="ir"><span class="hint">figures</span>'
        + "".join(f'<label class="inline" style="gap:4px"><input type="checkbox" id="sp-imf-{f}"><span>{f.upper()}</span></label>'
                  for f in ("png", "jpg", "tif", "pdf", "svg"))
        + '<span class="hint">· arrays</span>'
        + "".join(f'<label class="inline" style="gap:4px"><input type="checkbox" id="sp-imd-{f}"><span>{lab}</span></label>'
                  for f, lab in (("npz", "NPZ (with axes)"), ("tif", "TIFF 32-bit"), ("edf", "EDF")))
        + '</div><div class="ir"><span class="hint">folder</span><input type="text" id="sp-im-folder" style="width:220px">'
        '<span class="hint">inside the output folder, e.g. SAXS/Reduction/2D</span></div>',
        "Cake: each q column divided by its mean round the ring, so a change with direction (orientation, texture, holder shadow) shows as colour; 0° = right, 90° = up. "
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


def simplify_overlaps(soup) -> None:
    """Step 9, Overlaps (December 2026, after the users found it confusing): only the four settings that decide the
    merged curve stay in view (join at q, level at the joins, match by, the warnings); the overlap rule, its
    tolerances and the weights of the weighted average go into a closed "Advanced" block. Ids are kept, so saving
    and loading are unchanged."""
    fg = soup.find(id="c8").select_one(":scope > .fg")
    labs = {lab.get_text(" ", strip=True).split(" added")[0]: lab for lab in fg.find_all("label", recursive=False)}
    mw_lab = next((l for t, l in labs.items() if t.startswith("Merge weights")), None)
    ov_lab = next((l for t, l in labs.items() if t.startswith("Overlaps")), None)
    if mw_lab is None or ov_lab is None:
        return
    mw_cell, ov_cell = mw_lab.find_next_sibling(), ov_lab.find_next_sibling()
    w_sel = mw_cell.find(id="o_w")
    chk = mw_cell.find(id="c8-merge-weights-0")
    adv = BeautifulSoup('<details class="sp-adv"><summary>Advanced: how the overlapping points are chosen '
                        '(the defaults are right for most data)</summary><div class="sp-adv-body"></div></details>',
                        "html.parser")
    body = adv.select_one(".sp-adv-body")
    for i in ("sp-ov", "sp-pf", "sp-trim", "sp-wsm", "sp-holes"):
        el = ov_cell.find(id=i)
        if el is not None:
            body.append(el.find_parent("div", class_="ir").extract())
    if w_sel is not None:
        row = BeautifulSoup('<div class="ir"><span class="hint">weighted average only: weights</span></div>', "html.parser").div
        row.append(w_sel.extract())
        body.append(row)
    if chk is not None:                                   # the overlap check joins the other warning
        mo = ov_cell.find(id="sp-minov")
        if mo is not None:
            r = mo.find_parent("div", class_="ir")
            new = BeautifulSoup('<div class="ir"><span class="hint">warn when the levels differ by more than</span></div>',
                                "html.parser").div
            new.append(chk.extract())
            new.append(BeautifulSoup('<span class="hint">% or the overlap is narrower than</span>', "html.parser"))
            new.append(mo.extract())
            new.append(BeautifulSoup('<span class="hint">nm⁻¹ (the file is flagged for review; nothing is changed)</span>', "html.parser"))
            r.replace_with(new)
    mw_cell.decompose(); mw_lab.decompose()
    ov_lab.clear()
    ov_lab.append("Joins and levels")
    fn = ov_cell.find("span", class_="fnote")
    if fn is not None:
        fn.string = ("Only these settings change the merged curve. Each point comes from one configuration (peaks keep "
                     "their resolution); the q ranges used, the factor at each join and any mismatch are in the file header.")
        fn.insert_before(adv)
    else:
        ov_cell.append(adv)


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
    'configuration, then, if asked, divides by the sample\'s areal mass (or thickness) from Beer-Lambert. The result is '
    '<b>absolute</b> (cm²/g or cm⁻¹, per steradian) without any standard: the EIGER2 counts photons and measures I₀ and T '
    'with the same pixels, so the counts cancel (SAXSanalysis 6.2.9, 8.1.2: no calibrant needed). The merge (step 9) then '
    'works on these curves.</p></div>'
    '<div class="gsec"><h4>Do</h4><ul><li>Keep <b>Absolute scale: off</b> unless the sample\'s composition is known. '
    'It is optional per sample: samples without a composition (or a thickness) stay partial absolute (not per mass), and so do the Blank and the standards.</li>'
    '<li><b>Mass (cm²/g)</b> for powders and pellets: needs only the composition. The areal mass m = −ln(T/T<sub>Blank</sub>) / (µ/ρ) '
    'comes from each configuration\'s own T, so each spot gets its own m.</li>'
    '<li><b>Volume (cm⁻¹)</b> for liquids in a capillary: a thickness (capillary diameter), or a density to turn m into t.</li>'
    '<li>Water or glassy carbon is an optional cross-check of that scale (it should give K ≈ 1); a K entered multiplies the result.</li></ul></div>'
    '<div class="gsec"><h4>Watch out</h4><ul><li>T/T<sub>Blank</sub> at or above 0.99: −ln T is too uncertain, the sample is not put per mass (the header says why).</li>'
    '<li>The areal mass from Cu and from Mo at the same distance should agree within 5 %; when they do not, the composition '
    '(µ/ρ) or the spot is wrong, and the files say so.</li>'
    '<li>The composition is a chemical formula (SiO2, Na2Al2Si4O12, H2O); include water or template if the sample holds them.</li>'
    '<li><b>X-ray fluorescence</b> (Mo): Mo Kα (17.5 keV) is above the K edge of Ni (8.3 keV) and its neighbours up to Y, Cu Kα (8.05 keV) is not. '
    'A Ni sample glows under Mo (Ni Kα 7.5 keV), isotropically, so its Mo curve sits on a flat extra level the Blank does not hold; '
    'on the reference zeolites 10-29 % of the Mo level at 20-33 nm⁻¹, and the Cu → Mo ratio 0.73-0.88 instead of about 1. '
    '<i>Auto</i> (default) subtracts it for samples whose composition has such an element: the median of I(Mo) − I(Cu) over the upper '
    'part of their overlap, peaks left out, scale kept 1; afterwards the Cu → Mo ratio is 1.00-1.08. Best is to stop it at the detector: '
    'an energy threshold of about 9 keV for the Mo runs (not recorded in the files; check SAXSdrive).</li>'
    '<li>Absolute, but between measurement settings only within about ±10 % (amorphous SiO₂: 0.92-0.97): each setting sees its own spot '
    'of the sample. The headers say so, with the measured ratios.</li>'
    '<li>With "Here (before background)" the files stay partial absolute: per mass needs the Blank subtracted.</li></ul></div>'
    '<div class="gsec"><h4>Check</h4><p>The header of each *_sub.dat lists the units and, per configuration, T/T<sub>Blank</sub>, '
    'µ/ρ, m (with its error) or t; the same goes to the manifest and the Inspect tab.</p></div>'
    '<div class="gsec gref"><h4>References</h4><p>SAXSanalysis <a href="/repo/manuals/SAXSpoint700/vendor_docs/D21IB012EN-H_InstrManual_SAXSanalysis.pdf#page=36" target="_blank">§8.1.2</a> · '
    'Pauw 2013, J. Phys.: Condens. Matter 25, 383201 · µ/ρ: xraydb (Elam, Ravel, Sieber 2002).</p></div>')


GUIDE_NEW = {   # December 2026 text review: the Guide of steps 1-7 and 9, short; References kept from v23
    "c1": "<div class=\"gsec\"><h4>What it does</h4><p>Where the .h5z files are read from and where the 1D files go. Set once; Watch for new files then reduces each measurement as it is written.</p></div><div class=\"gsec\"><h4>Do</h4><ul><li>Data: the SAXSdrive experiment folder, or the project's 2D folder when the reactor copies the files.</li><li>Leave Output and PONI blank to use the project's 1D/ and poni/.</li><li>Open <b>What is read from a file</b> once: distance, wavelength, exposure, I₀ and T should look right.</li></ul></div><div class=\"gsec\"><h4>Watch out</h4><ul><li>Never point at a SAXSanalysis Processed folder: its files are already averaged.</li><li>Take sample names from the measurement folder: the file's sample_name is often the experiment name.</li><li>Slow network drive: raise File complete (5 s) to 15 s.</li></ul></div><div class=\"gsec\"><h4>Check</h4><p>The live log lists each new file.</p></div>",
    "c2": "<div class=\"gsec\"><h4>What it does</h4><p>Masks pixels without valid signal: module gaps, bad pixels, the beamstop and its arm, the tile beside the beam, the holder shadow.</p></div><div class=\"gsec\"><h4>Do</h4><ul><li>Keep <b>Create automatically</b>. Add a mask file or draw one only for an extra shadow (holder, window), one per distance.</li><li>Beamstop radius: blank = half the stop in the file + 0.3 mm.</li><li>Keep the tile beside the beam <b>left out</b>: there the beam is not behind the stop.</li><li>Holder shadow: per configuration (default off for SAXS, auto for WAXS, brightest directions for Extreme WAXS).</li></ul></div><div class=\"gsec\"><h4>Watch out</h4><ul><li>Beamstop mask too small: a spike at the lowest q; too large: q_min lost.</li><li><b>Anisotropic samples</b> (fibres, films, oriented or flow-aligned material, textured powders): set the holder shadow off for every configuration.</li><li>A drawn mask fits one distance only.</li></ul></div><div class=\"gsec\"><h4>Check</h4><p>Inspect tab after a run: grey covers the stop, arm and gaps; no spike at the lowest q; no gaps in the curve from the shadow cut.</p></div>",
    "c3": "<div class=\"gsec\"><h4>What it does</h4><p>Combines the frames of a measurement and gives every point an error bar, from the raw counts.</p></div><div class=\"gsec\"><h4>Do</h4><ul><li>Keep <b>Average all</b> with <b>Reject outlier frames</b> (5 × MAD on total counts; needs 3 or more frames).</li><li>Spikes in single frames: Average + median. Sample changed: selected frames. Time series: every frame.</li></ul></div><div class=\"gsec\"><h4>Watch out</h4><ul><li>Frame spread as error needs 5 or more frames; with fewer, the counting error is used.</li><li>Do not reject frames of a sample that changes on purpose.</li></ul></div><div class=\"gsec\"><h4>Check</h4><p>The report lists the frames kept and rejected per file.</p></div>",
    "c4": "<div class=\"gsec\"><h4>What it does</h4><p>Turns pixels into q. A wrong distance shifts every size you report.</p></div><div class=\"gsec\"><h4>Do</h4><ul><li>Calibrate every distance and source: AgBeh (first ring 1.076 nm⁻¹) at long distances, LaB₆ or Si at short ones.</li><li>Give each distance and source its calibration (Fit now, a .poni, or the Calibration app). From a SAXSanalysis .xml only the distance is taken.</li><li>Keep the beam centre from the direct-beam image (box ±3 mm) and the q check on (0.5 %).</li></ul></div><div class=\"gsec\"><h4>Watch out</h4><ul><li>The stored distance is only a start: it can be about 12 mm short, which shifts q by up to 20 % at short distances.</li><li>LaB₆ has no ring below 15 nm⁻¹: it cannot calibrate long distances.</li></ul></div><div class=\"gsec\"><h4>Check</h4><p>Inspect tab after a run (or the test image): the standard's rings sit on the overlay; the q check is within its limit.</p></div>",
    "c5": "<div class=\"gsec\"><h4>What it does</h4><p>Puts every file on one scale, I = counts / (t · I₀ · T · ΔΩ), so sample and Blank subtract directly. This is SAXSanalysis' partial absolute scale (§8.1.1): absolute intensity × thickness, no standard needed. Per mass or volume: step 8.</p></div><div class=\"gsec\"><h4>Do</h4><ul><li>Keep <b>I₀ · T · t</b> and all four divisions on.</li><li>Keep detector efficiency on (it matters for Mo) and the transmission check on.</li><li>Keep T relative to the Blank on auto: it corrects a Blank T above 1 at short distances.</li></ul></div><div class=\"gsec\"><h4>Watch out</h4><ul><li>A flagged T means a partly blocked beam or an uneven sample: Needs review.</li><li>Best T ≈ 0.37 (1/e); T near 1 makes the subtraction sensitive; below 0.1 the sample is too thick.</li><li>Polarisation and self-absorption matter only at large angles (Extreme WAXS).</li></ul></div><div class=\"gsec\"><h4>Check</h4><p>Inspect tab after a run: T in the file, the Blank's T and the T used, per configuration.</p></div>",
    "c6": "<div class=\"gsec\"><h4>What it does</h4><p>Turns the image into curves. Radial I(q) feeds the pipeline; every other type goes to extra/.</p></div><div class=\"gsec\"><h4>Do</h4><ul><li>Keep Radial. Oriented samples: Sectors or Azimuthal. Whole pattern: Cake. Grazing incidence: Line cuts or GISAXS.</li><li>Keep the automatic number of points (radial pixels ÷ 2) and the log copy for fitting.</li></ul></div><div class=\"gsec\"><h4>Watch out</h4><ul><li>More points than radial pixels add only noise; resampled points are for display, never for fitting.</li><li>Do not sigma-clip spotty Bragg rings: it removes real intensity.</li></ul></div><div class=\"gsec\"><h4>Number of points</h4><ul><li>Upper limit: one point per radial pixel (beam to farthest corner).</li><li>The beam is about 8 to 17 px wide; 2 to 3 points per beam width is enough, so k = 2 keeps a margin for sharp peaks.</li><li>Averaging n bins lowers σ by about √n and costs resolution: do it on the copy for fitting, not on the pipeline curve.</li></ul></div><div class=\"gsec\"><h4>Check</h4><p>Inspect tab after a run: a smooth 1D curve; extra views in extra/.</p></div>",
    "c7": "<div class=\"gsec\"><h4>What it does</h4><p>Combines the images of several detector positions (panorama tiles, gapless shots) into one measurement.</p></div><div class=\"gsec\"><h4>Do</h4><ul><li>Keep Panorama to 1D: one I(q) from all tiles, each with its own geometry.</li><li>Leave tiles out only for a reason seen in Inspect → Tiles; the tile count is automatic.</li><li>For pictures of the pattern use step 9, 2D images.</li></ul></div><div class=\"gsec\"><h4>Watch out</h4><ul><li>Overlaps must agree within the seam limit (3 σ); a mismatch is flagged.</li><li>The wait counts from the last tile (30 min), then what is there is reduced and flagged.</li></ul></div><div class=\"gsec\"><h4>Check</h4><p>The log gives the tiles used per measurement; Inspect → Tiles compares each tile with the centre one.</p></div>",
    "c8": "<div class=\"gsec\"><h4>What it does</h4><p>Joins the configurations of each sample (SAXS, WAXS, Extreme WAXS Cu and Mo) into the files the platform reads. Every configuration is also written on its own, so you can always choose a q range yourself.</p></div><div class=\"gsec\"><h4>The settings that change the merged curve</h4><ul><li><b>Join at q</b> (up to 5 values, nm⁻¹, in q order): where each configuration hands over to the next, the same for every sample, so a given peak always comes from the same configuration and has the same width in every sample. Blank = automatic (in the valley before a peak, never on one). Reference run: 4.75 · 15 · 33.</li><li><b>Level at the joins</b>: <i>Keep the absolute scale</i> (default): every configuration × 1; the SAXSpoint data are absolute without a standard (<a href=\"/repo/manuals/SAXSpoint700/vendor_docs/D21IB012EN-H_InstrManual_SAXSanalysis.pdf#page=30\" target=\"_blank\">SAXSanalysis §6.2.9 (absolute scale without a standard)</a>), so they should agree within about 10 %; the factor found is only reported. <i>Scale to match</i>: multiply each configuration so it meets the one before it (no step at the join). Use it knowingly: it also hides a real error upstream (T, thickness, Blank, geometry).</li><li><b>Match by</b> (only with Scale to match): <i>Fit over the overlap</i>: a weighted least-squares scale (errors of both curves, peaks left out) within ± the fit width (default 20 %) of q round each join, optionally with a flat background, as Irena and NIST do. <i>Ratio round the join</i>: the ratio of the integrated intensities within ±6 % of the join (peaks keep their area when broadened); best on the reference run (median steps 1.9 / 3.5 / 3.9 %). When a typed join lies beyond the finer configuration's reliable end, the window is placed just below that end; when the window is mostly on peaks (FAU at 15 nm⁻¹), the ratio over the whole overlap is used instead and the header says so (FAU: 0.90 instead of 0.63).</li><li><b>Warn when</b>: the levels at a join differ by more than the given % (default 10), or two configurations share less than the given q range (default 1 nm⁻¹ = 0.1 Å⁻¹). The file is flagged; nothing is changed. A mismatch is reported, never hidden.</li></ul></div><div class=\"gsec\"><h4>Advanced (closed by default)</h4><ul><li><b>Overlap rule</b>: <i>lowest error wins</i> (default): each q range from one configuration, the one with the lowest error per unit q; <i>finest wins</i>: the longest distance wherever it has data; <i>weighted average</i>: point by point (SAXSanalysis §8.4), blurs peaks of different resolution.</li><li><b>Keep the finer configuration while its error is within 1.5 ×</b> the best: a preference for the longer distance; hardly matters with typed joins.</li><li><b>Drop points noisier than 2 ×</b> the best other configuration, <b>average only where smooth</b>, and the <b>weights</b> (∝ normalisation factor = I/σ², or 1/σ²): only for <i>finest</i> and <i>weighted average</i>.</li><li><b>Fill a configuration's gaps</b> (detector module gaps, holder shadow) from the next one: keep it on; the gaps are never bridged by a straight line.</li></ul></div><div class=\"gsec\"><h4>Watch out</h4><ul><li><b>Never join on a peak</b>: the two configurations resolve it differently; the merge moves an automatic join into the valley before the peak (up to 30 % in q).</li><li>For comparing peak widths between samples use fixed joins, or the per-configuration files; merging different resolutions into one curve is what Irena calls \"generally a bad idea\".</li><li>Configurations measured later rewrite the merged file (the old one kept as _v1); downstream apps redo that sample.</li></ul></div><div class=\"gsec\"><h4>Check</h4><p>The file header, section [7], lists the q range of each configuration, the level factor at each join and the overlap ratios; the 4th column says which configuration each point comes from. In Inspect, 1D curves: no step at the joins, no join on a peak.</p></div><div class=\"gsec\"><h4>Methods and references</h4><p><a href=\"https://saxs-igorcodedocs.readthedocs.io/en/stable/Indra/MergeData.html\" target=\"_blank\" rel=\"noopener\">Irena / Nika Merge (Ilavsky)</a> · <a href=\"https://ncnr.nist.gov/programs/sans/pdf/publications/0569.pdf\" target=\"_blank\" rel=\"noopener\">Kline 2006, J. Appl. Cryst. 39, 895 (NIST SANS reduction)</a> · <a href=\"https://bioxtas-raw.readthedocs.io/en/v2.1.3/tutorial/s1_waxs.html\" target=\"_blank\" rel=\"noopener\">BioXTAS RAW, WAXS merging</a> · <a href=\"https://pmc.ncbi.nlm.nih.gov/articles/PMC3523188/\" target=\"_blank\" rel=\"noopener\">Skou, Gillilan &amp; Ando 2014 (overlap of at least 0.1 Å⁻¹)</a> · <a href=\"https://doi.org/10.1107/S1600576717015096\" target=\"_blank\" rel=\"noopener\">Pauw et al. 2017, J. Appl. Cryst. 50, 1800</a></p></div>",
}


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
    norm_cell.append(BeautifulSoup('<span class="hint" style="display:block;margin-top:4px">Already absolute per photon and '
                                   'steradian (photon-counting I₀ and T, no standard needed); per mass or per volume '
                                   '(Beer-Lambert) is step 8, after the Blank is subtracted.</span>', "html.parser"))
    vol["data-show"], mass["data-show"] = "sp-units:volume", "sp-units:mass|volume"
    code = vol.find("code")
    if code is not None:
        code.string = "I = (I_sample − I_Blank) / t"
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
        code.string = "I = (I_sample − I_Blank) / m,  m = −ln(T / T_Blank) / (µ/ρ)"
    for h in mass.select(".hint"):
        if h.get_text(strip=True).startswith("µ/ρ from xraydb"):
            h.string = ("µ/ρ from xraydb at the energy of each file; m from each configuration's own T (its own spot), "
                        "error from the T error. Refused (relative) when T / T_Blank ≥ 0.99. Samples without a composition stay relative.")
    units = BeautifulSoup(
        '<label>Per mass or volume <span class="new-tag">added December 2026</span></label><div class="cell"><div class="ir">'
        '<select id="sp-units" style="width:280px"><option value="relative" selected>off (keep step 5\'s units, default)</option>'
        '<option value="mass">per mass (cm²/g): powders, pellets</option><option value="volume">per volume (cm⁻¹): liquids, films</option></select></div>'
        '<span class="fnote">On top of step 5\'s normalisation (t, I₀, T, ΔΩ). Optional, per sample: only samples with a composition '
        '(or a thickness) are scaled; the Blank and the standards never are. Only with Background = After background.</span></div>', "html.parser")
    ucell = units.select_one(".cell")
    # tabs instead of the drop-down (December 2026): off / per mass / per volume, the details of the one chosen
    # below; the select stays, hidden, as the value the page saves
    sel = units.find("select", id="sp-units")
    tabs = BeautifulSoup('<div class="norm-pills sp-tabs" data-for="sp-units"></div>', "html.parser").div
    for o in sel.find_all("option"):
        bt = soup.new_tag("button", attrs={"class": "norm-pill", "type": "button", "data-v": o.get("value", "")})
        bt.string = {"relative": "Off", "mass": "Per mass (cm²/g)", "volume": "Per volume (cm⁻¹)"}.get(o.get("value"), o.get_text(strip=True))
        tabs.append(bt)
    sel["style"] = "display:none"
    sel.find_parent("div", class_="ir").insert_before(tabs)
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
    off = BeautifulSoup('<div class="opt" data-show="sp-units:relative"><div class="subopt"><span class="hint">'
                        'Step 5\'s units: absolute intensity × thickness (SAXSanalysis partial absolute). Per mass: powders, '
                        'pellets (needs the composition). Per volume: liquids, films (needs a thickness or a density).'
                        '</span></div></div>', "html.parser")
    ucell.insert(2, off); ucell.insert(3, table); ucell.insert(4, vol); ucell.insert(5, mass)
    fg.append(units)
    lab, cell = take(c5, "Absolute-scale check")
    lab.string = "Standard check (optional K)"
    fg.append(lab); fg.append(cell)
    fg.append(BeautifulSoup(
        '<label>X-ray fluorescence <span class="new-tag">added December 2026</span></label><div class="cell"><div class="ir">'
        '<select id="sp-fluor" style="width:340px">'
        '<option value="auto" data-pill="Auto">auto: when the composition has an element Mo excites and Cu does not (Ni, Cu, Zn ... Y)</option>'
        '<option value="on" data-pill="Always">always: for every sample with Cu and Mo at the same distance</option>'
        '<option value="off" data-pill="Off">off</option></select></div>'
        '<span class="fnote">Mo Kα (17.5 keV) makes Ni and its neighbours glow; Cu Kα (8.05 keV) does not. The glow is flat '
        'in q and the Blank does not hold it, so a flat offset, measured where Cu and Mo overlap (upper part, peaks left '
        'out, scale kept 1), is subtracted from the Mo curve. Better still: set the detector threshold above it for Mo '
        '(about 9 keV), which the files do not record.</span></div>', "html.parser"))
    # the absolute scale and its K only with Background = After background (the default)
    for lab in fg.find_all("label", recursive=False):
        if lab.get_text(strip=True).startswith(("Absolute", "Per mass", "Standard check")):
            lab["data-row-show"] = lab.find_next_sibling()["data-row-show"] = "o_when:after"
    c8.insert_before(card)


TEXT_EDITS = [   # December 2026 text review: shorter, precise, general (old normalised text -> new HTML)
    ("scattering image (log; grey = masked; + beam centre)",
     "log image; grey = masked; + = beam centre"),
    ("1D: stored distance (grey) vs calibrated (green); red = the standard's rings",
     "1D: stored distance (grey), calibrated (green); red = the standard's rings"),
    ("Checks the settings on one file before the watch starts (shown here: your two LaB6 files). Draw masks or set the beam centre by click on this image.",
     "Checks the settings on one file. Draw masks or click the beam centre on this image."),
    ("SAXSdrive .h5z files, searched in subfolders. Unpacked to a temporary copy (the .h5z is a zip); the original is never changed.",
     "SAXSdrive .h5z files, subfolders included. Read from a temporary copy; the original is never changed."),
    ("Files or folders matching these (e.g. frames/Lab6/) are not reduced as samples; they are listed in step 4 (geometry) to calibrate with.",
     "Matching files or folders (e.g. frames/LaB6/) are not reduced as samples; step 4 lists them for calibration."),
    ("frames/FAU_C1/FAU_C1_000_SAXS_CuSource/ → FAU_C1; the configuration part (_000_SAXS_CuSource) is dropped",
     "e.g. frames/FAU_C1/FAU_C1_000_SAXS_CuSource/ → FAU_C1 (the configuration part is dropped)"),
    ("In the reference data every file says NizeolitesSWAXS (the experiment name): samples would be mixed.",
     "Often the experiment name, the same for every file: samples would be mixed."),
    ("Index _0001 follows the protocol sequence, else the order of measurement; the SAXSdrive file suffix (_0008, _0011) is not used.",
     "Index _0001: protocol order, else measurement order (not the SAXSdrive file number)."),
    ("So a file SAXSdrive is still writing is never read half-written.",
     "So a file still being written is never read."),
    ("Set up before the measurement starts; Run & monitor → Watch for new files then reduces each measurement as SAXSdrive writes it, like the beamline. Waiting for all tiles: step 7; for all configurations: step 8.",
     "Set up before measuring; Run & monitor → Watch for new files then reduces each measurement as it is written. Waiting for tiles: step 7; for configurations: step 9."),
    ("reads *.Protocol.xml, *.Experiment.xml, Samples.xml next to the data: sample names, sequence, T per measurement",
     "reads *.Protocol.xml, *.Experiment.xml and Samples.xml next to the data: names, sequence, T per measurement"),
    ("Read from each file. A file that says a correction was not applied is flagged.",
     "Read from each file; a file reporting a correction not applied is flagged."),
    ("Text fields are UTF-16 and are decoded; the beam images are stored upside down and are flipped.",
     "UTF-16 text is decoded; the beam images (stored upside down) are flipped."),
    (".edf, .npy or a SAXSanalysis mask; added to the detector mask of the file",
     ".edf, .npy or SAXSanalysis mask, added to the file's detector mask"),
    ("every pixel inside a shape is masked; saved in the PONI directory per distance",
     "every pixel inside a shape is masked; saved per distance in the PONI folder"),
    ("Whichever is chosen, the detector mask of the file is always applied.",
     "The file's detector mask is always applied."),
    ("mm: half the stop in the file (3 mm Ni → 1.5) + 0.3 mm margin for the shadow edge",
     "mm: half the stop size in the file (3 mm → 1.5) + 0.3 mm for the shadow edge"),
    ("0 ≤ I keeps zero-count pixels (valid at high q); the −1 pixels are masked by the detector mask; template 0 to 1e100",
     "0 ≤ I keeps zero-count pixels (valid at high q); −1 pixels are already in the detector mask"),
    ("Some tiles see the direct beam beside the beamstop.",
     "The tile beside the beamstop sees the direct beam."),
    ("Per configuration. Searched above 2θ = 10° (isotropic samples; off for oriented ones), on the image divided by its mean round each ring, so a sharp Bragg ring is not taken for a shadow. Reference zeolites: Extreme WAXS shadowed (57-59 % of the pixels, cut at 2θ = 44-46°), WAXS not (0.01 %). At 59 mm the sample sits in the holder's countersunk hole: from 2θ ≈ 20-25° (short distances, sample next to the detector) each ring also loses 10-30 % smoothly with direction (left and top most, the same on the Blank), too mild to be found as a shadow; brightest directions only (Extreme WAXS default) keeps the part of each ring within 5 % of its brightest 10° wedge: +3 to +11 % at 2θ 24-44° on the reference samples, error bars ×1.1-1.7. Anisotropic samples (fibres, films, oriented gels, textured powders, flow-aligned particles): set every configuration to off. Both the search and the brightest directions assume the same intensity round a ring, and would mask the real anisotropy as shadow.",
     "Per configuration, above 2θ = 10°. Searched on the image divided by its ring mean, so Bragg rings are not taken for shadow. <b>Brightest directions only</b> (Extreme WAXS default): above the 2θ set, keeps the part of each ring within 5 % of its brightest 10° wedge, for short distances where the holder dims each ring by 10-30 % with direction. <b>Anisotropic samples</b> (fibres, films, oriented or flow-aligned material, textured powders): set every configuration to off; both methods assume a ring of equal intensity."),
    ("Computed first, before any normalisation, and carried through every step. The detector has already applied count rate and flat field.",
     "Computed first, from the raw counts, and carried through every step."),
    ("Catches bubbles, beam drops, a sample that changed. Needs 3 or more frames: with 2 it cannot tell which one is wrong.",
     "Catches bubbles, beam drops or a changing sample. Needs 3 or more frames."),
    ("frame spread needs 5 or more frames (Reference Guide §8.4: at least 5 frames for the error bar); with fewer, Poisson is used and the report says so",
     "frame spread needs 5 or more frames (Reference Guide §8.4); with fewer, Poisson is used and reported"),
    ("One calibration per distance and source : Cu and Mo differ in wavelength and beam centre (509.2, 56.1 vs 509.6, 54.6 px).",
     "One calibration per distance and source: Cu and Mo differ in wavelength and beam centre."),
    ("Beamline Parameter Fit Applier files: 478.34 → 490.10 mm, 58.84 → 70.65 mm in the reference data.",
     "Beamline Parameter Fit Applier files (corrected distance per stored distance)."),
    ("(refines distance, beam centre and tilt on ring points, pyFAI; needs wide angles, e.g. LaB₆ at the WAXS position)",
     "(fits distance, beam centre and tilt to the rings with pyFAI; needs wide angles, e.g. LaB₆ at a WAXS distance)"),
    ("Fit at the distance used for samples, or at two distances and interpolate. Also in the Calibration app.",
     "Fit at each distance used, or at two and interpolate. Also in the Calibration app."),
    ("mm to the stored distance (seen at 59 and 478 mm)",
     "mm added to the stored distance"),
    ("The stored distance was 11.8 mm short in the reference data: q is off by about 17 % at 59 mm and 2.4 % at 478 mm. For tests only.",
     "The stored distance can be about 12 mm short: q off by about 17 % at 59 mm and 2.4 % at 478 mm. For tests only."),
    ("The beam image is taken at the centre position; the centre of every panorama tile follows from its detector translation. The beam is 4 mm from the detector edge, so the template box of ±9 mm would be cut off.",
     "The beam image is taken at the centre position; each tile's centre follows from its detector translation."),
    ("click the beam on the test image (Open the test image below); applied to every file",
     "click the beam on the test image (Open the test image below); used for every file"),
    ("from the calibration: 0 unless a geometry fit with \"detector tilt\" or a .poni gave one",
     "from the calibration (0 unless a fit or .poni gives one)"),
    ("The file's meridional_angle (0.65 mrad in the reference data) is shown in step 1 but not applied: it moves q by less than 0.1 %. A fitted tilt is kept only when it lowers the ring rms by 10 % or more.",
     "The file's meridional angle is shown in step 1, not applied (under 0.1 % in q). A fitted tilt is kept only if it lowers the ring rms by 10 % or more."),
    ("SAXSanalysis 6.2.1. Not needed for point collimation.",
     "SAXSanalysis 6.2.1; not needed for point collimation."),
    ("Set automatically when GISAXS is ticked in step 6.",
     "Set automatically by GISAXS in step 6."),
    ("raw counts, as in the SAXSanalysis exports; for comparison only; Background cannot subtract these correctly",
     "raw counts, as in SAXSanalysis exports; for comparison only (cannot be background-subtracted)"),
    ("sample and Blank on one scale (SAXSanalysis 8.1.1). ΔΩ is absolute: pixel area · cos³2θ / L², so distances agree. I₀ in the file is counts of the attenuated beam measurement (×57), used as a relative flux; its absolute meaning is checked against a SAXSanalysis absolute export.",
     "sample and Blank on one scale (SAXSanalysis 8.1.1). ΔΩ = pixel area · cos³2θ / L², so distances agree. I₀ is used as stored (flux_entering_sample), not × the absorber factor: checked on fumed SiO₂ (Porod law and atomic scattering)."),
    ("% (0 = off; strongly scattering samples spread it: LaB₆ about 120 %, FAU 10 %)",
     "% (0 = off; strong scatterers spread it, e.g. LaB₆ about 120 %)"),
    ("Extreme WAXS is not compared: its T differs in the reference data (FAU 0.46 vs 0.37) and I₀ is 2.4 % lower there. A T above 1 (the Blank at 59 mm: 1.026) is always flagged.",
     "Extreme WAXS is not compared (another spot, another T). A T above 1 is always flagged."),
    ("At 59 mm the holder and windows sit next to the detector and add counts round the beam in the transmitted-beam image: the Blank reads T = 1.026 (Cu), 1.019 (Mo); 1.000 at 478 and 1598 mm. T is divided by the Blank's T (the Blank sample from step 8). A beam-core T was tried and is not robust: the beam moves up to 1.2 px with the sample in and its core holds only 15-30 % of the beam.",
     "At short distances the holder and windows add counts round the beam in the transmitted image, so the Blank reads T above 1 (e.g. 1.026). T is then divided by the Blank's T of the same configuration (Blank name: step 8)."),
    ("absorbed fraction 1 − exp(−µ·d/cos 2θ): Cu ≈ 1.00 at all angles; Mo 0.50 at 0°, 0.75 at 60°, 0.87 at 70°. Needed for Mo, and before Mo is merged with Cu.",
     "absorbed fraction 1 − exp(−µ·d/cos 2θ): about 1 for Cu; for Mo 0.50 at 0°, 0.87 at 70°. Needed for Mo, and before merging Mo with Cu."),
    ("longer path through the sample at large angles; matters for Extreme WAXS. Capillary: the exit path through the round cross-section at every pixel (horizontal and vertical angle), with µR from T = exp(−2µR)",
     "longer path through the sample at large angles; matters for Extreme WAXS. Capillary: the exit path through the round cross-section at every pixel (horizontal and vertical angle), with µR from T = exp(−2µR)"),
    ("I(q) over the full azimuth: the curve for the pipeline (1D/SAXS or 1D/WAXS/Reduction)",
     "I(q) over the full azimuth: the pipeline curve (1D/SAXS or 1D/WAXS/Reduction)"),
    ("I(q) in wedges: parallel / perpendicular to flow, stretch or shear",
     "I(q) in wedges, e.g. parallel and perpendicular to flow"),
    ("Everything except Radial goes to …/Reduction/extra/, so Average, Background and Quality never mix it in. Ticking GISAXS sets the GISAXS q transformation in step 4.",
     "All but Radial go to …/Reduction/extra/, so other apps never mix them in. GISAXS also sets the GISAXS q transformation (step 4)."),
    ("worked out per configuration from its geometry; shown here for the reference data, estimated from the q range of the SAXSanalysis exports",
     "per configuration, from its geometry"),
    ("the same width for every configuration; best for panoramas",
     "the same bin width everywhere; best for panoramas"),
    ("points over the q range (1000 in the reference template)",
     "points over the q range"),
    ("points, equally spaced in log q; integrated directly, each pixel counted once",
     "points, log-spaced in q; each pixel counted once"),
    ("More points than pixels along the radius add no information. See the Guide for the reasoning.",
     "More points than pixels along the radius add no information (see the Guide)."),
    ("Merges n × n pixels for the cake, q-map and stitched image only, to make faint 2D features visible. Never applied to the 1D curve (SAXSanalysis Binning 2D, sequential).",
     "Merges n × n pixels for the cake, q-map and stitched image only; never for the 1D curve."),
    ("bins → one, weighted by pixel counts; errors propagated (SAXSanalysis 6.1.10)",
     "bins → one, weighted by pixel counts; errors propagated"),
    ("interpolates: points are correlated and can outnumber the data. For display and grid matching only, never for fitting (SAXSanalysis 6.1.11).",
     "Interpolated points are correlated: for display and grid matching only, never for fitting."),
    ("written as extra/<name>_log.dat, so no app mistakes it for a sample; the full-resolution .dat stays the pipeline file",
     "written as extra/<name>_log.dat; the full-resolution .dat stays the pipeline file"),
    ("min after the last tile arrived; then reduce what is there and flag it",
     "min after the last tile; then reduce what is there and flag it"),
    ("A 9-tile panorama took 18 to 22 min in the reference data.",
     "e.g. a 3 × 3 panorama takes about 20 min."),
    ("2D pictures of the panorama and their arrays: step 8, 2D images (detector image and q-map). Corrected q-map and cake data: step 6, Integration types.",
     "Panorama pictures and arrays: step 9, 2D images. Corrected q-map and cake data: step 6."),
    ("Untick a tile to leave it out of the 1D curve of that configuration in every measurement (the panorama as seen from the sample: top row 20-22, centre 11). The centre tile is always used; the tile beside the direct beam is left out by step 2. For one measurement only, use Inspect → Tiles. A change makes the next pass reduce those measurements again. Full panorama: blank = automatic (the grey number: the most tiles any measurement of that kind has in the data folder; while the newest tile is under 5 min old a measurement waits, since more may come); a number fixes it for that configuration, source and distance.",
     "Untick a tile to leave it out of every measurement of that configuration (seen from the sample: top row 20-22; centre 11, always used). The tile beside the beam is left out by step 2; for one measurement use Inspect → Tiles. <b>Full panorama</b>: blank = automatic (the grey number: the most tiles found; a measurement waits while its newest tile is under 5 min old); a number fixes it. Changes apply on the next pass."),
    ("Each configuration minus the Blank's same configuration and source, at scale 1 (both are already divided by t, I₀, T and ΔΩ), then merged with the rules below: 1D/SAXS/Subtracted/<sample>_0001_SAXS_sub.dat and _WAXS_sub.dat. The merged Reduction files are still written. A configuration without its Blank is left out (logged); samples are redone when a new Blank arrives. Do not run the Background app on these samples as well.",
     "Each configuration minus the Blank's same configuration and source, at scale 1, then merged (step 9) into 1D/&lt;det&gt;/Subtracted/&lt;sample&gt;_0001_&lt;det&gt;_sub.dat. The unsubtracted merged files are still written. A configuration without its Blank is left out (logged); samples are redone when a Blank arrives. Do not also run the Background app on these samples."),
    ("A CSV or Excel file, one row per sample (or part of a name, any case; the longest match wins): sample , composition (chemical formula), and for volume units density_g_cm3 or thickness_mm ; blank = not given, other columns ignored. Check shows what each sample will use. Read again whenever it changes, also during a run.",
     "CSV or Excel, one row per sample (or part of a name; any case; the longest match wins). Columns: <b>sample</b>, <b>composition</b> (chemical formula), and for volume units <b>density_g_cm3</b> or <b>thickness_mm</b>. Blank cell = not given. Read again when it changes, also during a run."),
    ("the protocol sample thickness (0 in the reference data) or the recipe in autonomous runs",
     "the protocol's sample thickness, or the recipe's in autonomous runs"),
    ("one thickness for all (a capillary), or the protocol's; per sample: the thickness_mm column of the sample table; without a thickness, t = m / density from the table; without either the sample stays relative",
     "One thickness for all (e.g. a capillary) or the protocol's. Per sample: thickness_mm in the sample table, else t = m / density. Without either: not per volume."),
    ("µ/ρ from xraydb at the energy of each file; m from each configuration's own T (its own spot), error from the T error. Refused (relative) when T / T_Blank ≥ 0.99. Samples without a composition stay relative.",
     "µ/ρ from xraydb at each file's energy; m from each configuration's own T, with its error. Not per mass when T / T_Blank ≥ 0.99 or without a composition."),
    ("On top of step 5's normalisation (t, I₀, T, ΔΩ). Optional, per sample: only samples with a composition (or a thickness) are scaled; the Blank and the standards never are. Only with Background = After background.",
     "On top of step 5's normalisation, which is already absolute per photon and steradian (no standard needed). Only samples with a composition (or thickness) are scaled, never the Blank or standards. Needs Background = After background."),
    ("All configurations are merged once over the whole q range (overlaps decided there), then that one curve is cut. One value gives the usual <sample>_0001_SAXS.dat (below) and _WAXS.dat (above); several give <sample>_q0_0001_SAXS.dat, _q1_… (below 7 nm⁻¹ in 1D/SAXS, above in 1D/WAXS). With the point-by-point merge used here the numbers equal those of \"split at q\"; this choice fixes the order (merge, then cut), allows several cuts, and keeps the merged curve.",
     "All configurations are merged over the whole q range, then cut. One value gives &lt;sample&gt;_0001_SAXS.dat (below) and _WAXS.dat (above); several give _q0_, _q1_ … files (below 7 nm⁻¹ in 1D/SAXS). Same numbers as split at q, and the merged curve can be kept."),
    ("one file per range; ranges below 7 nm⁻¹ in 1D/SAXS, the others in 1D/WAXS",
     "one file per range; below 7 nm⁻¹ in 1D/SAXS, the others in 1D/WAXS"),
    ("one file per distance: …_1598mm (1D/SAXS), …_478mm and …_59mm (1D/WAXS)",
     "one file per distance, e.g. …_1598mm (1D/SAXS), …_59mm (1D/WAXS)"),
    ("SAXSanalysis SAXS WAXS merge: all data in one distance range are merged into one file",
     "SAXSanalysis SAXS WAXS merge: one file per distance range"),
    ("the old file is kept as …_v1, the new one replaces it, and Average, Background and Quality are told to redo that sample",
     "the old file is kept as …_v1; Average, Background and Quality redo that sample"),
    ("needs the protocol; without one, falls back to rewrite",
     "needs the protocol; without one, rewrites"),
    ("Configurations may come hours apart: in the reference data all samples were measured at SAXS and WAXS on 29 Oct, Extreme WAXS Cu and Mo the next day (27 h in all).",
     "Configurations can arrive hours apart (e.g. Extreme WAXS the next day)."),
    ("∝ normalisation factor (= I/σ² for counting errors), as SAXSanalysis 8.4",
     "∝ normalisation factor (= I/σ² for counting errors), SAXSanalysis 8.4"),
    ("needed for \"after background\", so it stays on",
     "needed for After background, so always on"),
    ("the name options of SAXSanalysis Export ASCII / PDH / ATSAS; the platform .dat keeps the beamline name",
     "SAXSanalysis export name options (ASCII / PDH / ATSAS); the platform .dat keeps the beamline name"),
    ("Cake: each q column divided by its mean round the ring, so a change with direction (orientation, texture, holder shadow) shows as colour; 0° = right, 90° = up. "
        "Counts per pixel summed over the frames used; every measured pixel shown (the holder shadow is left in, as a check of the 2θ cut); overlaps from one tile; colour scale from the data. Names: <sample>_<config>_<source>_0001_detector.png, _qmap.png.",
     "Counts per pixel over the frames used; every measured pixel shown (holder shadow included, to check the 2θ cut); colour scale from the data. Cake: the same counts against q and the azimuthal angle χ (2° bins; 0° right, 90° up). Names: &lt;sample&gt;_&lt;config&gt;_&lt;source&gt;_0001_detector.png, _qmap.png, _cake.png."),
    ("Every step and value in processing order, the checks, and the comparison (ISO 17867).",
     "Every step and value in order, the checks and the comparison (ISO 17867)."),
    ("The beamline pattern (keyword, index, detector): Average and Quality read them unchanged.",
     "Beamline naming (keyword, index, detector): Average and Quality read them unchanged."),
    ("Raw beamline values only, as numbers (the parser keeps numbers only), like the 1-5 footer. T, ΔΩ, normalisation, thickness and the calibration used go to the manifest.",
     "Raw beamline values only, as numbers, like the 1-5 footer. T, ΔΩ, normalisation, thickness and calibration go to the manifest."),
    ("With When to merge = Here (before background), next in the Background app on 1D: one Blank for all samples or one per sample, at fixed scale 1.0: choose Fixed scale = 1.0 in the Background app (it defaults to auto, which would rescale these already-normalised data). Mo is paired with the Mo Blank. Dispersions above about 1 vol %: solvent scaled by its volume share.",
     "With Background = Here (before background): subtract in the Background app at Fixed scale = 1.0 (its default, auto, would rescale these normalised data); Mo with the Mo Blank. Dispersions above about 1 vol %: scale the solvent by its volume share."),
]


def apply_text_edits(page: str) -> str:
    """Replace the text of notes, hints and options whose (whitespace-normalised) text matches."""
    soup = BeautifulSoup(page, "html.parser")
    todo = dict(TEXT_EDITS)
    done = set()
    for e in soup.select("#tab-sp-setup .fnote, #tab-sp-setup .hint, #tab-sp-setup .st-rev, #tab-sp-setup .fromfile, "
                         "#tab-sp-setup .eq-desc, #tab-sp-setup .subopt > span, #tab-sp-setup option, "
                         "#testCard .hint, #testCard .fnote, #testCard span"):
        t = " ".join(e.get_text(" ", strip=True).split())
        if t in todo:
            e.clear()
            e.append(BeautifulSoup(todo[t], "html.parser"))
            done.add(t)
    missing = [a for a in todo if a not in done]
    if missing:
        raise SystemExit("text edits that matched nothing:\n" + "\n".join(missing))
    return str(soup)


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
    simplify_overlaps(soup)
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
.sp-file-note{margin:0 0 12px;padding:10px 14px;border-radius:8px;font-size:.9375rem;line-height:1.5;border:1px solid var(--border)}
.sp-file-note.warn{border-color:var(--warn-text);background:rgba(var(--warn-rgb,217,119,6),.10)}
.sp-file-note.info{background:rgba(var(--accent-rgb,59,130,246),.08)}
.sp-file-note .btn{margin-left:6px}
#tab-sp-setup details.sp-adv{margin-top:10px;border:1px solid var(--border);border-radius:8px;padding:6px 10px}
#tab-sp-setup details.sp-adv>summary{cursor:pointer;font-size:.875rem;color:var(--muted);font-weight:600}
#tab-sp-setup details.sp-adv[open]>summary{margin-bottom:6px}
#sp-stable-res .warn{color:var(--warn-text)}
#sp-stable-res .st-done{color:var(--ok-text)}
#tab-sp-setup .cell>label.inline>input{margin-top:3px}
#tab-sp-setup label.inline>input[type=checkbox],#tab-sp-setup label.inline>input[type=radio]{flex:0 0 auto}
</style>""")
    gd = dict(mod.GUIDE)
    for a, b in GUIDE_GENERAL:
        gd = {k: v.replace(a, b) for k, v in gd.items()}
    for k, v in GUIDE_NEW.items():                       # keep only the References section of v23
        ref = re.search(r'<div class="gsec gref">.*?</div>', gd.get(k, ""), re.S)
        gd[k] = v + (ref.group(0) if ref else "")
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
    page = apply_text_edits(page)
    return ("{# GENERATED by tools/build_saxspoint_panel.py from tools/saxspoint_panel_source.py (mockup v23). "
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
