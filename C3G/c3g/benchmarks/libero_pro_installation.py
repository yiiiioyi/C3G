"""Auditable, non-invasive LIBERO-PRO source and asset isolation helpers."""

from __future__ import annotations

import importlib.metadata
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import yaml
from setuptools import find_packages

from c3g.utils.hashing import sha256_file, sha256_json


STATUS = "LIBERO_PRO_INSTALLATION_AUDIT_PASS"
SCHEMA_VERSION = "c3g_libero_pro_installation_audit_v1"
IDENTITY_SCHEMA_VERSION = "c3g_libero_pro_benchmark_identity_v1"

OFFICIAL_CODE_REPOSITORY = "https://github.com/Zxy-MLlab/LIBERO-PRO"
OFFICIAL_CODE_COMMIT = "eafdb809426b13153aa1e4c42d6601844217dfec"
OFFICIAL_DATASET_ID = "zhouxueyang/LIBERO-Pro"
OFFICIAL_DATASET_REVISION = "3a33dc4cfbea7ff5eac6764e9c557500972b6259"
REQUIRED_SUITES = ("libero_spatial_swap", "libero_goal_swap")

EXPECTED_CODE_FILE_SHA256 = {
    "LICENSE": "e2885fd30a08381b799c4a33385522b23d637b4051b8f9a7f9f2519944b68ff6",
    "README.md": "a69ba0aeb9daabf22e1f2aee17ad8c518ff247aac0ffe058fd9958ca78e7cd96",
    "requirements.txt": "b7d3093bb5e2f424c54396a2731bf26ea185bd3fbff79b561571a92400958130",
    "setup.py": "848de286575e813c0c77cba86aad48de85945d7fce1b163cc13eaa45737c476e",
    "evaluation_config.yaml": "b619e8c96fb7d228149e7efe65b603e0fe88cf9dbaa85219a28d3bdc101b452d",
    "perturbation.py": "afac2b294bf3d3db8f23abb3a0c393733958c6bab960b1b7f857c839c3bc01e7",
}

OFFICIAL_REQUIREMENT_PINS = {
    "numpy": "1.22.4",
    "robosuite": "1.4.0",
    "bddl": "1.0.1",
    "gym": "0.25.2",
    "cloudpickle": "2.1.0",
    "opencv-python": "4.6.0.66",
    "hydra-core": "1.2.0",
    "easydict": "1.9",
}


def _git(repo_root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_root), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _tracked_files_size(repo_root: Path) -> tuple[int, int]:
    paths = [value for value in _git(repo_root, "ls-files", "-z").split("\0") if value]
    total = 0
    for value in paths:
        path = repo_root / value
        if not path.is_file():
            raise FileNotFoundError(path)
        total += path.stat().st_size
    return len(paths), total


def validate_selected_asset_manifest(data_root: Path, manifest: Mapping[str, Any]) -> dict[str, Any]:
    if manifest.get("dataset_id") != OFFICIAL_DATASET_ID:
        raise ValueError("unexpected LIBERO-PRO dataset ID")
    if manifest.get("revision") != OFFICIAL_DATASET_REVISION:
        raise ValueError("unexpected LIBERO-PRO dataset revision")
    rows = list(manifest.get("files", []))
    by_path = {str(row["path"]): row for row in rows}
    if len(by_path) != len(rows):
        raise ValueError("duplicate selected asset path")

    required_paths: set[str] = {"README.md", ".gitattributes"}
    for kind, suffix in (("bddl_files", ".bddl"), ("init_files", ".pruned_init")):
        for suite in REQUIRED_SUITES:
            directory = data_root / kind / suite
            files = sorted(path for path in directory.glob(f"*{suffix}") if path.is_file())
            if len(files) != 10:
                raise ValueError(f"{kind}/{suite} must contain exactly 10 {suffix} files")
            required_paths.update(str(path.relative_to(data_root)) for path in files)

    if set(by_path) != required_paths:
        missing = sorted(required_paths - set(by_path))
        extra = sorted(set(by_path) - required_paths)
        raise ValueError(f"selected asset manifest path mismatch: missing={missing}, extra={extra}")

    total_size = 0
    for relative, row in by_path.items():
        path = data_root / relative
        if not path.is_file():
            raise FileNotFoundError(path)
        size = path.stat().st_size
        if size != int(row["size_bytes"]):
            raise ValueError(f"asset size mismatch: {relative}")
        if sha256_file(path) != row["sha256"]:
            raise ValueError(f"asset SHA256 mismatch: {relative}")
        total_size += size
    return {
        "selected_file_count": len(rows),
        "selected_size_bytes": total_size,
        "required_bddl_count": 20,
        "required_init_count": 20,
    }


def collect_dependency_audit() -> dict[str, Any]:
    rows = []
    for package, required in OFFICIAL_REQUIREMENT_PINS.items():
        try:
            installed = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            installed = None
        rows.append(
            {
                "package": package,
                "official_pin": required,
                "installed_version": installed,
                "exact_match": installed == required,
            }
        )
    core_exact = all(
        row["exact_match"] for row in rows if row["package"] in {"robosuite", "bddl"}
    )
    return {
        "python_version": ".".join(map(str, sys.version_info[:3])),
        "official_readme_python_version": "3.8.13",
        "packages": rows,
        "core_simulator_pins_exact": core_exact,
        "status": (
            "CORE_SIMULATOR_PINS_PRESENT_WITH_VERSION_DRIFT_T3_GATE_REQUIRED"
            if core_exact
            else "CORE_SIMULATOR_PIN_MISMATCH"
        ),
    }


def write_runtime_config(config_root: Path, code_root: Path, data_root: Path) -> Path:
    config_root.mkdir(parents=True, exist_ok=True)
    config_path = config_root / "config.yaml"
    value = {
        "benchmark_root": str(code_root / "libero/libero"),
        "bddl_files": str(data_root / "bddl_files"),
        "init_states": str(data_root / "init_files"),
        "datasets": str(data_root / "datasets"),
        "assets": str(code_root / "libero/libero/assets"),
    }
    rendered = yaml.safe_dump(value, sort_keys=True)
    if config_path.exists() and config_path.read_text(encoding="utf-8") != rendered:
        raise RuntimeError(f"refusing to overwrite different LIBERO runtime config: {config_path}")
    if not config_path.exists():
        config_path.write_text(rendered, encoding="utf-8")
    return config_path


def build_benchmark_identity(audit: Mapping[str, Any]) -> dict[str, Any]:
    value: dict[str, Any] = {
        "schema_version": IDENTITY_SCHEMA_VERSION,
        "status": "LIBERO_PRO_BENCHMARK_IDENTITY_LOCKED",
        "benchmark": "LIBERO-PRO",
        "perturbation": "Position",
        "official_code_repository": OFFICIAL_CODE_REPOSITORY,
        "official_code_commit": audit["code"]["commit"],
        "official_code_tree": audit["code"]["tree"],
        "official_dataset_id": OFFICIAL_DATASET_ID,
        "official_dataset_revision": OFFICIAL_DATASET_REVISION,
        "authorized_primary_suites": list(REQUIRED_SUITES),
        "code_root": audit["code"]["root"],
        "data_root": audit["data"]["root"],
        "runtime_config_path": audit["isolation"]["runtime_config_path"],
        "runtime_config_sha256": audit["isolation"]["runtime_config_sha256"],
        "isolation_mode": "isolated_benchmark_subprocess_explicit_source_root",
        "local_policy_loaded": False,
        "simulation_run": False,
        "selector_training_authorized": False,
        "critic_training_authorized": False,
    }
    canonical = dict(value)
    value["identity_sha256"] = sha256_json(canonical)
    return value


def build_installation_audit(
    *, code_root: Path, data_root: Path, runtime_config_root: Path, bootstrap_result: Mapping[str, Any]
) -> dict[str, Any]:
    if _git(code_root, "rev-parse", "HEAD") != OFFICIAL_CODE_COMMIT:
        raise ValueError("LIBERO-PRO code checkout commit mismatch")
    if _git(code_root, "status", "--porcelain"):
        raise ValueError("LIBERO-PRO code checkout is dirty")
    for relative, expected in EXPECTED_CODE_FILE_SHA256.items():
        if sha256_file(code_root / relative) != expected:
            raise ValueError(f"official code file hash mismatch: {relative}")

    manifest_path = data_root / "SELECTED_ASSET_SHA256.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    asset_summary = validate_selected_asset_manifest(data_root, manifest)
    discovered_packages = find_packages(where=str(code_root))
    if discovered_packages:
        raise ValueError(f"official setup package-discovery assumption changed: {discovered_packages}")
    dependency = collect_dependency_audit()
    if not dependency["core_simulator_pins_exact"]:
        raise ValueError("robosuite/bddl core simulator pins differ from official requirements")
    if bootstrap_result.get("status") != "OFFICIAL_SOURCE_BOOTSTRAP_PASS":
        raise ValueError("official source-root bootstrap did not pass")
    if bootstrap_result.get("suite_task_counts") != {suite: 10 for suite in REQUIRED_SUITES}:
        raise ValueError("official source-root bootstrap task counts differ")

    runtime_config = write_runtime_config(runtime_config_root, code_root, data_root)
    tracked_count, tracked_size = _tracked_files_size(code_root)
    code_files = {
        relative: {"sha256": expected, "size_bytes": (code_root / relative).stat().st_size}
        for relative, expected in EXPECTED_CODE_FILE_SHA256.items()
    }
    value: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "development_only": True,
        "code": {
            "repository": OFFICIAL_CODE_REPOSITORY,
            "commit": OFFICIAL_CODE_COMMIT,
            "tree": _git(code_root, "rev-parse", "HEAD^{tree}"),
            "root": str(code_root),
            "checkout_clean": True,
            "tracked_file_count": tracked_count,
            "tracked_file_size_bytes": tracked_size,
            "github_api_repository_size_kib": 360398,
            "github_recursive_tree_blob_size_bytes": 679112887,
            "critical_files": code_files,
        },
        "data": {
            "dataset_id": OFFICIAL_DATASET_ID,
            "revision": OFFICIAL_DATASET_REVISION,
            "root": str(data_root),
            "full_repository_file_count": 322,
            "full_repository_size_bytes": 1090523,
            "selected_manifest_path": str(manifest_path),
            "selected_manifest_sha256": sha256_file(manifest_path),
            "selected_files": manifest["files"],
            **asset_summary,
        },
        "license": {
            "code": "MIT",
            "code_evidence": "official repository LICENSE and README",
            "dataset": "CC-BY-4.0",
            "dataset_evidence": "official code repository README component license table",
            "metadata_discrepancy": "Hugging Face dataset tag says MIT while official README says CC-BY-4.0",
            "handling": "apply the stricter explicit CC-BY-4.0 dataset attribution requirement",
            "license_available": True,
        },
        "dependency_audit": dependency,
        "packaging_audit": {
            "official_setup_find_packages_result": discovered_packages,
            "editable_install_reliable": False,
            "reason": "official checkout has no libero/__init__.py and setup.py find_packages() is empty",
            "official_source_modified": False,
            "existing_environment_modified": False,
        },
        "isolation": {
            "mode": "isolated_benchmark_subprocess_explicit_source_root",
            "python": sys.executable,
            "runtime_config_path": str(runtime_config),
            "runtime_config_sha256": sha256_file(runtime_config),
            "bootstrap_result": dict(bootstrap_result),
            "existing_installed_libero_overwritten": False,
            "demonstrations_downloaded": False,
        },
        "boundaries": {
            "simulation_run": False,
            "policy_loaded": False,
            "policy_service_called": False,
            "candidate_generated": False,
            "selector_training_authorized": False,
            "critic_training_authorized": False,
            "next_gate": "F1-T3_LIBERO_PRO_ADAPTER_AND_RESTORE_ACCEPTANCE",
        },
    }
    canonical = dict(value)
    value["audit_sha256"] = sha256_json(canonical)
    return value


def validate_installation_audit(value: Mapping[str, Any]) -> None:
    candidate = dict(value)
    claimed = candidate.pop("audit_sha256", None)
    if claimed != sha256_json(candidate):
        raise ValueError("LIBERO-PRO installation audit SHA256 mismatch")
    if value.get("status") != STATUS:
        raise ValueError("LIBERO-PRO installation status is not PASS")
    if value["code"]["commit"] != OFFICIAL_CODE_COMMIT:
        raise ValueError("LIBERO-PRO code commit drift")
    if value["data"]["revision"] != OFFICIAL_DATASET_REVISION:
        raise ValueError("LIBERO-PRO dataset revision drift")
    if not value["license"]["license_available"]:
        raise ValueError("LIBERO-PRO license is unavailable")
    if value["packaging_audit"]["existing_environment_modified"]:
        raise ValueError("existing environment was modified")
    if value["boundaries"]["simulation_run"] or value["boundaries"]["policy_loaded"]:
        raise ValueError("F1-T2 crossed experiment boundary")


def render_installation_markdown(value: Mapping[str, Any], identity: Mapping[str, Any]) -> str:
    validate_installation_audit(value)
    deps = "\n".join(
        f"| `{row['package']}` | `{row['official_pin']}` | `{row['installed_version']}` | "
        f"{'yes' if row['exact_match'] else 'no'} |"
        for row in value["dependency_audit"]["packages"]
    )
    return f"""# LIBERO-PRO Installation Audit

Status: `{value['status']}`

Audit SHA256: `{value['audit_sha256']}`

Benchmark identity SHA256: `{identity['identity_sha256']}`

## Locked official sources

- Code: `{value['code']['repository']}` at commit `{value['code']['commit']}`.
- Git tree: `{value['code']['tree']}`; checkout clean and unmodified.
- Dataset: `{value['data']['dataset_id']}` at revision `{value['data']['revision']}`.
- Selected scope: `libero_spatial_swap` and `libero_goal_swap`, 20 BDDL plus 20 init files.
- Selected data: {value['data']['selected_file_count']} files / {value['data']['selected_size_bytes']} bytes,
  including the dataset README and `.gitattributes` provenance files.
- Demonstrations downloaded: **no**.

Code is MIT. The official repository README explicitly assigns datasets CC-BY-4.0, while the
Hugging Face metadata tag says MIT. Both are recorded; C3G applies the stricter explicit
CC-BY-4.0 attribution requirement rather than silently choosing the looser tag.

## Isolation and packaging finding

The official checkout's `setup.py` returns no packages because the outer `libero/` directory has
no `__init__.py`. A direct editable install is therefore not treated as a reliable package entry.
C3G did not patch the official source or overwrite the existing environment. The accepted T2
entry is an isolated benchmark subprocess with an explicit source root and runtime config:

- code root: `{value['code']['root']}`
- data root: `{value['data']['root']}`
- runtime config: `{value['isolation']['runtime_config_path']}`
- bootstrap suites: `{json.dumps(value['isolation']['bootstrap_result']['suite_task_counts'], sort_keys=True)}`

## Dependency audit

| Package | Official pin | Available version | Exact |
|---|---:|---:|---:|
{deps}

`robosuite==1.4.0` and `bddl==1.0.1` match exactly. Other training/utility pins drift from the
upstream Python 3.8 recipe, so runtime compatibility is not inferred here. It remains a strict
F1-T3 simulator/adapter/restore gate.

No simulator, policy, service, candidate generator, selector, Critic, or experiment ran in T2.
"""
