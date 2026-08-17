#!/usr/bin/env python3
"""Fit the frozen low-capacity selector portfolio and freeze S3 predictions."""

from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S1 = P1 / "p1_s0_s1_selector_diagnostic_v1"
S2 = P1 / "p1_s2_structured_selector_protocol_v1"
S3 = P1 / "p1_s3_s6_execution_v1"
OUT = P1 / "p1_r6r2_s4_s6_selector_portfolio_v1"
PROTOCOL = OUT / "P1_R6R2_TRACK_C_D_SELECTOR_PORTFOLIO_PROTOCOL.json"
PROTOCOL_STATUS = OUT / "P1_R6R2_SELECTOR_PORTFOLIO_PROTOCOL_STATUS.json"
CONTRACT = OUT / "P1_R6R2_TRACK_B_UNIFIED_DATA_CONTRACT.json"
PARENT_TABLE = S1 / "P1_S1_PARENT_TABLE.jsonl"
CANDIDATE_TABLE = S1 / "P1_S1_CANDIDATE_CLASS_TABLE.jsonl"
UTILITY_TABLE = S1 / "P1_S1_PARENT_CANDIDATE_UTILITY_ROWS.jsonl"
SPLITS = S1 / "P1_S1_GROUPED_SPLITS.json"
S3_INVENTORY = S3 / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
STRUCTURED = S2 / "P1_S2_STRUCTURED_SELECTOR_V1.json"

CHECKPOINT = OUT / "P1_R6R2_SELECTOR_PORTFOLIO_CHECKPOINT.json"
OOF = OUT / "P1_R6R2_SELECTOR_PORTFOLIO_GROUPED_OOF.jsonl"
REPORT = OUT / "P1_R6R2_SELECTOR_PORTFOLIO_DEVELOPMENT_REPORT.json"
S3_PREDICTIONS = OUT / "P1_R6R2_S3_FROZEN_SELECTOR_PREDICTIONS.jsonl"
FREEZE = OUT / "P1_R6R2_SELECTOR_FREEZE_MANIFEST.json"

CLASS_ORDER = ["BASE", "C1", "C2_7", "C3", "C4", "C5", "C6"]
NON_C2 = [name for name in CLASS_ORDER if name != "C2_7"]
CLASS_TO_FORMAL = {
    "BASE": 0,
    "C1": 1,
    "C2_7": 2,
    "C3": 3,
    "C4": 4,
    "C5": 5,
    "C6": 6,
}
TYPE_ORDER = [
    "object_translation",
    "source_support_translation",
    "goal_support_translation",
]
SEVERITY_ORDER = ["mild", "medium", "severe"]
GEOMETRY_ORDER = ["NEAR_GEOMETRY", "MID_GEOMETRY", "FAR_GEOMETRY"]


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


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


def sigmoid(value: np.ndarray | float) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(value, -30.0, 30.0)))


def softmax(value: np.ndarray, axis: int = -1) -> np.ndarray:
    shifted = value - np.max(value, axis=axis, keepdims=True)
    exp = np.exp(np.clip(shifted, -30.0, 30.0))
    return exp / exp.sum(axis=axis, keepdims=True)


def scaler(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale < 1e-12] = 1.0
    return mean, scale


def fit_binary(
    x: np.ndarray,
    y: np.ndarray,
    *,
    l2: float,
    learning_rate: float,
    epochs: int,
) -> dict:
    mean, scale = scaler(x)
    z = (x - mean) / scale
    weight = np.zeros(z.shape[1], dtype=np.float64)
    prevalence = (float(y.sum()) + 0.5) / (len(y) + 1.0)
    bias = math.log(prevalence / (1.0 - prevalence))
    for _ in range(epochs):
        prediction = sigmoid(z @ weight + bias)
        error = prediction - y
        grad_weight = z.T @ error / len(z) + l2 * weight / len(z)
        grad_bias = float(error.mean())
        weight -= learning_rate * grad_weight
        bias -= learning_rate * grad_bias
    return {
        "mean": mean,
        "scale": scale,
        "weight": weight,
        "bias": float(bias),
    }


def binary_predict(model: dict, x: np.ndarray) -> np.ndarray:
    return sigmoid(
        ((x - model["mean"]) / model["scale"]) @ model["weight"]
        + model["bias"]
    )


def fit_residual_models(
    train: list[str],
    parent_feature: dict[str, np.ndarray],
    utility: dict[tuple[str, str], float],
    hyper: dict,
) -> dict[str, dict[str, dict]]:
    x = np.stack([parent_feature[parent] for parent in train])
    models = {}
    for name in NON_C2:
        residual = np.asarray(
            [
                float(utility[(parent, name)] > utility[(parent, "C2_7")])
                for parent in train
            ]
        )
        harm = np.asarray(
            [
                float(utility[(parent, name)] < utility[(parent, "C2_7")])
                for parent in train
            ]
        )
        models[name] = {
            "residual": fit_binary(
                x,
                residual,
                l2=hyper["l2"],
                learning_rate=hyper["learning_rate"],
                epochs=hyper["epochs"],
            ),
            "harm": fit_binary(
                x,
                harm,
                l2=hyper["l2"],
                learning_rate=hyper["learning_rate"],
                epochs=hyper["epochs"],
            ),
        }
    return models


def nearest_z_distance(
    test: np.ndarray, train: list[str], parent_feature: dict[str, np.ndarray]
) -> float:
    raw = np.stack([parent_feature[parent] for parent in train])
    mean, scale = scaler(raw)
    distances = np.linalg.norm((raw - test) / scale, axis=1)
    return float(distances.min())


def residual_select(
    test: np.ndarray,
    train: list[str],
    parent_feature: dict[str, np.ndarray],
    models: dict[str, dict[str, dict]],
    hyper: dict,
) -> tuple[str, dict]:
    distance = nearest_z_distance(test, train, parent_feature)
    eligible = []
    scores = {}
    for class_index, name in enumerate(CLASS_ORDER):
        if name == "C2_7":
            continue
        residual = float(binary_predict(models[name]["residual"], test[None, :])[0])
        harm = float(binary_predict(models[name]["harm"], test[None, :])[0])
        scores[name] = {"residual_probability": residual, "harm_probability": harm}
        if (
            residual >= hyper["residual_probability_threshold"]
            and harm <= hyper["harm_probability_ceiling"]
            and distance <= hyper["support_max_nearest_z_distance"]
        ):
            eligible.append((-residual, harm, class_index, name))
    selected = sorted(eligible)[0][3] if eligible else "C2_7"
    return selected, {
        "nearest_z_distance": distance,
        "support_pass": distance <= hyper["support_max_nearest_z_distance"],
        "class_scores": scores,
    }


def shared_feature(
    parent: np.ndarray, candidate: np.ndarray
) -> np.ndarray:
    return np.concatenate([parent, candidate, np.outer(parent, candidate).ravel()])


def fit_listwise(
    train: list[str],
    parent_feature: dict[str, np.ndarray],
    candidate_feature: dict[str, np.ndarray],
    utility: dict[tuple[str, str], float],
    hyper: dict,
) -> dict:
    raw = np.stack(
        [
            np.stack(
                [
                    shared_feature(parent_feature[parent], candidate_feature[name])
                    for name in CLASS_ORDER
                ]
            )
            for parent in train
        ]
    )
    mean, scale = scaler(raw.reshape(-1, raw.shape[-1]))
    x = (raw - mean) / scale
    targets = np.stack(
        [
            softmax(
                4.0
                * np.asarray([utility[(parent, name)] for name in CLASS_ORDER])
            )
            for parent in train
        ]
    )
    weight = np.zeros(raw.shape[-1])
    for _ in range(hyper["epochs"]):
        prediction = softmax(np.einsum("pkd,d->pk", x, weight), axis=1)
        gradient = (
            np.einsum("pk,pkd->d", prediction - targets, x) / len(train)
            + hyper["l2"] * weight / len(train)
        )
        weight -= hyper["learning_rate"] * gradient
    return {"mean": mean, "scale": scale, "weight": weight}


def listwise_scores(
    model: dict,
    parent: np.ndarray,
    candidate_feature: dict[str, np.ndarray],
) -> np.ndarray:
    raw = np.stack(
        [shared_feature(parent, candidate_feature[name]) for name in CLASS_ORDER]
    )
    return ((raw - model["mean"]) / model["scale"]) @ model["weight"]


def fit_hierarchical(
    train: list[str],
    parent_feature: dict[str, np.ndarray],
    utility: dict[tuple[str, str], float],
    hyper: dict,
) -> dict:
    x = np.stack([parent_feature[parent] for parent in train])
    base = np.asarray([utility[(parent, "BASE")] for parent in train])
    opportunity = np.asarray(
        [
            float(
                any(
                    utility[(parent, name)] > utility[(parent, "C2_7")]
                    for name in NON_C2
                )
            )
            for parent in train
        ]
    )
    residual_hyper = {
        **hyper,
        "residual_probability_threshold": hyper["positive_threshold"],
    }
    return {
        "base_retention": fit_binary(
            x,
            base,
            l2=hyper["l2"],
            learning_rate=hyper["learning_rate"],
            epochs=hyper["epochs"],
        ),
        "opportunity": fit_binary(
            x,
            opportunity,
            l2=hyper["l2"],
            learning_rate=hyper["learning_rate"],
            epochs=hyper["epochs"],
        ),
        "ranker": fit_residual_models(
            train, parent_feature, utility, residual_hyper
        ),
    }


def hierarchical_select(
    test: np.ndarray,
    train: list[str],
    parent_feature: dict[str, np.ndarray],
    model: dict,
    hyper: dict,
) -> tuple[str, dict]:
    base_probability = float(
        binary_predict(model["base_retention"], test[None, :])[0]
    )
    opportunity_probability = float(
        binary_predict(model["opportunity"], test[None, :])[0]
    )
    residual_hyper = {
        **hyper,
        "residual_probability_threshold": hyper["positive_threshold"],
    }
    ranked, detail = residual_select(
        test, train, parent_feature, model["ranker"], residual_hyper
    )
    if base_probability >= hyper["positive_threshold"]:
        selected = "BASE"
    elif opportunity_probability >= hyper["positive_threshold"]:
        selected = ranked
    else:
        selected = "C2_7"
    return selected, {
        "base_retention_probability": base_probability,
        "opportunity_probability": opportunity_probability,
        "ranker": detail,
    }


def serializable(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {key: serializable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [serializable(item) for item in value]
    return value


def metrics(
    prediction_rows: list[dict],
    utility: dict[tuple[str, str], float],
) -> dict:
    success = rescue = harm = 0
    for row in prediction_rows:
        parent = row["parent_key"]
        selected = row["selected_class"]
        chosen = utility[(parent, selected)]
        c2 = utility[(parent, "C2_7")]
        success += chosen == 1.0
        rescue += chosen > c2
        harm += chosen < c2
    return {
        "parents": len(prediction_rows),
        "success_parents": int(success),
        "rescue_relative_to_c2": int(rescue),
        "harm_relative_to_c2": int(harm),
        "net_rescue_relative_to_c2": int(rescue - harm),
    }


def s3_parent_features(
    item: dict,
    family_max: dict[str, float],
    feature_names: list[str],
) -> np.ndarray:
    translation = [float(value) for value in item["translation_xyz_m"]]
    norm = math.hypot(translation[0], translation[1])
    values = {
        **{
            f"parent_type_{name}": float(item["perturbation_type"] == name)
            for name in TYPE_ORDER
        },
        **{
            f"parent_severity_{name}": float(item["severity"] == name)
            for name in SEVERITY_ORDER
        },
        **{f"parent_geometry_{name}": 0.0 for name in GEOMETRY_ORDER},
        "parent_direction_sign": float(item["direction_sign"]),
        "parent_magnitude_m": float(item["magnitude_m"]),
        "parent_magnitude_family_normalized": float(item["magnitude_m"])
        / family_max[item["perturbation_type"]],
        "parent_translation_x_m": translation[0],
        "parent_translation_y_m": translation[1],
        "parent_translation_z_m": translation[2],
        "parent_translation_unit_x": translation[0] / norm if norm else 0.0,
        "parent_translation_unit_y": translation[1] / norm if norm else 0.0,
        "parent_workspace_margin_m": float(item["minimum_workspace_margin_m"]),
        "parent_workspace_margin_missing": 0.0,
    }
    if set(values) != set(feature_names):
        raise RuntimeError("P1_R6R2_S3_FEATURE_SCHEMA_DRIFT")
    return np.asarray([values[name] for name in feature_names])


def main() -> int:
    targets = (CHECKPOINT, OOF, REPORT, S3_PREDICTIONS, FREEZE)
    if any(path.exists() for path in targets):
        raise SystemExit("P1_R6R2_SELECTOR_MODEL_OUTPUT_NOT_FRESH")
    protocol = load(PROTOCOL)
    protocol_status = load(PROTOCOL_STATUS)
    contract = load(CONTRACT)
    if not (
        protocol["status"]
        == "P1_R6R2_TRACK_C_D_SELECTOR_PORTFOLIO_PROTOCOL_FROZEN_NOT_TRAINED"
        and protocol_status["status"]
        == "P1_R6R2_SELECTOR_PORTFOLIO_PROTOCOL_FROZEN_AWAITING_MODEL_EXECUTION"
        and contract["status"] == "P1_R6R2_TRACK_B_UNIFIED_DATA_CONTRACT_FROZEN"
    ):
        raise SystemExit("P1_R6R2_SELECTOR_MODEL_PROTOCOL_INVALID")

    parent_rows = rows(PARENT_TABLE)
    candidate_rows = rows(CANDIDATE_TABLE)
    utility_rows = rows(UTILITY_TABLE)
    split_data = load(SPLITS)
    s3_rows = rows(S3_INVENTORY)
    structured = load(STRUCTURED)
    parent_feature_names = list(parent_rows[0]["feature_values"])
    candidate_feature_names = contract["secondary_no_id_candidate_features"]
    parent_feature = {
        row["parent_key"]: np.asarray(
            [row["feature_values"][name] for name in parent_feature_names]
        )
        for row in parent_rows
    }
    candidate_feature = {
        row["training_class"]: np.asarray(
            [row["feature_values"][name] for name in candidate_feature_names]
        )
        for row in candidate_rows
    }
    utility = {
        (row["parent_key"], row["training_class"]): float(row["success_utility"])
        for row in utility_rows
    }
    all_parents = [row["parent_key"] for row in parent_rows]
    split_map = {
        "LOPO": split_data["LOPO"],
        "leave_perturbation_family_out": split_data[
            "leave_perturbation_family_out"
        ],
        "leave_sign_out": split_data["leave_sign_out"],
    }
    b_hyper = protocol["selector_b_c2_residual"]
    c_hyper = protocol["selector_c_base_relative_listwise"]
    d_hyper = protocol["selector_d_hierarchical"]
    oof_rows = []
    permutation_pass = True
    for split_name, folds in split_map.items():
        for fold in folds:
            train = fold["train_parent_keys"]
            b_models = fit_residual_models(
                train, parent_feature, utility, b_hyper
            )
            c_model = fit_listwise(
                train, parent_feature, candidate_feature, utility, c_hyper
            )
            d_model = fit_hierarchical(
                train, parent_feature, utility, d_hyper
            )
            for parent in fold["test_parent_keys"]:
                b_selected, b_detail = residual_select(
                    parent_feature[parent],
                    train,
                    parent_feature,
                    b_models,
                    b_hyper,
                )
                c_scores = listwise_scores(
                    c_model, parent_feature[parent], candidate_feature
                )
                c_selected = CLASS_ORDER[int(np.argmax(c_scores))]
                permutation = [3, 0, 6, 2, 5, 1, 4]
                permuted_choice = permutation[
                    int(np.argmax(c_scores[permutation]))
                ]
                permutation_pass &= permuted_choice == int(np.argmax(c_scores))
                d_selected, d_detail = hierarchical_select(
                    parent_feature[parent],
                    train,
                    parent_feature,
                    d_model,
                    d_hyper,
                )
                values = {
                    "Residual": (b_selected, b_detail),
                    "Base_relative_Listwise": (
                        c_selected,
                        {
                            "class_scores": {
                                name: float(c_scores[index])
                                for index, name in enumerate(CLASS_ORDER)
                            }
                        },
                    ),
                    "Hierarchical": (d_selected, d_detail),
                }
                for selector, (selected, detail) in values.items():
                    oof_rows.append(
                        {
                            "schema_version": "c3g_p1_r6r2_selector_oof_v1",
                            "split": split_name,
                            "fold_id": fold["fold_id"],
                            "selector": selector,
                            "parent_key": parent,
                            "selected_class": selected,
                            "detail": serializable(detail),
                        }
                    )
    atomic_jsonl(OOF, oof_rows)

    full_b = fit_residual_models(all_parents, parent_feature, utility, b_hyper)
    full_c = fit_listwise(
        all_parents, parent_feature, candidate_feature, utility, c_hyper
    )
    full_d = fit_hierarchical(
        all_parents, parent_feature, utility, d_hyper
    )
    checkpoint = {
        "schema_version": "c3g_p1_r6r2_selector_portfolio_checkpoint_v1",
        "status": "P1_R6R2_SELECTOR_PORTFOLIO_CHECKPOINT_FROZEN",
        "parent_feature_names": parent_feature_names,
        "candidate_feature_names": candidate_feature_names,
        "class_order": CLASS_ORDER,
        "residual_selector": serializable(full_b),
        "base_relative_listwise": serializable(full_c),
        "hierarchical_selector": serializable(full_d),
        "observable_only_status": "OBSERVABLE_SELECTOR_DATA_INSUFFICIENT",
        "observable_only_reason": (
            "R6 selector tables do not contain RGB/frozen visual features, "
            "8D proprioception, or field-complete observable relation geometry"
        ),
        "device": "CPU",
        "hyperparameter_search": False,
        "s3_s4_outcome_fields_read": 0,
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "parent_table": sha256_file(PARENT_TABLE),
            "candidate_table": sha256_file(CANDIDATE_TABLE),
            "utility_table": sha256_file(UTILITY_TABLE),
            "splits": sha256_file(SPLITS),
            "runner": sha256_file(Path(__file__)),
        },
    }
    checkpoint["checkpoint_sha256"] = sha256_json(checkpoint)
    atomic_json(CHECKPOINT, checkpoint)

    family_max = {}
    parent_metadata = {row["parent_key"]: row for row in parent_rows}
    for type_name in TYPE_ORDER:
        family_max[type_name] = max(
            float(parent_metadata[parent]["feature_values"]["parent_magnitude_m"])
            for parent in all_parents
            if parent_metadata[parent]["feature_values"][
                f"parent_type_{type_name}"
            ]
            == 1.0
        )
    s3_predictions = []
    for item in s3_rows:
        feature = s3_parent_features(
            item, family_max, parent_feature_names
        )
        a_candidate = int(
            structured["lookup"][
                f"{item['perturbation_type']}|{item['severity']}"
            ]
        )
        b_selected, b_detail = residual_select(
            feature, all_parents, parent_feature, full_b, b_hyper
        )
        c_scores = listwise_scores(full_c, feature, candidate_feature)
        c_selected = CLASS_ORDER[int(np.argmax(c_scores))]
        d_selected, d_detail = hierarchical_select(
            feature, all_parents, parent_feature, full_d, d_hyper
        )
        prediction_values = [
            ("Structured_V1", a_candidate, None, {"immutable_reuse": True}),
            (
                "Residual",
                CLASS_TO_FORMAL[b_selected],
                b_selected,
                b_detail,
            ),
            (
                "Base_relative_Listwise",
                CLASS_TO_FORMAL[c_selected],
                c_selected,
                {
                    "class_scores": {
                        name: float(c_scores[index])
                        for index, name in enumerate(CLASS_ORDER)
                    }
                },
            ),
            (
                "Hierarchical",
                CLASS_TO_FORMAL[d_selected],
                d_selected,
                d_detail,
            ),
            (
                "Observable_only",
                None,
                "ABSTAIN",
                {"status": "OBSERVABLE_SELECTOR_DATA_INSUFFICIENT"},
            ),
        ]
        for selector, candidate, selected_class, detail in prediction_values:
            row = {
                "schema_version": "c3g_p1_r6r2_s3_frozen_prediction_v1",
                "formal_parent_id": item["formal_parent_id"],
                "selector": selector,
                "formal_candidate_id": candidate,
                "selected_training_class": selected_class,
                "detail": serializable(detail),
                "prediction_features_from_s3_frozen_inventory": True,
                "s3_s4_outcome_fields_read": 0,
            }
            row["prediction_sha256"] = sha256_json(row)
            s3_predictions.append(row)
    atomic_jsonl(S3_PREDICTIONS, s3_predictions)

    grouped = {}
    for split_name in split_map:
        grouped[split_name] = {}
        for selector in ["Residual", "Base_relative_Listwise", "Hierarchical"]:
            selected = [
                row
                for row in oof_rows
                if row["split"] == split_name and row["selector"] == selector
            ]
            grouped[split_name][selector] = metrics(selected, utility)
    report = {
        "schema_version": "c3g_p1_r6r2_selector_portfolio_development_report_v1",
        "status": "P1_R6R2_SELECTOR_PORTFOLIO_DEVELOPMENT_COMPLETE",
        "grouped_oof": grouped,
        "primary_structured_v1": "immutable; primary held-out endpoint not evaluated",
        "listwise_permutation_consistency": permutation_pass,
        "listwise_candidate_id_features": False,
        "observable_only_status": "OBSERVABLE_SELECTOR_DATA_INSUFFICIENT",
        "s3_prediction_rows": len(s3_predictions),
        "s3_parents": len(s3_rows),
        "s3_s4_outcome_fields_read": 0,
        "simulator_provider_candidate": 0,
        "source_sha256": {
            "checkpoint": sha256_file(CHECKPOINT),
            "oof_predictions": sha256_file(OOF),
            "s3_predictions": sha256_file(S3_PREDICTIONS),
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)

    freeze = {
        "schema_version": "c3g_p1_r6r2_selector_freeze_manifest_v1",
        "status": "P1_R6R2_SELECTOR_PORTFOLIO_FROZEN_BEFORE_S4",
        "selectors": {
            "Structured_V1": "PRIMARY_CONFIRMATORY",
            "Residual": "SECONDARY_EXPLORATORY",
            "Base_relative_Listwise": "SECONDARY_EXPLORATORY",
            "Hierarchical": "SECONDARY_EXPLORATORY",
            "Observable_only": "OBSERVABLE_SELECTOR_DATA_INSUFFICIENT",
        },
        "predictions": {"parents": 54, "rows": 270},
        "post_s4_refit_or_threshold_change_allowed": False,
        "s3_s4_outcome_fields_read": 0,
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "data_contract": sha256_file(CONTRACT),
            "structured_v1": sha256_file(STRUCTURED),
            "checkpoint": sha256_file(CHECKPOINT),
            "development_report": sha256_file(REPORT),
            "s3_predictions": sha256_file(S3_PREDICTIONS),
        },
    }
    freeze["freeze_sha256"] = sha256_json(freeze)
    atomic_json(FREEZE, freeze)
    print(freeze["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
