#!/usr/bin/env python3
"""Independent R5 validator; intentionally imports neither runner nor repair module."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R5 = P1 / "p1_t5_r5_runtime_recovery_v1"
TARGET = P1 / "P1_T5_R5_FINAL_INDEPENDENT_VALIDATION.json"
CANONICAL = "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value: dict, field: str) -> bool:
    expected = value[field]
    actual = hashlib.sha256(
        json.dumps(
            {key: item for key, item in value.items() if key != field},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    return actual == expected


def main() -> int:
    lock = load(R5 / "P1_T5_R5_R4_FAILURE_EVIDENCE_LOCK.json")
    diagnosis = load(R5 / "P1_T5_R5_RUNTIME_IDENTITY_DIAGNOSIS.json")
    contract = load(R5 / "P1_T5_R5_FORMAL_LAUNCH_RUNTIME_CONTRACT.json")
    imported = load(R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json")
    smoke = load(R5 / "P1_T5_R5_ONE_RESET_SMOKE_REPORT.json")
    reconstruction = load(R5 / "P1_T5_R5_18_PARENT_RECONSTRUCTION_REPORT.json")
    r6 = load(P1 / "P1_T5_R6_EXECUTION_T0.json")
    parent_files = sorted((R5 / "reconstruction_parents").glob("P1D4R-*.json"))
    parent_rows = [load(path) for path in parent_files]
    env = dict(os.environ)
    env.update(
        {
            "C3G_DEVICE": "cpu",
            "CUDA_VISIBLE_DEVICES": "",
            "CONDA_PREFIX": "/home/yixiuhong/.conda/envs/pi0lerobot",
            "PYTHONPATH": str(ROOT),
        }
    )
    guard = subprocess.run(
        [CANONICAL, "scripts/run_c3g_p1_t5_r6_full_432_guarded.py"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    checks = {
        "r4_failure_lock_exact": lock["status"] == "P1_T5_R5_R4_FAILURE_EVIDENCE_LOCKED"
        and all(lock["checks"].values()),
        "root_cause_unique_exact": diagnosis["root_cause"]
        == "WRONG_FORMAL_CHILD_PYTHON_INTERPRETER",
        "route_a_no_install": diagnosis["evidence"]["dependency_install_or_upgrade"] == 0
        and contract["dependency_install_or_upgrade"] == 0,
        "scientific_environment_identity_unchanged": contract[
            "scientific_environment_identity_changed"
        ]
        is False,
        "actual_xvfb_import_pass": imported["status"]
        == "P1_T5_R5_FORMAL_CHILD_IMPORT_PASS",
        "one_reset_smoke_pass": smoke["status"] == "P1_T5_R5_ONE_RESET_SMOKE_PASS"
        and smoke["env_step_after_reset"] == 0,
        "eighteen_parent_reconstruction_pass": reconstruction["status"]
        == "P1_T5_R5_18_PARENT_RECONSTRUCTION_PASS"
        and reconstruction["parents_passed"] == 18
        and len(parent_rows) == 18
        and all(row["pass"] for row in parent_rows),
        "all_parent_hashes_exact": all(
            digest(path) == reconstruction["parent_report_sha256"][path.stem]
            for path in parent_files
        ),
        "no_formal_authorization": not (
            P1 / "P1_T5_R6_EXPLICIT_EXECUTION_AUTHORIZATION.json"
        ).exists(),
        "formal_guard_rejects": guard.returncode != 0
        and "P1_T5_R6_FULL_432_EXECUTION_NOT_AUTHORIZED"
        in guard.stdout + guard.stderr,
        "fresh_r6_output_absent": not (
            P1 / "p1_t5_r6_full_432_execution_v1"
        ).exists(),
        "r6_t0_awaits_authorization": r6["status"]
        == "P1_T5_R6_FULL_432_READY_AWAITING_EXPLICIT_AUTHORIZATION",
        "all_execution_counters_zero": all(
            value == 0 for value in r6["execution_counters"].values()
        ),
        "no_old_outcome_access": r6["old_outcomes_read"] == 0,
    }
    report = {
        "schema_version": "c3g_p1_t5_r5_final_independent_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "source_sha256": {
            "failure_lock": digest(R5 / "P1_T5_R5_R4_FAILURE_EVIDENCE_LOCK.json"),
            "diagnosis": digest(R5 / "P1_T5_R5_RUNTIME_IDENTITY_DIAGNOSIS.json"),
            "runtime_contract": digest(R5 / "P1_T5_R5_FORMAL_LAUNCH_RUNTIME_CONTRACT.json"),
            "import_report": digest(R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json"),
            "smoke_report": digest(R5 / "P1_T5_R5_ONE_RESET_SMOKE_REPORT.json"),
            "reconstruction_report": digest(
                R5 / "P1_T5_R5_18_PARENT_RECONSTRUCTION_REPORT.json"
            ),
            "r6_t0": digest(P1 / "P1_T5_R6_EXECUTION_T0.json"),
        },
        "formal_k8_branches": 0,
        "candidate_executions": 0,
        "formal_provider_inference": 0,
        "outcomes_read": 0,
        "metrics_or_route": 0,
        "automatic_retry": 0,
    }
    report["validation_sha256"] = hashlib.sha256(
        json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    with tempfile.NamedTemporaryFile("w", dir=P1, delete=False) as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(TARGET)
    print(report["status"])
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
