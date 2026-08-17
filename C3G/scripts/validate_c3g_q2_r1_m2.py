#!/usr/bin/env python3
"""Independently recompute M2 metrics, abstention decisions, gates, and route."""
from __future__ import annotations

import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

OUT = ROOT / "outputs/c3g_q2_r1_v1/m2_base_anchored_selector_feasibility"
TARGET = OUT / "C3G_Q2_R1_M2_INDEPENDENT_VALIDATION.json"
MODELS = ["fixed_rule_candidate_1", "phase_heuristic", "analytic_affordance", "old_m4", "pairwise_linear_residual", "analytic_plus_learned_residual", "tiny_deepsets"]


def load(path: Path):
    return json.loads(path.read_text())


def ndcg(y, scores):
    order = sorted(range(8), key=lambda i: (-scores[i], i))
    ideal = sorted(range(8), key=lambda i: (-y[i], i))
    dcg = sum(y[i] / math.log2(rank + 2) for rank, i in enumerate(order))
    idcg = sum(y[i] / math.log2(rank + 2) for rank, i in enumerate(ideal))
    return dcg / idcg if idcg else 1.0


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("M2 validation already exists")
    protocol = load(OUT / "C3G_Q2_R1_M2_PROTOCOL.json")
    features = load(OUT / "C3G_Q2_R1_M2_FEATURE_TABLE.json")
    predictions = load(OUT / "C3G_Q2_R1_M2_PREDICTIONS.json")
    metrics = load(OUT / "C3G_Q2_R1_M2_METRICS.json")
    route = load(OUT / "C3G_Q2_R1_M2_ROUTE.json")
    manifest = load(OUT / "C3G_Q2_R1_M2_MANIFEST.json")
    checks = {
        "feature_self_hash": sha256_json({k: v for k, v in features.items() if k != "feature_table_sha256"}) == features["feature_table_sha256"],
        "predictions_self_hash": sha256_json({k: v for k, v in predictions.items() if k != "predictions_sha256"}) == predictions["predictions_sha256"],
        "metrics_self_hash": sha256_json({k: v for k, v in metrics.items() if k != "metrics_sha256"}) == metrics["metrics_sha256"],
        "route_self_hash": sha256_json({k: v for k, v in route.items() if k != "route_sha256"}) == route["route_sha256"],
        "manifest_self_hash": sha256_json({k: v for k, v in manifest.items() if k != "manifest_sha256"}) == manifest["manifest_sha256"],
        "manifest_files_exact": all(sha256_file(OUT / name) == digest for name, digest in manifest["files_sha256"].items()),
        "inventory_exact": features["row_count"] == len(features["rows"]) == len(predictions["rows"]) == 96 and len(predictions["folds"]) == 12,
        "forbidden_features_zero": all(value == 0 for value in features["forbidden_feature_counts"].values()),
        "lopo_grouped_exact": all(len(fold["train_parents"]) == 11 and fold["held_out_parent"] not in fold["train_parents"] and fold["test_arms"] == 8 and fold["diagnostic_fits"] == 3 for fold in predictions["folds"]),
        "old_m4_support_exact": metrics["old_m4_support"]["exact_arms"] == 72 and metrics["old_m4_support"]["outcome_blind_mean_imputed_arms"] == 24 and len(metrics["old_m4_support"]["exact_support_rows"]) == 72,
        "fit_budget_exact": metrics["diagnostic_model_fits"] == 36 and metrics["cpu_only"] and not metrics["hyperparameter_search"],
    }
    support = {fold["held_out_parent"]: fold["support_percentile"] for fold in predictions["folds"]}
    rows = {(row["canonical_row"], row["candidate_index"]): row for row in predictions["rows"]}
    parents = sorted({parent for parent, _ in rows})
    recomputed = {}
    for model in MODELS:
        per_parent, informative = {}, []
        for parent in parents:
            y = [rows[(parent, candidate)]["target_terminal_success"] for candidate in range(8)]
            scores = [rows[(parent, candidate)]["score"][model] for candidate in range(8)]
            unequal = [(i, j) for i in range(8) for j in range(i + 1, 8) if y[i] != y[j]]
            correct = []
            for i, j in unequal:
                preferred, other = (i, j) if y[i] > y[j] else (j, i)
                correct.append(1.0 if scores[preferred] > scores[other] else 0.5 if scores[preferred] == scores[other] else 0.0)
            pairwise = float(np.mean(correct)) if correct else None
            if pairwise is not None:
                informative.append(pairwise)
            order = sorted(range(8), key=lambda i: (-scores[i], i))
            margin = scores[order[0]] - scores[order[1]]
            abstained = support[parent] > protocol["abstention"]["support_percentile_max"] or margin < protocol["abstention"]["top1_score_margin_min"]
            selected = 0 if abstained else order[0]
            per_parent[str(parent)] = {
                "pairwise_accuracy": pairwise,
                "unequal_pairs": len(unequal),
                "ndcg": ndcg(y, scores),
                "support_percentile": support[parent],
                "score_margin": margin,
                "abstained": abstained,
                "raw_top1": order[0],
                "decision_candidate": selected,
                "decision_success": bool(y[selected]),
                "decision_rescue": bool(not y[0] and selected > 0 and y[selected]),
                "decision_harm": bool(y[0] and selected > 0 and not y[selected]),
                "oracle_regret": max(y) - y[selected],
            }
        recomputed[model] = {
            "informative_parent_macro_pairwise_accuracy": float(np.mean(informative)),
            "informative_parent_count": len(informative),
            "all_parent_macro_ndcg": float(np.mean([row["ndcg"] for row in per_parent.values()])),
            "decision_top1_success_parents": sum(row["decision_success"] for row in per_parent.values()),
            "decision_top1_rescue_parents": sum(row["decision_rescue"] for row in per_parent.values()),
            "decision_top1_harm_parents": sum(row["decision_harm"] for row in per_parent.values()),
            "decision_coverage": float(np.mean([not row["abstained"] for row in per_parent.values()])),
            "oracle_regret": sum(row["oracle_regret"] for row in per_parent.values()),
            "per_parent": per_parent,
        }
    checks["all_metrics_recomputed"] = recomputed == metrics["metrics"]
    nonlearned = ["fixed_rule_candidate_1", "phase_heuristic", "analytic_affordance", "old_m4"]
    strongest = sorted(nonlearned, key=lambda name: (-recomputed[name]["informative_parent_macro_pairwise_accuracy"], name))[0]
    gate = protocol["feasibility_gate"]
    def absolute(name):
        row = recomputed[name]
        return row["informative_parent_macro_pairwise_accuracy"] >= gate["pairwise_accuracy_min"] and row["all_parent_macro_ndcg"] >= gate["ndcg_min"] and row["decision_top1_success_parents"] >= gate["decision_top1_success_parents_min"] and row["decision_top1_rescue_parents"] >= gate["decision_top1_rescue_parents_min"] and row["decision_top1_harm_parents"] <= gate["decision_top1_harm_parents_max"]
    learned_gate = {}
    for name in ["analytic_plus_learned_residual", "pairwise_linear_residual"]:
        gain = recomputed[name]["informative_parent_macro_pairwise_accuracy"] - recomputed[strongest]["informative_parent_macro_pairwise_accuracy"]
        learned_gate[name] = {"absolute": absolute(name), "pairwise_gain": gain, "gain_pass": gain >= gate["learned_pairwise_gain_over_strongest_nonlearned_min"], "top1_noninferior": recomputed[name]["decision_top1_success_parents"] >= recomputed[strongest]["decision_top1_success_parents"]}
    analytic_gate = absolute("analytic_affordance") and recomputed["analytic_affordance"]["informative_parent_macro_pairwise_accuracy"] >= recomputed["old_m4"]["informative_parent_macro_pairwise_accuracy"] - 0.02
    if all(learned_gate["analytic_plus_learned_residual"][key] for key in ["absolute", "gain_pass", "top1_noninferior"]):
        expected_route = protocol["route_precedence"][0]
    elif all(learned_gate["pairwise_linear_residual"][key] for key in ["absolute", "gain_pass", "top1_noninferior"]):
        expected_route = protocol["route_precedence"][1]
    elif analytic_gate:
        expected_route = protocol["route_precedence"][2]
    else:
        expected_route = protocol["route_precedence"][3]
    checks["gates_recomputed"] = strongest == metrics["strongest_nonlearned"] and learned_gate == metrics["learned_gate"] and analytic_gate == metrics["analytic_gate"]
    checks["unique_route_recomputed"] = expected_route == route["unique_route"] == route["status"] and route["route_precedence"] == protocol["route_precedence"]
    checks["hard_stops_zero"] = route["execution_counters"]["simulator"] == route["execution_counters"]["env_step"] == route["execution_counters"]["provider"] == route["execution_counters"]["formal_critic"] == route["execution_counters"]["formal_selector"] == route["execution_counters"]["calibration"] == route["execution_counters"]["locked"] == 0 and not route["formal_selector_trained"]
    status = "PASS" if all(checks.values()) else "FAIL"
    result = {"schema_version": "c3g_q2_r1_m2_validation_v1", "status": status, "checks": checks, "checks_passed": sum(checks.values()), "checks_total": len(checks), "recomputed_route": expected_route, "recomputed_strongest_nonlearned": strongest, "validation_execution": {"simulator": 0, "env_step": 0, "provider": 0, "model_fits": 0, "calibration": 0, "locked": 0}}
    result["validation_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}", "route": expected_route}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("M2 validation failed")


if __name__ == "__main__":
    main()
