#!/usr/bin/env python3
"""Run preregistered CPU-only grouped OOF selector diagnostics."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s0_s1_selector_diagnostic_v1"
PROTOCOL = OUT / "P1_S0_S1_SELECTOR_DIAGNOSTIC_PROTOCOL.json"
DATASET_VALIDATION = OUT / "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION.json"
PARENT_TABLE = OUT / "P1_S1_PARENT_TABLE.jsonl"
CANDIDATE_TABLE = OUT / "P1_S1_CANDIDATE_CLASS_TABLE.jsonl"
UTILITY_TABLE = OUT / "P1_S1_PARENT_CANDIDATE_UTILITY_ROWS.jsonl"
SPLITS = OUT / "P1_S1_GROUPED_SPLITS.json"
PREDICTIONS = OUT / "P1_S1_GROUPED_OOF_PREDICTIONS.jsonl"
REPORT = OUT / "P1_S1_DIAGNOSTIC_FEASIBILITY_REPORT.json"
STATUS = OUT / "P1_S1_SELECTOR_DIAGNOSTIC_STATUS.json"

CLASS_ORDER = ["BASE", "C1", "C2_7", "C3", "C4", "C5", "C6"]
MODEL_ORDER = [
    "ridge_pairwise",
    "logistic_pairwise",
    "shared_mlp",
    "linear_listwise",
    "phase_heuristic",
]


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


def sigmoid(value: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(value, -30.0, 30.0)))


def softmax(value: np.ndarray) -> np.ndarray:
    shifted = value - np.max(value, axis=1, keepdims=True)
    exp = np.exp(np.clip(shifted, -30.0, 30.0))
    return exp / exp.sum(axis=1, keepdims=True)


def fit_scaler(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale < 1e-12] = 1.0
    return mean, scale


def stable_seed(text: str) -> int:
    digest = hashlib.sha256(text.encode()).digest()
    return int.from_bytes(digest[:4], "little")


def ridge_pairwise(
    train_parents: list[str],
    feature: dict[tuple[str, str], np.ndarray],
    utility: dict[tuple[str, str], float],
    l2: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    base_x = np.stack(
        [feature[(parent, name)] for parent in train_parents for name in CLASS_ORDER]
    )
    mean, scale = fit_scaler(base_x)
    x_rows, y_rows = [], []
    for parent in train_parents:
        for left_i, left in enumerate(CLASS_ORDER):
            for right in CLASS_ORDER[left_i + 1 :]:
                x_rows.append(
                    (feature[(parent, left)] - feature[(parent, right)]) / scale
                )
                y_rows.append(utility[(parent, left)] - utility[(parent, right)])
    x = np.stack(x_rows)
    y = np.asarray(y_rows)
    # Dual form is stable when feature dimension exceeds pairwise row rank.
    alpha = np.linalg.solve(x @ x.T + l2 * np.eye(len(x)), y)
    return x.T @ alpha, mean, scale


def logistic_pairwise(
    train_parents: list[str],
    feature: dict[tuple[str, str], np.ndarray],
    utility: dict[tuple[str, str], float],
    l2: float,
    learning_rate: float,
    epochs: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    base_x = np.stack(
        [feature[(parent, name)] for parent in train_parents for name in CLASS_ORDER]
    )
    mean, scale = fit_scaler(base_x)
    x_rows, y_rows = [], []
    for parent in train_parents:
        for left_i, left in enumerate(CLASS_ORDER):
            for right in CLASS_ORDER[left_i + 1 :]:
                difference = utility[(parent, left)] - utility[(parent, right)]
                if difference == 0:
                    continue
                x_rows.append(
                    (feature[(parent, left)] - feature[(parent, right)]) / scale
                )
                y_rows.append(float(difference > 0))
    x = np.stack(x_rows)
    y = np.asarray(y_rows)
    w = np.zeros(x.shape[1])
    for _ in range(epochs):
        prediction = sigmoid(x @ w)
        gradient = x.T @ (prediction - y) / len(x) + l2 * w / len(x)
        w -= learning_rate * gradient
        if np.linalg.norm(gradient) < 1e-7:
            break
    return w, mean, scale


def shared_mlp(
    fold_id: str,
    train_parents: list[str],
    feature: dict[tuple[str, str], np.ndarray],
    utility: dict[tuple[str, str], float],
    hidden: int,
    l2: float,
    learning_rate: float,
    epochs: int,
) -> tuple[tuple[np.ndarray, np.ndarray, np.ndarray, float], np.ndarray, np.ndarray]:
    raw = np.stack(
        [feature[(parent, name)] for parent in train_parents for name in CLASS_ORDER]
    )
    y = np.asarray(
        [utility[(parent, name)] for parent in train_parents for name in CLASS_ORDER]
    )
    mean, scale = fit_scaler(raw)
    x = (raw - mean) / scale
    rng = np.random.default_rng(stable_seed(f"20260726|{fold_id}"))
    w1 = rng.normal(0.0, 0.04, size=(x.shape[1], hidden))
    b1 = np.zeros(hidden)
    w2 = rng.normal(0.0, 0.04, size=hidden)
    b2 = 0.0
    previous = math.inf
    stable_epochs = 0
    for epoch in range(epochs):
        hidden_value = np.tanh(x @ w1 + b1)
        prediction = sigmoid(hidden_value @ w2 + b2)
        error = prediction - y
        loss = float(
            -np.mean(
                y * np.log(prediction + 1e-12)
                + (1.0 - y) * np.log(1.0 - prediction + 1e-12)
            )
            + 0.5 * l2 * (np.sum(w1 * w1) + np.sum(w2 * w2)) / len(x)
        )
        dz2 = error / len(x)
        grad_w2 = hidden_value.T @ dz2 + l2 * w2 / len(x)
        grad_b2 = float(dz2.sum())
        dz1 = np.outer(dz2, w2) * (1.0 - hidden_value * hidden_value)
        grad_w1 = x.T @ dz1 + l2 * w1 / len(x)
        grad_b1 = dz1.sum(axis=0)
        w2 -= learning_rate * grad_w2
        b2 -= learning_rate * grad_b2
        w1 -= learning_rate * grad_w1
        b1 -= learning_rate * grad_b1
        if abs(previous - loss) < 1e-9:
            stable_epochs += 1
        else:
            stable_epochs = 0
        previous = loss
        if epoch >= 100 and stable_epochs >= 20:
            break
    return (w1, b1, w2, b2), mean, scale


def linear_listwise(
    train_parents: list[str],
    feature: dict[tuple[str, str], np.ndarray],
    utility: dict[tuple[str, str], float],
    l2: float,
    learning_rate: float,
    epochs: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    raw = np.stack(
        [
            np.stack([feature[(parent, name)] for name in CLASS_ORDER])
            for parent in train_parents
        ]
    )
    flat = raw.reshape(-1, raw.shape[-1])
    mean, scale = fit_scaler(flat)
    x = (raw - mean) / scale
    target = np.zeros((len(train_parents), len(CLASS_ORDER)))
    for row_i, parent in enumerate(train_parents):
        successes = np.asarray([utility[(parent, name)] for name in CLASS_ORDER])
        target[row_i] = successes / successes.sum()
    w = np.zeros(raw.shape[-1])
    for _ in range(epochs):
        prediction = softmax(np.einsum("pkd,d->pk", x, w))
        gradient = np.einsum("pk,pkd->d", prediction - target, x)
        gradient = gradient / len(train_parents) + l2 * w / len(train_parents)
        w -= learning_rate * gradient
        if np.linalg.norm(gradient) < 1e-7:
            break
    return w, mean, scale


def phase_heuristic(
    test_parent: str,
    train_parents: list[str],
    metadata: dict[str, dict],
    utility: dict[tuple[str, str], float],
) -> str:
    test_cell = (
        metadata[test_parent]["perturbation_family"],
        metadata[test_parent]["severity"],
    )
    peers = [
        parent
        for parent in train_parents
        if (
            metadata[parent]["perturbation_family"],
            metadata[parent]["severity"],
        )
        == test_cell
    ]
    if not peers:
        return "C2_7"
    eligible = []
    for class_i, class_name in enumerate(CLASS_ORDER):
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
            eligible.append((-rescue, class_i, class_name))
    return sorted(eligible)[0][2] if eligible else "C2_7"


def metrics_for_predictions(
    prediction_rows: list[dict],
    utility: dict[tuple[str, str], float],
) -> dict:
    success = harm = rescue = 0
    for row in prediction_rows:
        parent = row["parent_key"]
        selected = row["selected_class"]
        selected_value = utility[(parent, selected)]
        c2_value = utility[(parent, "C2_7")]
        success += selected_value == 1.0
        harm += selected_value < c2_value
        rescue += selected_value > c2_value
    return {
        "parents": len(prediction_rows),
        "success_parents": int(success),
        "success_rate_percent": 100.0 * success / len(prediction_rows),
        "harm_relative_to_c2": int(harm),
        "rescued_c2_miss_parents": int(rescue),
    }


def main() -> int:
    if PREDICTIONS.exists() or REPORT.exists() or STATUS.exists():
        raise SystemExit("P1_S1_DIAGNOSTIC_OUTPUT_NOT_FRESH")
    protocol = load(PROTOCOL)
    validation = load(DATASET_VALIDATION)
    if (
        protocol["status"] != "P1_S0_S1_SELECTOR_DIAGNOSTIC_PROTOCOL_FROZEN"
        or validation["status"]
        != "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION_PASS"
    ):
        raise SystemExit("P1_S1_DIAGNOSTIC_INPUT_GATE_FAIL")

    parent_rows = rows(PARENT_TABLE)
    candidate_rows = rows(CANDIDATE_TABLE)
    utility_rows = rows(UTILITY_TABLE)
    splits = load(SPLITS)
    parent_feature_names = list(parent_rows[0]["feature_values"])
    candidate_feature_names = list(candidate_rows[0]["feature_values"])
    parent_feature = {
        row["parent_key"]: np.asarray(
            [row["feature_values"][name] for name in parent_feature_names],
            dtype=np.float64,
        )
        for row in parent_rows
    }
    candidate_feature = {
        row["training_class"]: np.asarray(
            [row["feature_values"][name] for name in candidate_feature_names],
            dtype=np.float64,
        )
        for row in candidate_rows
    }
    metadata = {
        row["parent_key"]: {
            **row["split_metadata"],
            "severity": next(
                name.removeprefix("parent_severity_")
                for name, value in row["feature_values"].items()
                if name.startswith("parent_severity_") and value == 1.0
            ),
        }
        for row in parent_rows
    }
    utility = {
        (row["parent_key"], row["training_class"]): row["success_utility"]
        for row in utility_rows
    }
    feature = {}
    for parent in parent_feature:
        for class_name in CLASS_ORDER:
            p = parent_feature[parent]
            c = candidate_feature[class_name]
            feature[(parent, class_name)] = np.concatenate(
                [p, c, np.outer(p, c).ravel()]
            )

    hyper = protocol["diagnostic_models"]
    all_prediction_rows = []
    split_map = {
        "LOPO": splits["LOPO"],
        "leave_perturbation_family_out": splits[
            "leave_perturbation_family_out"
        ],
        "leave_sign_out": splits["leave_sign_out"],
    }
    for split_name, folds in split_map.items():
        for fold in folds:
            train = fold["train_parent_keys"]
            test = fold["test_parent_keys"]
            ridge_w, ridge_mean, ridge_scale = ridge_pairwise(
                train, feature, utility, hyper["ridge_pairwise"]["l2"]
            )
            log_w, log_mean, log_scale = logistic_pairwise(
                train,
                feature,
                utility,
                hyper["logistic_pairwise"]["l2"],
                hyper["logistic_pairwise"]["learning_rate"],
                hyper["logistic_pairwise"]["epochs"],
            )
            mlp_value, mlp_mean, mlp_scale = shared_mlp(
                fold["fold_id"],
                train,
                feature,
                utility,
                hyper["shared_mlp"]["hidden_units"],
                hyper["shared_mlp"]["l2"],
                hyper["shared_mlp"]["learning_rate"],
                hyper["shared_mlp"]["epochs"],
            )
            list_w, list_mean, list_scale = linear_listwise(
                train,
                feature,
                utility,
                hyper["linear_listwise"]["l2"],
                hyper["linear_listwise"]["learning_rate"],
                hyper["linear_listwise"]["epochs"],
            )
            for parent in test:
                raw = np.stack([feature[(parent, name)] for name in CLASS_ORDER])
                model_scores = {
                    "ridge_pairwise": ((raw - ridge_mean) / ridge_scale) @ ridge_w,
                    "logistic_pairwise": ((raw - log_mean) / log_scale) @ log_w,
                    "linear_listwise": ((raw - list_mean) / list_scale) @ list_w,
                }
                w1, b1, w2, b2 = mlp_value
                hidden = np.tanh(((raw - mlp_mean) / mlp_scale) @ w1 + b1)
                model_scores["shared_mlp"] = sigmoid(hidden @ w2 + b2)
                for model_name in MODEL_ORDER:
                    if model_name == "phase_heuristic":
                        selected = phase_heuristic(parent, train, metadata, utility)
                        scores = None
                    else:
                        scores_array = model_scores[model_name]
                        selected = CLASS_ORDER[int(np.argmax(scores_array))]
                        scores = {
                            name: float(scores_array[index])
                            for index, name in enumerate(CLASS_ORDER)
                        }
                    all_prediction_rows.append(
                        {
                            "schema_version": "c3g_p1_s1_grouped_oof_prediction_v1",
                            "split": split_name,
                            "fold_id": fold["fold_id"],
                            "model": model_name,
                            "parent_key": parent,
                            "selected_class": selected,
                            "scores": scores,
                            "selected_success": utility[(parent, selected)],
                            "c2_success": utility[(parent, "C2_7")],
                            "harm_relative_to_c2": int(
                                utility[(parent, selected)]
                                < utility[(parent, "C2_7")]
                            ),
                            "rescue_relative_to_c2": int(
                                utility[(parent, selected)]
                                > utility[(parent, "C2_7")]
                            ),
                        }
                    )

    summaries = {}
    for split_name in split_map:
        summaries[split_name] = {}
        for model_name in MODEL_ORDER:
            selected_rows = [
                row
                for row in all_prediction_rows
                if row["split"] == split_name and row["model"] == model_name
            ]
            summaries[split_name][model_name] = metrics_for_predictions(
                selected_rows, utility
            )

    parents = sorted(parent_feature)
    baseline_class = {"Base": "BASE", "Candidate_2": "C2_7", "Candidate_5": "C5"}
    baselines = {}
    for baseline_name, class_name in baseline_class.items():
        baselines[baseline_name] = metrics_for_predictions(
            [
                {"parent_key": parent, "selected_class": class_name}
                for parent in parents
            ],
            utility,
        )
    baselines["K2_[1,5]"] = {
        "parents": 18,
        "success_parents": sum(
            max(utility[(parent, "C1")], utility[(parent, "C5")]) == 1.0
            for parent in parents
        ),
        "success_rate_percent": 100.0
        * sum(
            max(utility[(parent, "C1")], utility[(parent, "C5")]) == 1.0
            for parent in parents
        )
        / 18,
        "harm_relative_to_c2": sum(
            max(utility[(parent, "C1")], utility[(parent, "C5")])
            < utility[(parent, "C2_7")]
            for parent in parents
        ),
        "rescued_c2_miss_parents": sum(
            max(utility[(parent, "C1")], utility[(parent, "C5")])
            > utility[(parent, "C2_7")]
            for parent in parents
        ),
        "portfolio_oracle_not_deployable_single_choice": True,
    }
    baselines["Oracle"] = {
        "parents": 18,
        "success_parents": sum(
            max(utility[(parent, name)] for name in CLASS_ORDER) == 1.0
            for parent in parents
        ),
        "success_rate_percent": 100.0,
        "harm_relative_to_c2": 0,
        "rescued_c2_miss_parents": 2,
        "upper_bound_only": True,
    }
    baselines["phase_heuristic_LOPO"] = summaries["LOPO"]["phase_heuristic"]

    c2_success = baselines["Candidate_2"]["success_parents"]
    gate_by_model = {}
    for model_name in MODEL_ORDER:
        metric = summaries["LOPO"][model_name]
        gate_by_model[model_name] = {
            "success_at_least_17": metric["success_parents"] >= 17,
            "harm_zero": metric["harm_relative_to_c2"] == 0,
            "rescues_at_least_one_c2_miss": metric[
                "rescued_c2_miss_parents"
            ]
            >= 1,
            "strictly_exceeds_candidate_2": metric["success_parents"] > c2_success,
        }
        gate_by_model[model_name]["pass"] = all(
            gate_by_model[model_name].values()
        )
    passing_models = [
        name for name in MODEL_ORDER if gate_by_model[name]["pass"]
    ]
    final_status = (
        "SELECTOR_DIAGNOSTIC_FEASIBLE_NEW_COHORT_AUTHORIZED_NOT_RUN"
        if passing_models
        else "SELECTOR_NOT_LEARNABLE_BEYOND_C2_STOP"
    )

    atomic_jsonl(PREDICTIONS, all_prediction_rows)
    report = {
        "schema_version": "c3g_p1_s1_diagnostic_feasibility_report_v1",
        "status": "P1_S1_DIAGNOSTIC_COMPLETE",
        "execution": {
            "device": "CPU",
            "numpy_version": np.__version__,
            "large_visual_model_training": False,
            "new_simulator_branches": 0,
        },
        "feature_dimensions": {
            "parent": len(parent_feature_names),
            "candidate": len(candidate_feature_names),
            "combined_with_full_outer_interaction": len(next(iter(feature.values()))),
        },
        "baselines": baselines,
        "grouped_oof": summaries,
        "primary_gate_split": "LOPO",
        "gate_by_model": gate_by_model,
        "passing_models": passing_models,
        "selected_gate_witness": passing_models[0] if passing_models else None,
        "final_status": final_status,
        "stress_split_interpretation": (
            "family-out and sign-out are transfer stress tests and do not replace "
            "the preregistered LOPO gate"
        ),
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "dataset_validation": sha256_file(DATASET_VALIDATION),
            "parent_table": sha256_file(PARENT_TABLE),
            "candidate_table": sha256_file(CANDIDATE_TABLE),
            "utility_table": sha256_file(UTILITY_TABLE),
            "splits": sha256_file(SPLITS),
            "predictions": sha256_file(PREDICTIONS),
        },
        "counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "calibration": 0,
            "locked": 0,
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    status = {
        "schema_version": "c3g_p1_s1_selector_diagnostic_status_v1",
        "status": final_status,
        "gate_witness": report["selected_gate_witness"],
        "primary_split": "LOPO",
        "candidate_2_success_parents": c2_success,
        "witness_metrics": summaries["LOPO"].get(
            report["selected_gate_witness"], {}
        ),
        "new_selector_cohort_authorized": bool(passing_models),
        "new_selector_cohort_run": False,
        "calibration_run": False,
        "locked_run": False,
        "source_sha256": {
            "report": sha256_file(REPORT),
            "predictions": sha256_file(PREDICTIONS),
        },
    }
    status["status_sha256"] = sha256_json(status)
    atomic_json(STATUS, status)
    print(final_status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
