import json
from pathlib import Path

import pytest

from c3g.benchmarks.libero_pro_runtime import build_runtime_lock, write_runtime_lock


SOURCE_ROOT = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO")


def test_official_runtime_lock_exact() -> None:
    lock = build_runtime_lock(SOURCE_ROOT)
    assert lock["status"] == "OFFICIAL_RUNTIME_LOCK_PASS"
    assert lock["official_recipe"]["python"] == "3.8.13"
    critical = lock["critical_simulation_lock"]
    assert critical["gym"]["constraint"] == "==0.25.2"
    assert critical["robosuite"]["constraint"] == "==1.4.0"
    assert critical["bddl"]["constraint"] == "==1.0.1"
    assert critical["mujoco"]["constraint"] is None
    assert lock["worker_install_plan"]["install_gpu_torch"] is False
    assert lock["worker_install_plan"]["editable_install_official_source"] is False


def test_runtime_lock_round_trip(tmp_path: Path) -> None:
    lock = build_runtime_lock(SOURCE_ROOT)
    json_path = tmp_path / "lock.json"
    markdown_path = tmp_path / "lock.md"
    write_runtime_lock(lock, json_path, markdown_path)
    assert json.loads(json_path.read_text()) == lock
    assert "OFFICIAL_RUNTIME_LOCK_PASS" in markdown_path.read_text()


def test_runtime_lock_rejects_requirement_drift(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").write_text("conda create -n libero_pro python=3.8.13\n")
    (source / "requirements.txt").write_text("gym>=0.25.2\n")
    (source / "setup.py").write_text("")
    with pytest.raises(ValueError, match="not an exact pin"):
        build_runtime_lock(source)
