#!/usr/bin/env python3
"""Read-only mechanism diagnosis for the paused P1P-02 K8 all-fail result."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PARENTS = ("P1P-00", "P1P-01", "P1P-02")
DYNAMIC_THRESHOLD_M = 0.005
DIAGNOSTIC_WINDOW_STEPS = 47


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def first_index(rows: list[dict[str, Any]], predicate) -> int | None:
    return next((int(row["branch_step_index"]) for row in rows if predicate(row)), None)


def max_run(values: list[bool]) -> int:
    best = current = 0
    for value in values:
        current = current + 1 if value else 0
        best = max(best, current)
    return best


def collision_pair_mentions(pair: dict[str, Any], token: str) -> bool:
    return any(token in str(pair.get(field, "")).lower() for field in ("object_a", "object_b"))


def branch_metrics(steps: list[dict[str, Any]], summary: dict[str, Any]) -> dict[str, Any]:
    intervention = [row for row in steps if row["phase"] == "family_intervention"]
    continuation = [row for row in steps if row["phase"] == "pi05_continuation"]
    early = steps[:DIAGNOSTIC_WINDOW_STEPS]
    vertical = [float(row["evidence"]["bowl_vertical_displacement_from_initial"]) for row in steps]
    early_vertical = [float(row["evidence"]["bowl_vertical_displacement_from_initial"]) for row in early]
    contacts = [bool(row["evidence"]["gripper_to_bowl_contact"]) for row in steps]
    grasps = [bool(row["evidence"]["bowl_grasp_state"]) for row in steps]
    first_contact = first_index(steps, lambda row: bool(row["evidence"]["gripper_to_bowl_contact"]))
    first_grasp = first_index(steps, lambda row: bool(row["evidence"]["bowl_grasp_state"]))
    first_close = first_index(steps, lambda row: float(row["environment_action"][6]) > 0)
    first_dynamic_violation = first_index(
        early,
        lambda row: abs(float(row["evidence"]["bowl_vertical_displacement_from_initial"]))
        > DYNAMIC_THRESHOLD_M,
    )
    nodes = []
    for row in intervention:
        node = row["action_path_isolation"].get("node")
        if node is not None and (not nodes or node != nodes[-1]):
            nodes.append(node)
    last_intervention = intervention[-1]["evidence"] if intervention else None
    return {
        "terminal_success": bool(summary["terminal_success"]),
        "failure_type": summary["failure_type"],
        "maximum_reached_stage": summary["maximum_reached_stage"],
        "simulator_step_count": int(summary["simulator_step_count"]),
        "provider_request_count": int(summary["provider_request_count"]),
        "action_sequence_hash": summary["action_sequence_hash"],
        "intervention_steps": len(intervention),
        "continuation_steps": len(continuation),
        "intervention_nodes_reached": nodes,
        "first_contact_branch_step": first_contact,
        "first_close_branch_step": first_close,
        "first_grasp_branch_step": first_grasp,
        "first_abs_vertical_displacement_gt_5mm_step": first_dynamic_violation,
        "vertical_displacement_at_window_end_m": early_vertical[-1],
        "minimum_vertical_displacement_first_47_m": min(early_vertical),
        "maximum_abs_vertical_displacement_first_47_m": max(abs(value) for value in early_vertical),
        "minimum_vertical_displacement_full_branch_m": min(vertical),
        "maximum_vertical_displacement_full_branch_m": max(vertical),
        "contact_steps": sum(contacts),
        "maximum_contact_run_steps": max_run(contacts),
        "grasp_steps": sum(grasps),
        "maximum_grasp_run_steps": max_run(grasps),
        "contact_during_intervention": any(
            bool(row["evidence"]["gripper_to_bowl_contact"]) for row in intervention
        ),
        "grasp_during_intervention": any(
            bool(row["evidence"]["bowl_grasp_state"]) for row in intervention
        ),
        "handoff_contact": None if last_intervention is None else bool(last_intervention["gripper_to_bowl_contact"]),
        "handoff_grasp": None if last_intervention is None else bool(last_intervention["bowl_grasp_state"]),
        "handoff_vertical_displacement_m": (
            None
            if last_intervention is None
            else float(last_intervention["bowl_vertical_displacement_from_initial"])
        ),
        "early_gripper_attributed_collision_steps": sum(
            any(
                collision_pair_mentions(pair, "gripper")
                for pair in row["evidence"]["object_attributed_collision_pairs"]
            )
            for row in early
        ),
        "first_bowl_table_collision_step": first_index(
            steps,
            lambda row: any(
                collision_pair_mentions(pair, "table")
                and collision_pair_mentions(pair, "black_bowl")
                for pair in row["evidence"]["object_attributed_collision_pairs"]
            ),
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--p1-dir", type=Path, default=DEFAULT_P1)
    args = parser.parse_args()
    p1 = args.p1_dir.resolve()
    execution = p1 / "p1_t4_execution"
    output = execution / "p1_t4_all_fail_mechanism_diagnosis_v1"
    if output.exists():
        raise SystemExit("P1_T4_MECHANISM_DIAGNOSIS_OUTPUT_NOT_FRESH")

    partial = json.loads((execution / "P1_T4_PARTIAL_SCIENTIFIC_STOP_AUDIT.json").read_text())
    partial_validation = json.loads(
        (execution / "P1_T4_PARTIAL_SCIENTIFIC_STOP_INDEPENDENT_VALIDATION.json").read_text()
    )
    physics = {
        row["pilot_parent_id"]: row
        for row in jsonl(
            p1
            / "p1_t4_physics_preflight_repair_v2"
            / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl"
        )
    }
    inventory = {
        row["pilot_parent_id"]: row
        for row in jsonl(p1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl")
    }
    if (
        partial["status"] != "P1_T4_PAUSED_MAJOR_SCIENTIFIC_RESULT"
        or partial_validation["status"] != "PASS"
        or partial["stop_boundary"]["completed_branches"] != 72
    ):
        raise SystemExit("P1_T4_MECHANISM_DIAGNOSIS_AUTHORITY_INVALID")

    branch_by: dict[tuple[str, int, int], dict[str, Any]] = {}
    step_by: dict[tuple[str, int, int], list[dict[str, Any]]] = {}
    canonical_to_parent = {inventory[parent]["canonical_row"]: parent for parent in PARENTS}
    for summary_path in sorted((execution / "branches/oc").rglob("branch_summary.json")):
        summary = json.loads(summary_path.read_text())
        parent = summary["pilot_parent_id"]
        if parent not in PARENTS:
            continue
        key = (parent, int(summary["candidate_index"]), int(summary["repeat"]))
        branch_by[key] = summary
        step_by[key] = jsonl(summary_path.parent / "step_rows.jsonl")
    expected = {
        (parent, candidate, repeat)
        for parent in PARENTS
        for candidate in range(8)
        for repeat in range(3)
    }
    if set(branch_by) != expected:
        raise SystemExit("P1_T4_MECHANISM_DIAGNOSIS_COORDINATE_DRIFT")

    metrics = {
        key: branch_metrics(step_by[key], branch_by[key])
        for key in sorted(branch_by)
    }
    repeat_fields = (
        "terminal_success",
        "failure_type",
        "maximum_reached_stage",
        "action_sequence_hash",
        "intervention_steps",
        "first_contact_branch_step",
        "first_close_branch_step",
        "first_grasp_branch_step",
        "first_abs_vertical_displacement_gt_5mm_step",
        "vertical_displacement_at_window_end_m",
        "minimum_vertical_displacement_first_47_m",
        "maximum_abs_vertical_displacement_first_47_m",
        "contact_steps",
        "grasp_steps",
    )
    repeat_stability = {}
    for parent in PARENTS:
        for candidate in range(8):
            values = [metrics[(parent, candidate, repeat)] for repeat in range(3)]
            repeat_stability[f"{parent}/candidate-{candidate}"] = all(
                len({json.dumps(value[field], sort_keys=True) for value in values}) == 1
                for field in repeat_fields
            )
    if not all(repeat_stability.values()):
        raise SystemExit("P1_T4_MECHANISM_DIAGNOSIS_REPEAT_DRIFT")

    representative = {
        parent: {
            str(candidate): metrics[(parent, candidate, 0)]
            for candidate in range(8)
        }
        for parent in PARENTS
    }
    early_vertical_by_parent: dict[str, np.ndarray] = {}
    for parent in PARENTS:
        arrays = []
        for candidate in range(8):
            arrays.append(
                [
                    float(row["evidence"]["bowl_vertical_displacement_from_initial"])
                    for row in step_by[(parent, candidate, 0)][:DIAGNOSTIC_WINDOW_STEPS]
                ]
            )
        early_vertical_by_parent[parent] = np.asarray(arrays, dtype=np.float64)

    p2 = representative["P1P-02"]
    p2_first_contacts = [
        value["first_contact_branch_step"]
        for value in p2.values()
        if value["first_contact_branch_step"] is not None
    ]
    p2_first_violation = {
        value["first_abs_vertical_displacement_gt_5mm_step"]
        for value in p2.values()
    }
    p2_cross_arm_vertical_spread = float(
        np.max(np.ptp(early_vertical_by_parent["P1P-02"], axis=0))
    )
    p2_early_action_hashes = {
        hashlib.sha256(
            json.dumps(
                [
                    row["environment_action"]
                    for row in step_by[("P1P-02", candidate, 0)][
                        :DIAGNOSTIC_WINDOW_STEPS
                    ]
                ],
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        for candidate in range(8)
    }
    all_p2_precontact = all(
        not any(
            bool(row["evidence"]["gripper_to_bowl_contact"])
            for row in step_by[("P1P-02", candidate, 0)][
                : min(p2_first_contacts or [DIAGNOSTIC_WINDOW_STEPS])
            ]
        )
        for candidate in range(8)
    )
    dynamic_instability_established = (
        p2_first_violation == {27}
        and min(p2_first_contacts) == 50
        and p2_cross_arm_vertical_spread < 1e-8
        and len(p2_early_action_hashes) > 1
        and all_p2_precontact
        and all(value["early_gripper_attributed_collision_steps"] == 0 for value in p2.values())
        and {value["first_bowl_table_collision_step"] for value in p2.values()} == {28}
    )
    if not dynamic_instability_established:
        raise SystemExit("P1_T4_DYNAMIC_INSTABILITY_NOT_ESTABLISHED")

    control_summary = {}
    for parent in PARENTS:
        noncontact_candidates = [
            candidate
            for candidate in range(8)
            if representative[parent][str(candidate)]["first_contact_branch_step"]
            is None
            or representative[parent][str(candidate)]["first_contact_branch_step"]
            >= DIAGNOSTIC_WINDOW_STEPS
        ]
        control_summary[parent] = {
            "static_preflight_translation_error_m": physics[parent][
                "translation_error_m"
            ]["black_bowl"],
            "static_preflight_support_contact": physics[parent][
                "bowl_ramekin_support_contact"
            ],
            "static_preflight_restore_exact": (
                physics[parent]["restore_once_exact"]
                and physics[parent]["restore_twice_exact"]
            ),
            "noncontact_candidate_indices_first_47": noncontact_candidates,
            "max_abs_vertical_displacement_first_47_by_candidate_m": {
                str(candidate): representative[parent][str(candidate)][
                    "maximum_abs_vertical_displacement_first_47_m"
                ]
                for candidate in noncontact_candidates
            },
            "cross_arm_vertical_spread_first_47_m": float(
                np.max(np.ptp(early_vertical_by_parent[parent], axis=0))
            ),
        }

    output.mkdir(parents=True)
    diagnosis_path = output / "P1_T4_ALL_FAIL_MECHANISM_DIAGNOSIS.json"
    protocol_path = output / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json"
    diagnosis = {
        "schema_version": "c3g_p1_t4_all_fail_mechanism_diagnosis_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D1",
            "mode": "validate",
            "sample_unit": "parent",
            "source": "preserved 72-branch development/engineering prefix",
            "verification_status": "ANALYZED_PENDING_INDEPENDENT_VALIDATION",
            "stopped_prefix_outcome_triggered": True,
        },
        "status": "P1_T4_PRIMARY_CAUSE_DYNAMIC_PARENT_INSTABILITY",
        "primary_finding": {
            "pilot_parent_id": "P1P-02",
            "static_preflight_passed": True,
            "first_abs_vertical_displacement_gt_5mm_step": 27,
            "vertical_displacement_at_step_46_m_by_candidate": {
                str(candidate): p2[str(candidate)][
                    "vertical_displacement_at_window_end_m"
                ]
                for candidate in range(8)
            },
            "first_contact_step_minimum": min(p2_first_contacts),
            "cross_arm_vertical_spread_first_47_m": p2_cross_arm_vertical_spread,
            "unique_early_action_sequences": len(p2_early_action_hashes),
            "contact_before_dynamic_violation": False,
            "early_gripper_attributed_collision_steps": 0,
            "first_bowl_table_collision_step": 28,
            "interpretation": (
                "P1P-02 exceeds the 5 mm dynamic-stability tolerance 23 steps "
                "before the earliest gripper-to-bowl contact, then the bowl "
                "collides with the table at step 28. The drift is effectively "
                "identical across eight different action sequences and there "
                "are no early gripper-attributed collisions, so the all-fail "
                "is primarily an unstable perturbed parent missed by the "
                "10-step settle preflight."
            ),
        },
        "secondary_execution_finding": {
            "all_nonbase_arms_remain_in_node": "pregrasp",
            "contact_during_fixed50_intervention": False,
            "candidates_reaching_contact_after_handoff": [1, 2, 3, 4, 7],
            "candidates_never_reaching_contact": [5, 6],
            "any_grasp_observed": False,
            "interpretation": (
                "Fixed-50 hands control back before contact for every candidate. "
                "Some continuations later contact the already-drifted bowl but "
                "never establish bilateral grasp."
            ),
        },
        "control_comparison": control_summary,
        "candidate_repeat_metrics": representative,
        "repeat_stability": {
            "stable_pairs": sum(repeat_stability.values()),
            "total_pairs": len(repeat_stability),
            "all_stable": all(repeat_stability.values()),
        },
        "revised_scientific_disposition": {
            "P1P_02_clean_generator_coverage_counterexample": False,
            "generator_coverage_gap_established": False,
            "selector_alone_sufficient": False,
            "P1P_01_candidate_ranking_reversal_remains_valid_development_signal": True,
            "perturbation_implementation_repair_required": True,
            "reason": (
                "Exact restore proves reproducible initial state, not dynamic "
                "equilibrium. P1P-02 must be excluded from model claims until a "
                "candidate-blind passive-hold stability gate passes."
            ),
        },
        "inference_firewall": [
            "do not estimate all-fail prevalence from the stopped prefix",
            "do not expand or tune Generator from P1P-02 candidate outcomes",
            "do not revive dynamic handoff",
            "do not resume remaining K8 pilot before dynamic-stability repair",
            "do not touch Calibration or Locked",
        ],
        "boundaries": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "generator_mutation": 0,
            "selector_training": 0,
            "calibration": 0,
            "locked": 0,
        },
        "source_sha256": {
            "partial_audit": sha256_file(
                execution / "P1_T4_PARTIAL_SCIENTIFIC_STOP_AUDIT.json"
            ),
            "partial_validation": sha256_file(
                execution
                / "P1_T4_PARTIAL_SCIENTIFIC_STOP_INDEPENDENT_VALIDATION.json"
            ),
            "physics_rows": sha256_file(
                p1
                / "p1_t4_physics_preflight_repair_v2"
                / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl"
            ),
            "parent_inventory": sha256_file(
                p1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl"
            ),
            "preserved_prefix": sha256_file(
                execution / "P1_T4_PRESERVED_PREFIX_ROWS.jsonl"
            ),
        },
    }
    diagnosis["diagnosis_sha256"] = sha256_json(diagnosis)
    diagnosis_path.write_text(json.dumps(diagnosis, indent=2, sort_keys=True) + "\n")

    repair_protocol = {
        "schema_version": "c3g_p1_t4_dynamic_stability_repair_protocol_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D2",
            "mode": "plan",
            "input": "C3G-P1-T4-D1 read-only diagnosis",
            "status": "PREREGISTERED_NOT_RUN",
        },
        "status": "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL_LOCKED_NOT_RUN",
        "purpose": (
            "test dynamic equilibrium of all 18 frozen perturbed parents without "
            "policy or candidate execution"
        ),
        "parent_inventory": "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl",
        "parent_count": 18,
        "execution": {
            "branches_per_parent": 3,
            "passive_hold_steps": 60,
            "environment_action": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0],
            "policy_provider_requests": 0,
            "candidate_execution": 0,
            "same_parent_exact_restore": True,
            "C3G_DEVICE": "cpu",
            "CUDA_VISIBLE_DEVICES": "",
            "automatic_retry": False,
            "fresh_output": "p1_t4_dynamic_stability_preflight_v1",
        },
        "per_step_required_evidence": [
            "bowl/ramekin/plate/eef poses",
            "bowl-ramekin support contact",
            "all object-attributed contacts and collisions",
            "state-closure and observation hashes",
            "environment timestep and terminal state",
        ],
        "parent_pass_gates": {
            "maximum_bowl_translation_from_parent_m": 0.005,
            "maximum_bowl_vertical_displacement_from_parent_m": 0.005,
            "maximum_source_support_translation_from_parent_m": 0.003,
            "maximum_goal_support_translation_from_parent_m": 0.003,
            "bowl_ramekin_support_contact_required_every_step_for": [
                "object_translation",
                "source_support_translation",
                "goal_support_translation",
            ],
            "non_support_collision_steps_allowed": 0,
            "terminal_or_success_steps_allowed": 0,
            "three_repeat_sequence_hashes_exact": True,
            "restore_hashes_exact": True,
        },
        "global_routes": {
            "all_18_pass": "P1_T4_DYNAMIC_STABILITY_PASS_PILOT_RESUME_ELIGIBLE",
            "any_parent_fails": "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED",
            "failed_parent_action": (
                "exclude from model evidence; do not inspect candidate outcomes "
                "to choose a replacement magnitude"
            ),
        },
        "selection_firewall": {
            "Base_outcomes_read_for_gate": 0,
            "candidate_outcomes_read_for_gate": 0,
            "Generator_outcomes_read_for_gate": 0,
            "range_or_parent_replacement_in_this_protocol": False,
        },
        "authorization": (
            "protocol design only; execution requires explicit approval after "
            "independent validation"
        ),
        "forbidden": [
            "Generator expansion",
            "candidate reselection",
            "dynamic handoff",
            "Selector",
            "Opportunity head",
            "Calibration",
            "Locked",
        ],
        "source_diagnosis_sha256": diagnosis["diagnosis_sha256"],
    }
    repair_protocol["protocol_sha256"] = sha256_json(repair_protocol)
    protocol_path.write_text(
        json.dumps(repair_protocol, indent=2, sort_keys=True) + "\n"
    )

    markdown = """# C3G P1-T4 all-fail mechanism diagnosis

## Material Passport

- Experiment: C3G-P1-T4-D1
- Mode: read-only validation
- Source: preserved 72-branch engineering prefix
- New simulator/provider work: zero

## Finding

P1P-02 was statically legal and exactly restorable, but it was not dynamically
stable. Every arm crossed 5 mm bowl displacement at branch step 27 and the bowl
hit the table at step 28, while the earliest gripper-to-bowl contact occurred at
step 50. Across all eight arms, the first 47-step vertical trajectories differed
by less than 1e-8 m despite different robot action sequences.

The K8 all-fail is therefore primarily a perturbation-engineering failure missed
by the short settle preflight, not clean evidence that the Generator lacks
coverage. Exact restore reproduced the same unstable state; it did not prove
equilibrium.

The valid P1P-01 ranking reversal remains useful development evidence: Candidate
1 fails while Candidates 2/4/5/7 succeed. However, no Selector or Generator claim
is authorized from this stopped prefix.

## Required repair

Before resuming K8, run a candidate-blind 60-step passive-hold gate on all 18
parents, three exact repeats each. Any parent exceeding 5 mm object drift or
losing support routes to `P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED`.
"""
    (output / "P1_T4_ALL_FAIL_MECHANISM_DIAGNOSIS.md").write_text(markdown)
    print(
        json.dumps(
            {
                "status": diagnosis["status"],
                "first_dynamic_violation_step": 27,
                "earliest_contact_step": min(p2_first_contacts),
                "cross_arm_vertical_spread_m": p2_cross_arm_vertical_spread,
                "repair_protocol": repair_protocol["status"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
