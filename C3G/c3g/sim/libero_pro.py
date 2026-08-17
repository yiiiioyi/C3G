"""Isolated official-source LIBERO-PRO adapter for the F1 restore gate."""

from __future__ import annotations

import importlib.machinery
import json
import os
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from c3g.action.adapter import EEFDeltaAdapter
from c3g.benchmarks.libero_pro_installation import (
    OFFICIAL_CODE_COMMIT,
    OFFICIAL_DATASET_REVISION,
    REQUIRED_SUITES,
)
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.sim.libero_pro_state import LiberoProTaskIdentity
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file


POSITION_ACTION_TRANSFORM_ID = "libero_osc_pose_clip_panda_gripper_sign_v2"


def install_cpu_robosuite_private_macros() -> None:
    """Provide the official user-private macro overrides without editing robosuite.

    robosuite 1.4.0 defaults to a shared ``/tmp/robosuite.log``. On a multi-user
    host that file may be owned by another user. Its documented private-macro
    mechanism is represented in-memory so the isolated worker stays read-only.
    """

    if "robosuite" in sys.modules:
        raise RuntimeError("CPU robosuite macros must be installed before robosuite import")
    private = types.ModuleType("robosuite.macros_private")
    private.FILE_LOGGING_LEVEL = None
    private.CONSOLE_LOGGING_LEVEL = "WARN"
    private.MUJOCO_GPU_RENDERING = False
    private.ENABLE_NUMBA = False
    private.CACHE_NUMBA = False
    sys.modules["robosuite.macros_private"] = private


def install_official_libero_namespace(code_root: Path, runtime_config_path: Path) -> None:
    """Pin hard-coded ``libero.libero`` imports to the isolated official checkout."""

    code_root = code_root.resolve()
    runtime_config_path = runtime_config_path.resolve()
    if not (code_root / "libero/libero/__init__.py").is_file():
        raise FileNotFoundError("official LIBERO-PRO package source is missing")
    if not runtime_config_path.is_file():
        raise FileNotFoundError(runtime_config_path)
    if any(name == "libero" or name.startswith("libero.") for name in sys.modules):
        raise RuntimeError("refusing to mix installed LIBERO with isolated LIBERO-PRO")
    os.environ["LIBERO_CONFIG_PATH"] = str(runtime_config_path.parent)
    namespace = types.ModuleType("libero")
    namespace.__package__ = "libero"
    namespace.__path__ = [str(code_root / "libero")]
    namespace.__spec__ = importlib.machinery.ModuleSpec("libero", loader=None, is_package=True)
    namespace.__spec__.submodule_search_locations = namespace.__path__
    sys.modules["libero"] = namespace


@dataclass(frozen=True)
class LiberoProAdapterConfig:
    code_root: Path
    data_root: Path
    runtime_config_path: Path
    benchmark_identity_path: Path
    suite: str
    task_id: int
    episode_index: int
    seed: int
    observation_size: int = 64
    settle_steps: int = 10
    renderer_offsamples: int = 0
    control_mode: str = "relative"

    def __post_init__(self) -> None:
        if self.suite not in REQUIRED_SUITES:
            raise ValueError(f"suite is not an authorized Position suite: {self.suite}")
        if min(self.task_id, self.episode_index, self.seed) < 0:
            raise ValueError("task, episode and seed identities must be non-negative")
        if self.renderer_offsamples != 0 or self.control_mode != "relative":
            raise ValueError("LIBERO-PRO restore requires relative OSC and offsamples=0")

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


def validate_benchmark_identity(config: LiberoProAdapterConfig) -> dict[str, Any]:
    value = json.loads(config.benchmark_identity_path.read_text(encoding="utf-8"))
    checks = {
        "status": value.get("status") == "LIBERO_PRO_BENCHMARK_IDENTITY_LOCKED",
        "code_commit": value.get("official_code_commit") == OFFICIAL_CODE_COMMIT,
        "dataset_revision": value.get("official_dataset_revision") == OFFICIAL_DATASET_REVISION,
        "code_root": Path(value.get("code_root", "")).resolve() == config.code_root.resolve(),
        "data_root": Path(value.get("data_root", "")).resolve() == config.data_root.resolve(),
        "runtime_config": Path(value.get("runtime_config_path", "")).resolve()
        == config.runtime_config_path.resolve(),
        "runtime_config_sha256": value.get("runtime_config_sha256")
        == sha256_file(config.runtime_config_path),
        "suite": config.suite in value.get("authorized_primary_suites", []),
        "no_training": not value.get("selector_training_authorized", True)
        and not value.get("critic_training_authorized", True),
    }
    if not all(checks.values()):
        raise ValueError(f"LIBERO-PRO benchmark identity mismatch: {checks}")
    return value


class LiberoProSimulationAdapter(LiberoSimulationAdapter):
    """LIBERO-PRO wrapper that consumes only final environment-action chunks."""

    def __init__(self, config: LiberoProAdapterConfig) -> None:
        self.pro_config = config
        self.benchmark_identity = validate_benchmark_identity(config)
        self._action_adapter = EEFDeltaAdapter(translation_scale_m=0.01, rotation_scale_rad=0.05)
        super().__init__(config.base_config)

    @property
    def task_identity(self) -> LiberoProTaskIdentity:
        return LiberoProTaskIdentity(
            suite=self.pro_config.suite,
            task_id=self.pro_config.task_id,
            episode_index=self.pro_config.episode_index,
            environment_seed=self.pro_config.seed,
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
                "adapter_input_action_stage": "environment_action_chunk",
                "environment_action_transform_id": POSITION_ACTION_TRANSFORM_ID,
            }
        )
        return value

    def reset(self) -> dict[str, Any]:
        value = super().reset()
        bddl_root = Path(self.benchmark_identity["data_root"]) / "bddl_files"
        init_root = Path(self.benchmark_identity["data_root"]) / "init_files"
        if not (bddl_root / self.pro_config.suite).is_dir():
            raise FileNotFoundError(f"suite BDDL root missing: {self.pro_config.suite}")
        if not (init_root / self.pro_config.suite).is_dir():
            raise FileNotFoundError(f"suite init root missing: {self.pro_config.suite}")
        return value

    def step_action_chunk(self, action: ActionChunk, *, execution_prefix: int):
        self._action_adapter.validate(action)
        values = np.asarray(action.values[:execution_prefix])
        if not np.isfinite(values).all() or np.any(np.abs(values) > 1.0):
            raise ValueError("LIBERO-PRO environment action is non-finite or outside [-1,1]")
        return super().step_action_chunk(action, execution_prefix=execution_prefix)
