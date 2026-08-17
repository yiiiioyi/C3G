#!/usr/bin/env python3
"""Independently validate D1 dataset, grouped predictions, metrics, and route."""

from __future__ import annotations

import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_q2_d0_d1_baseline_separability_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
CONTROL = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
FORMAL = CONTROL / "s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
INVENTORY = AUTHORITY / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
DATASET = OUT / "Q2_D1_C1_C6_PARENT_DATASET.jsonl"
SPLITS = OUT / "Q2_D1_GROUPED_SPLITS.json"
PREDICTIONS = OUT / "Q2_D1_GROUPED_OOF_PREDICTIONS.jsonl"
REPORT = OUT / "Q2_D1_C1_C6_SEPARABILITY_REPORT.json"
STATUS = OUT / "Q2_D1_STATUS.json"
OUTPUT = OUT / "Q2_D1_INDEPENDENT_VALIDATION.json"
MODELS = ["ridge_delta", "weighted_logistic_rescue", "nearest_discordant", "cell_zero_harm"]
SPLIT_NAMES = ["LOPO", "leave_perturbation_family_out", "leave_sign_out"]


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


def recompute_metric(selected: list[dict], data: dict[str, dict]) -> dict:
    success = rescue = harm = switches = 0
    cells = set()
    for prediction in selected:
        row = data[prediction["parent_key"]]
        chosen = row["success_c6"] if int(prediction["selected_candidate"]) == 6 else row["success_c1"]
        success += chosen
        switches += int(prediction["selected_candidate"]) == 6
        if chosen > row["success_c1"]:
            rescue += 1
            cells.add(row["cohort_cell"])
        elif chosen < row["success_c1"]:
            harm += 1
    return {"parents": len(selected), "success_parents": success, "selected_c6": switches, "rescue_relative_to_c1": rescue, "harm_relative_to_c1": harm, "net_rescue_relative_to_c1": rescue - harm, "rescued_cells": sorted(cells)}


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("Q2_D1_VALIDATION_NOT_FRESH")
    dataset_rows, predictions = rows(DATASET), rows(PREDICTIONS)
    splits, report, status = load(SPLITS), load(REPORT), load(STATUS)
    formal, inventory_rows = rows(FORMAL), rows(INVENTORY)
    data = {row["parent_key"]: row for row in dataset_rows}
    inventory = {row["formal_parent_id"]: row for row in inventory_rows}
    outcomes: dict[tuple[str, int], list[bool]] = defaultdict(list)
    for row in formal:
        outcomes[(row["s3_parent_id"], int(row["candidate_index"]))].append(bool(row["terminal_success"]))
    source_labels_exact = True
    for parent, row in data.items():
        c1, c6 = outcomes[(parent, 1)], outcomes[(parent, 6)]
        source_labels_exact &= len(c1) == len(c6) == 3 and len(set(c1)) == len(set(c6)) == 1 and row["success_c1"] == int(c1[0]) and row["success_c6"] == int(c6[0]) and row["delta_y_c6_minus_c1"] == int(c6[0]) - int(c1[0])
    feature_names = list(dataset_rows[0]["feature_values"])
    forbidden = ["parent", "id", "row", "hash", "fingerprint", "success", "outcome", "terminal", "stage", "contact", "future", "provider"]
    leakage_hits = [name for name in feature_names if any(token in name.lower() for token in forbidden)]
    feature_source_exact = all(
        row["feature_values"]["magnitude_m"] == float(inventory[row["parent_key"]]["magnitude_m"])
        and row["feature_values"]["minimum_workspace_margin_m"] == float(inventory[row["parent_key"]]["minimum_workspace_margin_m"])
        and row["feature_values"]["source_target_xy_distance_m"] == float(inventory[row["parent_key"]]["preperturbation_geometry"]["source_target_xy_distance_m"])
        and row["feature_values"]["initial_eef_to_bowl_distance_m"] == float(inventory[row["parent_key"]]["preperturbation_geometry"]["initial_eef_to_bowl_distance_m"])
        for row in dataset_rows
    )
    split_disjoint = True
    expected_test = {}
    for split_name in SPLIT_NAMES:
        test_flat = []
        for fold in splits[split_name]:
            split_disjoint &= not (set(fold["train"]) & set(fold["test"])) and set(fold["train"]) | set(fold["test"]) == set(data)
            test_flat.extend(fold["test"])
            expected_test[(split_name, fold["fold_id"])] = set(fold["test"])
        split_disjoint &= sorted(test_flat) == sorted(data)
    prediction_coverage = len(predictions) == 54 * len(MODELS) * len(SPLIT_NAMES)
    seen = set()
    for prediction in predictions:
        key = (prediction["split"], prediction["model"], prediction["parent_key"])
        prediction_coverage &= key not in seen and prediction["parent_key"] in expected_test[(prediction["split"], prediction["fold_id"])] and int(prediction["selected_candidate"]) in (1, 6) and math.isfinite(float(prediction["switch_score"]))
        seen.add(key)
    recomputed = {split: {model: recompute_metric([row for row in predictions if row["split"] == split and row["model"] == model], data) for model in MODELS} for split in SPLIT_NAMES}
    baseline = sum(row["success_c1"] for row in dataset_rows)
    recomputed_gate = {}
    for model in MODELS:
        primary, family, sign = recomputed["LOPO"][model], recomputed["leave_perturbation_family_out"][model], recomputed["leave_sign_out"][model]
        recomputed_gate[model] = {
            "strictly_exceeds_c1": primary["success_parents"] > baseline,
            "harm_zero": primary["harm_relative_to_c1"] == 0,
            "rescue_at_least_one": primary["rescue_relative_to_c1"] >= 1,
            "rescued_cells_at_least_two": len(primary["rescued_cells"]) >= 2,
            "family_out_not_below_c1": family["success_parents"] >= baseline,
            "sign_out_not_below_c1": sign["success_parents"] >= baseline,
        }
        recomputed_gate[model]["pass"] = all(recomputed_gate[model].values())
    passing = [model for model in MODELS if recomputed_gate[model]["pass"]]
    final = "D1_C1_C6_SEPARABLE_RISK_CONTRACT_DERIVATION_AUTHORIZED_NOT_RUN" if passing else "D1_C1_C6_NOT_SEPARABLE_STOP_RISK_CONTRACT_AND_108_COHORT"
    checks = {
        "dataset_54_parent_labels_source_exact": len(dataset_rows) == 54 and source_labels_exact,
        "feature_schema_leakage_free": not leakage_hits and report["feature_leakage_hits"] == [],
        "feature_values_source_exact": feature_source_exact,
        "grouped_splits_disjoint_complete": split_disjoint and splits["branch_level_random_split"] is False,
        "prediction_coordinates_unique_complete": prediction_coverage,
        "grouped_metrics_recomputed_exact": recomputed == report["grouped_oof"],
        "gate_recomputed_exact": recomputed_gate == report["gate_by_model"],
        "label_counts_3_rescue_7_harm_44_tie": report["label_counts"] == {"c6_rescue_over_c1": 3, "c6_harm_vs_c1": 7, "tie": 44},
        "final_status_exact": report["final_status"] == status["status"] == final and status["passing_models"] == passing,
        "cohort_never_authorized_or_run": report["cohort_108_authorized"] is False and status["cohort_108_authorized"] is False and status["automatic_next_stage"] is False,
        "report_and_status_self_hashes": report["report_sha256"] == sha256_json({k: v for k, v in report.items() if k != "report_sha256"}) and status["status_sha256"] == sha256_json({k: v for k, v in status.items() if k != "status_sha256"}),
        "all_source_and_table_hashes_current": report["source_sha256"]["formal_rows"] == sha256_file(FORMAL) and report["source_sha256"]["inventory"] == sha256_file(INVENTORY) and report["table_sha256"]["dataset"] == sha256_file(DATASET) and report["table_sha256"]["splits"] == sha256_file(SPLITS) and report["table_sha256"]["predictions"] == sha256_file(PREDICTIONS),
        "no_simulator_provider_candidate_calibration_locked": all(value == 0 for value in report["counters"].values()),
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_q2_d1_independent_validation_v1",
        "status": "Q2_D1_INDEPENDENT_VALIDATION_PASS" if passed else "Q2_D1_INDEPENDENT_VALIDATION_FAIL",
        "scientific_status": final if passed else None,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "recomputed_grouped_oof": recomputed,
        "recomputed_gate": recomputed_gate,
        "source_sha256": {"dataset": sha256_file(DATASET), "predictions": sha256_file(PREDICTIONS), "report": sha256_file(REPORT), "status": sha256_file(STATUS)},
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"], final)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
