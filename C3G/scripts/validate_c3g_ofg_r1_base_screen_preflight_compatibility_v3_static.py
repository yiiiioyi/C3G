#!/usr/bin/env python3
"""Independently validate the OFG T1B V3 compatibility recovery before execution."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
AUTH = CONTROL / "OFG_BASE_SCREEN_PREFLIGHT_COMPATIBILITY_V3_AUTHORIZATION.json"
PROTOCOL = CONTROL / "OFG_BASE_SCREEN_PROTOCOL.json"
REGISTRY = CONTROL / "OFG_TASK_REGISTRY.json"
ORDER = CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl"
RUNNER_V1 = ROOT / "scripts/run_c3g_ofg_r1_base_screen.py"
RUNNER_V3 = ROOT / "scripts/run_c3g_ofg_r1_base_screen_preflight_compatibility_v3.py"
VALIDATOR_V3 = ROOT / "scripts/validate_c3g_ofg_r1_base_screen_preflight_compatibility_v3.py"
V1_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_v1"
V2_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_runtime_repair_v2"
V3_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_preflight_compatibility_v3"
V1_FAILURE = V1_ROOT / "OFG_BASE_SCREEN_INFRASTRUCTURE_FAILURE.json"
V1_CLOSURE = V1_ROOT / "screened_parents/OFG-PRIMARY-0-E19.tmp/parent_closure.npz"
V2_T0 = V2_ROOT / "OFG_BASE_SCREEN_T0.json"
V2_FAILURE = V2_ROOT / "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_PREFLIGHT_FAILURE.json"
REPORT = CONTROL / "OFG_BASE_SCREEN_PREFLIGHT_COMPATIBILITY_V3_STATIC_INDEPENDENT_VALIDATION.json"
RUNTIME_PYTHON = Path("/home/yixiuhong/.conda/envs/pi0lerobot/bin/python")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def literal_assignments(source: str) -> dict[str, object]:
    tree = ast.parse(source)
    values: dict[str, object] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                values[node.targets[0].id] = ast.literal_eval(node.value)
            except (TypeError, ValueError):
                continue
    return values


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OFG_BASE_SCREEN_PREFLIGHT_COMPATIBILITY_V3_STATIC_NOT_FRESH")
    auth = json.loads(AUTH.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    base_source = RUNNER_V1.read_text()
    runner_source = RUNNER_V3.read_text()
    validator_source = VALIDATOR_V3.read_text()
    ast.parse(base_source, filename=str(RUNNER_V1))
    ast.parse(runner_source, filename=str(RUNNER_V3))
    ast.parse(validator_source, filename=str(VALIDATOR_V3))
    literals = literal_assignments(runner_source)
    old_auth = 'AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_EXECUTION_AUTHORIZATION.json"'
    new_auth = 'AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_PREFLIGHT_COMPATIBILITY_V3_AUTHORIZATION.json"'
    old_remaining = '"remaining_horizon": int(adapter.env.env.horizon) - int(snapshot.timestep),'
    new_remaining = (
        '"remaining_horizon": int(adapter.env.env.horizon) - '
        'int(np.asarray(snapshot.closure.payload["wrapper/timestep"]).reshape(-1)[0]),'
    )
    old_status = 'authorization.get("status") == "OFG_BASE_SCREEN_EXPLICITLY_AUTHORIZED_ONCE"'
    new_status = (
        'authorization.get("status") == '
        '"OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_EXPLICITLY_AUTHORIZED_ONCE"'
    )
    replacements = ((old_auth, new_auth), (old_remaining, new_remaining), (old_status, new_status))
    reconstructed = base_source
    targets_unique = all(reconstructed.count(old) == 1 for old, _ in replacements)
    for old, new in replacements:
        reconstructed = reconstructed.replace(old, new)
    ast.parse(reconstructed, filename="independently_reconstructed_ofg_v3.py")
    with np.load(V1_CLOSURE, allow_pickle=False) as closure:
        parent_timestep = int(np.asarray(closure["wrapper/timestep"]).reshape(-1)[0])
    environment = os.environ.copy()
    environment.pop("C3G_OFG_BASE_SCREEN_ROOT", None)
    environment["PYTHONPATH"] = str(ROOT) + (
        os.pathsep + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""
    )
    guard = subprocess.run(
        [str(RUNTIME_PYTHON), str(RUNNER_V3)],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        timeout=120,
        check=False,
    )
    checks = {
        "authorization_status_exact": auth.get("status") == "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_EXPLICITLY_AUTHORIZED_ONCE",
        "authorization_schema_v3": auth.get("schema_version") == "c3g_ofg_r1_base_screen_preflight_compatibility_v3_authorization_v1",
        "repair_scope_exact": auth.get("repair_scope") == "accept_v2_authorization_status_exactly_while_preserving_closure_remaining_horizon",
        "base_runner_identity_preserved": sha256_file(RUNNER_V1) == auth.get("base_runner_sha256") == "6b8e9df921e7fd4d718ba8413d9753c16b99e42144daa6200ba2861b4296dda5",
        "v3_runner_hash_exact": sha256_file(RUNNER_V3) == auth.get("runner_sha256"),
        "v3_validator_hash_exact": sha256_file(VALIDATOR_V3) == auth.get("validator_sha256"),
        "protocol_hash_exact": sha256_file(PROTOCOL) == auth.get("protocol_sha256"),
        "registry_hash_exact": sha256_file(REGISTRY) == auth.get("task_registry_sha256"),
        "order_hash_exact": sha256_file(ORDER) == auth.get("execution_order_sha256"),
        "v1_failure_preserved": sha256_file(V1_FAILURE) == auth.get("v1_failure_sha256") == "9b79f73ea7ecafdc49c8f649082a9b2bb37e9f8a4559b4c3ef42fb14131ee32f",
        "v2_t0_preserved": sha256_file(V2_T0) == auth.get("v2_t0_sha256") == "279b29955275121d106191cb52640825c243e7a8cd74000fa6576e9a33f26e95",
        "v2_failure_preserved": sha256_file(V2_FAILURE) == auth.get("v2_failure_sha256") == "5fe9bf413903c504d7e060e64d29c612f773f9f26e6c8fc7d16c5007e51200e0",
        "v1_v2_roots_preserved": V1_ROOT.is_dir() and V2_ROOT.is_dir(),
        "v3_root_exact_and_fresh": auth.get("output_root") == str(V3_ROOT.relative_to(ROOT)) and not V3_ROOT.exists(),
        "three_repair_targets_unique": targets_unique,
        "runner_transformation_contract_exact": (
            literals.get("AUTHORIZATION_V1") == old_auth
            and literals.get("AUTHORIZATION_V3") == new_auth
            and literals.get("REMAINING_HORIZON_V1") == old_remaining
            and literals.get("REMAINING_HORIZON_V3") == new_remaining
            and literals.get("AUTHORIZATION_STATUS_CHECK_V1") == old_status
            and literals.get("AUTHORIZATION_STATUS_CHECK_V3") == new_status
        ),
        "status_compatibility_exact": new_status in reconstructed and old_status not in reconstructed,
        "closure_remaining_horizon_preserved": new_remaining in reconstructed and "snapshot.timestep" not in reconstructed,
        "old_closure_parent_epoch_exact": parent_timestep == 10 and 400 - parent_timestep == 390,
        "guard_fails_before_runtime": guard.returncode != 0 and "OFG_BASE_SCREEN_EXPLICIT_VERSIONED_ROOT_REQUIRED" in guard.stdout + guard.stderr,
        "no_candidate_import_or_authority": "c3g.candidates" not in reconstructed and "compile_frozen_library" not in reconstructed and auth.get("candidate_execution_authorized") is False and auth.get("candidate_outcome_read_authorized") is False,
        "formal_forbidden": auth.get("b3_formal_authorized") is False and auth.get("oeta_formal_authorized") is False,
        "science_protocol_unchanged": auth.get("science_protocol_changed") is False and protocol.get("base_repeats_per_episode") == 2 and protocol.get("maximum_episode_steps") == 400,
        "automatic_retry_false": auth.get("automatic_retry") is False and protocol.get("automatic_retry") is False,
        "completion_validator_non_importing": "run_c3g_ofg_r1" not in validator_source,
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_ofg_r1_base_screen_preflight_compatibility_v3_static_validation_v1",
        "status": "OFG_BASE_SCREEN_PREFLIGHT_COMPATIBILITY_V3_STATIC_PASS_EXECUTION_READY" if passed == len(checks) else "OFG_BASE_SCREEN_PREFLIGHT_COMPATIBILITY_V3_STATIC_FAIL_CLOSED",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "guard_returncode": guard.returncode,
        "guard_stdout": guard.stdout,
        "guard_stderr": guard.stderr,
        "old_parent_timestep": parent_timestep,
        "old_parent_remaining_horizon": 400 - parent_timestep,
        "imports_runner": False,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "candidate_outcome_reads": 0,
        "formal_branches": 0,
        "automatic_retry": False,
    }
    atomic_json(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
