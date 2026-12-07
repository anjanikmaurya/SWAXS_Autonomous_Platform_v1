"""Small synthetic SAXSdrive files (same layout as the real ones) for the SAXSpoint tests."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import h5py
import numpy as np

ROWS, COLS, PX = 120, 100, 75e-6


def _u16(s: str, n: int = 256) -> np.ndarray:
    b = s.encode("utf-16-le")[:n]
    return np.frombuffer(b + b"\x00" * (n - len(b)), dtype=np.uint8).reshape(1, n)


def ring_image(beam_rc, dist_m, wl_m, q_ring=1.076e9, width=2e7, amp=500.0, bg=20.0, shape=(ROWS, COLS)):
    """Counts: a flat background plus a Gaussian ring at q_ring (1/m), as seen from beam_rc."""
    r, c = np.indices(shape)
    rr = np.hypot((r - beam_rc[0]) * PX, (c - beam_rc[1]) * PX)
    q = 4 * np.pi / wl_m * np.sin(0.5 * np.arctan2(rr, dist_m))
    return bg + amp * np.exp(-0.5 * ((q - q_ring) / width) ** 2)


def write_h5z(path: Path, *, frames=None, beam_rc=(20.0, 50.0), dist_m=0.10, wl_m=1.5418e-10,
              i0=5.0e7, T=0.4, count_time=60.0, n=2, sample_name="NizeolitesSWAXS",
              applied=1, bad_pixel=(5, 5), seed=0) -> Path:
    rng = np.random.default_rng(seed)
    if frames is None:
        lam = ring_image(beam_rc, dist_m, wl_m)
        frames = rng.poisson(lam, size=(n, ROWS, COLS)).astype(np.int32)
    frames = np.asarray(frames, dtype=np.int32)
    if bad_pixel is not None:
        frames[:, bad_pixel[0], bad_pixel[1]] = -1
    beam = np.zeros((ROWS, COLS), np.int32)
    br = int(round(beam_rc[0])); bc = int(round(beam_rc[1]))
    if 0 <= br < ROWS and 0 <= bc < COLS:
        beam[br, bc] = 1000
    buf = io.BytesIO()
    with h5py.File(buf, "w") as h:
        h.attrs["file_time"] = b"2026-10-29T17:12:39-07:00"
        d = h.create_group("entry/data")
        d["data"] = frames
        d["count_time"] = np.full(frames.shape[0], count_time)
        d["flux_entering_sample"] = [i0]
        d["flux_exiting_sample"] = [i0 * T]
        d["transmittance"] = [T]
        d["transmittance_variance"] = [1e-8]
        d["direct_beam_image"] = np.stack([np.flipud(beam)] * frames.shape[0])
        d["transmitted_beam_image"] = np.stack([np.flipud((beam * T).astype(np.int32))] * frames.shape[0])
        d["wavelength"] = [wl_m] * 3
        d["low_absorber_attenuation"] = [57.0]
        d["sample_name"] = _u16(sample_name)
        d["sample_temperature"] = [298.15]
        d["sample_thickness"] = [0.0]
        det = h.create_group("entry/instrument/detector")
        det["distance"] = [dist_m]
        det["x_translation"] = [-beam_rc[1] * PX]
        det["height"] = [-beam_rc[0] * PX]
        det["meridional_angle"] = [0.0]
        det["x_pixel_size"] = PX
        det["y_pixel_size"] = PX
        det["pixel_mask"] = np.zeros((ROWS, COLS), np.int32)
        det["description"] = np.array([b"EIGER2 R 1M"])
        det["sensor_material"] = np.array([b"Si"])
        det["sensor_thickness"] = 0.00045
        for k in ("countrate_correction_applied", "flatfield_applied", "pixel_mask_applied"):
            det[k] = np.int32(applied)
        h["entry/instrument/beam_stop/size"] = 0.003
        h["entry/instrument/attenuator/attenuator_transmission"] = 1.0
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(path.with_suffix(".h5").name, buf.getvalue())
    return path
