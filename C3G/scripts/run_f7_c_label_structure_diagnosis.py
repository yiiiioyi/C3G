#!/usr/bin/env python3
"""Run the frozen read-only F7-C counterfactual label structure diagnosis."""

from __future__ import annotations

import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "outputs/f7_b_harm_collection_v1"
OUT = ROOT / "outputs/f7_c_label_structure_diagnosis_v1"
DATASET = B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json"
GEOMETRY = ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl"
BINS = ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_bin_assignments.jsonl"
MATRIX = ROOT / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json"
LOPO = B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json"
T0 = OUT / "F7_C_T0_EVIDENCE_LOCK.json"
PROTOCOL = OUT / "F7_C_DIAGNOSIS_PROTOCOL.json"
FAMILIES = ("OBJECT_CENTRIC_GEOMETRY_K8", "WORLD_FRAME_GEOMETRY_K8", "MAGNITUDE_MATCHED_BLIND_K8", "OLD_TEMPORAL_RESIDUAL_K8")
SLUG = dict(zip(FAMILIES, ("oc", "world", "blind", "residual")))
PHASES = ("FROZEN_PI05_CONTINUATION", "CONTACT_THEN_CLOSE", "PRECLOSE_THEN_CONTACT")
TASKS = {
    "rescue": ("BASE_FAILURE", "STABLE_RESCUE", "STABLE_SAME_FAILURE"),
    "harm": ("BASE_SUCCESS", "STABLE_HARM", "STABLE_SAME_SUCCESS"),
}
LABELS = ("STABLE_RESCUE", "STABLE_HARM", "STABLE_SAME_SUCCESS", "STABLE_SAME_FAILURE", "UNSTABLE")
STAGES = {f"S{i}": i for i in range(7)}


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


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def one(value, vocabulary) -> list[float]:
    return [float(value == item) for item in vocabulary]


def self_hashed(path: Path, value: dict, field: str) -> None:
    value[field] = object_hash(value)
    atomic_json(path, value)


def phase_for(index: int, descriptors: dict[int, dict]) -> str:
    return str(descriptors[index]["mode"])


def relation_features(parent: int, geometry: dict[int, dict]) -> list[float]:
    row = geometry[parent]
    rep = row["canonical_rounded_representation"]
    return [
        float(row["source_target_xy_distance_m"]),
        float(row["initial_eef_to_bowl_distance_m"]),
        float(row["minimum_workspace_margin_m"]),
        *[float(x) for x in rep["source_to_target_translation_xyz_m"]],
        float(rep["source_to_target_height_relation_m"]),
    ]


def candidate_features(row: dict, descriptors: dict[int, dict]) -> list[float]:
    return one(row["family_id"], FAMILIES) + one(row["candidate_index"], range(8)) + one(phase_for(row["candidate_index"], descriptors), PHASES)


def label_table(rows: list[dict], key) -> dict:
    table: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        value = key(row) if callable(key) else row[key]
        table[str(value)][row["label"]] += 1
    return {name: {label: counts.get(label, 0) for label in LABELS} for name, counts in sorted(table.items())}


def ratio_table(rows: list[dict]) -> dict:
    result = {}
    for parent in sorted({row["canonical_row"] for row in rows}):
        subset = [row for row in rows if row["canonical_row"] == parent]
        counts = Counter(row["label"] for row in subset)
        total = len(subset)
        result[str(parent)] = {
            "base_side": subset[0]["base_side"],
            "pair_count": total,
            "rescue_ratio": counts["STABLE_RESCUE"] / total,
            "harm_ratio": counts["STABLE_HARM"] / total,
            "same_ratio": (counts["STABLE_SAME_FAILURE"] + counts["STABLE_SAME_SUCCESS"]) / total,
            "label_counts": {label: counts.get(label, 0) for label in LABELS},
        }
    return result


def coordinate_consistency(rows: list[dict]) -> dict:
    result = {}
    for side in ("BASE_FAILURE", "BASE_SUCCESS"):
        side_rows = [row for row in rows if row["base_side"] == side]
        coordinates = {}
        for family, index in sorted({(row["family_id"], row["candidate_index"]) for row in side_rows}):
            subset = [row for row in side_rows if row["family_id"] == family and row["candidate_index"] == index]
            counts = Counter(row["label"] for row in subset)
            majority, majority_count = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0]
            coordinates[f"{family}/candidate-{index:02d}"] = {
                "parent_count": len(subset),
                "label_counts": dict(sorted(counts.items())),
                "majority_label": majority,
                "cross_parent_consistency": majority_count / len(subset),
            }
        values = [row["cross_parent_consistency"] for row in coordinates.values()]
        result[side] = {"coordinates": coordinates, "macro_consistency": float(np.mean(values)), "minimum_consistency": min(values)}
    return result


def relation_support(task_rows: list[dict], relation_by_parent: dict[int, np.ndarray], gate: dict) -> dict:
    parents = sorted({row["canonical_row"] for row in task_rows})
    folds = []
    all_agreements = []
    for held in parents:
        train = [parent for parent in parents if parent != held]
        raw = np.stack([relation_by_parent[parent] for parent in train])
        scaler = StandardScaler().fit(raw)
        train_x = scaler.transform(raw)
        held_x = scaler.transform(relation_by_parent[held][None, :])[0]
        distances = [(float(np.linalg.norm(held_x - train_x[i])), parent) for i, parent in enumerate(train)]
        nearest_distance, nearest = sorted(distances, key=lambda item: (item[0], item[1]))[0]
        pairwise = [float(np.linalg.norm(train_x[i] - train_x[j])) for i in range(len(train)) for j in range(i + 1, len(train))]
        percentile = float(np.mean(np.asarray(pairwise) <= nearest_distance))
        held_rows = [row for row in task_rows if row["canonical_row"] == held]
        train_lookup = {(row["family_id"], row["candidate_index"]): row["label"] for row in task_rows if row["canonical_row"] == nearest}
        agreements = [float(train_lookup[(row["family_id"], row["candidate_index"])] == row["label"]) for row in held_rows]
        all_agreements.extend(agreements)
        folds.append({
            "held_out_parent": held,
            "train_parents": train,
            "nearest_parent": nearest,
            "nearest_distance": nearest_distance,
            "support_percentile": percentile,
            "neighborhood_label_agreement": float(np.mean(agreements)),
            "matched_pair_count": len(agreements),
        })
    percentiles = [fold["support_percentile"] for fold in folds]
    threshold = gate["median_support_percentile_min"]
    return {
        "folds": folds,
        "median_support_percentile": float(np.median(percentiles)),
        "parents_at_or_above_0_75": sum(value >= threshold for value in percentiles),
        "neighborhood_label_agreement": float(np.mean(all_agreements)),
    }


def branch_path(row: dict, repeat: int) -> Path:
    root = ROOT / ("outputs/f6_r2_task5_geometry_generalization/branches" if row["base_side"] == "BASE_FAILURE" else "outputs/f7_b_harm_collection_v1/branches")
    return root / SLUG[row["family_id"]] / f"row-{row['canonical_row']:02d}" / f"candidate-{row['candidate_index']:02d}" / f"repeat-{repeat}" / "step_rows.jsonl"


def stage_rank(value: str) -> int:
    prefix = value.split("_", 1)[0]
    return STAGES.get(prefix, 0)


def prefix_repeat_features(step_rows: list[dict], count: int) -> list[float]:
    sample = step_rows[:count]
    evidence = [row["evidence"] for row in sample]
    actions = np.asarray([row["environment_action"] for row in sample], dtype=float)
    displacements = np.asarray([float(item["bowl_vertical_displacement_from_initial"]) for item in evidence])
    return [
        max(stage_rank(str(item["maximum_reached_stage"])) for item in evidence) / 6.0,
        float(np.mean([item["gripper_to_bowl_contact"] for item in evidence])),
        float(np.mean([item["bowl_grasp_state"] for item in evidence])),
        float(np.mean([item["bowl_stable_on_plate_evidence"] for item in evidence])),
        float(np.mean([item["drop_slip_event"] for item in evidence])),
        float(displacements[-1]),
        float(np.max(np.abs(displacements))),
        float(np.mean(np.linalg.norm(actions[:, :3], axis=1))),
        float(np.mean(np.linalg.norm(actions[:, 3:6], axis=1))),
        float(np.linalg.norm(actions[-1, :6])),
        float(np.mean([row["phase"] == "family_intervention" for row in sample])),
        float(np.mean([row["phase"] == "pi05_continuation" for row in sample])),
    ]


def prefix_features(row: dict, count: int) -> tuple[list[float], dict]:
    repeat_values = []
    lengths = []
    hashes = []
    for repeat in range(3):
        path = branch_path(row, repeat)
        if not path.is_file():
            raise RuntimeError(f"missing prefix log: {path}")
        step_rows = lines(path)
        lengths.append(len(step_rows))
        hashes.append(file_hash(path))
        if len(step_rows) < count:
            raise RuntimeError(f"short prefix log: {path} has {len(step_rows)} < {count}")
        repeat_values.append(prefix_repeat_features(step_rows, count))
    values = np.asarray(repeat_values, dtype=float)
    return np.concatenate([values.mean(axis=0), values.std(axis=0)]).tolist(), {"lengths": lengths, "sha256": hashes}


def fit_probability(x_train: np.ndarray, y_train: np.ndarray, x_test: np.ndarray) -> np.ndarray:
    if len(set(y_train.tolist())) < 2:
        return np.full(len(x_test), float(np.mean(y_train)))
    model = LogisticRegression(C=1.0, penalty="l2", solver="liblinear", class_weight="balanced", max_iter=1000, random_state=20260721)
    model.fit(x_train, y_train)
    return model.predict_proba(x_test)[:, list(model.classes_).index(1)]


def ece(y: np.ndarray, p: np.ndarray) -> float:
    value = 0.0
    for index in range(10):
        low, high = index / 10, (index + 1) / 10
        mask = (p >= low) & ((p < high) if index < 9 else (p <= high))
        if mask.any():
            value += float(mask.mean()) * abs(float(y[mask].mean()) - float(p[mask].mean()))
    return value


def prediction_metrics(rows: list[dict], y: np.ndarray, predictions: dict[str, np.ndarray]) -> dict:
    parents = sorted({row["canonical_row"] for row in rows})
    metrics = {}
    for model, probability in predictions.items():
        per_parent, per_family = {}, {}
        for parent in parents:
            idx = np.asarray([i for i, row in enumerate(rows) if row["canonical_row"] == parent])
            py, pp = y[idx], probability[idx]
            per_parent[str(parent)] = {
                "auprc": float(average_precision_score(py, pp)),
                "auroc": float(roc_auc_score(py, pp)) if len(set(py.tolist())) > 1 else None,
                "ece_10": ece(py, pp),
            }
        for family in FAMILIES:
            idx = np.asarray([i for i, row in enumerate(rows) if row["family_id"] == family])
            per_family[family] = {"auprc": float(average_precision_score(y[idx], probability[idx])), "ece_10": ece(y[idx], probability[idx])}
        metrics[model] = {
            "parent_macro_auprc": float(np.mean([item["auprc"] for item in per_parent.values()])),
            "parent_macro_auroc": float(np.mean([item["auroc"] for item in per_parent.values() if item["auroc"] is not None])),
            "global_auprc": float(average_precision_score(y, probability)),
            "global_ece_10": ece(y, probability),
            "per_parent": per_parent,
            "per_family": per_family,
        }
    return metrics


def gate_comparison(metrics: dict, model: str, reference: str, gate: dict) -> dict:
    parents = sorted(metrics[model]["per_parent"], key=int)
    families = list(FAMILIES)
    gain = metrics[model]["parent_macro_auprc"] - metrics[reference]["parent_macro_auprc"]
    result = {
        "model": model,
        "reference": reference,
        "parent_macro_auprc_gain": gain,
        "better_held_out_parents": sum(metrics[model]["per_parent"][parent]["auprc"] > metrics[reference]["per_parent"][parent]["auprc"] for parent in parents),
        "positive_gain_families": sum(metrics[model]["per_family"][family]["auprc"] > metrics[reference]["per_family"][family]["auprc"] for family in families),
        "ece_10": metrics[model]["global_ece_10"],
    }
    result["pass"] = (
        result["parent_macro_auprc_gain"] >= gate["parent_macro_auprc_gain_min"]
        and result["better_held_out_parents"] >= gate["better_held_out_parents_min"]
        and result["positive_gain_families"] >= gate["positive_gain_families_min"]
        and result["ece_10"] <= gate["ece_max"]
    )
    return result


def run_task(name: str, all_rows: list[dict], relation_by_parent: dict[int, np.ndarray], descriptors: dict[int, dict], static_predictions: dict[str, float], gate: dict) -> tuple[dict, dict, int]:
    side, positive, negative = TASKS[name]
    rows = [row for row in all_rows if row["base_side"] == side and row["label"] in (positive, negative)]
    parents = sorted({row["canonical_row"] for row in rows})
    y = np.asarray([int(row["label"] == positive) for row in rows])
    relations = np.asarray([relation_by_parent[row["canonical_row"]] for row in rows])
    candidates = np.asarray([candidate_features(row, descriptors) for row in rows])
    predictions = {model: np.zeros(len(rows)) for model in ("candidate_only", "parent_only", "interaction", "nearest_parent")}
    folds = []
    model_fits = 0
    for held in parents:
        train_idx = np.asarray([i for i, row in enumerate(rows) if row["canonical_row"] != held])
        test_idx = np.asarray([i for i, row in enumerate(rows) if row["canonical_row"] == held])
        scaler = StandardScaler().fit(relations[train_idx])
        train_rel, test_rel = scaler.transform(relations[train_idx]), scaler.transform(relations[test_idx])
        train_cand, test_cand = candidates[train_idx], candidates[test_idx]
        train_inter = np.concatenate([train_rel, train_cand, (train_rel[:, :, None] * train_cand[:, None, :]).reshape(len(train_idx), -1)], axis=1)
        test_inter = np.concatenate([test_rel, test_cand, (test_rel[:, :, None] * test_cand[:, None, :]).reshape(len(test_idx), -1)], axis=1)
        for model, x_train, x_test in (
            ("candidate_only", train_cand, test_cand),
            ("parent_only", train_rel, test_rel),
            ("interaction", train_inter, test_inter),
        ):
            predictions[model][test_idx] = fit_probability(x_train, y[train_idx], x_test)
            model_fits += 1
        train_parents = [parent for parent in parents if parent != held]
        parent_raw = np.stack([relation_by_parent[parent] for parent in train_parents])
        parent_x = scaler.transform(parent_raw)
        held_x = scaler.transform(relation_by_parent[held][None, :])[0]
        nearest = sorted([(float(np.linalg.norm(held_x - parent_x[i])), parent) for i, parent in enumerate(train_parents)], key=lambda item: (item[0], item[1]))[0][1]
        lookup = {(row["family_id"], row["candidate_index"]): int(row["label"] == positive) for row in rows if row["canonical_row"] == nearest}
        predictions["nearest_parent"][test_idx] = [lookup[(rows[i]["family_id"], rows[i]["candidate_index"])] for i in test_idx]
        folds.append({"held_out_parent": held, "train_parents": train_parents, "test_pairs": len(test_idx), "nearest_parent": nearest})
    metrics = prediction_metrics(rows, y, predictions)
    simplified = max(("candidate_only", "parent_only"), key=lambda model: metrics[model]["parent_macro_auprc"])
    comparisons = {
        "interaction": gate_comparison(metrics, "interaction", simplified, gate),
        "nearest_parent": gate_comparison(metrics, "nearest_parent", "candidate_only", gate),
    }
    baseline = {
        "task": name,
        "pair_count": len(rows),
        "positive_count": int(y.sum()),
        "parents": parents,
        "folds": folds,
        "metrics": metrics,
        "best_simple_static": simplified,
        "comparisons": comparisons,
        "predictions": [
            {"pair_id": row["pair_id"], "canonical_row": row["canonical_row"], "family_id": row["family_id"], "candidate_index": row["candidate_index"], "target": int(y[i]), "probability": {model: float(values[i]) for model, values in predictions.items()}}
            for i, row in enumerate(rows)
        ],
    }

    eligible = [row for row in rows if row["candidate_index"] > 0]
    eligible_y = np.asarray([int(row["label"] == positive) for row in eligible])
    eligible_rel = np.asarray([relation_by_parent[row["canonical_row"]] for row in eligible])
    eligible_cand = np.asarray([candidate_features(row, descriptors) for row in eligible])
    prefix_values, provenance = {}, {}
    for checkpoint, count in (("10pct", 39), ("25pct", 98)):
        values = []
        for row in eligible:
            feature, proof = prefix_features(row, count)
            values.append(feature)
            provenance.setdefault(row["pair_id"], proof)
        prefix_values[checkpoint] = np.asarray(values)
    prefix_predictions = {"static_m4": np.asarray([static_predictions[row["pair_id"]] for row in eligible]), "prefix_10pct": np.zeros(len(eligible)), "prefix_25pct": np.zeros(len(eligible))}
    prefix_folds = []
    for held in parents:
        train_idx = np.asarray([i for i, row in enumerate(eligible) if row["canonical_row"] != held])
        test_idx = np.asarray([i for i, row in enumerate(eligible) if row["canonical_row"] == held])
        rel_scaler = StandardScaler().fit(eligible_rel[train_idx])
        train_rel, test_rel = rel_scaler.transform(eligible_rel[train_idx]), rel_scaler.transform(eligible_rel[test_idx])
        for checkpoint in ("10pct", "25pct"):
            prefix_scaler = StandardScaler().fit(prefix_values[checkpoint][train_idx])
            train_prefix = prefix_scaler.transform(prefix_values[checkpoint][train_idx])
            test_prefix = prefix_scaler.transform(prefix_values[checkpoint][test_idx])
            x_train = np.concatenate([train_rel, eligible_cand[train_idx], train_prefix], axis=1)
            x_test = np.concatenate([test_rel, eligible_cand[test_idx], test_prefix], axis=1)
            prefix_predictions[f"prefix_{checkpoint}"][test_idx] = fit_probability(x_train, eligible_y[train_idx], x_test)
            model_fits += 1
        prefix_folds.append({"held_out_parent": held, "train_parents": [parent for parent in parents if parent != held], "test_pairs": len(test_idx)})
    prefix_metrics = prediction_metrics(eligible, eligible_y, prefix_predictions)
    comparisons_prefix = {
        checkpoint: gate_comparison(prefix_metrics, f"prefix_{checkpoint}", "static_m4", gate) for checkpoint in ("10pct", "25pct")
    }
    prefix = {
        "task": name,
        "eligible_pair_count": len(eligible),
        "excluded_base_candidate_pairs": len(rows) - len(eligible),
        "positive_count": int(eligible_y.sum()),
        "folds": prefix_folds,
        "metrics": prefix_metrics,
        "comparisons": comparisons_prefix,
        "branch_log_inventory": {"files": len(eligible) * 3, "minimum_steps": min(min(item["lengths"]) for item in provenance.values()), "all_prefix_hashes_recorded": all(len(item["sha256"]) == 3 for item in provenance.values())},
        "predictions": [
            {"pair_id": row["pair_id"], "canonical_row": row["canonical_row"], "family_id": row["family_id"], "candidate_index": row["candidate_index"], "target": int(eligible_y[i]), "probability": {model: float(values[i]) for model, values in prefix_predictions.items()}}
            for i, row in enumerate(eligible)
        ],
    }
    return baseline, prefix, model_fits


def main() -> None:
    targets = [
        OUT / "F7_C_LABEL_STRUCTURE_AUDIT.json",
        OUT / "F7_C_SUPPORT_DOMAIN_AUDIT.json",
        OUT / "F7_C_SIMPLE_TRANSFERABILITY_AUDIT.json",
        OUT / "F7_C_EARLY_RESPONSE_AUDIT.json",
        OUT / "F7_C_DIAGNOSIS_ROUTE.json",
    ]
    if any(path.exists() for path in targets):
        raise RuntimeError("F7-C diagnosis result already exists")
    t0, protocol = load(T0), load(PROTOCOL)
    if object_hash({key: value for key, value in t0.items() if key != "t0_sha256"}) != t0["t0_sha256"]:
        raise RuntimeError("T0 self hash mismatch")
    if object_hash({key: value for key, value in protocol.items() if key != "protocol_sha256"}) != protocol["protocol_sha256"]:
        raise RuntimeError("protocol self hash mismatch")
    source_paths = {
        "dataset": DATASET,
        "dataset_validator": B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json",
        "dataset_post_audit": B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_POST_AUDIT.json",
        "dataset_route": B / "F7_B_COUNTERFACTUAL_DATASET_ROUTE.json",
        "lopo_protocol": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_PROTOCOL.json",
        "lopo_metrics": LOPO,
        "lopo_route": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_ROUTE.json",
        "lopo_validator": B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_INDEPENDENT_VALIDATION.json",
        "geometry_rows": GEOMETRY,
        "geometry_bins": BINS,
        "failure_mapping": ROOT / "outputs/f6_r2_task5_geometry_generalization/candidate_family_mapping.jsonl",
        "success_mapping": B / "F7_B_HARM_CANDIDATE_MAPPING.jsonl",
        "candidate_matrix": MATRIX,
    }
    if any(file_hash(path) != t0["source_hashes"][name] for name, path in source_paths.items()):
        raise RuntimeError("frozen source hash drift")

    dataset = load(DATASET)
    rows = dataset["rows"]
    geometry = {row["canonical_row"]: row for row in lines(GEOMETRY)}
    bins = {row["canonical_row"]: row["geometry_bin"] for row in lines(BINS)}
    descriptors = {row["candidate_index"]: row for row in load(MATRIX)["descriptors"]}
    relation_by_parent = {parent: np.asarray(relation_features(parent, geometry), dtype=float) for parent in sorted({row["canonical_row"] for row in rows})}

    structure = {
        "schema_version": "c3g_f7_c_label_structure_audit_v1",
        "status": "PASS",
        "pair_count": len(rows),
        "label_inventory": dict(Counter(row["label"] for row in rows)),
        "cross_tables": {
            "parent": label_table(rows, "canonical_row"),
            "family": label_table(rows, "family_id"),
            "candidate_index": label_table(rows, "candidate_index"),
            "geometry_bin": label_table(rows, lambda row: bins[row["canonical_row"]]),
            "phase": label_table(rows, lambda row: phase_for(row["candidate_index"], descriptors)),
        },
        "per_parent_ratios": ratio_table(rows),
        "candidate_family_index_consistency": coordinate_consistency(rows),
        "mutation_counts": {"labels": 0, "candidate_indices": 0, "thresholds": 0},
    }
    self_hashed(targets[0], structure, "structure_sha256")

    support_gate = protocol["support_domain"]["insufficient_parent_diversity_gate"]
    support_tasks = {}
    for name, (side, positive, negative) in TASKS.items():
        task_rows = [row for row in rows if row["base_side"] == side and row["label"] in (positive, negative)]
        support_tasks[name] = relation_support(task_rows, relation_by_parent, support_gate)
    insufficient = (
        all(value["median_support_percentile"] >= support_gate["median_support_percentile_min"] for value in support_tasks.values())
        and sum(value["parents_at_or_above_0_75"] for value in support_tasks.values()) >= support_gate["parents_at_or_above_percentile_min"]
    )
    support = {
        "schema_version": "c3g_f7_c_support_domain_audit_v1",
        "status": "PASS",
        "relation_features": protocol["relation_features"],
        "tasks": support_tasks,
        "insufficient_parent_diversity": insufficient,
        "gate": support_gate,
    }
    self_hashed(targets[1], support, "support_sha256")

    published_lopo = load(LOPO)
    static_predictions = {name: {row["pair_id"]: row["probability"]["M4"] for row in published_lopo[name]["predictions"]} for name in TASKS}
    shared_gate = protocol["shared_pass_gate"]
    baselines, prefixes, model_fits = {}, {}, 0
    for name in TASKS:
        baseline, prefix, fits = run_task(name, rows, relation_by_parent, descriptors, static_predictions[name], shared_gate)
        baselines[name], prefixes[name], model_fits = baseline, prefix, model_fits + fits
    transfer = {
        "schema_version": "c3g_f7_c_simple_transferability_audit_v1",
        "status": "PASS",
        "tasks": baselines,
        "support_retrieval_gate_pass": all(baselines[name]["comparisons"]["nearest_parent"]["pass"] for name in TASKS),
        "interaction_gate_pass": all(baselines[name]["comparisons"]["interaction"]["pass"] for name in TASKS),
        "baseline_model_fits": 36,
        "hyperparameter_searches": 0,
    }
    self_hashed(targets[2], transfer, "transfer_sha256")

    early = {
        "schema_version": "c3g_f7_c_early_response_audit_v1",
        "status": "PASS",
        "executed_from_existing_logs": True,
        "tasks": prefixes,
        "primary_checkpoint": "25pct",
        "prefix_response_gate_pass": all(prefixes[name]["comparisons"]["25pct"]["pass"] for name in TASKS),
        "prefix_model_fits": 24,
        "new_env_steps": 0,
        "new_provider_requests": 0,
    }
    self_hashed(targets[3], early, "early_sha256")

    if early["prefix_response_gate_pass"]:
        route_status = "F7_C_PREFIX_RESPONSE_GATE_FEASIBLE"
    elif transfer["support_retrieval_gate_pass"]:
        route_status = "F7_C_SUPPORT_RETRIEVAL_FEASIBLE"
    elif support["insufficient_parent_diversity"]:
        route_status = "F7_C_INSUFFICIENT_PARENT_DIVERSITY"
    else:
        route_status = "F7_C_STATIC_GATE_UNLEARNABLE"
    route = {
        "schema_version": "c3g_f7_c_label_diagnosis_route_v1",
        "status": route_status,
        "route_precedence": protocol["route_precedence"],
        "protocol_sha256": file_hash(PROTOCOL),
        "structure_sha256": file_hash(targets[0]),
        "support_sha256": file_hash(targets[1]),
        "transfer_sha256": file_hash(targets[2]),
        "early_sha256": file_hash(targets[3]),
        "decision_inputs": {
            "prefix_response_gate_pass": early["prefix_response_gate_pass"],
            "support_retrieval_gate_pass": transfer["support_retrieval_gate_pass"],
            "interaction_gate_pass_diagnostic_only": transfer["interaction_gate_pass"],
            "insufficient_parent_diversity": support["insufficient_parent_diversity"],
        },
        "execution_counters": {
            "baseline_model_fits": model_fits,
            "simulator_rollouts": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "visual_model_fits": 0,
            "critic_fits": 0,
            "selector_fits": 0,
            "calibration_runs": 0,
            "locked_runs": 0,
            "timing_handoff_formal_branches": 0,
            "generator_v1_mutations": 0,
        },
        "stopped_after_route": True,
    }
    self_hashed(targets[4], route, "route_sha256")
    report = (
        "# F7-C Counterfactual Label Structure Diagnosis\n\n"
        f"- Route: `{route_status}`\n"
        f"- Label inventory: `{json.dumps(structure['label_inventory'], sort_keys=True)}`\n"
        f"- Support medians (Rescue/Harm): `{support_tasks['rescue']['median_support_percentile']:.6f}` / `{support_tasks['harm']['median_support_percentile']:.6f}`\n"
        f"- Nearest-parent gate (Rescue/Harm): `{baselines['rescue']['comparisons']['nearest_parent']['pass']}` / `{baselines['harm']['comparisons']['nearest_parent']['pass']}`\n"
        f"- 25% prefix gate (Rescue/Harm): `{prefixes['rescue']['comparisons']['25pct']['pass']}` / `{prefixes['harm']['comparisons']['25pct']['pass']}`\n"
        "- No simulator, env.step, provider, visual model, Critic, Selector, Calibration, Locked, Timing/Handoff formal collection, or Generator V1 mutation was run.\n"
    )
    (OUT / "F7_C_LABEL_STRUCTURE_DIAGNOSIS_REPORT.md").write_text(report)
    print(json.dumps({"status": route_status, "model_fits": model_fits, "prefix": early["prefix_response_gate_pass"], "retrieval": transfer["support_retrieval_gate_pass"], "insufficient": insufficient}, sort_keys=True))


if __name__ == "__main__":
    main()
