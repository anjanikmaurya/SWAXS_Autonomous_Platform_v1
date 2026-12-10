"""SSRL BL 1-5 reduction in the nine steps of the SAXSpoint 700 pipeline (December 2026).

The per-frame steps (1-6) run inside ``src.reduction.core.Experiment`` and use:

* ``scans``       step 1: scan names (sample, position, scan, role), the scan CSVs, and the partner
                  scans of a frame (its dark scan, the empty beam);
                  steps 3 and 5: diode dark per second, frame checks, transmission against the empty beam;
* ``pixels``      step 2 and 5: detector-gap mask, hot pixels, sensor efficiency, self-absorption;
* ``qcheck``      step 4: ring positions of AgBeh / LaB6 / Si against the geometry used.

``post`` runs steps 7-9 on the reduced frames (combine frames and positions, background, absolute
scale, SAXS + WAXS merge) when ``bl15.post.enabled`` is on.
"""
