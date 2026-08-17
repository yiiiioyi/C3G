#!/usr/bin/env python3
"""Run frozen offline same-parent counterfactual utility-graph diagnostics."""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "outputs/f7_b_harm_collection_v1"
OLD_C = ROOT / "outputs/f7_c_label_structure_diagnosis_v1"
OUT = ROOT / "outputs/f7_cd_utility_graph_feasibility_v1"
DATASET = B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json"
PROTOCOL = OUT / "F7_C_UTILITY_GRAPH_OFFLINE_PROTOCOL.json"
T0 = OUT / "F7_CD_UTILITY_GRAPH_T0.json"
FAMILIES = ("OBJECT_CENTRIC_GEOMETRY_K8", "WORLD_FRAME_GEOMETRY_K8", "MAGNITUDE_MATCHED_BLIND_K8", "OLD_TEMPORAL_RESIDUAL_K8")
PHASES = ("FROZEN_PI05_CONTINUATION", "CONTACT_THEN_CLOSE", "PRECLOSE_THEN_CONTACT")
SIDES = ("BASE_FAILURE", "BASE_SUCCESS")
UTILITY = {"STABLE_RESCUE": 1, "STABLE_SAME_SUCCESS": 1, "STABLE_HARM": 0, "STABLE_SAME_FAILURE": 0}


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def object_hash(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text())


def lines(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def self_hash(document: dict, field: str) -> bool:
    return object_hash({key: value for key, value in document.items() if key != field}) == document[field]


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def write_self_hashed(path: Path, value: dict, field: str) -> None:
    value[field] = object_hash(value)
    atomic_json(path, value)


def one(value, vocabulary) -> list[float]:
    return [float(value == item) for item in vocabulary]


def relation(parent: int, geometry: dict[int, dict]) -> np.ndarray:
    row = geometry[parent]
    rep = row["canonical_rounded_representation"]
    return np.asarray([row["source_target_xy_distance_m"], row["initial_eef_to_bowl_distance_m"], row["minimum_workspace_margin_m"], *rep["source_to_target_translation_xyz_m"], rep["source_to_target_height_relation_m"]], dtype=float)


def candidate(row: dict, descriptors: dict[int, dict]) -> np.ndarray:
    return np.asarray(one(row["family_id"], FAMILIES) + one(row["candidate_index"], range(8)) + one(descriptors[row["candidate_index"]]["mode"], PHASES), dtype=float)


def fit_probability(x_train: np.ndarray, y_train: np.ndarray, x_test: np.ndarray) -> np.ndarray:
    if len(set(y_train.tolist())) < 2:
        return np.full(len(x_test), float(np.mean(y_train)))
    model = LogisticRegression(C=1.0, penalty="l2", solver="liblinear", class_weight="balanced", max_iter=1000, random_state=20260721)
    model.fit(x_train, y_train)
    return model.predict_proba(x_test)[:, list(model.classes_).index(1)]


def variance_effects(rows: list[dict]) -> dict:
    result = {}
    for side in SIDES:
        subset = [row for row in rows if row["base_side"] == side]
        parents = sorted({row["canonical_row"] for row in subset})
        coordinates = sorted({(row["family_id"], row["candidate_index"]) for row in subset})
        lookup = {(row["canonical_row"], row["family_id"], row["candidate_index"]): UTILITY[row["label"]] for row in subset}
        y = np.asarray([[lookup[(parent, family, index)] for family, index in coordinates] for parent in parents], dtype=float)
        grand = float(y.mean())
        parent_mean, coordinate_mean = y.mean(axis=1), y.mean(axis=0)
        fitted = parent_mean[:, None] + coordinate_mean[None, :] - grand
        ss_total = float(np.sum((y - grand) ** 2))
        ss_parent = float(len(coordinates) * np.sum((parent_mean - grand) ** 2))
        ss_candidate = float(len(parents) * np.sum((coordinate_mean - grand) ** 2))
        ss_interaction = float(np.sum((y - fitted) ** 2))
        result[side] = {
            "parents": parents,
            "candidate_coordinate_count": len(coordinates),
            "grand_terminal_utility": grand,
            "sum_squares": {"total": ss_total, "parent": ss_parent, "candidate": ss_candidate, "interaction": ss_interaction},
            "effect_fraction": {"parent": ss_parent / ss_total, "candidate": ss_candidate / ss_total, "interaction": ss_interaction / ss_total},
            "decomposition_closure_error": abs(ss_total - ss_parent - ss_candidate - ss_interaction),
        }
    return result


def coordinate_consistency(rows: list[dict]) -> dict:
    result = {}
    for side in SIDES:
        subset = [row for row in rows if row["base_side"] == side]
        values = {}
        for family, index in sorted({(row["family_id"], row["candidate_index"]) for row in subset}):
            coordinate_rows = [row for row in subset if row["family_id"] == family and row["candidate_index"] == index]
            counts = Counter(row["label"] for row in coordinate_rows)
            values[f"{family}/candidate-{index:02d}"] = {"label_counts": dict(sorted(counts.items())), "consistency": max(counts.values()) / len(coordinate_rows)}
        result[side] = {"coordinates": values, "macro_consistency": float(np.mean([item["consistency"] for item in values.values()]))}
    return result


def preferences(rows: list[dict]) -> tuple[list[dict], dict]:
    records, audit = [], {}
    for parent in sorted({row["canonical_row"] for row in rows}):
        candidates = sorted([row for row in rows if row["canonical_row"] == parent and row["candidate_index"] > 0], key=lambda row: row["pair_id"])
        unequal, tied = 0, 0
        for i in range(len(candidates)):
            for j in range(i + 1, len(candidates)):
                left, right = candidates[i], candidates[j]
                lu, ru = UTILITY[left["label"]], UTILITY[right["label"]]
                if lu == ru:
                    tied += 1
                    continue
                preferred, dispreferred = (left, right) if lu > ru else (right, left)
                records.append({"parent": parent, "base_side": left["base_side"], "preferred_pair_id": preferred["pair_id"], "dispreferred_pair_id": dispreferred["pair_id"], "utility_gap": 1})
                unequal += 1
        audit[str(parent)] = {"intervention_candidates": len(candidates), "unequal_preference_pairs": unequal, "tied_pairs_excluded": tied}
    return records, audit


def ndcg(y: np.ndarray, score: np.ndarray, pair_ids: list[str]) -> float:
    order = sorted(range(len(y)), key=lambda index: (-float(score[index]), pair_ids[index]))
    ideal = sorted(range(len(y)), key=lambda index: (-int(y[index]), pair_ids[index]))
    dcg = sum(float(y[index]) / np.log2(rank + 2) for rank, index in enumerate(order))
    idcg = sum(float(y[index]) / np.log2(rank + 2) for rank, index in enumerate(ideal))
    return dcg / idcg if idcg else 1.0


def ranking_metrics(rows: list[dict], predictions: dict[str, np.ndarray]) -> dict:
    result = {}
    parents = sorted({row["canonical_row"] for row in rows})
    for model, score in predictions.items():
        per_parent = {}
        for parent in parents:
            idx = [i for i, row in enumerate(rows) if row["canonical_row"] == parent]
            y = np.asarray([UTILITY[rows[i]["label"]] for i in idx])
            p = np.asarray([score[i] for i in idx])
            ids = [rows[i]["pair_id"] for i in idx]
            comparisons = [(i, j) for i in range(len(idx)) for j in range(i + 1, len(idx)) if y[i] != y[j]]
            correct = []
            for i, j in comparisons:
                preferred, other = (i, j) if y[i] > y[j] else (j, i)
                correct.append(1.0 if p[preferred] > p[other] else (0.5 if p[preferred] == p[other] else 0.0))
            top = sorted(range(len(idx)), key=lambda local: (-float(p[local]), ids[local]))[0]
            per_parent[str(parent)] = {
                "unequal_pair_count": len(comparisons),
                "pairwise_accuracy": float(np.mean(correct)),
                "ndcg": ndcg(y, p, ids),
                "top1_pair_id": ids[top],
                "top1_terminal_utility": int(y[top]),
                "top1_is_rescue": bool(rows[idx[top]]["label"] == "STABLE_RESCUE"),
                "top1_is_harm": bool(rows[idx[top]]["label"] == "STABLE_HARM"),
            }
        side = rows[0]["base_side"]
        result[model] = {
            "parent_macro_pairwise_accuracy": float(np.mean([item["pairwise_accuracy"] for item in per_parent.values()])),
            "parent_macro_ndcg": float(np.mean([item["ndcg"] for item in per_parent.values()])),
            "top1_rescue_parents": sum(item["top1_is_rescue"] for item in per_parent.values()) if side == "BASE_FAILURE" else None,
            "top1_harm_parents": sum(item["top1_is_harm"] for item in per_parent.values()) if side == "BASE_SUCCESS" else None,
            "per_parent": per_parent,
        }
    return result


def run_side(side: str, all_rows: list[dict], relation_by_parent: dict[int, np.ndarray], descriptors: dict[int, dict], old_m4: dict[str, float]) -> tuple[dict, int]:
    rows = sorted([row for row in all_rows if row["base_side"] == side and row["candidate_index"] > 0], key=lambda row: row["pair_id"])
    parents = sorted({row["canonical_row"] for row in rows})
    y = np.asarray([UTILITY[row["label"]] for row in rows])
    candidate_x = np.stack([candidate(row, descriptors) for row in rows])
    relation_x = np.stack([relation_by_parent[row["canonical_row"]] for row in rows])
    predictions = {name: np.zeros(len(rows)) for name in ("candidate_linear", "interaction_linear", "coordinate_prior", "old_static_m4")}
    fits, folds = 0, []
    for held in parents:
        train_idx = np.asarray([i for i, row in enumerate(rows) if row["canonical_row"] != held])
        test_idx = np.asarray([i for i, row in enumerate(rows) if row["canonical_row"] == held])
        predictions["candidate_linear"][test_idx] = fit_probability(candidate_x[train_idx], y[train_idx], candidate_x[test_idx]); fits += 1
        scaler = StandardScaler().fit(relation_x[train_idx])
        train_rel, test_rel = scaler.transform(relation_x[train_idx]), scaler.transform(relation_x[test_idx])
        train_inter = np.concatenate([candidate_x[train_idx], train_rel, (train_rel[:, :, None] * candidate_x[train_idx][:, None, :]).reshape(len(train_idx), -1)], axis=1)
        test_inter = np.concatenate([candidate_x[test_idx], test_rel, (test_rel[:, :, None] * candidate_x[test_idx][:, None, :]).reshape(len(test_idx), -1)], axis=1)
        predictions["interaction_linear"][test_idx] = fit_probability(train_inter, y[train_idx], test_inter); fits += 1
        prior = defaultdict(list)
        for index in train_idx:
            prior[(rows[index]["family_id"], rows[index]["candidate_index"])].append(int(y[index]))
        predictions["coordinate_prior"][test_idx] = [float(np.mean(prior[(rows[index]["family_id"], rows[index]["candidate_index"])])) for index in test_idx]
        predictions["old_static_m4"][test_idx] = [old_m4[rows[index]["pair_id"]] for index in test_idx]
        folds.append({"held_out_parent": held, "train_parents": [parent for parent in parents if parent != held], "test_candidates": len(test_idx)})
    metrics = ranking_metrics(rows, predictions)
    return {
        "base_side": side,
        "candidate_count": len(rows),
        "parents": parents,
        "folds": folds,
        "metrics": metrics,
        "predictions": [{"pair_id": row["pair_id"], "canonical_row": row["canonical_row"], "family_id": row["family_id"], "candidate_index": row["candidate_index"], "label": row["label"], "terminal_utility": UTILITY[row["label"]], "score": {name: float(values[index]) for name, values in predictions.items()}} for index, row in enumerate(rows)],
    }, fits


def prefix_ranking(side: str, all_rows: list[dict], prior_early: dict, old_m4: dict[str, float]) -> dict:
    rows = sorted([row for row in all_rows if row["base_side"] == side and row["candidate_index"] > 0], key=lambda row: row["pair_id"])
    task = "rescue" if side == "BASE_FAILURE" else "harm"
    source = {row["pair_id"]: row for row in prior_early["tasks"][task]["predictions"]}
    predictions = {name: np.zeros(len(rows)) for name in ("old_static_m4", "prefix_10pct", "prefix_25pct")}
    for index, row in enumerate(rows):
        published = source[row["pair_id"]]["probability"]
        if side == "BASE_FAILURE":
            predictions["old_static_m4"][index] = old_m4[row["pair_id"]]
            predictions["prefix_10pct"][index] = published["prefix_10pct"]
            predictions["prefix_25pct"][index] = published["prefix_25pct"]
        else:
            predictions["old_static_m4"][index] = 1.0 - old_m4[row["pair_id"]]
            predictions["prefix_10pct"][index] = 1.0 - published["prefix_10pct"]
            predictions["prefix_25pct"][index] = 1.0 - published["prefix_25pct"]
    return {"base_side": side, "source_task": task, "candidate_count": len(rows), "metrics": ranking_metrics(rows, predictions), "predictions": [{"pair_id": row["pair_id"], "canonical_row": row["canonical_row"], "label": row["label"], "terminal_utility": UTILITY[row["label"]], "score": {name: float(values[index]) for name, values in predictions.items()}} for index, row in enumerate(rows)]}


def main() -> None:
    targets = [OUT / name for name in ("F7_C_UTILITY_STRUCTURE_AUDIT.json", "F7_C_PAIRWISE_PREFERENCES.json", "F7_C_PAIRWISE_FEASIBILITY.json", "F7_C_EXISTING_PREFIX_UTILITY_AUDIT.json", "F7_C_UTILITY_GRAPH_ROUTE.json")]
    if any(path.exists() for path in targets):
        raise RuntimeError("offline utility result already exists")
    t0, protocol = load(T0), load(PROTOCOL)
    if not self_hash(t0, "t0_sha256") or not self_hash(protocol, "protocol_sha256"):
        raise RuntimeError("T0/protocol hash mismatch")
    dataset = load(DATASET); rows = dataset["rows"]
    geometry = {row["canonical_row"]: row for row in lines(ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl")}
    descriptors = {row["candidate_index"]: row for row in load(ROOT / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json")["descriptors"]}
    relation_by_parent = {parent: relation(parent, geometry) for parent in sorted({row["canonical_row"] for row in rows})}
    structure = {
        "schema_version": "c3g_f7_c_utility_structure_audit_v1",
        "status": "PASS",
        "row_count": len(rows),
        "parent_family_candidate_label_table": [{key: row[key] for key in ("pair_id", "canonical_row", "base_side", "family_id", "candidate_index", "label")} | {"terminal_utility": UTILITY[row["label"]]} for row in rows],
        "family_index_cross_parent_consistency": coordinate_consistency(rows),
        "variance_effects": variance_effects(rows),
        "mutation_counts": {"labels": 0, "candidate_indices": 0, "thresholds": 0},
    }
    write_self_hashed(targets[0], structure, "structure_sha256")
    preference_rows, preference_audit = preferences(rows)
    preferences_doc = {"schema_version": "c3g_f7_c_pairwise_preferences_v1", "status": "PASS", "preference_count": len(preference_rows), "preferences": preference_rows, "per_parent_audit": preference_audit}
    write_self_hashed(targets[1], preferences_doc, "preferences_sha256")

    lopo = load(B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json")
    old_prob = {task: {row["pair_id"]: row["probability"]["M4"] for row in lopo[task]["predictions"]} for task in ("rescue", "harm")}
    failure, failure_fits = run_side("BASE_FAILURE", rows, relation_by_parent, descriptors, old_prob["rescue"])
    harm_utility = {pair_id: 1.0 - probability for pair_id, probability in old_prob["harm"].items()}
    success, success_fits = run_side("BASE_SUCCESS", rows, relation_by_parent, descriptors, harm_utility)
    pg = protocol["pairwise_feasibility_gate"]
    fm, sm = failure["metrics"][protocol["pairwise_primary_model"]], success["metrics"][protocol["pairwise_primary_model"]]
    pairwise_pass = fm["parent_macro_pairwise_accuracy"] >= pg["pairwise_accuracy_min_each_side"] and sm["parent_macro_pairwise_accuracy"] >= pg["pairwise_accuracy_min_each_side"] and fm["parent_macro_ndcg"] >= pg["ndcg_min_each_side"] and sm["parent_macro_ndcg"] >= pg["ndcg_min_each_side"] and fm["top1_rescue_parents"] >= pg["top1_rescue_parents_min"] and sm["top1_harm_parents"] <= pg["top1_harm_parents_max"]
    pairwise = {"schema_version": "c3g_f7_c_pairwise_feasibility_v1", "status": "PASS", "primary_model": protocol["pairwise_primary_model"], "base_failure": failure, "base_success": success, "gate": pg, "pairwise_utility_feasible": pairwise_pass, "diagnostic_model_fits": failure_fits + success_fits, "hyperparameter_searches": 0}
    write_self_hashed(targets[2], pairwise, "pairwise_sha256")

    previous_route = load(OLD_C / "F7_C_DIAGNOSIS_ROUTE.json")
    previous_early_path = OLD_C / "F7_C_EARLY_RESPONSE_AUDIT.json"
    if previous_route["early_sha256"] != file_hash(previous_early_path):
        raise RuntimeError("prior prefix audit hash mismatch")
    prior_early = load(previous_early_path)
    prefix_failure = prefix_ranking("BASE_FAILURE", rows, prior_early, old_prob["rescue"])
    prefix_success = prefix_ranking("BASE_SUCCESS", rows, prior_early, old_prob["harm"])
    eg = protocol["prefix"]["feasibility_gate"]
    def gain(side_doc, metric):
        return side_doc["metrics"]["prefix_25pct"][metric] - side_doc["metrics"]["old_static_m4"][metric]
    prefix_pass = gain(prefix_failure, "parent_macro_pairwise_accuracy") >= eg["pairwise_accuracy_gain_min_each_side"] and gain(prefix_success, "parent_macro_pairwise_accuracy") >= eg["pairwise_accuracy_gain_min_each_side"] and gain(prefix_failure, "parent_macro_ndcg") >= eg["ndcg_gain_min_each_side"] and gain(prefix_success, "parent_macro_ndcg") >= eg["ndcg_gain_min_each_side"] and prefix_failure["metrics"]["prefix_25pct"]["top1_rescue_parents"] >= eg["top1_rescue_parents_min"] and prefix_success["metrics"]["prefix_25pct"]["top1_harm_parents"] <= eg["top1_harm_parents_max"]
    prefix = {"schema_version": "c3g_f7_c_existing_prefix_utility_audit_v1", "status": "PASS", "source_early_audit_sha256": file_hash(previous_early_path), "new_env_steps": 0, "base_failure": prefix_failure, "base_success": prefix_success, "primary_checkpoint": "25pct", "gains_vs_old_static_m4": {"base_failure": {"pairwise_accuracy": gain(prefix_failure, "parent_macro_pairwise_accuracy"), "ndcg": gain(prefix_failure, "parent_macro_ndcg")}, "base_success": {"pairwise_accuracy": gain(prefix_success, "parent_macro_pairwise_accuracy"), "ndcg": gain(prefix_success, "parent_macro_ndcg")}}, "gate": eg, "prefix_response_feasible": prefix_pass}
    write_self_hashed(targets[3], prefix, "prefix_sha256")

    old_support_path = OLD_C / "F7_C_SUPPORT_DOMAIN_AUDIT.json"
    if previous_route["support_sha256"] != file_hash(old_support_path):
        raise RuntimeError("prior support audit hash mismatch")
    insufficient = load(old_support_path)["insufficient_parent_diversity"]
    if prefix_pass:
        route_status = "PREFIX_RESPONSE_FEASIBLE"
    elif pairwise_pass:
        route_status = "PAIRWISE_UTILITY_FEASIBLE"
    elif insufficient:
        route_status = "INSUFFICIENT_PARENT_DIVERSITY"
    else:
        route_status = "COUNTERFACTUAL_STRUCTURE_NOT_TRANSFERABLE"
    route = {"schema_version": "c3g_f7_c_utility_graph_route_v1", "status": route_status, "route_precedence": protocol["route_precedence"], "protocol_sha256": file_hash(PROTOCOL), "structure_sha256": file_hash(targets[0]), "preferences_sha256": file_hash(targets[1]), "pairwise_sha256": file_hash(targets[2]), "prefix_sha256": file_hash(targets[3]), "decision_inputs": {"prefix_response_feasible": prefix_pass, "pairwise_utility_feasible": pairwise_pass, "insufficient_parent_diversity": insufficient}, "f7_d_authorized": route_status in protocol["conditional_f7_d"]["authorized_only_for_routes"], "execution_counters": {"diagnostic_model_fits": failure_fits + success_fits, "hyperparameter_search": 0, "simulator": 0, "env_step": 0, "provider": 0, "visual_model": 0, "critic": 0, "selector": 0, "calibration": 0, "locked": 0, "generator_mutation": 0}}
    write_self_hashed(targets[4], route, "route_sha256")
    report = "## Material Passport\n\n- Schema: ARS-9\n- Type: Experiment Result / offline diagnostic\n- Verification Status: ANALYZED_PENDING_INDEPENDENT_VALIDATION\n\n# F7-C Same-Parent Utility Graph Offline Diagnosis\n\n" + f"- Route: `{route_status}`\n- Pairwise feasible: `{pairwise_pass}`\n- Prefix feasible: `{prefix_pass}`\n- F7-D authorized: `{route['f7_d_authorized']}`\n- Diagnostic fits: `{failure_fits + success_fits}`; hyperparameter searches: `0`.\n"
    (OUT / "F7_C_UTILITY_GRAPH_OFFLINE_REPORT.md").write_text(report)
    print(json.dumps({"status": route_status, "pairwise": pairwise_pass, "prefix": prefix_pass, "f7_d_authorized": route["f7_d_authorized"], "fits": failure_fits + success_fits}, sort_keys=True))


if __name__ == "__main__":
    main()
