"""1D rebinning by weighted averaging (never by interpolation).

* ``rebin_n``: every n neighbouring bins -> one (SAXSanalysis Binning 1D, §6.1.10).
* ``rebin_log``: bins merged onto log-spaced edges (n points over the range, or n per decade);
  the copy for fitting (250 log-spaced points) is made this way.

Weights are the pixels per bin when known, else 1/sigma^2; sigma is propagated, so merging
n equal bins lowers it by about sqrt(n). A log edge narrower than one input bin keeps that
bin as it is: a point is never split or invented. Resampling (interpolation onto a new grid)
is kept apart (``resample``) and only ever written as a marked copy: its points are correlated
and not for fitting (SAXSanalysis §6.1.11).
"""
from __future__ import annotations

import numpy as np


def _weights(sigma, npix):
    if npix is not None:
        w = np.asarray(npix, float)
    else:
        with np.errstate(divide="ignore"):
            w = 1.0 / np.asarray(sigma, float) ** 2
    return np.where(np.isfinite(w) & (w > 0), w, 0.0)


def _combine(q, I, s, w, groups):
    out_q, out_I, out_s = [], [], []
    for g in groups:
        ww = w[g]
        tot = ww.sum()
        if tot <= 0 or g.size == 0:
            continue
        out_q.append(float((ww * q[g]).sum() / tot))
        out_I.append(float((ww * I[g]).sum() / tot))
        out_s.append(float(np.sqrt(((ww * s[g]) ** 2).sum()) / tot))
    return np.array(out_q), np.array(out_I), np.array(out_s)


def rebin_n(q, I, s, n: int, npix=None):
    n = max(1, int(n))
    idx = np.arange(len(q))
    groups = [idx[i:i + n] for i in range(0, len(q), n)]
    return _combine(np.asarray(q), np.asarray(I), np.asarray(s), _weights(s, npix), groups)


def rebin_log(q, I, s, *, points: int | None = None, per_decade: int | None = None, npix=None):
    q, I, s = np.asarray(q, float), np.asarray(I, float), np.asarray(s, float)
    ok = q > 0
    q, I, s = q[ok], I[ok], s[ok]
    if npix is not None:
        npix = np.asarray(npix)[ok]
    if q.size < 2:
        return q, I, s
    lo, hi = np.log10(q.min()), np.log10(q.max())
    n = int(points) if points else max(2, int(np.ceil((hi - lo) * int(per_decade or 60))))
    edges = np.logspace(lo, hi, n + 1)
    edges[-1] *= 1.0 + 1e-12
    which = np.digitize(q, edges) - 1
    groups = [np.where(which == b)[0] for b in range(n)]
    return _combine(q, I, s, _weights(s, npix), [g for g in groups if g.size])


def resample(q, I, s, n: int = 500, grid: str = "lin"):
    """Interpolate onto a new grid (display / grid matching only; points are correlated)."""
    q = np.asarray(q, float)
    g = np.logspace(np.log10(q[q > 0].min()), np.log10(q.max()), int(n)) if grid == "log" else np.linspace(q.min(), q.max(), int(n))
    return g, np.interp(g, q, I), np.interp(g, q, s)
