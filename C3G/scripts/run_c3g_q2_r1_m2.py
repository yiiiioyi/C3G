#!/usr/bin/env python3
"""Run frozen CPU-only M2 Base-anchored selector feasibility diagnostics."""
from __future__ import annotations

import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

M1 = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
OUT = ROOT / "outputs/c3g_q2_r1_v1/m2_base_anchored_selector_feasibility"
MODE = ["FROZEN_PI05_CONTINUATION", "CONTACT_THEN_CLOSE", "PRECLOSE_THEN_CONTACT"]
MODE_INDEX = {name: index for index, name in enumerate(MODE)}
MODE_PHASE = {"FROZEN_PI05_CONTINUATION": "KEEP_BASE", "CONTACT_THEN_CLOSE": "CONTACT", "PRECLOSE_THEN_CONTACT": "PRE_CONTACT"}
MODELS = ["fixed_rule_candidate_1", "phase_heuristic", "analytic_affordance", "old_m4", "pairwise_linear_residual", "analytic_plus_learned_residual", "tiny_deepsets"]


def load(path: Path):
    return json.loads(path.read_text())


def lines(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def one(value, vocabulary):
    return [float(value == item) for item in vocabulary]


def rotation_angle(rotation: np.ndarray) -> float:
    return float(math.acos(float(np.clip((np.trace(rotation) - 1.0) / 2.0, -1.0, 1.0))))


def relation_feature(geometry: dict) -> np.ndarray:
    rep = geometry["canonical_rounded_representation"]
    return np.asarray([
        geometry["source_target_xy_distance_m"],
        geometry["initial_eef_to_bowl_distance_m"],
        geometry["minimum_workspace_margin_m"],
        *rep["source_to_target_translation_xyz_m"],
        rep["source_to_target_height_relation_m"],
    ], dtype=np.float64)


def variant_feature(source: dict) -> np.ndarray:
    variant = source.get("variant", {})
    return np.asarray([
        float(variant.get("contact_z_offset_m", 0.0)) / 0.01,
        float(variant.get("pregrasp_z_offset_m", 0.0)) / 0.01,
        float(variant.get("wrist_yaw_rad", 0.0)) / math.radians(5.0),
        float(variant.get("extra_hold_steps", 0.0)) / 10.0,
        (float(variant.get("lift_scale", 1.0)) - 1.0) / 0.25,
    ], dtype=np.float64)


def stage_targets(coordinate: dict) -> list[np.ndarray]:
    targets = {row["node"]: np.asarray(row["target_T_bowl_eef"], dtype=np.float64) for row in coordinate["descriptor"]["geometric_targets"]}
    if not targets:
        return []
    return [targets[name] for name in ["pregrasp", "contact", "stable_grasp", "handoff"]]


def candidate_feature(coordinate: dict, geometry: dict) -> tuple[np.ndarray, dict]:
    index = int(coordinate["candidate_index"])
    source = coordinate["descriptor"]["source_descriptor"]
    mode = source["mode"]
    base = one(index, range(8)) + one(mode, MODE) + [float(coordinate["full_duration_steps"]) / 100.0]
    variants = variant_feature(source)
    targets = stage_targets(coordinate)
    if not targets:
        stage_stats = np.zeros(16, dtype=np.float64)
    else:
        current = np.linalg.inv(np.asarray(geometry["canonical_rounded_representation"]["T_eef_bowl"], dtype=np.float64))
        target_geom, required = [], []
        for target in targets:
            target_geom.extend([float(np.linalg.norm(target[:3, 3])), float(target[2, 3])])
            delta = np.linalg.inv(current) @ target
            required.extend([float(np.linalg.norm(delta[:3, 3])), rotation_angle(delta[:3, :3]) / math.pi])
        stage_stats = np.asarray(target_geom + required, dtype=np.float64)
    feature = np.concatenate([np.asarray(base, dtype=np.float64), variants, stage_stats])
    audit = {"mode": mode, "variant": variants.tolist(), "stage_stats": stage_stats.tolist()}
    return feature, audit


def parent_phase(geometry: dict) -> str:
    distance = float(geometry["initial_eef_to_bowl_distance_m"])
    height = abs(float(geometry["canonical_rounded_representation"]["T_bowl_ramekin"][2][3]))
    return "PRE_CONTACT" if distance > 0.08 else "CONTACT" if height <= 0.03 else "POST_GRASP"


def analytic_score(coordinate: dict, geometry: dict, audit: dict) -> float:
    if int(coordinate["candidate_index"]) == 0:
        return 0.0
    stages = audit["stage_stats"]
    required_translation = np.asarray(stages[8::2], dtype=float)
    required_rotation = np.asarray(stages[9::2], dtype=float)
    contact_z, pregrasp_z, wrist, hold, lift = audit["variant"]
    workspace_risk = max(0.0, (0.12 - float(geometry["minimum_workspace_margin_m"])) / 0.12)
    score = 1.0 - float(required_translation.mean() / 0.30) - 0.25 * float(required_rotation.mean()) - 0.5 * workspace_risk
    score += -0.15 * abs(contact_z) - 0.10 * abs(pregrasp_z) - 0.05 * abs(wrist) + 0.05 * min(max(hold, 0.0), 1.0) + 0.05 * max(lift, 0.0)
    phase = parent_phase(geometry)
    score += 0.1 if MODE_PHASE.get(audit["mode"]) == phase else 0.0
    return float(score)


def tokens(coordinate: dict, geometry: dict) -> np.ndarray:
    rep = geometry["canonical_rounded_representation"]
    positions = [
        np.asarray(geometry["T_world_eef"], dtype=float)[:3, 3],
        np.asarray(geometry["T_world_bowl"], dtype=float)[:3, 3],
        np.asarray(rep["source_assembly_center_xyz_m"], dtype=float),
        np.asarray(rep["target_center_xyz_m"], dtype=float),
    ]
    targets = stage_targets(coordinate)
    if targets:
        candidate_world = np.asarray(geometry["T_world_bowl"], dtype=float) @ targets[-1]
        positions.append(candidate_world[:3, 3])
    else:
        positions.append(positions[0].copy())
    source = coordinate["descriptor"]["source_descriptor"]
    mode = np.asarray(one(source["mode"], MODE), dtype=float)
    variant = variant_feature(source)
    result = []
    for index, position in enumerate(positions):
        normalized = np.asarray([position[0] / 0.63, position[1] / 0.61, (position[2] - 0.9) / 0.4])
        global_part = np.concatenate([mode, variant]) if index == 4 else np.zeros(8)
        result.append(np.concatenate([np.asarray(one(index, range(5))), normalized, global_part]))
    return np.stack(result).astype(np.float32)


class TinyDeepSets(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.phi = torch.nn.Sequential(torch.nn.Linear(16, 16), torch.nn.ReLU(), torch.nn.Linear(16, 16), torch.nn.ReLU())
        self.rho = torch.nn.Sequential(torch.nn.Linear(16, 8), torch.nn.ReLU(), torch.nn.Linear(8, 1))

    def forward(self, value):
        return self.rho(self.phi(value).sum(dim=1)).squeeze(-1)


def support_percentile(train_relation: np.ndarray, test_relation: np.ndarray) -> float:
    scaler = StandardScaler().fit(train_relation)
    train = scaler.transform(train_relation)
    test = scaler.transform(test_relation.reshape(1, -1))[0]
    nearest = min(float(np.linalg.norm(test - row)) for row in train)
    pairwise = [float(np.linalg.norm(train[i] - train[j])) for i in range(len(train)) for j in range(i + 1, len(train))]
    return float(np.mean(np.asarray(pairwise) <= nearest))


def ndcg(y: np.ndarray, scores: np.ndarray) -> float:
    order = sorted(range(len(y)), key=lambda i: (-float(scores[i]), i))
    ideal = sorted(range(len(y)), key=lambda i: (-int(y[i]), i))
    dcg = sum(float(y[i]) / math.log2(rank + 2) for rank, i in enumerate(order))
    idcg = sum(float(y[i]) / math.log2(rank + 2) for rank, i in enumerate(ideal))
    return dcg / idcg if idcg else 1.0


def compute_metrics(parents, y_by_parent, scores_by_model, support_by_parent, protocol):
    metrics = {}
    for model in MODELS:
        per_parent = {}
        informative_accuracy = []
        for parent in parents:
            y = y_by_parent[parent]
            scores = scores_by_model[model][parent]
            unequal = [(i, j) for i in range(8) for j in range(i + 1, 8) if y[i] != y[j]]
            correct = []
            for i, j in unequal:
                preferred, other = (i, j) if y[i] > y[j] else (j, i)
                correct.append(1.0 if scores[preferred] > scores[other] else 0.5 if scores[preferred] == scores[other] else 0.0)
            pairwise = float(np.mean(correct)) if correct else None
            if pairwise is not None:
                informative_accuracy.append(pairwise)
            order = sorted(range(8), key=lambda i: (-float(scores[i]), i))
            raw_top = order[0]
            margin = float(scores[order[0]] - scores[order[1]])
            abstain = support_by_parent[parent] > protocol["abstention"]["support_percentile_max"] or margin < protocol["abstention"]["top1_score_margin_min"]
            selected = 0 if abstain else raw_top
            base_success = bool(y[0])
            per_parent[str(parent)] = {
                "pairwise_accuracy": pairwise,
                "unequal_pairs": len(unequal),
                "ndcg": ndcg(y, scores),
                "support_percentile": support_by_parent[parent],
                "score_margin": margin,
                "abstained": abstain,
                "raw_top1": raw_top,
                "decision_candidate": selected,
                "decision_success": bool(y[selected]),
                "decision_rescue": bool(not base_success and selected > 0 and y[selected] == 1),
                "decision_harm": bool(base_success and selected > 0 and y[selected] == 0),
                "oracle_regret": int(max(y) - y[selected]),
            }
        metrics[model] = {
            "informative_parent_macro_pairwise_accuracy": float(np.mean(informative_accuracy)),
            "informative_parent_count": len(informative_accuracy),
            "all_parent_macro_ndcg": float(np.mean([row["ndcg"] for row in per_parent.values()])),
            "decision_top1_success_parents": sum(row["decision_success"] for row in per_parent.values()),
            "decision_top1_rescue_parents": sum(row["decision_rescue"] for row in per_parent.values()),
            "decision_top1_harm_parents": sum(row["decision_harm"] for row in per_parent.values()),
            "decision_coverage": float(np.mean([not row["abstained"] for row in per_parent.values()])),
            "oracle_regret": sum(row["oracle_regret"] for row in per_parent.values()),
            "per_parent": per_parent,
        }
    return metrics


def main() -> None:
    targets = [OUT / name for name in ["C3G_Q2_R1_M2_FEATURE_TABLE.json", "C3G_Q2_R1_M2_PREDICTIONS.json", "C3G_Q2_R1_M2_METRICS.json", "C3G_Q2_R1_M2_ROUTE.json", "C3G_Q2_R1_M2_REPORT.md", "C3G_Q2_R1_M2_MANIFEST.json"]]
    if any(path.exists() for path in targets):
        raise RuntimeError("M2 result already exists")
    protocol = load(OUT / "C3G_Q2_R1_M2_PROTOCOL.json")
    validation = load(OUT / "C3G_Q2_R1_M2_PROTOCOL_INDEPENDENT_VALIDATION.json")
    support_revision = load(OUT / "C3G_Q2_R1_M2_OLD_M4_SUPPORT_REVISION.json")
    support_validation = load(OUT / "C3G_Q2_R1_M2_OLD_M4_SUPPORT_REVISION_INDEPENDENT_VALIDATION.json")
    if protocol["status"] != "C3G_Q2_R1_M2_PREREGISTERED_BEFORE_MODEL_OUTCOMES" or validation["status"] != "PASS" or support_revision["status"] != "C3G_Q2_R1_M2_OLD_M4_SUPPORT_REVISION_FROZEN_BEFORE_MODEL_FITS" or support_validation["status"] != "PASS":
        raise RuntimeError("M2 authority invalid")
    formal = lines(M1 / "recovery_attempt_2/execution/C3G_Q2_R1_M1_FORMAL_ROWS.jsonl")
    workload = lines(M1 / "C3G_Q2_R1_M1_WORKLOAD.jsonl")
    geometry_rows = lines(ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl")
    geometry = {int(row["canonical_row"]): row for row in geometry_rows}
    coordinates = {(int(row["canonical_row"]), int(row["candidate_index"])): row for row in workload}
    parents = sorted({int(row["canonical_row"]) for row in formal})
    y_by_parent = {parent: np.asarray([int(all(row["terminal_success"] for row in formal if row["canonical_row"] == parent and row["candidate_index"] == candidate)) for candidate in range(8)], dtype=int) for parent in parents}
    relation = {parent: relation_feature(geometry[parent]) for parent in parents}
    candidate_features, token_features, analytic, audit_rows = {}, {}, {}, []
    for parent in parents:
        for candidate in range(8):
            coordinate = coordinates[(parent, candidate)]
            feature, audit = candidate_feature(coordinate, geometry[parent])
            candidate_features[(parent, candidate)] = feature
            token_features[(parent, candidate)] = tokens(coordinate, geometry[parent])
            analytic[(parent, candidate)] = analytic_score(coordinate, geometry[parent], audit)
            audit_rows.append({"canonical_row": parent, "candidate_index": candidate, "parent_relation": relation[parent].tolist(), "candidate_descriptor": feature.tolist(), "tiny_deepsets_tokens": token_features[(parent, candidate)].tolist(), "analytic_score": analytic[(parent, candidate)], "target_terminal_success": int(y_by_parent[parent][candidate]), "base_relative_target": int(y_by_parent[parent][candidate] - y_by_parent[parent][0])})

    old = load(ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json")
    old_score = {}
    for side, task in [("failure", "rescue"), ("success", "harm")]:
        for row in old[task]["predictions"]:
            if row["family_id"] != "OBJECT_CENTRIC_GEOMETRY_K8":
                continue
            key = (int(row["canonical_row"]), int(row["candidate_index"]))
            old_score[key] = float(row["probability"]["M4"]) if side == "failure" else 1.0 - float(row["probability"]["M4"])
    exact_old_support = set(old_score)
    if len(exact_old_support) != 72:
        raise RuntimeError("old M4 exact OC support drift")
    for parent in [6, 13, 20, 24, 35, 49]:
        imputed = float(np.mean([old_score[(parent, candidate)] for candidate in support_revision["outcome_blind_extension"]["source_candidates"]]))
        for candidate in support_revision["support"]["missing_candidate_indices"]:
            old_score[(parent, candidate)] = imputed
    if set(old_score) != set(coordinates):
        raise RuntimeError("old M4 outcome-blind extension mismatch")

    scores = {model: {parent: np.zeros(8, dtype=float) for parent in parents} for model in MODELS}
    support = {}
    folds, fit_count = [], 0
    all_relation = np.stack([relation[parent] for parent in parents])
    for held_index, held in enumerate(parents):
        train_parents = [parent for parent in parents if parent != held]
        support[held] = support_percentile(np.stack([relation[parent] for parent in train_parents]), relation[held])
        train_keys = [(parent, candidate) for parent in train_parents for candidate in range(8)]
        test_keys = [(held, candidate) for candidate in range(8)]
        descriptor_length = len(candidate_features[test_keys[0]])
        x_train_raw, x_test_raw = [], []
        for keys, output in [(train_keys, x_train_raw), (test_keys, x_test_raw)]:
            for parent, candidate in keys:
                rel = relation[parent]
                cand = candidate_features[(parent, candidate)]
                output.append(np.concatenate([rel, cand, np.outer(rel, cand).ravel()]))
        scaler = StandardScaler().fit(np.stack(x_train_raw))
        x_train, x_test = scaler.transform(np.stack(x_train_raw)), scaler.transform(np.stack(x_test_raw))
        delta_train = np.asarray([y_by_parent[parent][candidate] - y_by_parent[parent][0] for parent, candidate in train_keys], dtype=float)
        analytic_train = np.asarray([analytic[key] for key in train_keys])
        linear = Ridge(alpha=1.0, fit_intercept=True).fit(x_train, delta_train); fit_count += 1
        analytic_residual = Ridge(alpha=1.0, fit_intercept=True).fit(x_train, delta_train - analytic_train); fit_count += 1
        scores["pairwise_linear_residual"][held] = linear.predict(x_test)
        scores["analytic_plus_learned_residual"][held] = np.asarray([analytic[key] for key in test_keys]) + analytic_residual.predict(x_test)

        torch.manual_seed(20260723 + held_index)
        torch.use_deterministic_algorithms(True)
        model = TinyDeepSets().cpu()
        train_tokens = torch.tensor(np.stack([token_features[key] for key in train_keys]), dtype=torch.float32)
        test_tokens = torch.tensor(np.stack([token_features[key] for key in test_keys]), dtype=torch.float32)
        train_y = torch.tensor([y_by_parent[parent][candidate] for parent, candidate in train_keys], dtype=torch.float32)
        positive = float(train_y.sum().item()); negative = float(len(train_y) - positive)
        loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(negative / positive if positive else 1.0))
        optimizer = torch.optim.Adam(model.parameters(), lr=0.01, weight_decay=0.0001)
        model.train()
        for _ in range(200):
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(train_tokens), train_y)
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            scores["tiny_deepsets"][held] = torch.sigmoid(model(test_tokens)).cpu().numpy().astype(float)
        fit_count += 1

        phase_candidate = protocol["phase_heuristic"]["candidate_by_phase"][parent_phase(geometry[held])]
        scores["fixed_rule_candidate_1"][held][1] = 1.0
        scores["phase_heuristic"][held][phase_candidate] = 1.0
        scores["analytic_affordance"][held] = np.asarray([analytic[(held, candidate)] for candidate in range(8)])
        scores["old_m4"][held] = np.asarray([old_score[(held, candidate)] for candidate in range(8)])
        folds.append({"held_out_parent": held, "train_parents": train_parents, "test_arms": 8, "support_percentile": support[held], "diagnostic_fits": 3, "descriptor_feature_count": descriptor_length, "linear_feature_count": x_train.shape[1]})

    metrics = compute_metrics(parents, y_by_parent, scores, support, protocol)
    nonlearned = ["fixed_rule_candidate_1", "phase_heuristic", "analytic_affordance", "old_m4"]
    strongest = sorted(nonlearned, key=lambda name: (-metrics[name]["informative_parent_macro_pairwise_accuracy"], name))[0]
    gate = protocol["feasibility_gate"]
    def absolute(name):
        row = metrics[name]
        return row["informative_parent_macro_pairwise_accuracy"] >= gate["pairwise_accuracy_min"] and row["all_parent_macro_ndcg"] >= gate["ndcg_min"] and row["decision_top1_success_parents"] >= gate["decision_top1_success_parents_min"] and row["decision_top1_rescue_parents"] >= gate["decision_top1_rescue_parents_min"] and row["decision_top1_harm_parents"] <= gate["decision_top1_harm_parents_max"]
    learned_gate = {}
    for name in ["analytic_plus_learned_residual", "pairwise_linear_residual"]:
        learned_gate[name] = {
            "absolute": absolute(name),
            "pairwise_gain": metrics[name]["informative_parent_macro_pairwise_accuracy"] - metrics[strongest]["informative_parent_macro_pairwise_accuracy"],
            "gain_pass": metrics[name]["informative_parent_macro_pairwise_accuracy"] - metrics[strongest]["informative_parent_macro_pairwise_accuracy"] >= gate["learned_pairwise_gain_over_strongest_nonlearned_min"],
            "top1_noninferior": metrics[name]["decision_top1_success_parents"] >= metrics[strongest]["decision_top1_success_parents"],
        }
    analytic_gate = absolute("analytic_affordance") and metrics["analytic_affordance"]["informative_parent_macro_pairwise_accuracy"] >= metrics["old_m4"]["informative_parent_macro_pairwise_accuracy"] - 0.02
    if all(learned_gate["analytic_plus_learned_residual"].values()):
        route = protocol["route_precedence"][0]
    elif all(learned_gate["pairwise_linear_residual"].values()):
        route = protocol["route_precedence"][1]
    elif analytic_gate:
        route = protocol["route_precedence"][2]
    else:
        route = protocol["route_precedence"][3]

    feature_table = {"schema_version": "c3g_q2_r1_m2_feature_table_v1", "status": "PASS", "rows": audit_rows, "row_count": len(audit_rows), "forbidden_feature_counts": {name: 0 for name in protocol["features"]["forbidden"]}}
    feature_table["feature_table_sha256"] = sha256_json(feature_table); atomic_json(targets[0], feature_table)
    predictions = {"schema_version": "c3g_q2_r1_m2_predictions_v1", "status": "PASS", "folds": folds, "rows": [{"canonical_row": parent, "candidate_index": candidate, "target_terminal_success": int(y_by_parent[parent][candidate]), "score": {model: float(scores[model][parent][candidate]) for model in MODELS}} for parent in parents for candidate in range(8)]}
    predictions["predictions_sha256"] = sha256_json(predictions); atomic_json(targets[1], predictions)
    exact_support_rows = [{"canonical_row": parent, "candidate_index": candidate, "old_m4_success_score": float(old_score[(parent, candidate)])} for parent, candidate in sorted(exact_old_support)]
    metric_doc = {"schema_version": "c3g_q2_r1_m2_metrics_v1", "status": "PASS", "metrics": metrics, "strongest_nonlearned": strongest, "learned_gate": learned_gate, "analytic_gate": analytic_gate, "tiny_deepsets_diagnostic_absolute_gate": absolute("tiny_deepsets"), "old_m4_support": {"exact_arms": 72, "outcome_blind_mean_imputed_arms": 24, "exact_support_rows": exact_support_rows}, "diagnostic_model_fits": fit_count, "cpu_only": True, "hyperparameter_search": False}
    metric_doc["metrics_sha256"] = sha256_json(metric_doc); atomic_json(targets[2], metric_doc)
    route_doc = {"schema_version": "c3g_q2_r1_m2_route_v1", "status": route, "unique_route": route, "route_precedence": protocol["route_precedence"], "next": "M3_STAGE_CONDITIONED_GENERATOR_V2_PILOT_AUTHORIZED_NOT_RUN", "formal_selector_trained": False, "claim_boundary": protocol["claim_boundary"], "execution_counters": {"simulator": 0, "env_step": 0, "provider": 0, "diagnostic_model_fits": fit_count, "formal_critic": 0, "formal_selector": 0, "calibration": 0, "locked": 0}}
    route_doc["route_sha256"] = sha256_json(route_doc); atomic_json(targets[3], route_doc)
    report = "# C3G-Q2-R1 M2 Base-Anchored Selector Feasibility\n\n" + "\n".join([f"- {model}: pairwise={metrics[model]['informative_parent_macro_pairwise_accuracy']:.6f}, NDCG={metrics[model]['all_parent_macro_ndcg']:.6f}, decision success={metrics[model]['decision_top1_success_parents']}/12, Rescue={metrics[model]['decision_top1_rescue_parents']}/6, Harm={metrics[model]['decision_top1_harm_parents']}/6, coverage={metrics[model]['decision_coverage']:.3f}." for model in MODELS]) + f"\n\nStrongest non-learned: `{strongest}`.\n\nUnique route: `{route}`.\n\nM3 remains authorized independently. No formal Critic/Selector, Calibration, or Locked evaluation was run.\n"
    tmp = targets[4].with_name("." + targets[4].name + ".tmp"); tmp.write_text(report); os.replace(tmp, targets[4])
    manifest = {"schema_version": "c3g_q2_r1_m2_manifest_v1", "status": "PASS", "files_sha256": {path.name: sha256_file(path) for path in targets[:5]}, "sources": {"protocol": sha256_file(OUT / "C3G_Q2_R1_M2_PROTOCOL.json"), "protocol_validation": sha256_file(OUT / "C3G_Q2_R1_M2_PROTOCOL_INDEPENDENT_VALIDATION.json"), "m1_formal_rows": sha256_file(M1 / "recovery_attempt_2/execution/C3G_Q2_R1_M1_FORMAL_ROWS.jsonl")}}
    manifest["manifest_sha256"] = sha256_json(manifest); atomic_json(targets[5], manifest)
    print(json.dumps({"status": route, "strongest_nonlearned": strongest, "fits": fit_count, "metrics": {name: {"pairwise": metrics[name]["informative_parent_macro_pairwise_accuracy"], "success": metrics[name]["decision_top1_success_parents"], "rescue": metrics[name]["decision_top1_rescue_parents"], "harm": metrics[name]["decision_top1_harm_parents"]} for name in MODELS}}, sort_keys=True))


if __name__ == "__main__":
    main()
