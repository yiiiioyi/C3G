#!/usr/bin/env python3
"""Freeze M2 Base-anchored selector feasibility before fitting any model."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

M1 = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
OUT = ROOT / "outputs/c3g_q2_r1_v1/m2_base_anchored_selector_feasibility"
PROTOCOL = OUT / "C3G_Q2_R1_M2_PROTOCOL.json"
T0 = OUT / "C3G_Q2_R1_M2_T0.json"


def load(path: Path):
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def main() -> None:
    if OUT.exists():
        raise RuntimeError("M2 output path is not fresh")
    sources = {
        "m0_method_lock": ROOT / "outputs/c3g_q2_r1_v1/m0_method_lock/C3G_Q2_R1_M0_METHOD_LOCK.json",
        "m1_protocol": M1 / "C3G_Q2_R1_M1_PROTOCOL.json",
        "m1_formal_rows": M1 / "recovery_attempt_2/execution/C3G_Q2_R1_M1_FORMAL_ROWS.jsonl",
        "m1_workload": M1 / "C3G_Q2_R1_M1_WORKLOAD.jsonl",
        "m1_completion_validation": M1 / "recovery_attempt_2/C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION_INDEPENDENT_VALIDATION.json",
        "m1_matrix": M1 / "C3G_Q2_R1_M1_OPPORTUNITY_MATRIX.json",
        "m1_gate": M1 / "C3G_Q2_R1_M1_GATE.json",
        "m1_route": M1 / "C3G_Q2_R1_M1_ROUTE.json",
        "m1_publication_validation": M1 / "C3G_Q2_R1_M1_PUBLICATION_INDEPENDENT_VALIDATION.json",
        "m1_post_audit": M1 / "C3G_Q2_R1_M1_POST_PUBLICATION_AUDIT.json",
        "geometry_rows": ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl",
        "old_m4_metrics": ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json",
        "candidate_matrix": ROOT / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json",
    }
    if not all(path.is_file() for path in sources.values()):
        raise RuntimeError("M2 source missing")
    gate, route = load(sources["m1_gate"]), load(sources["m1_route"])
    completion_validation = load(sources["m1_completion_validation"])
    publication_validation = load(sources["m1_publication_validation"])
    post_audit = load(sources["m1_post_audit"])
    checks = {
        "m1_route_authorizes_m2": route["unique_route"] == "M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN" and gate["m2_authorized"],
        "m1_96_arms_stable": gate["stable_arms"] == 96 and gate["m2_clauses"]["all_96_arms_stable"],
        "m1_parent_specific_alternative": gate["parent_specific_alternative_parents"] == [19],
        "m1_completion_valid": completion_validation["status"] == "PASS" and completion_validation["checks_passed"] == completion_validation["checks_total"] == 14,
        "m1_publication_valid": publication_validation["status"] == "PASS" and publication_validation["checks_passed"] == publication_validation["checks_total"] == 11,
        "m1_post_audit_valid": post_audit["status"] == "PASS" and post_audit["checks_passed"] == post_audit["checks_total"] == 6,
    }
    if not all(checks.values()):
        raise RuntimeError(f"M2 T0 gate failed: {[name for name, passed in checks.items() if not passed]}")
    OUT.mkdir(parents=True)
    t0 = {
        "schema_version": "c3g_q2_r1_m2_t0_v1",
        "status": "C3G_Q2_R1_M2_T0_PASS_NOT_RUN",
        "checks": checks,
        "source_hashes": {name: sha256_file(path) for name, path in sources.items()},
        "inventory": {"parents": 12, "arms_per_parent": 8, "stable_arms": 96, "formal_branches": 288, "grouped_folds": 12},
        "execution_counters": {"simulator": 0, "env_step": 0, "provider": 0, "diagnostic_model_fits": 0, "formal_critic": 0, "formal_selector": 0, "calibration": 0, "locked": 0},
    }
    t0["t0_sha256"] = sha256_json(t0)
    atomic_json(T0, t0)
    protocol = {
        "schema_version": "c3g_q2_r1_m2_protocol_v1",
        "status": "C3G_Q2_R1_M2_PREREGISTERED_BEFORE_MODEL_OUTCOMES",
        "t0_file_sha256": sha256_file(T0),
        "claim_boundary": "development-only Base-anchored selector feasibility on the 12 frozen F7 parents; not a formal Selector and not Locked generalization",
        "sample": {
            "unit": "one stable parent-arm aggregated from 3 identical terminal repeats",
            "parents": 12,
            "arms": "Base slot 0 plus Generator V1 slots 1..7",
            "target": "absolute stable terminal success; learned residual target is candidate success minus same-parent Base success",
            "candidate_outcome_used_for_parent_or_slot_selection": False,
        },
        "split": {"method": "leave-one-parent-out", "group": "canonical_row", "folds": 12, "same_parent_cross_fold": False, "random_split": False},
        "features": {
            "parent_relation": ["source_target_xy_distance_m", "initial_eef_to_bowl_distance_m", "minimum_workspace_margin_m", "source_to_target_translation_xyz_m", "source_to_target_height_relation_m"],
            "candidate_descriptor": ["candidate_index_one_hot_8", "mode_one_hot_3", "duration_over_100", "variant_scalars_5", "four_stage_target_translation_norm_and_z", "four_stage_required_translation_and_rotation"],
            "interaction": "standardized parent relation by candidate descriptor outer product",
            "tiny_deepsets_tokens": ["eef", "object", "source", "goal", "candidate_handoff_target"],
            "forbidden": ["terminal outcome as feature", "repeat identity", "canonical_row", "geometry fingerprint hash", "post-intervention trajectory", "25pct checkpoint"],
        },
        "phase_heuristic": {
            "phase_rule": "PRE_CONTACT if eef-object distance >0.08m; CONTACT if <=0.08m and object-source height <=0.03m; POST_GRASP otherwise",
            "candidate_by_phase": {"PRE_CONTACT": 2, "CONTACT": 1, "POST_GRASP": 7},
        },
        "analytic_affordance": {
            "base_score": 0.0,
            "candidate_score": "1 - mean(required_translation/0.30) - 0.25*mean(required_rotation/pi) - 0.5*workspace_risk - variant_penalties + hold/lift bonuses + 0.1*phase_match",
            "workspace_risk": "max(0,(0.12-minimum_workspace_margin)/0.12)",
            "variant_terms": {"contact_z_per_0.01": -0.15, "pregrasp_z_per_0.01": -0.10, "wrist_per_5deg": -0.05, "extra_hold_per_10": 0.05, "lift_scale_plus_0.25": 0.05},
        },
        "baselines": ["fixed_rule_candidate_1", "phase_heuristic", "analytic_affordance", "old_m4", "pairwise_linear_residual", "analytic_plus_learned_residual", "tiny_deepsets"],
        "estimators": {
            "pairwise_linear_residual": {"model": "Ridge", "alpha": 1.0, "fit_intercept": True, "target": "base-relative utility", "hyperparameter_search": False},
            "analytic_plus_learned_residual": {"model": "Ridge", "alpha": 1.0, "fit_intercept": True, "target": "base-relative utility minus analytic score", "hyperparameter_search": False},
            "tiny_deepsets": {"phi": [16, 16], "rho": [16, 8, 1], "activation": "ReLU", "pool": "sum", "loss": "BCEWithLogits", "optimizer": "Adam", "learning_rate": 0.01, "weight_decay": 0.0001, "epochs": 200, "seeds": "20260723+held_parent_index", "device": "cpu", "hyperparameter_search": False},
        },
        "abstention": {"operation": "ABSTAIN means execute/keep Base", "support_percentile_max": 0.95, "top1_score_margin_min": 0.05, "support_distance": "LOPO StandardScaler parent-relation nearest-training distance percentile"},
        "metrics": ["informative_parent_macro_pairwise_accuracy", "all_parent_macro_ndcg", "decision_top1_success_parents", "decision_top1_rescue_parents", "decision_top1_harm_parents", "decision_coverage", "oracle_regret"],
        "feasibility_gate": {"pairwise_accuracy_min": 0.70, "ndcg_min": 0.85, "decision_top1_success_parents_min": 10, "decision_top1_rescue_parents_min": 5, "decision_top1_harm_parents_max": 1, "learned_pairwise_gain_over_strongest_nonlearned_min": 0.03, "learned_top1_success_not_worse": True},
        "comparator": {"strongest_nonlearned": "maximum pairwise accuracy among fixed_rule_candidate_1, phase_heuristic, analytic_affordance, old_m4; lexical baseline order breaks ties", "tiny_deepsets": "diagnostic comparison only; cannot become the formal M5 architecture"},
        "route_precedence": ["M2_ANALYTIC_LEARNED_RESIDUAL_FEASIBLE_M3_AUTHORIZED_NOT_RUN", "M2_PAIRWISE_LINEAR_RESIDUAL_FEASIBLE_M3_AUTHORIZED_NOT_RUN", "M2_ANALYTIC_AFFORDANCE_ONLY_FEASIBLE_M3_AUTHORIZED_NOT_RUN", "M2_SELECTOR_FEASIBILITY_NEGATIVE_M3_AUTHORIZED_NOT_RUN"],
        "route_rules": {
            "M2_ANALYTIC_LEARNED_RESIDUAL_FEASIBLE_M3_AUTHORIZED_NOT_RUN": "analytic+learned residual passes all absolute gates, gain gate, and top1 non-inferiority",
            "M2_PAIRWISE_LINEAR_RESIDUAL_FEASIBLE_M3_AUTHORIZED_NOT_RUN": "pairwise linear residual passes all absolute gates, gain gate, and top1 non-inferiority",
            "M2_ANALYTIC_AFFORDANCE_ONLY_FEASIBLE_M3_AUTHORIZED_NOT_RUN": "analytic affordance passes absolute gates and is within 0.02 pairwise accuracy of old M4",
            "M2_SELECTOR_FEASIBILITY_NEGATIVE_M3_AUTHORIZED_NOT_RUN": "fallback; M3 remains authorized because Generator and Selector contributions are not mutually gated",
        },
        "forbidden": {"simulator": 0, "env_step": 0, "provider": 0, "visual_model": 0, "large_set_transformer": 0, "formal_critic": 0, "formal_selector": 0, "hyperparameter_search": 0, "generator_mutation": 0, "calibration": 0, "locked": 0},
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    atomic_json(PROTOCOL, protocol)
    print(json.dumps({"status": protocol["status"], "checks": f"{sum(checks.values())}/{len(checks)}", "fits": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
