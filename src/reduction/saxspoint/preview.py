"""What the Setup page shows about real files: the values read from a file (step 1,
"What is read from a file") and the Test card (image with the mask and beam centre, the two
beam images, T per pixel and its checks). Read only."""
from __future__ import annotations

import base64
import io

import numpy as np

from .reader import Measurement


def file_values(m: Measurement) -> list[list[str]]:
    """[value, path in the file, this file] rows, as in the mockup."""
    r, c = m.beam_centre_px
    ca = m.corrections_applied
    return [
        ["Image stack", "entry/data/data", f"{m.frames.shape[0]} × {m.shape[0]} × {m.shape[1]}"],
        ["Exposure per frame", "entry/data/count_time", f"{np.nanmean(m.count_time):g} s"],
        ["Flux entering (I₀)", "entry/data/flux_entering_sample", f"{m.i0:.4g} cts"],
        ["Flux exiting", "entry/data/flux_exiting_sample", f"{m.i_exit:.4g} cts"],
        ["Transmission T", "entry/data/transmittance", f"{m.transmittance:.4f} ± {np.sqrt(max(m.transmittance_var, 0)):.1e}"],
        ["Attenuator (beam measurement)", "low_absorber_attenuation", f"{m.absorber_attenuation:g}"],
        ["Wavelength", "entry/data/wavelength", f"{m.wavelength_m * 1e9:.5f} nm ({m.source})"],
        ["Distance (stored)", "instrument/detector/distance", f"{m.distance_m * 1e3:.2f} mm"],
        ["Detector x / height", "instrument/detector/x_translation, height",
         f"{m.x_translation_m * 1e3:.2f} / {m.height_m * 1e3:.2f} mm"],
        ["Beam centre (derived)", "x = −x_translation/px, y = −height/px", f"{c:.1f}, {r:.1f} px"],
        ["Tilt", "instrument/detector/meridional_angle", f"{m.tilt_rad * 1e3:.2f} mrad"],
        ["Pixel size", "instrument/detector/x_pixel_size", f"{m.pixel_size_m[1] * 1e6:.0f} µm"],
        ["Detector", "instrument/detector/description", m.detector],
        ["Sensor", "sensor_material, sensor_thickness", f"{m.sensor_material} {m.sensor_thickness_m * 1e6:.0f} µm"],
        ["Applied by detector", "countrate / flatfield / pixel_mask _applied",
         " / ".join(str(ca.get(k, "?")) for k in ("countrate_correction_applied", "flatfield_applied", "pixel_mask_applied"))],
        ["Masked pixels", "pixel_mask ≠ 0, or data < 0", f"{int(m.pixel_mask.sum())}"],
        ["Beamstop", "instrument/beam_stop/size", f"{m.beamstop_size_m * 1e3:g} mm"],
        ["Sample name (file)", "entry/data/sample_name", m.sample_name_field or "(empty)"],
        ["Temperature", "entry/data/sample_temperature", f"{m.sample_temperature_K - 273.15:.1f} °C"
         if np.isfinite(m.sample_temperature_K) else "—"],
        ["Sample thickness", "entry/data/sample_thickness", f"{m.sample_thickness_m:g} m"
         + (" (not set)" if not m.sample_thickness_m else "")],
        ["File time", "file attribute file_time", m.file_time],
    ]


def transmission_checks(m: Measurement, box_px: int = 12) -> dict:
    """T from the two beam images, per pixel over the beam core (weighted 10-90 %), and left /
    right halves. The per-pixel T is information, not a test: a strongly scattering sample
    spreads part of the transmitted beam into the wings (FAU: core 0.27-0.30, whole 0.369),
    so only file vs images and left / right are verdicts."""
    d, t = m.direct_beam, m.transmitted_beam
    if d is None or t is None:
        return {}
    r, c = np.unravel_index(np.nanargmax(d), d.shape)
    sl = (slice(max(0, r - box_px), r + box_px + 1), slice(max(0, c - box_px), c + box_px + 1))
    D, Tm = d[sl], t[sl]
    spot = D > 0.5 * np.nanmax(D)                     # the beam core
    with np.errstate(invalid="ignore", divide="ignore"):
        tmap = np.where(D > 0.2 * np.nanmax(D), Tm / D, np.nan)
    left = np.nansum(Tm[:, :D.shape[1] // 2]) / max(np.nansum(D[:, :D.shape[1] // 2]), 1e-12)
    right = np.nansum(Tm[:, D.shape[1] // 2:]) / max(np.nansum(D[:, D.shape[1] // 2:]), 1e-12)
    r, w = (Tm[spot] / D[spot]), D[spot]
    if r.size:
        o = np.argsort(r)
        cw = np.cumsum(w[o]) / w.sum()
        lo, hi = r[o][np.searchsorted(cw, 0.1)], r[o][min(np.searchsorted(cw, 0.9), r.size - 1)]
    else:
        lo = hi = np.nan
    vals = r
    T_img = float(np.nansum(t) / max(np.nansum(d), 1e-12))
    return {"T_file": float(m.transmittance), "T_images": T_img, "spot_min": float(lo), "spot_max": float(hi),
            "spread": float((hi - lo) / max(np.nanmedian(vals), 1e-12)) if vals.size else np.nan,
            "left": float(left), "right": float(right), "tmap": tmap, "crop": (D, Tm)}


def _png(fig) -> str:
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=80, bbox_inches="tight", pad_inches=0.02)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def images(m: Measurement, mask: np.ndarray, beam_rc, tc: dict) -> dict:
    """PNG data URIs: the summed image (log; grey = masked; + beam centre), the two beam
    images and T per pixel. Uses the platform's one matplotlib lock."""
    import matplotlib                                                    # noqa: PLC0415
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt                                      # noqa: PLC0415
    try:
        from src.plot_lock import MPL_LOCK as lock                      # noqa: PLC0415
    except Exception:                                                    # noqa: BLE001
        import threading                                                 # noqa: PLC0415
        lock = threading.Lock()
    img = np.nanmean(m.frames, axis=0)
    out = {}
    with lock:
        fig, ax = plt.subplots(figsize=(4, 4.1))
        show = np.log10(np.clip(np.where(mask, np.nan, img), 0.1, None))
        cmap = matplotlib.colormaps["magma"].copy()
        cmap.set_bad("#9ca3af")
        ax.imshow(show, cmap=cmap, origin="upper")
        ax.plot(beam_rc[1], beam_rc[0], "+", color="#22d3ee", ms=14, mew=2)
        ax.set_axis_off()
        out["image"] = _png(fig)
        plt.close(fig)
        if tc:
            D, Tm = tc["crop"]
            for key, a, cm in (("beam_direct", D, "viridis"), ("beam_trans", Tm, "viridis"), ("tmap", tc["tmap"], "coolwarm")):
                fig, ax = plt.subplots(figsize=(1.4, 1.4))
                ax.imshow(a, cmap=cm, origin="upper")
                ax.set_axis_off()
                out[key] = _png(fig)
                plt.close(fig)
    return out


def run_test(settings, measurement, calibration) -> dict:
    """Reduce one measurement as the pipeline would, without writing anything, plus what
    the Test card shows: images, T checks, the values read, and the curve with the stored
    distance for comparison (mockup: grey = stored, green = calibrated)."""
    from .correct import build_masks                                    # noqa: PLC0415
    from .geometry import Calibration, tile_geometries                  # noqa: PLC0415
    from .integrate import reduce_measurement                           # noqa: PLC0415
    from .reader import read_measurement                                # noqa: PLC0415
    tiles = [read_measurement(f.path) for f in measurement.files]
    mo = settings.masks
    c = reduce_measurement(tiles, calibration, frames=settings.frames, masks=mo, opts=settings.integration)
    raw = reduce_measurement(tiles, Calibration(calibration.sdd_mm, calibration.source, offset_m=0.0, origin="stored"),
                             frames=settings.frames, masks=mo, opts=settings.integration)
    g, _ = tile_geometries(tiles, calibration, centre=settings.integration.centre,
                           box_mm=settings.integration.centre_box_mm, manual_rc=settings.integration.manual_centre_rc)
    ref = min(range(len(tiles)), key=lambda i: _beam_off(g[i].beam_rc, tiles[i].shape))   # the centre tile
    mk, _ = build_masks(tiles, g, mo)
    tc = transmission_checks(tiles[ref])
    imgs = images(tiles[ref], mk[ref], g[ref].beam_rc, tc)
    step = max(1, len(c.q) // 600)
    thin = lambda x: np.asarray(x)[::step].tolist()
    chk = {k: v for k, v in tc.items() if k not in ("tmap", "crop")}
    return {"q": thin(c.q), "I": thin(c.I), "sigma": thin(c.sigma), "q_stored": thin(raw.q), "I_stored": thin(raw.I),
            "meta": c.meta, "checks": chk, "images": imgs, "values": file_values(tiles[ref]),
            "tile": measurement.files[ref].tile, "transmittance": tiles[ref].transmittance,
            "shape": list(tiles[ref].shape)}


def _beam_off(rc, shape) -> float:
    r, cc = rc
    rows, cols = shape
    return max(0.0, -r, r - rows) + max(0.0, -cc, cc - cols)
