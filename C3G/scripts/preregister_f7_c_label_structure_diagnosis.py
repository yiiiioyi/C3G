#!/usr/bin/env python3
"""Freeze F7-C offline diagnosis evidence, features, gates, and route precedence."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "outputs/f7_b_harm_collection_v1"
OUT = ROOT / "outputs/f7_c_label_structure_diagnosis_v1"

SOURCES = {
    "dataset": B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json",
    "dataset_validator": B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json",
    "dataset_post_audit": B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_POST_AUDIT.json",
    "dataset_route": B / "F7_B_COUNTERFACTUAL_DATASET_ROUTE.json",
    "lopo_protocol": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_PROTOCOL.json",
    "lopo_metrics": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json",
    "lopo_route": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_ROUTE.json",
    "lopo_validator": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_INDEPENDENT_VALIDATION.json",
    "geometry_rows": ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl",
    "geometry_bins": ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_bin_assignments.jsonl",
    "failure_mapping": ROOT / "outputs/f6_r2_task5_geometry_generalization/candidate_family_mapping.jsonl",
    "success_mapping": B / "F7_B_HARM_CANDIDATE_MAPPING.jsonl",
    "candidate_matrix": ROOT / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json",
}


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def object_hash(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def main() -> None:
    t0_path = OUT / "F7_C_T0_EVIDENCE_LOCK.json"
    protocol_path = OUT / "F7_C_DIAGNOSIS_PROTOCOL.json"
    if t0_path.exists() or protocol_path.exists():
        raise RuntimeError("F7-C T0/protocol already frozen")
    for name, path in SOURCES.items():
        if not path.is_file():
            raise RuntimeError(f"missing source {name}: {path}")

    dataset = load(SOURCES["dataset"])
    dataset_validation = load(SOURCES["dataset_validator"])
    post_audit = load(SOURCES["dataset_post_audit"])
    dataset_route = load(SOURCES["dataset_route"])
    lopo_route = load(SOURCES["lopo_route"])
    lopo_validation = load(SOURCES["lopo_validator"])
    expected_labels = {
        "STABLE_HARM": 35,
        "STABLE_RESCUE": 59,
        "STABLE_SAME_FAILURE": 133,
        "STABLE_SAME_SUCCESS": 61,
        "UNSTABLE": 0,
    }
    actual_labels = dataset["statistics"]["overall_label_inventory"]
    checks = {
        "dataset_288": dataset["pair_count"] == len(dataset["rows"]) == 288,
        "labels_frozen": actual_labels == expected_labels,
        "dataset_validation_pass": dataset_validation["status"] == "PASS" and dataset_validation["checks_passed"] == dataset_validation["checks_total"] == 21,
        "post_audit_pass": post_audit["status"] == "PASS" and post_audit["checks_passed"] == post_audit["checks_total"] == 9,
        "dataset_route_ready": dataset_route["status"] == "F7_B_COUNTERFACTUAL_DATASET_READY_NOT_TRAINED",
        "lopo_route_locked": lopo_route["status"] == "F7_B_COUNTERFACTUAL_LABEL_NOT_LEARNABLE",
        "lopo_validation_pass": lopo_validation["status"] == "PASS" and lopo_validation["checks_passed"] == lopo_validation["checks_total"] == 13,
    }
    if not all(checks.values()):
        raise RuntimeError(f"T0 evidence mismatch: {[k for k, v in checks.items() if not v]}")

    OUT.mkdir(parents=True, exist_ok=False)
    source_hashes = {name: file_hash(path) for name, path in SOURCES.items()}
    t0 = {
        "schema_version": "c3g_f7_c_label_diagnosis_t0_v1",
        "status": "F7_C_LABEL_DIAGNOSIS_T0_PASS_NOT_RUN",
        "source_hashes": source_hashes,
        "checks": checks,
        "pair_count": 288,
        "label_inventory": expected_labels,
        "execution_counters": {
            "simulator_rollouts": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "baseline_model_fits": 0,
            "visual_model_fits": 0,
            "critic_fits": 0,
            "selector_fits": 0,
            "calibration_runs": 0,
            "locked_runs": 0,
            "timing_handoff_formal_branches": 0,
            "generator_v1_mutations": 0,
        },
    }
    t0["t0_sha256"] = object_hash(t0)
    atomic_json(t0_path, t0)

    protocol = {
        "schema_version": "c3g_f7_c_label_diagnosis_protocol_v1",
        "status": "FROZEN_BEFORE_T1_LABEL_STRUCTURE_READ",
        "t0_file_sha256": file_hash(t0_path),
        "sample_unit": "parent-family-candidate pair; repeats are read-only feature provenance",
        "tasks": {
            "rescue": {"side": "BASE_FAILURE", "positive": "STABLE_RESCUE", "negative": "STABLE_SAME_FAILURE", "parents": 6},
            "harm": {"side": "BASE_SUCCESS", "positive": "STABLE_HARM", "negative": "STABLE_SAME_SUCCESS", "parents": 6},
        },
        "lopo": {"group": "canonical_row", "folds_per_task": 6, "random_split": False},
        "relation_features": [
            "source_target_xy_distance_m",
            "initial_eef_to_bowl_distance_m",
            "minimum_workspace_margin_m",
            "source_to_target_translation_x_m",
            "source_to_target_translation_y_m",
            "source_to_target_translation_z_m",
            "source_to_target_height_relation_m",
        ],
        "candidate_features": ["family_one_hot_4", "candidate_index_one_hot_8", "phase_descriptor_one_hot_3"],
        "phase_descriptor": {
            "source": "frozen candidate_matrix mode",
            "vocabulary": ["FROZEN_PI05_CONTINUATION", "CONTACT_THEN_CLOSE", "PRECLOSE_THEN_CONTACT"],
        },
        "support_domain": {
            "preprocessing": "StandardScaler fit on five training-parent relation vectors only",
            "distance": "Euclidean",
            "nearest_parent": "minimum distance; canonical_row ascending tie-break",
            "support_percentile": "held-out nearest distance percentile among all pairwise training-parent distances",
            "neighborhood_label_agreement": "same family and candidate index label agreement with nearest training parent",
            "insufficient_parent_diversity_gate": {
                "median_support_percentile_min": 0.75,
                "parents_at_or_above_percentile_min": 8,
                "required_primary_tasks": "both",
            },
        },
        "baselines": {
            "candidate_only": "fixed logistic regression on candidate features",
            "parent_only": "fixed logistic regression on relation features",
            "interaction": "fixed logistic regression on relation + candidate + full relation-by-candidate outer product",
            "nearest_parent": "deterministic nearest relation parent, exact family/index label lookup",
        },
        "fixed_estimator": {
            "library": "scikit-learn",
            "estimator": "LogisticRegression",
            "C": 1.0,
            "penalty": "l2",
            "solver": "liblinear",
            "class_weight": "balanced",
            "max_iter": 1000,
            "random_state": 20260721,
        },
        "prefix_response": {
            "eligibility": "candidate_index > 0 and all three existing branch logs contain at least 98 post-parent steps",
            "fixed_branch_steps": {"10pct": 39, "25pct": 98},
            "primary_checkpoint": "25pct",
            "features_per_repeat": [
                "maximum_stage_rank_normalized",
                "contact_fraction",
                "grasp_fraction",
                "stable_on_plate_fraction",
                "drop_slip_fraction",
                "last_vertical_displacement",
                "max_abs_vertical_displacement",
                "translation_action_norm_mean",
                "rotation_action_norm_mean",
                "endpoint_action_norm",
                "family_intervention_fraction",
                "pi05_continuation_fraction",
            ],
            "repeat_aggregation": ["mean", "standard_deviation"],
            "model": "fixed logistic regression on relation + candidate + prefix features",
            "static_reference": "published F7-B M4 predictions restricted to identical eligible pairs",
        },
        "shared_pass_gate": {
            "parent_macro_auprc_gain_min": 0.05,
            "better_held_out_parents_min": 4,
            "positive_gain_families_min": 2,
            "ece_max": 0.20,
            "must_pass_both_primary_tasks": True,
        },
        "route_precedence": [
            "F7_C_PREFIX_RESPONSE_GATE_FEASIBLE",
            "F7_C_SUPPORT_RETRIEVAL_FEASIBLE",
            "F7_C_INSUFFICIENT_PARENT_DIVERSITY",
            "F7_C_STATIC_GATE_UNLEARNABLE",
        ],
        "forbidden": {
            "simulator": 0,
            "env_step": 0,
            "provider": 0,
            "timing_handoff_formal": 0,
            "calibration": 0,
            "locked": 0,
            "visual_model": 0,
            "critic": 0,
            "selector": 0,
            "generator_v1_mutation": 0,
            "label_mutation": 0,
            "threshold_mutation": 0,
            "hyperparameter_search": 0,
        },
    }
    protocol["protocol_sha256"] = object_hash(protocol)
    atomic_json(protocol_path, protocol)
    print(json.dumps({"status": t0["status"], "checks": f"{len(checks)}/{len(checks)}", "protocol": protocol["protocol_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
