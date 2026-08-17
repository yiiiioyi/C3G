#!/usr/bin/env python3
"""Independent validator for P0-6 availability audit; no runner import."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "outputs/c3g_phase0_followup_v1/P0_6_TRAJECTORY_DIVERGENCE_AVAILABILITY_AUDIT.json"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_6_TRAJECTORY_DIVERGENCE_AVAILABILITY_INDEPENDENT_VALIDATION.json"


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> int:
    report = json.loads(REPORT.read_text())
    f5 = report.get("inputs", {}).get("f5_rows", {})
    b2 = report.get("inputs", {}).get("b2_inventory", {})
    checks = {
        "schema": report.get("schema_version") == "c3g_phase0_p06_trajectory_divergence_availability_v1",
        "f5_materialized": f5.get("rows") == 96 and f5.get("step_files") == 96,
        "f5_hash_not_timeseries": f5.get("has_state_vector_timeseries") is False and f5.get("has_post_step_hashes") is True,
        "b2_materialized": b2.get("parents") == 6 and b2.get("passive_repeat_count") == 18,
        "b2_hash_only": b2.get("trajectory_hash_only") is True and b2.get("has_state_vector_timeseries") is False,
        "fail_closed": report.get("status") == "P0_6_TRAJECTORY_CONTRACT_INCOMPLETE_FAIL_CLOSED" and report.get("analysis", {}).get("basin_escape_claim") == "UNRESOLVED",
        "no_execution": report.get("simulator_started") is False and report.get("provider_requests") == 0 and report.get("candidate_executions") == 0 and report.get("new_target_rollouts") == 0,
        "hash": report.get("report_sha256") == digest({key: value for key, value in report.items() if key != "report_sha256"}),
    }
    value = {"schema_version": "c3g_phase0_p06_trajectory_divergence_availability_independent_validation_v1", "status": "PASS" if all(checks.values()) else "FAIL", "independent": True, "runner_imported": False, "checks": checks, "validated_report": str(REPORT.relative_to(ROOT))}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))
    return 0 if value["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
