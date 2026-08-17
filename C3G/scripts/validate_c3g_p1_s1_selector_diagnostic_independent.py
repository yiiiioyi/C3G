#!/usr/bin/env python3
"""Independent S1 grouped-OOF and final-gate recomputation."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s0_s1_selector_diagnostic_v1"
PROTOCOL = OUT / "P1_S0_S1_SELECTOR_DIAGNOSTIC_PROTOCOL.json"
DATASET_VALIDATION = OUT / "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION.json"
PARENTS = OUT / "P1_S1_PARENT_TABLE.jsonl"
UTILITIES = OUT / "P1_S1_PARENT_CANDIDATE_UTILITY_ROWS.jsonl"
SPLITS = OUT / "P1_S1_GROUPED_SPLITS.json"
PREDICTIONS = OUT / "P1_S1_GROUPED_OOF_PREDICTIONS.jsonl"
REPORT = OUT / "P1_S1_DIAGNOSTIC_FEASIBILITY_REPORT.json"
STATUS = OUT / "P1_S1_SELECTOR_DIAGNOSTIC_STATUS.json"
OUTPUT = OUT / "P1_S1_DIAGNOSTIC_INDEPENDENT_VALIDATION.json"

CLASS_ORDER = ["BASE", "C1", "C2_7", "C3", "C4", "C5", "C6"]
MODEL_ORDER = [
    "ridge_pairwise",
    "logistic_pairwise",
    "shared_mlp",
    "linear_listwise",
    "phase_heuristic",
]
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


def recompute_metric(
    prediction_rows: list[dict], utility: dict[tuple[str, str], float]
) -> dict:
    success = harm = rescue = 0
    for row in prediction_rows:
        parent = row["parent_key"]
        selected = utility[(parent, row["selected_class"])]
        c2 = utility[(parent, "C2_7")]
        success += selected == 1.0
        harm += selected < c2
        rescue += selected > c2
    return {
        "parents": len(prediction_rows),
        "success_parents": int(success),
        "success_rate_percent": 100.0 * success / len(prediction_rows),
        "harm_relative_to_c2": int(harm),
        "rescued_c2_miss_parents": int(rescue),
    }


def independent_phase_choice(
    test_parent: str,
    train: list[str],
    metadata: dict[str, tuple[str, str]],
    utility: dict[tuple[str, str], float],
) -> str:
    peers = [parent for parent in train if metadata[parent] == metadata[test_parent]]
    if not peers:
        return "C2_7"
    possible = []
    for index, class_name in enumerate(CLASS_ORDER):
        if class_name == "C2_7":
            continue
        rescue = sum(
            utility[(parent, class_name)] > utility[(parent, "C2_7")]
            for parent in peers
        )
        harm = sum(
            utility[(parent, class_name)] < utility[(parent, "C2_7")]
            for parent in peers
        )
        if rescue > 0 and harm == 0:
            possible.append((-rescue, index, class_name))
    return sorted(possible)[0][2] if possible else "C2_7"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_S1_DIAGNOSTIC_VALIDATION_NOT_FRESH")
    protocol = load(PROTOCOL)
    dataset_validation = load(DATASET_VALIDATION)
    parent_rows = rows(PARENTS)
    utility_rows = rows(UTILITIES)
    splits = load(SPLITS)
    predictions = rows(PREDICTIONS)
    report = load(REPORT)
    status = load(STATUS)
    utility = {
        (row["parent_key"], row["training_class"]): row["success_utility"]
        for row in utility_rows
    }
    metadata = {}
    for row in parent_rows:
        severity = next(
            name.removeprefix("parent_severity_")
            for name, value in row["feature_values"].items()
            if name.startswith("parent_severity_") and value == 1.0
        )
        metadata[row["parent_key"]] = (
            row["split_metadata"]["perturbation_family"],
            severity,
        )

    fold_lookup = {
        (split_name, fold["fold_id"]): fold
        for split_name in SPLIT_NAMES
        for fold in splits[split_name]
    }
    coordinates_unique = len(
        {
            (row["split"], row["fold_id"], row["model"], row["parent_key"])
            for row in predictions
        }
    ) == len(predictions)
    held_out_exact = True
    row_labels_exact = True
    for row in predictions:
        fold = fold_lookup[(row["split"], row["fold_id"])]
        held_out_exact &= row["parent_key"] in fold["test_parent_keys"]
        held_out_exact &= row["parent_key"] not in fold["train_parent_keys"]
        selected = utility[(row["parent_key"], row["selected_class"])]
        c2 = utility[(row["parent_key"], "C2_7")]
        row_labels_exact &= row["selected_success"] == selected
        row_labels_exact &= row["c2_success"] == c2
        row_labels_exact &= row["harm_relative_to_c2"] == int(selected < c2)
        row_labels_exact &= row["rescue_relative_to_c2"] == int(selected > c2)

    expected_prediction_count = sum(
        len(fold["test_parent_keys"])
        for split_name in SPLIT_NAMES
        for fold in splits[split_name]
    ) * len(MODEL_ORDER)
    summaries = {}
    report_summaries_exact = True
    for split_name in SPLIT_NAMES:
        summaries[split_name] = {}
        for model in MODEL_ORDER:
            selected = [
                row
                for row in predictions
                if row["split"] == split_name and row["model"] == model
            ]
            metric = recompute_metric(selected, utility)
            summaries[split_name][model] = metric
            report_summaries_exact &= metric == report["grouped_oof"][split_name][model]

    phase_exact = True
    phase_outcome_firewall = True
    for row in predictions:
        if row["model"] != "phase_heuristic":
            continue
        fold = fold_lookup[(row["split"], row["fold_id"])]
        expected = independent_phase_choice(
            row["parent_key"],
            fold["train_parent_keys"],
            metadata,
            utility,
        )
        phase_exact &= row["selected_class"] == expected
        # The independent choice receives only train keys above.
        phase_outcome_firewall &= row["parent_key"] not in fold["train_parent_keys"]

    c2_success = sum(
        utility[(parent, "C2_7")] == 1.0 for parent in metadata
    )
    gate_by_model = {}
    for model in MODEL_ORDER:
        metric = summaries["LOPO"][model]
        gate_by_model[model] = {
            "success_at_least_17": metric["success_parents"] >= 17,
            "harm_zero": metric["harm_relative_to_c2"] == 0,
            "rescues_at_least_one_c2_miss": metric[
                "rescued_c2_miss_parents"
            ]
            >= 1,
            "strictly_exceeds_candidate_2": metric["success_parents"] > c2_success,
        }
        gate_by_model[model]["pass"] = all(gate_by_model[model].values())
    passing = [name for name in MODEL_ORDER if gate_by_model[name]["pass"]]
    recomputed_status = (
        "SELECTOR_DIAGNOSTIC_FEASIBLE_NEW_COHORT_AUTHORIZED_NOT_RUN"
        if passing
        else "SELECTOR_NOT_LEARNABLE_BEYOND_C2_STOP"
    )
    counters_zero = all(value == 0 for value in report["counters"].values())
    checks = {
        "protocol_frozen_before_diagnostic": protocol["status"]
        == "P1_S0_S1_SELECTOR_DIAGNOSTIC_PROTOCOL_FROZEN",
        "dataset_independent_validation_pass": dataset_validation["status"]
        == "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION_PASS",
        "prediction_coordinates_unique_complete": coordinates_unique
        and len(predictions) == expected_prediction_count == 270,
        "all_predictions_are_parent_grouped_oof": held_out_exact,
        "prediction_labels_recomputed_exact": row_labels_exact,
        "all_report_summaries_recomputed_exact": report_summaries_exact,
        "phase_heuristic_train_only_recomputed_exact": phase_exact
        and phase_outcome_firewall,
        "gate_recomputed_exact": gate_by_model == report["gate_by_model"],
        "only_phase_heuristic_passes": passing == ["phase_heuristic"],
        "final_status_exact": recomputed_status
        == report["final_status"]
        == status["status"],
        "cohort_authorized_not_run": status["new_selector_cohort_authorized"]
        is True
        and status["new_selector_cohort_run"] is False,
        "no_simulator_provider_calibration_locked": counters_zero
        and status["calibration_run"] is False
        and status["locked_run"] is False,
    }
    value = {
        "schema_version": "c3g_p1_s1_diagnostic_independent_validation_v1",
        "status": "P1_S1_DIAGNOSTIC_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S1_DIAGNOSTIC_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "recomputed_grouped_oof": summaries,
        "recomputed_gate_by_model": gate_by_model,
        "recomputed_passing_models": passing,
        "recomputed_final_status": recomputed_status,
        "scientific_caveat": (
            "The gate is witnessed only by the train-cell phase heuristic; "
            "none of the four parametric diagnostic models exceeds Candidate 2."
        ),
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "dataset_validation": sha256_file(DATASET_VALIDATION),
            "parents": sha256_file(PARENTS),
            "utilities": sha256_file(UTILITIES),
            "splits": sha256_file(SPLITS),
            "predictions": sha256_file(PREDICTIONS),
            "report": sha256_file(REPORT),
            "status": sha256_file(STATUS),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
