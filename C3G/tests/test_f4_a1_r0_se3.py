import numpy as np
import pytest

from c3g.experiments.f4_a1_r0_validation import pure_math_test_results, validate_transform


def test_pure_math_contract() -> None:
    assert all(pure_math_test_results().values())


def test_transform_rejections() -> None:
    for index, value in enumerate((np.nan, np.inf)):
        transform = np.eye(4)
        transform[0, 0] = value
        with pytest.raises(ValueError, match="finite"):
            validate_transform(transform)
    nonorthogonal = np.eye(4)
    nonorthogonal[0, 1] = 0.2
    with pytest.raises(ValueError, match="non-orthogonal"):
        validate_transform(nonorthogonal)
    reflection = np.eye(4)
    reflection[0, 0] = -1
    with pytest.raises(ValueError, match="determinant"):
        validate_transform(reflection)
