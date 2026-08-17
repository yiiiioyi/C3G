#!/usr/bin/env python3
"""Final versioned static validation for the OFG-R1 Base-screen runner."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
AUTH = CONTROL / "OFG_BASE_SCREEN_EXECUTION_AUTHORIZATION.json"
PROTOCOL = CONTROL / "OFG_BASE_SCREEN_PROTOCOL.json"
REGISTRY = CONTROL / "OFG_TASK_REGISTRY.json"
ORDER = CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl"
RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen.py"
VALIDATOR = ROOT / "scripts/validate_c3g_ofg_r1_base_screen.py"
RUN_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_v1"
REPORT = CONTROL / "OFG_BASE_SCREEN_STATIC_INDEPENDENT_VALIDATION_V2.json"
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


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OFG_BASE_SCREEN_STATIC_V2_NOT_FRESH")
    auth = json.loads(AUTH.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    runner_source = RUNNER.read_text()
    validator_source = VALIDATOR.read_text()
    ast.parse(runner_source, filename=str(RUNNER))
    ast.parse(validator_source, filename=str(VALIDATOR))
    environment = os.environ.copy()
    environment.pop("C3G_OFG_BASE_SCREEN_ROOT", None)
    environment["PYTHONPATH"] = str(ROOT) + (
        os.pathsep + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""
    )
    guard = subprocess.run(
        [str(RUNTIME_PYTHON), str(RUNNER)],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        timeout=120,
        check=False,
    )
    checks = {
        "authorization_status_exact": auth.get("status") == "OFG_BASE_SCREEN_EXPLICITLY_AUTHORIZED_ONCE",
        "runner_hash_exact": auth.get("runner_sha256") == sha256_file(RUNNER),
        "validator_hash_exact": auth.get("validator_sha256") == sha256_file(VALIDATOR),
        "protocol_hash_exact": auth.get("protocol_sha256") == sha256_file(PROTOCOL),
        "registry_hash_exact": auth.get("task_registry_sha256") == sha256_file(REGISTRY),
        "order_hash_exact": auth.get("execution_order_sha256") == sha256_file(ORDER),
        "root_exact_and_fresh": auth.get("output_root") == str(RUN_ROOT.relative_to(ROOT)) and not RUN_ROOT.exists(),
        "missing_root_guard_fail_closed": guard.returncode != 0 and "OFG_BASE_SCREEN_EXPLICIT_VERSIONED_ROOT_REQUIRED" in guard.stdout + guard.stderr,
        "two_repeats_no_third": protocol.get("base_repeats_per_episode") == 2 and "for repeat in range(2):" in runner_source and "for repeat in range(3):" not in runner_source,
        "candidate_not_imported": "compile_frozen_library" not in runner_source and "c3g.candidates" not in runner_source,
        "candidate_and_formal_forbidden": auth.get("candidate_execution_authorized") is False and auth.get("candidate_outcome_read_authorized") is False and auth.get("b3_formal_authorized") is False and auth.get("oeta_formal_authorized") is False,
        "base_only_authority": auth.get("base_outcome_read_authorized") is True and auth.get("provider_request_authorized") is True,
        "automatic_retry_false": auth.get("automatic_retry") is False and protocol.get("automatic_retry") is False,
        "failure_artifact_present_in_source": "OFG_BASE_SCREEN_INFRASTRUCTURE_HARD_STOP" in runner_source,
        "completion_validator_non_importing": "run_c3g_ofg_r1_base_screen" not in validator_source,
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_ofg_r1_base_screen_static_independent_validation_v2",
        "status": "OFG_BASE_SCREEN_STATIC_V2_PASS_EXECUTION_READY" if passed == len(checks) else "OFG_BASE_SCREEN_STATIC_V2_FAIL_HARD_STOP",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "guard_returncode": guard.returncode,
        "guard_stdout": guard.stdout,
        "guard_stderr": guard.stderr,
        "imports_runner": False,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "candidate_outcome_reads": 0,
        "repair_slots_consumed": 2,
        "additional_repair_authorized": False,
    }
    atomic_json(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
