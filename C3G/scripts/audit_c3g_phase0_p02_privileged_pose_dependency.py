#!/usr/bin/env python3
"""Outcome-blind Phase-0 P0-2 audit of privileged pose dependencies.

This audit only reconciles already frozen BT0 evidence.  It does not import or
execute an experiment runner, start a simulator, call the provider, or read a
new target outcome.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_phase0_followup_v1"
BT0_AUDIT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_PRIVILEGED_DEPENDENCY_AUDIT.json"
BT0_VALIDATION = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_PRIVILEGED_DEPENDENCY_INDEPENDENT_VALIDATION.json"
OUTPUT = OUT / "P0_2_PRIVILEGED_POSE_DEPENDENCY_AUDIT.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    if OUTPUT.exists():
        raise SystemExit("P0_2_OUTPUT_NOT_FRESH")
    if not BT0_AUDIT.is_file() or not BT0_VALIDATION.is_file():
        raise SystemExit("P0_2_BT0_EVIDENCE_MISSING")

    bt0 = json.loads(BT0_AUDIT.read_text())
    validation = json.loads(BT0_VALIDATION.read_text())
    source_checks: list[dict[str, Any]] = []
    for item in bt0.get("source_files", []):
        path = ROOT / item["path"]
        source_checks.append(
            {
                "path": item["path"],
                "recorded_sha256": item.get("sha256"),
                "current_sha256": sha256_file(path) if path.is_file() else None,
                "exists": path.is_file(),
            }
        )

    branch_path = ROOT / bt0["branch_rows_path"]
    branch_sha = sha256_file(branch_path) if branch_path.is_file() else None
    checks = {
        "bt0_audit_schema": bt0.get("schema_version") == "c3g_bt0_privileged_dependency_audit_v1",
        "bt0_audit_pass": bt0.get("status") == "PASS_PRIVILEGED_DEPENDENCY_CONFIRMED",
        "bt0_validation_pass": validation.get("status") == "PASS",
        "source_files_exist": all(item["exists"] for item in source_checks),
        "source_hashes_frozen": all(item["recorded_sha256"] == item["current_sha256"] for item in source_checks),
        "branch_file_exists": branch_path.is_file(),
        "branch_hash_frozen": branch_sha == bt0.get("branch_rows_sha256"),
        "zero_new_execution": (
            bt0.get("simulator_started") == 0
            and bt0.get("provider_requests") == 0
            and bt0.get("candidate_executions") == 0
            and bt0.get("outcome_fields_read") == 0
        ),
        "no_automatic_retry": bt0.get("automatic_retry") is False,
        "development_only_boundary": bt0.get("classification") == "PRIVILEGED_DEVELOPMENT_UPPER_BOUND",
    }
    status = "P0_2_PRIVILEGED_DEPENDENCY_CONFIRMED_DEVELOPMENT_ONLY" if all(checks.values()) else "P0_2_FAIL_CLOSED"
    artifact = {
        "schema_version": "c3g_phase0_p02_privileged_pose_dependency_audit_v1",
        "task_id": "C3G-P0-2-PRIVILEGED-POSE-DEPENDENCY-AUDIT-20260807-01",
        "status": status,
        "read_only_reconciliation": True,
        "source_bt0_audit": str(BT0_AUDIT.relative_to(ROOT)),
        "source_bt0_validation": str(BT0_VALIDATION.relative_to(ROOT)),
        "source_bt0_audit_sha256": sha256_file(BT0_AUDIT),
        "source_bt0_validation_sha256": sha256_file(BT0_VALIDATION),
        "source_files": source_checks,
        "branch_rows_path": str(branch_path.relative_to(ROOT)),
        "branch_rows_sha256": branch_sha,
        "checks": checks,
        "classification": "PRIVILEGED_DEVELOPMENT_UPPER_BOUND_ONLY",
        "decision": "Do not treat the historical S4 C2 result as an observation-only or deployable claim; a non-privileged replication remains required before any Phase-1 scientific execution.",
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "outcome_fields_read": 0,
        "automatic_retry": False,
        "runner_imported": False,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    artifact["artifact_sha256"] = sha256_file(OUTPUT)
    OUTPUT.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"path": str(OUTPUT), "status": status, "checks": checks}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
