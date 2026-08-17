import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

from c3g.experiments import c3g_p1_t5_r5_runtime as runtime


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R5 = P1 / "p1_t5_r5_runtime_recovery_v1"


def load(path):
    return json.loads(path.read_text())


def test_wrong_conda_prefix_rejected(monkeypatch):
    monkeypatch.setenv("CONDA_PREFIX", "/opt/miniconda3")
    with pytest.raises(runtime.RuntimeContractError, match="WRONG_CONDA"):
        runtime.runtime_identity(import_modules=False)


def test_stripped_environment_rejected(monkeypatch):
    monkeypatch.delenv("CONDA_PREFIX", raising=False)
    with pytest.raises(runtime.RuntimeContractError, match="WRONG_CONDA_PREFIX_ENV"):
        runtime.runtime_identity(import_modules=False)


def test_missing_libero_rejected(monkeypatch):
    monkeypatch.setenv("CONDA_PREFIX", str(runtime.CANONICAL_PREFIX))
    original = importlib.util.find_spec
    monkeypatch.setattr(
        runtime.importlib.util,
        "find_spec",
        lambda name: None if name == "libero" else original(name),
    )
    with pytest.raises(runtime.RuntimeContractError, match="MISSING_PACKAGE:libero"):
        runtime.runtime_identity(import_modules=False)


def test_module_path_and_hash_tamper_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv("CONDA_PREFIX", str(runtime.CANONICAL_PREFIX))
    fake = tmp_path / "__init__.py"
    fake.write_text("tamper=True\n")
    original = importlib.util.find_spec
    original_version = runtime.importlib.metadata.version

    class FakeSpec:
        origin = str(fake)

    monkeypatch.setattr(
        runtime.importlib.util,
        "find_spec",
        lambda name: FakeSpec() if name == "libero" else original(name),
    )
    monkeypatch.setattr(
        runtime.importlib.metadata,
        "version",
        lambda name: runtime.EXPECTED_PACKAGES["libero"]["version"]
        if name == "libero"
        else original_version(name),
    )
    with pytest.raises(runtime.RuntimeContractError, match="PACKAGE_MODULE_HASH_DRIFT"):
        runtime.runtime_identity(import_modules=False)


def test_missing_frozen_source_path_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv("CONDA_PREFIX", str(runtime.CANONICAL_PREFIX))
    outside = tmp_path / "__init__.py"
    outside.write_text("isolated_source=True\n")
    original = importlib.util.find_spec
    original_version = runtime.importlib.metadata.version
    original_sha256_file = runtime.sha256_file

    class OutsideSpec:
        origin = str(outside)

    monkeypatch.setattr(
        runtime.importlib.util,
        "find_spec",
        lambda name: OutsideSpec() if name == "libero" else original(name),
    )
    monkeypatch.setattr(
        runtime.importlib.metadata,
        "version",
        lambda name: runtime.EXPECTED_PACKAGES["libero"]["version"]
        if name == "libero"
        else original_version(name),
    )
    monkeypatch.setattr(
        runtime,
        "sha256_file",
        lambda path: runtime.EXPECTED_PACKAGES["libero"]["module_sha256"]
        if Path(path) == outside
        else original_sha256_file(path),
    )
    with pytest.raises(runtime.RuntimeContractError, match="PACKAGE_SOURCE_PATH_DRIFT"):
        runtime.runtime_identity(import_modules=False)


def test_package_version_drift_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv("CONDA_PREFIX", str(runtime.CANONICAL_PREFIX))
    fake = tmp_path / "__init__.py"
    fake.write_text("isolated_source=True\n")
    original_spec = importlib.util.find_spec
    original = runtime.importlib.metadata.version

    class FakeSpec:
        origin = str(fake)

    monkeypatch.setattr(
        runtime.importlib.util,
        "find_spec",
        lambda name: FakeSpec() if name == "libero" else original_spec(name),
    )
    monkeypatch.setattr(
        runtime.importlib.metadata,
        "version",
        lambda name: "999" if name == "libero" else original(name),
    )
    with pytest.raises(runtime.RuntimeContractError, match="PACKAGE_VERSION_DRIFT"):
        runtime.runtime_identity(import_modules=False)


def test_actual_xvfb_import_and_simulator_acceptance_reports_pass():
    assert load(R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json")["status"] == (
        "P1_T5_R5_FORMAL_CHILD_IMPORT_PASS"
    )
    assert load(R5 / "P1_T5_R5_ONE_RESET_SMOKE_REPORT.json")["status"] == (
        "P1_T5_R5_ONE_RESET_SMOKE_PASS"
    )
    reconstruction = load(R5 / "P1_T5_R5_18_PARENT_RECONSTRUCTION_REPORT.json")
    assert reconstruction["status"] == "P1_T5_R5_18_PARENT_RECONSTRUCTION_PASS"
    assert reconstruction["parents_passed"] == 18


def test_r6_formal_execution_rejected_without_authorization(monkeypatch, tmp_path):
    from scripts import run_c3g_p1_t5_r6_full_432_guarded as guarded

    monkeypatch.setenv("CONDA_PREFIX", str(runtime.CANONICAL_PREFIX))
    historical = tmp_path / "historical_authorization.json"
    historical.write_text(
        json.dumps({"status": "P1_T5_R6_FULL_432_EXECUTION_NOT_AUTHORIZED"})
        + "\n"
    )
    monkeypatch.setattr(guarded, "AUTHORIZATION", historical)
    with pytest.raises(SystemExit, match="P1_T5_R6_AUTHORIZATION_INVALID"):
        guarded.authorization_guard()

    current = tmp_path / "current_authorization.json"
    current.write_text(
        json.dumps(
            {"status": "P1_T5_R6_FULL_432_EXPLICITLY_AUTHORIZED_ONCE"}
        )
        + "\n"
    )
    monkeypatch.setattr(guarded, "AUTHORIZATION", current)
    with pytest.raises(
        SystemExit,
        match="P1_T5_R6_EXECUTION_IMPLEMENTATION_REQUIRES_AUTHORIZED_ACTIVATION",
    ):
        guarded.authorization_guard()
