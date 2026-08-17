#!/usr/bin/env python3
"""Lock final T4 passive freeze validation."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T4_D4_T4_EXECUTION_T0.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T4_T0_NOT_FRESH")
    gate_path = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
    gate = json.loads(gate_path.read_text())["unchanged_contract"][
        "all_numeric_parent_pass_gates"
    ]
    sources = {
        "t2_validation": P1
        / "p1_t4_d4_t2_independent_range_map_v1"
        / "P1_T4_D4_T2_INDEPENDENT_VALIDATION.json",
        "t3_protocol": P1 / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL.json",
        "t3_protocol_validation": P1
        / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL_VALIDATION.json",
        "t3_report": P1
        / "p1_t4_d4_t3_bounded_bisection_v1"
        / "P1_T4_D4_T3_BISECTION_REPORT.json",
        "t3_validation": P1
        / "p1_t4_d4_t3_bounded_bisection_v1"
        / "P1_T4_D4_T3_INDEPENDENT_VALIDATION.json",
        "inventory": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
        "t4_runner": ROOT
        / "scripts/run_c3g_p1_t4_d4_final_freeze_validation.py",
        "passive_execution_helper": ROOT
        / "scripts/run_c3g_p1_t4_d4_bounded_bisection.py",
    }
    lock = {
        "schema_version": "c3g_p1_t4_d4_t4_execution_t0_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T4-T0",
            "mode": "preregister",
            "verification_status": "LOCKED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_D4_T4_EXECUTION_LOCKED_NOT_RUN",
        "execution_contract": {
            "inventory": "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
            "parents": 18,
            "repeats_per_parent": 3,
            "passive_steps_per_repeat": 60,
            "environment_action": [0, 0, 0, 0, 0, 0, -1],
            "all_18_stable_route": "P1_PERTURBATION_RANGE_FROZEN",
            "any_failure_route": "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED",
            "automatic_retry": False,
            "formal_k8_start": False,
        },
        "physical_gates": gate,
        "prohibitions": {
            "pi05_calls": 0,
            "provider_requests": 0,
            "candidate_execution": 0,
            "candidate_outcome_reads": 0,
            "k8_outcome_reads": 0,
            "formal_k8_execution": 0,
            "selector_training": 0,
            "automatic_retries": 0,
        },
        "source_sha256": {name: sha256_file(path) for name, path in sources.items()},
        "simulator_resets": 0,
        "env_steps": 0,
    }
    lock["lock_sha256"] = sha256_json(lock)
    OUTPUT.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": lock["status"], "parents": 18}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
