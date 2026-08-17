from pathlib import Path

import numpy as np
import pytest

from c3g.types import (
    ActionChunk,
    BranchOutcome,
    Candidate,
    CandidateSet,
    CriticPrediction,
    ObservationRef,
    ParentStateRecord,
)


def _action(value: float = 0.0, *, horizon: int = 5, dim: int = 7) -> ActionChunk:
    return ActionChunk(
        values=np.full((horizon, dim), value),
        horizon=horizon,
        action_dim=dim,
        action_space="eef_delta",
        normalization_id="env_action_v1",
    )


def _candidate(candidate_id: str, parent: str = "parent-1", value: float = 0.0):
    action = _action(value)
    return Candidate(
        candidate_id=candidate_id,
        parent_state_id=parent,
        family="base" if candidate_id == "A" else "temporal_noise",
        before_safety=action,
        after_safety=action,
        valid=True,
    )


def test_action_chunk_validates_declared_shape_and_is_read_only():
    action = _action()
    assert action.shape == (5, 7)
    with pytest.raises(ValueError, match="read-only"):
        action.values[0, 0] = 1.0
    with pytest.raises(ValueError, match="does not match"):
        ActionChunk(
            values=np.zeros((4, 7)),
            horizon=5,
            action_dim=7,
            action_space="eef_delta",
            normalization_id="env_action_v1",
        )


def test_action_chunk_rejects_nonfinite_values():
    values = np.zeros((5, 7))
    values[0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        ActionChunk(values, 5, 7, "eef_delta", "env_action_v1")


def test_candidate_keeps_before_and_after_safety_separate():
    before = _action(0.5)
    after = _action(0.25)
    candidate = Candidate("B", "p", "noise", before, after, True)
    assert candidate.before_safety is before
    assert candidate.after_safety is after
    assert not np.array_equal(before.values, after.values)


def test_invalid_candidate_requires_reason_and_valid_requires_action():
    with pytest.raises(ValueError, match="after_safety"):
        Candidate("B", "p", "noise", _action(), None, True)
    with pytest.raises(ValueError, match="invalid_reason"):
        Candidate("B", "p", "noise", _action(), None, False)


def test_candidate_set_requires_base_at_zero_and_common_parent():
    candidates = (_candidate("A"), _candidate("B"))
    candidate_set = CandidateSet("parent-1", candidates)
    assert candidate_set.candidates[0].family == "base"
    with pytest.raises(ValueError, match="index 0"):
        CandidateSet("parent-1", candidates, base_candidate_index=1)
    with pytest.raises(ValueError, match="parent"):
        CandidateSet("parent-1", (candidates[0], _candidate("C", parent="other")))


def test_parent_state_rejects_duplicate_sensors():
    ref = ObservationRef("agentview", Path("frame.png"), "unknown", (64, 64, 3), "uint8")
    with pytest.raises(ValueError, match="unique"):
        ParentStateRecord("p", "task", 0, 0, "do task", (ref, ref), "unknown")


def test_censored_branch_cannot_claim_terminal_success():
    with pytest.raises(ValueError, match="censored"):
        BranchOutcome("p", "A", "terminal", True, 0.0, 1.0, 5, 5, True)


def test_uncensored_terminal_branch_requires_success():
    with pytest.raises(ValueError, match="terminal_success"):
        BranchOutcome("p", "A", "terminal", None, 0.0, 1.0, 5, 5, False)


def test_critic_prediction_validates_probability_and_vectors():
    prediction = CriticPrediction("A", np.array([0.1, 0.2, 0.3]), 0.7, np.ones(4))
    assert prediction.utility_mean == pytest.approx(0.2)
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        CriticPrediction("A", np.ones(3), 1.2, np.ones(4))
