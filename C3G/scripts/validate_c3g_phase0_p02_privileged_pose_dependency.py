#!/usr/bin/env python3
"""Independent P0-2 validator; it does not import the audit or experiment runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "outputs/c3g_phase0_followup_v1/P0_2_PRIVILEGED_POSE_DEPENDENCY_AUDIT.json"
TARGET = ROOT / "outputs/c3g_phase0_followup_v1/P0_2_PRIVILEGED_POSE_DEPENDENCY_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    if TARGET.exists():
        raise SystemExit("P0_2_VALIDATION_NOT_FRESH")
    if not AUDIT.is_file():
        raise SystemExit("P0_2_AUDIT_MISSING")
    audit = json.loads(AUDIT.read_text())
    source_checks = audit.get("source_files", [])
    current_sources = []
    for item in source_checks:
        path = ROOT / item["path"]
        current_sources.append(path.is_file() and sha256_file(path) == item.get("current_sha256"))
    branch = ROOT / audit.get("branch_rows_path", "")
    checks = {
        "audit_schema": audit.get("schema_version") == "c3g_phase0_p02_privileged_pose_dependency_audit_v1",
        "audit_status": audit.get("status") == "P0_2_PRIVILEGED_DEPENDENCY_CONFIRMED_DEVELOPMENT_ONLY",
        "audit_self_hash_present": bool(audit.get("artifact_sha256")),
        "source_hashes_current": bool(current_sources) and all(current_sources),
        "branch_hash_current": branch.is_file() and sha256_file(branch) == audit.get("branch_rows_sha256"),
        "zero_execution": audit.get("simulator_started") == 0 and audit.get("provider_requests") == 0 and audit.get("candidate_executions") == 0,
        "zero_outcome_read": audit.get("outcome_fields_read") == 0,
        "no_retry": audit.get("automatic_retry") is False,
        "runner_not_imported": audit.get("runner_imported") is False,
        "development_boundary": audit.get("classification") == "PRIVILEGED_DEVELOPMENT_UPPER_BOUND_ONLY",
    }
    result = {
        "schema_version": "c3g_phase0_p02_privileged_pose_dependency_validation_v1",
        "task_id": "C3G-P0-2-PRIVILEGED-POSE-DEPENDENCY-INDEPENDENT-20260807-01",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "audit_sha256": sha256_file(AUDIT),
        "runner_imported": False,
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "outcome_fields_read": 0,
        "automatic_retry": False,
    }
    TARGET.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    result["artifact_sha256"] = sha256_file(TARGET)
    TARGET.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
