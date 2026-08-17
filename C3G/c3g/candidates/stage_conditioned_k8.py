"""Outcome-blind, stage-conditioned K=8 candidate construction for F3-C."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np

from c3g.action import ActionAdapterError, EEFDeltaAdapter


NO_CONTACT_FAMILIES = (
    "base",
    "blind_temporal_low",
    "blind_temporal_high",
    "approach_lateral_positive",
    "approach_lateral_negative",
    "approach_vertical_lower",
    "approach_slow_timewarp",
    "retreat_then_reapproach",
)

FAILED_GRASP_FAMILIES = (
    "base",
    "blind_temporal_low",
    "blind_temporal_high",
    "gripper_close_early",
    "gripper_close_late",
    "gripper_close_hold",
    "pregrasp_motion_hold",
    "slow_contact_window",
)


class F3CCandidateError(ValueError):
    """Raised when the frozen F3-C candidate contract cannot be satisfied."""


@dataclass(frozen=True)
class GeneratedCandidate:
    candidate_index: int
    candidate_family: str
    parameters: Mapping[str, Any]
    derived_parameters: Mapping[str, Any]
    before_safety: np.ndarray
    after_safety: np.ndarray | None
    valid: bool
    rejection_reasons: tuple[str, ...]


def _require_base(base_action: np.ndarray, *, horizon: int, action_dim: int) -> np.ndarray:
    base = np.asarray(base_action, dtype=np.float64)
    if base.shape != (horizon, action_dim):
        raise F3CCandidateError(
            f"base action shape must be {(horizon, action_dim)}; got {base.shape}"
        )
    if not np.isfinite(base).all():
        raise F3CCandidateError("base action must be finite")
    return np.array(base, dtype=np.float64, copy=True)


def _envelope(horizon: int) -> np.ndarray:
    values = np.sin(np.linspace(0.0, np.pi, horizon, dtype=np.float64)) ** 2
    values[0] = 0.0
    values[-1] = 0.0
    return values


def _smooth_pose(base_pose: np.ndarray) -> np.ndarray:
    padded = np.pad(base_pose, ((1, 1), (0, 0)), mode="edge")
    smooth = (padded[:-2] + 2.0 * padded[1:-1] + padded[2:]) / 4.0
    smooth[0] = base_pose[0]
    smooth[-1] = base_pose[-1]
    return smooth


def _blind_temporal(base: np.ndarray, strength: float) -> np.ndarray:
    result = base.copy()
    residual = (_smooth_pose(base[:, :6]) - base[:, :6]) * _envelope(len(base))[:, None]
    result[:, :6] += float(strength) * residual
    return result


def _approach_unit(base: np.ndarray, window_steps: int) -> np.ndarray:
    vector = np.mean(base[: int(window_steps), :3], axis=0)
    norm = float(np.linalg.norm(vector))
    if norm <= 1e-12:
        raise F3CCandidateError("Base translation direction is degenerate")
    return vector / norm


def _fit_additive_residual(
    base_pose: np.ndarray,
    residual: np.ndarray,
    *,
    action_bound: float,
    headroom_fraction: float,
) -> tuple[np.ndarray, float]:
    if residual.shape != base_pose.shape:
        raise F3CCandidateError("residual/base pose shape mismatch")
    headroom = np.where(
        residual >= 0.0,
        action_bound - base_pose,
        base_pose + action_bound,
    )
    permitted = np.maximum(0.0, headroom * float(headroom_fraction))
    applied = np.sign(residual) * np.minimum(np.abs(residual), permitted)
    nonzero = np.abs(residual) > 0.0
    scale = float(np.mean(np.abs(applied[nonzero] / residual[nonzero]))) if np.any(nonzero) else 1.0
    return base_pose + applied, scale


def _physical_translation_residual(
    base: np.ndarray,
    direction: np.ndarray,
    profile: np.ndarray,
    *,
    amplitude_m: float,
    translation_scale_m: float,
    action_bound: float,
    headroom_fraction: float,
) -> tuple[np.ndarray, float]:
    residual = np.zeros((len(base), 6), dtype=np.float64)
    residual[:, :3] = (
        float(amplitude_m) / float(translation_scale_m)
    ) * profile[:, None] * direction[None, :]
    return _fit_additive_residual(
        base[:, :6],
        residual,
        action_bound=action_bound,
        headroom_fraction=headroom_fraction,
    )


def _timewarp_pose(base: np.ndarray, factor: float) -> np.ndarray:
    result = base.copy()
    source = np.arange(len(base), dtype=np.float64) * float(factor)
    grid = np.arange(len(base), dtype=np.float64)
    for dim in range(6):
        result[:, dim] = np.interp(source, grid, base[:, dim])
    return result


def _gripper_onset(base: np.ndarray) -> int:
    indices = np.flatnonzero(base[:, 6] > 0.0)
    if not indices.size:
        raise F3CCandidateError("FAILED_GRASP Base action has no close onset")
    return int(indices[0])


def _shift_close(base: np.ndarray, shift_steps: int) -> np.ndarray:
    onset = _gripper_onset(base)
    shifted = min(max(0, onset + int(shift_steps)), len(base) - 1)
    result = base.copy()
    result[:, 6] = base[:, 6]
    if shifted < onset:
        result[shifted:onset, 6] = base[onset, 6]
    elif shifted > onset:
        result[onset:shifted, 6] = base[max(onset - 1, 0), 6]
    return result


def _close_hold_pulse(base: np.ndarray, *, hold_length: int, gap_steps: int) -> np.ndarray:
    onset = _gripper_onset(base)
    end = onset - int(gap_steps)
    start = end - int(hold_length)
    if start < 0 or end > onset or start >= end:
        raise F3CCandidateError("close-hold pulse does not fit before Base close onset")
    result = base.copy()
    result[start:end, 6] = base[onset, 6]
    return result


def _pregrasp_hold(base: np.ndarray, hold_length: int) -> np.ndarray:
    onset = _gripper_onset(base)
    start = onset - int(hold_length)
    if start < 1:
        raise F3CCandidateError("pregrasp hold does not fit before Base close onset")
    result = base.copy()
    result[start:onset, :6] = base[start - 1, :6]
    return result


def _slow_close_window(base: np.ndarray, *, radius: int, blend: float) -> np.ndarray:
    onset = _gripper_onset(base)
    start = max(1, onset - int(radius))
    end = min(len(base), onset + int(radius) + 1)
    result = base.copy()
    alpha = float(blend)
    result[start:end, :6] = (
        (1.0 - alpha) * base[start:end, :6]
        + alpha * base[start - 1 : end - 1, :6]
    )
    return result


def _candidate_before(
    base: np.ndarray,
    *,
    family: str,
    parameters: Mapping[str, Any],
    contract: Mapping[str, Any],
) -> tuple[np.ndarray, dict[str, Any]]:
    if family == "base":
        return base.copy(), {}
    if family.startswith("blind_temporal_"):
        return _blind_temporal(base, float(parameters["strength"])), {}
    if family in {"approach_lateral_positive", "approach_lateral_negative"}:
        approach = _approach_unit(base, int(parameters["direction_window_steps"]))
        lateral = np.array([-approach[1], approach[0], 0.0], dtype=np.float64)
        norm = float(np.linalg.norm(lateral))
        if norm <= 1e-12:
            raise F3CCandidateError("Base approach has no lateral plane component")
        lateral /= norm
        if family.endswith("negative"):
            lateral *= -1.0
        pose, scale = _physical_translation_residual(
            base,
            lateral,
            _envelope(len(base)),
            amplitude_m=float(parameters["amplitude_m"]),
            translation_scale_m=float(contract["translation_scale_m"]),
            action_bound=float(contract["action_bound"]),
            headroom_fraction=float(parameters["headroom_fraction"]),
        )
        result = base.copy()
        result[:, :6] = pose
        return result, {"applied_headroom_scale": scale}
    if family == "approach_vertical_lower":
        pose, scale = _physical_translation_residual(
            base,
            np.array([0.0, 0.0, -1.0]),
            _envelope(len(base)),
            amplitude_m=float(parameters["amplitude_m"]),
            translation_scale_m=float(contract["translation_scale_m"]),
            action_bound=float(contract["action_bound"]),
            headroom_fraction=float(parameters["headroom_fraction"]),
        )
        result = base.copy()
        result[:, :6] = pose
        return result, {"applied_headroom_scale": scale}
    if family == "approach_slow_timewarp":
        return _timewarp_pose(base, float(parameters["timewarp_factor"])), {}
    if family == "retreat_then_reapproach":
        approach = _approach_unit(base, int(parameters["direction_window_steps"]))
        profile = -np.sin(np.linspace(0.0, 2.0 * np.pi, len(base), dtype=np.float64))
        profile[0] = profile[-1] = 0.0
        pose, scale = _physical_translation_residual(
            base,
            approach,
            profile,
            amplitude_m=float(parameters["amplitude_m"]),
            translation_scale_m=float(contract["translation_scale_m"]),
            action_bound=float(contract["action_bound"]),
            headroom_fraction=float(parameters["headroom_fraction"]),
        )
        result = base.copy()
        result[:, :6] = pose
        return result, {
            "applied_headroom_scale": scale,
            "profile_discrete_sum": float(np.sum(profile)),
        }
    if family == "gripper_close_early":
        return _shift_close(base, -int(parameters["shift_steps"])), {}
    if family == "gripper_close_late":
        return _shift_close(base, int(parameters["shift_steps"])), {}
    if family == "gripper_close_hold":
        return _close_hold_pulse(
            base,
            hold_length=int(parameters["hold_length"]),
            gap_steps=int(parameters["gap_steps"]),
        ), {}
    if family == "pregrasp_motion_hold":
        return _pregrasp_hold(base, int(parameters["hold_length"])), {}
    if family == "slow_contact_window":
        return _slow_close_window(
            base,
            radius=int(parameters["window_radius"]),
            blend=float(parameters["blend"]),
        ), {}
    raise F3CCandidateError(f"unsupported candidate family: {family}")


def _safety_reasons(array: np.ndarray, contract: Mapping[str, Any]) -> tuple[str, ...]:
    reasons: list[str] = []
    if array.dtype != np.float64:
        reasons.append("unsupported_dtype")
    if array.shape != (int(contract["horizon"]), int(contract["action_dim"])):
        reasons.append("action_shape")
        return tuple(reasons)
    if not np.isfinite(array).all():
        reasons.append("nan_or_inf")
    if np.any(np.abs(array) > float(contract["action_bound"])):
        reasons.append("action_range")
    if np.max(
        np.linalg.norm(np.diff(array[:, :6], axis=0), axis=1), initial=0.0
    ) > float(contract["max_step_delta_norm"]):
        reasons.append("velocity")
    try:
        from c3g.types import ActionChunk

        EEFDeltaAdapter(
            translation_scale_m=float(contract["translation_scale_m"]),
            rotation_scale_rad=float(contract["rotation_scale_rad"]),
            action_bound=float(contract["action_bound"]),
            gripper_lower=float(contract["gripper_min"]),
            gripper_upper=float(contract["gripper_max"]),
        ).validate(
            ActionChunk(
                values=array,
                horizon=int(contract["horizon"]),
                action_dim=int(contract["action_dim"]),
                action_space=str(contract["action_space"]),
                normalization_id=str(contract["normalization_id"]),
            )
        )
    except (ActionAdapterError, ValueError):
        reasons.append("action_adapter_contract")
    return tuple(dict.fromkeys(reasons))


def generate_stage_conditioned_k8(
    base_action: np.ndarray,
    *,
    failure_type: str,
    slots: list[Mapping[str, Any]],
    contract: Mapping[str, Any],
) -> tuple[GeneratedCandidate, ...]:
    """Generate exactly the frozen eight slots without fallback or outcome access."""

    base = _require_base(
        base_action,
        horizon=int(contract["horizon"]),
        action_dim=int(contract["action_dim"]),
    )
    expected = NO_CONTACT_FAMILIES if failure_type == "NO_CONTACT" else FAILED_GRASP_FAMILIES
    if failure_type not in {"NO_CONTACT", "FAILED_GRASP"}:
        raise F3CCandidateError(f"unsupported failure type: {failure_type}")
    if len(slots) != 8 or tuple(slot["family"] for slot in slots) != expected:
        raise F3CCandidateError(f"frozen slot assignment drift for {failure_type}")
    if [int(slot["index"]) for slot in slots] != list(range(8)):
        raise F3CCandidateError("candidate indices must be exactly 0..7")

    generated: list[GeneratedCandidate] = []
    for slot in slots:
        before, derived = _candidate_before(
            base,
            family=str(slot["family"]),
            parameters=dict(slot["parameters"]),
            contract=contract,
        )
        before = np.asarray(before, dtype=np.float64)
        reasons = _safety_reasons(before, contract)
        after = None if reasons else np.array(before, dtype=np.float64, copy=True)
        generated.append(
            GeneratedCandidate(
                candidate_index=int(slot["index"]),
                candidate_family=str(slot["family"]),
                parameters=dict(slot["parameters"]),
                derived_parameters=derived,
                before_safety=before,
                after_safety=after,
                valid=not reasons,
                rejection_reasons=reasons,
            )
        )
    return tuple(generated)
