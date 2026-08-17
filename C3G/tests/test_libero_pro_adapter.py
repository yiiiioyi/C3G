import json
from pathlib import Path

import numpy as np
import pytest

from c3g.benchmarks.libero_pro_installation import OFFICIAL_CODE_COMMIT
from c3g.sim.libero_pro import (
    LiberoProAdapterConfig,
    LiberoProSimulationAdapter,
    install_cpu_robosuite_private_macros,
    validate_benchmark_identity,
)
from c3g.sim.libero_pro_state import LiberoProTaskIdentity, validate_repeat_task_identities
from c3g.types import ActionChunk


def _config(tmp_path: Path, suite="libero_spatial_swap"):
    code = tmp_path / "code"
    data = tmp_path / "data"
    runtime = tmp_path / "runtime/config.yaml"
    for path in (code / "libero/libero/__init__.py", runtime):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("placeholder\n")
    identity = {
        "status": "LIBERO_PRO_BENCHMARK_IDENTITY_LOCKED",
        "official_code_commit": OFFICIAL_CODE_COMMIT,
        "official_dataset_revision": "3a33dc4cfbea7ff5eac6764e9c557500972b6259",
        "code_root": str(code),
        "data_root": str(data),
        "runtime_config_path": str(runtime),
        "runtime_config_sha256": __import__("hashlib").sha256(runtime.read_bytes()).hexdigest(),
        "authorized_primary_suites": ["libero_spatial_swap", "libero_goal_swap"],
        "selector_training_authorized": False,
        "critic_training_authorized": False,
        "identity_sha256": "fixture-identity",
    }
    identity_path = tmp_path / "identity.json"
    identity_path.write_text(json.dumps(identity))
    return LiberoProAdapterConfig(
        code_root=code,
        data_root=data,
        runtime_config_path=runtime,
        benchmark_identity_path=identity_path,
        suite=suite,
        task_id=0,
        episode_index=0,
        seed=7,
    )


def test_adapter_config_accepts_only_frozen_position_suites(tmp_path):
    config = _config(tmp_path)
    assert config.base_config.suite == "libero_spatial_swap"
    with pytest.raises(ValueError, match="authorized Position"):
        _config(tmp_path, suite="libero_spatial")


def test_benchmark_identity_must_match_paths_hash_and_no_training(tmp_path):
    config = _config(tmp_path)
    assert validate_benchmark_identity(config)["identity_sha256"] == "fixture-identity"
    value = json.loads(config.benchmark_identity_path.read_text())
    value["selector_training_authorized"] = True
    config.benchmark_identity_path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="identity mismatch"):
        validate_benchmark_identity(config)


def test_task_identity_and_repeat_mapping_are_exact():
    identity = LiberoProTaskIdentity("libero_goal_swap", 1, 2, 3)
    row = {"task_identity": identity.to_dict(), "task_identity_sha256": identity.identity_sha256}
    assert validate_repeat_task_identities([row, row], identity)
    changed = dict(row)
    changed["task_identity_sha256"] = "wrong"
    assert not validate_repeat_task_identities([row, changed], identity)


def test_adapter_rejects_raw_or_out_of_range_action_before_environment_step(tmp_path):
    adapter = LiberoProSimulationAdapter(_config(tmp_path))
    bad = ActionChunk(np.full((2, 7), 1.01), 2, 7, "eef_delta", "test")
    with pytest.raises(ValueError, match="exceeds configured range"):
        adapter.step_action_chunk(bad, execution_prefix=1)


def test_cpu_private_macros_disable_file_and_gpu(monkeypatch):
    import sys

    monkeypatch.delitem(sys.modules, "robosuite", raising=False)
    monkeypatch.delitem(sys.modules, "robosuite.macros_private", raising=False)
    install_cpu_robosuite_private_macros()
    private = sys.modules["robosuite.macros_private"]
    assert private.FILE_LOGGING_LEVEL is None
    assert private.MUJOCO_GPU_RENDERING is False
    monkeypatch.delitem(sys.modules, "robosuite.macros_private", raising=False)


def test_restore_gate_registered_statuses_are_exact():
    from scripts.run_libero_pro_restore_worker import ALLOWED

    assert ALLOWED == {
        "LIBERO_PRO_REAL_RESTORE_PASS",
        "LIBERO_PRO_REAL_RESTORE_FAIL",
        "BENCHMARK_INCOMPATIBLE_CONFIRMED",
    }
