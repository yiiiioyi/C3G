import json
import random
from pathlib import Path

import numpy as np
import pytest

from c3g.config import RuntimeConfig, load_runtime_config
from c3g.runtime import git_commit_or_unavailable, prepare_run
from c3g.utils.seed import seed_everything


def _mock_candidates(seed: int) -> tuple[list[float], np.ndarray]:
    seed_everything(seed, threads=1, seed_torch=False)
    python_values = [random.random() for _ in range(8)]
    numpy_values = np.random.normal(size=(4, 5, 2))
    return python_values, numpy_values


def _write_config(path: Path, output_root: Path, **updates) -> None:
    payload = {
        "experiment_name": "unit_test",
        "seed": 7,
        "device": "cpu",
        "threads": 1,
        "output_root": str(output_root),
        "experiment_id": None,
    }
    payload.update(updates)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_same_seed_produces_identical_mock_candidates():
    python_a, numpy_a = _mock_candidates(123)
    python_b, numpy_b = _mock_candidates(123)
    python_c, numpy_c = _mock_candidates(124)
    assert python_a == python_b
    assert np.array_equal(numpy_a, numpy_b)
    assert python_a != python_c
    assert not np.array_equal(numpy_a, numpy_c)


def test_runtime_config_rejects_non_cpu_device():
    with pytest.raises(ValueError, match="device='cpu'"):
        RuntimeConfig(
            experiment_name="bad",
            seed=0,
            device="cuda",
            threads=1,
            output_root=Path("outputs"),
        )


def test_experiment_id_is_deterministic(tmp_path):
    config_path = tmp_path / "config.json"
    _write_config(config_path, tmp_path / "outputs")
    first = load_runtime_config(config_path).resolved_experiment_id()
    second = load_runtime_config(config_path).resolved_experiment_id()
    assert first == second
    assert first.startswith("unit_test-s7-")


def test_prepare_run_copies_config_and_records_git_commit(tmp_path, monkeypatch):
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    monkeypatch.setenv("C3G_DEVICE", "cpu")
    config_path = tmp_path / "config.json"
    output_root = tmp_path / "outputs"
    _write_config(config_path, output_root)

    project_root = Path(__file__).resolve().parents[1]
    prepared = prepare_run(config_path, project_root=project_root)
    manifest = json.loads(prepared.manifest_path.read_text(encoding="utf-8"))
    snapshot = json.loads(prepared.config_snapshot_path.read_text(encoding="utf-8"))

    assert snapshot == load_runtime_config(config_path).to_dict()
    assert manifest["experiment_id"] == prepared.experiment_id
    assert manifest["git_commit"] == git_commit_or_unavailable(project_root)
    assert len(manifest["config_sha256"]) == 64
    assert manifest["cpu_only"] is True


def test_prepare_run_refuses_mismatched_existing_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    monkeypatch.setenv("C3G_DEVICE", "cpu")
    config_path = tmp_path / "config.json"
    output_dir = tmp_path / "fixed-run"
    _write_config(config_path, tmp_path / "outputs")
    prepare_run(config_path, output_dir=output_dir, project_root=tmp_path)
    (output_dir / "config.snapshot.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="refusing to overwrite"):
        prepare_run(config_path, output_dir=output_dir, project_root=tmp_path)
