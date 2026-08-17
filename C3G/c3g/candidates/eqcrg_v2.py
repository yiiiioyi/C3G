"""Outcome-blind executable quotient-constrained recovery geometry compiler."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Iterable

import numpy as np


class EQCRGError(ValueError):
    pass


@dataclass(frozen=True)
class GeometryOperator:
    operator_id: str
    contact_depth_offset_m: float = 0.0
    wrist_yaw_rad: float = 0.0
    lateral_offset_m: float = 0.0


@dataclass(frozen=True)
class CompiledRecovery:
    class_id: str
    operator: GeometryOperator
    phase_names: tuple[str, ...]
    target_transforms: np.ndarray
    target_sha256: str
    gripper_rule: str
    producer: str
    consumer: str


FROZEN_OPERATORS = (
    GeometryOperator("EQ_NOMINAL"),
    GeometryOperator("EQ_DEPTH_NEG", contact_depth_offset_m=-0.005),
    GeometryOperator("EQ_DEPTH_POS", contact_depth_offset_m=0.005),
    GeometryOperator("EQ_YAW_NEG", wrist_yaw_rad=-np.pi / 36.0),
    GeometryOperator("EQ_YAW_POS", wrist_yaw_rad=np.pi / 36.0),
    GeometryOperator("EQ_LATERAL_NEG", lateral_offset_m=-0.01),
    GeometryOperator("EQ_LATERAL_POS", lateral_offset_m=0.01),
)


def _transform(value: np.ndarray, name: str) -> np.ndarray:
    array = np.asarray(value, dtype=np.float64)
    if array.shape != (4, 4) or not np.isfinite(array).all():
        raise EQCRGError(f"{name} must be finite 4x4")
    if not np.allclose(array[3], [0.0, 0.0, 0.0, 1.0], atol=0.0, rtol=0.0):
        raise EQCRGError(f"{name} is not homogeneous")
    rotation = array[:3, :3]
    if not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-7, rtol=0.0):
        raise EQCRGError(f"{name} rotation is not orthonormal")
    if np.linalg.det(rotation) < 0.999999:
        raise EQCRGError(f"{name} rotation is not proper")
    return array.copy()


def _hash_targets(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def compile_recovery(
    *,
    object_transform: np.ndarray,
    eef_transform: np.ndarray,
    object_half_extents_m: Iterable[float],
    operator: GeometryOperator,
) -> CompiledRecovery:
    """Compile one role-resolved top-grasp recovery without outcome information."""

    world_object = _transform(object_transform, "object_transform")
    world_eef = _transform(eef_transform, "eef_transform")
    extents = np.asarray(tuple(object_half_extents_m), dtype=np.float64)
    if extents.shape != (3,) or not np.isfinite(extents).all():
        raise EQCRGError("object_half_extents_m must be finite length 3")
    if np.any(extents <= 0.0) or np.any(extents > 0.5):
        raise EQCRGError("object_half_extents_m outside bounded workspace geometry")
    if abs(operator.contact_depth_offset_m) > 0.01:
        raise EQCRGError("contact depth offset outside frozen bound")
    if abs(operator.wrist_yaw_rad) > np.pi / 18.0:
        raise EQCRGError("wrist yaw outside frozen bound")
    if abs(operator.lateral_offset_m) > 0.02:
        raise EQCRGError("lateral offset outside frozen bound")

    yaw = operator.wrist_yaw_rad
    yaw_rotation = np.asarray(
        [[np.cos(yaw), -np.sin(yaw), 0.0], [np.sin(yaw), np.cos(yaw), 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    rotation = yaw_rotation @ world_eef[:3, :3]
    center = world_object[:3, 3]
    lateral_axis = world_object[:3, 0]
    top = center + np.asarray([0.0, 0.0, extents[2] + 0.02 + operator.contact_depth_offset_m])
    contact = top + operator.lateral_offset_m * lateral_axis
    positions = (
        contact + np.asarray([0.0, 0.0, 0.06]),
        contact + np.asarray([0.0, 0.0, 0.02]),
        contact,
        contact,
        contact + np.asarray([0.0, 0.0, 0.10]),
        contact + np.asarray([0.0, 0.0, 0.10]),
    )
    targets = np.repeat(np.eye(4, dtype=np.float64)[None], len(positions), axis=0)
    targets[:, :3, :3] = rotation
    targets[:, :3, 3] = np.asarray(positions)
    targets.setflags(write=False)
    return CompiledRecovery(
        class_id=operator.operator_id,
        operator=operator,
        phase_names=("pregrasp", "alignment", "contact", "stable_grasp", "initial_lift", "handoff"),
        target_transforms=targets,
        target_sha256=_hash_targets(targets),
        gripper_rule="OPEN_UNTIL_TARGET_OBJECT_CONTACT_THEN_CLOSE",
        producer="c3g.candidates.eqcrg_v2:compile_recovery",
        consumer="c3g.experiments.f4_task5_generator:_controller_action",
    )


def compile_frozen_library(
    *, object_transform: np.ndarray, eef_transform: np.ndarray, object_half_extents_m: Iterable[float]
) -> tuple[CompiledRecovery, ...]:
    values = tuple(
        compile_recovery(
            object_transform=object_transform,
            eef_transform=eef_transform,
            object_half_extents_m=object_half_extents_m,
            operator=operator,
        )
        for operator in FROZEN_OPERATORS
    )
    if len({item.target_sha256 for item in values}) != len(values):
        raise EQCRGError("declared K differs from statically compiled K_eff")
    return values
