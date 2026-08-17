#!/usr/bin/env python3
"""Independent BT0-S1 validator; does not import the audited experiment runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_PRIVILEGED_DEPENDENCY_AUDIT.json"
BRANCH_ROWS = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
OUT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_PRIVILEGED_DEPENDENCY_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    audit = json.loads(AUDIT.read_text())
    rows = []
    raw_digest = hashlib.sha256()
    with BRANCH_ROWS.open() as handle:
        for line in handle:
            raw_digest.update(line.encode())
            if line.strip():
                payload = json.loads(line)
                rows.append({
                    "candidate_index": int(payload["candidate_index"]),
                    "object": int(payload.get("action_path_object_pose_reads") or 0),
                    "graph": int(payload.get("action_path_graph_target_reads") or 0),
                })
    checks = {
        "audit_exists": AUDIT.is_file(),
        "audit_schema": audit.get("schema_version") == "c3g_bt0_privileged_dependency_audit_v1",
        "audit_reports_no_outcome_reads": audit.get("outcome_fields_read") == 0,
        "branch_hash_exact": audit.get("branch_rows_sha256") == raw_digest.hexdigest(),
        "row_count_exact": len(rows) == 1296,
        "candidate2_count_exact": sum(row["candidate_index"] == 2 for row in rows) == 162,
        "candidate2_object_reads_exact": sum(row["candidate_index"] == 2 and row["object"] > 0 for row in rows) == 162,
        "candidate2_graph_reads_exact": sum(row["candidate_index"] == 2 and row["graph"] > 0 for row in rows) == 162,
        "nonbase_object_reads_exact": sum(row["candidate_index"] != 0 and row["object"] > 0 for row in rows) == 1134,
        "classification_exact": audit.get("classification") == "PRIVILEGED_DEVELOPMENT_UPPER_BOUND",
        "no_runtime_execution": audit.get("simulator_started") == 0 and audit.get("provider_requests") == 0 and audit.get("candidate_executions") == 0,
    }
    result = {
        "schema_version": "c3g_bt0_privileged_dependency_independent_validation_v1",
        "task_id": "C3G-BT0-S1-PRIVILEGED-DEPENDENCY-AUDIT-INDEPENDENT-20260807-01",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "audit_sha256": sha256_file(AUDIT),
        "branch_rows_sha256": raw_digest.hexdigest(),
        "outcome_fields_read": 0,
        "runner_imported": False,
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
    }
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    result["artifact_sha256"] = sha256_file(OUT)
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"path": str(OUT), "sha256": result["artifact_sha256"], "status": result["status"], "checks": checks}, indent=2))


if __name__ == "__main__":
    main()
