#!/usr/bin/env python3
"""Final cross-stage D4 completion audit without reading K8 outcomes."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T4_D4_FINAL_COMPLETION_AUDIT.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_FINAL_AUDIT_NOT_FRESH")
    paths = {
        "t0": P1 / "P1_T4_D4_T0_EVIDENCE_LOCK.json",
        "t0_validation": P1 / "P1_T4_D4_T0_INDEPENDENT_VALIDATION.json",
        "t1_attempt1_failure": P1 / "P1_T4_D4_T1_ATTEMPT1_FAILURE_LOCK.json",
        "t1_attempt1_failure_validation": P1
        / "P1_T4_D4_T1_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json",
        "t1_attempt2_t0": P1 / "P1_T4_D4_T1_ATTEMPT2_EXECUTION_T0.json",
        "t1_attempt2_t0_validation": P1
        / "P1_T4_D4_T1_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
        "t1_report": P1
        / "p1_t4_d4_range_map_attempt_2"
        / "P1_T4_D4_T1_RANGE_MAP_REPORT.json",
        "t2_validation": P1
        / "p1_t4_d4_t2_independent_range_map_v1"
        / "P1_T4_D4_T2_INDEPENDENT_VALIDATION.json",
        "t3_protocol": P1 / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL.json",
        "t3_protocol_validation": P1
        / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL_VALIDATION.json",
        "t3_report": P1
        / "p1_t4_d4_t3_bounded_bisection_v1"
        / "P1_T4_D4_T3_BISECTION_REPORT.json",
        "t3_validation": P1
        / "p1_t4_d4_t3_bounded_bisection_v1"
        / "P1_T4_D4_T3_INDEPENDENT_VALIDATION.json",
        "t4_t0": P1 / "P1_T4_D4_T4_EXECUTION_T0.json",
        "t4_t0_validation": P1
        / "P1_T4_D4_T4_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
        "t4_report": P1
        / "p1_t4_d4_t4_final_validation_v1"
        / "P1_T4_D4_T4_FINAL_REPORT.json",
        "t4_validation": P1
        / "p1_t4_d4_t4_final_validation_v1"
        / "P1_T4_D4_T4_INDEPENDENT_VALIDATION.json",
        "freeze": P1 / "P1_PERTURBATION_RANGE_FROZEN.json",
        "inventory_v3": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
        "attempt2_negative_audit": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_STOP_AUDIT.json",
    }
    data = {name: load(path) for name, path in paths.items() if path.suffix == ".json"}
    branches = list((P1 / "p1_t4_execution" / "branches").rglob("branch_manifest.json"))
    p1p02 = (
        P1
        / "p1_t4_dynamic_stability_preflight_attempt_2"
        / "parents"
        / "P1P-02"
    )
    p1p03_temp = (
        P1
        / "p1_t4_dynamic_stability_preflight_attempt_2"
        / "parents"
        / ".P1P-03.attempt2.tmp"
    )
    checks = {
        "all_artifacts_present": all(path.is_file() for path in paths.values()),
        "t0_validated": data["t0_validation"]["status"] == "PASS",
        "attempt1_failure_preserved_validated": data[
            "t1_attempt1_failure_validation"
        ]["status"]
        == "PASS",
        "t1_attempt2_t0_validated": data["t1_attempt2_t0_validation"]["status"]
        == "PASS",
        "t1_complete_15x3x60": data["t1_report"]["parents"] == 15
        and data["t1_report"]["env_steps"] == 2700
        and data["t1_report"]["continued_after_unstable"],
        "t2_complete_independent_map": data["t2_validation"]["status"] == "PASS"
        and data["t2_validation"]["raw_passive_steps"] == 3240
        and data["t2_validation"]["dynamically_stable"] == 16
        and data["t2_validation"]["dynamically_unstable"] == 2,
        "t3_validated": data["t3_protocol_validation"]["status"] == "PASS"
        and data["t3_validation"]["status"] == "PASS"
        and data["t3_report"]["probes"] == 8
        and data["t3_report"]["env_steps"] == 1440,
        "t4_validated_18x3x60": data["t4_t0_validation"]["status"] == "PASS"
        and data["t4_validation"]["status"] == "PASS"
        and data["t4_validation"]["stable_parents"] == 18
        and data["t4_validation"]["raw_passive_steps"] == 3240,
        "freeze_route_exact": data["freeze"]["status"]
        == data["t4_report"]["status"]
        == data["t4_validation"]["published_route"]
        == "P1_PERTURBATION_RANGE_FROZEN",
        "historical_k8_72_preserved": len(branches) == 72,
        "negative_evidence_preserved": p1p02.is_dir()
        and data["attempt2_negative_audit"]["parent_metrics"]["P1P-02"]["pass"]
        is False,
        "temporary_evidence_preserved": p1p03_temp.is_dir(),
        "zero_policy_candidate_k8": data["t1_report"]["provider_requests"] == 0
        and data["t1_report"]["candidate_execution"] == 0
        and data["t1_report"]["formal_k8_execution"] == 0
        and data["t3_report"]["provider_requests"] == 0
        and data["t3_report"]["candidate_execution"] == 0
        and data["t3_report"]["formal_k8_execution"] == 0
        and data["t4_report"]["provider_requests"] == 0
        and data["t4_report"]["candidate_execution"] == 0
        and data["t4_report"]["formal_k8_execution"] == 0
        and not data["t4_report"]["formal_k8_started"],
        "no_automatic_retry": data["t1_attempt1_failure"]["counters"][
            "automatic_retries"
        ]
        == 0
        and not data["t1_report"]["automatic_retry"]
        and not data["t3_report"]["automatic_retry"]
        and not data["t4_report"]["automatic_retry"],
    }
    passed = sum(checks.values())
    audit = {
        "schema_version": "c3g_p1_t4_d4_final_completion_audit_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-FINAL",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "published_route": (
            "P1_PERTURBATION_RANGE_FROZEN"
            if passed == len(checks)
            else "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED"
        ),
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "execution_accounting": {
            "d4_new_simulator_resets": 42,
            "d4_new_passive_env_steps": 7380,
            "t1_attempt1_env_steps": 0,
            "t1_attempt2_env_steps": 2700,
            "t3_env_steps": 1440,
            "t4_env_steps": 3240,
            "provider_requests": 0,
            "candidate_execution": 0,
            "formal_k8_execution": 0,
            "k8_outcome_fields_read": 0,
            "automatic_retries": 0,
        },
        "final_ranges_m": {
            "object_translation": {
                "mild": 0.0024609375,
                "medium": 0.00328125,
                "severe": 0.00625,
            },
            "source_support_translation": {
                "mild": 0.01,
                "medium": 0.02,
                "severe": 0.03,
            },
            "goal_support_translation": {
                "mild": 0.01,
                "medium": 0.02,
                "severe": 0.03,
            },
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
                "route": audit["published_route"],
            }
        )
    )
    return 0 if audit["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
