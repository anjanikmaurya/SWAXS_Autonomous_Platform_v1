"""Read one SAXSdrive file (SAXSpoint 700) into a Measurement. Read only.

A SAXSdrive ``.h5z`` is a zip holding one HDF5/NeXus file. It is read into memory
(about 30 MB per tile) and opened from there, so nothing is unpacked to disk and
the original is never changed. Plain ``.h5`` / ``.nxs`` files are opened directly.

Layout (checked on the Ni-zeolite reference data, Oct-Nov 2026):

    entry/data/data                     (frames, rows, cols) int32, -1 = invalid pixel
    entry/data/count_time               s, one per frame
    entry/data/flux_entering_sample     I0, "cts": counts of the direct-beam image,
                                        taken through the low absorber (x57 Cu, x55 Mo)
    entry/data/flux_exiting_sample      the same with the sample in the beam
    entry/data/transmittance            T = exiting / entering
    entry/data/direct_beam_image,       beam images; stored UPSIDE DOWN relative to
    entry/data/transmitted_beam_image   the data, flipped here so rows match
    entry/instrument/detector/...       distance, x_translation, height, meridional_angle,
                                        pixel_mask, *_applied flags, sensor
    text fields                         uint8 arrays holding UTF-16-LE, zero padded

The file's ``sample_name`` is the SAXSdrive experiment name in the reference data
(the same for every sample); the sample comes from the folder (naming.py).
"""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

try:
    import hdf5plugin  # noqa: F401  (compressed datasets, if SAXSdrive ever uses them)
except Exception:      # noqa: BLE001
    pass
import h5py


class ReadError(Exception):
    """The file cannot be used (missing, not a SAXSdrive file, or a field is absent)."""


@dataclass
class Measurement:
    path: Path
    frames: np.ndarray                 # (n, rows, cols) float64, invalid pixels = nan
    count_time: np.ndarray             # (n,) s
    i0: float                          # flux entering (cts, beam image through the absorber)
    i_exit: float                      # flux exiting
    transmittance: float
    transmittance_var: float
    direct_beam: np.ndarray | None     # (rows, cols), flipped to match the data
    transmitted_beam: np.ndarray | None
    pixel_mask: np.ndarray             # bool, True = bad pixel (file mask or -1 in the data)
    wavelength_m: float
    distance_m: float                  # as stored (not calibrated)
    x_translation_m: float
    height_m: float
    tilt_rad: float                    # meridional_angle
    pixel_size_m: tuple[float, float]  # (y, x)
    detector: str
    sensor_material: str
    sensor_thickness_m: float
    beamstop_size_m: float
    absorber_attenuation: float
    attenuator_transmission: float
    source: str                        # "Cu" / "Mo" from the wavelength
    sample_name_field: str
    sample_temperature_K: float
    sample_thickness_m: float
    file_time: str
    corrections_applied: dict = field(default_factory=dict)
    sample_x_m: float = float("nan")   # sample stage position (entry/data/sample_x, sample_y)
    sample_y_m: float = float("nan")
    holder_position: str = ""          # sample_column + sample_row, e.g. "A1"
    # for the data-file header (December 2026): what the file says about the conditions, as stored
    ambient_status: str = ""           # entry/data/ambient_status ("Vacuum"); no pressure value is stored
    frame_clock_s: tuple = ()          # entry/data/time: s since the start of the acquisition, per frame
    detector_number: str = ""
    threshold_keV: float | None = None # detector energy threshold, when the file has one (SAXSdrive files did not)
    source_kV: float | None = None
    source_mA: float | None = None
    source_name: str = ""
    collimation: str = ""

    @property
    def shape(self) -> tuple[int, int]:
        return self.frames.shape[1:]

    @property
    def beam_centre_px(self) -> tuple[float, float]:
        """(row, col) of the direct beam from the detector position:
        col = -x_translation / px, row = -height / px (checked: 509.2, 56.1 on the
        reference centre tile). Can lie outside the detector for panorama tiles."""
        py, px = self.pixel_size_m
        return (-self.height_m / py, -self.x_translation_m / px)

    @property
    def all_corrections_applied(self) -> bool:
        return all(bool(v) for v in self.corrections_applied.values())


def _text(ds) -> str:
    """SAXSdrive text: a uint8 array of UTF-16-LE, or a byte string."""
    v = ds[()]
    if isinstance(v, (bytes, np.bytes_)):
        return bytes(v).decode("utf-8", "replace").strip("\x00 ")
    a = np.asarray(v)
    if a.dtype.kind in "SO":
        x = a.ravel()[0]
        return (x.decode("utf-8", "replace") if isinstance(x, bytes) else str(x)).strip("\x00 ")
    b = bytes(a.astype(np.uint8).ravel())
    if len(b) > 1 and b[1:2] == b"\x00":
        s = b.decode("utf-16-le", "replace")
    else:
        s = b.decode("utf-8", "replace")
    return s.split("\x00", 1)[0].strip()


def _num(h, path: str, default=None) -> float:
    if path not in h:
        if default is None:
            raise ReadError(f"missing {path}")
        return default
    v = np.asarray(h[path][()], dtype=float).ravel()
    return float(v[0]) if v.size else (default if default is not None else float("nan"))


def _threshold(h, det: str) -> float | None:
    """Detector energy threshold in keV, from any NeXus field of the detector named *threshold* (eV or keV
    by its units, else by size); None when the file has none."""
    for k in ("threshold_energy", "energy_threshold", "threshold", "countrate_threshold"):
        p = f"{det}/{k}"
        if p in h:
            try:
                v = float(np.asarray(h[p][()], dtype=float).ravel()[0])
            except Exception:                                          # noqa: BLE001
                continue
            u = h[p].attrs.get("units", b"")
            u = (u.decode() if isinstance(u, bytes) else str(u)).lower()
            if not np.isfinite(v) or v <= 0:
                continue
            return v / 1e3 if (u == "ev" or (not u.startswith("kev") and v > 200)) else v
    return None


def source_of(wavelength_m: float) -> str:
    nm = wavelength_m * 1e9
    if abs(nm - 0.15418) < 0.002:
        return "Cu"
    if abs(nm - 0.07107) < 0.002:
        return "Mo"
    for name, kalpha in (("Ag", 0.05594), ("Cr", 0.22909), ("Ga", 0.13414), ("In", 0.05121), ("Fe", 0.19373),
                         ("Co", 0.17903)):                     # other Kα sources (MetalJet: Ga, In)
        if abs(nm - kalpha) < 0.0015:
            return name
    return f"{nm:.5f}nm"


def _open(path: Path) -> h5py.File:
    if not path.is_file():
        raise ReadError(f"{path}: not found")
    if path.suffix.lower() == ".h5z":
        try:
            with zipfile.ZipFile(path) as z:
                names = [n for n in z.namelist() if not n.endswith("/")]
                if len(names) != 1:
                    raise ReadError(f"{path.name}: expected one file in the zip, found {len(names)}")
                buf = io.BytesIO(z.read(names[0]))
        except zipfile.BadZipFile as e:
            raise ReadError(f"{path.name}: not a zip ({e})") from e
        return h5py.File(buf, "r")
    return h5py.File(path, "r")


def read_measurement(path: str | Path, *, images: bool = True) -> Measurement:
    """Read one SAXSdrive file. ``images=False`` skips the frames and beam images
    (for listing a folder quickly); frames is then an empty (0, rows, cols) array."""
    path = Path(path)
    try:
        h = _open(path)
    except OSError as e:
        raise ReadError(f"{path.name}: cannot open as HDF5 ({e})") from e
    with h:
        D, DET = "entry/data", "entry/instrument/detector"
        if f"{D}/data" not in h:
            raise ReadError(f"{path.name}: no {D}/data (not a SAXSdrive file?)")
        dset = h[f"{D}/data"]
        if dset.ndim == 2:
            n, rows, cols = 1, *dset.shape
        else:
            n, rows, cols = dset.shape
        if images:
            raw = np.asarray(dset[()], dtype=np.float64).reshape(n, rows, cols)
        else:
            raw = np.empty((0, rows, cols))
        pm = np.asarray(h[f"{DET}/pixel_mask"][()]) != 0 if f"{DET}/pixel_mask" in h else np.zeros((rows, cols), bool)
        if images:
            pm = pm | np.any(raw < 0, axis=0)
            raw[:, pm] = np.nan

        def beam(key):
            if not images or f"{D}/{key}" not in h:
                return None
            b = np.asarray(h[f"{D}/{key}"][()], dtype=np.float64)
            b = b[0] if b.ndim == 3 else b
            b = np.flipud(b)                           # stored upside down
            b[b < 0] = np.nan
            return b

        ct = np.asarray(h[f"{D}/count_time"][()], dtype=float).ravel() if f"{D}/count_time" in h else np.array([np.nan])
        if ct.size == 1 and n > 1:
            ct = np.repeat(ct, n)
        wl = _num(h, f"{D}/wavelength") if f"{D}/wavelength" in h else _num(h, "entry/instrument/monochromator/wavelength")
        txt = lambda p: _text(h[p]) if p in h else ""
        return Measurement(
            path=path, frames=raw, count_time=ct[:n] if ct.size >= n else ct,
            i0=_num(h, f"{D}/flux_entering_sample"), i_exit=_num(h, f"{D}/flux_exiting_sample"),
            transmittance=_num(h, f"{D}/transmittance"), transmittance_var=_num(h, f"{D}/transmittance_variance", 0.0),
            direct_beam=beam("direct_beam_image"), transmitted_beam=beam("transmitted_beam_image"),
            pixel_mask=pm, wavelength_m=wl,
            distance_m=_num(h, f"{DET}/distance"), x_translation_m=_num(h, f"{DET}/x_translation"),
            height_m=_num(h, f"{DET}/height"), tilt_rad=_num(h, f"{DET}/meridional_angle", 0.0),
            pixel_size_m=(_num(h, f"{DET}/y_pixel_size"), _num(h, f"{DET}/x_pixel_size")),
            detector=txt(f"{DET}/description"), sensor_material=txt(f"{DET}/sensor_material") or "Si",
            sensor_thickness_m=_num(h, f"{DET}/sensor_thickness", 0.00045),
            beamstop_size_m=_num(h, "entry/instrument/beam_stop/size", 0.0),
            absorber_attenuation=_num(h, f"{D}/low_absorber_attenuation", 1.0),
            attenuator_transmission=_num(h, "entry/instrument/attenuator/attenuator_transmission", 1.0),
            source=source_of(wl), sample_name_field=txt(f"{D}/sample_name"),
            sample_temperature_K=_num(h, f"{D}/sample_temperature", float("nan")),
            sample_thickness_m=_num(h, f"{D}/sample_thickness", 0.0),
            file_time=(h.attrs.get("file_time", b"").decode() if isinstance(h.attrs.get("file_time", b""), bytes)
                       else str(h.attrs.get("file_time", ""))),
            corrections_applied={k: int(_num(h, f"{DET}/{k}", 0)) for k in
                                 ("countrate_correction_applied", "flatfield_applied", "pixel_mask_applied")},
            sample_x_m=_num(h, f"{D}/sample_x", float("nan")), sample_y_m=_num(h, f"{D}/sample_y", float("nan")),
            holder_position=(txt(f"{D}/sample_column") + txt(f"{D}/sample_row")).strip(),
            ambient_status=txt(f"{D}/ambient_status").strip(),
            frame_clock_s=tuple(float(x) for x in np.asarray(h[f"{D}/time"][()], dtype=float).ravel()) if f"{D}/time" in h else (),
            detector_number=txt(f"{DET}/detector_number").strip(),
            threshold_keV=_threshold(h, DET),
            source_kV=(_num(h, "entry/instrument/source/voltage", float("nan")) / 1e3) if "entry/instrument/source/voltage" in h else None,
            source_mA=(_num(h, "entry/instrument/source/current", float("nan")) * 1e3) if "entry/instrument/source/current" in h else None,
            source_name=txt("entry/instrument/source/name").strip(),
            collimation=" ".join(x for x in (txt("entry/instrument/collimator/type").strip(),
                                            txt("entry/instrument/collimator/collimation").strip()) if x),
        )
