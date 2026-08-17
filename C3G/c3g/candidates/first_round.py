"""Fixed-budget first-round C3G candidate construction."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from c3g.candidates.temporal_basis import sample_temporal_residual
from c3g.types import ActionChunk, Candidate, CandidateSet


@dataclass(frozen=True)
class FirstRoundConfig:
    candidate_count: int = 4
    temporal_scale: float = 0.04
    pose_scale: float = 0.03
    gripper_shift_steps: int = -2

    def __post_init__(self) -> None:
        if self.candidate_count != 4:
            raise ValueError("first round requires exactly K0=4")
        if self.temporal_scale < 0 or self.pose_scale < 0:
            raise ValueError("candidate scales must be non-negative")


def _chunk(base: ActionChunk, values: np.ndarray) -> ActionChunk:
    return ActionChunk(
        values=values,
        horizon=base.horizon,
        action_dim=base.action_dim,
        action_space=base.action_space,
        normalization_id=base.normalization_id,
    )


def _candidate(
    *,
    index: int,
    parent_state_id: str,
    family: str,
    action: ActionChunk,
    parameters: dict,
    valid: bool = True,
    reason: str | None = None,
) -> Candidate:
    return Candidate(
        candidate_id=f"{parent_state_id}:k0:{index}:{family}",
        parent_state_id=parent_state_id,
        family=family,
        before_safety=action,
        after_safety=action if valid else None,
        valid=valid,
        invalid_reason=reason,
        parameters=parameters,
    )


def _shift_gripper(values: np.ndarray, shift: int) -> np.ndarray:
    result = values.copy()
    channel = values[:, -1]
    if shift < 0:
        amount = min(-shift, len(channel) - 1)
        result[:-amount, -1] = channel[amount:]
        result[-amount:, -1] = channel[-1]
    elif shift > 0:
        amount = min(shift, len(channel) - 1)
        result[amount:, -1] = channel[:-amount]
        result[:amount, -1] = channel[0]
    return result


def generate_first_round(
    base_action: ActionChunk,
    *,
    parent_state_id: str,
    seed: int,
    config: FirstRoundConfig = FirstRoundConfig(),
) -> CandidateSet:
    if base_action.action_dim != 7:
        raise ValueError("first-round generator currently requires 7D actions")
    base_values = np.asarray(base_action.values)
    candidates = [
        _candidate(
            index=0,
            parent_state_id=parent_state_id,
            family="base",
            action=_chunk(base_action, base_values.copy()),
            parameters={"source": "frozen_base"},
        )
    ]

    temporal = sample_temporal_residual(
        base_values, seed=seed, scale=config.temporal_scale
    )
    temporal[:, -1] = 0.0
    candidates.append(
        _candidate(
            index=1,
            parent_state_id=parent_state_id,
            family="temporal_residual",
            action=_chunk(base_action, base_values + temporal),
            parameters={"seed": int(seed), "scale": config.temporal_scale, "basis": "rbf"},
        )
    )

    pose_values = base_values.copy()
    envelope = np.sin(np.linspace(0.0, np.pi, base_action.horizon))
    pose_values[:, 2] += config.pose_scale * envelope
    pose_valid = base_action.action_space == "eef_delta"
    candidates.append(
        _candidate(
            index=2,
            parent_state_id=parent_state_id,
            family="structured_probe",
            action=_chunk(base_action, pose_values),
            parameters={"axis": "z", "scale": config.pose_scale, "profile": "sine"},
            valid=pose_valid,
            reason=None if pose_valid else "structured_probe_requires_eef_delta",
        )
    )

    gripper_values = _shift_gripper(base_values, config.gripper_shift_steps)
    candidates.append(
        _candidate(
            index=3,
            parent_state_id=parent_state_id,
            family="gripper_timing",
            action=_chunk(base_action, gripper_values),
            parameters={"shift_steps": config.gripper_shift_steps},
        )
    )
    if len(candidates) != config.candidate_count:
        raise RuntimeError("first-round candidate budget violated")
    return CandidateSet(parent_state_id=parent_state_id, candidates=tuple(candidates))
