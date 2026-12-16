"""X-ray fluorescence in the Mo data (December 2026).

Mo Kα (17.48 keV) is above the K edge of Ni (8.33 keV) and of the elements up to Y; Cu Kα (8.05 keV) is below it.
So a Ni-containing sample glows (Ni Kα 7.48 keV, Kβ 8.26 keV) under Mo but not under Cu. The fluorescence is
isotropic, so it adds a nearly flat intensity in q to the Mo curve; the Blank (no Ni) does not remove it, and the
EIGER2 counts it unless its energy threshold is set above it (about 9 keV for Mo; the SAXSdrive files do not record
the threshold). On the reference zeolites the Cu → Mo level ratio was 0.64-0.76 for the Ni samples against
0.94-1.15 for the others, and "scale to match" turned the extra flat level into a wrong factor on the whole curve.

The correction: the flat offset c of the Mo curve against the Cu curve of the same distance, the median of
I_Mo - I_Cu over the upper part of their reliable overlap (peaks of either left out), is subtracted from the Mo curve;
the scale stays 1. Decided per sample: ``auto`` when its composition contains an element the primary source excites and Cu
does not (absorption edge between 8.05 and 17.48 keV), ``on`` always, ``off`` never.
"""
from __future__ import annotations

import numpy as np

CU_KA_KEV = 8.048
MO_KA_KEV = 17.479


def excited_elements(formula: str, primary_keV: float = MO_KA_KEV, below_keV: float = CU_KA_KEV) -> list[str]:
    """Elements of ``formula`` with a K or L3 absorption edge between ``below_keV`` and ``primary_keV``: they
    fluoresce under the primary beam (Mo) but not under Cu. [] when the formula cannot be read."""
    try:
        import xraydb                                                  # noqa: PLC0415
        els = list(xraydb.chemparse(str(formula)).keys())
    except Exception:                                                  # noqa: BLE001
        return []
    out = []
    for el in els:
        for edge in ("K", "L3"):
            try:
                e = xraydb.xray_edge(el, edge).energy / 1e3
            except Exception:                                          # noqa: BLE001
                continue
            if below_keV < e < primary_keV:
                out.append(f"{el} ({edge} edge {e:.2f} keV)")
                break
    return out


def flat_offset(cu, mo, q_hi: float | None = None, low_frac: float = 0.6, min_pts: int = 20) -> dict | None:
    """The flat offset c of the Mo curve against the Cu curve (Curves with q, I, sigma; same units): the median of
    I_Mo - I_Cu (peaks of either left out) over the upper part of their overlap, from ``low_frac`` x q_hi to q_hi,
    where the scattering is weak and a flat fluorescence level stands out; the scale stays 1 (both absolute).
    Tried on the reference zeolites (December 2026): over 20-33 nm^-1 the Ni samples gave +13 to +31 % of the Mo level
    and a Cu/Mo ratio of 0.91-1.01 after the correction (0.73-0.95 before); a free scale + offset fit over the whole
    overlap was unstable (shape differences at low q traded scale against offset). Returns {offset, err, q_lo, q_hi,
    n, level_mo}; None without enough points."""
    from .merge import _features                                      # noqa: PLC0415
    top = min(float(cu.q.max()), float(mo.q.max()), float(q_hi) if q_hi else np.inf)
    lo = max(float(cu.q.min()), float(mo.q.min()), low_frac * top)
    hi = top
    sel = (mo.q >= lo) & (mo.q <= hi) & np.isfinite(mo.I)
    if sel.sum() < min_pts:
        return None
    q = mo.q[sel]
    d = mo.I[sel] - np.interp(q, cu.q, cu.I)
    pk = np.zeros(q.size, bool)
    for c in (cu, mo):
        with np.errstate(divide="ignore", invalid="ignore"):
            fk = _features(c.q, c.I, c.sigma / np.abs(c.I), dilate=3)
        if fk.any():
            pk |= fk[np.clip(np.searchsorted(c.q, q), 0, c.q.size - 1)]
    keep = np.isfinite(d) & ~pk
    if keep.sum() < min_pts:
        keep = np.isfinite(d)
    if keep.sum() < min_pts:
        return None
    dd = d[keep]
    c = float(np.median(dd))
    err = float(1.4826 * np.median(np.abs(dd - c)) / np.sqrt(dd.size))
    return {"offset": c, "err": err, "q_lo": float(lo), "q_hi": float(hi), "n": int(dd.size),
            "level_mo": float(np.median(mo.I[sel][keep]))}
