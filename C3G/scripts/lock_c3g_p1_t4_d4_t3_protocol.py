#!/usr/bin/env python3
"""Preregister D4 T3 bounded bisection from T2 passive evidence only."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
T2 = (
    P1
    / "p1_t4_d4_t2_independent_range_map_v1"
    / "P1_T4_D4_T2_INDEPENDENT_VALIDATION.json"
)
GATES = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
RUNNER = ROOT / "scripts/run_c3g_p1_t4_d4_bounded_bisection.py"
OUTPUT = P1 / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T3_PROTOCOL_NOT_FRESH")
    t2 = json.loads(T2.read_text())
    gate_protocol = json.loads(GATES.read_text())
    unstable = t2["unstable_cells"]
    expected = [
        ("P1P-02", 0.0075, "medium", -1),
        ("P1P-04", 0.01, "severe", -1),
    ]
    observed = [
        (
            row["pilot_parent_id"],
            row["magnitude_m"],
            row["severity"],
            row["direction_sign"],
        )
        for row in unstable
    ]
    if t2["status"] != "PASS" or observed != expected:
        raise SystemExit("P1_T4_D4_T3_T2_EVIDENCE_MISMATCH")
    protocol = {
        "schema_version": "c3g_p1_t4_d4_t3_bounded_bisection_protocol_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T3-T0",
            "mode": "preregister",
            "verification_status": "LOCKED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_D4_T3_PROTOCOL_LOCKED_NOT_RUN",
        "evidence_boundary": {
            "t2_passive_map_only": True,
            "candidate_outcome_reads": 0,
            "k8_outcome_reads": 0,
            "base_or_oracle_outcome_reads": 0,
        },
        "bisection_contract": {
            "targets": [
                {
                    "source_parent_id": "P1P-02",
                    "lower_bound_m": 0.0,
                    "upper_bound_m": 0.0075,
                },
                {
                    "source_parent_id": "P1P-04",
                    "lower_bound_m": 0.0,
                    "upper_bound_m": 0.01,
                },
            ],
            "maximum_iterations_per_target": 4,
            "midpoint_rule": "(lower_bound_m + upper_bound_m) / 2",
            "stable_update": "lower_bound_m = midpoint",
            "unstable_update": "upper_bound_m = midpoint",
            "probe_shape": "3 repeats x 60 passive steps",
            "environment_action": [0, 0, 0, 0, 0, 0, -1],
            "automatic_retry": False,
            "original_object_levels_m": {
                "mild": 0.005,
                "medium": 0.0075,
                "severe": 0.01,
            },
            "ordering_ratio": 0.75,
            "projection_rule": (
                "severe=min(original_severe,severe_stable_cap); "
                "medium=min(original_medium,medium_stable_cap,0.75*severe); "
                "mild=min(original_mild,0.75*medium)"
            ),
            "symmetric_sign_projection": True,
            "t4_validation_required_for_both_signs": True,
        },
        "physical_gates": gate_protocol["unchanged_contract"][
            "all_numeric_parent_pass_gates"
        ],
        "new_version_contract": {
            "range_version": "P1_D4_V3",
            "new_parent_id_prefix": "P1D4R-",
            "new_parent_count": 18,
            "per_parent_hash_required": True,
            "inventory_hash_required": True,
        },
        "prohibitions": {
            "pi05_calls": 0,
            "provider_requests": 0,
            "candidate_execution": 0,
            "candidate_selection": 0,
            "selector_training": 0,
            "formal_k8_execution": 0,
            "formal_k8_route_publication": 0,
            "automatic_retries": 0,
        },
        "source_sha256": {
            "t2_validation": sha256_file(T2),
            "gate_protocol": sha256_file(GATES),
            "source_inventory": sha256_file(
                P1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl"
            ),
            "t3_runner": sha256_file(RUNNER),
        },
        "simulator_resets": 0,
        "env_steps": 0,
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    OUTPUT.write_text(json.dumps(protocol, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": protocol["status"], "targets": 2}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
