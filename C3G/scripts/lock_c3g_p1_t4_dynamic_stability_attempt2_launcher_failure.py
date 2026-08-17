#!/usr/bin/env python3
"""Lock the pre-simulator Attempt 2 launcher import failure."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
LOCK = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_LAUNCHER_FAILURE_LOCK.json"


def main() -> int:
    if LOCK.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_LAUNCH_LOCK_NOT_FRESH")
    log_path = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_LAUNCH.log"
    runner_path = (
        ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight_attempt2.py"
    )
    log = log_path.read_text()
    checks = {
        "primary_error_exact": (
            "ModuleNotFoundError: No module named 'scripts'" in log
        ),
        "runner_import_exact": (
            "from scripts.run_c3g_p1_t4_dynamic_stability_preflight import"
            in runner_path.read_text()
        ),
        "attempt2_output_absent": not (
            P1 / "p1_t4_dynamic_stability_preflight_attempt_2"
        ).exists(),
        "t0_still_pass": json.loads(
            (P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json").read_text()
        )["status"]
        == "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_PASS_NOT_RUN",
        "t0_validation_still_pass": json.loads(
            (
                P1
                / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
            ).read_text()
        )["status"]
        == "PASS",
    }
    if not all(checks.values()):
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_LAUNCH_SCENE_DRIFT")
    value = {
        "schema_version": (
            "c3g_p1_t4_dynamic_stability_attempt2_launcher_failure_v1"
        ),
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2-L1",
            "mode": "run",
            "verification_status": "FAILURE_LOCKED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_LAUNCHER_FAILURE_LOCKED",
        "failure_class": "PYTHONPATH_PROJECT_ROOT_ABSENT",
        "checks": checks,
        "primary_error": "ModuleNotFoundError: No module named 'scripts'",
        "scientific_execution_started": False,
        "attempt2_output_created": False,
        "repair": {
            "source_change_required": False,
            "t0_source_hash_change_required": False,
            "exact_launcher_change": "prepend PYTHONPATH=.",
            "import_only_check": "PASS",
            "new_explicit_recovery_authorization_required": True,
        },
        "counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_execution": 0,
            "automatic_retries": 0,
        },
        "source_sha256": {
            "launch_log": sha256_file(log_path),
            "attempt2_runner": sha256_file(runner_path),
            "attempt2_t0": sha256_file(
                P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json"
            ),
            "attempt2_t0_validation": sha256_file(
                P1
                / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
            ),
        },
    }
    value["failure_lock_sha256"] = sha256_json(value)
    LOCK.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": value["status"],
                "scientific_execution_started": False,
                "automatic_retry": False,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
