#!/usr/bin/env python3
"""Independent validator for P0-4 availability audit; no runner import."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "outputs/c3g_phase0_followup_v1/P0_4_RECOVERY_SET_AVAILABILITY_AUDIT.json"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_4_RECOVERY_SET_AVAILABILITY_INDEPENDENT_VALIDATION.json"


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> int:
    report = json.loads(REPORT.read_text())
    sources = report.get("sources", {})
    checks = {
        "schema": report.get("schema_version") == "c3g_phase0_p04_recovery_set_availability_v1",
        "four_sources_present": len(sources) == 4 and all(row.get("exists") is True for row in sources.values()),
        "r6_s4_have_perturbation_fields": all(sources[name]["field_counts"][field] == sources[name]["rows"] for name in ("R6_432", "S4_1296") for field in ("perturbation_type", "direction_sign", "magnitude_m", "outcome")),
        "f4_f5_missing_common_perturbation_contract": any(sources[name]["field_counts"]["direction_sign"] < sources[name]["rows"] for name in ("F4_60", "F5_300_plus_96")),
        "fail_closed_analysis": report.get("status") == "P0_4_UNIFIED_DATASET_CONTRACT_INCOMPLETE_FAIL_CLOSED" and report.get("analysis", {}).get("s1_vs_s2_decision") == "UNRESOLVED",
        "no_execution": report.get("simulator_started") is False and report.get("provider_requests") == 0 and report.get("candidate_executions") == 0 and report.get("target_outcome_reads") == 0,
        "hash": report.get("report_sha256") == digest({key: value for key, value in report.items() if key != "report_sha256"}),
    }
    value = {"schema_version": "c3g_phase0_p04_recovery_set_availability_independent_validation_v1", "status": "PASS" if all(checks.values()) else "FAIL", "independent": True, "runner_imported": False, "checks": checks, "validated_report": str(REPORT.relative_to(ROOT))}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))
    return 0 if value["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
