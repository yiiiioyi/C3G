"""Outcome-blind physical perturbations for the C3G P1 engineering pilot."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
    build_libero_policy_state,
)
from c3g.sim.libero_state import configure_deterministic_renderer


OBJECT_NAMES = {
    "black_bowl": "akita_black_bowl_1",
    "ramekin": "glazed_rim_porcelain_ramekin_1",
    "plate": "plate_1",
}


class P1PerturbationError(RuntimeError):
    pass


@dataclass(frozen=True)
class PerturbationSpec:
    perturbation_type: str
    translation_xyz_m: tuple[float, float, float]
    settle_steps: int = 10

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "PerturbationSpec":
        vector = tuple(float(x) for x in value["translation_xyz_m"])
        if len(vector) != 3 or not np.isfinite(vector).all():
            raise ValueError("P1 perturbation translation must be finite xyz")
        kind = str(value["perturbation_type"])
        if kind not in {"object_translation", "source_support_translation", "goal_support_translation"}:
            raise ValueError(f"unsupported P1 perturbation: {kind}")
        return cls(kind, vector)


def free_joint_qpos_address(model: Any, body_id: int) -> int:
    """Resolve a movable object's free-joint qpos address, failing closed."""

    joint_count = int(model.body_jntnum[body_id])
    first_joint = int(model.body_jntadr[body_id])
    if joint_count != 1 or first_joint < 0:
        raise P1PerturbationError(f"object body does not have exactly one joint: {body_id}")
    # MuJoCo mjJNT_FREE is enum value 0 in the pinned runtime.
    if int(model.jnt_type[first_joint]) != 0:
        raise P1PerturbationError(f"object body joint is not free: {body_id}")
    address = int(model.jnt_qposadr[first_joint])
    if address < 0:
        raise P1PerturbationError(f"invalid object qpos address: {body_id}")
    return address


def translate_object_free_joint(adapter: PositionTaskTransplantAdapter, object_name: str, vector: np.ndarray) -> None:
    inner = adapter.env.env
    if object_name not in inner.obj_body_id:
        raise P1PerturbationError(f"task object missing: {object_name}")
    body_id = int(inner.obj_body_id[object_name])
    address = free_joint_qpos_address(inner.sim.model, body_id)
    inner.sim.data.qpos[address : address + 3] += np.asarray(vector, dtype=np.float64)


def object_positions(adapter: PositionTaskTransplantAdapter) -> dict[str, np.ndarray]:
    inner = adapter.env.env
    return {
        label: np.asarray(inner.sim.data.body_xpos[inner.obj_body_id[name]], dtype=np.float64).copy()
        for label, name in OBJECT_NAMES.items()
    }


def object_and_eef_poses(adapter: PositionTaskTransplantAdapter) -> dict[str, dict[str, Any]]:
    """Capture finite world poses with explicit quaternion conventions."""

    observation = adapter.current_observation()
    inner = adapter.env.env
    result: dict[str, dict[str, Any]] = {
        "eef": {
            "position_xyz_m": np.asarray(
                observation["robot0_eef_pos"], dtype=np.float64
            ).tolist(),
            "quaternion_xyzw": np.asarray(
                observation["robot0_eef_quat"], dtype=np.float64
            ).tolist(),
        }
    }
    for label, name in OBJECT_NAMES.items():
        body_id = int(inner.obj_body_id[name])
        result[label] = {
            "position_xyz_m": np.asarray(
                inner.sim.data.body_xpos[body_id], dtype=np.float64
            ).tolist(),
            "quaternion_wxyz": np.asarray(
                inner.sim.data.body_xquat[body_id], dtype=np.float64
            ).tolist(),
        }
    if not all(
        np.isfinite(np.asarray(value, dtype=np.float64)).all()
        for pose in result.values()
        for value in pose.values()
    ):
        raise P1PerturbationError("non-finite object/eef pose")
    return result


def contact_pairs(adapter: PositionTaskTransplantAdapter) -> list[dict[str, str]]:
    outer, inner = adapter.env, adapter.env.env
    labels: dict[str, str] = {}
    for label, name in OBJECT_NAMES.items():
        model = inner.get_object(name)
        if model is None:
            raise P1PerturbationError(f"task object model missing: {name}")
        for geom in model.contact_geoms:
            labels[str(geom)] = label
    result = []
    for contact in outer.sim.data.contact[: int(outer.sim.data.ncon)]:
        first = str(outer.sim.model.geom_id2name(int(contact.geom1)) or "")
        second = str(outer.sim.model.geom_id2name(int(contact.geom2)) or "")
        if first in labels or second in labels:
            result.append({
                "geom_a": first,
                "geom_b": second,
                "object_a": labels.get(first, f"other:{first}"),
                "object_b": labels.get(second, f"other:{second}"),
            })
    return sorted(result, key=lambda x: (x["geom_a"], x["geom_b"]))


class PerturbedPositionTaskTransplantAdapter(PositionTaskTransplantAdapter):
    """Canonical Position adapter with one preregistered post-reset translation."""

    def __init__(self, config: PositionTaskTransplantConfig, perturbation: PerturbationSpec) -> None:
        self.perturbation = perturbation
        self.canonical_positions: dict[str, np.ndarray] = {}
        super().__init__(config)

    def reset(self) -> dict[str, Any]:
        super().reset()
        self.canonical_positions = object_positions(self)
        vector = np.asarray(self.perturbation.translation_xyz_m, dtype=np.float64)
        targets = {
            "object_translation": (OBJECT_NAMES["black_bowl"],),
            "source_support_translation": (OBJECT_NAMES["black_bowl"], OBJECT_NAMES["ramekin"]),
            "goal_support_translation": (OBJECT_NAMES["plate"],),
        }[self.perturbation.perturbation_type]
        for name in targets:
            translate_object_free_joint(self, name, vector)
        self.env.env.sim.forward()
        self.env._post_process()
        self.env._update_observables(force=True)
        for _ in range(self.perturbation.settle_steps):
            self.env.step(np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float32))
        configure_deterministic_renderer(self.env, offsamples=self.config.renderer_offsamples)
        self.env._update_observables(force=True)
        self._last_observation = self.env.env._get_observations()
        build_libero_policy_state(self._last_observation)
        self._last_failure_signals = self.get_failure_signals()
        self._reset_episode_termination_state()
        return self._last_observation


def build_perturbed_adapter(
    *, root: Any, base_protocol: Mapping[str, Any], init_row: int, spec: PerturbationSpec
) -> PerturbedPositionTaskTransplantAdapter:
    runtime = base_protocol["runtime"]
    authority = base_protocol["authority"]
    seed = int(runtime["environment_seed_base"]) + int(authority["selected_task"]) * 100 + int(init_row)
    config = PositionTaskTransplantConfig(
        suite=authority["selected_suite"],
        task_id=int(authority["selected_task"]),
        episode_index=int(init_row),
        seed=seed,
        code_root=Path(runtime["code_root"]),
        data_root=Path(runtime["data_root"]),
        identity_path=root / runtime["benchmark_identity_path"],
        canonical_runtime_root=Path(runtime["canonical_runtime_root"]),
        observation_size=int(runtime["observation_size"]),
        settle_steps=int(runtime["settle_steps"]),
        renderer_offsamples=int(runtime["renderer_offsamples"]),
        control_mode=runtime["control_mode"],
        max_episode_steps=int(runtime["max_episode_steps"]),
    )
    return PerturbedPositionTaskTransplantAdapter(config, spec)
