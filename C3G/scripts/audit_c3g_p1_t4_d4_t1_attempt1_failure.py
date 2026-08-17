#!/usr/bin/env python3
"""Seal the D4 T1 Attempt 1 pre-execution inventory-selection failure."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T4_D4_T1_ATTEMPT1_FAILURE_LOCK.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T1_ATTEMPT1_FAILURE_LOCK_NOT_FRESH")
    protocol = json.loads(
        (P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json").read_text()
    )
    selected = P1 / "P1_T0_PARENT_INVENTORY.jsonl"
    required = P1 / protocol["unchanged_contract"]["parent_inventory"]
    failed_temp = (
        P1 / "p1_t4_d4_range_map_v1" / "parents" / ".P1P-03.d4-t1.tmp"
    )
    log = P1 / "P1_T4_D4_T1_LAUNCH.log"
    lock = {
        "schema_version": "c3g_p1_t4_d4_t1_attempt1_failure_lock_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T1-A1-F",
            "mode": "audit",
            "verification_status": "ANALYZED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_D4_T1_ATTEMPT1_FAILED_PRE_EXECUTION_INVENTORY_MISMATCH",
        "failure_stage": "first parent identity guard after reset; before passive action",
        "failure_parent_id": "P1P-03",
        "root_cause": {
            "selected_inventory": selected.name,
            "required_inventory": required.name,
            "selected_p1p03_magnitude_m": 0.02,
            "required_p1p03_magnitude_m": 0.0075,
            "interpretation": (
                "The D4 runner selected the original T0 inventory, while the locked "
                "baseline-contact protocol and verified Attempt 2 rows use repaired V2."
            ),
            "perturbation_implementation_drift": False,
            "passive_physics_result_available": False,
        },
        "preservation": {
            "failed_output_preserved": failed_temp.is_dir(),
            "launch_log_preserved": log.is_file(),
            "attempt1_or_attempt2_history_modified": False,
            "k8_history_modified": False,
            "p1p03_unpublished_attempt2_temp_modified": False,
        },
        "counters": {
            "simulator_resets": 1,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_execution": 0,
            "formal_k8_execution": 0,
            "automatic_retries": 0,
        },
        "disposition": {
            "automatic_retry_allowed": False,
            "recovery_requires_new_attempt": True,
            "recovery_inventory": required.name,
            "recovery_output_must_be_fresh": True,
            "t1_evidence_available": False,
            "formal_k8_route_allowed": False,
        },
        "source_sha256": {
            "d4_t0": sha256_file(P1 / "P1_T4_D4_T0_EVIDENCE_LOCK.json"),
            "d4_t0_validation_v1": sha256_file(
                P1 / "P1_T4_D4_T0_INDEPENDENT_VALIDATION.json"
            ),
            "failed_runner": sha256_file(
                ROOT / "scripts/run_c3g_p1_t4_d4_range_map.py"
            ),
            "launch_log": sha256_file(log),
            "selected_inventory": sha256_file(selected),
            "required_inventory": sha256_file(required),
            "gate_protocol": sha256_file(
                P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
            ),
            "perturbation_implementation": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_perturbation.py"
            ),
        },
    }
    lock["lock_sha256"] = sha256_json(lock)
    OUTPUT.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": lock["status"], "env_steps": 0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
