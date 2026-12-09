"""The sample table for step 8: composition, density and thickness per sample, from a CSV or
Excel file in the project (one row per sample or name pattern), so many samples need no typing.

Columns are found by name, any case and order (extra columns, e.g. notes, are ignored):

    sample        (also: name, pattern, sample name)       part of the sample name, as on the page
    composition   (also: formula)                           chemical formula for mu/rho, e.g. Na2Al2Si4O12
    density       (also: density_g_cm3, rho)                g/cm^3, volume units without a thickness
    thickness_mm  (also: thickness, d_mm)                   mm, volume units

A blank cell means "not given". Read again whenever the file changes (a row added during a run is
used from the next pass). Rows that do not make sense are reported with their row number and left
out; nothing stops the run.
"""
from __future__ import annotations

import csv
from pathlib import Path

COLUMNS = {
    "sample": ("sample", "name", "pattern", "sample name", "sample_name", "samplename"),
    "composition": ("composition", "formula", "chemical formula"),
    "density": ("density", "density_g_cm3", "density (g/cm3)", "density (g/cm^3)", "rho"),
    "thickness_mm": ("thickness_mm", "thickness", "thickness (mm)", "d_mm", "d (mm)"),
}
HEADER = ["sample", "composition", "density_g_cm3", "thickness_mm", "note"]
_CACHE: dict = {}


def resolve(project_root, path: str) -> Path | None:
    if not path:
        return None
    p = Path(path).expanduser()
    return p if p.is_absolute() else Path(project_root) / p


def _rows(p: Path) -> list[list[str]]:
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl                                                   # noqa: PLC0415
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        out = [["" if c is None else str(c).strip() for c in r] for r in ws.iter_rows(values_only=True)]
        wb.close()
        return out
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t") if text.strip() else csv.excel
    return [[c.strip() for c in r] for r in csv.reader(text.splitlines(), dialect)]


def _formula_ok(f: str) -> str:
    try:
        from .absolute import mu_rho                                      # noqa: PLC0415
        v = mu_rho(f, 8047.8)
        return "" if v > 0 else "mu/rho is 0"
    except Exception as e:                                               # noqa: BLE001
        return str(e) or "not a chemical formula"


def _num(v: str):
    if v in ("", None):
        return None
    return float(str(v).replace(",", "."))


def read(p: Path) -> dict:
    """{"rows": [{row, sample, composition, density, thickness_mm}], "errors": [...], "file": ...}.
    Cached on the file's modification time."""
    try:
        mt = p.stat().st_mtime
    except OSError:
        return {"file": str(p), "rows": [], "errors": [f"{p.name}: not found"]}
    hit = _CACHE.get(str(p))
    if hit and hit[0] == mt:
        return hit[1]
    rows, errors = [], []
    try:
        raw = _rows(p)
    except Exception as e:                                               # noqa: BLE001
        raw, errors = [], [f"{p.name}: cannot be read ({e})"]
    head_i = next((i for i, r in enumerate(raw) if any(c.lower() in COLUMNS["sample"] for c in r)), None)
    if raw and head_i is None:
        errors.append(f"{p.name}: no 'sample' column in the header row")
    if head_i is not None:
        head = [c.lower() for c in raw[head_i]]
        col = {k: next((head.index(a) for a in al if a in head), None) for k, al in COLUMNS.items()}
        seen = {}
        for n, r in enumerate(raw[head_i + 1:], start=head_i + 2):
            get = lambda k: r[col[k]].strip() if col[k] is not None and col[k] < len(r) else ""   # noqa: E731
            name = get("sample")
            if not name or name.startswith("#"):
                continue
            rec, bad = {"row": n, "sample": name}, []
            comp = get("composition").replace(" ", "")
            if comp:
                why = _formula_ok(comp)
                (bad.append(f"composition {comp!r}: {why}") if why else rec.__setitem__("composition", comp))
            for k in ("density", "thickness_mm"):
                try:
                    v = _num(get(k))
                    if v is not None and v <= 0:
                        raise ValueError
                    if v is not None:
                        rec[k] = v
                except ValueError:
                    bad.append(f"{k} {get(k)!r} is not a positive number")
            for b in bad:
                errors.append(f"row {n} ({name}): {b}")
            if name in seen:
                errors.append(f"row {n} ({name}): repeats row {seen[name]}; this row is used")
            seen[name] = n
            rows = [x for x in rows if x["sample"] != name] + [rec]
    out = {"file": str(p), "rows": rows, "errors": errors}
    _CACHE[str(p)] = (mt, out)
    return out


def tables(project_root, path: str) -> tuple[dict, dict, dict, dict]:
    """composition_by_name, density_by_name, thickness_by_name and {pattern: row} from the file."""
    p = resolve(project_root, path)
    if p is None:
        return {}, {}, {}, {}
    t = read(p)
    comp = {r["sample"]: r["composition"] for r in t["rows"] if r.get("composition")}
    dens = {r["sample"]: r["density"] for r in t["rows"] if r.get("density")}
    thick = {r["sample"]: r["thickness_mm"] for r in t["rows"] if r.get("thickness_mm")}
    return comp, dens, thick, {r["sample"]: r["row"] for r in t["rows"]}


def match(sample: str, patterns) -> str | None:
    """The longest pattern the sample name contains (as absolute.by_name)."""
    low = sample.lower()
    hits = [p for p in patterns if p and p.strip().lower() in low]   # any case: "fau" finds FAU_C1
    return max(hits, key=len) if hits else None


def write_template(p: Path, samples: list[str], skip: list[str]) -> int:
    """A table with one row per sample of the data folder (the Blank and standards marked in the
    note), to fill in with Excel. Never overwrites an existing file."""
    if p.exists():
        raise FileExistsError(f"{p.name} already exists: open it, or choose another name")
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for s in sorted(set(samples)):
        why = next((k for k in skip if k and k.lower() in s.lower()), "")
        rows.append([s, "", "", "", f"{why}: never scaled" if why else ""])
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl                                                   # noqa: PLC0415
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "samples"
        ws.append(HEADER)
        for r in rows:
            ws.append(r)
        for c, w in zip("ABCDE", (22, 26, 15, 14, 30)):
            ws.column_dimensions[c].width = w
        wb.save(p)
    else:
        with p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(HEADER)
            w.writerows(rows)
    return len(rows)


def overview(s, samples: list[str]) -> dict:
    """What the page shows: the file's rows and errors, and for every sample of the data folder
    the values step 8 will use and where they come from (table row, page, or nothing)."""
    from .absolute import skipped                                         # noqa: PLC0415
    p = resolve(s.project_root, s.sample_table)
    t = read(p) if p is not None else {"file": "", "rows": [], "errors": []}
    by = {r["sample"]: r for r in t["rows"] if r.get("composition") or r.get("thickness_mm")}   # an empty row gives nothing
    page = {**{k: {"composition": v} for k, v in (s.composition_by_name or {}).items()}}
    for k, v in (s.density_by_name or {}).items():
        page.setdefault(k, {})["density"] = v
    out = []
    for name in sorted(set(samples)):
        why = skipped(s, name)
        pg, tb = match(name, page), match(name, by)
        if pg and (not tb or len(pg) >= len(tb)):
            v, src = page[pg], f"page ({pg})"
        elif tb:
            v, src = by[tb], f"row {by[tb]['row']} ({tb})"
        elif s.composition:
            v, src = {"composition": s.composition}, "one for all"
        else:
            v, src = {}, ""
        out.append({"sample": name, "from": src, "never": why, "composition": v.get("composition", ""),
                    "density": v.get("density"), "thickness_mm": v.get("thickness_mm")})
    used = {r["sample"] for r in t["rows"] if any(match(n, [r["sample"]]) for n in samples)}
    return {"file": t["file"], "exists": bool(p and p.is_file()), "rows": len(t["rows"]), "errors": t["errors"],
            "samples": out, "missing": [o["sample"] for o in out if not (o["composition"] or o["thickness_mm"]) and not o["never"]],
            "unused": [r["sample"] for r in t["rows"] if r["sample"] not in used]}
