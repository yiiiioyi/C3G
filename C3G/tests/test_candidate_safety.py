import numpy as np

from c3g.candidates.first_round import generate_first_round
from c3g.candidates.safety import SafetyConfig, apply_safety_filter
from c3g.types import ActionChunk, Candidate, CandidateSet


def _set(values, action_space="eef_delta"):
    action = ActionChunk(
        values=values,
        horizon=values.shape[0],
        action_dim=values.shape[1],
        action_space=action_space,
        normalization_id="fixture",
    )
    candidate = Candidate(
        candidate_id="candidate",
        parent_state_id="parent",
        family="fixture",
        before_safety=action,
        after_safety=action,
        valid=True,
    )
    return CandidateSet(parent_state_id="parent", candidates=(candidate,))


def test_safe_candidate_preserves_before_and_saves_separate_after():
    values = np.zeros((5, 7))
    result = apply_safety_filter(_set(values), SafetyConfig())
    candidate = result.candidate_set.candidates[0]
    assert candidate.valid and candidate.after_safety is not None
    assert candidate.before_safety is not candidate.after_safety
    np.testing.assert_array_equal(candidate.before_safety.values, candidate.after_safety.values)


def test_action_velocity_and_gripper_reasons_are_counted():
    values = np.zeros((5, 7))
    values[1, 0] = 2.0
    values[2, -1] = 1.5
    result = apply_safety_filter(
        _set(values), SafetyConfig(max_action_abs=1.0, max_step_delta_norm=0.5)
    )
    assert result.reason_counts == {"action_range": 1, "gripper_legality": 1, "velocity": 1}
    assert not result.candidate_set.candidates[0].valid


def test_workspace_and_collision_precheck():
    values = np.zeros((5, 7))
    values[:, 0] = 0.5
    config = SafetyConfig(
        workspace_lower=(-0.01, -0.01, -0.01),
        workspace_upper=(0.01, 0.01, 0.01),
        translation_scale_m=0.01,
    )
    result = apply_safety_filter(
        _set(values),
        config,
        initial_eef_position=np.zeros(3),
        collision_precheck=lambda candidate: False,
    )
    assert result.reason_counts == {"collision_precheck": 1, "workspace": 1}


def test_joint_limit_reason():
    values = np.zeros((5, 7))
    values[:, 2] = 2.0
    config = SafetyConfig(
        max_action_abs=3.0,
        joint_lower=(-1.0,) * 6,
        joint_upper=(1.0,) * 6,
    )
    result = apply_safety_filter(_set(values, "joint_position"), config)
    assert result.reason_counts == {"joint_limit": 1}


def test_upstream_invalid_candidate_is_not_replaced():
    base = ActionChunk(
        values=np.zeros((50, 7)), horizon=50, action_dim=7,
        action_space="joint_position", normalization_id="fixture"
    )
    candidates = generate_first_round(base, parent_state_id="parent", seed=0)
    result = apply_safety_filter(candidates, SafetyConfig())
    assert len(result.candidate_set.candidates) == 4
    assert result.reason_counts["structured_probe_requires_eef_delta"] == 1
