#!/usr/bin/env python3
"""Independently validate Attempt 2 T0 and attempt separation."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
LOCK = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json"
OUTPUT = (
    P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_T0_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    repair = json.loads(
        (P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json").read_text()
    )
    source_paths = {
        "repair_protocol": P1
        / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json",
        "repair_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json",
        "attempt1_failure_lock": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_LOCK.json",
        "attempt1_failure_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json",
        "inventory": P1 / repair["unchanged_contract"]["parent_inventory"],
        "perturbation_implementation": ROOT
        / "c3g/experiments/c3g_p1_perturbation.py",
        "attempt1_helper_runner": ROOT
        / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py",
        "attempt2_runner": ROOT
        / "scripts/run_c3g_p1_t4_dynamic_stability_preflight_attempt2.py",
        "attempt2_result_validator": ROOT
        / "scripts/validate_c3g_p1_t4_dynamic_stability_preflight_attempt2.py",
    }
    attempt2_runner_text = source_paths["attempt2_runner"].read_text()
    checks = {
        "self_hash": sha256_json(
            {key: value for key, value in lock.items() if key != "t0_sha256"}
        )
        == lock["t0_sha256"],
        "all_t0_checks_pass": lock["checks_passed"]
        == lock["checks_total"]
        == 11
        and all(lock["checks"].values()),
        "sources_exact": lock["source_sha256"]
        == {name: sha256_file(path) for name, path in source_paths.items()},
        "attempt_identity": lock["attempt"] == 2
        and lock["attempt1_preserved"]
        and not lock["automatic_retry"],
        "workload_exact": lock["workload"]
        == {
            "parents": 18,
            "repeats": 3,
            "passive_steps_per_repeat": 60,
            "branches": 54,
            "maximum_env_steps": 3240,
        },
        "baseline_semantics_exact": "minus allowed_classes"
        in lock["baseline_contact_semantics"]["per_step_new_classes"],
        "policy_candidate_absent": "ExternalPolicyServiceClient"
        not in attempt2_runner_text
        and ".infer(" not in attempt2_runner_text
        and lock["provider_requests"] == 0
        and lock["candidate_execution"] == 0,
        "attempt2_output_absent": not (
            P1 / "p1_t4_dynamic_stability_preflight_attempt_2"
        ).exists(),
        "attempt1_output_preserved": (
            P1
            / "p1_t4_dynamic_stability_preflight_v1"
            / "parents/P1P-00/parent_summary.json"
        ).is_file(),
        "execution_not_authorized": "NOT AUTHORIZED" in lock["authorization"],
        "zero_new_counters": all(value == 0 for value in lock["counters"].values()),
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_dynamic_stability_attempt2_t0_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2-T0-V",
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
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
