#!/usr/bin/env python3
"""R6 completion validation; imports no formal runner, aggregator, or route code."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json
from scripts import validate_c3g_p1_t5_r1_completion_independent as core


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_r6_full_432_execution_v1"
CORE = P1 / "P1_T5_R6_COMPLETION_CORE_INDEPENDENT_VALIDATION.json"
OUTPUT = P1 / "P1_T5_R6_COMPLETION_INDEPENDENT_VALIDATION.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if CORE.exists() or OUTPUT.exists():
        raise SystemExit("P1_T5_R6_COMPLETION_VALIDATION_NOT_FRESH")
    core.EXEC = EXEC
    core.OUTPUT = CORE
    core.main()
    base = load(CORE)
    preflight = load(P1 / "P1_T5_R6_FULL_432_EXECUTION_PREFLIGHT.json")
    authorization = load(P1 / "P1_T5_R6_EXPLICIT_EXECUTION_AUTHORIZATION.json")
    completion = load(EXEC / "P1_T5_V3_COMPLETION.json")
    monitor = rows(P1 / "P1_T5_R6_SUPERVISOR_MONITOR.jsonl")
    temporary_dirs = list((EXEC / "branches").rglob("*.tmp*"))
    checks = {
        "core_independent_validation_pass": base["status"]
        == "P1_T5_V3_K8_COMPLETION_VALIDATION_PASS"
        and base["checks_passed"] == base["checks_total"],
        "formal_runtime_preflight_24_of_24": preflight["status"]
        == "P1_T5_R6_FULL_432_EXECUTION_READY"
        and preflight["checks_passed"] == preflight["checks_total"] == 24,
        "frozen_interpreter_runtime_exact": preflight["checks"][
            "01_child_executable_exact"
        ]
        and preflight["checks"]["02_prefixes_exact"]
        and preflight["checks"]["06_module_identity_exact"]
        and preflight["checks"]["07_r5_runtime_identity_undrifted"],
        "completion_service_identity_exact": completion["service_identity_sha256"]
        == authorization["frozen_service_identity_sha256"],
        "supervisor_outcome_firewall_zero": monitor
        and all(row.get("forbidden_outcome_fields_read", 0) == 0 for row in monitor),
        "supervisor_no_retry": all(
            row.get("automatic_retry") is False for row in monitor
        ),
        "supervisor_complete_432_cleanup_classified": any(
            row.get("classification") == "KNOWN_XVFB_CLEANUP_AFTER_COMPLETE_432"
            for row in monitor
        ),
        "no_incomplete_temporary_branch": not temporary_dirs,
        "reuse_zero": authorization["historical_72_reuse"] == 0
        and authorization["r1_prefix_reuse"] == 0
        and authorization["r4_incomplete_reuse"] == 0,
        "no_training_mutation_calibration_locked": preflight["checks"][
            "24_training_mutation_calibration_locked_zero"
        ],
    }
    value = {
        "schema_version": "c3g_p1_t5_r6_completion_validation_v1",
        "status": "P1_T5_R6_COMPLETION_VALIDATION_PASS"
        if all(checks.values())
        else "P1_T5_R6_COMPLETION_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "branches": 432,
        "parents": 18,
        "formal_k": 8,
        "repeats": 3,
        "stable_parent_candidate_cells": base["stable_parent_candidate_cells"],
        "historical_reuse": 0,
        "automatic_retry": 0,
        "forbidden_intermediate_outcome_access": 0,
        "source_sha256": {
            "core_validation": sha256_file(CORE),
            "completion": sha256_file(EXEC / "P1_T5_V3_COMPLETION.json"),
            "formal_rows": sha256_file(
                EXEC / "P1_T5_V3_FORMAL_BRANCH_ROWS.jsonl"
            ),
            "preflight": sha256_file(
                P1 / "P1_T5_R6_FULL_432_EXECUTION_PREFLIGHT.json"
            ),
            "authorization": sha256_file(
                P1 / "P1_T5_R6_EXPLICIT_EXECUTION_AUTHORIZATION.json"
            ),
            "supervisor_monitor": sha256_file(
                P1 / "P1_T5_R6_SUPERVISOR_MONITOR.jsonl"
            ),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

