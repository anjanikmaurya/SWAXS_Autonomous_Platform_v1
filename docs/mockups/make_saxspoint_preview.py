"""
docs/mockups/make_saxspoint_preview.py: read real SAXSdrive .h5z files (read only)
and write the small preview data the reduction mockup (v3) shows.

For each file: the values the reduction reads (with their path in the file), the
scattering image (log, masked), the two beam images and the transmission map
over the beam spot, the 1D curve with the geometry stored in the file and, when
LaB6 rings are on the detector, with the distance fitted from the rings.

    python docs/mockups/make_saxspoint_preview.py <file.h5z> [...]  ->  docs/mockups/data/saxspoint_preview.json

The .h5z is a zip container: it is unpacked to a temporary folder, never changed.
Findings this reproduces (LaB6, Nov 2026): the beam images are stored upside
down relative to the data; masked pixels are -1 in the data AND flagged in
pixel_mask (two pixels only in the data); text fields are UTF-16; the stored
distance at the short setting is about 20 % short of the LaB6 fit.
"""
from __future__ import annotations

import base64
import io
import json
import sys
import tempfile
import warnings
import zipfile
from pathlib import Path

import h5py
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt                     # noqa: E402
from matplotlib.colors import LogNorm               # noqa: E402

warnings.filterwarnings("ignore")
OUT = Path(__file__).with_name("data") / "saxspoint_preview.json"
LAB6_A = 0.415692                                    # nm, LaB6 lattice (NIST SRM 660 series)
PX = 7.5e-5


def png(fig) -> str:
    b = io.BytesIO(); fig.savefig(b, format="png", dpi=80, bbox_inches="tight", pad_inches=0.02); plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def txt(ds) -> str:
    """SAXSdrive stores text as UTF-16 in byte arrays (and some as |S strings)."""
    a = np.asarray(ds)
    if a.dtype.kind == "S":
        return a.ravel()[0].decode("utf-8", "replace")
    return bytes(a.ravel()).decode("utf-16-le", "replace").split("\0")[0]


def integrate(img, bad, L, cx, cy, lam):
    from pyFAI.detectors import Detector
    from pyFAI.integrator.azimuthal import AzimuthalIntegrator
    ai = AzimuthalIntegrator(dist=L, poni1=(cy + .5) * PX, poni2=(cx + .5) * PX,
                             detector=Detector(PX, PX, max_shape=img.shape), wavelength=lam)
    q, I = ai.integrate1d(img, 1200, mask=bad, unit="q_nm^-1")
    return q, np.nan_to_num(I)


def fit_distance(img, bad, Lf, cx, cy, lam):
    """Distance from the LaB6 rings (centre from the file); None if no ring is on the detector."""
    from scipy.signal import find_peaks
    qexp = np.array([2 * np.pi * np.sqrt(n) / LAB6_A for n in (1, 2, 3, 4, 5, 6)])
    best = None
    for L in np.arange(Lf * 0.7, Lf * 1.5, Lf * 0.005):
        q, I = integrate(img, bad, L, cx, cy, lam)
        base = np.convolve(I, np.ones(41) / 41, "same")
        pk, _ = find_peaks(I - base, prominence=0.5, distance=8)
        qv = [x for x in qexp if x < q.max() * 0.98]
        if len(pk) < 2 or len(qv) < 2:
            continue
        s = float(np.mean([np.min(abs(q[pk] - x)) for x in qv]))
        if best is None or s < best[0]:
            best = (s, L)
    return None if best is None or best[0] > 0.15 else {"L": best[1], "dq": best[0]}


def one(path: Path, tmp: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        inner = [n for n in z.namelist() if n.endswith(".h5")][0]
        z.extract(inner, tmp)
    with h5py.File(tmp / inner, "r") as h:
        e = h["entry"]; det = e["instrument/detector"]
        d = e["data/data"][()].astype(float); m = det["pixel_mask"][()]
        db = e["data/direct_beam_image"][0].astype(float)[::-1]       # stored upside down
        tb = e["data/transmitted_beam_image"][0].astype(float)[::-1]
        L = float(det["distance"][0]); lam = float(e["data/wavelength"][0])
        cx = -float(det["x_translation"][0]) / PX; cy = -float(det["height"][0]) / PX
        bad = ((d < 0).any(0) | (m != 0)); img = d.clip(0).mean(0)
        g = lambda p: float(np.asarray(e[p]).ravel()[0])
        meta = [
            ["Image stack", "entry/data/data", f"{d.shape[0]} × {d.shape[1]} × {d.shape[2]} int32"],
            ["Exposure per frame", "entry/data/count_time", f"{g('data/count_time'):g} s"],
            ["Flux entering (I₀)", "entry/data/flux_entering_sample", f"{g('data/flux_entering_sample'):.4g} cts"],
            ["Flux exiting", "entry/data/flux_exiting_sample", f"{g('data/flux_exiting_sample'):.4g} cts"],
            ["Transmission T", "entry/data/transmittance", f"{g('data/transmittance'):.4f} ± {np.sqrt(g('data/transmittance_variance')):.1e}"],
            ["Attenuator (beam measurement)", "instrument/attenuator/low_absorber_attenuation", f"{g('instrument/attenuator/low_absorber_attenuation'):g}"],
            ["Wavelength", "entry/data/wavelength", f"{lam * 1e9:.5f} nm"],
            ["Distance (stored)", "instrument/detector/distance", f"{L * 1e3:.2f} mm"],
            ["Detector x / height", "instrument/detector/x_translation, height", f"{det['x_translation'][0] * 1e3:.2f} / {det['height'][0] * 1e3:.2f} mm"],
            ["Beam centre (derived)", "x = −x_translation/px, y = −height/px", f"{cx:.1f}, {cy:.1f} px"],
            ["Tilt", "instrument/detector/meridional_angle", f"{float(det['meridional_angle'][0]) * 1e3:.2f} mrad"],
            ["Pixel size", "instrument/detector/x_pixel_size", f"{float(det['x_pixel_size'][()]) * 1e6:.0f} µm"],
            ["Detector", "instrument/detector/description", txt(det["description"])],
            ["Applied by detector", "countrate / flatfield / pixel_mask _applied",
             f"{int(det['countrate_correction_applied'][()])} / {int(det['flatfield_applied'][()])} / {int(det['pixel_mask_applied'][()])}"],
            ["Masked pixels", "pixel_mask ≠ 0, or data < 0", f"{int(bad.sum())}"],
            ["Beamstop", "instrument/beam_stop/size", f"{float(e['instrument/beam_stop/size'][()]) * 1e3:g} mm"],
            ["Slits front / rear", "instrument/front_slits, rear_slits", f"{float(e['instrument/front_slits/x_gap'][()]) * 1e3:.2f} / {float(e['instrument/rear_slits/x_gap'][()]) * 1e3:.2f} mm"],
            ["Source", "instrument/source", f"{txt(e['instrument/source/name'])}, {float(e['instrument/source/voltage'][()]) / 1e3:.0f} kV, {float(e['instrument/source/current'][()]) * 1e3:.1f} mA"],
            ["Sample name / position", "entry/sample/sample_name, row, column", f"{txt(e['sample/sample_name'])} · {txt(e['sample/sample_row'])}{txt(e['sample/sample_column'])}"],
            ["Environment, temperature", "entry/sample/ambient_status, sample_temperature", f"{txt(e['sample/ambient_status'])}, {g('sample/sample_temperature') - 273.15:.1f} °C"],
            ["Sample thickness", "entry/sample/sample_thickness", f"{g('sample/sample_thickness'):g} m (not set)"],
            ["File time", "file attribute file_time", str(h.attrs.get("file_time", b"")).strip("b'")[:19]],
        ]
        # images
        cm = plt.get_cmap("inferno").copy(); cm.set_bad("#5a5a5a")
        im = np.ma.masked_where(bad | (img <= 0), img)
        fig, ax = plt.subplots(figsize=(4.2, 4.3)); ax.imshow(im, norm=LogNorm(vmin=max(im.min(), .3), vmax=im.max()), cmap=cm)
        ax.plot(cx, cy, "+", color="cyan", ms=12, mew=2); ax.set_xticks([]); ax.set_yticks([]); img_png = png(fig)
        y0, x0 = np.unravel_index(db.argmax(), db.shape); w = 14; sl = (slice(y0 - w, y0 + w + 1), slice(x0 - w, x0 + w + 1))
        D, Tb = db[sl], tb[sl]; vmax = D.max()
        beams = []
        for A in (D, Tb):
            fig, ax = plt.subplots(figsize=(2.2, 2.2)); ax.imshow(np.clip(A, 1, None), norm=LogNorm(vmin=vmax * 1e-3, vmax=vmax), cmap="viridis")
            ax.set_xticks([]); ax.set_yticks([]); beams.append(png(fig))
        sig = D > vmax * .05; R = np.where(sig, Tb / np.maximum(D, 1), np.nan)
        fig, ax = plt.subplots(figsize=(2.2, 2.2)); ax.imshow(R, vmin=0, vmax=1.05, cmap="RdYlGn"); ax.set_xticks([]); ax.set_yticks([]); tmap = png(fig)
        T_file = g("data/transmittance"); T_img = float(Tb.clip(0).sum() / D.clip(0).sum())
        left = float(np.nansum(Tb[:, :w]) / np.nansum(D[:, :w])); right = float(np.nansum(Tb[:, w + 1:]) / np.nansum(D[:, w + 1:]))
        # clipping of the empty beam: how round is it? (fraction of the bounding disc filled)
        yy, xx = np.indices(D.shape); rr = np.hypot(xx - w, yy - w); half = D > vmax / 2
        fill = float(half.sum() / max(1, (rr <= np.sqrt(half.sum() / np.pi)).sum()))
        check = {"T_file": T_file, "T_images": T_img, "spot_min": float(np.nanmin(R)), "spot_max": float(np.nanmax(R)),
                 "spread": float(np.nanstd(R)), "left": left, "right": right, "beam_round": fill,
                 "flux_in": g("data/flux_entering_sample")}
        q, I = integrate(img, bad.astype(np.int8), L, cx, cy, lam)
        fit = fit_distance(img, bad.astype(np.int8), L, cx, cy, lam)
        curves = {"file": [q[::2].round(4).tolist(), I[::2].round(4).tolist()]}
        rings = None
        if fit:
            q2, I2 = integrate(img, bad.astype(np.int8), fit["L"], cx, cy, lam)
            curves["fit"] = [q2[::2].round(4).tolist(), I2[::2].round(4).tolist()]
            fig, ax = plt.subplots(figsize=(4.2, 4.3)); ax.imshow(im, norm=LogNorm(vmin=.3, vmax=im.max()), cmap=cm)
            th = np.linspace(0, np.pi, 300)
            for LL, c, ls in ((L, "cyan", "--"), (fit["L"], "lime", "-")):
                for n in (1, 2, 3, 4, 5):
                    r = LL * np.tan(2 * np.arcsin(lam * 1e9 * np.sqrt(n) / (2 * LAB6_A))) / PX
                    ax.plot(cx + r * np.cos(th), cy + r * np.sin(th), color=c, ls=ls, lw=1)
            ax.set_xlim(0, d.shape[2] - 1); ax.set_ylim(d.shape[1] - 1, 0); ax.set_xticks([]); ax.set_yticks([]); rings = png(fig)
        qmax = float(q.max())
        return {"name": path.name, "sdd_mm": round(L * 1e3, 2), "frames": int(d.shape[0]), "meta": meta,
                "img": img_png, "beam_direct": beams[0], "beam_trans": beams[1], "tmap": tmap, "check": check,
                "curves": curves, "fit": fit and {"L_mm": round(fit["L"] * 1e3, 1), "dq": round(fit["dq"], 3)},
                "rings": rings, "qmax": qmax,
                "lab6_q": [round(2 * np.pi * np.sqrt(n) / LAB6_A, 3) for n in range(1, 9)]}


def main(argv: list[str]) -> None:
    files = [Path(a) for a in argv]
    with tempfile.TemporaryDirectory() as td:
        out = [one(f, Path(td)) for f in sorted(files, key=lambda p: p.name)]
    out.sort(key=lambda r: -r["sdd_mm"])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} kB, {len(out)} files)")


if __name__ == "__main__":
    main(sys.argv[1:])
