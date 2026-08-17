import hashlib
from pathlib import Path

import pytest

from c3g.benchmarks import libero_pro_installation as installation


def _write(path: Path, value: bytes) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value)
    return {
        "path": str(path),
        "size_bytes": len(value),
        "sha256": hashlib.sha256(value).hexdigest(),
        "hf_git_oid": "synthetic-test-only",
    }


def _fixture(tmp_path: Path):
    rows = []
    for kind, suffix in (("bddl_files", ".bddl"), ("init_files", ".pruned_init")):
        for suite in installation.REQUIRED_SUITES:
            for index in range(10):
                path = tmp_path / kind / suite / f"task_{index}{suffix}"
                row = _write(path, f"{kind}:{suite}:{index}".encode())
                row["path"] = str(path.relative_to(tmp_path))
                rows.append(row)
    for name in ("README.md", ".gitattributes"):
        row = _write(tmp_path / name, name.encode())
        row["path"] = name
        rows.append(row)
    return {
        "dataset_id": installation.OFFICIAL_DATASET_ID,
        "revision": installation.OFFICIAL_DATASET_REVISION,
        "files": rows,
    }


def test_selected_position_assets_require_two_suites_and_exact_hashes(tmp_path):
    manifest = _fixture(tmp_path)
    summary = installation.validate_selected_asset_manifest(tmp_path, manifest)
    assert summary["selected_file_count"] == 42
    assert summary["required_bddl_count"] == 20
    assert summary["required_init_count"] == 20


def test_selected_position_assets_reject_hash_or_revision_drift(tmp_path):
    manifest = _fixture(tmp_path)
    manifest["files"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="SHA256 mismatch"):
        installation.validate_selected_asset_manifest(tmp_path, manifest)
    manifest = _fixture(tmp_path)
    manifest["revision"] = "wrong"
    with pytest.raises(ValueError, match="dataset revision"):
        installation.validate_selected_asset_manifest(tmp_path, manifest)


def test_runtime_config_refuses_overwrite(tmp_path):
    code = tmp_path / "code"
    data = tmp_path / "data"
    root = tmp_path / "runtime"
    path = installation.write_runtime_config(root, code, data)
    original = path.read_text()
    assert installation.write_runtime_config(root, code, data) == path
    path.write_text("different: true\n")
    with pytest.raises(RuntimeError, match="refusing to overwrite"):
        installation.write_runtime_config(root, code, data)
    assert path.read_text() != original


def test_benchmark_identity_never_authorizes_training_or_simulation():
    audit = {
        "code": {"commit": "c", "tree": "t", "root": "/code"},
        "data": {"root": "/data"},
        "isolation": {"runtime_config_path": "/runtime/config.yaml", "runtime_config_sha256": "h"},
    }
    value = installation.build_benchmark_identity(audit)
    assert value["simulation_run"] is False
    assert value["selector_training_authorized"] is False
    assert value["critic_training_authorized"] is False
