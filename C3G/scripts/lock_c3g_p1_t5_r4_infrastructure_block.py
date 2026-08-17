#!/usr/bin/env python3
"""Lock the R4 first-coordinate simulator dependency infrastructure block."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_r3_full_432_restart_execution"
OUTPUT = P1 / "P1_T5_R4_FORMAL_EXECUTION_STATUS.json"


def main() -> None:
    if OUTPUT.exists():
        raise SystemExit("R4_INFRASTRUCTURE_STATUS_NOT_FRESH")
    failure_path = EXEC / "P1_T5_V3_FAILURE_LOCK.json"
    failure = json.loads(failure_path.read_text(encoding="utf-8"))
    order_path = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
    first = json.loads(order_path.read_text(encoding="utf-8").splitlines()[0])
    manifests = list((EXEC / "branches").rglob("branch_manifest.json"))
    temporaries = list((EXEC / "branches").rglob("*.tmp.failed"))
    if (
        failure["error_type"] != "ModuleNotFoundError"
        or failure["error"] != "No module named 'libero'"
        or manifests
        or len(temporaries) != 1
    ):
        raise SystemExit("R4_INFRASTRUCTURE_FAILURE_EVIDENCE_MISMATCH")
    status = {
        "schema_version": "c3g_p1_t5_r4_formal_execution_status_v1",
        "status": "P1_T5_R4_FULL_432_INFRASTRUCTURE_BLOCKED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "failure_class": "simulator_dependency_unavailable",
        "failure_error_type": failure["error_type"],
        "failure_message": failure["error"],
        "failure_coordinate": first,
        "complete_formal_prefix": 0,
        "formal_target": 432,
        "complete_manifest_count": 0,
        "incomplete_branch_count": 1,
        "incomplete_branch_path": str(temporaries[0].relative_to(REPO)),
        "incomplete_preserved_and_excluded": True,
        "adapter_reset_invocations": 1,
        "simulator_instances_created": 0,
        "env_steps": 0,
        "formal_provider_inferences": 0,
        "formal_candidate_executions": 0,
        "old_result_reads": 0,
        "historical_reuse": 0,
        "r1_prefix_reuse": 0,
        "r1_incomplete_reuse": 0,
        "historical_72_reuse": 0,
        "automatic_retry": False,
        "completion_validation_generated": False,
        "realized_audit_generated": False,
        "metrics_generated": False,
        "scientific_route_published": False,
        "next_stage_started": False,
        "bounded_preexecution_repairs_exhausted": True,
        "new_explicit_recovery_authorization_required": True,
        "source_sha256": {
            "failure_lock": sha256_file(failure_path),
            "authorization": sha256_file(
                P1 / "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZATION.json"
            ),
            "t0": sha256_file(P1 / "P1_T5_R4_FULL_432_EXECUTION_T0.json"),
            "execution_order": sha256_file(order_path),
            "r4_runner": sha256_file(
                REPO / "scripts/run_c3g_p1_t5_r4_full_432_guarded.py"
            ),
            "preexecution_failure_attempt1": sha256_file(
                P1 / "P1_T5_R4_PREEXECUTION_GATE_FAILURE_ATTEMPT1_LOCK.json"
            ),
            "preexecution_failure_attempt2": sha256_file(
                P1 / "P1_T5_R4_PREEXECUTION_GATE_FAILURE_ATTEMPT2_LOCK.json"
            ),
        },
    }
    status["status_sha256"] = sha256_json(status)
    OUTPUT.write_text(
        json.dumps(status, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
