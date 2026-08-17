"""Strongly validated core records shared across the C3G pipeline."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import numpy as np
from numpy.typing import NDArray


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SUPPORTED_ACTION_SPACES = {"eef_delta", "joint_position"}


def _require_nonempty(value: str, field_name: str) -> str:
    result = str(value).strip()
    if not result:
        raise ValueError(f"{field_name} must not be empty")
    return result


def _require_sha256_or_unknown(value: str, field_name: str) -> str:
    result = str(value).strip().lower()
    if result != "unknown" and not _SHA256_RE.fullmatch(result):
        raise ValueError(f"{field_name} must be a lowercase SHA256 or 'unknown'")
    return result


def _readonly_float_array(values: Any, *, ndim: int, field_name: str) -> NDArray[np.float64]:
    array = np.array(values, dtype=np.float64, copy=True)
    if array.ndim != ndim:
        raise ValueError(f"{field_name} must have {ndim} dimensions; got {array.shape}")
    if not np.isfinite(array).all():
        raise ValueError(f"{field_name} must contain only finite values")
    array.setflags(write=False)
    return array


@dataclass(frozen=True)
class ObservationRef:
    sensor: str
    path: Path
    sha256: str
    shape: tuple[int, ...]
    dtype: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "sensor", _require_nonempty(self.sensor, "sensor"))
        object.__setattr__(self, "path", Path(self.path))
        object.__setattr__(
            self, "sha256", _require_sha256_or_unknown(self.sha256, "observation sha256")
        )
        if not self.shape or any(int(size) <= 0 for size in self.shape):
            raise ValueError("observation shape dimensions must be positive")
        object.__setattr__(self, "shape", tuple(int(size) for size in self.shape))
        object.__setattr__(self, "dtype", _require_nonempty(self.dtype, "dtype"))


@dataclass(frozen=True)
class ActionChunk:
    values: NDArray[np.float64]
    horizon: int
    action_dim: int
    action_space: str
    normalization_id: str

    def __post_init__(self) -> None:
        values = _readonly_float_array(self.values, ndim=2, field_name="action values")
        if int(self.horizon) <= 0 or int(self.action_dim) <= 0:
            raise ValueError("action horizon and action_dim must be positive")
        expected_shape = (int(self.horizon), int(self.action_dim))
        if values.shape != expected_shape:
            raise ValueError(
                f"action shape {values.shape} does not match declared {expected_shape}"
            )
        action_space = str(self.action_space).strip().lower()
        if action_space not in _SUPPORTED_ACTION_SPACES:
            raise ValueError(f"unsupported action_space: {self.action_space!r}")
        object.__setattr__(self, "values", values)
        object.__setattr__(self, "horizon", int(self.horizon))
        object.__setattr__(self, "action_dim", int(self.action_dim))
        object.__setattr__(self, "action_space", action_space)
        object.__setattr__(
            self,
            "normalization_id",
            _require_nonempty(self.normalization_id, "normalization_id"),
        )

    @property
    def shape(self) -> tuple[int, int]:
        return (self.horizon, self.action_dim)


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    parent_state_id: str
    family: str
    before_safety: ActionChunk
    after_safety: Optional[ActionChunk]
    valid: bool
    invalid_reason: Optional[str] = None
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "candidate_id", _require_nonempty(self.candidate_id, "candidate_id")
        )
        object.__setattr__(
            self,
            "parent_state_id",
            _require_nonempty(self.parent_state_id, "parent_state_id"),
        )
        object.__setattr__(self, "family", _require_nonempty(self.family, "family"))
        if self.valid and self.after_safety is None:
            raise ValueError("valid candidate requires an after_safety action")
        if not self.valid and not self.invalid_reason:
            raise ValueError("invalid candidate requires invalid_reason")
        if self.after_safety is not None:
            if self.after_safety.shape != self.before_safety.shape:
                raise ValueError("before/after safety action shapes must match")
            if self.after_safety.action_space != self.before_safety.action_space:
                raise ValueError("before/after safety action spaces must match")
            if self.after_safety.normalization_id != self.before_safety.normalization_id:
                raise ValueError("before/after safety normalization IDs must match")
        object.__setattr__(self, "parameters", dict(self.parameters))


@dataclass(frozen=True)
class ParentStateRecord:
    parent_state_id: str
    task_id: str
    episode_seed: int
    decision_step: int
    instruction: str
    observation_refs: tuple[ObservationRef, ...]
    sim_state_hash: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "parent_state_id",
            _require_nonempty(self.parent_state_id, "parent_state_id"),
        )
        object.__setattr__(self, "task_id", _require_nonempty(self.task_id, "task_id"))
        object.__setattr__(self, "instruction", _require_nonempty(self.instruction, "instruction"))
        if int(self.episode_seed) < 0 or int(self.decision_step) < 0:
            raise ValueError("episode_seed and decision_step must be non-negative")
        refs = tuple(self.observation_refs)
        sensors = [ref.sensor for ref in refs]
        if len(sensors) != len(set(sensors)):
            raise ValueError("observation sensor names must be unique")
        object.__setattr__(self, "observation_refs", refs)
        object.__setattr__(
            self,
            "sim_state_hash",
            _require_sha256_or_unknown(self.sim_state_hash, "sim_state_hash"),
        )


@dataclass(frozen=True)
class BranchOutcome:
    parent_state_id: str
    candidate_id: str
    label_mode: str
    terminal_success: Optional[bool]
    progress_before: float
    progress_after: float
    executed_prefix_length: int
    rollout_length: int
    censored: bool
    failure_signals: Mapping[str, bool] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "parent_state_id",
            _require_nonempty(self.parent_state_id, "parent_state_id"),
        )
        object.__setattr__(
            self, "candidate_id", _require_nonempty(self.candidate_id, "candidate_id")
        )
        if self.label_mode not in {"short_horizon", "terminal"}:
            raise ValueError("label_mode must be 'short_horizon' or 'terminal'")
        if self.censored and self.terminal_success is not None:
            raise ValueError("censored outcome cannot carry a terminal success label")
        if not self.censored and self.label_mode == "terminal" and self.terminal_success is None:
            raise ValueError("uncensored terminal outcome requires terminal_success")
        for field_name, value in {
            "progress_before": self.progress_before,
            "progress_after": self.progress_after,
        }.items():
            if not math.isfinite(float(value)):
                raise ValueError(f"{field_name} must be finite")
        if int(self.executed_prefix_length) < 0 or int(self.rollout_length) < 0:
            raise ValueError("execution lengths must be non-negative")
        if self.executed_prefix_length > self.rollout_length:
            raise ValueError("executed prefix cannot exceed rollout length")
        object.__setattr__(self, "failure_signals", dict(self.failure_signals))


@dataclass(frozen=True)
class CandidateSet:
    parent_state_id: str
    candidates: tuple[Candidate, ...]
    base_candidate_index: int = 0

    def __post_init__(self) -> None:
        parent_state_id = _require_nonempty(self.parent_state_id, "parent_state_id")
        candidates = tuple(self.candidates)
        if not candidates:
            raise ValueError("candidate set must not be empty")
        if int(self.base_candidate_index) != 0:
            raise ValueError("base candidate must remain at index 0")
        ids = [candidate.candidate_id for candidate in candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("candidate IDs must be unique within a set")
        if any(candidate.parent_state_id != parent_state_id for candidate in candidates):
            raise ValueError("all candidates must belong to the candidate-set parent")
        reference = candidates[0].before_safety
        for candidate in candidates[1:]:
            action = candidate.before_safety
            if action.shape != reference.shape or action.action_space != reference.action_space:
                raise ValueError("all candidate actions must share shape and action space")
        object.__setattr__(self, "parent_state_id", parent_state_id)
        object.__setattr__(self, "candidates", candidates)
        object.__setattr__(self, "base_candidate_index", 0)


@dataclass(frozen=True)
class CriticPrediction:
    candidate_id: str
    utility_heads: NDArray[np.float64]
    success_probability: float
    outcome_vector: NDArray[np.float64]

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "candidate_id", _require_nonempty(self.candidate_id, "candidate_id")
        )
        utilities = _readonly_float_array(
            self.utility_heads, ndim=1, field_name="utility_heads"
        )
        outcome = _readonly_float_array(
            self.outcome_vector, ndim=1, field_name="outcome_vector"
        )
        if utilities.size == 0 or outcome.size == 0:
            raise ValueError("critic vectors must not be empty")
        probability = float(self.success_probability)
        if not 0.0 <= probability <= 1.0:
            raise ValueError("success_probability must be in [0, 1]")
        object.__setattr__(self, "utility_heads", utilities)
        object.__setattr__(self, "outcome_vector", outcome)
        object.__setattr__(self, "success_probability", probability)

    @property
    def utility_mean(self) -> float:
        return float(self.utility_heads.mean())

    @property
    def utility_std(self) -> float:
        return float(self.utility_heads.std())


@dataclass(frozen=True)
class ExperimentResult:
    experiment_id: str
    method: str
    config_sha256: str
    git_commit: str
    metrics: Mapping[str, float]
    artifact_paths: tuple[Path, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "experiment_id", _require_nonempty(self.experiment_id, "experiment_id")
        )
        object.__setattr__(self, "method", _require_nonempty(self.method, "method"))
        object.__setattr__(
            self,
            "config_sha256",
            _require_sha256_or_unknown(self.config_sha256, "config_sha256"),
        )
        object.__setattr__(
            self, "git_commit", _require_nonempty(self.git_commit, "git_commit")
        )
        metrics = {str(key): float(value) for key, value in self.metrics.items()}
        if any(not math.isfinite(value) for value in metrics.values()):
            raise ValueError("experiment metrics must be finite")
        object.__setattr__(self, "metrics", metrics)
        object.__setattr__(
            self, "artifact_paths", tuple(Path(path) for path in self.artifact_paths)
        )
