#!/usr/bin/env python3
"""Independent static validation of the T4 execution lock."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
LOCK = P1 / "P1_T4_D4_T4_EXECUTION_T0.json"
OUTPUT = P1 / "P1_T4_D4_T4_EXECUTION_T0_INDEPENDENT_VALIDATION.json"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T4_T0_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    contract = lock["execution_contract"]
    inventory_path = P1 / contract["inventory"]
    inventory = jsonl(inventory_path)
    checks = {
        "self_hash": sha256_json(
            {key: value for key, value in lock.items() if key != "lock_sha256"}
        )
        == lock["lock_sha256"],
        "inventory_18_new_ids": len(inventory) == 18
        and [row["pilot_parent_id"] for row in inventory]
        == [f"P1D4R-{index:02d}" for index in range(18)],
        "parent_hashes": all(
            row["parent_spec_sha256"]
            == sha256_json(
                {key: value for key, value in row.items() if key != "parent_spec_sha256"}
            )
            for row in inventory
        ),
        "shape_action": contract["parents"] == 18
        and contract["repeats_per_parent"] == 3
        and contract["passive_steps_per_repeat"] == 60
        and contract["environment_action"] == [0, 0, 0, 0, 0, 0, -1],
        "routes_exact": contract["all_18_stable_route"]
        == "P1_PERTURBATION_RANGE_FROZEN"
        and contract["any_failure_route"]
        == "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED",
        "no_retry_or_k8_start": not contract["automatic_retry"]
        and not contract["formal_k8_start"],
        "prohibitions_zero": sum(lock["prohibitions"].values()) == 0,
        "runner_hash": lock["source_sha256"]["t4_runner"]
        == sha256_file(ROOT / "scripts/run_c3g_p1_t4_d4_final_freeze_validation.py"),
        "fresh_output": not (P1 / "p1_t4_d4_t4_final_validation_v1").exists(),
        "zero_execution": lock["simulator_resets"] == lock["env_steps"] == 0,
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_d4_t4_t0_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T4-T0-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "provider_requests": 0,
        "candidate_execution": 0,
        "env_steps": 0,
    }
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
