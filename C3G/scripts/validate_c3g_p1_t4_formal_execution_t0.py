#!/usr/bin/env python3
"""Independent validation of the P1-T4 formal execution lock."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def main() -> int:
    lock = json.loads((OUT / "P1_T4_FORMAL_EXECUTION_T0.json").read_text())
    path_by_name = {
        "protocol": OUT / "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL.json",
        "candidate_freeze": OUT / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json",
        "range_repair_v2": OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_PROTOCOL_V2.json",
        "parent_inventory_v2": OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl",
        "physics_report": OUT / "p1_t4_physics_preflight_repair_v2/P1_T4_PHYSICS_PREFLIGHT_REPORT.json",
        "physics_rows": OUT / "p1_t4_physics_preflight_repair_v2/P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl",
        "physics_validation": OUT / "p1_t4_physics_preflight_repair_v2/P1_T4_PHYSICS_PREFLIGHT_INDEPENDENT_VALIDATION.json",
        "m4_mapping": ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset/C3G_Q2_R1_M4_MAPPING.jsonl",
        "perturbation_implementation": ROOT / "c3g/experiments/c3g_p1_perturbation.py",
        "shared_branch_runner": ROOT / "c3g/experiments/f6_r2_execution.py",
        "formal_runner": ROOT / "scripts/run_c3g_p1_t4_formal_pilot.py",
    }
    checks = {
        "self_hash": sha256_json({k: v for k, v in lock.items() if k != "t0_sha256"}) == lock["t0_sha256"],
        "primary_checks": lock["status"] == "P1_T4_FORMAL_EXECUTION_T0_PASS_NOT_RUN"
        and lock["passed"] == lock["total"] == 10 and all(lock["checks"].values()),
        "sources": all(sha256_file(path_by_name[name]) == digest for name, digest in lock["source_sha256"].items()),
        "workload": lock["workload"] == {"parents": 18, "K": 8, "repeats": 3, "branches": 432},
        "boundaries": lock["fraction"] == 0.5 and lock["candidate1_fixed"]
        and lock["same_parent_exact_restore"] and not lock["automatic_retry"],
        "zero_counters": all(value == 0 for value in lock["counters"].values()),
        "output_fresh": not (OUT / "p1_t4_execution").exists(),
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_formal_execution_t0_independent_validation_v1",
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "next_route": "P1_T4_EXECUTE_ONCE" if passed == len(checks) else "STOP_REPAIR_T0",
    }
    (OUT / "P1_T4_FORMAL_EXECUTION_T0_INDEPENDENT_VALIDATION.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
