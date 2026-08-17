"""Explicit adapters between physical residuals and environment actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
from numpy.typing import NDArray

from c3g.types import ActionChunk


class ActionAdapterError(ValueError):
    """Raised when action semantics, units, or bounds are invalid."""


def _finite_array(values, *, shape: tuple[int, ...], field_name: str) -> NDArray[np.float64]:
    array = np.asarray(values, dtype=np.float64)
    if array.shape != shape:
        raise ActionAdapterError(f"{field_name} must have shape {shape}; got {array.shape}")
    if not np.isfinite(array).all():
        raise ActionAdapterError(f"{field_name} must contain only finite values")
    return array


@dataclass(frozen=True)
class EEFDeltaAdapter:
    """Adapter for normalized relative OSC actions: xyz, axis-angle, gripper."""

    translation_scale_m: float
    rotation_scale_rad: float
    action_bound: float = 1.0
    gripper_lower: float = -1.0
    gripper_upper: float = 1.0

    def __post_init__(self) -> None:
        if self.translation_scale_m <= 0 or self.rotation_scale_rad <= 0:
            raise ActionAdapterError("EEF physical scales must be positive")
        if self.action_bound <= 0 or self.gripper_lower >= self.gripper_upper:
            raise ActionAdapterError("invalid EEF action bounds")

    @property
    def action_space(self) -> str:
        return "eef_delta"

    @property
    def action_dim(self) -> int:
        return 7

    @property
    def units(self) -> dict[str, str]:
        return {
            "environment_pose": "normalized_relative_osc",
            "physical_translation": "meter",
            "physical_rotation": "radian_axis_angle",
            "gripper": "normalized_command",
        }

    def validate(self, chunk: ActionChunk) -> None:
        if chunk.action_space != self.action_space or chunk.action_dim != self.action_dim:
            raise ActionAdapterError("action chunk is not 7D eef_delta")
        pose = chunk.values[:, :6]
        if np.any(np.abs(pose) > self.action_bound):
            raise ActionAdapterError("EEF environment pose action exceeds configured range")
        gripper = chunk.values[:, 6]
        if np.any((gripper < self.gripper_lower) | (gripper > self.gripper_upper)):
            raise ActionAdapterError("gripper command exceeds configured range")

    def physical_pose_residual_to_environment(
        self, residual_m_rad: NDArray[np.float64]
    ) -> NDArray[np.float64]:
        residual = np.asarray(residual_m_rad, dtype=np.float64)
        if residual.ndim != 2 or residual.shape[1] != 6:
            raise ActionAdapterError("physical EEF residual must have shape [H, 6]")
        if not np.isfinite(residual).all():
            raise ActionAdapterError("physical EEF residual must be finite")
        mapped = residual.copy()
        mapped[:, :3] /= self.translation_scale_m
        mapped[:, 3:] /= self.rotation_scale_rad
        return mapped

    def apply_physical_pose_residual(
        self,
        base: ActionChunk,
        residual_m_rad: NDArray[np.float64],
        *,
        gripper_command: Optional[NDArray[np.float64]] = None,
    ) -> ActionChunk:
        self.validate(base)
        residual = _finite_array(
            residual_m_rad,
            shape=(base.horizon, 6),
            field_name="physical EEF residual",
        )
        values = np.array(base.values, copy=True)
        values[:, :6] += self.physical_pose_residual_to_environment(residual)
        if gripper_command is not None:
            gripper = _finite_array(
                gripper_command,
                shape=(base.horizon,),
                field_name="gripper_command",
            )
            values[:, 6] = gripper
        result = ActionChunk(
            values=values,
            horizon=base.horizon,
            action_dim=base.action_dim,
            action_space=base.action_space,
            normalization_id=base.normalization_id,
        )
        self.validate(result)
        return result


EEFToJointMapper = Callable[
    [NDArray[np.float64], NDArray[np.float64]], NDArray[np.float64]
]


@dataclass(frozen=True)
class JointPositionAdapter:
    joint_lower_rad: NDArray[np.float64]
    joint_upper_rad: NDArray[np.float64]
    eef_to_joint_mapper: Optional[EEFToJointMapper] = None
    gripper_lower: float = -1.0
    gripper_upper: float = 1.0

    def __post_init__(self) -> None:
        lower = np.array(self.joint_lower_rad, dtype=np.float64, copy=True)
        upper = np.array(self.joint_upper_rad, dtype=np.float64, copy=True)
        if lower.ndim != 1 or upper.shape != lower.shape or lower.size == 0:
            raise ActionAdapterError("joint limits must be non-empty matching vectors")
        if not np.isfinite(lower).all() or not np.isfinite(upper).all():
            raise ActionAdapterError("joint limits must be finite")
        if np.any(lower >= upper):
            raise ActionAdapterError("joint lower limits must be below upper limits")
        lower.setflags(write=False)
        upper.setflags(write=False)
        object.__setattr__(self, "joint_lower_rad", lower)
        object.__setattr__(self, "joint_upper_rad", upper)

    @property
    def action_space(self) -> str:
        return "joint_position"

    @property
    def joint_dim(self) -> int:
        return int(self.joint_lower_rad.size)

    @property
    def action_dim(self) -> int:
        return self.joint_dim + 1

    @property
    def units(self) -> dict[str, str]:
        return {"joint_position": "radian", "gripper": "normalized_command"}

    def validate(self, chunk: ActionChunk) -> None:
        if chunk.action_space != self.action_space or chunk.action_dim != self.action_dim:
            raise ActionAdapterError("action chunk does not match joint_position adapter")
        joints = chunk.values[:, : self.joint_dim]
        if np.any(joints < self.joint_lower_rad) or np.any(joints > self.joint_upper_rad):
            raise ActionAdapterError("joint position exceeds configured limits")
        gripper = chunk.values[:, self.joint_dim]
        if np.any((gripper < self.gripper_lower) | (gripper > self.gripper_upper)):
            raise ActionAdapterError("gripper command exceeds configured range")

    def _build(self, base: ActionChunk, joint_values: NDArray[np.float64]) -> ActionChunk:
        values = np.array(base.values, copy=True)
        values[:, : self.joint_dim] = joint_values
        result = ActionChunk(
            values=values,
            horizon=base.horizon,
            action_dim=base.action_dim,
            action_space=base.action_space,
            normalization_id=base.normalization_id,
        )
        self.validate(result)
        return result

    def apply_joint_residual(
        self, base: ActionChunk, residual_rad: NDArray[np.float64]
    ) -> ActionChunk:
        self.validate(base)
        residual = _finite_array(
            residual_rad,
            shape=(base.horizon, self.joint_dim),
            field_name="joint residual",
        )
        return self._build(base, base.values[:, : self.joint_dim] + residual)

    def apply_physical_eef_residual(
        self, base: ActionChunk, residual_m_rad: NDArray[np.float64]
    ) -> ActionChunk:
        self.validate(base)
        residual = _finite_array(
            residual_m_rad,
            shape=(base.horizon, 6),
            field_name="physical EEF residual",
        )
        if self.eef_to_joint_mapper is None:
            raise ActionAdapterError(
                "EEF residual on joint_position actions requires an explicit IK/Jacobian mapper"
            )
        mapped = np.asarray(
            self.eef_to_joint_mapper(base.values[:, : self.joint_dim], residual),
            dtype=np.float64,
        )
        if mapped.shape != (base.horizon, self.joint_dim) or not np.isfinite(mapped).all():
            raise ActionAdapterError("IK/Jacobian mapper returned invalid joint positions")
        return self._build(base, mapped)
