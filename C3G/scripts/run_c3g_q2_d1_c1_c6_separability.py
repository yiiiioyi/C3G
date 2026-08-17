#!/usr/bin/env python3
"""Run fixed, CPU-only grouped OOF C1/C6 separability diagnostics."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_q2_d0_d1_baseline_separability_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
CONTROL = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
PROTOCOL = OUT / "Q2_D0_D1_PROTOCOL.json"
D0_VALIDATION = OUT / "Q2_D0_INDEPENDENT_VALIDATION.json"
FORMAL = CONTROL / "s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
INVENTORY = AUTHORITY / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
DATASET = OUT / "Q2_D1_C1_C6_PARENT_DATASET.jsonl"
SPLITS = OUT / "Q2_D1_GROUPED_SPLITS.json"
PREDICTIONS = OUT / "Q2_D1_GROUPED_OOF_PREDICTIONS.jsonl"
REPORT = OUT / "Q2_D1_C1_C6_SEPARABILITY_REPORT.json"
STATUS = OUT / "Q2_D1_STATUS.json"
MODELS = ["ridge_delta", "weighted_logistic_rescue", "nearest_discordant", "cell_zero_harm"]
TYPES = ["object_translation", "source_support_translation", "goal_support_translation"]
SEVERITIES = ["mild", "medium", "severe"]


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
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


def feature_values(item: dict, family_max: dict[str, float]) -> dict[str, float]:
    translation = [float(x) for x in item["translation_xyz_m"]]
    norm = math.hypot(translation[0], translation[1])
    geometry = item["preperturbation_geometry"]
    return {
        **{f"type_{name}": float(item["perturbation_type"] == name) for name in TYPES},
        **{f"severity_{name}": float(item["severity"] == name) for name in SEVERITIES},
        "direction_sign": float(item["direction_sign"]),
        "magnitude_m": float(item["magnitude_m"]),
        "magnitude_family_normalized": float(item["magnitude_m"]) / family_max[item["perturbation_type"]],
        "translation_x_m": translation[0],
        "translation_y_m": translation[1],
        "translation_z_m": translation[2],
        "translation_unit_x": translation[0] / norm if norm else 0.0,
        "translation_unit_y": translation[1] / norm if norm else 0.0,
        "minimum_workspace_margin_m": float(item["minimum_workspace_margin_m"]),
        "source_target_xy_distance_m": float(geometry["source_target_xy_distance_m"]),
        "initial_eef_to_bowl_distance_m": float(geometry["initial_eef_to_bowl_distance_m"]),
    }


def scaler(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-12] = 1.0
    return mean, scale


def fit_predict(model: str, train: list[dict], test: dict, names: list[str], hyper: dict) -> tuple[int, float]:
    x = np.asarray([[row["feature_values"][name] for name in names] for row in train], dtype=np.float64)
    z = np.asarray([test["feature_values"][name] for name in names], dtype=np.float64)
    delta = np.asarray([row["delta_y_c6_minus_c1"] for row in train], dtype=np.float64)
    rescue = (delta > 0).astype(np.float64)
    mean, scale = scaler(x)
    xs, zs = (x - mean) / scale, (z - mean) / scale
    if model == "ridge_delta":
        design = np.column_stack([np.ones(len(xs)), xs])
        penalty = np.eye(design.shape[1]) * float(hyper[model]["l2"])
        penalty[0, 0] = 0.0
        weight = np.linalg.solve(design.T @ design + penalty, design.T @ delta)
        score = float(np.r_[1.0, zs] @ weight)
        return int(score > float(hyper[model]["switch_threshold"])), score
    if model == "weighted_logistic_rescue":
        design = np.column_stack([np.ones(len(xs)), xs])
        weight = np.zeros(design.shape[1])
        positives = max(1, int(rescue.sum()))
        sample_weight = np.where(rescue == 1, len(rescue) / (2 * positives), len(rescue) / (2 * max(1, len(rescue) - positives)))
        for _ in range(int(hyper[model]["epochs"])):
            probability = 1.0 / (1.0 + np.exp(-np.clip(design @ weight, -30, 30)))
            gradient = design.T @ (sample_weight * (probability - rescue)) / len(design)
            gradient[1:] += float(hyper[model]["l2"]) * weight[1:] / len(design)
            weight -= float(hyper[model]["learning_rate"]) * gradient
        score = float(1.0 / (1.0 + np.exp(-np.clip(np.r_[1.0, zs] @ weight, -30, 30))))
        return int(score > float(hyper[model]["switch_threshold"])), score
    if model == "nearest_discordant":
        rescue_dist = [float(np.linalg.norm(zs - xs[i])) for i, value in enumerate(delta) if value > 0]
        harm_dist = [float(np.linalg.norm(zs - xs[i])) for i, value in enumerate(delta) if value < 0]
        nearest_rescue = min(rescue_dist, default=math.inf)
        nearest_harm = min(harm_dist, default=math.inf)
        switch = nearest_rescue <= float(hyper[model]["rescue_distance_max"]) and nearest_rescue + float(hyper[model]["rescue_over_harm_margin"]) < nearest_harm
        return int(switch), nearest_harm - nearest_rescue
    if model == "cell_zero_harm":
        peers = [row for row in train if row["perturbation_type"] == test["perturbation_type"] and row["severity"] == test["severity"] and row["direction_sign"] == test["direction_sign"]]
        rescues = sum(row["delta_y_c6_minus_c1"] > 0 for row in peers)
        harms = sum(row["delta_y_c6_minus_c1"] < 0 for row in peers)
        switch = rescues >= int(hyper[model]["minimum_rescues"]) and harms <= int(hyper[model]["maximum_harms"])
        return int(switch), float(rescues - harms)
    raise ValueError(model)


def metrics(predictions: list[dict], dataset: dict[str, dict]) -> dict:
    rescue = harm = success = switches = 0
    cells = set()
    for row in predictions:
        item = dataset[row["parent_key"]]
        selected = item["success_c6"] if row["selected_candidate"] == 6 else item["success_c1"]
        success += selected
        switches += row["selected_candidate"] == 6
        if selected > item["success_c1"]:
            rescue += 1
            cells.add(item["cohort_cell"])
        elif selected < item["success_c1"]:
            harm += 1
    return {"parents": len(predictions), "success_parents": success, "selected_c6": switches, "rescue_relative_to_c1": rescue, "harm_relative_to_c1": harm, "net_rescue_relative_to_c1": rescue - harm, "rescued_cells": sorted(cells)}


def main() -> int:
    if any(path.exists() for path in (DATASET, SPLITS, PREDICTIONS, REPORT, STATUS)):
        raise SystemExit("Q2_D1_OUTPUT_NOT_FRESH")
    protocol, d0_validation = load(PROTOCOL), load(D0_VALIDATION)
    if protocol["status"] != "Q2_D0_D1_OFFLINE_PROTOCOL_FROZEN" or d0_validation["status"] != "Q2_D0_INDEPENDENT_VALIDATION_PASS":
        raise SystemExit("Q2_D1_INPUT_GATE_FAIL")
    inventory = rows(INVENTORY)
    formal = rows(FORMAL)
    family_max = {name: max(float(row["magnitude_m"]) for row in inventory if row["perturbation_type"] == name) for name in TYPES}
    outcome: dict[tuple[str, int], list[bool]] = defaultdict(list)
    for row in formal:
        outcome[(row["s3_parent_id"], int(row["candidate_index"]))].append(bool(row["terminal_success"]))
    dataset_rows = []
    for item in sorted(inventory, key=lambda row: row["formal_parent_id"]):
        parent = item["formal_parent_id"]
        c1, c6 = outcome[(parent, 1)], outcome[(parent, 6)]
        if len(c1) != 3 or len(c6) != 3 or len(set(c1)) != 1 or len(set(c6)) != 1:
            raise SystemExit(f"Q2_D1_LABEL_REPEAT_INVALID:{parent}")
        y1, y6 = int(c1[0]), int(c6[0])
        dataset_rows.append({
            "schema_version": "c3g_q2_d1_parent_row_v1",
            "parent_key": parent,
            "perturbation_type": item["perturbation_type"],
            "severity": item["severity"],
            "direction_sign": int(item["direction_sign"]),
            "cohort_cell": item["cohort_cell"],
            "feature_values": feature_values(item, family_max),
            "success_c1": y1,
            "success_c6": y6,
            "delta_y_c6_minus_c1": y6 - y1,
            "repeat_stable": True,
            "parent_key_is_model_feature": False,
            "post_action_or_future_feature_count": 0,
        })
    parents = [row["parent_key"] for row in dataset_rows]
    data = {row["parent_key"]: row for row in dataset_rows}
    split_map = {
        "LOPO": [{"fold_id": f"LOPO-{p}", "train": [x for x in parents if x != p], "test": [p]} for p in parents],
        "leave_perturbation_family_out": [{"fold_id": f"LPFO-{family}", "train": [p for p in parents if data[p]["perturbation_type"] != family], "test": [p for p in parents if data[p]["perturbation_type"] == family]} for family in TYPES],
        "leave_sign_out": [{"fold_id": f"LSO-{sign:+d}", "train": [p for p in parents if data[p]["direction_sign"] != sign], "test": [p for p in parents if data[p]["direction_sign"] == sign]} for sign in (-1, 1)],
    }
    split_artifact = {"schema_version": "c3g_q2_d1_grouped_splits_v1", **split_map, "branch_level_random_split": False}
    atomic_jsonl(DATASET, dataset_rows)
    atomic_json(SPLITS, split_artifact)
    names = list(dataset_rows[0]["feature_values"])
    forbidden = ["parent", "id", "row", "hash", "fingerprint", "success", "outcome", "terminal", "stage", "contact", "future", "provider"]
    leakage_hits = [name for name in names if any(token in name.lower() for token in forbidden)]
    prediction_rows = []
    hyper = protocol["d1"]["models"]
    for split_name, folds in split_map.items():
        for fold in folds:
            train = [data[p] for p in fold["train"]]
            for parent in fold["test"]:
                for model in MODELS:
                    switch, score = fit_predict(model, train, data[parent], names, hyper)
                    prediction_rows.append({"schema_version": "c3g_q2_d1_oof_prediction_v1", "split": split_name, "fold_id": fold["fold_id"], "model": model, "parent_key": parent, "selected_candidate": 6 if switch else 1, "switch_score": score})
    atomic_jsonl(PREDICTIONS, prediction_rows)
    summaries = {}
    for split_name in split_map:
        summaries[split_name] = {model: metrics([row for row in prediction_rows if row["split"] == split_name and row["model"] == model], data) for model in MODELS}
    baseline_c1 = {"parents": 54, "success_parents": sum(row["success_c1"] for row in dataset_rows)}
    gate = {}
    for model in MODELS:
        primary = summaries["LOPO"][model]
        family = summaries["leave_perturbation_family_out"][model]
        sign = summaries["leave_sign_out"][model]
        gate[model] = {
            "strictly_exceeds_c1": primary["success_parents"] > baseline_c1["success_parents"],
            "harm_zero": primary["harm_relative_to_c1"] == 0,
            "rescue_at_least_one": primary["rescue_relative_to_c1"] >= 1,
            "rescued_cells_at_least_two": len(primary["rescued_cells"]) >= 2,
            "family_out_not_below_c1": family["success_parents"] >= baseline_c1["success_parents"],
            "sign_out_not_below_c1": sign["success_parents"] >= baseline_c1["success_parents"],
        }
        gate[model]["pass"] = all(gate[model].values())
    passing = [model for model in MODELS if gate[model]["pass"]]
    final = "D1_C1_C6_SEPARABLE_RISK_CONTRACT_DERIVATION_AUTHORIZED_NOT_RUN" if passing else "D1_C1_C6_NOT_SEPARABLE_STOP_RISK_CONTRACT_AND_108_COHORT"
    report = {
        "schema_version": "c3g_q2_d1_c1_c6_separability_report_v1",
        "status": "Q2_D1_C1_C6_SEPARABILITY_DIAGNOSTIC_COMPLETE",
        "final_status": final,
        "exploratory_post_s4": True,
        "feature_names": names,
        "feature_leakage_hits": leakage_hits,
        "label_counts": {"c6_rescue_over_c1": sum(row["delta_y_c6_minus_c1"] > 0 for row in dataset_rows), "c6_harm_vs_c1": sum(row["delta_y_c6_minus_c1"] < 0 for row in dataset_rows), "tie": sum(row["delta_y_c6_minus_c1"] == 0 for row in dataset_rows)},
        "baseline_c1": baseline_c1,
        "grouped_oof": summaries,
        "gate_by_model": gate,
        "passing_models": passing,
        "risk_contract_derivation_authorized": bool(passing),
        "cohort_108_authorized": False,
        "source_sha256": {"protocol": sha256_file(PROTOCOL), "d0_validation": sha256_file(D0_VALIDATION), "formal_rows": sha256_file(FORMAL), "inventory": sha256_file(INVENTORY)},
        "table_sha256": {"dataset": sha256_file(DATASET), "splits": sha256_file(SPLITS), "predictions": sha256_file(PREDICTIONS)},
        "counters": {"simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_execution": 0, "calibration": 0, "locked": 0},
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    status = {"schema_version": "c3g_q2_d1_status_v1", "status": final, "passing_models": passing, "risk_contract_derivation_authorized": bool(passing), "cohort_108_authorized": False, "automatic_next_stage": False, "source_sha256": {"report": sha256_file(REPORT)}}
    status["status_sha256"] = sha256_json(status)
    atomic_json(STATUS, status)
    print(final)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
