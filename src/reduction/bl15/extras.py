"""BL 1-5 step 6 and 9 extras: every integration type and output format of the SAXSpoint 700 pipeline.

Per frame, on the same corrected pixels as the radial curve (dark, mask, flat factors, solid angle,
polarisation, the frame's normalisation):

* radial I(q) options: pixel statistic (mean / sigma-clipped mean / median), log-spaced bins, curve ends
  (bins with few pixels), rebinning (every n bins, n per decade), a log-binned copy for fitting;
* sectors (I(q) in +-w deg around chosen azimuths and their opposite), azimuthal I(chi) in a q band,
  cake I(q, chi), q-map I(qx, qy), line cuts through the beam (horizontal, vertical), GISAXS cuts
  I(q_y) along the Yoneda band and I(q_z) at q_y = 0; the 2D ones optionally on an n x n coarser grid;
* exports of the curves (saxspoint.export): ASCII (SAXSanalysis layout), the q-map as 2D ASCII, PDH,
  ATSAS, NXcanSAS (.h5 or zipped .h5z), names from parts (file, sample, index, temperature, xy, date);
* 2D images (saxspoint.images.write): the detector image, the q-map and the cake, in png / jpg / tif /
  pdf / svg, the arrays as npz / 32-bit tif / edf.

Extra curves go to ``1D/<det>/Reduction/extra/<stem>_<det>_<type>.dat`` (2D ones as .txt), exports to
``1D/<det>/exports/<format>/``, images to ``1D/<det>/Reduction/2D/``. chi follows pyFAI (degrees, in
(-180, 180]); q in nm^-1 for every extra (the exports and the SAXSanalysis formats are in 1/nm).
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from ..saxspoint.pixels import bin1d
from ..saxspoint.rebin import rebin_log, rebin_n

INTEGRATION_DEFAULTS = {
    "method": "bbox",               # pixel splitting: bbox (pyFAI's default, as before) / split (full) / no
    "curve_ends": 0.05,             # drop bins with fewer than this x the median pixels per bin (0 = keep all)
    "statistic": "mean",            # mean / clip / median
    "clip_sigma": 3.0, "clip_iter": 5, "percentile": 50.0,
    "log_points": 300,              # npt_mode 'log': points on log-spaced bins
    "rebin": "no", "rebin_n": 3, "rebin_per_decade": 60,
    "fit_copy": False, "fit_copy_points": 250,
    "sectors": False, "sector_centres_deg": [0.0, 90.0], "sector_half_width_deg": 15.0,
    "azimuthal": False, "azimuthal_q": [0.5, 0.8], "azimuthal_bins": 360,
    "cake": False, "cake_bins": [500, 360],
    "qmap": False, "qmap_bins": [500, 500],
    "cuts": False, "cut_dir": "b", "cut_width_px": 5.0, "cut_offset_px": 0.0,
    "gisaxs": False, "alpha_i_deg": 0.2, "yoneda_qz": None, "gi_width": 0.05,
    "coarse_2d": 1,
}
EXPORT_DEFAULTS = {"level": "frame", "ascii": False, "ascii2d": False, "pdh": False, "atsas": False,
                   "nexus": False, "nexus_zip": True, "folder": "", "prefix": "", "postfix": "",
                   "parts": ["file"], "overwrite": True}
IMAGE_DEFAULTS = {"kinds": [], "formats": ["png"], "data": [], "every": "scan"}
METHODS = {"split": ("full", "csr", "cython"), "bbox": ("bbox", "csr", "cython"),
           "no": ("no", "histogram", "cython")}
TO_NM = {"q_nm^-1": 1.0, "q_A^-1": 10.0}


def merged(user: dict | None, defaults: dict) -> dict:
    return {**defaults, **(user or {})}


def method(opt: dict):
    return METHODS.get(str(opt.get("method", "bbox")), METHODS["bbox"])


# ── the corrected pixels of one frame ────────────────────────────────────────
class Pixels:
    """Corrected intensity and variance of the unmasked pixels of one frame, with q (nm^-1), chi (deg)
    and the lab position (mm); also kept as images (NaN where masked) for the 2D outputs."""

    def __init__(self, ai, img, mask, flat, nf, dark=None, solid_angle=True, polarization=None):
        from . import pixels as P                                       # noqa: PLC0415
        sh = img.shape
        sig = img.astype(np.float64) - (dark if dark is not None else 0.0)
        corr = np.full(sh, float(nf))
        if flat is not None:
            corr = corr * flat
        if solid_angle:
            corr = corr * np.asarray(ai.solidAngleArray(sh), np.float64)     # relative, as pyFAI's integrate1d
        if polarization is not None:
            corr = corr * np.asarray(ai.polarization(shape=sh, factor=polarization), np.float64)
        ok = (np.ones(sh, bool) if mask is None else ~np.asarray(mask, bool)) & np.isfinite(sig) & (img >= 0) & (corr > 0)
        self.ok = ok
        self.raw = np.where(ok, img.astype(np.float64), np.nan)             # counts, for the images
        self.V = np.where(ok, sig / corr, np.nan)
        self.VAR = np.where(ok, np.maximum(img, 1.0) / corr ** 2, np.nan)    # Poisson, as pyFAI
        self.Q = np.asarray(ai.qArray(sh), np.float64)                      # nm^-1
        self.CHI = np.degrees(np.asarray(ai.chiArray(sh), np.float64))
        self.X, self.Y, self.Z = (a.astype(np.float64) for a in P.lab_mm(ai, sh))
        self.pixel_mm = float(ai.detector.pixel1) * 1e3
        self.wl_nm = float(ai.wavelength) * 1e9

    def flat(self, *arrays, coarse: int = 1):
        """The unmasked pixels as 1D arrays, optionally averaged over n x n blocks of the image."""
        if coarse > 1:
            n = int(coarse)
            r, c = (self.ok.shape[0] // n) * n, (self.ok.shape[1] // n) * n
            w = self.ok[:r, :c].reshape(r // n, n, c // n, n).sum(axis=(1, 3)).astype(np.float64)
            out = []
            for a in arrays:
                b = np.where(self.ok, a, 0.0)[:r, :c].reshape(r // n, n, c // n, n).sum(axis=(1, 3))
                with np.errstate(invalid="ignore", divide="ignore"):
                    out.append(np.where(w > 0, b / w, np.nan) if a is not self.VAR else np.where(w > 0, b / w ** 2, np.nan))
            good = w > 0
            return [o[good] for o in out]
        return [a[self.ok] for a in arrays]


def axis(ai, shape, unit: str) -> np.ndarray:
    """The radial coordinate of every pixel in the output unit."""
    if unit == "q_A^-1":
        return np.asarray(ai.qArray(shape)) / 10.0
    if unit == "2th_deg":
        return np.degrees(np.asarray(ai.twoThetaArray(shape)))
    if unit == "2th_rad":
        return np.asarray(ai.twoThetaArray(shape))
    return np.asarray(ai.qArray(shape))


# ── the radial curve: statistic, log bins, curve ends, rebinning ─────────────
def pixels_per_bin(ai, shape, static_mask, q, unit) -> np.ndarray:
    """Unmasked pixels whose centre falls in each bin (edges halfway between the bin centres)."""
    if q.size < 2:
        return np.ones(q.size)
    edges = np.concatenate([[q[0] - (q[1] - q[0]) / 2], (q[1:] + q[:-1]) / 2, [q[-1] + (q[-1] - q[-2]) / 2]])
    x = axis(ai, shape, unit)
    sel = ~static_mask if static_mask is not None else np.ones(shape, bool)
    return np.histogram(x[sel], bins=edges)[0].astype(float)


def radial(ai, px: Pixels | None, q, I, s, opt: dict, unit: str, npt_mode: str, static_mask, shape):
    """The final radial curve (q, I, sigma) and what was done to it."""
    notes = []
    if px is not None and (opt["statistic"] != "mean" or npt_mode == "log"):
        x = axis(ai, shape, unit)[px.ok]
        v, var = px.V[px.ok], px.VAR[px.ok]
        lo, hi = float(np.nanmin(x[x > 0])), float(np.nanmax(x))
        edges = (np.logspace(np.log10(lo), np.log10(hi), int(opt["log_points"]) + 1) if npt_mode == "log"
                 else np.linspace(lo, hi, max(len(q), 10) + 1))
        q, I, s, _n = bin1d(x, v, var, edges, stat=opt["statistic"], clip_sigma=opt["clip_sigma"],
                            clip_iter=opt["clip_iter"], percentile=opt["percentile"])
        notes.append(f"{opt['statistic']} of the pixels" + (", log-spaced bins" if npt_mode == "log" else ""))
    q, I, s = np.asarray(q, float), np.asarray(I, float), np.asarray(s, float)
    npix = pixels_per_bin(ai, shape, static_mask, q, unit)
    frac = float(opt.get("curve_ends") or 0)
    keep = np.isfinite(I) & (npix > 0)
    if frac > 0 and keep.any():
        med = np.median(npix[keep])
        keep &= npix >= frac * med
        notes.append(f"bins with fewer than {frac:g} x the median pixels per bin dropped")
    q, I, s, npix = q[keep], I[keep], s[keep], npix[keep]
    if opt["rebin"] == "bin" and int(opt["rebin_n"]) > 1:
        q, I, s = rebin_n(q, I, s, int(opt["rebin_n"]), npix)
        notes.append(f"rebinned every {int(opt['rebin_n'])} bins")
    elif opt["rebin"] == "log":
        q, I, s = rebin_log(q, I, s, per_decade=int(opt["rebin_per_decade"]), npix=npix)
        notes.append(f"rebinned to {int(opt['rebin_per_decade'])} per decade")
    return q, I, s, notes


def rewrite_rows(part: Path, q, I, s, notes=()) -> None:
    """Keep pyFAI's '#' header of a written .dat(.part), put these rows in place of its own."""
    lines = Path(part).read_text(encoding="utf-8").splitlines()
    head = [ln for ln in lines if ln.startswith("#")]
    with open(part, "w", encoding="utf-8") as f:
        col = head.pop() if head and not head[-1].startswith("# -->") and len(head[-1].split()) >= 3 else None
        for h in head:
            f.write(h + "\n")
        for n in notes:
            f.write(f"# BL 1-5: {n}\n")
        if col:
            f.write(col + "\n")
        for a, b, c in zip(q, I, s):
            f.write(f"  {a:.6e}    {b:.6e}   {c:.6e}\n")


# ── the other integration types ──────────────────────────────────────────────
def extras(ai, img, mask, flat, nf, dark, opt: dict, *, unit: str, npt: int, q_range, solid_angle, polarization,
           px: Pixels | None) -> dict:
    """name -> (x, I, sigma) for curves, ("map", qx, qy, M, V) for the q-map, ("cake", q, chi, I) for the cake."""
    out: dict = {}
    kw = dict(unit="q_nm^-1", correctSolidAngle=solid_angle, polarization_factor=polarization, dark=dark,
              flat=flat, mask=mask, normalization_factor=nf, method=method(opt), error_model="poisson")
    qr = None
    if q_range:
        f = TO_NM.get(unit)
        qr = (q_range[0] * f, q_range[1] * f) if f else None
    if opt["sectors"]:
        w = float(opt["sector_half_width_deg"])
        for c0 in opt["sector_centres_deg"]:
            parts = []
            for c in (float(c0), float(c0) + 180.0):
                lo, hi = ((c - w + 180) % 360) - 180, ((c + w + 180) % 360) - 180
                for a, b in ([(lo, hi)] if lo < hi else [(lo, 180.0), (-180.0, hi)]):
                    r = ai.integrate1d(img, npt, azimuth_range=(a, b), radial_range=qr, **kw)
                    parts.append((np.asarray(r.radial), np.asarray(r.intensity), np.asarray(r.sigma)))
            xs = parts[0][0]
            Is = np.array([np.interp(xs, x, i) for x, i, _ in parts])
            ss = np.array([np.interp(xs, x, e) for x, _, e in parts])
            wt = np.where(np.isfinite(ss) & (ss > 0) & np.isfinite(Is) & (Is != 0), 1 / np.where(ss > 0, ss, 1) ** 2, 0)
            den = wt.sum(0)
            good = den > 0
            if good.any():
                out[f"sector{int(round(float(c0)))}"] = (xs[good], (wt * np.nan_to_num(Is)).sum(0)[good] / den[good],
                                                         1 / np.sqrt(den[good]))
    if px is not None and (opt["cake"] or opt["azimuthal"]):
        # from the corrected pixels, not pyFAI's 2D integration: a detector across chi = +-180 (the WAXS
        # detector on the left of the beam) gets no split pixels across the discontinuity this way
        Q, CHI, V, VAR = px.flat(px.Q, px.CHI, px.V, px.VAR, coarse=int(opt.get("coarse_2d") or 1))
        if qr:
            sel = (Q >= qr[0]) & (Q <= qr[1])
            Q, CHI, V, VAR = Q[sel], CHI[sel], V[sel], VAR[sel]
        if opt["cake"] and Q.size:
            nq, nchi = int(opt["cake_bins"][0]), int(opt["cake_bins"][1])
            eq, ec = np.linspace(Q.min(), Q.max(), nq + 1), np.linspace(-180, 180, nchi + 1)
            S = np.histogram2d(CHI, Q, bins=[ec, eq], weights=V)[0]
            N = np.histogram2d(CHI, Q, bins=[ec, eq])[0]
            with np.errstate(invalid="ignore", divide="ignore"):
                out["cake"] = ("cake", 0.5 * (eq[1:] + eq[:-1]), 0.5 * (ec[1:] + ec[:-1]), S / N)
        if opt["azimuthal"]:
            band = (Q >= float(opt["azimuthal_q"][0])) & (Q <= float(opt["azimuthal_q"][1]))
            if band.sum() > 10:
                ec = np.linspace(-180, 180, int(opt["azimuthal_bins"]) + 1)
                x, I, s_, _ = bin1d(CHI[band], V[band], VAR[band], ec)
                out["azimuthal"] = (x, I, s_)
    if px is not None and (opt["qmap"] or opt["cuts"] or opt["gisaxs"]):
        n = int(opt.get("coarse_2d") or 1)
        if opt["qmap"]:
            Q, CHI, V, VAR = px.flat(px.Q, px.CHI, px.V, px.VAR, coarse=n)
            qx, qy = Q * np.cos(np.radians(CHI)), Q * np.sin(np.radians(CHI))
            nx, ny = int(opt["qmap_bins"][0]), int(opt["qmap_bins"][1])
            ex, ey = np.linspace(qx.min(), qx.max(), nx + 1), np.linspace(qy.min(), qy.max(), ny + 1)
            S = np.histogram2d(qy, qx, bins=[ey, ex], weights=V)[0]
            SV = np.histogram2d(qy, qx, bins=[ey, ex], weights=VAR)[0]
            N = np.histogram2d(qy, qx, bins=[ey, ex])[0]
            with np.errstate(invalid="ignore", divide="ignore"):
                out["qmap"] = ("map", 0.5 * (ex[1:] + ex[:-1]), 0.5 * (ey[1:] + ey[:-1]), S / N, SV / N ** 2)
        if opt["cuts"]:
            out.update(line_cuts(px, opt["cut_dir"], float(opt["cut_width_px"]), float(opt["cut_offset_px"]), min(npt, 1000)))
        if opt["gisaxs"]:
            out.update(gisaxs(px, float(opt["alpha_i_deg"]), opt.get("yoneda_qz"), float(opt["gi_width"]), min(npt, 1000)))
    return out


class _quiet:
    def __enter__(self):
        import warnings                                                 # noqa: PLC0415
        self._w = warnings.catch_warnings()
        self._w.__enter__()
        warnings.simplefilter("ignore", RuntimeWarning)

    def __exit__(self, *a):
        self._w.__exit__(*a)


def line_cuts(px: Pixels, which: str = "b", width_px: float = 5, offset_px: float = 0, npt: int = 500) -> dict:
    """Strips through the beam in the lab frame: 'h' horizontal (I against signed q, sign of x), 'v' vertical
    (sign of y), 'b' both. Width and offset in detector pixels."""
    w, off = width_px * px.pixel_mm / 2, offset_px * px.pixel_mm
    X, Y, Q, V, VAR = px.flat(px.X, px.Y, px.Q, px.V, px.VAR)
    out = {}
    for name, sel, coord in (("cut_h", np.abs(Y - off) <= w, Q * np.sign(X)), ("cut_v", np.abs(X - off) <= w, Q * np.sign(Y))):
        if which not in ("b", name[-1]) or sel.sum() < 10:
            continue
        c = coord[sel]
        x, I, s, _ = bin1d(c, V[sel], VAR[sel], np.linspace(c.min(), c.max(), npt + 1))
        out[name] = (x, I, s)
    return out


def gisaxs(px: Pixels, alpha_i_deg: float, yoneda_qz=None, width: float = 0.05, npt: int = 500) -> dict:
    """Grazing incidence (sample surface horizontal, beam along z): exit angles from the lab position of
    each pixel, alpha_f = atan(y / sqrt(x^2 + z^2)) - alpha_i, 2theta_f = atan(x / z);
    q_y = k cos(alpha_f) sin(2theta_f), q_z = k (sin(alpha_f) + sin(alpha_i)). Cuts: I(q_y) along the Yoneda
    band (q_z = yoneda_qz +- width; default the q_z of the strongest scattering off the specular) and I(q_z)
    at q_y = 0 +- width."""
    X, Y, Z, V, VAR = px.flat(px.X, px.Y, px.Z, px.V, px.VAR)
    ai_ = np.radians(alpha_i_deg)
    k = 2 * np.pi / px.wl_nm
    af = np.arctan2(Y, np.hypot(X, Z)) - ai_
    tf = np.arctan2(X, Z)
    qy = k * np.cos(af) * np.sin(tf)
    qz = k * (np.sin(af) + np.sin(ai_))
    out = {}
    if yoneda_qz is None:
        sel = (np.abs(qy) > 3 * width) & (qz > 0)
        if sel.sum() > 50:
            xc, Iz, _, _ = bin1d(qz[sel], V[sel], VAR[sel], np.linspace(qz[sel].min(), qz[sel].max(), 200))
            yoneda_qz = float(xc[np.nanargmax(Iz)]) if xc.size else None
    if yoneda_qz is not None:
        band = np.abs(qz - float(yoneda_qz)) <= width
        if band.sum() > 10:
            out["gi_qy"] = bin1d(qy[band], V[band], VAR[band], np.linspace(qy[band].min(), qy[band].max(), npt + 1))[:3]
    spec = np.abs(qy) <= width
    if spec.sum() > 10:
        out["gi_qz"] = bin1d(qz[spec], V[spec], VAR[spec], np.linspace(qz[spec].min(), qz[spec].max(), npt + 1))[:3]
    return out


def write_dat(path: Path, q, I, s, header: list[str], unit: str = "q_nm^-1") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    with open(part, "w", encoding="utf-8") as f:
        for h in header:
            f.write(f"# {h}\n")
        f.write(f"#       {unit}              I           sigma \n")
        for a, b, c in zip(q, I, s):
            f.write(f"  {a:.6e}    {b:.6e}   {c:.6e}\n")
    part.replace(path)


def write_extras(out_path: Path, ext: dict, source: str) -> list[str]:
    """Each extra next to the frame's .dat, in extra/: curves as .dat, the q-map as SAXSanalysis 2D ASCII,
    the cake as a table (first row q, first column chi)."""
    from ..saxspoint.export import write_ascii_2d                      # noqa: PLC0415
    folder = out_path.parent / "extra"
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, val in ext.items():
        if isinstance(val[0], str) and val[0] == "map":
            _, qx, qy, M, V = val
            gx, gy = np.meshgrid(qx, qy)
            ok = np.isfinite(M)
            p = folder / f"{out_path.stem}_{name}.txt"
            write_ascii_2d(p, gx[ok], gy[ok], M[ok], V[ok])
        elif isinstance(val[0], str) and val[0] == "cake":
            _, q, chi, I = val
            p = folder / f"{out_path.stem}_{name}.txt"
            with open(p, "w") as fh:
                fh.write(f"# cake I(q, chi) of {source}: first row q (nm^-1), first column chi (deg, pyFAI)\n")
                np.savetxt(fh, np.vstack([np.r_[np.nan, q], np.c_[chi, I]]), fmt="%.6e")
        else:
            x, I, s = val
            unit = "chi_deg" if name == "azimuthal" else "q_nm^-1"
            p = folder / f"{out_path.stem}_{name}.dat"
            write_dat(p, x, I, s, [f"BL 1-5 extra integration: {name} of {source}"], unit)
        written.append(str(p))
    return written


# ── exports and 2D images ────────────────────────────────────────────────────
def export_options(d: dict):
    from ..saxspoint.export import ExportOptions                       # noqa: PLC0415
    e = merged(d, EXPORT_DEFAULTS)
    return ExportOptions(ascii=bool(e["ascii"]), ascii2d=bool(e["ascii2d"]), pdh=bool(e["pdh"]), atsas=bool(e["atsas"]),
                         nexus=bool(e["nexus"]), nexus_zip=bool(e["nexus_zip"]), folder=str(e.get("folder") or ""),
                         prefix=str(e.get("prefix") or ""), postfix=str(e.get("postfix") or ""),
                         parts=tuple(e.get("parts") or ("file",)), overwrite=bool(e.get("overwrite", True)))


def any_export(d: dict) -> bool:
    e = merged(d, EXPORT_DEFAULTS)
    return any(e[k] for k in ("ascii", "ascii2d", "pdh", "atsas", "nexus"))


def export(det_root: Path, base: str, q, I, s, unit: str, meta: dict, d: dict, qmap=None) -> list[str]:
    """The curve in every chosen format, in ``det_root/exports/<format>/`` (or the folder given). q in 1/nm."""
    from ..saxspoint.export import _target, export_curve, export_name, write_ascii_2d   # noqa: PLC0415
    f = TO_NM.get(unit)
    if f is None:
        return []                                         # 2theta units: the q formats do not apply
    ex = export_options(d)
    written = export_curve(det_root, base, np.asarray(q) * f, I, s, meta, ex)
    if ex.ascii2d and qmap is not None:
        _, qx, qy, M, V = qmap
        gx, gy = np.meshgrid(qx, qy)
        ok = np.isfinite(M)
        root = Path(ex.folder) if ex.folder else det_root / "exports"
        p = _target(root / "ascii2d", export_name(base, meta, ex), ".txt", ex.overwrite)
        write_ascii_2d(p, gx[ok], gy[ok], M[ok], V[ok])
        written.append(str(p))
    return written


def export_meta(name, ai, corrections: dict, ctemp) -> dict:
    """What the export names and the PDH / NeXus headers use."""
    pos = getattr(name, "position", {}) or {}
    return {"sample": getattr(name, "sample", None), "index": getattr(name, "index", None),
            "frame": getattr(name, "index", None), "wavelength_nm": float(ai.wavelength) * 1e9,
            "sdd_stored_mm": float(ai.dist) * 1e3, "temperature_C": ctemp,
            "sample_x_mm": pos.get("x"), "sample_y_mm": pos.get("y")}


def qmap_cell(px: Pixels) -> float:
    """q-map cell size: a little more than the q step between neighbouring pixels (the largest of the two
    directions, over the detector), so every cell holds at least one pixel. Cells finer than the pixels
    (the old sqrt(N) x 1.1 rule on one detector) left a grid of empty, white cells between pixel rows."""
    qx = px.Q * np.cos(np.radians(px.CHI))
    qy = px.Q * np.sin(np.radians(px.CHI))
    steps = []
    for a in (qx, qy):
        for ax in (0, 1):
            d = np.abs(np.diff(a, axis=ax))
            d = d[np.isfinite(d) & (d > 0)]
            if d.size:
                steps.append(np.percentile(d, 95))
    return 1.15 * max(steps) if steps else 1e-3


def images(px: Pixels, kinds, base: Path, title: str, formats, data) -> list[str]:
    """The detector image (pixels), the q-map and the cake of one frame, in counts per pixel."""
    from ..saxspoint import images as sp_images                       # noqa: PLC0415
    out = []
    for k in kinds:
        if k == "detector":
            r, c = px.raw.shape
            im = {"image": px.raw, "extent": [0, c, r, 0], "origin": "upper",
                  "xlabel": "column (pixel)", "ylabel": "row (pixel)"}
        elif k == "qmap":
            Q, CHI, R = px.flat(px.Q, px.CHI, px.raw)
            qx, qy = Q * np.cos(np.radians(CHI)), Q * np.sin(np.radians(CHI))
            cell = qmap_cell(px)
            nx = int(np.clip(np.ceil((qx.max() - qx.min()) / cell), 50, 2000))
            ny = int(np.clip(np.ceil((qy.max() - qy.min()) / cell), 20, 2000))
            ex, ey = np.linspace(qx.min(), qx.max(), nx + 1), np.linspace(qy.min(), qy.max(), ny + 1)
            S = np.histogram2d(qy, qx, bins=[ey, ex], weights=R)[0]
            N = np.histogram2d(qy, qx, bins=[ey, ex])[0]
            with np.errstate(invalid="ignore", divide="ignore"):
                img = np.where(N > 0, S / N, np.nan)
            im = {"image": img, "extent": [float(ex[0]), float(ex[-1]), float(ey[0]), float(ey[-1])], "origin": "lower",
                  "xlabel": "$q_x$ (nm$^{-1}$)", "ylabel": "$q_y$ (nm$^{-1}$)",
                  "qx": 0.5 * (ex[1:] + ex[:-1]), "qy": 0.5 * (ey[1:] + ey[:-1])}
        elif k == "cake":
            Q, CHI, R = px.flat(px.Q, px.CHI, px.raw)
            eq, ec = np.linspace(Q.min(), Q.max(), 401), np.linspace(-180, 180, 181)
            S = np.histogram2d(CHI, Q, bins=[ec, eq], weights=R)[0]
            N = np.histogram2d(CHI, Q, bins=[ec, eq])[0]
            with np.errstate(invalid="ignore", divide="ignore"):
                img = np.where(N > 0, S / N, np.nan)
            im = {"image": img, "extent": [float(eq[0]), float(eq[-1]), -180.0, 180.0], "origin": "lower", "kind": "cake",
                  "xlabel": "q (nm$^{-1}$)", "ylabel": "χ (°, pyFAI)", "q": 0.5 * (eq[1:] + eq[:-1]),
                  "chi": 0.5 * (ec[1:] + ec[:-1]), "pixels": N}
        else:
            continue
        out += sp_images.write(im, base.with_name(base.name + "_" + k), title=title, formats=formats, data=data)
    return out


def stamp() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")
