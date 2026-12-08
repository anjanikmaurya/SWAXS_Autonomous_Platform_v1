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
    # step 1
    "s1name=prot": "sample names from the protocol",
    "s1prot": "experiment protocol (sample names, sequence, T)",
    # step 2
    "m_src=draw": "drawing masks", "m_shape": "drawing masks",
    # step 3
    "f_mode=none": "one .dat per frame", "f_sep": "separate output per input file",
    "f_err=azim": "spread within each ring",
    # step 4
    "g_src=fit": "beamline parameter fit (use the Calibration app, then import the .poni)",
    "g_bc=click": "beam centre by click", "g_al": "image alignment (line beam)",
    "g_qt=gi": "GISAXS q transformation", "g_qc": "q check against the standard",
    # step 5
    "n_std": "absolute-scale check (water / glassy carbon)", "n_sag=cap": "capillary self-absorption",
    # step 6
    "i_qmap": "q-map", "i_cut": "line cuts", "i_gi": "GISAXS cuts",
    "i_auto=log": "log-spaced direct integration (use the copy for fitting)",
    "i_st=clip": "sigma-clipped mean", "i_st=med": "median per bin",
    "i_rb2": "coarser 2D grid", "i_rb1=res": "resampling (display only)",
    # step 7
    "p_2d": "stitched 2D image", "p_gap": "gapless pairs (no gapless data yet)", "p_wm": "SAXS + WAXS module",
    # step 8
    "o_mode=sddr": "distance ranges", "o_late=wait": "waiting for the protocol's configurations",
    "o_when=after": "merging after background (Background app)",
    "e_pdh": "PDH export", "e_atsas": "ATSAS export", "e_nx": "NeXus export", "e_2d": "2D ASCII export",
    "e_ba": "Born Again export", "a_cmp": "comparison with a SAXSanalysis export (use tools/saxspoint_check.py)",
    "c3-combine-frames-0": "median over N frames (the median is over all frames)",
    "c5-transmission-check-0": "T spread over the beam spot (shown in the Test card, not checked per file)",
    "n_dsrc=prot": "thickness from the protocol / recipe",
    "c7-panorama-3": "seam check between tiles",
    "c8-output-files-2": "distance ranges",
    # advanced
    "a_des": "desmearing",
}

NOT_BUILT.update({k: "export name options" for k in
                  ["c8-also-export-3", "c8-also-export-4", "e_n1", "e_n2", "e_n3", "e_n4", "e_n5", "e_n6", "e_n7", "e_ow"]})

# Always applied (shown ticked and locked, as information)
ALWAYS = ["m_gap", "m_pix", "m_neg", "g_rec", "o_keep", "p_on", "i_rad"]

# Rows the real-data check added (December 2026); not in the mockup
ADDED = {
    "c2": ("Holder shadow", '<div class="ir"><select id="sp-shadow"><option value="auto">find it automatically (isotropic samples)</option>'
           '<option value="off">off (oriented samples)</option></select><span class="hint">mask below</span>'
           '<input type="number" id="sp-shr" step="0.05" style="width:70px"><span class="hint">× the bright end of the ring; cut where ≥</span>'
           '<input type="number" id="sp-shc" step="0.05" style="width:70px"><span class="hint">of the ring is shadow</span></div>',
           "Above 2θ = 10°. On the reference Extreme WAXS panoramas the holder hid up to 98 % of the upper tiles; the cut fell at 2θ = 44°."),
    "c6": ("Curve ends", '<div class="ir"><span class="hint">drop bins with fewer than</span><input type="number" id="sp-minfrac" step="0.01" style="width:70px">'
           '<span class="hint">× the median pixels per bin</span></div>', "A bin fed by a few corner pixels is not a measurement."),
    "c7": ("Tiles per panorama", '<div class="ir"><input type="number" id="sp-tiles" style="width:70px"><span class="hint">tiles (3 × 3 = 9)</span></div>', ""),
    "c8": ("Overlaps", '<div class="ir"><select id="sp-ov"><option value="finest">the finest configuration wins (default)</option>'
           '<option value="weighted">weighted average (SAXSanalysis 8.4; uses the weights above)</option></select></div>',
           "Configurations differ in resolution (Bragg peaks) and in the illuminated spot (Extreme WAXS T 0.46 vs 0.37 for FAU): averaging would mix them."),
}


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
    # Ready to watch: filled by /api/saxspoint/scan
    rc = soup.find(id="readyCard")
    t = rc.find("table")
    new = BeautifulSoup('<div id="sp-ready" class="fnote">Set the data directory in step 1; the checks appear here.</div>',
                        "html.parser")
    t.replace_with(new)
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
            b["onclick"] = "spConfig('save')"
        elif txt.startswith("Load from YAML"):
            b["onclick"] = "spConfig('load')"
        elif txt.startswith("Start from a SAXSanalysis template"):
            b["disabled"] = "disabled"
            b.insert_after(BeautifulSoup('<span class="nb-tag">not built yet</span>', "html.parser"))
        elif txt.startswith("Browse"):
            prev = b.find_previous_sibling("input")
            if prev is not None and prev.get("id") and not b.get("onclick"):
                b["onclick"] = f"openBrowser('{prev['id']}','{'file' if 'xml' in prev['id'] or 'poni' in prev['id'] or 'path' in prev['id'] else 'dir'}')"
                b["type"] = "button"


def add_rows(soup) -> None:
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


def build() -> str:
    mod = _load_mock()
    soup = BeautifulSoup(mod.SP_SETUP, "html.parser")
    assign_ids(soup)
    replace_demo(soup, mod)
    mark_not_built(soup)
    lock_always(soup)
    add_rows(soup)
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
</style>""")
    guide = json.dumps(mod.GUIDE)
    page = str(soup)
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
