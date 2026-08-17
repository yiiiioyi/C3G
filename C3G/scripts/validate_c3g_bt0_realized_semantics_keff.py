#!/usr/bin/env python3
"""Independent validator for BT0-S3 tolerance-aware K_eff lock."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
Q1 = ROOT / "outputs/c3g_post_d1_staged_research_v1/q1_tolerance_diversity_v1/Q1_TOLERANCE_DIVERSITY_REPORT.json"
Q1V = ROOT / "outputs/c3g_post_d1_staged_research_v1/q1_tolerance_diversity_v1/Q1_TOLERANCE_DIVERSITY_INDEPENDENT_VALIDATION.json"
AUDIT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_REALIZED_SEMANTICS_AND_KEFF.json"
OUT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_REALIZED_SEMANTICS_AND_KEFF_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    audit = json.loads(AUDIT.read_text())
    q1 = json.loads(Q1.read_text())
    q1v = json.loads(Q1V.read_text())
    expected = {task: values["primary_physical"]["K_eff"] for task, values in q1["by_task_tolerance"].items()}
    checks = {
        "audit_schema": audit.get("schema_version") == "c3g_bt0_realized_semantics_keff_v1",
        "q1_hash_exact": audit.get("source_report_sha256") == sha256_file(Q1),
        "q1_validation_hash_exact": audit.get("source_validation_sha256") == sha256_file(Q1V),
        "q1_validation_pass": q1v.get("status") == "Q1_TOLERANCE_DIVERSITY_INDEPENDENT_VALIDATION_PASS",
        "q1_status_preserved": q1.get("status") == "Q1_PHYSICAL_TOLERANCE_DIVERSITY_FAIL_EXACT_HASH_OVERSTATES_DIVERSITY",
        "keff_exact": audit.get("tolerance_aware_k_eff_by_task") == expected == {
            "P2T0_SPATIAL_BOWL_TO_PLATE": 3,
            "P2T1_GOAL_BOWL_TO_STOVE": 5,
            "P2T2_GOAL_BOTTLE_TO_RACK": 3,
        },
        "exact_hash_contrast": all(value == 7 for value in audit.get("exact_hash_k_by_task", {}).values()),
        "limitations_preserved": audit.get("limitations_preserved") == q1["limitations"],
        "no_runtime_execution": audit.get("outcome_fields_read") == 0 and audit.get("simulator_started") == 0 and audit.get("provider_requests") == 0 and audit.get("candidate_executions") == 0,
    }
    result = {
        "schema_version": "c3g_bt0_realized_semantics_keff_independent_validation_v1",
        "task_id": "C3G-BT0-S3-REALIZED-SEMANTICS-KEFF-INDEPENDENT-20260807-01",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "audit_sha256": sha256_file(AUDIT),
        "q1_sha256": sha256_file(Q1),
        "q1_validation_sha256": sha256_file(Q1V),
        "runner_imported": False,
        "outcome_fields_read": 0,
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
