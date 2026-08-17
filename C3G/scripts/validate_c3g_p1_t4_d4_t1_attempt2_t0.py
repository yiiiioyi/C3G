#!/usr/bin/env python3
"""Independent validator for the D4 T1 Attempt 2 execution lock."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
LOCK = P1 / "P1_T4_D4_T1_ATTEMPT2_EXECUTION_T0.json"
OUTPUT = P1 / "P1_T4_D4_T1_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T1_ATTEMPT2_T0_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    protocol_path = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
    protocol = json.loads(protocol_path.read_text())
    inventory_path = P1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl"
    inventory = jsonl(inventory_path)
    static_rows_path = (
        P1
        / "p1_t4_physics_preflight_repair_v2"
        / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl"
    )
    static_rows = jsonl(static_rows_path)
    source_paths = {
        "attempt1_failure_lock": P1 / "P1_T4_D4_T1_ATTEMPT1_FAILURE_LOCK.json",
        "attempt1_failure_validation": P1
        / "P1_T4_D4_T1_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json",
        "gate_protocol": protocol_path,
        "gate_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json",
        "inventory": inventory_path,
        "static_rows": static_rows_path,
        "t1_runner": ROOT / "scripts/run_c3g_p1_t4_d4_range_map.py",
        "attempt2_launcher": ROOT
        / "scripts/run_c3g_p1_t4_d4_range_map_attempt2.py",
        "perturbation_implementation": ROOT
        / "c3g/experiments/c3g_p1_perturbation.py",
    }
    parent_ids = [row["pilot_parent_id"] for row in inventory]
    static_ids = [row["pilot_parent_id"] for row in static_rows]
    auth = lock["authorization"]
    checks = {
        "self_hash": sha256_json(
            {key: value for key, value in lock.items() if key != "lock_sha256"}
        )
        == lock["lock_sha256"],
        "attempt2_identity": lock["attempt"] == 2
        and auth["explicit_user_authorization"],
        "corrected_inventory_authority": (
            protocol["unchanged_contract"]["parent_inventory"]
            == inventory_path.name
            == auth["authorized_inventory"]
        ),
        "inventory_static_alignment": len(inventory) == len(static_rows) == 18
        and parent_ids == static_ids
        and parent_ids == [f"P1P-{index:02d}" for index in range(18)],
        "authorized_suffix": auth["authorized_parent_ids"]
        == [f"P1P-{index:02d}" for index in range(3, 18)],
        "passive_contract": auth["authorized_shape"]
        == "15 parents x 3 repeats x 60 passive steps"
        and auth["authorized_action"] == [0, 0, 0, 0, 0, 0, -1]
        and auth["continue_after_unstable"],
        "fresh_output": auth["new_output_directory"]
        == "p1_t4_d4_range_map_attempt_2"
        and not (P1 / auth["new_output_directory"]).exists(),
        "no_retry_or_k8_route": not auth["automatic_retry"]
        and not auth["formal_k8_route_publication"],
        "source_hashes": lock["source_sha256"]
        == {name: sha256_file(path) for name, path in source_paths.items()},
        "zero_external_use": sum(lock["prohibitions"].values()) == 0
        and lock["simulator_resets"] == lock["env_steps"] == 0
        and lock["provider_requests"] == lock["candidate_execution"] == 0,
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_d4_t1_attempt2_t0_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T1-A2-T0-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_execution": 0,
    }
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
