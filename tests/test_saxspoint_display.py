"""Data-driven colour scales for the 2D images."""
from __future__ import annotations

import numpy as np

from src.reduction.saxspoint.display import auto_bin, auto_limits, radius_grid, save_png


def _sparse(n=400, seed=0):
    r = radius_grid((n, n), (-10, 10, -10, 10))
    lam = 5000 * np.exp(-r / 0.3) + 0.2 * np.exp(-0.5 * ((r - 6) / 0.2) ** 2) + 0.02
    return np.random.default_rng(seed).poisson(lam).astype(float), r


def test_the_beam_core_does_not_set_the_top_of_the_scale():
    img, r = _sparse()
    vmin, vmax = auto_limits(img, r)
    assert vmax < 0.01 * img.max()                    # the core is far above the scale
    assert vmin > 0 and vmax / vmin <= 1e4 + 1


def test_sparse_images_are_binned_until_most_cells_have_counts():
    img, _ = _sparse()
    b, n = auto_bin(img)
    assert n == 4 and np.mean(b[np.isfinite(b)] == 0) < np.mean(img == 0)   # capped at 4 x 4: detail kept
    lam = np.full((200, 200), 0.3)
    b, n = auto_bin(np.random.default_rng(1).poisson(lam).astype(float))
    assert 1 < n <= 4 and np.mean(b == 0) < 0.3
    dense = np.full((50, 50), 7.0)
    assert auto_bin(dense)[1] == 1                      # nothing to do
    m = dense.copy(); m[:10] = np.nan                   # masked cells stay out of the average
    b, n = auto_bin(m)
    assert n == 1 and np.isnan(b[:10]).all()


def test_save_png_writes_an_image(tmp_path):
    img, _ = _sparse(120)
    info = save_png(img, tmp_path / "x.png", (-10, 10, -10, 10))
    assert (tmp_path / "x.png").stat().st_size > 1000 and info["vmax"] > info["vmin"] > 0
