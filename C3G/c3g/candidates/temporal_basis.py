"""Smooth fixed-seed temporal residuals for action chunks."""

from __future__ import annotations

import numpy as np


def rbf_basis(horizon: int, n_basis: int, *, width: float | None = None) -> np.ndarray:
    horizon = int(horizon)
    n_basis = int(n_basis)
    if horizon < 3:
        raise ValueError("horizon must be at least 3")
    if not 2 <= n_basis <= horizon:
        raise ValueError("n_basis must be in [2, horizon]")
    centers = np.linspace(0.0, 1.0, n_basis)
    times = np.linspace(0.0, 1.0, horizon)[:, None]
    spacing = 1.0 / (n_basis - 1)
    sigma = float(width) if width is not None else spacing
    if sigma <= 0:
        raise ValueError("width must be positive")
    basis = np.exp(-0.5 * ((times - centers[None, :]) / sigma) ** 2)
    basis /= basis.sum(axis=1, keepdims=True)
    return basis


def sample_temporal_residual(
    base_action: np.ndarray,
    *,
    seed: int,
    scale: float,
    n_basis: int = 6,
) -> np.ndarray:
    base = np.asarray(base_action, dtype=np.float64)
    if base.ndim != 2 or not np.isfinite(base).all():
        raise ValueError("base_action must be a finite [horizon, action_dim] array")
    if float(scale) < 0:
        raise ValueError("scale must be non-negative")
    basis = rbf_basis(base.shape[0], n_basis)
    rng = np.random.default_rng(int(seed))
    coefficients = rng.normal(0.0, float(scale), size=(n_basis, base.shape[1]))
    envelope = np.sin(np.linspace(0.0, np.pi, base.shape[0]))[:, None]
    residual = (basis @ coefficients) * envelope
    residual[0] = 0.0
    residual[-1] = 0.0
    return residual


def sample_white_noise_residual(
    base_action: np.ndarray, *, seed: int, scale: float
) -> np.ndarray:
    """Independent-step baseline, intentionally separate from structured RBF noise."""

    base = np.asarray(base_action, dtype=np.float64)
    if base.ndim != 2 or not np.isfinite(base).all():
        raise ValueError("base_action must be a finite [horizon, action_dim] array")
    if float(scale) < 0:
        raise ValueError("scale must be non-negative")
    return np.random.default_rng(int(seed)).normal(0.0, float(scale), size=base.shape)
