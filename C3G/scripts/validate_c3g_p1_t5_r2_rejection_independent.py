#!/usr/bin/env python3
"""Independent validator for the R2 rejection and mandatory stop.

This validator does not import the lock builder, reuse auditor, runner, service
diagnosis, or protocol builder. It does not open any branch summary, step row,
provider row, stdout, stderr, or other scientific-outcome-bearing branch file.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def canonical_digest(data: dict, self_key: str) -> str:
    copy = dict(data)
    copy.pop(self_key, None)
    payload = json.dumps(
        copy, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def main() -> None:
    lock_path = ROOT / "P1_T5_R2_T0_R1_FAILURE_EVIDENCE_LOCK.json"
    audit_path = ROOT / "P1_T5_R2_PREFIX_REUSE_AUDIT.json"
    stop_path = ROOT / "P1_T5_R2_STOP_RECORD.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    stop = json.loads(stop_path.read_text(encoding="utf-8"))

    source_hashes_exact = all(
        (REPO / row["path"]).is_file()
        and digest(REPO / row["path"]) == row["sha256"]
        for row in lock["source_evidence"]
    )
    manifest_rows = lock["completed_branch_manifests"]["entries"]
    manifest_hashes_exact = (
        len(manifest_rows) == 65
        and all(
            (REPO / row["path"]).is_file()
            and digest(REPO / row["path"]) == row["sha256"]
            for row in manifest_rows
        )
    )
    incomplete = lock["incomplete_branch_permanent_exclusion"]
    incomplete_path = REPO / incomplete["path"]
    incomplete_hashes_exact = (
        incomplete_path.is_dir()
        and all(
            (REPO / row["path"]).is_file()
            and digest(REPO / row["path"]) == row["sha256"]
            for row in incomplete["files"]
        )
    )
    forbidden_suffix_outputs = [
        ROOT / "P1_T5_R2_PREFIX_REUSE_ROWS.jsonl",
        ROOT / "P1_T5_R2_SERVICE_FAILURE_DIAGNOSIS.json",
        ROOT / "P1_T5_R2_SERVICE_EQUIVALENCE_GATE.json",
        ROOT / "P1_T5_R2_SUFFIX_367_FREEZE.json",
        ROOT / "P1_T5_R2_SUFFIX_EXECUTION_AUTHORIZATION.json",
        ROOT / "P1_T5_R2_RECOVERY_PREPARATION_INDEPENDENT_VALIDATION.json",
    ]
    checks = {
        "t0_lock_self_hash_exact": lock["lock_sha256"]
        == canonical_digest(lock, "lock_sha256"),
        "t0_source_evidence_hashes_exact": source_hashes_exact,
        "completed_manifest_count_65_without_outcome_parse": len(manifest_rows) == 65,
        "completed_manifest_hashes_exact_without_outcome_parse": manifest_hashes_exact,
        "incomplete_directory_preserved": incomplete_path.is_dir(),
        "incomplete_directory_hashes_exact": incomplete_hashes_exact,
        "incomplete_reuse_forbidden": incomplete["reuse_allowed"] is False,
        "incomplete_formal_count_forbidden": incomplete["count_as_formal_evidence"]
        is False,
        "audit_self_hash_exact": audit["audit_sha256"]
        == canonical_digest(audit, "audit_sha256"),
        "audit_rejected": audit["audit_disposition"] == "REJECTED",
        "required_rejection_status_exact": audit["status"]
        == "P1_T5_R2_PREFIX_REUSE_REJECTED_FULL_RESTART_REQUIRED",
        "stage_result_contamination_disclosed": audit["stage_result_exposed"] is True,
        "exact_reuse_not_registered": audit["prefix_exact_reuse_registered"] == 0,
        "suffix_preparation_forbidden": audit["suffix_recovery_preparation_permitted"]
        is False,
        "no_r2_runtime_calls_recorded": all(
            audit[key] == 0
            for key in (
                "simulator_reset_calls",
                "env_step_calls",
                "candidate_continuation_calls",
                "provider_calls",
            )
        ),
        "stop_self_hash_exact": stop["stop_sha256"]
        == canonical_digest(stop, "stop_sha256"),
        "stop_trigger_exact": stop["trigger_status"] == audit["status"],
        "no_suffix_branch_execution_recorded": stop["remaining_suffix_executed"] == 0
        and stop["formal_branch_execution_in_r2"] == 0,
        "no_ready_status_published": stop["t5_ready_status_published"] is False,
        "no_suffix_preparation_artifacts_published": not any(
            path.exists() for path in forbidden_suffix_outputs
        ),
    }
    failed = [name for name, passed in checks.items() if not passed]
    report = {
        "schema_version": "c3g_p1_t5_r2_rejection_independent_validation_v1",
        "status": "PASS" if not failed else "FAIL",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "independent_validator_imported_builder_or_runner": False,
        "branch_outcome_bearing_files_opened_by_validator": 0,
        "checks": checks,
        "check_count": len(checks),
        "pass_count": sum(checks.values()),
        "failed_checks": failed,
        "validated_disposition": audit["status"],
        "ready_awaiting_authorization_status_permitted": False,
    }
    report["validation_sha256"] = canonical_digest(report, "validation_sha256")
    output = ROOT / "P1_T5_R2_REJECTION_INDEPENDENT_VALIDATION.json"
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    if failed:
        raise SystemExit(f"independent validation failed: {failed}")


if __name__ == "__main__":
    main()
