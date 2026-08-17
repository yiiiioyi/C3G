#!/usr/bin/env python3
"""Lock the P1-T5 R0 failure evidence without reading scientific outcomes."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_v3_k8_execution"
OUTPUT = P1 / "P1_T5_R0_T0_FAILURE_EVIDENCE_LOCK.json"


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_R0_T0_NOT_FRESH")
    paths = {
        "formal_execution_status": P1 / "P1_T5_V3_K8_FORMAL_EXECUTION_STATUS.json",
        "infrastructure_block_validation": P1
        / "P1_T5_V3_K8_INFRASTRUCTURE_BLOCK_INDEPENDENT_VALIDATION.json",
        "failure_lock": EXEC / "P1_T5_V3_FAILURE_LOCK.json",
        "original_execution_t0": P1 / "P1_T5_V3_K8_EXECUTION_T0.json",
        "formal_protocol": P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json",
        "execution_order": P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl",
        "formal_runner": ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py",
        "v3_inventory": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
        "d4_t4_report": P1
        / "p1_t4_d4_t4_final_validation_v1/P1_T4_D4_T4_FINAL_REPORT.json",
        "d4_t4_parent_rows": P1
        / "p1_t4_d4_t4_final_validation_v1/P1_T4_D4_T4_PARENT_SUMMARIES.jsonl",
        "d4_t4_validation": P1
        / "p1_t4_d4_t4_final_validation_v1/P1_T4_D4_T4_INDEPENDENT_VALIDATION.json",
        "d4_completion_audit": P1 / "P1_T4_D4_FINAL_COMPLETION_AUDIT.json",
        "d4_applied_vector_source": ROOT
        / "scripts/run_c3g_p1_t4_d4_bounded_bisection.py",
    }
    failure = json.loads(paths["failure_lock"].read_text())
    status = json.loads(paths["formal_execution_status"].read_text())
    failed_dirs = list((EXEC / "branches").rglob("*.tmp.failed"))
    complete_manifests = list((EXEC / "branches").rglob("branch_manifest.json"))
    checks = {
        "all_evidence_present": all(path.is_file() for path in paths.values()),
        "blocked_status_independently_passed": status["status"]
        == "P1_T5_V3_K8_INFRASTRUCTURE_BLOCKED"
        and json.loads(paths["infrastructure_block_validation"].read_text())[
            "status"
        ]
        == "PASS",
        "zero_complete_branches": failure["completed_prefix_branches"] == 0
        and not complete_manifests,
        "failed_coordinate_exact": status["failure_coordinate"]["parent_id"]
        == "P1D4R-16"
        and status["failure_coordinate"]["candidate_id"] == 5
        and status["failure_coordinate"]["repeat_id"] == 0,
        "execution_zeros": status["counters"]["formal_branches_completed"] == 0
        and status["counters"]["formal_candidate_steps"] == 0
        and status["counters"]["provider_inference_requests"] == 0
        and status["counters"]["k8_outcomes_read_for_recovery"] == 0
        and status["counters"]["automatic_retries"] == 0,
        "incomplete_preserved": len(failed_dirs) == 1,
    }
    payload = {
        "schema_version": "c3g_p1_t5_r0_t0_failure_evidence_lock_v1",
        "status": "P1_T5_R0_FAILURE_EVIDENCE_LOCKED"
        if all(checks.values())
        else "P1_T5_R0_FAILURE_EVIDENCE_LOCK_FAIL",
        "root_cause_target": "PERTURBATION_VECTOR_RECONSTRUCTION_CONTRACT_MISMATCH",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "failed_coordinate": {
            "parent_id": "P1D4R-16",
            "candidate_id": 5,
            "repeat_id": 0,
        },
        "incomplete_branch_permanently_excluded": True,
        "incomplete_branch_path": str(failed_dirs[0]) if failed_dirs else None,
        "formal_completed_branches": 0,
        "candidate_execution": 0,
        "provider_inference_requests": 0,
        "outcomes_read": 0,
        "automatic_retries": 0,
        "source_sha256": {name: sha256_file(path) for name, path in paths.items()},
    }
    payload["lock_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    if not all(checks.values()):
        raise SystemExit("P1_T5_R0_T0_LOCK_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
