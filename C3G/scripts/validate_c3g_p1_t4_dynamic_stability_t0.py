#!/usr/bin/env python3
"""Independently validate the P1 dynamic-stability execution T0 lock."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
DIAGNOSIS_DIR = (
    P1 / "p1_t4_execution" / "p1_t4_all_fail_mechanism_diagnosis_v1"
)
LOCK = P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0.json"
OUTPUT = P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0_INDEPENDENT_VALIDATION.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_T0_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    protocol = json.loads(
        (DIAGNOSIS_DIR / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json").read_text()
    )
    expected_sources = {
        "diagnosis": DIAGNOSIS_DIR / "P1_T4_ALL_FAIL_MECHANISM_DIAGNOSIS.json",
        "diagnosis_validation": DIAGNOSIS_DIR
        / "P1_T4_ALL_FAIL_MECHANISM_INDEPENDENT_VALIDATION.json",
        "protocol": DIAGNOSIS_DIR / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json",
        "inventory": P1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl",
        "perturbation_implementation": ROOT / "c3g/experiments/c3g_p1_perturbation.py",
        "runner": ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py",
        "result_validator": ROOT
        / "scripts/validate_c3g_p1_t4_dynamic_stability_preflight.py",
    }
    runner_text = expected_sources["runner"].read_text()
    checks = {
        "t0_self_hash": sha256_json(
            {key: value for key, value in lock.items() if key != "t0_sha256"}
        )
        == lock["t0_sha256"],
        "t0_checks_exact": lock["checks_passed"] == lock["checks_total"] == 10
        and all(lock["checks"].values()),
        "source_hashes_exact": lock["source_sha256"]
        == {name: sha256_file(path) for name, path in expected_sources.items()},
        "workload_exact": lock["workload"]
        == {
            "parents": 18,
            "repeats": 3,
            "passive_steps_per_repeat": 60,
            "branches": 54,
            "maximum_env_steps": 3240,
        },
        "protocol_action_exact": protocol["execution"]["environment_action"]
        == [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0],
        "zero_policy_candidate": lock["provider_requests"] == 0
        and lock["candidate_execution"] == 0
        and not lock["formal_k8_resumed"],
        "runner_has_no_policy_client": "ExternalPolicyServiceClient" not in runner_text
        and ".infer(" not in runner_text,
        "execution_still_absent": not (
            P1 / "p1_t4_dynamic_stability_preflight_v1"
        ).exists(),
        "explicit_authorization_required": "NOT AUTHORIZED" in lock["authorization"],
    }
    passed = sum(checks.values())
    validation = {
        "schema_version": "c3g_p1_t4_dynamic_stability_t0_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D2-T0-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_execution": 0,
    }
    OUTPUT.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": validation["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
