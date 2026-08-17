import numpy as np
import pytest

from c3g.candidates.temporal_basis import (
    rbf_basis,
    sample_temporal_residual,
    sample_white_noise_residual,
)


def test_rbf_basis_rows_are_normalized_and_finite():
    basis = rbf_basis(50, 6)
    assert basis.shape == (50, 6)
    assert np.isfinite(basis).all()
    np.testing.assert_allclose(basis.sum(axis=1), 1.0)


def test_temporal_residual_shape_seed_and_boundary_smoothness():
    base = np.zeros((50, 7))
    first = sample_temporal_residual(base, seed=7, scale=0.1)
    second = sample_temporal_residual(base, seed=7, scale=0.1)
    assert first.shape == base.shape
    np.testing.assert_array_equal(first, second)
    np.testing.assert_array_equal(first[[0, -1]], 0.0)
    assert np.max(np.abs(np.diff(first, n=2, axis=0))) < 0.03


def test_different_seed_changes_structured_residual():
    base = np.zeros((50, 7))
    assert not np.array_equal(
        sample_temporal_residual(base, seed=1, scale=0.1),
        sample_temporal_residual(base, seed=2, scale=0.1),
    )


def test_white_noise_is_separate_and_less_smooth_for_fixture():
    base = np.zeros((50, 7))
    structured = sample_temporal_residual(base, seed=3, scale=0.1)
    white = sample_white_noise_residual(base, seed=3, scale=0.1)
    structured_roughness = np.mean(np.abs(np.diff(structured, n=2, axis=0)))
    white_roughness = np.mean(np.abs(np.diff(white, n=2, axis=0)))
    assert structured_roughness < white_roughness


@pytest.mark.parametrize("horizon,n_basis", [(2, 2), (5, 1), (5, 6)])
def test_invalid_basis_dimensions_rejected(horizon, n_basis):
    with pytest.raises(ValueError):
        rbf_basis(horizon, n_basis)
