"""
tools/nexus_inspect.py: print the structure of a NeXus / HDF5 file (read only).

Made for the SAXSpoint 700 bring-up: it shows every group, dataset and
attribute in a SAXSdrive file, with shapes, types, units and small values, so
the simulated files and the reduction step can follow the real layout. Large
arrays (the detector image) are summarised (shape, type, min / max / mean), never
printed. The file is opened read only and never changed.

    python tools/nexus_inspect.py <file.h5|.nxs|.h5z>              # print (.h5z: SAXSdrive's zip, unpacked to a temp copy)
    python tools/nexus_inspect.py <file> -o saxspoint_layout.txt   # also save to a text file

Send the text output (not the data file) to build against.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import zipfile
from pathlib import Path

try:
    import hdf5plugin  # noqa: F401  (compressed SAXSdrive files, e.g. .h5z)
except Exception:      # noqa: BLE001
    pass
import h5py
import numpy as np

SMALL = 20          # arrays with at most this many values are printed in full


def _val(v) -> str:
    if isinstance(v, bytes):
        v = v.decode("utf-8", "replace")
    if isinstance(v, np.ndarray):
        if v.dtype.kind in "SO":
            v = [x.decode("utf-8", "replace") if isinstance(x, bytes) else x for x in v.ravel()]
        elif v.size <= SMALL:
            v = v.tolist()
        else:
            return f"<{v.shape} {v.dtype}>"
    s = repr(v)
    return s if len(s) <= 200 else s[:200] + " …"


def _attrs(obj, pad: str, out: list) -> None:
    for k, v in obj.attrs.items():
        out.append(f"{pad}  @{k} = {_val(v)}")


def _dataset(name: str, d: h5py.Dataset, pad: str, out: list) -> None:
    head = f"{pad}{name}  [dataset {d.shape} {d.dtype}]"
    if d.compression:
        head += f" compression={d.compression}"
    out.append(head)
    _attrs(d, pad, out)
    try:
        if d.size <= SMALL:
            out.append(f"{pad}  = {_val(d[()])}")
        elif d.dtype.kind in "iuf":
            # summarise the first frame only: never load a whole stack
            a = d[(0,) * (d.ndim - 2)] if d.ndim > 2 else d[()]
            a = np.asarray(a, dtype=float)
            fin = a[np.isfinite(a)]
            if fin.size:
                out.append(f"{pad}  summary: min={fin.min():.6g} max={fin.max():.6g} "
                           f"mean={fin.mean():.6g} (first frame, {a.shape})")
    except Exception as exc:  # noqa: BLE001
        out.append(f"{pad}  (could not read: {exc})")


def inspect(path: Path) -> list[str]:
    out = [f"file: {path.name}  ({path.stat().st_size / 1e6:.2f} MB)"]
    with h5py.File(path, "r") as f:
        _attrs(f, "", out)

        def walk(g: h5py.Group, depth: int) -> None:
            pad = "  " * depth
            for name, obj in g.items():
                if isinstance(obj, h5py.Group):
                    cls = obj.attrs.get("NX_class", b"")
                    cls = cls.decode() if isinstance(cls, bytes) else str(cls)
                    out.append(f"{pad}{name}/" + (f"  ({cls})" if cls else ""))
                    _attrs(obj, pad, out)
                    walk(obj, depth + 1)
                elif isinstance(obj, h5py.Dataset):
                    _dataset(name, obj, pad, out)
                else:
                    out.append(f"{pad}{name}  (link)")
        walk(f, 0)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("file", type=Path)
    ap.add_argument("-o", "--out", type=Path, help="also write the listing to this text file")
    a = ap.parse_args(argv)
    if not a.file.is_file():
        print(f"no such file: {a.file}", file=sys.stderr)
        return 2
    if zipfile.is_zipfile(a.file):          # SAXSdrive .h5z: a zip around the .h5
        with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(a.file) as z:
            inner = [n for n in z.namelist() if n.endswith((".h5", ".nxs", ".hdf5"))]
            if not inner:
                print(f"no HDF5 file inside {a.file}", file=sys.stderr)
                return 2
            z.extract(inner[0], td)
            lines = inspect(Path(td) / inner[0])
            lines[0] = f"{lines[0]}  (inside {a.file.name})"
    else:
        lines = inspect(a.file)
    text = "\n".join(lines) + "\n"
    print(text, end="")
    if a.out:
        a.out.write_text(text, encoding="utf-8")
        print(f"\nsaved to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
