import numpy as np
import pytest

from c3g.candidates.first_round import FirstRoundConfig, generate_first_round
from c3g.types import ActionChunk


def _base(action_space="eef_delta"):
    values = np.zeros((50, 7))
    values[20:, -1] = 1.0
    return ActionChunk(
        values=values,
        horizon=50,
        action_dim=7,
        action_space=action_space,
        normalization_id="mock-norm",
    )


def test_fixed_k0_families_and_base_index():
    result = generate_first_round(_base(), parent_state_id="parent", seed=3)
    assert len(result.candidates) == 4
    assert result.base_candidate_index == 0
    assert [candidate.family for candidate in result.candidates] == [
        "base",
        "temporal_residual",
        "structured_probe",
        "gripper_timing",
    ]
    np.testing.assert_array_equal(result.candidates[0].before_safety.values, _base().values)


def test_fixed_seed_reproducible_and_parameters_recorded():
    first = generate_first_round(_base(), parent_state_id="parent", seed=8)
    second = generate_first_round(_base(), parent_state_id="parent", seed=8)
    for left, right in zip(first.candidates, second.candidates):
        np.testing.assert_array_equal(left.before_safety.values, right.before_safety.values)
        assert left.parameters == right.parameters


def test_gripper_timing_changes_only_gripper_channel():
    result = generate_first_round(_base(), parent_state_id="parent", seed=0)
    shifted = result.candidates[3].before_safety.values
    np.testing.assert_array_equal(shifted[:, :-1], _base().values[:, :-1])
    assert not np.array_equal(shifted[:, -1], _base().values[:, -1])


def test_joint_pose_candidate_is_invalid_not_replaced():
    result = generate_first_round(
        _base("joint_position"), parent_state_id="parent", seed=0
    )
    candidate = result.candidates[2]
    assert len(result.candidates) == 4
    assert candidate.family == "structured_probe"
    assert not candidate.valid
    assert candidate.after_safety is None
    assert candidate.invalid_reason == "structured_probe_requires_eef_delta"


def test_candidate_budget_cannot_change():
    with pytest.raises(ValueError, match="K0=4"):
        FirstRoundConfig(candidate_count=5)
