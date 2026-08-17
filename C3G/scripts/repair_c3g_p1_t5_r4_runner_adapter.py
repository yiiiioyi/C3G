#!/usr/bin/env python3
"""Second and final bounded Class-A repair for R4 pre-execution integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTH = P1 / "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZATION.json"
AUTH_ARCHIVE = P1 / "P1_T5_R4_AUTHORIZATION_ATTEMPT2_GATE_FAILURE.json"
T0 = P1 / "P1_T5_R4_FULL_432_EXECUTION_T0.json"
T0_ARCHIVE = P1 / "P1_T5_R4_EXECUTION_T0_ATTEMPT2_GATE_FAILURE.json"
LOCK = P1 / "P1_T5_R4_PREEXECUTION_GATE_FAILURE_ATTEMPT2_LOCK.json"
RUNNER = REPO / "scripts/run_c3g_p1_t5_r4_full_432_guarded.py"
FORMAL_OUTPUT = P1 / "p1_t5_r3_full_432_restart_execution"


def main() -> None:
    if (
        FORMAL_OUTPUT.exists()
        or AUTH_ARCHIVE.exists()
        or T0_ARCHIVE.exists()
        or LOCK.exists()
    ):
        raise SystemExit("R4_CLASS_A_REPAIR2_NOT_FRESH_OR_FORMAL_OUTPUT_EXISTS")
    authorization = json.loads(AUTH.read_text(encoding="utf-8"))
    body = {
        key: value
        for key, value in authorization.items()
        if key != "authorization_sha256"
    }
    if authorization["authorization_sha256"] != sha256_json(body):
        raise SystemExit("R4_ATTEMPT2_AUTHORIZATION_HASH_NOT_EXACT")
    AUTH_ARCHIVE.write_bytes(AUTH.read_bytes())
    T0_ARCHIVE.write_bytes(T0.read_bytes())
    T0.unlink()
    old_runner_hash = authorization["guarded_runner_sha256"]
    authorization["guarded_runner_sha256"] = sha256_file(RUNNER)
    authorization["authorization_sha256"] = sha256_json(
        {
            key: value
            for key, value in authorization.items()
            if key != "authorization_sha256"
        }
    )
    AUTH.write_text(
        json.dumps(authorization, ensure_ascii=False, indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    lock = {
        "schema_version": "c3g_p1_t5_r4_preexecution_gate_failure_v1",
        "status": "P1_T5_R4_PREEXECUTION_ENGINEERING_GATE_FAILURE_LOCKED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "failure_class": "Class_A_PreExecution_Engineering_Recoverable",
        "failure": "KeyError:new_simulator_branches",
        "root_cause": "legacy execution engine field-name compatibility",
        "minimal_repair_count_for_integration_event": 2,
        "maximum_repairs_reached": True,
        "scientific_protocol_mutated": False,
        "runtime_alias_only": True,
        "formal_output_created": False,
        "simulator_resets": 0,
        "env_steps": 0,
        "formal_provider_inferences": 0,
        "formal_candidate_executions": 0,
        "old_result_reads": 0,
        "automatic_retry": False,
        "formal_branch_execution_started": False,
        "old_runner_sha256": old_runner_hash,
        "repaired_runner_sha256": authorization["guarded_runner_sha256"],
        "source_sha256": {
            "authorization_attempt2": sha256_file(AUTH_ARCHIVE),
            "t0_attempt2": sha256_file(T0_ARCHIVE),
            "r4_runner": sha256_file(RUNNER),
        },
    }
    lock["lock_sha256"] = sha256_json(lock)
    LOCK.write_text(
        json.dumps(lock, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
