#!/usr/bin/env python3
"""Lock the no-policy P1 dynamic-stability workload without running simulation."""

from __future__ import annotations

import json
import os
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
DIAGNOSIS_DIR = (
    P1 / "p1_t4_execution" / "p1_t4_all_fail_mechanism_diagnosis_v1"
)
LOCK = P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0.json"
VALIDATION = P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
EXECUTION = P1 / "p1_t4_dynamic_stability_preflight_v1"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if LOCK.exists() or VALIDATION.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_T0_NOT_FRESH")
    protocol_path = DIAGNOSIS_DIR / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json"
    diagnosis_path = DIAGNOSIS_DIR / "P1_T4_ALL_FAIL_MECHANISM_DIAGNOSIS.json"
    diagnosis_validation_path = (
        DIAGNOSIS_DIR / "P1_T4_ALL_FAIL_MECHANISM_INDEPENDENT_VALIDATION.json"
    )
    protocol = json.loads(protocol_path.read_text())
    diagnosis = json.loads(diagnosis_path.read_text())
    diagnosis_validation = json.loads(diagnosis_validation_path.read_text())
    inventory_path = P1 / protocol["parent_inventory"]
    inventory = jsonl(inventory_path)
    checks = {
        "diagnosis_verified": diagnosis["status"]
        == "P1_T4_PRIMARY_CAUSE_DYNAMIC_PARENT_INSTABILITY"
        and diagnosis_validation["status"] == "PASS"
        and diagnosis_validation["checks_passed"] == diagnosis_validation["checks_total"],
        "protocol_locked_not_run": protocol["status"]
        == "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL_LOCKED_NOT_RUN",
        "workload_exact": protocol["parent_count"] == 18
        and protocol["execution"]["branches_per_parent"] == 3
        and protocol["execution"]["passive_hold_steps"] == 60
        and protocol["execution"]["environment_action"]
        == [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0],
        "inventory_factorial_exact": len(inventory) == 18
        and len(
            {
                (
                    row["perturbation_type"],
                    row["severity"],
                    row["direction_sign"],
                )
                for row in inventory
            }
        )
        == 18,
        "candidate_policy_isolation": protocol["execution"]["policy_provider_requests"] == 0
        and protocol["execution"]["candidate_execution"] == 0
        and protocol["selection_firewall"]["Base_outcomes_read_for_gate"] == 0
        and protocol["selection_firewall"]["candidate_outcomes_read_for_gate"] == 0
        and protocol["selection_firewall"]["Generator_outcomes_read_for_gate"] == 0,
        "fail_closed_route": protocol["global_routes"]["any_parent_fails"]
        == "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED",
        "cpu_guard": os.environ.get("C3G_DEVICE") == "cpu"
        and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "fresh_execution_output": not EXECUTION.exists(),
        "formal_prefix_preserved": (
            P1 / "p1_t4_execution" / "P1_T4_PARTIAL_SCIENTIFIC_STOP_AUDIT.json"
        ).exists(),
        "calibration_locked_absent": not (P1 / "calibration").exists()
        and not (P1 / "locked").exists(),
    }
    source_paths = {
        "diagnosis": diagnosis_path,
        "diagnosis_validation": diagnosis_validation_path,
        "protocol": protocol_path,
        "inventory": inventory_path,
        "perturbation_implementation": ROOT / "c3g/experiments/c3g_p1_perturbation.py",
        "runner": ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py",
        "result_validator": ROOT
        / "scripts/validate_c3g_p1_t4_dynamic_stability_preflight.py",
    }
    passed = sum(checks.values())
    lock = {
        "schema_version": "c3g_p1_t4_dynamic_stability_execution_t0_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D2-T0",
            "mode": "plan",
            "verification_status": "LOCKED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": (
            "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0_PASS_NOT_RUN"
            if passed == len(checks)
            else "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0_FAIL"
        ),
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "workload": {
            "parents": 18,
            "repeats": 3,
            "passive_steps_per_repeat": 60,
            "branches": 54,
            "maximum_env_steps": 3240,
        },
        "provider_requests": 0,
        "candidate_execution": 0,
        "formal_k8_resumed": False,
        "automatic_retry": False,
        "source_sha256": {
            name: sha256_file(path) for name, path in source_paths.items()
        },
        "authorization": (
            "T0 lock only. Simulator execution remains NOT AUTHORIZED until "
            "explicit user approval."
        ),
        "counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_execution": 0,
            "formal_k8_branches": 0,
            "calibration": 0,
            "locked": 0,
        },
    }
    lock["t0_sha256"] = sha256_json(lock)
    LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": lock["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
