#!/usr/bin/env python3
"""Publish the sole R5 ready-and-waiting status after independent PASS."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
VALIDATION = P1 / "P1_T5_R5_FINAL_INDEPENDENT_VALIDATION.json"
T0 = P1 / "P1_T5_R6_EXECUTION_T0.json"
TARGET = P1 / "P1_T5_R5_FINAL_STATUS.json"


def main() -> int:
    if TARGET.exists():
        raise SystemExit("P1_T5_R5_FINAL_STATUS_ALREADY_EXISTS")
    validation = json.loads(VALIDATION.read_text())
    t0 = json.loads(T0.read_text())
    if validation["status"] != "PASS" or t0["status"] != (
        "P1_T5_R6_FULL_432_READY_AWAITING_EXPLICIT_AUTHORIZATION"
    ):
        raise SystemExit("P1_T5_R5_FINAL_PUBLICATION_BLOCKED")
    value = {
        "schema_version": "c3g_p1_t5_r5_final_status_v1",
        "status": (
            "P1_T5_R5_FROZEN_SIMULATOR_RUNTIME_RECOVERED_FULL_432_"
            "READY_AWAITING_EXPLICIT_AUTHORIZATION"
        ),
        "root_cause": "WRONG_FORMAL_CHILD_PYTHON_INTERPRETER",
        "recovery_route": "ROUTE_A_BIND_FROZEN_ABSOLUTE_INTERPRETER",
        "scientific_environment_identity_changed": False,
        "dependency_install_or_upgrade": 0,
        "formal_output_created": False,
        "execution_counters": {
            "formal_k8_branches": 0,
            "candidate_executions": 0,
            "formal_provider_inference": 0,
            "outcomes_read": 0,
            "metrics_or_route": 0,
            "automatic_retry": 0,
        },
        "source_sha256": {
            "r6_t0": sha256_file(T0),
            "independent_validation": sha256_file(VALIDATION),
        },
    }
    value["status_sha256"] = sha256_json(value)
    with tempfile.NamedTemporaryFile("w", dir=P1, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(TARGET)
    print(value["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
