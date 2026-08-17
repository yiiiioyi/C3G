#!/usr/bin/env python3
"""Independent pre-execution validation of the authorized OFG T1B repair V2."""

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
AUTH = CONTROL / "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_AUTHORIZATION.json"
PROTOCOL = CONTROL / "OFG_BASE_SCREEN_PROTOCOL.json"
REGISTRY = CONTROL / "OFG_TASK_REGISTRY.json"
ORDER = CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl"
RUNNER_V1 = ROOT / "scripts/run_c3g_ofg_r1_base_screen.py"
RUNNER_V2 = ROOT / "scripts/run_c3g_ofg_r1_base_screen_runtime_repair_v2.py"
VALIDATOR_V2 = ROOT / "scripts/validate_c3g_ofg_r1_base_screen_runtime_repair_v2.py"
OLD_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_v1"
NEW_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_runtime_repair_v2"
OLD_FAILURE = OLD_ROOT / "OFG_BASE_SCREEN_INFRASTRUCTURE_FAILURE.json"
OLD_CLOSURE = OLD_ROOT / "screened_parents/OFG-PRIMARY-0-E19.tmp/parent_closure.npz"
REPORT = CONTROL / "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_STATIC_INDEPENDENT_VALIDATION.json"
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
        raise SystemExit("OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_STATIC_NOT_FRESH")
    auth = json.loads(AUTH.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    runner_v1_source = RUNNER_V1.read_text()
    runner_v2_source = RUNNER_V2.read_text()
    validator_v2_source = VALIDATOR_V2.read_text()
    ast.parse(runner_v1_source, filename=str(RUNNER_V1))
    ast.parse(runner_v2_source, filename=str(RUNNER_V2))
    ast.parse(validator_v2_source, filename=str(VALIDATOR_V2))
    old_remaining = '"remaining_horizon": int(adapter.env.env.horizon) - int(snapshot.timestep),'
    new_remaining = (
        '"remaining_horizon": int(adapter.env.env.horizon) - '
        'int(np.asarray(snapshot.closure.payload["wrapper/timestep"]).reshape(-1)[0]),'
    )
    old_auth = 'AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_EXECUTION_AUTHORIZATION.json"'
    new_auth = 'AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_AUTHORIZATION.json"'
    transformed = runner_v1_source.replace(old_auth, new_auth).replace(old_remaining, new_remaining)
    ast.parse(transformed, filename="independently_reconstructed_ofg_v2.py")
    v2_literals = literal_assignments(runner_v2_source)
    with np.load(OLD_CLOSURE, allow_pickle=False) as closure:
        old_parent_timestep = int(np.asarray(closure["wrapper/timestep"]).reshape(-1)[0])
    environment = os.environ.copy()
    environment.pop("C3G_OFG_BASE_SCREEN_ROOT", None)
    environment["PYTHONPATH"] = str(ROOT) + (
        os.pathsep + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""
    )
    guard = subprocess.run(
        [str(RUNTIME_PYTHON), str(RUNNER_V2)],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        timeout=120,
        check=False,
    )
    checks = {
        "authorization_status_exact": auth.get("status") == "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_EXPLICITLY_AUTHORIZED_ONCE",
        "repair_scope_exact": auth.get("repair_scope") == "remaining_horizon_from_saved_parent_closure_wrapper_timestep_only",
        "old_runner_identity_preserved": sha256_file(RUNNER_V1) == auth.get("base_runner_sha256") == "6b8e9df921e7fd4d718ba8413d9753c16b99e42144daa6200ba2861b4296dda5",
        "v2_runner_hash_exact": sha256_file(RUNNER_V2) == auth.get("runner_sha256"),
        "v2_validator_hash_exact": sha256_file(VALIDATOR_V2) == auth.get("validator_sha256"),
        "protocol_hash_exact": sha256_file(PROTOCOL) == auth.get("protocol_sha256"),
        "registry_hash_exact": sha256_file(REGISTRY) == auth.get("task_registry_sha256"),
        "order_hash_exact": sha256_file(ORDER) == auth.get("execution_order_sha256"),
        "old_failure_identity_preserved": sha256_file(OLD_FAILURE) == auth.get("old_failure_sha256") == "9b79f73ea7ecafdc49c8f649082a9b2bb37e9f8a4559b4c3ef42fb14131ee32f",
        "old_failed_root_preserved": OLD_ROOT.is_dir() and OLD_CLOSURE.is_file(),
        "new_root_exact_and_fresh": auth.get("output_root") == str(NEW_ROOT.relative_to(ROOT)) and not NEW_ROOT.exists(),
        "repair_targets_unique": runner_v1_source.count(old_auth) == 1 and runner_v1_source.count(old_remaining) == 1,
        "transformation_contract_exact": (
            v2_literals.get("AUTHORIZATION_V1") == old_auth
            and v2_literals.get("AUTHORIZATION_V2") == new_auth
            and v2_literals.get("REMAINING_HORIZON_V1") == old_remaining
            and v2_literals.get("REMAINING_HORIZON_V2") == new_remaining
            and "source = source.replace(AUTHORIZATION_V1, AUTHORIZATION_V2)" in runner_v2_source
            and "source = source.replace(REMAINING_HORIZON_V1, REMAINING_HORIZON_V2)" in runner_v2_source
        ),
        "closure_source_expression_exact": new_remaining in transformed and "snapshot.timestep" not in transformed,
        "old_closure_parent_epoch_exact": old_parent_timestep == 10 and 400 - old_parent_timestep == 390,
        "guard_fails_before_runtime": guard.returncode != 0 and "OFG_BASE_SCREEN_EXPLICIT_VERSIONED_ROOT_REQUIRED" in guard.stdout + guard.stderr,
        "no_candidate_import_or_authority": "c3g.candidates" not in transformed and "compile_frozen_library" not in transformed and auth.get("candidate_execution_authorized") is False and auth.get("candidate_outcome_read_authorized") is False,
        "formal_forbidden": auth.get("b3_formal_authorized") is False and auth.get("oeta_formal_authorized") is False,
        "science_protocol_unchanged": auth.get("science_protocol_changed") is False and protocol.get("base_repeats_per_episode") == 2 and protocol.get("maximum_episode_steps") == 400,
        "automatic_retry_false": auth.get("automatic_retry") is False and protocol.get("automatic_retry") is False,
        "completion_validator_non_importing": "run_c3g_ofg_r1_base_screen_runtime_repair_v2" not in validator_v2_source,
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_ofg_r1_base_screen_runtime_repair_v2_static_validation_v1",
        "status": "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_STATIC_PASS_EXECUTION_READY" if passed == len(checks) else "OFG_BASE_SCREEN_RUNTIME_REPAIR_V2_STATIC_FAIL_CLOSED",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "guard_returncode": guard.returncode,
        "guard_stdout": guard.stdout,
        "guard_stderr": guard.stderr,
        "old_parent_timestep": old_parent_timestep,
        "old_parent_remaining_horizon": 400 - old_parent_timestep,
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
