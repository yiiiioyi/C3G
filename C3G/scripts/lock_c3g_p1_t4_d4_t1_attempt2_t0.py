#!/usr/bin/env python3
"""Lock the explicitly authorized D4 T1 Attempt 2 recovery."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T4_D4_T1_ATTEMPT2_EXECUTION_T0.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T1_ATTEMPT2_T0_NOT_FRESH")
    sources = {
        "attempt1_failure_lock": P1 / "P1_T4_D4_T1_ATTEMPT1_FAILURE_LOCK.json",
        "attempt1_failure_validation": P1
        / "P1_T4_D4_T1_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json",
        "gate_protocol": P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json",
        "gate_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json",
        "inventory": P1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl",
        "static_rows": P1
        / "p1_t4_physics_preflight_repair_v2"
        / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl",
        "t1_runner": ROOT / "scripts/run_c3g_p1_t4_d4_range_map.py",
        "attempt2_launcher": ROOT
        / "scripts/run_c3g_p1_t4_d4_range_map_attempt2.py",
        "perturbation_implementation": ROOT
        / "c3g/experiments/c3g_p1_perturbation.py",
    }
    if not all(path.is_file() for path in sources.values()):
        raise SystemExit("P1_T4_D4_T1_ATTEMPT2_T0_SOURCE_MISSING")
    protocol = json.loads(sources["gate_protocol"].read_text())
    if (
        protocol["unchanged_contract"]["parent_inventory"]
        != sources["inventory"].name
    ):
        raise SystemExit("P1_T4_D4_T1_ATTEMPT2_INVENTORY_AUTHORITY_MISMATCH")
    lock = {
        "schema_version": "c3g_p1_t4_d4_t1_attempt2_execution_t0_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T1-A2-T0",
            "mode": "preregister",
            "verification_status": "LOCKED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_D4_T0_EVIDENCE_LOCKED_NOT_RUN",
        "attempt": 2,
        "authorization": {
            "explicit_user_authorization": True,
            "authorized_inventory": sources["inventory"].name,
            "authorized_parent_ids": [f"P1P-{index:02d}" for index in range(3, 18)],
            "authorized_shape": "15 parents x 3 repeats x 60 passive steps",
            "authorized_action": [0, 0, 0, 0, 0, 0, -1],
            "continue_after_unstable": True,
            "new_output_directory": "p1_t4_d4_range_map_attempt_2",
            "automatic_retry": False,
            "formal_k8_route_publication": False,
        },
        "preservation": {
            "attempt1_failed_output_preserved": True,
            "attempt1_launch_log_preserved": True,
            "attempt2_preflight_history_preserved": True,
            "p1p03_unpublished_attempt2_temp_preserved_and_excluded": True,
            "formal_k8_72_branches_preserved": True,
        },
        "prohibitions": {
            "pi05_calls": 0,
            "provider_requests": 0,
            "candidate_execution": 0,
            "candidate_outcome_reads": 0,
            "k8_outcome_reads": 0,
            "formal_k8_execution": 0,
            "automatic_retries": 0,
        },
        "source_sha256": {name: sha256_file(path) for name, path in sources.items()},
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_execution": 0,
    }
    lock["lock_sha256"] = sha256_json(lock)
    OUTPUT.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": lock["status"], "attempt": 2}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
