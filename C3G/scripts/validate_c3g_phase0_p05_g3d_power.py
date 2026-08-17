#!/usr/bin/env python3
"""Independent P0-5 validator; no runner import."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "outputs/c3g_phase0_followup_v1/P0_5_G3D_POWER_AUDIT.json"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_5_G3D_POWER_INDEPENDENT_VALIDATION.json"


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> int:
    report = json.loads(REPORT.read_text())
    task = report.get("exact_mcnemar_reachability", {}).get("task_level", {})
    pooled = report.get("exact_mcnemar_reachability", {}).get("pooled_three_tasks", {})
    checks = {
        "schema": report.get("schema_version") == "c3g_phase0_p05_g3d_power_v1",
        "design_exact": report.get("original_design") == {"tasks": 3, "parents_per_task": 2, "arms": 8, "repeats": 3, "coordinates": 144, "independent_unit": "parent", "repeats_are_independent_units": False},
        "task_minimum_p": task.get("minimum_one_sided_p") == 0.25,
        "pooled_minimum_p": pooled.get("minimum_one_sided_p") == 1 / 64,
        "task_inference_blocked": report.get("decision", {}).get("task_level_significance_possible") is False,
        "instrumentation_only": report.get("decision", {}).get("g3d_role") == "INSTRUMENTATION_ONLY_NOT_A_SCIENCE_GO_NO_GO",
        "zero_execution_boundary": report.get("simulator_started") is False and report.get("provider_requests") == 0 and report.get("candidate_executions") == 0 and report.get("target_outcome_reads") == 0,
        "hash": report.get("report_sha256") == digest({key: value for key, value in report.items() if key != "report_sha256"}),
    }
    value = {"schema_version": "c3g_phase0_p05_g3d_power_independent_validation_v1", "status": "PASS" if all(checks.values()) else "FAIL", "independent": True, "runner_imported": False, "checks": checks, "validated_report": str(REPORT.relative_to(ROOT))}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))
    return 0 if value["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
