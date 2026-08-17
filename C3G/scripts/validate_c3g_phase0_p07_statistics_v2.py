#!/usr/bin/env python3
"""Independent P0-7 V2 validator; no audit/runner import."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "outputs/c3g_phase0_followup_v1/P0_7_STATISTICAL_RESTATEMENT_V2.json"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_7_STATISTICAL_RESTATEMENT_V2_INDEPENDENT_VALIDATION.json"


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> int:
    if OUT.exists():
        raise SystemExit("P0_7_V2_VALIDATION_NOT_FRESH")
    report = json.loads(REPORT.read_text())
    c2 = report.get("c2_vs_base", {})
    table = c2.get("paired_table", {})
    k2 = report.get("exploratory_isolation", {}).get("k2", {})
    expected_keff = {"P2T0_SPATIAL_BOWL_TO_PLATE": 3, "P2T1_GOAL_BOWL_TO_STOVE": 5, "P2T2_GOAL_BOTTLE_TO_RACK": 3}
    checks = {
        "schema": report.get("schema_version") == "c3g_phase0_p07_statistical_restatement_v1",
        "status": report.get("status") == "P0_7_S4_PARENT_LEVEL_STATISTICS_RESTATED",
        "parent_unit_and_stability": report.get("unit_of_analysis", "").startswith("parent") and report.get("repeat_stability", {}).get("deterministic_cells") == 432,
        "c2_counts": c2.get("base_success") == 22 and c2.get("c2_success") == 43 and c2.get("parent_count") == 54 and table == {"base_fail_c2_success_rescue": 26, "base_success_c2_fail_harm": 5, "both_success": 17, "both_fail": 6},
        "mcnemar_and_net": c2.get("net_discordant") == 21 and math.isclose(c2.get("exact_one_sided_mcnemar_p", 0.0), 9.609758853912354e-05, rel_tol=0.0, abs_tol=1e-15),
        "bootstrap_contract": c2.get("bootstrap_resamples") == 10000 and c2.get("bootstrap_seed") == "C3G-P0-7-PAIRED-BOOTSTRAP-20260807" and len(c2.get("paired_bootstrap_95", [])) == 2,
        "exploratory_isolation": report.get("single_arm_table", [])[1].get("inference_role") == "EXPLORATORY_POST_S4" and k2.get("success_parents") == 52 and k2.get("oracle_union_base_success_parents_harmed") == 0 and k2.get("component_base_success_harm_event_total") == 2,
        "keff_reporting": report.get("realized_k_eff", {}).get("tolerance_aware_by_task") == expected_keff,
        "no_execution": report.get("simulator_started") is False and report.get("provider_requests") == 0 and report.get("candidate_executions") == 0 and report.get("automatic_retry") is False,
        "historical_only": report.get("historical_s4_outcome_rows_read") == 1296 and report.get("s5_completion", {}).get("new_simulation_or_rows_created") is False,
        "hash": report.get("report_sha256") == digest({key: value for key, value in report.items() if key != "report_sha256"}),
    }
    value = {
        "schema_version": "c3g_phase0_p07_statistical_restatement_v2_independent_validation_v1",
        "task_id": "C3G-P0-7-STATISTICAL-RESTATEMENT-V2-INDEPENDENT-20260807-01",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "independent": True,
        "runner_imported": False,
        "checks": checks,
        "validated_report": str(REPORT.relative_to(ROOT)),
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "target_outcome_reads": 0,
        "automatic_retry": False,
    }
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    value["artifact_sha256"] = hashlib.sha256(OUT.read_bytes()).hexdigest()
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))
    return 0 if value["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
