"""Synthetic-init parent materialization and exact frozen-parent restore for P1-S3."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.experiments.f4_a1a_raw_success import _transform
from c3g.experiments.c3g_p1_perturbation import (
    OBJECT_NAMES,
    PerturbationSpec,
    object_positions,
    translate_object_free_joint,
)
from c3g.sim.libero import LiberoSimulationSnapshot
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
    build_libero_policy_state,
    load_position_task_definition,
)
from c3g.sim.libero_state import (
    LIBERO_SNAPSHOT_SCHEMA,
    LiberoStateClosure,
    configure_deterministic_renderer,
)


class S3ParentError(RuntimeError):
    pass


def load_snapshot(path: Path, expected_hash: str | None = None) -> LiberoSimulationSnapshot:
    with np.load(path, allow_pickle=False) as archive:
        payload = {key: np.asarray(archive[key]).copy() for key in archive.files}
    closure = LiberoStateClosure.from_payload(payload)
    if expected_hash is not None and closure.state_hash != expected_hash:
        raise S3ParentError("stored S3 parent closure hash mismatch")
    state = np.asarray(closure.payload["sim/flattened_state"]).copy()
    state.setflags(write=False)
    return LiberoSimulationSnapshot(
        schema_version=LIBERO_SNAPSHOT_SCHEMA,
        state=state,
        state_hash=closure.state_hash,
        closure=closure,
        observation_hash="",
    )


class S3SyntheticParentAdapter(PositionTaskTransplantAdapter):
    """Same frozen task/runtime, using a seeded new reset or a frozen S3 closure."""

    def __init__(
        self,
        config: PositionTaskTransplantConfig,
        *,
        perturbation: PerturbationSpec | None = None,
        frozen_snapshot: LiberoSimulationSnapshot | None = None,
    ) -> None:
        if perturbation is not None and frozen_snapshot is not None:
            raise ValueError("perturbation and frozen_snapshot are mutually exclusive")
        self.s3_perturbation = perturbation
        self.s3_frozen_snapshot = frozen_snapshot
        self.preperturbation_positions: dict[str, np.ndarray] = {}
        self.preperturbation_transforms: dict[str, np.ndarray] = {}
        super().__init__(config)

    def _new_environment(self) -> None:
        from libero.libero.envs import OffScreenRenderEnv

        self._assert_canonical_runtime(OffScreenRenderEnv)
        if self._env is not None:
            self.close()
        definition = load_position_task_definition(
            code_root=self.transplant_config.code_root,
            data_root=self.transplant_config.data_root,
            suite=self.config.suite,
            task_id=self.config.task_id,
        )
        self.task_definition = definition
        self._task_instruction = definition.task_language
        self._env = OffScreenRenderEnv(
            bddl_file_name=str(definition.bddl_path),
            camera_names=["agentview", "robot0_eye_in_hand"],
            camera_heights=self.config.observation_size,
            camera_widths=self.config.observation_size,
            render_gpu_device_id=-1,
            horizon=self.transplant_config.max_episode_steps,
        )
        self.env.seed(self.config.seed)
        self.env.reset()
        for robot in self.env.robots:
            robot.controller.use_delta = True
        configure_deterministic_renderer(
            self.env, offsamples=self.config.renderer_offsamples
        )

    def reset(self) -> dict[str, Any]:
        self._new_environment()
        if self.s3_frozen_snapshot is not None:
            for robot_index, robot in enumerate(self.env.robots):
                key = f"robot/{robot_index}/gripper_current_action"
                if key not in self.s3_frozen_snapshot.closure.payload:
                    continue
                current = np.asarray(robot.gripper.current_action)
                frozen = np.asarray(
                    self.s3_frozen_snapshot.closure.payload[key]
                )
                if current.shape == frozen.shape:
                    continue
                if (
                    type(robot.gripper).__name__ != "PandaGripper"
                    or current.shape != (1,)
                    or frozen.shape != (2,)
                ):
                    raise S3ParentError(
                        "unsupported fresh-runtime gripper restore shape"
                    )
                robot.gripper.current_action = np.zeros(
                    frozen.shape, dtype=current.dtype
                )
            self.restore_state(self.s3_frozen_snapshot)
            observation = self.current_observation()
            if (
                self.s3_frozen_snapshot.observation_hash
                and self.observation_hash()
                != self.s3_frozen_snapshot.observation_hash
            ):
                raise S3ParentError("frozen S3 parent observation hash mismatch")
            build_libero_policy_state(observation)
            return observation

        passive = np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float32)
        for _ in range(self.config.settle_steps):
            self.env.step(passive)
        self.env._update_observables(force=True)
        self._last_observation = self.env.env._get_observations()
        self.preperturbation_positions = object_positions(self)
        inner = self.env.env
        self.preperturbation_transforms = {
            label: _transform(
                inner.sim.data.body_xpos[inner.obj_body_id[name]],
                inner.sim.data.body_xquat[inner.obj_body_id[name]],
                order="wxyz",
            )
            for label, name in OBJECT_NAMES.items()
        }
        self.preperturbation_transforms["eef"] = _transform(
            self._last_observation["robot0_eef_pos"],
            self._last_observation["robot0_eef_quat"],
            order="xyzw",
        )
        if self.s3_perturbation is None:
            build_libero_policy_state(self._last_observation)
            self._last_failure_signals = self.get_failure_signals()
            self._reset_episode_termination_state()
            return self._last_observation
        vector = np.asarray(
            self.s3_perturbation.translation_xyz_m, dtype=np.float64
        )
        targets = {
            "object_translation": (OBJECT_NAMES["black_bowl"],),
            "source_support_translation": (
                OBJECT_NAMES["black_bowl"],
                OBJECT_NAMES["ramekin"],
            ),
            "goal_support_translation": (OBJECT_NAMES["plate"],),
        }[self.s3_perturbation.perturbation_type]
        for name in targets:
            translate_object_free_joint(self, name, vector)
        self.env.env.sim.forward()
        self.env._post_process()
        self.env._update_observables(force=True)
        for _ in range(self.s3_perturbation.settle_steps):
            self.env.step(passive)
        configure_deterministic_renderer(
            self.env, offsamples=self.config.renderer_offsamples
        )
        self.env._update_observables(force=True)
        self._last_observation = self.env.env._get_observations()
        build_libero_policy_state(self._last_observation)
        self._last_failure_signals = self.get_failure_signals()
        self._reset_episode_termination_state()
        return self._last_observation


def build_s3_adapter(
    *,
    root: Path,
    base_protocol: Mapping[str, Any],
    synthetic_row: int,
    reset_seed: int,
    perturbation: PerturbationSpec | None = None,
    snapshot: LiberoSimulationSnapshot | None = None,
) -> S3SyntheticParentAdapter:
    runtime = base_protocol["runtime"]
    authority = base_protocol["authority"]
    config = PositionTaskTransplantConfig(
        suite=authority["selected_suite"],
        task_id=int(authority["selected_task"]),
        episode_index=int(synthetic_row),
        seed=int(reset_seed),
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
    return S3SyntheticParentAdapter(
        config, perturbation=perturbation, frozen_snapshot=snapshot
    )
