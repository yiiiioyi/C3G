#!/usr/bin/env python3
"""Freeze the recovered runtime and an unauthorized R6 execution T0."""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R5 = P1 / "p1_t5_r5_runtime_recovery_v1"
TARGET = P1 / "P1_T5_R6_EXECUTION_T0.json"
FRESH_OUTPUT = P1 / "p1_t5_r6_full_432_execution_v1"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if TARGET.exists() or FRESH_OUTPUT.exists():
        raise SystemExit("P1_T5_R6_T0_OR_OUTPUT_NOT_FRESH")
    contract = load(R5 / "P1_T5_R5_FORMAL_LAUNCH_RUNTIME_CONTRACT.json")
    imported = load(R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json")
    smoke = load(R5 / "P1_T5_R5_ONE_RESET_SMOKE_REPORT.json")
    reconstruction = load(R5 / "P1_T5_R5_18_PARENT_RECONSTRUCTION_REPORT.json")
    if (
        contract["status"] != "P1_T5_R5_ROUTE_A_RUNTIME_CONTRACT_FROZEN"
        or imported["status"] != "P1_T5_R5_FORMAL_CHILD_IMPORT_PASS"
        or smoke["status"] != "P1_T5_R5_ONE_RESET_SMOKE_PASS"
        or reconstruction["status"] != "P1_T5_R5_18_PARENT_RECONSTRUCTION_PASS"
        or reconstruction["parents_passed"] != 18
    ):
        raise SystemExit("P1_T5_R5_ACCEPTANCE_EVIDENCE_INCOMPLETE")
    value = {
        "schema_version": "c3g_p1_t5_r6_execution_t0_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "P1_T5_R6_FULL_432_READY_AWAITING_EXPLICIT_AUTHORIZATION",
        "runtime_recovery_root_cause": "WRONG_FORMAL_CHILD_PYTHON_INTERPRETER",
        "recovery_route": "ROUTE_A_BIND_FROZEN_ABSOLUTE_INTERPRETER",
        "formal_workload": {
            "parents": 18,
            "formal_k": 8,
            "repeats": 3,
            "branches": 432,
            "historical_reuse": 0,
        },
        "fresh_output_path": FRESH_OUTPUT.relative_to(ROOT).as_posix(),
        "fresh_output_path_absent": True,
        "explicit_authorization_artifact_required": (
            "outputs/c3g_p1_task_perturbation_feasibility_v1/"
            "P1_T5_R6_EXPLICIT_EXECUTION_AUTHORIZATION.json"
        ),
        "old_outcomes_read": 0,
        "execution_counters": {
            "formal_k8_branches": 0,
            "candidate_executions": 0,
            "formal_provider_inference": 0,
            "outcomes_read": 0,
            "metrics_or_route": 0,
            "automatic_retry": 0,
        },
        "scientific_environment_identity_changed": False,
        "dependency_install_or_upgrade": 0,
        "source_sha256": {
            "runtime_contract": sha256_file(
                R5 / "P1_T5_R5_FORMAL_LAUNCH_RUNTIME_CONTRACT.json"
            ),
            "environment_identity_report": sha256_file(
                R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json"
            ),
            "one_reset_smoke": sha256_file(
                R5 / "P1_T5_R5_ONE_RESET_SMOKE_REPORT.json"
            ),
            "eighteen_parent_reconstruction": sha256_file(
                R5 / "P1_T5_R5_18_PARENT_RECONSTRUCTION_REPORT.json"
            ),
            "repaired_supervisor": sha256_file(
                ROOT / "scripts/supervise_c3g_p1_t5_r5_runtime_acceptance.py"
            ),
            "diagnostic_child": sha256_file(
                ROOT / "scripts/run_c3g_p1_t5_r5_diagnostic_child.py"
            ),
            "r6_guarded_runner": sha256_file(
                ROOT / "scripts/run_c3g_p1_t5_r6_full_432_guarded.py"
            ),
            "exact_vector_contract": sha256_file(
                P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
            ),
            "execution_order": sha256_file(P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"),
        },
    }
    value["t0_sha256"] = sha256_json(value)
    atomic_json(TARGET, value)
    print(value["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

