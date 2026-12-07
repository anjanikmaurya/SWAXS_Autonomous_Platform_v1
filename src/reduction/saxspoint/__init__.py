"""SAXSpoint 700 reduction: SAXSdrive NeXus files (.h5z) to 1D .dat files.

Spec: docs/design/SAXSPOINT_REDUCTION_SPEC.md (mockup v23). The SSRL BL 1-5 path
(src/reduction/core.py) is not touched.

    reader.py    open one .h5z / .h5, return a Measurement (read only)
    naming.py    sample, configuration, source and tile from folder and file names
    geometry.py  calibration per (distance, source), beam centre, one pyFAI integrator per tile
    correct.py   masks (beamstop + arm, direct beam, holder shadow), frames, error bars,
                 detector efficiency, self-absorption
    integrate.py all tiles of one measurement -> I(q) (pyFAI MultiGeometry)
"""
from .reader import Measurement, read_measurement, ReadError     # noqa: F401
from .naming import FileInfo, parse_path, is_standard, is_excluded  # noqa: F401
