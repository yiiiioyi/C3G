"""CPU-only real LIBERO adapter for bounded C3G replay audits."""

from __future__ import annotations

import hashlib
import importlib.metadata
import os
import inspect
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import numpy as np

from c3g.sim.base import (
    SimulationAdapter,
    SimulationCapabilities,
    SimulationSnapshot,
    SimulationStepResult,
)
from c3g.sim.libero_state import (
    LIBERO_SNAPSHOT_SCHEMA,
    LiberoStateClosure,
    LiberoStateError,
    configure_deterministic_renderer,
    restore_libero_state,
)
from c3g.types import ActionChunk


TERMINAL_REASONS = (
    "SUCCESS",
    "TIME_LIMIT",
    "ENV_TERMINATED_FAILURE",
    "ENV_TRUNCATED_FAILURE",
    "OTHER_TERMINAL_FAILURE",
)


def parse_libero_step_result(result: Sequence[Any]) -> dict[str, Any]:
    """Preserve the actual 4- or 5-tuple termination fields."""

    if len(result) == 4:
        observation, reward, returned_done, info = result
        if not isinstance(info, Mapping):
            raise ValueError("legacy LIBERO env.step info must be a mapping")
        time_limit_truncated = bool(
            info.get("TimeLimit.truncated", False)
            or info.get("time_limit_reached", False)
        )
        returned_truncated = bool(
            time_limit_truncated or info.get("truncated", False)
        )
        return {
            "api_arity": 4,
            "observation": observation,
            "reward": float(reward),
            "returned_done": bool(returned_done),
            "returned_terminated": bool(returned_done) and not returned_truncated,
            "returned_truncated": returned_truncated,
            "time_limit_truncated": time_limit_truncated,
            "info": dict(info),
        }
    if len(result) == 5:
        observation, reward, terminated, truncated, info = result
        if not isinstance(info, Mapping):
            raise ValueError("Gymnasium LIBERO env.step info must be a mapping")
        return {
            "api_arity": 5,
            "observation": observation,
            "reward": float(reward),
            "returned_done": bool(terminated or truncated),
            "returned_terminated": bool(terminated),
            "returned_truncated": bool(truncated),
            "time_limit_truncated": bool(
                info.get("TimeLimit.truncated", False)
                or info.get("time_limit_reached", False)
            ),
            "info": dict(info),
        }
    raise ValueError(f"unsupported LIBERO env.step return arity: {len(result)}")


def resolve_terminal_reason(
    *,
    task_success: bool,
    time_limit: bool,
    returned_terminated: bool,
    returned_truncated: bool,
    other_terminal: bool,
) -> Optional[str]:
    """Apply the frozen R1-T3 terminal-reason priority."""

    if task_success:
        return "SUCCESS"
    if time_limit:
        return "TIME_LIMIT"
    if returned_terminated:
        return "ENV_TERMINATED_FAILURE"
    if returned_truncated:
        return "ENV_TRUNCATED_FAILURE"
    if other_terminal:
        return "OTHER_TERMINAL_FAILURE"
    return None


def _hash_array_tree(value: Any) -> str:
    digest = hashlib.sha256()

    def visit(item: Any, path: str) -> None:
        if isinstance(item, Mapping):
            for key in sorted(item):
                visit(item[key], f"{path}/{key}")
            return
        array = np.ascontiguousarray(np.asarray(item))
        digest.update(path.encode("utf-8"))
        digest.update(array.dtype.str.encode("ascii"))
        digest.update(str(array.shape).encode("ascii"))
        digest.update(array.tobytes())

    visit(value, "observation")
    return digest.hexdigest()


def _package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "MISSING"


def _load_init_states(path: Path):
    """Load trusted benchmark init states across the frozen Torch versions."""

    import torch

    kwargs: dict[str, Any] = {"map_location": "cpu"}
    if "weights_only" in inspect.signature(torch.load).parameters:
        kwargs["weights_only"] = False
    return torch.load(path, **kwargs)  # nosec B614 - pinned official benchmark asset


@dataclass(frozen=True)
class LiberoSimulationSnapshot(SimulationSnapshot):
    closure: LiberoStateClosure
    observation_hash: str


@dataclass(frozen=True)
class LiberoAdapterConfig:
    suite: str
    task_id: int
    episode_index: int
    seed: int
    observation_size: int = 64
    settle_steps: int = 10
    renderer_offsamples: int = 0
    control_mode: str = "relative"

    def __post_init__(self) -> None:
        if not self.suite.strip():
            raise ValueError("LIBERO suite must not be empty")
        if min(self.task_id, self.episode_index, self.seed) < 0:
            raise ValueError("task, episode and seed identities must be non-negative")
        if self.observation_size <= 0 or self.settle_steps < 0:
            raise ValueError("invalid observation_size or settle_steps")
        if self.renderer_offsamples != 0:
            raise ValueError("real restore protocol requires offsamples=0")
        if self.control_mode != "relative":
            raise ValueError("C3G real smoke is frozen to relative OSC control")


class LiberoSimulationAdapter(SimulationAdapter):
    """Direct LIBERO adapter; never imports or loads a local policy."""

    def __init__(self, config: LiberoAdapterConfig) -> None:
        self.config = config
        self._env: Optional[Any] = None
        self._last_observation: Optional[dict[str, Any]] = None
        self._last_failure_signals: dict[str, bool] = {}
        self._task_instruction: Optional[str] = None
        self._episode_done = False
        self._last_terminal_reason: Optional[str] = None
        self._post_terminal_step_attempts = 0

    def _reset_episode_termination_state(self) -> None:
        self._episode_done = False
        self._last_terminal_reason = None
        self._post_terminal_step_attempts = 0

    def _runtime_termination_state(self) -> dict[str, Any]:
        inner = self.env.env
        return {
            "environment_step": int(inner.timestep),
            "environment_horizon": int(inner.horizon),
            "internal_done": bool(inner.done),
        }

    @property
    def capabilities(self) -> SimulationCapabilities:
        return SimulationCapabilities(True, True, True, True)

    @property
    def env(self) -> Any:
        if self._env is None:
            raise RuntimeError("LIBERO adapter must be reset before use")
        return self._env

    @property
    def environment_identity(self) -> dict[str, Any]:
        return {
            "suite": self.config.suite,
            "task_id": self.config.task_id,
            "episode_index": self.config.episode_index,
            "environment_seed": self.config.seed,
            "renderer_offsamples": self.config.renderer_offsamples,
            "mujoco_gl": os.environ.get("MUJOCO_GL", ""),
            "pyopengl_platform": os.environ.get("PYOPENGL_PLATFORM", ""),
            "libgl_always_software": os.environ.get("LIBGL_ALWAYS_SOFTWARE", ""),
            "libero_version": _package_version("libero"),
            "robosuite_version": _package_version("robosuite"),
            "mujoco_version": _package_version("mujoco"),
            "snapshot_schema": LIBERO_SNAPSHOT_SCHEMA,
        }

    @property
    def task_instruction(self) -> str:
        if not self._task_instruction:
            raise RuntimeError("LIBERO task instruction is unavailable before reset")
        return self._task_instruction

    def reset(self) -> dict[str, Any]:
        from libero.libero import benchmark, get_libero_path
        from libero.libero.envs import OffScreenRenderEnv

        if self._env is not None:
            self.close()
        suites = benchmark.get_benchmark_dict()
        if self.config.suite not in suites:
            raise ValueError(f"unknown LIBERO suite: {self.config.suite}")
        suite = suites[self.config.suite]()
        if self.config.task_id >= len(suite.tasks):
            raise ValueError("LIBERO task_id outside suite")
        task = suite.get_task(self.config.task_id)
        self._task_instruction = str(getattr(task, "language", "")).strip()
        if not self._task_instruction:
            raise RuntimeError("LIBERO task has no explicit language instruction")
        bddl_path = (
            Path(get_libero_path("bddl_files"))
            / task.problem_folder
            / task.bddl_file
        )
        init_path = (
            Path(get_libero_path("init_states"))
            / task.problem_folder
            / task.init_states_file
        )
        if not bddl_path.is_file() or not init_path.is_file():
            raise FileNotFoundError(f"LIBERO task assets missing: {bddl_path}, {init_path}")
        self._env = OffScreenRenderEnv(
            bddl_file_name=str(bddl_path),
            camera_names=["agentview", "robot0_eye_in_hand"],
            camera_heights=self.config.observation_size,
            camera_widths=self.config.observation_size,
            render_gpu_device_id=-1,
        )
        self.env.seed(self.config.seed)
        raw_observation = self.env.reset()
        init_states = _load_init_states(init_path)
        if self.config.episode_index >= len(init_states):
            raise ValueError("episode_index outside LIBERO init-state table")
        raw_observation = self.env.set_init_state(
            np.asarray(init_states[self.config.episode_index], dtype=np.float64)
        )
        for _ in range(self.config.settle_steps):
            raw_observation, _, _, _ = self.env.step(
                np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float32)
            )
        for robot in self.env.robots:
            robot.controller.use_delta = True
        configure_deterministic_renderer(
            self.env, offsamples=self.config.renderer_offsamples
        )
        self.env._update_observables(force=True)
        self._last_observation = self.env.env._get_observations()
        self._last_failure_signals = self.get_failure_signals()
        self._reset_episode_termination_state()
        return self._last_observation

    def current_observation(self) -> dict[str, Any]:
        self._last_observation = self.env.env._get_observations()
        return self._last_observation

    def observation_hash(self) -> str:
        return _hash_array_tree(self.current_observation())

    def state_closure_hash(self) -> str:
        return LiberoStateClosure.capture(
            self.env, environment_seed=self.config.seed
        ).state_hash

    def save_state(self) -> LiberoSimulationSnapshot:
        closure = LiberoStateClosure.capture(
            self.env, environment_seed=self.config.seed
        )
        state = np.asarray(closure.payload["sim/flattened_state"]).copy()
        state.setflags(write=False)
        return LiberoSimulationSnapshot(
            schema_version=LIBERO_SNAPSHOT_SCHEMA,
            state=state,
            state_hash=closure.state_hash,
            closure=closure,
            observation_hash=self.observation_hash(),
        )

    def restore_state(self, snapshot: SimulationSnapshot) -> None:
        if not isinstance(snapshot, LiberoSimulationSnapshot):
            raise TypeError("LIBERO restore requires LiberoSimulationSnapshot")
        if snapshot.schema_version != LIBERO_SNAPSHOT_SCHEMA:
            raise LiberoStateError("LIBERO snapshot schema mismatch")
        restore_libero_state(
            self.env,
            snapshot.closure.payload,
            expected_environment_seed=self.config.seed,
        )
        restored = LiberoStateClosure.capture(
            self.env, environment_seed=self.config.seed
        )
        if restored.state_hash != snapshot.state_hash:
            raise LiberoStateError(
                "restored state closure hash differs from captured snapshot"
            )
        self._last_observation = self.env.env._get_observations()
        self._last_failure_signals = self.get_failure_signals()
        runtime = self._runtime_termination_state()
        self._episode_done = bool(
            self.get_terminal_success() or runtime["internal_done"]
        )
        self._last_terminal_reason = (
            resolve_terminal_reason(
                task_success=self.get_terminal_success(),
                time_limit=runtime["environment_step"] >= runtime["environment_horizon"],
                returned_terminated=False,
                returned_truncated=False,
                other_terminal=runtime["internal_done"],
            )
            if self._episode_done
            else None
        )
        self._post_terminal_step_attempts = 0

    def step_action_chunk(
        self, action: ActionChunk, *, execution_prefix: int
    ) -> SimulationStepResult:
        if action.action_space != "eef_delta" or action.action_dim != 7:
            raise ValueError("LIBERO real adapter requires 7D eef_delta actions")
        prefix = int(execution_prefix)
        if not 0 < prefix <= action.horizon:
            raise ValueError("execution_prefix outside action horizon")
        steps = 0
        episode_done = False
        returned_done = False
        returned_terminated = False
        returned_truncated = False
        time_limit = False
        terminal_reason: Optional[str] = None
        info_keys: tuple[str, ...] = ()
        success = self.get_terminal_success()
        for row in np.asarray(action.values[:prefix], dtype=np.float32):
            runtime_before = self._runtime_termination_state()
            if self._episode_done or runtime_before["internal_done"]:
                self._post_terminal_step_attempts += 1
                raise RuntimeError("runner blocked post-terminal env.step")
            parsed = parse_libero_step_result(self.env.step(row))
            self._last_observation = parsed["observation"]
            steps += 1
            runtime_after = self._runtime_termination_state()
            info = parsed["info"]
            success = bool(
                self.env.check_success() or info.get("is_success", False)
            )
            returned_done = bool(parsed["returned_done"])
            returned_terminated = bool(parsed["returned_terminated"])
            returned_truncated = bool(parsed["returned_truncated"])
            time_limit = bool(
                parsed["time_limit_truncated"]
                or runtime_after["environment_step"]
                >= runtime_after["environment_horizon"]
            )
            other_terminal = bool(runtime_after["internal_done"])
            terminal_reason = resolve_terminal_reason(
                task_success=success,
                time_limit=time_limit,
                returned_terminated=returned_terminated,
                returned_truncated=returned_truncated,
                other_terminal=other_terminal,
            )
            episode_done = bool(
                success
                or returned_terminated
                or returned_truncated
                or runtime_after["internal_done"]
                or runtime_after["environment_step"]
                >= runtime_after["environment_horizon"]
            )
            info_keys = tuple(sorted(str(key) for key in info.keys()))
            if episode_done:
                self._episode_done = True
                self._last_terminal_reason = terminal_reason
                break
        self._last_failure_signals = dict(self.get_failure_signals())
        runtime_final = self._runtime_termination_state()
        final_state_hash = self.state_closure_hash()
        final_observation_hash = self.observation_hash()
        return SimulationStepResult(
            steps_executed=steps,
            progress=self.get_task_progress(),
            terminal_success=success,
            terminated=episode_done,
            failure_signals=self._last_failure_signals,
            final_state_hash=final_state_hash,
            truncated=returned_truncated or time_limit,
            terminal_reason=terminal_reason,
            environment_step=runtime_final["environment_step"],
            environment_horizon=runtime_final["environment_horizon"],
            returned_done=returned_done,
            returned_terminated=returned_terminated,
            returned_truncated=returned_truncated,
            time_limit_reached=time_limit,
            info_keys=info_keys,
            final_observation_hash=final_observation_hash,
            post_terminal_step_attempts=self._post_terminal_step_attempts,
        )

    def get_task_progress(self) -> float:
        return float(self.get_terminal_success())

    def get_terminal_success(self) -> bool:
        return bool(self.env.check_success())

    def get_failure_signals(self) -> Mapping[str, bool]:
        sim = self.env.sim
        contacts = int(sim.data.ncon)
        robot_contact = False
        for index in range(contacts):
            contact = sim.data.contact[index]
            names = (
                sim.model.geom_id2name(int(contact.geom1)) or "",
                sim.model.geom_id2name(int(contact.geom2)) or "",
            )
            if any("robot0" in name.lower() or "panda" in name.lower() for name in names):
                robot_contact = True
                break
        sim_state = np.asarray(self.env.get_sim_state())
        return {
            "contact_present": contacts > 0,
            "robot_collision_present": robot_contact,
            "nonfinite_state": not bool(np.isfinite(sim_state).all()),
        }

    def close(self) -> None:
        if self._env is not None:
            self._env.close()
            self._env = None
            self._last_observation = None
            self._task_instruction = None
