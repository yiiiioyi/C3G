#!/usr/bin/env python3
"""Lock Attempt 2 after the baseline-contact gate repair; do not execute it."""

from __future__ import annotations

import json
import os
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
LOCK = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json"
VALIDATION = (
    P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
)
ATTEMPT1 = P1 / "p1_t4_dynamic_stability_preflight_v1"
ATTEMPT2 = P1 / "p1_t4_dynamic_stability_preflight_attempt_2"
REPAIR = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
REPAIR_VALIDATION = (
    P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json"
)
ATTEMPT1_RUNNER_SHA256 = (
    "42da656118443b5f8789fe83b3a787687f15bc3ac6687919d064c443654703fc"
)
PERTURBATION_SHA256 = (
    "0c1a39d74c7770a279f38982ef4bce264735452e5522f76ee517eedf21371a86"
)


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if LOCK.exists() or VALIDATION.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_T0_NOT_FRESH")
    repair = json.loads(REPAIR.read_text())
    repair_validation = json.loads(REPAIR_VALIDATION.read_text())
    failure_lock_path = (
        P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_LOCK.json"
    )
    failure_validation_path = (
        P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json"
    )
    failure = json.loads(failure_lock_path.read_text())
    failure_validation = json.loads(failure_validation_path.read_text())
    contract = repair["unchanged_contract"]
    inventory_path = P1 / contract["parent_inventory"]
    inventory = jsonl(inventory_path)
    attempt2_runner = (
        ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight_attempt2.py"
    )
    runner_text = attempt2_runner.read_text()
    checks = {
        "repair_verified": repair["status"]
        == "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_LOCKED_NOT_RUN"
        and repair_validation["status"] == "PASS"
        and repair_validation["checks_passed"]
        == repair_validation["checks_total"]
        == 11,
        "repair_t0_authorized_only": repair["authorization"][
            "repair_and_t0_authorized"
        ]
        and not repair["authorization"]["attempt2_simulator_execution_authorized"],
        "attempt1_failure_preserved": failure["status"]
        == "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_IMPLEMENTATION_FAILURE_LOCKED"
        and failure_validation["status"] == "PASS"
        and ATTEMPT1.is_dir()
        and (ATTEMPT1 / "parents/P1P-00/parent_summary.json").is_file()
        and (ATTEMPT1 / "parents/.P1P-01.tmp").is_dir(),
        "attempt1_code_hashes_preserved": sha256_file(
            ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py"
        )
        == ATTEMPT1_RUNNER_SHA256
        and sha256_file(ROOT / "c3g/experiments/c3g_p1_perturbation.py")
        == PERTURBATION_SHA256,
        "attempt2_fresh": not ATTEMPT2.exists(),
        "workload_exact": contract["parent_count"] == 18
        and contract["branches_per_parent"] == 3
        and contract["passive_hold_steps"] == 60
        and contract["environment_action"]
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
        "baseline_gate_exact": repair["baseline_contact_repair"][
            "allowed_classes"
        ].startswith("exact set")
        and "minus allowed_classes"
        in repair["baseline_contact_repair"]["per_step_new_classes"],
        "policy_candidate_isolation": "ExternalPolicyServiceClient"
        not in runner_text
        and ".infer(" not in runner_text
        and contract["policy_provider_requests"] == 0
        and contract["candidate_execution"] == 0,
        "cpu_guard": os.environ.get("C3G_DEVICE") == "cpu"
        and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "calibration_locked_absent": not (P1 / "calibration").exists()
        and not (P1 / "locked").exists(),
    }
    source_paths = {
        "repair_protocol": REPAIR,
        "repair_validation": REPAIR_VALIDATION,
        "attempt1_failure_lock": failure_lock_path,
        "attempt1_failure_validation": failure_validation_path,
        "inventory": inventory_path,
        "perturbation_implementation": ROOT
        / "c3g/experiments/c3g_p1_perturbation.py",
        "attempt1_helper_runner": ROOT
        / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py",
        "attempt2_runner": attempt2_runner,
        "attempt2_result_validator": ROOT
        / "scripts/validate_c3g_p1_t4_dynamic_stability_preflight_attempt2.py",
    }
    passed = sum(checks.values())
    lock = {
        "schema_version": "c3g_p1_t4_dynamic_stability_attempt2_t0_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2-T0",
            "mode": "plan",
            "verification_status": "LOCKED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": (
            "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_PASS_NOT_RUN"
            if passed == len(checks)
            else "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_FAIL"
        ),
        "attempt": 2,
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
        "output": "p1_t4_dynamic_stability_preflight_attempt_2",
        "baseline_contact_semantics": repair["baseline_contact_repair"],
        "provider_requests": 0,
        "candidate_execution": 0,
        "formal_k8_resumed": False,
        "automatic_retry": False,
        "attempt1_preserved": True,
        "source_sha256": {
            name: sha256_file(path) for name, path in source_paths.items()
        },
        "authorization": (
            "Repair and Attempt 2 T0 only. Attempt 2 simulator execution remains "
            "NOT AUTHORIZED until a new explicit user approval."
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
    print(
        json.dumps(
            {
                "status": lock["status"],
                "checks": f"{passed}/{len(checks)}",
                "attempt": 2,
            }
        )
    )
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
