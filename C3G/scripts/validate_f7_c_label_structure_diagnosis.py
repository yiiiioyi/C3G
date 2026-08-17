#!/usr/bin/env python3
"""Independent validator for F7-C offline label diagnosis; never imports its runner."""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "outputs/f7_b_harm_collection_v1"
OUT = ROOT / "outputs/f7_c_label_structure_diagnosis_v1"
TARGET = OUT / "F7_C_DIAGNOSIS_INDEPENDENT_VALIDATION.json"
FAMILIES = ("OBJECT_CENTRIC_GEOMETRY_K8", "WORLD_FRAME_GEOMETRY_K8", "MAGNITUDE_MATCHED_BLIND_K8", "OLD_TEMPORAL_RESIDUAL_K8")
SLUG = dict(zip(FAMILIES, ("oc", "world", "blind", "residual")))
LABELS = ("STABLE_RESCUE", "STABLE_HARM", "STABLE_SAME_SUCCESS", "STABLE_SAME_FAILURE", "UNSTABLE")
TASKS = {
    "rescue": ("BASE_FAILURE", "STABLE_RESCUE", "STABLE_SAME_FAILURE"),
    "harm": ("BASE_SUCCESS", "STABLE_HARM", "STABLE_SAME_SUCCESS"),
}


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


def relation(parent: int, geometry: dict[int, dict]) -> np.ndarray:
    row = geometry[parent]
    rep = row["canonical_rounded_representation"]
    return np.asarray([
        row["source_target_xy_distance_m"],
        row["initial_eef_to_bowl_distance_m"],
        row["minimum_workspace_margin_m"],
        *rep["source_to_target_translation_xyz_m"],
        rep["source_to_target_height_relation_m"],
    ], dtype=float)


def table(rows: list[dict], key) -> dict:
    result = defaultdict(Counter)
    for row in rows:
        result[str(key(row))][row["label"]] += 1
    return {name: {label: counts.get(label, 0) for label in LABELS} for name, counts in sorted(result.items())}


def recompute_support(task_rows: list[dict], relation_by_parent: dict[int, np.ndarray]) -> dict:
    parents = sorted({row["canonical_row"] for row in task_rows})
    folds = []
    for held in parents:
        train = [parent for parent in parents if parent != held]
        scaler = StandardScaler().fit(np.stack([relation_by_parent[parent] for parent in train]))
        train_x = scaler.transform(np.stack([relation_by_parent[parent] for parent in train]))
        held_x = scaler.transform(relation_by_parent[held][None, :])[0]
        distance, nearest = sorted([(float(np.linalg.norm(held_x - train_x[i])), parent) for i, parent in enumerate(train)], key=lambda item: (item[0], item[1]))[0]
        pairwise = [float(np.linalg.norm(train_x[i] - train_x[j])) for i in range(5) for j in range(i + 1, 5)]
        percentile = float(np.mean(np.asarray(pairwise) <= distance))
        lookup = {(row["family_id"], row["candidate_index"]): row["label"] for row in task_rows if row["canonical_row"] == nearest}
        held_rows = [row for row in task_rows if row["canonical_row"] == held]
        agreement = float(np.mean([lookup[(row["family_id"], row["candidate_index"])] == row["label"] for row in held_rows]))
        folds.append({"held_out_parent": held, "train_parents": train, "nearest_parent": nearest, "nearest_distance": distance, "support_percentile": percentile, "neighborhood_label_agreement": agreement, "matched_pair_count": len(held_rows)})
    return {
        "folds": folds,
        "median_support_percentile": float(np.median([fold["support_percentile"] for fold in folds])),
        "parents_at_or_above_0_75": sum(fold["support_percentile"] >= 0.75 for fold in folds),
        "neighborhood_label_agreement": float(np.mean([fold["neighborhood_label_agreement"] for fold in folds])),
    }


def prediction_metrics(prediction_rows: list[dict], models: list[str]) -> dict:
    parents = sorted({row["canonical_row"] for row in prediction_rows})
    result = {}
    for model in models:
        per_parent, per_family = {}, {}
        for parent in parents:
            subset = [row for row in prediction_rows if row["canonical_row"] == parent]
            per_parent[str(parent)] = float(average_precision_score([row["target"] for row in subset], [row["probability"][model] for row in subset]))
        for family in FAMILIES:
            subset = [row for row in prediction_rows if row["family_id"] == family]
            per_family[family] = float(average_precision_score([row["target"] for row in subset], [row["probability"][model] for row in subset]))
        result[model] = {"parent_macro_auprc": float(np.mean(list(per_parent.values()))), "per_parent": per_parent, "per_family": per_family}
    return result


def comparison(metrics: dict, model: str, reference: str, published: dict, gate: dict) -> tuple[dict, bool]:
    result = {
        "parent_macro_auprc_gain": metrics[model]["parent_macro_auprc"] - metrics[reference]["parent_macro_auprc"],
        "better_held_out_parents": sum(metrics[model]["per_parent"][parent] > metrics[reference]["per_parent"][parent] for parent in metrics[model]["per_parent"]),
        "positive_gain_families": sum(metrics[model]["per_family"][family] > metrics[reference]["per_family"][family] for family in FAMILIES),
        "ece_10": published["ece_10"],
    }
    result["pass"] = result["parent_macro_auprc_gain"] >= gate["parent_macro_auprc_gain_min"] and result["better_held_out_parents"] >= gate["better_held_out_parents_min"] and result["positive_gain_families"] >= gate["positive_gain_families_min"] and result["ece_10"] <= gate["ece_max"]
    matches = all(abs(result[key] - published[key]) < 1e-12 for key in ("parent_macro_auprc_gain", "ece_10")) and all(result[key] == published[key] for key in ("better_held_out_parents", "positive_gain_families", "pass"))
    return result, matches


def branch_path(row: dict, repeat: int) -> Path:
    root = ROOT / ("outputs/f6_r2_task5_geometry_generalization/branches" if row["base_side"] == "BASE_FAILURE" else "outputs/f7_b_harm_collection_v1/branches")
    return root / SLUG[row["family_id"]] / f"row-{row['canonical_row']:02d}" / f"candidate-{row['candidate_index']:02d}" / f"repeat-{repeat}" / "step_rows.jsonl"


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("independent validation already exists")
    t0 = load(OUT / "F7_C_T0_EVIDENCE_LOCK.json")
    protocol = load(OUT / "F7_C_DIAGNOSIS_PROTOCOL.json")
    structure = load(OUT / "F7_C_LABEL_STRUCTURE_AUDIT.json")
    support = load(OUT / "F7_C_SUPPORT_DOMAIN_AUDIT.json")
    transfer = load(OUT / "F7_C_SIMPLE_TRANSFERABILITY_AUDIT.json")
    early = load(OUT / "F7_C_EARLY_RESPONSE_AUDIT.json")
    route = load(OUT / "F7_C_DIAGNOSIS_ROUTE.json")
    dataset = load(B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json")
    rows = dataset["rows"]
    geometry = {row["canonical_row"]: row for row in lines(ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl")}
    bins = {row["canonical_row"]: row["geometry_bin"] for row in lines(ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_bin_assignments.jsonl")}
    descriptors = {row["candidate_index"]: row for row in load(ROOT / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json")["descriptors"]}
    relation_by_parent = {parent: relation(parent, geometry) for parent in sorted({row["canonical_row"] for row in rows})}

    checks = {}
    checks["t0_self_hash"] = self_hash(t0, "t0_sha256")
    checks["protocol_self_hash"] = self_hash(protocol, "protocol_sha256")
    checks["result_self_hashes"] = self_hash(structure, "structure_sha256") and self_hash(support, "support_sha256") and self_hash(transfer, "transfer_sha256") and self_hash(early, "early_sha256") and self_hash(route, "route_sha256")
    checks["route_file_hashes"] = route["protocol_sha256"] == file_hash(OUT / "F7_C_DIAGNOSIS_PROTOCOL.json") and route["structure_sha256"] == file_hash(OUT / "F7_C_LABEL_STRUCTURE_AUDIT.json") and route["support_sha256"] == file_hash(OUT / "F7_C_SUPPORT_DOMAIN_AUDIT.json") and route["transfer_sha256"] == file_hash(OUT / "F7_C_SIMPLE_TRANSFERABILITY_AUDIT.json") and route["early_sha256"] == file_hash(OUT / "F7_C_EARLY_RESPONSE_AUDIT.json")
    checks["dataset_inventory"] = len(rows) == structure["pair_count"] == 288 and dict(Counter(row["label"] for row in rows)) == structure["label_inventory"] == {"STABLE_HARM": 35, "STABLE_RESCUE": 59, "STABLE_SAME_FAILURE": 133, "STABLE_SAME_SUCCESS": 61}
    phase = lambda row: descriptors[row["candidate_index"]]["mode"]
    checks["cross_tables_recomputed"] = structure["cross_tables"] == {"parent": table(rows, lambda row: row["canonical_row"]), "family": table(rows, lambda row: row["family_id"]), "candidate_index": table(rows, lambda row: row["candidate_index"]), "geometry_bin": table(rows, lambda row: bins[row["canonical_row"]]), "phase": table(rows, phase)}
    ratio_ok = True
    for parent, published in structure["per_parent_ratios"].items():
        subset = [row for row in rows if row["canonical_row"] == int(parent)]
        counts = Counter(row["label"] for row in subset)
        ratio_ok &= abs(published["rescue_ratio"] - counts["STABLE_RESCUE"] / len(subset)) < 1e-12 and abs(published["harm_ratio"] - counts["STABLE_HARM"] / len(subset)) < 1e-12 and abs(published["same_ratio"] - (counts["STABLE_SAME_FAILURE"] + counts["STABLE_SAME_SUCCESS"]) / len(subset)) < 1e-12
    checks["per_parent_ratios_recomputed"] = ratio_ok
    consistency_ok = True
    for side, section in structure["candidate_family_index_consistency"].items():
        for coordinate, published in section["coordinates"].items():
            family, candidate = coordinate.rsplit("/candidate-", 1)
            subset = [row for row in rows if row["base_side"] == side and row["family_id"] == family and row["candidate_index"] == int(candidate)]
            counts = Counter(row["label"] for row in subset)
            consistency_ok &= published["label_counts"] == dict(sorted(counts.items())) and abs(published["cross_parent_consistency"] - max(counts.values()) / len(subset)) < 1e-12
    checks["coordinate_consistency_recomputed"] = consistency_ok

    support_recomputed = {}
    support_match = True
    for name, (side, positive, negative) in TASKS.items():
        task_rows = [row for row in rows if row["base_side"] == side and row["label"] in (positive, negative)]
        support_recomputed[name] = recompute_support(task_rows, relation_by_parent)
        published = support["tasks"][name]
        support_match &= abs(support_recomputed[name]["median_support_percentile"] - published["median_support_percentile"]) < 1e-12 and support_recomputed[name]["parents_at_or_above_0_75"] == published["parents_at_or_above_0_75"] and abs(support_recomputed[name]["neighborhood_label_agreement"] - published["neighborhood_label_agreement"]) < 1e-12
        for left, right in zip(support_recomputed[name]["folds"], published["folds"]):
            support_match &= left["held_out_parent"] == right["held_out_parent"] and left["nearest_parent"] == right["nearest_parent"] and abs(left["nearest_distance"] - right["nearest_distance"]) < 1e-12 and abs(left["support_percentile"] - right["support_percentile"]) < 1e-12
    checks["support_domain_recomputed"] = support_match
    sg = protocol["support_domain"]["insufficient_parent_diversity_gate"]
    expected_insufficient = all(support_recomputed[name]["median_support_percentile"] >= sg["median_support_percentile_min"] for name in TASKS) and sum(support_recomputed[name]["parents_at_or_above_0_75"] for name in TASKS) >= sg["parents_at_or_above_percentile_min"]
    checks["insufficient_diversity_gate_recomputed"] = expected_insufficient == support["insufficient_parent_diversity"]

    gate = protocol["shared_pass_gate"]
    transfer_ok, retrieval_task_pass, interaction_task_pass = True, [], []
    split_ok, prediction_inventory = True, True
    for name in TASKS:
        task = transfer["tasks"][name]
        split_ok &= all(fold["held_out_parent"] not in fold["train_parents"] and len(fold["train_parents"]) == 5 for fold in task["folds"])
        prediction_inventory &= len(task["predictions"]) == task["pair_count"] == len({row["pair_id"] for row in task["predictions"]}) and all(set(row["probability"]) == {"candidate_only", "parent_only", "interaction", "nearest_parent"} for row in task["predictions"])
        metrics = prediction_metrics(task["predictions"], ["candidate_only", "parent_only", "interaction", "nearest_parent"])
        for model in metrics:
            transfer_ok &= abs(metrics[model]["parent_macro_auprc"] - task["metrics"][model]["parent_macro_auprc"]) < 1e-12
        simple = max(("candidate_only", "parent_only"), key=lambda model: metrics[model]["parent_macro_auprc"])
        _, match_interaction = comparison(metrics, "interaction", simple, task["comparisons"]["interaction"], gate)
        _, match_retrieval = comparison(metrics, "nearest_parent", "candidate_only", task["comparisons"]["nearest_parent"], gate)
        transfer_ok &= simple == task["best_simple_static"] and match_interaction and match_retrieval
        retrieval_task_pass.append(task["comparisons"]["nearest_parent"]["pass"])
        interaction_task_pass.append(task["comparisons"]["interaction"]["pass"])
    checks["lopo_parent_isolation"] = split_ok
    checks["baseline_prediction_inventory"] = prediction_inventory
    checks["transfer_metrics_and_gates_recomputed"] = transfer_ok and transfer["support_retrieval_gate_pass"] == all(retrieval_task_pass) and transfer["interaction_gate_pass"] == all(interaction_task_pass)

    lopo = load(B / "label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json")
    prefix_ok, prefix_task_pass, prefix_inventory = True, [], True
    for name, (side, positive, negative) in TASKS.items():
        task = early["tasks"][name]
        predictions = task["predictions"]
        prefix_inventory &= len(predictions) == task["eligible_pair_count"] == len({row["pair_id"] for row in predictions}) and all(row["candidate_index"] > 0 for row in predictions)
        static = {row["pair_id"]: row["probability"]["M4"] for row in lopo[name]["predictions"]}
        prefix_inventory &= all(abs(row["probability"]["static_m4"] - static[row["pair_id"]]) < 1e-12 for row in predictions)
        metrics = prediction_metrics(predictions, ["static_m4", "prefix_10pct", "prefix_25pct"])
        for model in metrics:
            prefix_ok &= abs(metrics[model]["parent_macro_auprc"] - task["metrics"][model]["parent_macro_auprc"]) < 1e-12
        for checkpoint in ("10pct", "25pct"):
            _, match = comparison(metrics, f"prefix_{checkpoint}", "static_m4", task["comparisons"][checkpoint], gate)
            prefix_ok &= match
        prefix_task_pass.append(task["comparisons"]["25pct"]["pass"])
    checks["prefix_prediction_inventory_and_static_reference"] = prefix_inventory
    checks["prefix_metrics_and_gates_recomputed"] = prefix_ok and early["prefix_response_gate_pass"] == all(prefix_task_pass)
    prefix_logs_ok, prefix_files = True, 0
    for name, (side, positive, negative) in TASKS.items():
        eligible = [row for row in rows if row["base_side"] == side and row["label"] in (positive, negative) and row["candidate_index"] > 0]
        task_minimum = 10**9
        for row in eligible:
            for repeat in range(3):
                path = branch_path(row, repeat)
                prefix_logs_ok &= path.is_file()
                if path.is_file():
                    length = sum(1 for line in path.read_text().splitlines() if line.strip())
                    task_minimum = min(task_minimum, length)
                    prefix_logs_ok &= length >= 98
                prefix_files += 1
        inventory = early["tasks"][name]["branch_log_inventory"]
        prefix_logs_ok &= inventory["files"] == len(eligible) * 3 and inventory["minimum_steps"] == task_minimum and inventory["all_prefix_hashes_recorded"]
    checks["existing_prefix_logs_complete"] = prefix_logs_ok and prefix_files == 720

    if early["prefix_response_gate_pass"]:
        expected_route = "F7_C_PREFIX_RESPONSE_GATE_FEASIBLE"
    elif transfer["support_retrieval_gate_pass"]:
        expected_route = "F7_C_SUPPORT_RETRIEVAL_FEASIBLE"
    elif support["insufficient_parent_diversity"]:
        expected_route = "F7_C_INSUFFICIENT_PARENT_DIVERSITY"
    else:
        expected_route = "F7_C_STATIC_GATE_UNLEARNABLE"
    checks["route_precedence_recomputed"] = route["route_precedence"] == protocol["route_precedence"] and route["status"] == expected_route
    allowed_fits = route["execution_counters"]["baseline_model_fits"] == transfer["baseline_model_fits"] + early["prefix_model_fits"] == 60
    forbidden = {key: value for key, value in route["execution_counters"].items() if key != "baseline_model_fits"}
    checks["execution_boundaries"] = allowed_fits and all(value == 0 for value in forbidden.values()) and route["stopped_after_route"]
    checks["no_mutation"] = all(value == 0 for value in structure["mutation_counts"].values())

    validation = {
        "schema_version": "c3g_f7_c_label_diagnosis_independent_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "checks": checks,
        "recomputed_route": expected_route,
        "recomputed_support": support_recomputed,
    }
    validation["validation_sha256"] = object_hash(validation)
    atomic_json(TARGET, validation)
    if not all(checks.values()):
        raise RuntimeError(f"independent validation failed: {[key for key, value in checks.items() if not value]}")
    print(json.dumps({"status": "PASS", "checks": f"{len(checks)}/{len(checks)}", "route": expected_route}, sort_keys=True))


if __name__ == "__main__":
    main()
