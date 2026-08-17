#!/usr/bin/env python3
"""Independent validator for P0-2; intentionally does not import its runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "outputs/c3g_phase0_followup_v1/P0_2_PRIVILEGED_DEPENDENCY_AUDIT.json"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_2_PRIVILEGED_DEPENDENCY_INDEPENDENT_VALIDATION.json"


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> int:
    report = json.loads(REPORT.read_text())
    arms = report.get("arms_c1_to_c7", [])
    checks = {
        "schema": report.get("schema_version") == "c3g_phase0_p02_privileged_dependency_v1",
        "exact_c1_to_c7": [row.get("candidate_index") for row in arms] == list(range(1, 8)),
        "all_runtime_privileged": all(row.get("classification") == "RUNTIME_PRIVILEGED" for row in arms),
        "all_arms_have_full_telemetry": all(row.get("branch_rows") == 162 and row.get("object_pose_reads_min_max", [0])[0] > 0 and row.get("graph_target_reads_min_max", [0])[0] > 0 for row in arms),
        "source_patterns": report.get("source_checks", {}).get("direct_sim_object_lookup") is True and report.get("source_checks", {}).get("direct_sim_quaternion_lookup") is True and report.get("source_checks", {}).get("privileged_pose_telemetry") is True,
        "upper_bound_classification": report.get("main_result_classification") == "PRIVILEGED_DEVELOPMENT_UPPER_BOUND",
        "zero_execution_boundary": report.get("simulator_started") is False and report.get("provider_requests") == 0 and report.get("candidate_executions") == 0 and report.get("target_outcome_reads") == 0,
        "report_hash": report.get("report_sha256") == digest({key: value for key, value in report.items() if key != "report_sha256"}),
    }
    value = {"schema_version": "c3g_phase0_p02_privileged_dependency_independent_validation_v1", "status": "PASS" if all(checks.values()) else "FAIL", "independent": True, "runner_imported": False, "checks": checks, "validated_report": str(REPORT.relative_to(ROOT))}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))
    return 0 if value["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
