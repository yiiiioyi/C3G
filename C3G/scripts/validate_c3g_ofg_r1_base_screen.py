#!/usr/bin/env python3
"""Independently validate a complete OFG-R1 Base-only screen."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode())
    digest.update(array.dtype.str.encode())
    digest.update(array.tobytes())
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-root", required=True)
    args = parser.parse_args()
    run_root = Path(args.run_root).resolve()
    report_path = run_root / "OFG_BASE_SCREEN_INDEPENDENT_VALIDATION.json"
    if report_path.exists():
        raise SystemExit("OFG_BASE_SCREEN_VALIDATION_NOT_FRESH")
    completion = json.loads((run_root / "OFG_BASE_SCREEN_COMPLETION.json").read_text())
    selection = json.loads((run_root / "OFG_TASK_SELECTION_REPORT.json").read_text())
    t0 = json.loads((run_root / "OFG_BASE_SCREEN_T0.json").read_text())
    authorization = json.loads((CONTROL / "OFG_BASE_SCREEN_EXECUTION_AUTHORIZATION.json").read_text())
    records = []
    tree_exact = True
    trajectory_exact = True
    provider_exact = True
    repeat_contract_exact = True
    service_hashes = set()
    for directory in sorted((run_root / "screened_parents").iterdir()):
        if not directory.is_dir() or directory.name.endswith(".tmp"):
            continue
        record_path = directory / "parent_screen_record.json"
        manifest_path = directory / "manifest.json"
        if not record_path.is_file() or not manifest_path.is_file():
            tree_exact = False
            continue
        record = json.loads(record_path.read_text())
        records.append(record)
        repeat_files = sorted(directory.glob("base_repeat_*_summary.json"))
        repeat_contract_exact = repeat_contract_exact and len(repeat_files) == 2
        for repeat in record.get("base_repeats", []):
            index = repeat["repeat_id"]
            trajectory_path = directory / f"base_repeat_{index}_trajectory.npz"
            provider_path = directory / f"base_repeat_{index}_provider_rows.json"
            summary_path = directory / f"base_repeat_{index}_summary.json"
            if not all(path.is_file() for path in (trajectory_path, provider_path, summary_path)):
                tree_exact = False
                continue
            with np.load(trajectory_path, allow_pickle=False) as values:
                actions = np.asarray(values["actions"])
                states = np.asarray(values["states"])
            trajectory_exact = trajectory_exact and (
                ahash(actions) == repeat["action_sequence_sha256"]
                and ahash(states) == repeat["state_trajectory_sha256"]
                and sha256_file(trajectory_path) == repeat["trajectory_file_sha256"]
            )
            providers = json.loads(provider_path.read_text())
            provider_exact = provider_exact and len(providers) == repeat["provider_requests"] and all(
                row.get("identity_sha256") == authorization["expected_service_identity_sha256"]
                and row.get("request_id_echo_exact") is True
                and row.get("observation_hash_echo_exact") is True
                and row.get("environment_action_in_valid_range") is True
                for row in providers
            )
            service_hashes.update(row.get("identity_sha256") for row in providers)
        repeat_contract_exact = repeat_contract_exact and len(record.get("base_repeats", [])) == 2
        repeat_contract_exact = repeat_contract_exact and record.get("base_success_count") in {0, 1, 2}
        expected_class = "STABLE_SUCCESS" if record.get("base_success_count") == 2 else "STABLE_FAILURE" if record.get("base_success_count") == 0 else "UNSTABLE"
        repeat_contract_exact = repeat_contract_exact and record.get("base_classification") == expected_class

    by_parent = {row["parent_id"]: row for row in records}
    selected_parent_ids = []
    per_task_exact = True
    for task_id in selection.get("selected_task_ids", []):
        result = selection["task_results"][task_id]
        failures = result["selected_stable_failure_parents"]
        successes = result["selected_stable_success_parents"]
        selected_parent_ids.extend(failures + successes)
        per_task_exact = per_task_exact and (
            result.get("eligible") is True
            and len(failures) == 6
            and len(successes) == 2
            and all(by_parent[parent]["base_classification"] == "STABLE_FAILURE" for parent in failures)
            and all(by_parent[parent]["base_classification"] == "STABLE_SUCCESS" for parent in successes)
        )
    counts_exact = (
        completion.get("screened_parent_count") == len(records)
        and completion.get("base_branch_count") == 2 * len(records)
        and completion.get("selected_parent_count") == len(selected_parent_ids) == 32
        and len(set(selected_parent_ids)) == 32
        and completion.get("selected_task_count") == len(selection.get("selected_task_ids", [])) == 4
    )
    recomputed_steps = sum(repeat["environment_steps"] for row in records for repeat in row["base_repeats"])
    recomputed_requests = 3 + sum(repeat["provider_requests"] for row in records for repeat in row["base_repeats"])
    coverage = selection.get("selected_coverage", {})
    checks = {
        "completion_status_exact": completion.get("status") == "OFG_BASE_SCREEN_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "selection_route_pass": selection.get("status") == "OFG_BASE_SCREEN_PASS_FOUR_TASKS_T2_AUTHORIZED",
        "no_infrastructure_failure_artifact": not (run_root / "OFG_BASE_SCREEN_INFRASTRUCTURE_FAILURE.json").exists(),
        "t0_preflight_pass": t0.get("status") == "OFG_BASE_SCREEN_EXECUTION_READY" and all(t0.get("checks", {}).values()),
        "parent_tree_exact": tree_exact,
        "trajectory_hashes_exact": trajectory_exact,
        "provider_rows_exact": provider_exact and service_hashes == {authorization["expected_service_identity_sha256"]},
        "two_repeat_contract_exact": repeat_contract_exact,
        "four_tasks_32_selected_parents": counts_exact,
        "per_task_6_failure_2_success": per_task_exact,
        "selected_coverage_exact": len(coverage.get("suites", [])) >= 2 and len(coverage.get("target_object_types", [])) >= 3 and len(coverage.get("target_relations", [])) >= 2,
        "counter_recomputation_exact": completion.get("simulator_resets") == len(records) and completion.get("env_steps") == recomputed_steps and completion.get("provider_requests") == recomputed_requests,
        "zero_candidate_and_formal": completion.get("candidate_executions") == 0 and completion.get("candidate_outcome_reads") == 0 and completion.get("formal_branches") == 0,
        "no_action_rejection": completion.get("action_rejections") == 0 and all(row.get("action_rejection") is False for row in records),
        "automatic_retry_false": completion.get("automatic_retry") is False and selection.get("automatic_retry") is False,
        "selection_report_hash_exact": completion.get("task_selection_report_sha256") == sha256_file(run_root / "OFG_TASK_SELECTION_REPORT.json"),
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_ofg_r1_base_screen_independent_validation_v1",
        "status": "OFG_BASE_SCREEN_INDEPENDENT_VALIDATION_PASS_T2_AUTHORIZED" if passed == len(checks) else "OFG_BASE_SCREEN_INDEPENDENT_VALIDATION_FAIL_CLOSED",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_runner": False,
        "screened_parent_count": len(records),
        "base_branch_count": 2 * len(records),
        "selected_task_count": len(selection.get("selected_task_ids", [])),
        "selected_parent_count": len(selected_parent_ids),
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "candidate_outcome_reads": len(records) * 2,
        "formal_branches": 0,
    }
    atomic_json(report_path, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
