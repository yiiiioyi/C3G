import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from c3g.benchmarks.libero_pro_installation import (
    OFFICIAL_CODE_COMMIT,
    OFFICIAL_DATASET_REVISION,
    REQUIRED_SUITES,
)
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantConfig,
    build_libero_policy_state,
    load_official_position_task_map,
    validate_transplant_benchmark_identity,
)


def _write_task_map(root: Path, counts: int = 10) -> None:
    path = root / "libero/libero/benchmark/libero_suite_task_map.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    mapping = {suite: [f"{suite}_task_{index}" for index in range(counts)] for suite in REQUIRED_SUITES}
    path.write_text(f"libero_task_map = {mapping!r}\n", encoding="utf-8")


def _write_identity(path: Path, code: Path, data: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "status": "LIBERO_PRO_BENCHMARK_IDENTITY_LOCKED",
                "official_code_commit": OFFICIAL_CODE_COMMIT,
                "official_dataset_revision": OFFICIAL_DATASET_REVISION,
                "code_root": str(code),
                "data_root": str(data),
                "perturbation": "Position",
                "authorized_primary_suites": list(REQUIRED_SUITES),
                "selector_training_authorized": False,
                "critic_training_authorized": False,
                "identity_sha256": "locked-fixture",
            }
        ),
        encoding="utf-8",
    )


def test_official_task_map_is_literal_only_and_exactly_ten_per_suite(tmp_path):
    _write_task_map(tmp_path)
    task_map = load_official_position_task_map(tmp_path)
    assert set(task_map) == set(REQUIRED_SUITES)
    assert all(len(tasks) == 10 for tasks in task_map.values())

    _write_task_map(tmp_path, counts=9)
    with pytest.raises(ValueError, match="10 tasks"):
        load_official_position_task_map(tmp_path)


def test_task_map_reader_does_not_execute_source(tmp_path):
    path = tmp_path / "libero/libero/benchmark/libero_suite_task_map.py"
    path.parent.mkdir(parents=True)
    path.write_text("raise RuntimeError('must not execute')\nlibero_task_map = {}\n")
    with pytest.raises(ValueError, match="10 tasks"):
        load_official_position_task_map(tmp_path)


def test_transplant_identity_requires_locked_position_and_no_training(tmp_path):
    code, data = tmp_path / "code", tmp_path / "data"
    identity = tmp_path / "identity.json"
    _write_identity(identity, code, data)
    value = validate_transplant_benchmark_identity(
        code_root=code, data_root=data, identity_path=identity
    )
    assert value["identity_sha256"] == "locked-fixture"

    value["critic_training_authorized"] = True
    identity.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="identity mismatch"):
        validate_transplant_benchmark_identity(
            code_root=code, data_root=data, identity_path=identity
        )


def test_config_accepts_only_authorized_position_suites_and_registers_horizon():
    config = PositionTaskTransplantConfig("libero_spatial_swap", 0, 0, 0)
    assert config.max_episode_steps == 400
    assert config.base_config.control_mode == "relative"
    with pytest.raises(ValueError, match="authorized Position"):
        PositionTaskTransplantConfig("libero_spatial", 0, 0, 0)


def test_policy_state_contract_is_exactly_8d(monkeypatch):
    robosuite = types.ModuleType("robosuite")
    utils = types.ModuleType("robosuite.utils")
    transform = types.ModuleType("robosuite.utils.transform_utils")
    transform.quat2axisangle = lambda value: np.asarray([0.1, 0.2, 0.3])
    monkeypatch.setitem(sys.modules, "robosuite", robosuite)
    monkeypatch.setitem(sys.modules, "robosuite.utils", utils)
    monkeypatch.setitem(sys.modules, "robosuite.utils.transform_utils", transform)
    state = build_libero_policy_state(
        {
            "robot0_eef_pos": [1, 2, 3],
            "robot0_eef_quat": [0, 0, 0, 1],
            "robot0_gripper_qpos": [0.01, -0.01],
        }
    )
    assert state.shape == (8,)
    assert state.dtype == np.float32
    with pytest.raises(ValueError, match="requires"):
        build_libero_policy_state(
            {
                "robot0_eef_pos": [1, 2, 3],
                "robot0_eef_quat": [0, 0, 0, 1],
                "robot0_gripper_qpos": [0.01],
            }
        )


def test_registered_audit_statuses_are_exact():
    from scripts.audit_libero_pro_task_transplant import (
        FAIL,
        PASS,
        _normalize_base_domain_source,
    )

    assert PASS == "POSITION_TASK_TRANSPLANT_COMPATIBLE"
    assert FAIL == "TASK_TRANSPLANT_INCOMPATIBLE"
    official = (
        '        self.custom_asset_dir = os.path.abspath(os.path.join(DIR_PATH, "../assets"))'
    )
    canonical = (
        "from libero.libero import get_assets_path\n"
        "        # Load assets from HuggingFace Hub or local installation\n"
        "        self.custom_asset_dir = get_assets_path()"
    )
    assert _normalize_base_domain_source(official) == _normalize_base_domain_source(
        canonical
    )
