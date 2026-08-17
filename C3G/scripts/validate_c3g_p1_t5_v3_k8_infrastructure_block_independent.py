#!/usr/bin/env python3
"""Independent read-only validation of the formal infrastructure hard stop."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXECUTION = P1 / "p1_t5_v3_k8_execution"
STATUS = P1 / "P1_T5_V3_K8_FORMAL_EXECUTION_STATUS.json"
OUTPUT = P1 / "P1_T5_V3_K8_INFRASTRUCTURE_BLOCK_INDEPENDENT_VALIDATION.json"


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
        raise SystemExit("P1_T5_V3_INFRA_BLOCK_VALIDATION_NOT_FRESH")
    status = json.loads(STATUS.read_text())
    failure_path = EXECUTION / "P1_T5_V3_FAILURE_LOCK.json"
    failure = json.loads(failure_path.read_text())
    failed_dirs = list((EXECUTION / "branches").rglob("*.tmp.failed"))
    manifests = list((EXECUTION / "branches").rglob("branch_manifest.json"))
    summaries = list((EXECUTION / "branches").rglob("branch_summary.json"))
    forbidden_publications = [
        P1 / "P1_T5_V3_K8_FROZEN_METRICS.json",
        P1 / "P1_T5_V3_K8_SCIENTIFIC_ROUTE.json",
        P1 / "P1_T5_V3_K8_COMPLETION_VALIDATION.json",
        EXECUTION / "P1_T5_V3_COMPLETION.json",
        EXECUTION / "P1_T5_V3_FORMAL_BRANCH_ROWS.jsonl",
    ]
    checks = {
        "failure_lock_self_hash": failure["failure_sha256"]
        == sha256_json(
            {key: value for key, value in failure.items() if key != "failure_sha256"}
        ),
        "status_self_hash": status["status_sha256"]
        == sha256_json(
            {key: value for key, value in status.items() if key != "status_sha256"}
        ),
        "unique_blocked_status": status["status"]
        == "P1_T5_V3_K8_INFRASTRUCTURE_BLOCKED"
        and failure["status"] == "P1_T5_V3_FORMAL_INFRASTRUCTURE_BLOCKED",
        "zero_complete_prefix": failure["completed_prefix_branches"]
        == status["completed_prefix_branches"]
        == len(manifests)
        == len(summaries)
        == 0,
        "failed_temporary_preserved": len(failed_dirs) == 1
        and str(failed_dirs[0]) == status["failed_temporary_scene_path"],
        "no_aggregate_or_route": all(not path.exists() for path in forbidden_publications)
        and status["aggregate_generated"] is False
        and status["scientific_route_published"] is False,
        "no_retry": failure["automatic_retry"] is False
        and status["automatic_retry"] is False
        and status["counters"]["automatic_retries"] == 0,
        "no_outcome_recovery_read": failure["outcome_inspection_for_recovery"] is False
        and status["outcome_inspection_for_recovery"] is False
        and status["scientific_outcomes_available"] == 0,
        "restore_failure_exact": failure["error_type"] == "F6R2ExecutionError"
        and failure["error"] == "reconstructed parent identity drift: row 28"
        and status["failure_class"] == "restore_identity_mismatch",
        "recovery_requires_new_authorization": status[
            "recovery_requires_new_explicit_authorization"
        ]
        is True,
        "failure_source_locked": status["source_sha256"]["failure_lock"]
        == sha256_file(failure_path),
    }
    payload = {
        "schema_version": "c3g_p1_t5_v3_infrastructure_block_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "published_status": status["status"],
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "formal_branches_completed": 0,
        "provider_inference_requests": 0,
        "k8_outcomes_read_for_recovery": 0,
        "automatic_retries": 0,
        "source_sha256": {
            "failure_lock": sha256_file(failure_path),
            "execution_status": sha256_file(STATUS),
        },
    }
    payload["validation_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "PASS":
        raise SystemExit("P1_T5_V3_INFRASTRUCTURE_BLOCK_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
