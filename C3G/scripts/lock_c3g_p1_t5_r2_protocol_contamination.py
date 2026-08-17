#!/usr/bin/env python3
"""Lock R1 failure evidence and reject the R2 blind-prefix audit after contamination.

This script deliberately does not parse branch summaries, step rows, provider rows,
or any scientific outcome. Completed branches are represented only by paths and
cryptographic hashes of their branch manifests.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
RUN = ROOT / "p1_t5_v3_k8_recovery_execution"
INCOMPLETE = (
    RUN
    / "branches/oc/row-47/candidate-03"
    / ".repeat-0.c3g-p1-t5-v3.tmp.failed"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(data: object) -> str:
    encoded = json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def write_json(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    evidence = [
        ROOT / "P1_T5_R1_FORMAL_EXECUTION_STATUS.json",
        ROOT / "P1_T5_R1_INFRASTRUCTURE_BLOCK_INDEPENDENT_VALIDATION.json",
        RUN / "P1_T5_V3_FAILURE_LOCK.json",
        ROOT / "P1_T5_R1_SUPERVISOR.log",
        ROOT / "P1_T5_R1_RECOVERY_FORMAL_LAUNCH.log",
        ROOT / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json",
        ROOT / "P1_T5_R1_RECOVERY_EXECUTION_T0.json",
        ROOT / "P1_T5_V3_K8_FORMAL_PROTOCOL.json",
        ROOT / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl",
        ROOT / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json",
        ROOT / "P1_T5_V3_K8_RUNNER_REVISION.json",
        REPO / "scripts/run_c3g_p1_t5_v3_k8_guarded.py",
    ]
    missing = [str(path) for path in evidence if not path.is_file()]
    if missing:
        raise SystemExit(f"missing required R1 evidence: {missing}")

    manifests = sorted((RUN / "branches").glob("**/branch_manifest.json"))
    if len(manifests) != 65:
        raise SystemExit(f"expected 65 completed manifests, found {len(manifests)}")
    if not INCOMPLETE.is_dir():
        raise SystemExit(f"missing preserved incomplete directory: {INCOMPLETE}")

    incomplete_files = sorted(path for path in INCOMPLETE.rglob("*") if path.is_file())
    timestamp = datetime.now(timezone.utc).isoformat()
    lock = {
        "schema_version": "c3g_p1_t5_r2_failure_evidence_lock_v1",
        "status": "P1_T5_R2_R1_FAILURE_EVIDENCE_LOCKED",
        "created_at_utc": timestamp,
        "confirmed": {
            "complete_formal_prefix": 65,
            "formal_target": 432,
            "failed_coordinate": {
                "parent_id": "P1D4R-08",
                "candidate_id": 3,
                "repeat_id": 0,
                "execution_index_zero_based": 65,
            },
            "failure_type": "ExternalPolicyServiceUnavailable",
            "failure_endpoint": "/identity",
            "timeout_seconds": 120.0,
            "historical_reuse": 0,
            "automatic_retry": 0,
            "recovery_outcome_inspection_before_r2": 0,
            "metrics_aggregate_route_published": 0,
        },
        "source_evidence": [
            {
                "path": str(path.relative_to(REPO)),
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
            }
            for path in evidence
        ],
        "completed_branch_manifests": {
            "count": 65,
            "entries": [
                {
                    "path": str(path.relative_to(REPO)),
                    "sha256": sha256_file(path),
                    "size_bytes": path.stat().st_size,
                }
                for path in manifests
            ],
            "scientific_outcome_fields_parsed": 0,
        },
        "incomplete_branch_permanent_exclusion": {
            "path": str(INCOMPLETE.relative_to(REPO)),
            "exists": True,
            "reuse_allowed": False,
            "count_as_formal_evidence": False,
            "delete_or_overwrite_allowed": False,
            "files": [
                {
                    "path": str(path.relative_to(REPO)),
                    "sha256": sha256_file(path),
                    "size_bytes": path.stat().st_size,
                }
                for path in incomplete_files
            ],
        },
    }
    lock["lock_sha256"] = canonical_sha256(lock)
    write_json(ROOT / "P1_T5_R2_T0_R1_FAILURE_EVIDENCE_LOCK.json", lock)

    rejection = {
        "schema_version": "c3g_p1_t5_r2_prefix_reuse_audit_v1",
        "status": "P1_T5_R2_PREFIX_REUSE_REJECTED_FULL_RESTART_REQUIRED",
        "created_at_utc": timestamp,
        "audit_disposition": "REJECTED",
        "reason_code": "OUTCOME_BLINDNESS_PROTOCOL_CONTAMINATION",
        "reason": (
            "A fixed-action-hash discovery command emitted completed-branch "
            "step_rows containing maximum_reached_stage before the T1 auditor ran."
        ),
        "prohibited_field_classes_exposed": ["stage_result"],
        "terminal_success_read": False,
        "rescue_read": False,
        "harm_read": False,
        "stage_result_exposed": True,
        "prefix_exact_reuse_registered": 0,
        "prefix_rows_published": 0,
        "suffix_recovery_preparation_permitted": False,
        "suffix_runner_created": False,
        "suffix_authorization_created": False,
        "simulator_reset_calls": 0,
        "env_step_calls": 0,
        "candidate_continuation_calls": 0,
        "provider_calls": 0,
        "automatic_retry": False,
        "required_next_action": "FULL_432_RESTART_UNDER_A_NEW_BLIND_AUDIT_SESSION",
        "t0_lock_path": str(
            (ROOT / "P1_T5_R2_T0_R1_FAILURE_EVIDENCE_LOCK.json").relative_to(REPO)
        ),
    }
    rejection["audit_sha256"] = canonical_sha256(rejection)
    write_json(ROOT / "P1_T5_R2_PREFIX_REUSE_AUDIT.json", rejection)

    stop = {
        "schema_version": "c3g_p1_t5_r2_stop_record_v1",
        "status": "P1_T5_R2_STOPPED_AFTER_PREFIX_REUSE_REJECTION",
        "created_at_utc": timestamp,
        "trigger_status": rejection["status"],
        "t2_service_diagnosis_executed": False,
        "t3_equivalence_gate_executed": False,
        "t4_suffix_freeze_executed": False,
        "t5_ready_status_published": False,
        "remaining_suffix_executed": 0,
        "formal_branch_execution_in_r2": 0,
        "reason": "R2-T1 requires suffix recovery preparation to stop on any rejection.",
    }
    stop["stop_sha256"] = canonical_sha256(stop)
    write_json(ROOT / "P1_T5_R2_STOP_RECORD.json", stop)


if __name__ == "__main__":
    main()
