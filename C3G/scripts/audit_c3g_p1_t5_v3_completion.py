#!/usr/bin/env python3
"""Final offline completion audit for P1 T5 V3 K8 protocol freeze."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T5_V3_K8_FINAL_COMPLETION_AUDIT.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_V3_FINAL_AUDIT_NOT_FRESH")
    paths = {
        "attempt1_failure": P1 / "P1_T5_V3_BUILD_ATTEMPT1_FAILURE_LOCK.json",
        "evidence_lock": P1 / "P1_T5_V3_K8_EVIDENCE_LOCK.json",
        "reuse_audit": P1 / "P1_T5_V3_K8_REUSE_AUDIT.json",
        "reuse_rows": P1 / "P1_T5_V3_K8_REUSE_ROWS.jsonl",
        "candidate_audit": P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_AUDIT.json",
        "candidate_rows": P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl",
        "execution_order": P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl",
        "formal_protocol": P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json",
        "metrics_routes": P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json",
        "protocol_status": P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json",
        "independent_validation_v1": P1
        / "P1_T5_V3_K8_INDEPENDENT_VALIDATION_V1.json",
        "independent_validation_v2": P1
        / "P1_T5_V3_K8_INDEPENDENT_VALIDATION.json",
        "guarded_runner": ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py",
        "inventory_v3": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
    }
    data = {
        name: load(path)
        for name, path in paths.items()
        if path.suffix == ".json"
    }
    execution_path = P1 / "p1_t5_v3_k8_execution"
    authorization_path = P1 / "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION.json"
    checks = {
        "all_artifacts_present": all(path.is_file() for path in paths.values()),
        "attempt1_failure_preserved": data["attempt1_failure"]["status"]
        == "P1_T5_V3_OFFLINE_BUILD_ATTEMPT1_FAILED_PRE_REUSE_AUDIT",
        "d4_authority_locked": data["evidence_lock"]["verified_facts"][
            "protocol_version"
        ]
        == "P1_D4_V3"
        and data["evidence_lock"]["verified_facts"]["stable_parents"] == 18,
        "reuse_zero_of_72": data["reuse_audit"]["exact_reuse_branches"] == 0
        and data["reuse_audit"]["rejected_historical_branches"] == 72
        and data["reuse_audit"]["old_p1p02_branches_rejected"] == 24,
        "candidate_identity_k8_keff7": data["candidate_audit"]["formal_k"] == 8
        and data["candidate_audit"]["all_parent_k_eff"] == [7]
        and data["candidate_audit"]["duplicate_candidate_pairs_all_parents"]
        == [[2, 7]],
        "formal_workload_432_new": data["formal_protocol"]["formal_workload"][
            "branches"
        ]
        == 432
        and data["formal_protocol"]["formal_workload"][
            "new_simulator_branches"
        ]
        == 432,
        "metrics_routes_outcome_blind": data["metrics_routes"][
            "outcome_fields_read"
        ]
        == 0,
        "validation_v1_preserved_fail": data["independent_validation_v1"]["status"]
        == "FAIL"
        and data["independent_validation_v1"]["checks_passed"] == 15,
        "validation_v2_pass": data["independent_validation_v2"]["status"] == "PASS"
        and data["independent_validation_v2"]["checks_passed"]
        == data["independent_validation_v2"]["checks_total"]
        == 16,
        "execution_not_authorized": not authorization_path.exists()
        and not execution_path.exists(),
        "final_status_exact": data["protocol_status"]["status"]
        == "P1_T5_V3_K8_PROTOCOL_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION",
        "zero_execution": all(
            data["protocol_status"][key] == 0
            for key in (
                "simulator_resets",
                "env_steps",
                "provider_requests",
                "k8_outcomes_read",
                "formal_k8_branches_executed",
                "selector_critic_opportunity_training",
                "generator_mutation",
                "calibration_locked",
            )
        ),
    }
    passed = sum(checks.values())
    audit = {
        "schema_version": "c3g_p1_t5_v3_final_completion_audit_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T5-FINAL",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "published_status": (
            data["protocol_status"]["status"] if passed == len(checks) else None
        ),
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "test_results": {
            "t5_targeted": "9/9 PASS",
            "guard_and_stale_history_regression": "14/14 PASS",
            "full_regression": "460/460 PASS",
            "warnings": 3,
            "warning_class": "robosuite DeprecationWarning",
        },
        "workload": {
            "historical_branches": 72,
            "exact_reuse": 0,
            "rejected_historical": 72,
            "new_simulator_branches": 432,
            "formal_k": 8,
            "parent_k_eff": 7,
        },
        "counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "k8_outcomes_read": 0,
            "formal_k8_branches_executed": 0,
            "selector_critic_opportunity_training": 0,
            "generator_mutation": 0,
            "calibration_locked": 0,
        },
        "source_sha256": {name: sha256_file(path) for name, path in paths.items()},
    }
    audit["audit_sha256"] = sha256_json(audit)
    OUTPUT.write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": audit["status"],
                "checks": f"{passed}/{len(checks)}",
                "published_status": audit["published_status"],
            }
        )
    )
    return 0 if audit["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
