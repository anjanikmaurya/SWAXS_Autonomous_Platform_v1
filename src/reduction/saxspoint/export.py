"""Extra exports (step 8, "Also export"; SAXSanalysis §6.1.15) and the comparison with a
SAXSanalysis 1D export. The platform's own .dat files are always written; these are copies.

* ASCII (SAXSanalysis layout): '# 1D Dataset', '# Length', '# X, Y [, YError]', '# Units', then
  comma-separated q, I, sigma; 2D: '# 2D Dataset' ... qx, qy, I, variance (checked on the
  reference ASCII exports).
* PDH (PCG / SAXSquant): title, keywords, 8 integers (number of points first), 2 x 5 reals
  (wavelength in nm as the 4th of the second line), then q I sigma. The header layout follows
  the PCG convention; check one file against a SAXSanalysis .pdh export before relying on it.
* ATSAS: '#' header lines, then q I sigma columns (nm^-1), as primus / gnom read them.
* NeXus: NXcanSAS (SASentry / SASdata: Q, I, Idev), optionally zipped as SAXSanalysis does (.h5z).
Born Again (.pro) is not written: its format is not documented in what we have.
"""
from __future__ import annotations

import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class ExportOptions:
    ascii: bool = False
    ascii2d: bool = False            # the q-map as SAXSanalysis 2D ASCII (written in extra/ with the configuration)
    pdh: bool = False
    atsas: bool = False
    nexus: bool = False
    nexus_zip: bool = True
    folder: str = ""                 # blank: <out>/exports/<format>
    pdh_folder: str = ""
    atsas_folder: str = ""
    nexus_folder: str = ""
    prefix: str = ""
    postfix: str = ""
    parts: tuple = ("file",)         # file (the platform name) / frame / sample / index / sdd / temperature / xy / date
    overwrite: bool = True
    compare: bool = False            # compare with a SAXSanalysis 1D export of the same measurement
    compare_pattern: str = "*_1D_*merge_1D.dat"
    compare_mode: str = "counts"     # counts (like for like with a SAXSanalysis export in counts) / norm
    compare_configs: tuple = ("WAXS", "ExtremeWAXS")   # SAXSanalysis's SAXS exports are not in counts like its
                                                       # WAXS ones (ratio 0.02, shape 20-40 % on all reference samples)
    compare_limit: float = 0.05      # shape: 1-5 % is normal binning difference on the reference data (WAXS within 0.2 % in scale)


def export_name(base: str, meta: dict, opt: ExportOptions) -> str:
    bits = []
    for p in opt.parts:
        if p == "file":
            bits.append(base)
        elif p == "sample":
            bits.append(meta.get("sample") or base)
        elif p == "index" and meta.get("index") is not None:
            bits.append(f"{int(meta['index']):04d}")
        elif p == "sdd" and meta.get("sdd_stored_mm"):
            bits.append(f"{meta['sdd_stored_mm']:.0f}mm")
        elif p == "temperature" and meta.get("temperature_C") is not None:
            bits.append(f"{meta['temperature_C']:.1f}C")
        elif p == "frame" and meta.get("frame") is not None:          # per-frame curves only
            bits.append(f"f{int(meta['frame']):04d}")
        elif p == "xy" and meta.get("sample_x_mm") is not None and meta.get("sample_y_mm") is not None:
            bits.append(f"x{meta['sample_x_mm']:.2f}_y{meta['sample_y_mm']:.2f}")
        elif p == "date":
            bits.append(time.strftime("%Y%m%d"))
    return opt.prefix + "_".join(b for b in bits if b) + opt.postfix


def _target(folder: Path, name: str, ext: str, overwrite: bool) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / f"{name}{ext}"
    n = 2
    while not overwrite and p.exists():
        p = folder / f"{name}_{n}{ext}"
        n += 1
    return p


def write_ascii_1d(path: Path, q, I, s, unit_y: str = "relative") -> None:
    with open(path, "w") as f:
        f.write(f"# 1D Dataset\n# Length: {len(q)}\n# X, Y [, YError]\n# Units: X [1/nm], Y [{unit_y}]\n")
        for a, b, c in zip(q, I, s):
            f.write(f"{float(a)!r},{float(b)!r},{float(c)!r}\n")


def write_ascii_2d(path: Path, x, y, z, var, unit_z: str = "relative") -> None:
    with open(path, "w") as f:
        f.write(f"# 2D Dataset\n# Rows: {len(np.unique(y))}\n# Columns: {len(np.unique(x))}\n# X, Y, Z [, ZVariance]\n"
                f"# Units: X [1/nm], Y [1/nm], Z [{unit_z}]\n")
        for a, b, c, d in zip(x, y, z, var):
            f.write(f"{float(a)!r},{float(b)!r},{float(c)!r},{float(d)!r}\n")


def write_pdh(path: Path, q, I, s, title: str, wavelength_nm: float) -> None:
    with open(path, "w") as f:
        f.write(f"{title}\nSAXS\n")
        f.write("".join(f"{v:10d}" for v in [len(q), 0, 0, 0, 0, 0, 0, 0]) + "\n")
        f.write("".join(f"{v:15.6E}" for v in [0, 0, 0, 0, 0]) + "\n")
        f.write("".join(f"{v:15.6E}" for v in [0, 0, 0, wavelength_nm, 0]) + "\n")
        for a, b, c in zip(q, I, s):
            f.write(f"{a:15.6E}{b:15.6E}{c:15.6E}\n")


def write_atsas(path: Path, q, I, s, title: str) -> None:
    with open(path, "w") as f:
        f.write(f"# {title}\n# q (nm^-1)   I   sigma   (SAXSpoint 700, platform reduction)\n")
        for a, b, c in zip(q, I, s):
            f.write(f"{a:14.6e} {b:14.6e} {c:14.6e}\n")


def write_nxcansas(path: Path, q, I, s, title: str, meta: dict, zipped: bool = True) -> Path:
    import h5py                                                          # noqa: PLC0415
    h5 = path.with_suffix(".h5")
    with h5py.File(h5, "w") as f:
        f.attrs["default"] = "sasentry01"
        e = f.create_group("sasentry01")
        e.attrs.update({"NX_class": "NXentry", "canSAS_class": "SASentry", "version": "1.1", "default": "sasdata01"})
        e["definition"] = "NXcanSAS"
        e["title"] = title
        d = e.create_group("sasdata01")
        d.attrs.update({"NX_class": "NXdata", "canSAS_class": "SASdata", "signal": "I", "I_axes": "Q", "Q_indices": 0})
        d.create_dataset("Q", data=np.asarray(q)).attrs["units"] = "1/nm"
        di = d.create_dataset("I", data=np.asarray(I))
        di.attrs.update({"units": "arbitrary", "uncertainties": "Idev"})
        d.create_dataset("Idev", data=np.asarray(s)).attrs["units"] = "arbitrary"
        inst = e.create_group("sasinstrument")
        inst.attrs.update({"NX_class": "NXinstrument", "canSAS_class": "SASinstrument"})
        src = inst.create_group("sassource")
        src.attrs.update({"NX_class": "NXsource", "canSAS_class": "SASsource"})
        src["radiation"] = "X-ray"
        if meta.get("wavelength_nm"):
            src.create_dataset("incident_wavelength", data=float(meta["wavelength_nm"])).attrs["units"] = "nm"
    if not zipped:
        return h5
    z = path.with_suffix(".h5z")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(h5, h5.name)
    h5.unlink()
    return z


def export_curve(out_root: Path, base: str, q, I, s, meta: dict, opt: ExportOptions) -> list[str]:
    name = export_name(base, meta, opt)
    root = Path(opt.folder) if opt.folder else out_root / "exports"
    written = []
    if opt.ascii:
        p = _target(root / "ascii", name, ".dat", opt.overwrite); write_ascii_1d(p, q, I, s); written.append(str(p))
    sub = lambda fld, d: Path(fld) if fld else root / d                    # noqa: E731
    if opt.pdh:
        p = _target(sub(opt.pdh_folder, "pdh"), name, ".pdh", opt.overwrite); write_pdh(p, q, I, s, name, meta.get("wavelength_nm") or 0.0)
        written.append(str(p))
    if opt.atsas:
        p = _target(sub(opt.atsas_folder, "atsas"), name, ".dat", opt.overwrite); write_atsas(p, q, I, s, name); written.append(str(p))
    if opt.nexus:
        p = _target(sub(opt.nexus_folder, "nexus"), name, ".h5z" if opt.nexus_zip else ".h5", opt.overwrite)
        written.append(str(write_nxcansas(p, q, I, s, name, meta, opt.nexus_zip)))
    return written


# ── comparison with a SAXSanalysis export ────────────────────────────────────
_CFG_TOKEN = {"SAXS": ("_SAXS_",), "WAXS": ("_WAXS_",), "ExtremeWAXS": ("_Extreme_WAXS_",)}


def find_saxsanalysis_export(folder: Path, sample: str, config: str, source: str, pattern: str) -> Path | None:
    """The SAXSanalysis 1D export of one configuration, next to the sample's measurement folders
    (reference names: FAU_SAXS_1D_..., FAU_WAXS_1D_..., FAU_Extreme_WAXS_Cu_1D_...)."""
    short = sample.split("_")[0]
    for p in sorted(folder.glob(pattern)):
        n = p.name
        if not n.startswith(short + "_"):
            continue
        if config == "ExtremeWAXS":
            if f"_Extreme_WAXS_{source}_" in n:
                return p
        elif config == "WAXS":
            # not an Extreme WAXS export, however it is spelled (Extreme_WAXS, Ext_WAXS_Mo, ...)
            if "_WAXS_" in n and not any(t in n for t in ("Extreme", "Ext_", "_Mo_")):
                return p
        elif any(t in n for t in _CFG_TOKEN.get(config, ())) and not any(t in n for t in ("Extreme", "Ext_")):
            return p
    return None


def compare_with_export(q, I, export_path: Path, mode: str = "norm", limit: float = 0.02) -> dict:
    a = np.loadtxt(export_path, delimiter=",", comments="#")
    qe, Ie = a[:, 0], a[:, 1]
    lo, hi = max(q.min(), qe.min()), min(q.max(), qe.max())
    sel = (qe >= lo) & (qe <= hi) & (Ie > 0)
    if sel.sum() < 10:
        return {"export": export_path.name, "pass": None, "note": "no common q range"}
    r = np.interp(qe[sel], q, I) / Ie[sel]
    med = float(np.median(r))
    dev = np.abs(r / med - 1)
    return {"export": export_path.name, "ratio_median": med, "shape_deviation_median": float(np.median(dev)),
            "shape_deviation_90pct": float(np.percentile(dev, 90)), "mode": mode,
            "pass": float(np.median(dev)) <= limit, "limit": limit, "q_range": [float(lo), float(hi)]}
