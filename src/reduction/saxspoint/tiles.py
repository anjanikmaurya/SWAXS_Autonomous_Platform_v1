"""Leaving panorama tiles out of the 1D integration.

Two levels, both in SAXSpoint700_config.yml:

* ``tiles_excluded``: a rule per configuration, source and distance, ``{"ExtremeWAXS_Cu_59mm": ["10"]}``
  (Setup, step 7), for a tile that is bad there in every measurement (a key without the distance,
  ``"ExtremeWAXS_Cu"``, applies at every distance of that configuration and source);
* ``tile_exclusions``: exceptions for one measurement, ``{"FAU_C1 0001 ExtremeWAXS Cu": {"tiles":
  ["20"], "reason": "..."}}`` (Inspect tab), for a one-off problem.

The tile next to the direct beam is handled by step 2 (direct beam in a panorama tile), not here.
The centre tile (11) is never left out: it holds the beam image and the low-q data. The 2D images
still show every tile. A change of either list makes the pipeline reduce that measurement again.
"""
from __future__ import annotations

import numpy as np

CENTRE = "11"


def measurement_key(sample: str, idx: int, config: str, source: str) -> str:
    return f"{sample} {int(idx):04d} {config} {source}"


def layout_key(config: str, source: str, sdd_mm=None) -> str:
    """The key of one kind of measurement: configuration, source and stored distance (users differ)."""
    return f"{config}_{source}" + (f"_{int(sdd_mm)}mm" if sdd_mm else "")


def per_kind(table: dict, config: str, source: str, sdd_mm=None):
    """A value from a per-kind table: the key with the distance first, then without it."""
    table = table or {}
    for k in (layout_key(config, source, sdd_mm), layout_key(config, source)):
        if k in table:
            return table[k]
    return None


def tiles_out(s, sample: str, idx: int, config: str, source: str, sdd_mm=None) -> dict:
    """Tile name -> why it is left out, for one measurement (rule + exception), never the centre."""
    out = {}
    for t in per_kind(s.tiles_excluded, config, source, sdd_mm) or []:
        out[str(t)] = f"rule for {config} {source}" + (f" {int(sdd_mm)} mm" if sdd_mm else "")
    ex = (s.tile_exclusions or {}).get(measurement_key(sample, idx, config, source)) or {}
    for t in ex.get("tiles", []) or []:
        out[str(t)] = "this measurement" + (f": {ex['reason']}" if ex.get("reason") else "")
    out.pop(CENTRE, None)
    return dict(sorted(out.items()))


def tile_check(s, sample: str, idx: int, config: str, source: str, exclude=(), points: int = 900) -> dict:
    """Each tile against the centre tile at the q they share, and the 1D curve now and without
    ``exclude`` (a preview: nothing is saved)."""
    import dataclasses                                                  # noqa: PLC0415
    from .geometry import CalibrationTable, CAL_FILE                    # noqa: PLC0415
    from .inspect import _thin                                          # noqa: PLC0415
    from .integrate import _prepare, reduce_measurement                 # noqa: PLC0415
    from .pipeline import Measurement_, SaxspointPipeline               # noqa: PLC0415
    from .pixels import bin1d, pixel_set                                # noqa: PLC0415
    from .reader import read_measurement                                # noqa: PLC0415
    pipe = SaxspointPipeline(s, log=lambda *a, **k: None)
    ms, _ = pipe.measurements()
    cand = [m for m in ms if m.sample == sample and m.config == config and m.source == source]
    if not cand:
        raise ValueError(f"no {config} {source} measurement of {sample} in the data directory")
    m = next((x for x in cand if pipe._index(x) == int(idx)), cand[0])
    cal = pipe._calibration(CalibrationTable.load(s.poni_dir / CAL_FILE), m)
    masks = pipe._masks_for(m)
    now_out = tiles_out(s, sample, idx, config, source, m.sdd_mm)
    files = [f for f in m.files if (f.tile or "") not in now_out]
    tiles = [read_measurement(f.path) for f in files]
    names = [f.tile or "" for f in files]
    geoms, _, ml, minfo, comb, data, var, flats, norms = _prepare(tiles, cal, s.frames, masks, s.integration)
    auto = {names[i] for i in (minfo.get("direct_beam_masked_tiles") or [])} if masks.direct_beam == "drop" else set()
    qmax = max(float(np.nanmax(g.two_theta())) for g in geoms)
    k = 4 * np.pi / (tiles[0].wavelength_m * 1e9)
    e = np.geomspace(0.02, k * np.sin(qmax / 2) * 1.01, 160)
    prof = {}
    for i, n in enumerate(names):
        ps = pixel_set([tiles[i]], [geoms[i]], [ml[i]], [comb[i]], [flats[i]], [norms[i]])
        if ps.q.size < 50:
            prof[n] = None
            continue
        q, I, sg, nn = bin1d(ps.q, ps.v, ps.var, e)
        II = np.full(e.size - 1, np.nan); N = np.zeros(e.size - 1)
        j = np.clip(np.searchsorted(e, q) - 1, 0, e.size - 2)
        II[j] = I; N[j] = nn
        prof[n] = (II, N, float(ps.q.min()), float(ps.q.max()), int(ps.q.size))
        del ps
    rows = []
    ref = prof.get(CENTRE)
    for f in m.files:
        n = f.tile or ""
        r = {"tile": n, "row": int(n[0]) if len(n) == 2 and n.isdigit() else None,
             "col": int(n[1]) if len(n) == 2 and n.isdigit() else None,
             "status": ("left out: " + now_out[n]) if n in now_out else ("left out automatically (direct beam beside the stop)"
                                                                         if n in auto else "used"),
             "ratio": None, "bins": 0, "q_range": None, "pixels": 0}
        p = prof.get(n)
        if p is not None:
            r["q_range"] = [round(p[2], 4), round(p[3], 3)]
            r["pixels"] = p[4]
            if ref is not None and n != CENTRE:
                ok = (p[1] >= 100) & (ref[1] >= 100) & np.isfinite(p[0]) & np.isfinite(ref[0]) & (p[0] > 0) & (ref[0] > 0)
                if ok.sum() >= 3:
                    r["ratio"] = float(np.median(p[0][ok] / ref[0][ok]))
                    r["bins"] = int(ok.sum())
        rows.append(r)
    now = reduce_measurement(tiles, cal, frames=s.frames, masks=masks, opts=s.integration)
    extra = [str(t) for t in exclude if str(t) and str(t) != CENTRE and str(t) in names]
    out = {"sample": sample, "idx": int(idx), "config": config, "source": source, "tiles": rows,
           "left_out": now_out, "curve_now": _thin(now.q, now.I, now.sigma, points),
           "q_now": [float(now.q.min()), float(now.q.max())] if now.q.size else None}
    if extra:
        keep = [i for i, n in enumerate(names) if n not in extra]
        prev = reduce_measurement([tiles[i] for i in keep], cal, frames=s.frames, masks=masks, opts=s.integration)
        out["preview"] = {"without": extra, "curve": _thin(prev.q, prev.I, prev.sigma, points),
                          "q_range": [float(prev.q.min()), float(prev.q.max())] if prev.q.size else None}
        if prev.q.size and now.q.size:
            lost = []
            if prev.q.min() > now.q.min() * 1.02:
                lost.append(f"q {now.q.min():.3g}-{prev.q.min():.3g}")
            if prev.q.max() < now.q.max() * 0.98:
                lost.append(f"q {prev.q.max():.3g}-{now.q.max():.3g}")
            out["preview"]["q_lost"] = lost
    return out
