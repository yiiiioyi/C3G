"""Official LIBERO-PRO Position task definitions on the canonical LIBERO runtime.

This module deliberately does not import the isolated LIBERO-PRO Python package.
Task identity comes from its locked task map, BDDL files, and init-state tables;
simulation implementation comes only from the installed canonical LIBERO package.
"""

from __future__ import annotations

import ast
import inspect
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.benchmarks.libero_pro_installation import (
    OFFICIAL_CODE_COMMIT,
    OFFICIAL_DATASET_REVISION,
    REQUIRED_SUITES,
)
from c3g.sim.libero import (
    LiberoAdapterConfig,
    LiberoSimulationAdapter,
    _load_init_states,
)
from c3g.sim.libero_pro_state import LiberoProTaskIdentity
from c3g.sim.libero_state import configure_deterministic_renderer
from c3g.utils.hashing import sha256_file, sha256_json


TRANSPLANT_SCHEMA = "c3g_libero_pro_position_task_transplant_v1"
CANONICAL_RUNTIME_ROOT = Path("/home/yixiuhong/.conda/envs/pi0lerobot")
DEFAULT_CODE_ROOT = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO")
DEFAULT_DATA_ROOT = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA")
DEFAULT_IDENTITY_PATH = Path("LIBERO_PRO_BENCHMARK_IDENTITY.json")
DEFAULT_MAX_EPISODE_STEPS = 400


def _task_map_path(code_root: Path) -> Path:
    return code_root / "libero/libero/benchmark/libero_suite_task_map.py"


def load_official_position_task_map(code_root: Path) -> dict[str, tuple[str, ...]]:
    """Read the official literal task map without importing its Python package."""

    path = _task_map_path(Path(code_root))
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    task_map: Any = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "libero_task_map"
            for target in node.targets
        ):
            task_map = ast.literal_eval(node.value)
            break
    if not isinstance(task_map, dict):
        raise ValueError("official libero_task_map literal is unavailable")
    result: dict[str, tuple[str, ...]] = {}
    for suite in REQUIRED_SUITES:
        tasks = task_map.get(suite)
        if not isinstance(tasks, list) or len(tasks) != 10:
            raise ValueError(f"official Position suite must contain 10 tasks: {suite}")
        if len(set(tasks)) != len(tasks) or not all(
            isinstance(task, str) and task.strip() for task in tasks
        ):
            raise ValueError(f"official Position task names are invalid: {suite}")
        result[suite] = tuple(tasks)
    return result


def validate_transplant_benchmark_identity(
    *, code_root: Path, data_root: Path, identity_path: Path
) -> dict[str, Any]:
    value = json.loads(Path(identity_path).read_text(encoding="utf-8"))
    checks = {
        "locked": value.get("status") == "LIBERO_PRO_BENCHMARK_IDENTITY_LOCKED",
        "code_commit": value.get("official_code_commit") == OFFICIAL_CODE_COMMIT,
        "dataset_revision": value.get("official_dataset_revision")
        == OFFICIAL_DATASET_REVISION,
        "code_root": Path(value.get("code_root", "")).resolve()
        == Path(code_root).resolve(),
        "data_root": Path(value.get("data_root", "")).resolve()
        == Path(data_root).resolve(),
        "position": value.get("perturbation") == "Position",
        "suites": set(value.get("authorized_primary_suites", []))
        == set(REQUIRED_SUITES),
        "no_training": not value.get("selector_training_authorized", True)
        and not value.get("critic_training_authorized", True),
    }
    if not all(checks.values()):
        raise ValueError(f"LIBERO-PRO transplant identity mismatch: {checks}")
    return value


def _flatten_instance_names(spec: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(sorted(name for names in spec.values() for name in names))


@dataclass(frozen=True)
class PositionTaskDefinition:
    suite: str
    task_id: int
    task_name: str
    bddl_path: Path
    init_state_path: Path
    problem_name: str
    task_language: str
    bddl_language: str
    object_names: tuple[str, ...]
    fixture_names: tuple[str, ...]
    goal_state: tuple[tuple[str, ...], ...]
    bddl_sha256: str
    init_state_sha256: str
    task_map_sha256: str

    @property
    def identity(self) -> dict[str, Any]:
        value = {
            "schema_version": TRANSPLANT_SCHEMA,
            "benchmark": "LIBERO-PRO",
            "perturbation": "Position",
            "official_code_commit": OFFICIAL_CODE_COMMIT,
            "official_dataset_revision": OFFICIAL_DATASET_REVISION,
            "suite": self.suite,
            "task_id": self.task_id,
            "task_name": self.task_name,
            "problem_name": self.problem_name,
            "task_language": self.task_language,
            "bddl_language": self.bddl_language,
            "object_names": list(self.object_names),
            "fixture_names": list(self.fixture_names),
            "goal_state": [list(item) for item in self.goal_state],
            "bddl_sha256": self.bddl_sha256,
            "init_state_sha256": self.init_state_sha256,
            "task_map_sha256": self.task_map_sha256,
        }
        return {**value, "identity_sha256": sha256_json(value)}


def load_position_task_definition(
    *, code_root: Path, data_root: Path, suite: str, task_id: int
) -> PositionTaskDefinition:
    if suite not in REQUIRED_SUITES:
        raise ValueError(f"suite is not an authorized Position suite: {suite}")
    task_map = load_official_position_task_map(Path(code_root))
    tasks = task_map[suite]
    if not 0 <= int(task_id) < len(tasks):
        raise ValueError("Position task_id outside suite")
    task_name = tasks[int(task_id)]
    bddl_path = Path(data_root) / "bddl_files" / suite / f"{task_name}.bddl"
    init_path = Path(data_root) / "init_files" / suite / f"{task_name}.pruned_init"
    if not bddl_path.is_file() or not init_path.is_file():
        raise FileNotFoundError(f"official Position task assets missing: {bddl_path}, {init_path}")

    # This parser is imported from the active runtime. The audit independently
    # proves that it resides beneath the canonical environment before calling us.
    from libero.libero.envs.bddl_utils import robosuite_parse_problem

    parsed = robosuite_parse_problem(str(bddl_path))
    language_tokens = parsed.get("language_instruction", [])
    bddl_language = " ".join(str(token) for token in language_tokens).strip()
    if not bddl_language:
        raise ValueError("official Position BDDL has no language instruction")
    task_language = " ".join(f"{task_name}.bddl".split("_"))
    task_language = task_language[: task_language.find(".bddl")]
    goals = tuple(tuple(str(value) for value in item) for item in parsed["goal_state"])
    if not goals:
        raise ValueError("official Position BDDL has no success goal")
    return PositionTaskDefinition(
        suite=suite,
        task_id=int(task_id),
        task_name=task_name,
        bddl_path=bddl_path.resolve(),
        init_state_path=init_path.resolve(),
        problem_name=str(parsed["problem_name"]),
        task_language=task_language,
        bddl_language=bddl_language,
        object_names=_flatten_instance_names(parsed["objects"]),
        fixture_names=_flatten_instance_names(parsed["fixtures"]),
        goal_state=goals,
        bddl_sha256=sha256_file(bddl_path),
        init_state_sha256=sha256_file(init_path),
        task_map_sha256=sha256_file(_task_map_path(Path(code_root))),
    )


def build_libero_policy_state(observation: Mapping[str, Any]) -> np.ndarray:
    """Build the frozen LIBERO policy's 8D EEF state (3 + 3 + 2)."""

    from robosuite.utils.transform_utils import quat2axisangle

    position = np.asarray(observation["robot0_eef_pos"], dtype=np.float32).reshape(-1)
    quaternion = np.asarray(observation["robot0_eef_quat"], dtype=np.float32).reshape(-1)
    gripper = np.asarray(observation["robot0_gripper_qpos"], dtype=np.float32).reshape(-1)
    if position.shape != (3,) or quaternion.shape != (4,) or gripper.shape != (2,):
        raise ValueError(
            "LIBERO policy state requires eef_pos[3], eef_quat[4], gripper_qpos[2]"
        )
    state = np.concatenate((position, quat2axisangle(quaternion), gripper)).astype(
        np.float32, copy=False
    )
    if state.shape != (8,) or not np.isfinite(state).all():
        raise ValueError("LIBERO policy state is not finite 8D")
    return state


@dataclass(frozen=True)
class PositionTaskTransplantConfig:
    suite: str
    task_id: int
    episode_index: int
    seed: int
    code_root: Path = DEFAULT_CODE_ROOT
    data_root: Path = DEFAULT_DATA_ROOT
    identity_path: Path = DEFAULT_IDENTITY_PATH
    canonical_runtime_root: Path = CANONICAL_RUNTIME_ROOT
    observation_size: int = 64
    settle_steps: int = 10
    renderer_offsamples: int = 0
    control_mode: str = "relative"
    max_episode_steps: int = DEFAULT_MAX_EPISODE_STEPS

    def __post_init__(self) -> None:
        if self.suite not in REQUIRED_SUITES:
            raise ValueError(f"suite is not an authorized Position suite: {self.suite}")
        if min(self.task_id, self.episode_index, self.seed) < 0:
            raise ValueError("task, episode and seed identities must be non-negative")
        if self.renderer_offsamples != 0 or self.control_mode != "relative":
            raise ValueError("transplant requires relative OSC and offsamples=0")
        if self.max_episode_steps <= 0:
            raise ValueError("max_episode_steps must be positive")

    @property
    def base_config(self) -> LiberoAdapterConfig:
        return LiberoAdapterConfig(
            suite=self.suite,
            task_id=self.task_id,
            episode_index=self.episode_index,
            seed=self.seed,
            observation_size=self.observation_size,
            settle_steps=self.settle_steps,
            renderer_offsamples=self.renderer_offsamples,
            control_mode=self.control_mode,
        )


class PositionTaskTransplantAdapter(LiberoSimulationAdapter):
    """Canonical simulator fed by locked official Position task definitions."""

    def __init__(self, config: PositionTaskTransplantConfig) -> None:
        self.transplant_config = config
        self.benchmark_identity = validate_transplant_benchmark_identity(
            code_root=config.code_root,
            data_root=config.data_root,
            identity_path=config.identity_path,
        )
        self.task_definition: PositionTaskDefinition | None = None
        super().__init__(config.base_config)

    @property
    def task_identity(self) -> LiberoProTaskIdentity:
        return LiberoProTaskIdentity(
            self.config.suite,
            self.config.task_id,
            self.config.episode_index,
            self.config.seed,
        )

    @property
    def environment_identity(self) -> dict[str, Any]:
        value = super().environment_identity
        value.update(
            {
                "benchmark": "LIBERO-PRO",
                "perturbation": "Position",
                "official_code_commit": OFFICIAL_CODE_COMMIT,
                "official_dataset_revision": OFFICIAL_DATASET_REVISION,
                "benchmark_identity_sha256": self.benchmark_identity["identity_sha256"],
                "task_identity": self.task_identity.to_dict(),
                "task_identity_sha256": self.task_identity.identity_sha256,
                "task_definition_identity": (
                    self.task_definition.identity if self.task_definition else None
                ),
                "runtime_role": "canonical_simulator_with_official_task_definition",
                "action_space": "eef_delta",
                "action_dim": 7,
                "max_episode_steps": self.transplant_config.max_episode_steps,
            }
        )
        return value

    def _assert_canonical_runtime(self, env_class: type[Any]) -> None:
        source = Path(inspect.getfile(env_class)).resolve()
        expected = self.transplant_config.canonical_runtime_root.resolve()
        if expected not in source.parents:
            raise RuntimeError(f"environment implementation is not canonical: {source}")

    def reset(self) -> dict[str, Any]:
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
        # Official benchmark Task.language is derived from the task-map filename.
        # BDDL language is retained separately as environment-definition evidence.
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
        table = _load_init_states(definition.init_state_path)
        if self.config.episode_index >= len(table):
            raise ValueError("episode_index outside official Position init-state table")
        selected = np.asarray(table[self.config.episode_index], dtype=np.float64)
        current = np.asarray(self.env.get_sim_state(), dtype=np.float64)
        if selected.shape != current.shape or not np.isfinite(selected).all():
            raise ValueError(
                f"Position init-state dimensionality mismatch: {selected.shape} != {current.shape}"
            )
        raw_observation = self.env.set_init_state(selected)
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
        build_libero_policy_state(self._last_observation)
        self._last_failure_signals = self.get_failure_signals()
        self._reset_episode_termination_state()
        return self._last_observation
