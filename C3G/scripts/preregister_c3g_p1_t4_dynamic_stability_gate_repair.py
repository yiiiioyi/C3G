#!/usr/bin/env python3
"""Preregister the candidate-blind baseline-contact repair for Attempt 2."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_NOT_FRESH")
    failure_path = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_LOCK.json"
    validation_path = (
        P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json"
    )
    original_protocol_path = (
        P1
        / "p1_t4_execution"
        / "p1_t4_all_fail_mechanism_diagnosis_v1"
        / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json"
    )
    failure = json.loads(failure_path.read_text())
    validation = json.loads(validation_path.read_text())
    original = json.loads(original_protocol_path.read_text())
    if (
        failure["status"]
        != "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_IMPLEMENTATION_FAILURE_LOCKED"
        or validation["status"] != "PASS"
        or not failure["scientific_disposition"]["attempt1_formal_result_void"]
    ):
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_AUTHORITY_INVALID")
    protocol = {
        "schema_version": "c3g_p1_t4_dynamic_stability_gate_repair_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2-P",
            "mode": "plan",
            "verification_status": "PREREGISTERED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_LOCKED_NOT_RUN",
        "attempt_identity": {
            "attempt": 2,
            "attempt1_preserved": True,
            "attempt1_formal_result_void": True,
            "attempt2_output": "p1_t4_dynamic_stability_preflight_attempt_2",
            "automatic_retry": False,
        },
        "unchanged_contract": {
            "parent_inventory": original["parent_inventory"],
            "parent_count": original["parent_count"],
            "branches_per_parent": original["execution"]["branches_per_parent"],
            "passive_hold_steps": original["execution"]["passive_hold_steps"],
            "environment_action": original["execution"]["environment_action"],
            "policy_provider_requests": 0,
            "candidate_execution": 0,
            "same_parent_exact_restore": True,
            "all_numeric_parent_pass_gates": original["parent_pass_gates"],
            "global_routes": original["global_routes"],
        },
        "baseline_contact_repair": {
            "capture_time": (
                "after perturbed-parent reset/10-step settle and exact parent "
                "snapshot, before any 60-step passive-hold action"
            ),
            "source": "contact_pairs(adapter) from the candidate-blind parent state",
            "semantic_class": (
                "lexicographically sorted exact [object_a, object_b] labels; "
                "geom multiplicity and geom IDs are ignored"
            ),
            "allowed_classes": "exact set of semantic classes present at baseline",
            "per_step_new_classes": "current semantic classes minus allowed_classes",
            "unexpected_collision_pairs": (
                "all current contact pairs whose semantic class is in "
                "per_step_new_classes"
            ),
            "gate": "no per-step new semantic contact class",
            "bowl_ramekin_support_gate_unchanged": (
                "black_bowl-ramekin contact must remain present every step"
            ),
            "why_not_hardcode": (
                "task-valid support relations such as cookies-plate must be "
                "recognized without manually enumerating task objects"
            ),
        },
        "outcome_firewall": {
            "baseline_uses_base_outcome": False,
            "baseline_uses_candidate_outcome": False,
            "baseline_uses_generator_outcome": False,
            "baseline_uses_only_parent_state_contacts": True,
            "range_or_parent_change": False,
            "K_or_fraction_change": False,
        },
        "required_unit_fixtures": {
            "baseline_cookies_plate_remains_allowed": True,
            "new_bowl_table_is_rejected": True,
            "disappearing_baseline_contact_is_not_new_collision": True,
            "bowl_ramekin_support_loss_still_fails": True,
            "policy_client_or_infer_absent": True,
        },
        "authorization": {
            "repair_and_t0_authorized": True,
            "attempt2_simulator_execution_authorized": False,
            "required_next_authorization": (
                "explicitly authorize Attempt 2 after independent T0 validation"
            ),
        },
        "forbidden": original["forbidden"],
        "source_sha256": {
            "attempt1_failure_lock": sha256_file(failure_path),
            "attempt1_failure_validation": sha256_file(validation_path),
            "original_dynamic_protocol": sha256_file(original_protocol_path),
        },
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    OUTPUT.write_text(json.dumps(protocol, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": protocol["status"],
                "attempt": 2,
                "simulator_execution_authorized": False,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
