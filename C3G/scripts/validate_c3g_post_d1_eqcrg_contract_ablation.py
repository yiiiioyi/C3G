#!/usr/bin/env python3
"""Independent validator for the outcome-free EQCRG contract ablation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs" / "c3g_post_d1_staged_research_v1"
V1_PATH = POST / "b1_g1_executable_contract_v1" / "B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json"
EQ_PATH = POST / "g1_eqcrg_runtime_witness_v1" / "G1_RUNTIME_WITNESS_REPORT.json"
REPORT_PATH = POST / "offline_contract_ablation_v1" / "EQCRG_CONTRACT_ABLATION_REPORT.json"
OUT_PATH = POST / "offline_contract_ablation_v1" / "EQCRG_CONTRACT_ABLATION_INDEPENDENT_VALIDATION.json"


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    report = json.loads(REPORT_PATH.read_text())
    v1 = json.loads(V1_PATH.read_text())
    eq = json.loads(EQ_PATH.read_text())
    payload = dict(report)
    claimed_hash = payload.pop("report_sha256")
    rows = eq["rows"]
    tasks = sorted({row["task_id"] for row in rows})
    classes = sorted({row["class_id"] for row in rows})
    unique_by_task = {
        task: len({row["action_prefix_sha256"] for row in rows if row["task_id"] == task})
        for task in tasks
    }
    mismatch_count = sum(
        "MISMATCH" in row["historical_contract_status"]
        for row in v1["nominal_to_realized_registry"]
    )
    checks = {
        "canonical_report_hash_exact": claimed_hash == hashlib.sha256(canonical_bytes(payload)).hexdigest(),
        "source_v1_hash_exact": report["sources"][V1_PATH.name] == sha256(V1_PATH),
        "source_eq_hash_exact": report["sources"][EQ_PATH.name] == sha256(EQ_PATH),
        "v1_formal_k_exact": report["historical_v1"]["formal_k"] == 8,
        "v1_k_eff_exact": report["historical_v1"]["realized_k_eff"] == 7,
        "v1_mismatch_count_exact": report["historical_v1"]["contract_mismatch_candidates"] == mismatch_count == 4,
        "v1_runtime_task_pass_exact": report["historical_v1"]["runtime_witness_task_passes"] == 1,
        "eq_coordinates_exact": len(rows) == len(tasks) * len(classes) == 21,
        "eq_k_eff_recomputed": report["eqcrg_v2"]["realized_non_base_k_eff_by_task"] == unique_by_task,
        "eq_all_witnessed": report["eqcrg_v2"]["producer_consumer_witness_rows"] == len(rows),
        "zero_runtime_and_outcome_counters": all(
            report["counters"][key] == 0
            for key in ("simulator_reset", "env_step", "provider_request", "candidate_execution", "outcome_read")
        ),
        "scientific_limit_explicit": any("not a randomized outcome ablation" in item for item in report["scientific_limits"]),
    }
    passed = sum(checks.values())
    validation = {
        "schema_version": "c3g_post_d1_eqcrg_contract_ablation_independent_validation_v1",
        "status": "EQCRG_CONTRACT_ABLATION_INDEPENDENT_VALIDATION_PASS" if passed == len(checks) else "EQCRG_CONTRACT_ABLATION_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_production_auditor": False,
        "report_sha256": sha256(REPORT_PATH),
    }
    temporary = OUT_PATH.with_suffix(".json.tmp")
    temporary.write_bytes(canonical_bytes(validation))
    temporary.replace(OUT_PATH)
    print(json.dumps({"status": validation["status"], "passed": passed, "total": len(checks)}, sort_keys=True))
    if passed != len(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
