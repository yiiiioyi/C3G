#!/usr/bin/env python3
"""Freeze F7-C/D utility-graph evidence, offline gates, and conditional pilot boundary."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "outputs/f7_b_harm_collection_v1"
PREV_C = ROOT / "outputs/f7_c_label_structure_diagnosis_v1"
OUT = ROOT / "outputs/f7_cd_utility_graph_feasibility_v1"
SOURCES = {
    "harm_collection": B / "F7_B3_HARM_COLLECTION_COMPLETION_ROUTE.json",
    "dataset": B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json",
    "dataset_validator": B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json",
    "dataset_post_audit": B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_POST_AUDIT.json",
    "dataset_route": B / "F7_B_COUNTERFACTUAL_DATASET_ROUTE.json",
    "lopo_protocol": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_PROTOCOL.json",
    "lopo_metrics": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json",
    "lopo_route": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_ROUTE.json",
    "lopo_validator": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_INDEPENDENT_VALIDATION.json",
    "previous_c_route": PREV_C / "F7_C_DIAGNOSIS_ROUTE.json",
    "previous_c_validator": PREV_C / "F7_C_DIAGNOSIS_INDEPENDENT_VALIDATION.json",
    "previous_c_post_audit": PREV_C / "F7_C_DIAGNOSIS_POST_AUDIT.json",
    "geometry_rows": ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl",
    "geometry_bins": ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_bin_assignments.jsonl",
    "candidate_matrix": ROOT / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json",
}


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def object_hash(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def main() -> None:
    if OUT.exists():
        raise RuntimeError("F7-C/D utility-graph output already exists")
    for name, path in SOURCES.items():
        if not path.is_file():
            raise RuntimeError(f"missing source {name}: {path}")
    dataset = load(SOURCES["dataset"])
    labels = dataset["statistics"]["overall_label_inventory"]
    expected = {"STABLE_RESCUE": 59, "STABLE_HARM": 35, "STABLE_SAME_SUCCESS": 61, "STABLE_SAME_FAILURE": 133, "UNSTABLE": 0}
    collection = load(SOURCES["harm_collection"])
    validator = load(SOURCES["dataset_validator"])
    post = load(SOURCES["dataset_post_audit"])
    lopo_route = load(SOURCES["lopo_route"])
    lopo_validator = load(SOURCES["lopo_validator"])
    previous_route = load(SOURCES["previous_c_route"])
    previous_validator = load(SOURCES["previous_c_validator"])
    checks = {
        "harm_collection_288": collection["status"] == "F7_B3_HARM_COLLECTION_COMPLETE_288_OF_288" and collection["formal"] == 288,
        "dataset_288_pairs": dataset["pair_count"] == len(dataset["rows"]) == 288,
        "labels_locked": labels == expected,
        "dataset_validator": validator["status"] == "PASS" and validator["checks_passed"] == validator["checks_total"] == 21,
        "dataset_post_audit": post["status"] == "PASS" and post["checks_passed"] == post["checks_total"] == 9,
        "lopo_negative_route": lopo_route["status"] == "F7_B_COUNTERFACTUAL_LABEL_NOT_LEARNABLE",
        "lopo_validator": lopo_validator["status"] == "PASS" and lopo_validator["checks_passed"] == lopo_validator["checks_total"] == 13,
        "previous_structure_route_preserved": previous_route["status"] == "F7_C_STATIC_GATE_UNLEARNABLE" and previous_validator["status"] == "PASS",
    }
    if not all(checks.values()):
        raise RuntimeError(f"T0 mismatch: {[key for key, value in checks.items() if not value]}")
    OUT.mkdir(parents=True)
    t0 = {
        "schema_version": "c3g_f7_cd_utility_graph_t0_v1",
        "status": "F7_CD_UTILITY_GRAPH_T0_PASS_NOT_RUN",
        "checks": checks,
        "source_hashes": {name: file_hash(path) for name, path in SOURCES.items()},
        "formal_harm_collection_branches": 288,
        "counterfactual_pair_rows": 288,
        "label_inventory": expected,
        "execution_counters": {
            "simulator": 0,
            "env_step": 0,
            "provider": 0,
            "generator": 0,
            "diagnostic_model_fits": 0,
            "visual_model_fits": 0,
            "critic_fits": 0,
            "selector_fits": 0,
            "calibration": 0,
            "locked": 0,
        },
    }
    t0["t0_sha256"] = object_hash(t0)
    t0_path = OUT / "F7_CD_UTILITY_GRAPH_T0.json"
    atomic_json(t0_path, t0)

    protocol = {
        "schema_version": "c3g_f7_c_utility_graph_offline_protocol_v1",
        "status": "FROZEN_BEFORE_PAIRWISE_OUTCOMES_READ",
        "t0_file_sha256": file_hash(t0_path),
        "scientific_claim_boundary": "Feasibility of a same-parent counterfactual intervention utility graph; preserves the negative terminal four-class LOPO result.",
        "utility_definition": {
            "terminal_utility": {"STABLE_RESCUE": 1, "STABLE_SAME_SUCCESS": 1, "STABLE_HARM": 0, "STABLE_SAME_FAILURE": 0},
            "base_relative_utility": {"STABLE_RESCUE": 1, "STABLE_SAME_FAILURE": 0, "STABLE_SAME_SUCCESS": 0, "STABLE_HARM": -1},
            "base_candidate_role": "candidate_index 0 retained as graph reference node but excluded from intervention ranking and prefix primary metrics",
            "pairwise_unit": "one unordered unequal-utility pair within the same parent; ties audited but excluded from pairwise accuracy",
        },
        "effects": {
            "method": "complete-matrix two-way variance decomposition separately by BASE_FAILURE and BASE_SUCCESS",
            "components": ["parent_effect", "candidate_coordinate_effect", "parent_by_candidate_interaction_residual"],
            "candidate_coordinate": "family_id plus candidate_index",
        },
        "features": {
            "candidate": ["family_one_hot_4", "candidate_index_one_hot_8", "phase_one_hot_3"],
            "parent_relation": ["source_target_xy_distance_m", "initial_eef_to_bowl_distance_m", "minimum_workspace_margin_m", "relative_translation_xyz", "source_target_height_relation_m"],
            "interaction": "full standardized parent_relation by candidate outer product",
        },
        "lopo": {"group": "canonical_row", "folds_per_side": 6, "random_split": False},
        "baselines": {
            "candidate_linear": "fixed L2 balanced LogisticRegression on candidate features",
            "interaction_linear": "fixed L2 balanced LogisticRegression on candidate + relation + outer product",
            "coordinate_prior": "nonparametric mean terminal utility of exact family/index over five training parents",
            "old_static_m4": "published F7-B M4 positive probability; inverted for Harm utility",
        },
        "fixed_estimator": {"C": 1.0, "penalty": "l2", "solver": "liblinear", "class_weight": "balanced", "max_iter": 1000, "random_state": 20260721},
        "ranking_metrics": ["unequal_pairwise_accuracy", "top1_rescue_recall", "top1_harm_rate", "ndcg_binary_utility"],
        "pairwise_primary_model": "candidate_linear",
        "pairwise_feasibility_gate": {
            "pairwise_accuracy_min_each_side": 0.70,
            "ndcg_min_each_side": 0.80,
            "top1_rescue_parents_min": 4,
            "top1_harm_parents_max": 1,
        },
        "prefix": {
            "eligibility": "candidate_index > 0 with all three existing logs >=98 post-parent steps",
            "checkpoints": {"10pct": 39, "25pct": 98},
            "primary": "25pct",
            "features": ["stage_rank", "contact", "grasp", "stable_on_plate", "drop_slip", "vertical_displacement", "action_norms", "phase_fractions"],
            "repeat_aggregation": ["mean", "standard_deviation"],
            "comparison": "same-pair old_static_m4 ranking",
            "feasibility_gate": {
                "pairwise_accuracy_gain_min_each_side": 0.05,
                "ndcg_gain_min_each_side": 0.05,
                "top1_rescue_parents_min": 4,
                "top1_harm_parents_max": 1,
            },
        },
        "parent_diversity_gate": {
            "authority": "frozen prior F7-C support-domain computation",
            "median_support_percentile_min_both_sides": 0.75,
            "parents_at_or_above_0_75_min": 8,
        },
        "route_precedence": [
            "PREFIX_RESPONSE_FEASIBLE",
            "PAIRWISE_UTILITY_FEASIBLE",
            "INSUFFICIENT_PARENT_DIVERSITY",
            "COUNTERFACTUAL_STRUCTURE_NOT_TRANSFERABLE",
        ],
        "conditional_f7_d": {
            "authorized_only_for_routes": ["PAIRWISE_UTILITY_FEASIBLE", "PREFIX_RESPONSE_FEASIBLE"],
            "failure_parents": 3,
            "success_parents": 3,
            "candidates_per_parent": 2,
            "candidate_selection": "outcome-blind maximum descriptor-distance pair with coordinate-id lexical tie-break",
            "parent_selection": "outcome-blind geometry-bin coverage then geometry-fingerprint lexical order",
            "handoff_fractions": [0.10, 0.25, 0.50, 0.75, 1.00],
            "repeats": 3,
            "formal_branches_max": 180,
            "full_fraction_reuse_preferred": True,
        },
        "forbidden": {"hyperparameter_search": 0, "visual_model": 0, "formal_critic": 0, "formal_selector": 0, "calibration": 0, "locked": 0, "generator_v1_mutation": 0, "generator_v2_mutation": 0, "label_mutation": 0, "threshold_mutation": 0},
    }
    protocol["protocol_sha256"] = object_hash(protocol)
    atomic_json(OUT / "F7_C_UTILITY_GRAPH_OFFLINE_PROTOCOL.json", protocol)
    print(json.dumps({"status": t0["status"], "checks": f"{len(checks)}/{len(checks)}", "protocol": protocol["protocol_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
