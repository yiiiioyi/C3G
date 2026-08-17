#!/usr/bin/env python3
"""Outcome-blind preregistration for OETA twin construction and K8 audit."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
STATIC_LOCK = OUTPUT / "OETA_STATIC_FEASIBILITY_AND_DECISION_LOCK.json"
B3_CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1"
B3_PARENTS = B3_CONTROL / "B3_PLANNED_PARENT_INVENTORY.jsonl"
B3_PROTOCOL = B3_CONTROL / "B3_PROTOCOL.json"
PROTOCOL = OUTPUT / "OETA_PREREGISTERED_PROTOCOL.json"
PAIRS = OUTPUT / "OETA_PLANNED_PAIR_INVENTORY.jsonl"
ORDER = OUTPUT / "OETA_EXECUTION_ORDER.jsonl"
STATUS = OUTPUT / "OETA_PREREGISTRATION_STATUS.json"


def atomic_json(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if any(path.exists() for path in (PROTOCOL, PAIRS, ORDER, STATUS)):
        raise SystemExit("OETA_PREREGISTRATION_OUTPUT_NOT_FRESH")
    static = json.loads(STATIC_LOCK.read_text())
    b3_rows = [json.loads(line) for line in B3_PARENTS.read_text().splitlines() if line]
    task_templates = {}
    for row in b3_rows:
        task_templates.setdefault(row["task_id"], {
            "task_id": row["task_id"],
            "suite": row["suite"],
            "suite_task_index": int(row["suite_task_index"]),
            "target_object": row["target_object"],
        })
    if len(task_templates) != 3:
        raise SystemExit("OETA_TASK_TEMPLATE_COUNT_NOT_THREE")
    pairs = []
    for task_index, task_id in enumerate(sorted(task_templates)):
        template = task_templates[task_id]
        for slot in range(7):
            control = slot == 6
            pair_id = f"OETA-T{task_index}-P{slot:02d}"
            item = {
                "schema_version": "c3g_post_d1_oeta_pair_registration_v1",
                "pair_id": pair_id,
                **template,
                "task_index": task_index,
                "pair_slot": slot,
                "pair_kind": "identical_physics_control" if control else "hidden_friction_experimental",
                "episode_index": 19 + slot,
                "environment_seed": 20260900 + task_index * 100 + slot,
                "side_a": {"side_id": "minus" if not control else "canonical_a", "sliding_friction_multiplier": 0.5 if not control else 1.0},
                "side_b": {"side_id": "plus" if not control else "canonical_b", "sliding_friction_multiplier": 1.5 if not control else 1.0},
                "collision_geom_scope": "complete ordered collision-enabled geom set under registered target-object body descendants",
                "modified_friction_component": 0,
                "unchanged_friction_components": [1, 2],
                "selector_visible_identity": "exact provider observation bytes + instruction bytes + frozen EQCRG K8 contract bytes",
                "b2_episode0_excluded": True,
                "b3_episode_1_to_18_excluded": True,
                "selection_uses_b2_or_b3_outcome": False,
                "selection_uses_candidate_outcome": False,
                "materialized": False,
            }
            item["pair_registration_sha256"] = sha256_json(item)
            pairs.append(item)
    order = []
    for pair in pairs:
        for side in (pair["side_a"], pair["side_b"]):
            for arm in range(8):
                for repeat in range(3):
                    coordinate = {
                        "execution_index": len(order),
                        "pair_id": pair["pair_id"],
                        "pair_kind": pair["pair_kind"],
                        "task_id": pair["task_id"],
                        "side_id": side["side_id"],
                        "sliding_friction_multiplier": side["sliding_friction_multiplier"],
                        "arm_id": arm,
                        "repeat_id": repeat,
                    }
                    coordinate["coordinate_sha256"] = sha256_json(coordinate)
                    order.append(coordinate)
    atomic_jsonl(PAIRS, pairs)
    atomic_jsonl(ORDER, order)
    protocol = {
        "schema_version": "c3g_post_d1_oeta_preregistered_protocol_v1",
        "status": "OETA_PROTOCOL_FROZEN_PAIR_MATERIALIZATION_NOT_AUTHORIZED",
        "scientific_question": "Does hidden target-object sliding friction create an action-selection identifiability gap for the registered observation interface and frozen cross-task EQCRG K8?",
        "tasks": 3,
        "experimental_pairs": 18,
        "identical_physics_control_pairs": 3,
        "formal_k": 8,
        "repeats": 3,
        "formal_workload": 1008,
        "pair_registration": {
            "episodes_per_task": [19, 20, 21, 22, 23, 24, 25],
            "experimental_episodes": [19, 20, 21, 22, 23, 24],
            "control_episode": 25,
            "outcome_blind": True,
            "old_parent_reuse": 0,
        },
        "twin_identity_gate": {
            "visible_bytes_exact": True,
            "instruction_exact": True,
            "candidate_contracts_exact": True,
            "qpos_qvel_closure_rng_timestep_exact": True,
            "only_registered_model_difference": "ordered target-object collision-geom sliding-friction entries",
            "experimental_multipliers": [0.5, 1.5],
            "control_multipliers": [1.0, 1.0],
        },
        "passive_gate": {
            "action": [0, 0, 0, 0, 0, 0, -1],
            "steps": 60,
            "repeats_per_side": 3,
            "both_sides_must_pass_existing_physical_gate": True,
            "repeat_equality_required_within_side": True,
            "cross_side_trajectory_equality_not_required": True,
            "all_21_pairs_required": True,
        },
        "estimands": {
            "V_obs_j": "max_k (Y_minus_jk + Y_plus_jk) / 2",
            "V_full_j": "(max_k Y_minus_jk + max_k Y_plus_jk) / 2",
            "A_j": "V_full_j - V_obs_j",
            "formal_k_remains": 8,
        },
        "statistics": static["statistics"],
        "route_precedence": [
            "OETA_INVALID_INSTRUMENT_OR_INFRASTRUCTURE",
            "OETA_OBSERVATION_INTERFACE_IDENTIFIABILITY_GAP_SUPPORTED",
            "OETA_HIDDEN_FRICTION_GAP_NOT_SUPPORTED",
        ],
        "positive_route_requirements": [
            "all 18 experimental and 3 controls admitted by identity/passive gates",
            "one-sided 95 percent pair-bootstrap lower bound for mean A greater than zero",
            "at least 4 positive-gap experimental pairs",
            "positive-gap pairs span at least 2 tasks",
            "all formal cells repeat stable",
            "all three controls have per-arm side equality and A_j=0",
        ],
        "hard_stop": [
            "provider or service identity failure",
            "restore or visible-byte identity failure",
            "simulator or filesystem failure",
            "action rejection",
            "control pair A_j nonzero",
        ],
        "forbidden": [
            "outcome-guided pair replacement",
            "friction multiplier tuning",
            "Candidate mutation or selection before full completion",
            "automatic retry",
            "Selector training",
            "Calibration",
            "Locked",
            "general POMDP impossibility claim",
        ],
        "source_sha256": {
            "static_decision_lock": sha256_file(STATIC_LOCK),
            "b3_task_templates": sha256_file(B3_PARENTS),
            "b3_eqcrg_protocol": sha256_file(B3_PROTOCOL),
            "pair_inventory": sha256_file(PAIRS),
            "execution_order": sha256_file(ORDER),
        },
        "execution_counters_at_freeze": {"simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_execution": 0, "outcome_read": 0, "formal_branch": 0},
        "automatic_retry": False,
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    atomic_json(PROTOCOL, protocol)
    atomic_json(STATUS, {
        "status": "OETA_PREREGISTRATION_COMPLETE_AWAITING_EXPLICIT_PAIR_MATERIALIZATION_AUTHORIZATION",
        "pairs": 21,
        "formal_coordinates": 1008,
        "protocol_sha256": sha256_file(PROTOCOL),
        "pair_inventory_sha256": sha256_file(PAIRS),
        "execution_order_sha256": sha256_file(ORDER),
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "formal_execution_started": False,
        "automatic_retry": False,
    })
    print(json.dumps({"status": "OETA_PREREGISTERED", "pairs": len(pairs), "coordinates": len(order)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
