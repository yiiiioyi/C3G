#!/usr/bin/env python3
"""Independently validate the Attempt 2 pre-simulator launcher failure."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
LOCK = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_LAUNCHER_FAILURE_LOCK.json"
OUTPUT = (
    P1
    / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_LAUNCHER_FAILURE_INDEPENDENT_VALIDATION.json"
)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit(
            "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_LAUNCH_VALIDATION_NOT_FRESH"
        )
    value = json.loads(LOCK.read_text())
    log_path = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_LAUNCH.log"
    runner_path = (
        ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight_attempt2.py"
    )
    source_paths = {
        "launch_log": log_path,
        "attempt2_runner": runner_path,
        "attempt2_t0": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json",
        "attempt2_t0_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
    }
    checks = {
        "self_hash": sha256_json(
            {
                key: item
                for key, item in value.items()
                if key != "failure_lock_sha256"
            }
        )
        == value["failure_lock_sha256"],
        "source_hashes": value["source_sha256"]
        == {name: sha256_file(path) for name, path in source_paths.items()},
        "error_recomputed": "ModuleNotFoundError: No module named 'scripts'"
        in log_path.read_text(),
        "source_import_recomputed": (
            "from scripts.run_c3g_p1_t4_dynamic_stability_preflight import"
            in runner_path.read_text()
        ),
        "output_absent": not (
            P1 / "p1_t4_dynamic_stability_preflight_attempt_2"
        ).exists(),
        "zero_execution": not value["scientific_execution_started"]
        and not value["attempt2_output_created"]
        and all(counter == 0 for counter in value["counters"].values()),
        "recovery_requires_authorization": value["repair"][
            "exact_launcher_change"
        ]
        == "prepend PYTHONPATH=."
        and value["repair"]["new_explicit_recovery_authorization_required"],
    }
    passed = sum(checks.values())
    report = {
        "schema_version": (
            "c3g_p1_t4_dynamic_stability_attempt2_launcher_failure_validation_v1"
        ),
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2-L1-V",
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
