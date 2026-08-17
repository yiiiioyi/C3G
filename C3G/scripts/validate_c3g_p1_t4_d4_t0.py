#!/usr/bin/env python3
"""Independent D4 T0 validator; does not import the lock or runner."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
LOCK = P1 / "P1_T4_D4_T0_EVIDENCE_LOCK.json"
OUTPUT = P1 / "P1_T4_D4_T0_INDEPENDENT_VALIDATION.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T0_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    branch_root = P1 / "p1_t4_execution" / "branches"
    branches = list(branch_root.rglob("branch_manifest.json"))
    temp = (
        P1
        / "p1_t4_dynamic_stability_preflight_attempt_2"
        / "parents"
        / ".P1P-03.attempt2.tmp"
    )
    source_paths = {
        "original_inventory": P1 / "P1_T0_PARENT_INVENTORY.jsonl",
        "attempt1_failure_lock": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_LOCK.json",
        "attempt1_failure_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json",
        "attempt2_t0": P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json",
        "attempt2_t0_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
        "attempt2_partial_audit": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_STOP_AUDIT.json",
        "attempt2_partial_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_STOP_INDEPENDENT_VALIDATION_V2.json",
        "gate_protocol": P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json",
        "gate_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json",
        "perturbation_implementation": ROOT
        / "c3g/experiments/c3g_p1_perturbation.py",
        "t1_runner": ROOT / "scripts/run_c3g_p1_t4_d4_range_map.py",
    }
    expected_statuses = {
        "P1P-00": {"status": "DYNAMICALLY_STABLE", "pass": True},
        "P1P-01": {"status": "DYNAMICALLY_STABLE", "pass": True},
        "P1P-02": {"status": "DYNAMICALLY_UNSTABLE", "pass": False},
    }
    checks = {
        "self_hash": sha256_json(
            {key: value for key, value in lock.items() if key != "lock_sha256"}
        )
        == lock["lock_sha256"],
        "active_goal": lock["active_goal"] == "P1_DYNAMIC_STABILITY_RANGE_REPAIR",
        "registered_statuses": lock["registered_parent_status"] == expected_statuses,
        "history_counted_without_outcome_parse": len(branches) == 72
        and lock["history_preservation"]["formal_k8_branch_directories_count"] == 72
        and lock["history_preservation"]["formal_k8_branch_outcome_fields_read"] == 0,
        "attempt_history_preserved": lock["history_preservation"]["attempt1_preserved"]
        and lock["history_preservation"]["attempt2_preserved"],
        "p1p03_temp_preserved_excluded": temp.is_dir()
        and lock["history_preservation"]["p1p03_unpublished_temporary_preserved"]
        and not lock["history_preservation"]["p1p03_unpublished_temporary_reuse_allowed"],
        "source_hashes": lock["source_sha256"]
        == {name: sha256_file(path) for name, path in source_paths.items()},
        "t1_contract": lock["t1_contract"]["parent_ids"]
        == [f"P1P-{index:02d}" for index in range(3, 18)]
        and lock["t1_contract"]["parents"] == 15
        and lock["t1_contract"]["repeats_per_parent"] == 3
        and lock["t1_contract"]["passive_steps_per_repeat"] == 60
        and lock["t1_contract"]["environment_action"] == [0, 0, 0, 0, 0, 0, -1]
        and lock["t1_contract"]["continue_after_unstable_parent"]
        and not lock["t1_contract"]["formal_k8_route_publication_allowed"],
        "hard_prohibitions": not any(
            (
                lock["hard_prohibitions"]["formal_k8_resume"],
                lock["hard_prohibitions"]["generator_modification"],
                lock["hard_prohibitions"]["candidate_mapping_modification"],
                lock["hard_prohibitions"]["fraction_modification"],
                lock["hard_prohibitions"]["base_policy_modification"],
                lock["hard_prohibitions"]["calibration_or_locked_access"],
                lock["hard_prohibitions"]["automatic_retry"],
            )
        )
        and sum(
            lock["hard_prohibitions"][key]
            for key in (
                "pi05_calls",
                "provider_requests",
                "candidate_execution",
                "candidate_outcome_reads",
                "k8_outcome_reads",
            )
        )
        == 0,
        "zero_execution": lock["simulator_resets"] == lock["env_steps"] == 0
        and lock["provider_requests"] == lock["candidate_execution"] == 0,
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_d4_t0_independent_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T0-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "provider_requests": 0,
        "candidate_execution": 0,
        "env_steps": 0,
    }
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
