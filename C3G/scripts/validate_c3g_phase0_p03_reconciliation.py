#!/usr/bin/env python3
"""Independent validator for P0-3 reconciliation; does not import the audit runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "outputs/c3g_phase0_followup_v1/P0_3_RECONCILIATION_AUDIT.json"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_3_RECONCILIATION_INDEPENDENT_VALIDATION.json"
EXPECTED = {"CONTACT_ORDER": False, "DEPTH_OFFSET": True, "WRIST_ORIENTATION_OFFSET": True, "LATERAL_OFFSET": True, "TOP_GRASP_APPROACH": False, "SIDE_CONTACT": False, "SOURCE_SUPPORT_CHANGE": False, "GOAL_SUPPORT_CHANGE": False}


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> int:
    report = json.loads(REPORT.read_text())
    rows = report.get("classes", [])
    by_id = {row.get("class_id"): row for row in rows}
    checks = {
        "report_schema": report.get("schema_version") == "c3g_phase0_p03_reconciliation_v1",
        "exactly_eight_classes": len(rows) == 8 and set(by_id) == set(EXPECTED),
        "matrix_has_three_axes": all(all(key in row for key in ("producer_exists", "semantic_consumer_exists", "runtime_witness_exists")) for row in rows),
        "eligibility_matches_frozen_rule": all(row.get("g3b_eligible") == (row.get("producer_exists") and row.get("semantic_consumer_exists") and row.get("runtime_witness_exists")) for row in rows),
        "expected_class_decisions": all(by_id[class_id].get("g3b_eligible") == expected for class_id, expected in EXPECTED.items()),
        "contact_order_hash_distinction_absent": by_id["CONTACT_ORDER"].get("class_specific_hash_distinction") is False,
        "contact_order_generic_witness_retained": by_id["CONTACT_ORDER"].get("generic_controller_consumer_witness") is True,
        "zero_execution_boundary": report.get("simulator_started") is False and report.get("provider_requests") == 0 and report.get("candidate_executions") == 0 and report.get("target_outcome_reads") == 0,
        "no_new_authorization": report.get("reconciliation", {}).get("new_science_execution_authorized") is False,
        "report_hash": report.get("report_sha256") == digest({key: value for key, value in report.items() if key != "report_sha256"}),
    }
    result = {"schema_version": "c3g_phase0_p03_reconciliation_independent_validation_v1", "status": "PASS" if all(checks.values()) else "FAIL", "independent": True, "runner_imported": False, "checks": checks, "validated_report": str(REPORT.relative_to(ROOT))}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
