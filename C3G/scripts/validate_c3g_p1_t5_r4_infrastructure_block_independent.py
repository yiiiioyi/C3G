#!/usr/bin/env python3
"""Independent validation of the R4 infrastructure hard stop."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_r3_full_432_restart_execution"
OUTPUT = P1 / "P1_T5_R4_INFRASTRUCTURE_BLOCK_INDEPENDENT_VALIDATION.json"


def main() -> None:
    if OUTPUT.exists():
        raise SystemExit("R4_INFRASTRUCTURE_VALIDATION_NOT_FRESH")
    status_path = P1 / "P1_T5_R4_FORMAL_EXECUTION_STATUS.json"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    failure_path = EXEC / "P1_T5_V3_FAILURE_LOCK.json"
    failure = json.loads(failure_path.read_text(encoding="utf-8"))
    manifests = list((EXEC / "branches").rglob("branch_manifest.json"))
    summaries = list((EXEC / "branches").rglob("branch_summary.json"))
    temporaries = list((EXEC / "branches").rglob("*.tmp.failed"))
    forbidden_downstream = [
        P1 / "P1_T5_R4_COMPLETION_INDEPENDENT_VALIDATION.json",
        P1 / "P1_T5_R4_REALIZED_EQUIVALENCE_AND_KEFF_AUDIT.json",
        P1 / "P1_T5_R4_FROZEN_METRICS.json",
        P1 / "P1_T5_R4_FROZEN_SCIENTIFIC_ROUTE.json",
        P1 / "P1_T5_R4_POST_PUBLICATION_AUDIT.json",
    ]
    order_first = json.loads(
        (P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()[0]
    )
    checks = {
        "status_self_hash_exact": status["status_sha256"]
        == sha256_json(
            {key: value for key, value in status.items() if key != "status_sha256"}
        ),
        "failure_lock_self_hash_exact": failure["failure_sha256"]
        == sha256_json(
            {
                key: value
                for key, value in failure.items()
                if key != "failure_sha256"
            }
        ),
        "failure_class_exact": status["failure_class"]
        == "simulator_dependency_unavailable"
        and status["failure_error_type"] == "ModuleNotFoundError"
        and status["failure_message"] == "No module named 'libero'",
        "first_coordinate_exact": status["failure_coordinate"] == order_first
        and order_first["execution_index"] == 0,
        "complete_prefix_zero": status["complete_formal_prefix"] == 0
        and len(manifests) == len(summaries) == 0,
        "incomplete_preserved_excluded": len(temporaries) == 1
        and status["incomplete_branch_path"]
        == str(temporaries[0].relative_to(REPO))
        and status["incomplete_preserved_and_excluded"] is True,
        "no_simulator_or_step_execution": status["simulator_instances_created"]
        == status["env_steps"]
        == 0,
        "no_candidate_or_provider_execution": status[
            "formal_provider_inferences"
        ]
        == status["formal_candidate_executions"]
        == 0,
        "zero_reuse_and_old_reads": all(
            status[key] == 0
            for key in (
                "old_result_reads",
                "historical_reuse",
                "r1_prefix_reuse",
                "r1_incomplete_reuse",
                "historical_72_reuse",
            )
        ),
        "automatic_retry_false": status["automatic_retry"] is False
        and failure["automatic_retry"] is False,
        "no_completion_metrics_or_route": not any(
            path.exists() for path in forbidden_downstream
        )
        and status["completion_validation_generated"] is False
        and status["metrics_generated"] is False
        and status["scientific_route_published"] is False,
        "new_authorization_required": status[
            "new_explicit_recovery_authorization_required"
        ]
        is True,
        "source_hashes_exact": all(
            (REPO / path).is_file() and sha256_file(REPO / path) == digest
            for path, digest in (
                (
                    "outputs/c3g_p1_task_perturbation_feasibility_v1/"
                    "p1_t5_r3_full_432_restart_execution/P1_T5_V3_FAILURE_LOCK.json",
                    status["source_sha256"]["failure_lock"],
                ),
                (
                    "outputs/c3g_p1_task_perturbation_feasibility_v1/"
                    "P1_T5_R4_FULL_432_EXECUTION_T0.json",
                    status["source_sha256"]["t0"],
                ),
            )
        ),
    }
    failed = [name for name, passed in checks.items() if not passed]
    report = {
        "schema_version": "c3g_p1_t5_r4_infrastructure_validation_v1",
        "status": "PASS" if not failed else "FAIL",
        "checks": checks,
        "checks_total": len(checks),
        "checks_passed": sum(checks.values()),
        "failed_checks": failed,
        "validated_status": status["status"],
        "formal_prefix": 0,
        "formal_target": 432,
        "automatic_retry": False,
        "metrics_or_route_permitted": False,
        "source_sha256": {
            "status": sha256_file(status_path),
            "failure_lock": sha256_file(failure_path),
        },
    }
    report["validation_sha256"] = sha256_json(report)
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    if failed:
        raise SystemExit(f"R4 infrastructure validation failed: {failed}")


if __name__ == "__main__":
    main()
