#!/usr/bin/env python3
"""Independent offline validator for the R0-R2 seven-failure audit."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R1 = P1 / "p1_s3_s6_r0_r1_serialization_recovery_v1"
R2 = P1 / "p1_s3_s6_r0_r2_test_disposal_audit_v1"
S = P1 / "p1_s3_s6_execution_v1"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    t0 = load(R2 / "P1_S3_S6_R0_R2_T0_EVIDENCE_LOCK.json")
    inventory = load(R2 / "P1_S3_S6_R0_R2_SEVEN_FAILURES_INVENTORY.json")
    static = load(R2 / "P1_S3_S6_R0_R2_STATIC_IMPACT_ANALYSIS.json")
    baseline = load(R2 / "P1_S3_S6_R0_R2_BASELINE_AND_AB_AUDIT.json")
    attribution = load(R2 / "P1_S3_S6_R0_R2_FAILURE_ATTRIBUTION.json")
    status = load(R2 / "P1_S3_S6_R0_R2_STATUS.json")
    r1_failure = load(R1 / "P1_S3_S6_R0_R1_TEST_GATE_FAILURE.json")

    original_nodes = r1_failure["full_test_suite"]["failed_tests"]
    inventory_nodes = [row["node_id"] for row in inventory["failures"]]
    attribution_nodes = [row["node_id"] for row in attribution["failures"]]
    allowed = {
        "A. PATCH_INDUCED_REGRESSION",
        "B. PRE_EXISTING_BASELINE_FAILURE",
        "C. STALE_TEST_EXPECTATION",
        "D. ORDER_OR_SHARED_STATE_DEPENDENT",
        "E. ENVIRONMENT_DEPENDENT",
        "F. ARTIFACT_OR_HISTORY_DEPENDENT",
        "G. UNRESOLVED_TEST_FAILURE",
    }
    classifications = [row["classification"] for row in attribution["failures"]]
    dispositions = "\n".join(row["disposition"] for row in attribution["failures"]).lower()
    source_hashes = t0["source_sha256"]
    checks = {
        "t0_pass": t0["status"] == "P1_S3_S6_R0_R2_T0_EVIDENCE_LOCK_PASS",
        "exactly_seven_inventory_rows": len(inventory["failures"]) == 7,
        "node_ids_exact_and_ordered": inventory_nodes == original_nodes,
        "attribution_node_ids_exact": attribution_nodes == original_nodes,
        "one_allowed_classification_each": len(classifications) == 7
        and all(item in allowed for item in classifications),
        "classification_counts_exact": attribution["classification_counts"]
        == {
            "A. PATCH_INDUCED_REGRESSION": 0,
            "B. PRE_EXISTING_BASELINE_FAILURE": 0,
            "C. STALE_TEST_EXPECTATION": 1,
            "D. ORDER_OR_SHARED_STATE_DEPENDENT": 0,
            "E. ENVIRONMENT_DEPENDENT": 4,
            "F. ARTIFACT_OR_HISTORY_DEPENDENT": 2,
            "G. UNRESOLVED_TEST_FAILURE": 0,
        },
        "seven_failures_serializer_unreachable": static["seven_failure_reachability"][
            "reaches_diagnostic_json_value"
        ]
        == 0,
        "ab_not_fabricated": baseline["isolated_ab"]["worktrees_created"] == 0
        and baseline["isolated_ab"]["node_executions"] == 0
        and baseline["isolated_ab"]["prepatch_git_commit"] is None
        and baseline["isolated_ab"]["patched_git_commit"] is None,
        "commit_limitation_declared": "untracked"
        in baseline["isolated_ab"]["reason"].lower(),
        "production_source_unchanged": sha256(
            ROOT / "scripts/diagnose_c3g_p1_s3_s6_r0_closure.py"
        )
        == source_hashes["diagnostic_patched"],
        "failed_tests_unchanged": sha256(
            ROOT / "tests/test_c3g_p1_t5_r0_exact_vector_contract.py"
        )
        == source_hashes["failed_test_file_exact_vector"]
        and sha256(ROOT / "tests/test_c3g_p1_t5_r5_acceptance.py")
        == source_hashes["failed_test_file_r5"]
        and sha256(ROOT / "tests/test_c3g_p1_t5_v3_protocol.py")
        == source_hashes["failed_test_file_v3"],
        "no_test_disposal": attribution["test_disposal"]["tests_exempted"] == 0
        and attribution["test_disposal"]["tests_deleted"] == 0
        and attribution["test_disposal"]["tests_skipped"] == 0
        and attribution["test_disposal"]["tests_xfailed"] == 0
        and not any(word in dispositions for word in ("xfail", "skip", "exempt", "delete")),
        "route_exact": status["status"]
        == "P1_S3_S6_R0_R2_PATCH_NOT_CAUSAL_HISTORICAL_TEST_DEBT_REMEDIATION_REQUIRED"
        == attribution["route"],
        "r1_t1_output_absent": not (
            P1 / "p1_s3_s6_r0_r1_field_inventory_v1"
        ).exists(),
        "formal_s4_files_zero": sum(
            1 for path in (S / "s4_formal_execution").rglob("*") if path.is_file()
        )
        == 0,
        "old_failure_scene_preserved": (
            S / "s4_preflight_attempt1_preserved"
        ).exists(),
        "prohibited_execution_counters_zero": status["physical_probes"] == 0
        and status["r0_t1_inventory_execution"] == 0
        and status["provider_inferences"] == 0
        and status["candidate_executions"] == 0
        and status["outcome_reads"] == 0
        and status["formal_s4"] == "0_OF_1296",
        "no_full_suite_or_cpu_guard_rerun": status["full_test_suite_rerun"] is False
        and status["cpu_guard_rerun"] is False,
    }
    passed = sum(bool(value) for value in checks.values())
    report = {
        "schema_version": "c3g_p1_s3_s6_r0_r2_independent_validation_v1",
        "status": (
            "P1_S3_S6_R0_R2_INDEPENDENT_VALIDATION_PASS"
            if passed == len(checks)
            else "P1_S3_S6_R0_R2_INDEPENDENT_VALIDATION_FAIL"
        ),
        "date": "2026-07-27",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "validator_imports_attribution_implementation": False,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_inferences": 0,
        "candidate_executions": 0,
        "outcome_reads": 0,
        "source_sha256": {
            "t0": sha256(R2 / "P1_S3_S6_R0_R2_T0_EVIDENCE_LOCK.json"),
            "inventory": sha256(
                R2 / "P1_S3_S6_R0_R2_SEVEN_FAILURES_INVENTORY.json"
            ),
            "static_impact": sha256(
                R2 / "P1_S3_S6_R0_R2_STATIC_IMPACT_ANALYSIS.json"
            ),
            "baseline_ab": sha256(
                R2 / "P1_S3_S6_R0_R2_BASELINE_AND_AB_AUDIT.json"
            ),
            "attribution": sha256(
                R2 / "P1_S3_S6_R0_R2_FAILURE_ATTRIBUTION.json"
            ),
            "status": sha256(R2 / "P1_S3_S6_R0_R2_STATUS.json"),
        },
    }
    out = R2 / "P1_S3_S6_R0_R2_INDEPENDENT_VALIDATION.json"
    atomic_json(out, report)
    print(report["status"])
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
