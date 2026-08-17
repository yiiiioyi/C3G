"""Pure diagnostics for an unmodified three-layer action contract audit."""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np


def service_array_hash(values: np.ndarray) -> str:
    """Reproduce the frozen service's shape-prefixed float64 array hash."""
    array = np.ascontiguousarray(values, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def panda_gripper_direction(values: np.ndarray) -> np.ndarray:
    """Expose PandaGripper.format_action's sign-only command semantics.

    This is a diagnostic semantic projection, not clipping and not a simulator
    step.  The stateful two-finger actuator update remains inside robosuite.
    """
    array = np.asarray(values)
    if array.ndim != 2 or array.shape[1] != 7:
        raise ValueError("Panda gripper diagnostic expects [H, 7] actions")
    if not np.isfinite(array).all():
        raise ValueError("Panda gripper diagnostic requires finite actions")
    result = np.asarray(array, dtype=np.float32).copy()
    result[:, 6] = np.sign(result[:, 6])
    return result


def summarize_action_array(values: np.ndarray) -> dict[str, Any]:
    array = np.asarray(values)
    if array.ndim != 2:
        raise ValueError("action diagnostic expects a rank-2 array")
    return {
        "dtype": str(array.dtype),
        "finite": bool(np.isfinite(array).all()),
        "per_dimension_max": np.max(array, axis=0).astype(float).tolist(),
        "per_dimension_min": np.min(array, axis=0).astype(float).tolist(),
        "shape": list(array.shape),
    }


def summarize_gripper_contract(
    values: np.ndarray, *, lower: float = -1.0, upper: float = 1.0
) -> dict[str, Any]:
    array = np.asarray(values)
    if array.ndim != 2 or array.shape[1] != 7:
        raise ValueError("gripper diagnostic expects [H, 7] actions")
    gripper = np.asarray(array[:, 6], dtype=np.float64)
    offending = np.flatnonzero((gripper < lower) | (gripper > upper)).astype(int)
    first_index = int(offending[0]) if offending.size else None
    first_value = float(gripper[first_index]) if first_index is not None else None
    return {
        "configured_lower_bound": float(lower),
        "configured_upper_bound": float(upper),
        "distance_beyond_lower_bound": float(max(0.0, lower - float(np.min(gripper)))),
        "distance_beyond_upper_bound": float(max(0.0, float(np.max(gripper)) - upper)),
        "first_offending_index": first_index,
        "first_offending_value": first_value,
        "gripper_max": float(np.max(gripper)),
        "gripper_min": float(np.min(gripper)),
        "gripper_values": gripper.tolist(),
        "offending_count": int(offending.size),
        "offending_step_indices": offending.tolist(),
    }
