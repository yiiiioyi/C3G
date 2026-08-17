"""Fail-closed candidate safety constraints with reason accounting."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from c3g.types import ActionChunk, Candidate, CandidateSet


CollisionPrecheck = Callable[[Candidate], bool]


@dataclass(frozen=True)
class SafetyConfig:
    max_action_abs: float = 1.0
    max_step_delta_norm: float = 1.0
    gripper_min: float = -1.0
    gripper_max: float = 1.0
    joint_lower: Optional[tuple[float, ...]] = None
    joint_upper: Optional[tuple[float, ...]] = None
    workspace_lower: Optional[tuple[float, float, float]] = None
    workspace_upper: Optional[tuple[float, float, float]] = None
    translation_scale_m: float = 0.01

    def __post_init__(self) -> None:
        if self.max_action_abs <= 0 or self.max_step_delta_norm <= 0:
            raise ValueError("action and velocity limits must be positive")
        if self.gripper_min >= self.gripper_max:
            raise ValueError("invalid gripper range")
        if (self.joint_lower is None) != (self.joint_upper is None):
            raise ValueError("joint limits require both lower and upper")
        if (self.workspace_lower is None) != (self.workspace_upper is None):
            raise ValueError("workspace requires both lower and upper")


@dataclass(frozen=True)
class SafetyFilterResult:
    candidate_set: CandidateSet
    reason_counts: dict[str, int]


def _copy_action(action: ActionChunk) -> ActionChunk:
    return ActionChunk(
        values=action.values,
        horizon=action.horizon,
        action_dim=action.action_dim,
        action_space=action.action_space,
        normalization_id=action.normalization_id,
    )


def _reasons(
    candidate: Candidate,
    config: SafetyConfig,
    *,
    initial_eef_position: Optional[np.ndarray],
    collision_precheck: Optional[CollisionPrecheck],
) -> list[str]:
    if not candidate.valid:
        return [candidate.invalid_reason or "upstream_invalid"]
    values = np.asarray(candidate.before_safety.values)
    reasons: list[str] = []
    if np.max(np.abs(values[:, :-1])) > config.max_action_abs:
        reasons.append("action_range")
    if np.max(np.linalg.norm(np.diff(values[:, :-1], axis=0), axis=1), initial=0.0) > config.max_step_delta_norm:
        reasons.append("velocity")
    gripper = values[:, -1]
    if np.any(gripper < config.gripper_min) or np.any(gripper > config.gripper_max):
        reasons.append("gripper_legality")

    if candidate.before_safety.action_space == "joint_position" and config.joint_lower is not None:
        lower = np.asarray(config.joint_lower, dtype=np.float64)
        upper = np.asarray(config.joint_upper, dtype=np.float64)
        joints = values[:, :-1]
        if lower.shape != (joints.shape[1],) or upper.shape != lower.shape:
            reasons.append("joint_limit_config_shape")
        elif np.any(joints < lower) or np.any(joints > upper):
            reasons.append("joint_limit")

    if candidate.before_safety.action_space == "eef_delta" and config.workspace_lower is not None:
        if initial_eef_position is None:
            reasons.append("workspace_context_missing")
        else:
            initial = np.asarray(initial_eef_position, dtype=np.float64)
            if initial.shape != (3,) or not np.isfinite(initial).all():
                reasons.append("workspace_context_invalid")
            else:
                trajectory = initial + np.cumsum(
                    values[:, :3] * config.translation_scale_m, axis=0
                )
                lower = np.asarray(config.workspace_lower)
                upper = np.asarray(config.workspace_upper)
                if np.any(trajectory < lower) or np.any(trajectory > upper):
                    reasons.append("workspace")

    if collision_precheck is not None and not collision_precheck(candidate):
        reasons.append("collision_precheck")
    return reasons


def apply_safety_filter(
    candidate_set: CandidateSet,
    config: SafetyConfig,
    *,
    initial_eef_position: Optional[np.ndarray] = None,
    collision_precheck: Optional[CollisionPrecheck] = None,
) -> SafetyFilterResult:
    filtered: list[Candidate] = []
    counts: Counter[str] = Counter()
    for candidate in candidate_set.candidates:
        reasons = _reasons(
            candidate,
            config,
            initial_eef_position=initial_eef_position,
            collision_precheck=collision_precheck,
        )
        counts.update(reasons)
        valid = not reasons
        filtered.append(
            Candidate(
                candidate_id=candidate.candidate_id,
                parent_state_id=candidate.parent_state_id,
                family=candidate.family,
                before_safety=candidate.before_safety,
                after_safety=_copy_action(candidate.before_safety) if valid else None,
                valid=valid,
                invalid_reason=None if valid else ";".join(reasons),
                parameters=candidate.parameters,
            )
        )
    return SafetyFilterResult(
        candidate_set=CandidateSet(
            parent_state_id=candidate_set.parent_state_id,
            candidates=tuple(filtered),
            base_candidate_index=0,
        ),
        reason_counts=dict(sorted(counts.items())),
    )
