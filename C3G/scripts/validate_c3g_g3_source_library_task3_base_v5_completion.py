#!/usr/bin/env python3
"""Read-only independent validator for G3-A Task3 Base collection V5.

This validator is intentionally separate from the collector.  It never starts a
simulator, calls the provider, retries a parent, or reads target-outcome fields.
It may be run while the collector is active; in that case it publishes an
IN_PROGRESS validation artifact and returns a non-zero status.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration"
OUT = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v5"
PROTOCOL = PREREG / "G3_SOURCE_LIBRARY_TASK3_BASE_V5_PROTOCOL.json"
BASE_PROTOCOL = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"
AUTHORIZATION = PREREG / "G3_SOURCE_LIBRARY_TASK3_BASE_V5_AUTHORIZATION.json"
VALIDATION = PREREG / "G3_SOURCE_LIBRARY_TASK3_BASE_V5_STATIC_INDEPENDENT_VALIDATION.json"
RESULT = OUT / "G3_TASK3_BASE_COLLECTION_INDEPENDENT_VALIDATION.json"
PROGRESS = OUT / "progress.json"
T0 = OUT / "G3_TASK3_BASE_COLLECTION_T0.json"
COMPLETION = OUT / "G3_TASK3_BASE_COLLECTION_COMPLETION.json"
FAILURE = OUT / "G3_TASK3_BASE_COLLECTION_FAILURE.json"
PARENTS = OUT / "screened_parents"
V5_RUNNER = ROOT / "scripts/run_c3g_g3_source_library_task3_base_v5.py"
V1_RUNNER = ROOT / "scripts/run_c3g_g3_source_library_task3_base.py"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def parent_dirs() -> list[Path]:
    if not PARENTS.exists():
        return []
    return sorted(
        (path for path in PARENTS.iterdir() if path.is_dir() and not path.name.endswith(".tmp")),
        key=lambda path: path.name,
    )


def validate_parent(directory: Path) -> tuple[bool, dict]:
    record_path = directory / "parent_screen_record.json"
    if not record_path.exists():
        return False, {"parent_id": directory.name, "error": "parent_screen_record_missing"}
    record = load_json(record_path)
    repeats = record.get("base_repeats", [])
    repeat_checks = []
    for repeat_id, repeat in enumerate(repeats):
        repeat_checks.append(
            repeat.get("repeat_id") == repeat_id
            and repeat.get("infrastructure_failure") is False
            and repeat.get("action_rejection") is False
            and all(
                isinstance(repeat.get(field), str) and len(repeat[field]) == 64
                for field in (
                    "action_sequence_sha256",
                    "state_trajectory_sha256",
                    "trajectory_file_sha256",
                    "provider_rows_file_sha256",
                )
            )
        )
    exact_repeat = len(repeats) == 2 and all(repeat_checks) and all(
        repeats[0].get(field) == repeats[1].get(field)
        for field in ("action_sequence_sha256", "state_trajectory_sha256", "trajectory_file_sha256")
    )
    closure_path = directory / "parent_closure.npz"
    observation_path = directory / "parent_observation.bin"
    file_checks = {
        "parent_screen_record.json": record_path.exists(),
        "parent_closure.npz": closure_path.exists(),
        "parent_observation.bin": observation_path.exists(),
    }
    summary_exact = []
    repeat_file_hashes = []
    for repeat_id, repeat in enumerate(repeats):
        summary_path = directory / f"base_repeat_{repeat_id}_summary.json"
        provider_path = directory / f"base_repeat_{repeat_id}_provider_rows.json"
        trajectory_path = directory / f"base_repeat_{repeat_id}_trajectory.npz"
        file_checks[f"base_repeat_{repeat_id}_summary.json"] = summary_path.exists()
        file_checks[f"base_repeat_{repeat_id}_provider_rows.json"] = provider_path.exists()
        file_checks[f"base_repeat_{repeat_id}_trajectory.npz"] = trajectory_path.exists()
        summary_exact.append(summary_path.exists() and load_json(summary_path) == repeat)
        repeat_file_hashes.append(
            provider_path.exists()
            and trajectory_path.exists()
            and sha256_file(provider_path) == repeat.get("provider_rows_file_sha256")
            and sha256_file(trajectory_path) == repeat.get("trajectory_file_sha256")
        )
    record_hash_ok = record.get("record_sha256") == sha256_json(
        {key: value for key, value in record.items() if key != "record_sha256"}
    )
    source_file_hashes = (
        closure_path.exists()
        and observation_path.exists()
        and sha256_file(closure_path) == record.get("parent_closure_file_sha256")
        and sha256_file(observation_path) == record.get("parent_observation_sha256")
    )
    success_count = sum(repeat.get("terminal_success") is True for repeat in repeats)
    expected_classification = "STABLE_SUCCESS" if success_count == 2 else "STABLE_FAILURE"
    checks = {
        "record_schema": record.get("schema_version") == "c3g_ofg_r1_base_screen_parent_v1",
        "record_complete": record.get("status") == "COMPLETE",
        "repeat_count_two": len(repeats) == 2,
        "repeat_rows_valid": all(repeat_checks),
        "exact_repeat_hashes": exact_repeat,
        "repeat_summary_exact": all(summary_exact),
        "repeat_file_hashes_exact": all(repeat_file_hashes),
        "source_file_hashes_exact": source_file_hashes,
        "classification_valid": record.get("base_classification") == expected_classification,
        "base_success_count_exact": record.get("base_success_count") == success_count,
        "candidate_zero": record.get("candidate_execution") == 0,
        "candidate_outcome_zero": record.get("candidate_outcome_read") == 0,
        "automatic_retry_false": record.get("automatic_retry") is False,
        "record_hash_present": record_hash_ok,
        "required_files_present": all(file_checks.values()),
    }
    return all(checks.values()), {
        "parent_id": record.get("parent_id", directory.name),
        "classification": record.get("base_classification"),
        "checks": checks,
        "file_checks": file_checks,
    }


def main() -> int:
    checks: dict[str, bool] = {}
    errors: list[str] = []
    protocol = load_json(PROTOCOL)
    authorization = load_json(AUTHORIZATION)
    static_validation = load_json(VALIDATION)
    progress = load_json(PROGRESS) if PROGRESS.exists() else {}
    completion = load_json(COMPLETION) if COMPLETION.exists() else None
    failure = load_json(FAILURE) if FAILURE.exists() else None

    checks["protocol_frozen_hash"] = protocol.get("protocol_sha256") == sha256_file(BASE_PROTOCOL)
    checks["authorization_self_hash"] = authorization.get("authorization_sha256") == sha256_json(
        {key: value for key, value in authorization.items() if key != "authorization_sha256"}
    )
    checks["protocol_hash_bound"] = authorization.get("protocol_sha256") == sha256_file(BASE_PROTOCOL)
    checks["v5_runner_hash_bound"] = authorization.get("recovery_runner_sha256") == sha256_file(V5_RUNNER)
    checks["v1_runner_hash_preserved"] = authorization.get("runner_sha256") == sha256_file(V1_RUNNER)
    checks["static_validation_pass"] = static_validation.get("status") == "G3_SOURCE_LIBRARY_TASK3_BASE_V5_STATIC_PASS_EXECUTION_READY"
    checks["candidate_forbidden"] = authorization.get("candidate_execution_authorized") is False
    checks["target_outcome_forbidden"] = authorization.get("target_outcome_read_authorized") is False
    checks["automatic_retry_false"] = authorization.get("automatic_retry") is False
    checks["scope_counts_frozen"] = (
        authorization.get("task3_max_rows") == 30
        and authorization.get("task3_repeats_per_parent") == 2
        and authorization.get("stop_after_stable_successes") == 2
    )
    checks["t0_present"] = T0.exists()
    if checks["t0_present"]:
        t0 = load_json(T0)
        checks["t0_ready"] = t0.get("status") == "G3_SOURCE_TASK3_BASE_COLLECTION_READY"
        checks["t0_boundary_zero"] = all(
            t0.get(field) == 0
            for field in ("simulator_resets", "candidate_executions", "candidate_outcome_reads", "target_outcome_fields_read")
        )
    else:
        checks["t0_ready"] = False
        checks["t0_boundary_zero"] = False

    details = []
    for directory in parent_dirs():
        valid, detail = validate_parent(directory)
        detail["valid"] = valid
        details.append(detail)
    checks["parent_records_complete"] = bool(details) and all(detail["valid"] for detail in details)
    stable_successes = [detail["parent_id"] for detail in details if detail.get("classification") == "STABLE_SUCCESS"]
    stable_failures = [detail["parent_id"] for detail in details if detail.get("classification") == "STABLE_FAILURE"]
    checks["progress_parent_count_matches"] = progress.get("completed_parents") == len(details)
    checks["progress_branch_count_matches"] = progress.get("completed_branches") == 2 * len(details)
    checks["progress_boundary_zero"] = all(progress.get(field) == 0 for field in ("candidate_executions", "candidate_outcome_reads", "target_outcome_fields_read"))
    checks["progress_retry_false"] = progress.get("automatic_retry") is False

    terminal_status = "IN_PROGRESS"
    if completion is not None and failure is not None:
        errors.append("completion_and_failure_both_present")
        terminal_status = "FAIL_CLOSED"
    elif completion is not None:
        terminal_status = completion.get("status", "UNKNOWN_COMPLETION")
        checks["completion_counts_match"] = (
            completion.get("screened_parent_count") == len(details)
            and completion.get("base_branch_count") == 2 * len(details)
            and sorted(completion.get("stable_success_parents", [])) == sorted(stable_successes)
            and sorted(completion.get("stable_failure_parents", [])) == sorted(stable_failures)
        )
        checks["completion_boundary_zero"] = all(
            completion.get(field) == 0
            for field in ("candidate_executions", "candidate_outcome_reads", "target_outcome_fields_read")
        )
        checks["completion_hash_exact"] = completion.get("completion_sha256") == sha256_json(
            {key: value for key, value in completion.items() if key != "completion_sha256"}
        )
    elif failure is not None:
        terminal_status = failure.get("status", "FAILURE")
        checks["failure_boundary_zero"] = all(
            failure.get(field) == 0
            for field in ("candidate_executions", "candidate_outcome_reads", "target_outcome_fields_read")
        )
        checks["failure_retry_false"] = failure.get("automatic_retry") is False
    else:
        errors.append("terminal_artifact_not_yet_published")

    gate_a = (
        terminal_status == "G3_SOURCE_TASK3_BASE_COLLECTION_PASS_TWO_STABLE_SUCCESSES"
        and len(stable_successes) >= 2
        and all(checks.get(key, False) for key in checks)
    )
    result = {
        "schema_version": "c3g_g3_source_task3_base_collection_v5_independent_validation_v1",
        "status": "PASS_GATE_A" if gate_a else terminal_status,
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "root": str(OUT.relative_to(ROOT)),
        "checks": checks,
        "passed_check_count": sum(bool(value) for value in checks.values()),
        "check_count": len(checks),
        "parent_count": len(details),
        "stable_success_parents": stable_successes,
        "stable_failure_parents": stable_failures,
        "parent_details": details,
        "gate_a": gate_a,
        "errors": errors,
        "execution_boundary": {
            "simulator_started_by_validator": False,
            "provider_requests_by_validator": 0,
            "candidate_executions_by_validator": 0,
            "target_outcome_fields_read_by_validator": 0,
            "automatic_retry": False,
        },
    }
    atomic_json(RESULT, result)
    print(json.dumps({"status": result["status"], "gate_a": gate_a, "parent_count": len(details), "stable_successes": len(stable_successes), "artifact": str(RESULT)}, sort_keys=True))
    return 0 if gate_a else 2


if __name__ == "__main__":
    raise SystemExit(main())
