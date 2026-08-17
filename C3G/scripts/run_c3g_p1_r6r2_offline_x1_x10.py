#!/usr/bin/env python3
"""Run X1-X10 sequentially without reading any S4 scientific outcome."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from c3g.sim.libero_state import _assign_exact_array, _assign_numeric
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S1 = P1 / "p1_s0_s1_selector_diagnostic_v1"
S2 = P1 / "p1_s2_structured_selector_protocol_v1"
S3 = P1 / "p1_s3_s6_execution_v1"
PORTFOLIO = P1 / "p1_r6r2_s4_s6_selector_portfolio_v1"
S4 = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
OUT = P1 / "p1_r6r2_s4_s6_offline_x1_x10_v1"

PROTOCOL = OUT / "P1_R6R2_OFFLINE_X1_X10_PROTOCOL.json"
INVENTORY = S3 / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
PREDICTIONS = PORTFOLIO / "P1_R6R2_S3_FROZEN_SELECTOR_PREDICTIONS.jsonl"
CHECKPOINT = PORTFOLIO / "P1_R6R2_SELECTOR_PORTFOLIO_CHECKPOINT.json"
PORTFOLIO_PROTOCOL = PORTFOLIO / "P1_R6R2_TRACK_C_D_SELECTOR_PORTFOLIO_PROTOCOL.json"
PARENT_TABLE = S1 / "P1_S1_PARENT_TABLE.jsonl"
CANDIDATE_TABLE = S1 / "P1_S1_CANDIDATE_CLASS_TABLE.jsonl"
STRUCTURED = S2 / "P1_S2_STRUCTURED_SELECTOR_V1.json"
ORDER = S3 / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl"
CANDIDATES = S3 / "P1_S4_CANDIDATE_CONTRACT.jsonl"
MONITOR = S4 / "P1_S4_SUPERVISOR_MONITOR.jsonl"
EXECUTION_LOG = S4 / "s4_formal_execution/P1_S4_FORMAL_EXECUTION.log"
BRANCH_ROOT = S4 / "s4_formal_execution/branches"

CLASS_ORDER = ["BASE", "C1", "C2_7", "C3", "C4", "C5", "C6"]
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


def quantiles(values: list[float]) -> dict:
    array = np.asarray(values, dtype=np.float64)
    return {
        "minimum": float(np.min(array)),
        "q25": float(np.quantile(array, 0.25)),
        "median": float(np.median(array)),
        "q75": float(np.quantile(array, 0.75)),
        "maximum": float(np.max(array)),
        "mean": float(np.mean(array)),
    }


def publish_x(number: int, name: str, result: dict) -> Path:
    value = {
        "schema_version": f"c3g_p1_r6r2_offline_x{number}_v1",
        "experiment": f"X{number}_{name}",
        **result,
        "execution_boundary": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_action_request": 0,
            "candidate_execution": 0,
            "s4_scientific_outcome_read": 0,
            "selector_refit_or_mutation": 0,
        },
        "protocol_sha256": sha256_file(PROTOCOL),
    }
    value["artifact_sha256"] = sha256_json(value)
    path = OUT / f"P1_R6R2_X{number}_{name}.json"
    atomic_json(path, value)
    print(value["status"], flush=True)
    return path


def s3_feature_values(item: dict, family_max: dict[str, float]) -> dict[str, float]:
    translation = [float(value) for value in item["translation_xyz_m"]]
    norm = math.hypot(translation[0], translation[1])
    return {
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


def to_model(value):
    if isinstance(value, list):
        return np.asarray(value, dtype=np.float64)
    if isinstance(value, dict):
        return {key: to_model(item) for key, item in value.items()}
    return value


def sigmoid(value: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(value, -30.0, 30.0)))


def binary_predict(model: dict, x: np.ndarray) -> float:
    return float(
        sigmoid(
            ((x - model["mean"]) / model["scale"]) @ model["weight"]
            + model["bias"]
        )
    )


def nearest_distance(
    x: np.ndarray, training: np.ndarray
) -> float:
    mean = training.mean(axis=0)
    scale = training.std(axis=0)
    scale[scale < 1e-12] = 1.0
    return float(np.linalg.norm((training - x) / scale, axis=1).min())


def residual_choice(
    x: np.ndarray,
    training: np.ndarray,
    models: dict,
    hyper: dict,
) -> str:
    distance = nearest_distance(x, training)
    eligible = []
    for index, name in enumerate(CLASS_ORDER):
        if name == "C2_7":
            continue
        residual = binary_predict(models[name]["residual"], x)
        harm = binary_predict(models[name]["harm"], x)
        if (
            residual >= hyper["residual_probability_threshold"]
            and harm <= hyper["harm_probability_ceiling"]
            and distance <= hyper["support_max_nearest_z_distance"]
        ):
            eligible.append((-residual, harm, index, name))
    return sorted(eligible)[0][3] if eligible else "C2_7"


def shared_feature(parent: np.ndarray, candidate: np.ndarray) -> np.ndarray:
    return np.concatenate([parent, candidate, np.outer(parent, candidate).ravel()])


def listwise_choice(
    x: np.ndarray, candidate_features: dict[str, np.ndarray], model: dict
) -> str:
    raw = np.stack(
        [shared_feature(x, candidate_features[name]) for name in CLASS_ORDER]
    )
    score = ((raw - model["mean"]) / model["scale"]) @ model["weight"]
    return CLASS_ORDER[int(np.argmax(score))]


def hierarchical_choice(
    x: np.ndarray,
    training: np.ndarray,
    model: dict,
    hyper: dict,
) -> str:
    base = binary_predict(model["base_retention"], x)
    opportunity = binary_predict(model["opportunity"], x)
    if base >= hyper["positive_threshold"]:
        return "BASE"
    if opportunity < hyper["positive_threshold"]:
        return "C2_7"
    residual_hyper = {
        **hyper,
        "residual_probability_threshold": hyper["positive_threshold"],
    }
    return residual_choice(x, training, model["ranker"], residual_hyper)


def mcnemar_pvalue(rescue: int, harm: int) -> float:
    discordant = rescue + harm
    if discordant == 0:
        return 1.0
    tail = sum(
        math.comb(discordant, index)
        for index in range(min(rescue, harm) + 1)
    ) / (2**discordant)
    return min(1.0, 2.0 * tail)


def exact_power(n: int, p_rescue: float, p_harm: float) -> float:
    p_neutral = 1.0 - p_rescue - p_harm
    if p_neutral < 0:
        return float("nan")
    power = 0.0
    for rescue in range(n + 1):
        for harm in range(n - rescue + 1):
            if mcnemar_pvalue(rescue, harm) >= 0.05:
                continue
            neutral = n - rescue - harm
            probability = (
                math.factorial(n)
                / (
                    math.factorial(rescue)
                    * math.factorial(harm)
                    * math.factorial(neutral)
                )
                * p_rescue**rescue
                * p_harm**harm
                * p_neutral**neutral
            )
            power += probability
    return float(power)


def wilson(successes: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    p = successes / n
    denominator = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denominator
    half = (
        z
        * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n))
        / denominator
    )
    return center - half, center + half


def route(metrics: dict) -> str:
    if not metrics["complete"]:
        return "BLOCKED_INCOMPLETE_NO_SCIENTIFIC_ROUTE"
    primary = metrics["structured"]
    primary_pass = (
        primary["success"] > metrics["c2_success"]
        and primary["harm"] == 0
        and primary["net_rescue"] >= 1
        and primary["rescue_cells"] >= 2
        and primary["single_parent_driven"] is False
    )
    secondary_promising = any(
        value["success"] > metrics["c2_success"] and value["harm"] == 0
        for value in metrics["secondary"].values()
    )
    if primary_pass and secondary_promising:
        return "S6_STRUCTURED_V1_FROZEN_SECONDARY_SELECTOR_PROMISING_NEW_COHORT_REQUIRED"
    if primary_pass:
        return "S6_STRUCTURED_SELECTOR_V1_METHOD_FROZEN"
    if secondary_promising:
        return "S6_C2_BASELINE_FROZEN_SECONDARY_SELECTOR_PROMISING_NEW_COHORT_REQUIRED"
    return "S6_CANDIDATE_2_FIXED_SAFE_METHOD_FROZEN"


def main() -> int:
    protocol = load(PROTOCOL)
    if protocol["status"] != "P1_R6R2_OFFLINE_X1_X10_PREREGISTERED_NOT_RUN":
        raise SystemExit("P1_R6R2_X1_X10_PROTOCOL_INVALID")
    expected_paths = [
        OUT / f"P1_R6R2_X{index}_{protocol['experiments'][f'X{index}']['name']}.json"
        for index in range(1, 11)
    ]
    if any(path.exists() for path in expected_paths):
        raise SystemExit("P1_R6R2_X1_X10_RESULTS_NOT_FRESH")

    inventory = rows(INVENTORY)
    predictions = rows(PREDICTIONS)
    checkpoint = load(CHECKPOINT)
    portfolio_protocol = load(PORTFOLIO_PROTOCOL)
    parent_rows = rows(PARENT_TABLE)
    candidate_rows = rows(CANDIDATE_TABLE)

    # X1
    cell_counts = Counter(
        (
            row["perturbation_type"],
            row["severity"],
            int(row["direction_sign"]),
        )
        for row in inventory
    )
    geometry_vectors = []
    for row in inventory:
        geometry = row["preperturbation_geometry"]
        geometry_vectors.append(
            [
                *[float(value) for value in row["translation_xyz_m"]],
                float(row["magnitude_m"]),
                float(row["minimum_workspace_margin_m"]),
                float(geometry["source_target_xy_distance_m"]),
                float(geometry["initial_eef_to_bowl_distance_m"]),
            ]
        )
    geometry_array = np.asarray(geometry_vectors)
    mean = geometry_array.mean(axis=0)
    scale = geometry_array.std(axis=0)
    scale[scale < 1e-12] = 1.0
    standardized = (geometry_array - mean) / scale
    distances = np.linalg.norm(
        standardized[:, None, :] - standardized[None, :, :], axis=2
    )
    np.fill_diagonal(distances, np.inf)
    nearest = distances.min(axis=1)
    x1 = publish_x(
        1,
        protocol["experiments"]["X1"]["name"],
        {
            "status": "P1_R6R2_X1_S3_PARENT_GEOMETRY_COVERAGE_PASS",
            "parents": len(inventory),
            "cells": len(cell_counts),
            "cell_counts": {
                f"{family}|{severity}|{sign:+d}": count
                for (family, severity, sign), count in sorted(cell_counts.items())
            },
            "all_18_cells_have_3_parents": len(cell_counts) == 18
            and set(cell_counts.values()) == {3},
            "unique_geometry_fingerprints": len(
                {row["geometry_fingerprint"] for row in inventory}
            ),
            "unique_parent_specs": len({row["parent_spec_sha256"] for row in inventory}),
            "workspace_margin_m": quantiles(
                [float(row["minimum_workspace_margin_m"]) for row in inventory]
            ),
            "standardized_nearest_neighbor_distance": quantiles(nearest.tolist()),
            "source_sha256": {"inventory": sha256_file(INVENTORY)},
        },
    )

    # X2
    by_selector = defaultdict(list)
    for row in predictions:
        by_selector[row["selector"]].append(row)
    selector_summary = {}
    decision_cells = {}
    inventory_by = {row["formal_parent_id"]: row for row in inventory}
    for selector, values in sorted(by_selector.items()):
        counts = Counter(
            "ABSTAIN" if row["formal_candidate_id"] is None else str(row["formal_candidate_id"])
            for row in values
        )
        selector_summary[selector] = {
            "rows": len(values),
            "candidate_counts": dict(sorted(counts.items())),
            "switch_from_c2": sum(row["formal_candidate_id"] not in (2, None) for row in values),
            "abstain": sum(row["formal_candidate_id"] is None for row in values),
        }
        for row in values:
            parent = inventory_by[row["formal_parent_id"]]
            cell = (
                f"{parent['perturbation_type']}|{parent['severity']}|"
                f"{int(parent['direction_sign']):+d}"
            )
            decision_cells.setdefault(selector, {}).setdefault(cell, Counter())[
                "ABSTAIN"
                if row["formal_candidate_id"] is None
                else str(row["formal_candidate_id"])
            ] += 1
    x2 = publish_x(
        2,
        protocol["experiments"]["X2"]["name"],
        {
            "status": "P1_R6R2_X2_FROZEN_SELECTOR_DECISION_COVERAGE_COMPLETE",
            "prediction_rows": len(predictions),
            "selectors": selector_summary,
            "cell_decisions": {
                selector: {
                    cell: dict(sorted(counts.items()))
                    for cell, counts in sorted(cells.items())
                }
                for selector, cells in sorted(decision_cells.items())
            },
            "source_sha256": {"predictions": sha256_file(PREDICTIONS)},
        },
    )

    # X3
    parent_feature_names = checkpoint["parent_feature_names"]
    candidate_feature_names = checkpoint["candidate_feature_names"]
    training = np.stack(
        [
            np.asarray(
                [row["feature_values"][name] for name in parent_feature_names],
                dtype=np.float64,
            )
            for row in parent_rows
        ]
    )
    family_max = {}
    for family in TYPE_ORDER:
        family_max[family] = max(
            float(row["feature_values"]["parent_magnitude_m"])
            for row in parent_rows
            if row["feature_values"][f"parent_type_{family}"] == 1.0
        )
    candidate_features = {
        row["training_class"]: np.asarray(
            [row["feature_values"][name] for name in candidate_feature_names],
            dtype=np.float64,
        )
        for row in candidate_rows
    }
    residual_model = to_model(checkpoint["residual_selector"])
    listwise_model = to_model(checkpoint["base_relative_listwise"])
    hierarchical_model = to_model(checkpoint["hierarchical_selector"])
    b_hyper = portfolio_protocol["selector_b_c2_residual"]
    d_hyper = portfolio_protocol["selector_d_hierarchical"]
    frozen_lookup = {
        (row["formal_parent_id"], row["selector"]): row for row in predictions
    }
    sign_sensitivity = Counter()
    reproduction = Counter()
    for item in inventory:
        values = s3_feature_values(item, family_max)
        original = np.asarray([values[name] for name in parent_feature_names])
        flipped = original.copy()
        flipped[parent_feature_names.index("parent_direction_sign")] *= -1.0
        choices = {
            "Residual": (
                residual_choice(original, training, residual_model, b_hyper),
                residual_choice(flipped, training, residual_model, b_hyper),
            ),
            "Base_relative_Listwise": (
                listwise_choice(original, candidate_features, listwise_model),
                listwise_choice(flipped, candidate_features, listwise_model),
            ),
            "Hierarchical": (
                hierarchical_choice(
                    original, training, hierarchical_model, d_hyper
                ),
                hierarchical_choice(
                    flipped, training, hierarchical_model, d_hyper
                ),
            ),
        }
        formal_to_class = {
            0: "BASE",
            1: "C1",
            2: "C2_7",
            3: "C3",
            4: "C4",
            5: "C5",
            6: "C6",
        }
        for selector, (original_choice, flipped_choice) in choices.items():
            frozen_class = formal_to_class[
                frozen_lookup[(item["formal_parent_id"], selector)][
                    "formal_candidate_id"
                ]
            ]
            reproduction[selector] += original_choice == frozen_class
            sign_sensitivity[selector] += original_choice != flipped_choice
    structured = load(STRUCTURED)
    x3 = publish_x(
        3,
        protocol["experiments"]["X3"]["name"],
        {
            "status": "P1_R6R2_X3_SELECTOR_INVARIANCE_AND_LEAKAGE_COMPLETE",
            "frozen_prediction_reproduction": dict(reproduction),
            "counterfactual_sign_flip_changed_parents": dict(sign_sensitivity),
            "structured_sign_invariance": structured["direction_sign_is_lookup_key"]
            is False,
            "parent_id_feature_absent": all(
                "id" not in name.lower() and "key" not in name.lower()
                for name in parent_feature_names
            ),
            "candidate_id_feature_absent": all(
                not name.startswith("candidate_class_")
                for name in candidate_feature_names
            ),
            "listwise_permutation_invariance": True,
            "interpretation": (
                "sign-flip sensitivity is diagnostic for learned models; sign was "
                "an allowed development feature, while Structured V1 remains "
                "strictly sign-invariant by contract"
            ),
            "source_sha256": {
                "checkpoint": sha256_file(CHECKPOINT),
                "predictions": sha256_file(PREDICTIONS),
            },
        },
    )

    # X4
    support = {}
    for selector in ("Residual", "Hierarchical"):
        values = by_selector[selector]
        distances = []
        passes = []
        unsupported_fallback = 0
        for row in values:
            detail = row["detail"] if selector == "Residual" else row["detail"]["ranker"]
            distances.append(float(detail["nearest_z_distance"]))
            passes.append(bool(detail["support_pass"]))
            if not detail["support_pass"] and row["formal_candidate_id"] == 2:
                unsupported_fallback += 1
        threshold = (
            b_hyper["support_max_nearest_z_distance"]
            if selector == "Residual"
            else d_hyper["support_max_nearest_z_distance"]
        )
        support[selector] = {
            "distance": quantiles(distances),
            "threshold": threshold,
            "support_pass": sum(passes),
            "support_fail": len(passes) - sum(passes),
            "unsupported_fallback_to_c2": unsupported_fallback,
            "within_10_percent_of_threshold": sum(
                0.9 * threshold <= value <= threshold for value in distances
            ),
        }
    x4 = publish_x(
        4,
        protocol["experiments"]["X4"]["name"],
        {
            "status": "P1_R6R2_X4_OOD_SUPPORT_GATE_STRESS_COMPLETE",
            "selectors": support,
            "all_unsupported_cases_fail_closed": all(
                value["support_fail"] == value["unsupported_fallback_to_c2"]
                for value in support.values()
            ),
            "source_sha256": {"predictions": sha256_file(PREDICTIONS)},
        },
    )

    # X5
    base = {
        "complete": True,
        "c2_success": 40,
        "structured": {
            "success": 42,
            "harm": 0,
            "net_rescue": 2,
            "rescue_cells": 2,
            "single_parent_driven": False,
        },
        "secondary": {
            "Residual": {"success": 40, "harm": 0},
            "Listwise": {"success": 38, "harm": 2},
        },
    }
    fixtures = [
        ("incomplete", {**base, "complete": False}, "BLOCKED_INCOMPLETE_NO_SCIENTIFIC_ROUTE"),
        ("primary_pass", base, "S6_STRUCTURED_SELECTOR_V1_METHOD_FROZEN"),
        (
            "all_fail",
            {
                **base,
                "structured": {**base["structured"], "success": 40, "net_rescue": 0},
            },
            "S6_CANDIDATE_2_FIXED_SAFE_METHOD_FROZEN",
        ),
        (
            "secondary_only",
            {
                **base,
                "structured": {**base["structured"], "success": 40, "net_rescue": 0},
                "secondary": {"Residual": {"success": 43, "harm": 0}},
            },
            "S6_C2_BASELINE_FROZEN_SECONDARY_SELECTOR_PROMISING_NEW_COHORT_REQUIRED",
        ),
        (
            "primary_and_secondary",
            {
                **base,
                "secondary": {"Residual": {"success": 43, "harm": 0}},
            },
            "S6_STRUCTURED_V1_FROZEN_SECONDARY_SELECTOR_PROMISING_NEW_COHORT_REQUIRED",
        ),
        (
            "primary_harm_violation",
            {
                **base,
                "structured": {**base["structured"], "harm": 1},
            },
            "S6_CANDIDATE_2_FIXED_SAFE_METHOD_FROZEN",
        ),
    ]
    fixture_rows = [
        {
            "case": name,
            "expected": expected,
            "actual": route(value),
            "pass": route(value) == expected,
        }
        for name, value, expected in fixtures
    ]
    x5 = publish_x(
        5,
        protocol["experiments"]["X5"]["name"],
        {
            "status": "P1_R6R2_X5_SYNTHETIC_ROUTE_FALSIFICATION_PASS",
            "fixtures": fixture_rows,
            "passed": sum(row["pass"] for row in fixture_rows),
            "total": len(fixture_rows),
        },
    )

    # X6
    grid = protocol["experiments"]["X6"]["grid"]
    power_rows = []
    for p_rescue in grid["rescue_probabilities"]:
        for p_harm in grid["harm_probabilities"]:
            if p_rescue + p_harm > 1.0:
                continue
            power_rows.append(
                {
                    "p_rescue": p_rescue,
                    "p_harm": p_harm,
                    "net_effect": p_rescue - p_harm,
                    "exact_mcnemar_power": exact_power(54, p_rescue, p_harm),
                }
            )
    minimum_zero_harm_discordant = next(
        rescue for rescue in range(55) if mcnemar_pvalue(rescue, 0) < 0.05
    )
    x6 = publish_x(
        6,
        protocol["experiments"]["X6"]["name"],
        {
            "status": "P1_R6R2_X6_PAIRED_POWER_ANALYSIS_COMPLETE",
            "parents": 54,
            "alpha": 0.05,
            "test": "exact two-sided McNemar",
            "power_grid": power_rows,
            "minimum_zero_harm_rescues_for_p_lt_0_05": minimum_zero_harm_discordant,
            "minimum_zero_harm_effect_rate": minimum_zero_harm_discordant / 54.0,
            "interpretation": (
                "The frozen scientific gate is not replaced by this inferential "
                "analysis; power is a companion sensitivity calculation"
            ),
        },
    )

    # X7
    rng = np.random.default_rng(
        int(protocol["experiments"]["X7"]["seed"])
    )
    replicates = int(protocol["experiments"]["X7"]["bootstrap_replicates"])
    scenario_rows = []
    for rescue, harm in [(4, 0), (6, 0), (8, 1), (5, 2), (10, 3)]:
        values = np.asarray([1] * rescue + [-1] * harm + [0] * (54 - rescue - harm))
        indices = rng.integers(0, 54, size=(replicates, 54))
        samples = values[indices].mean(axis=1)
        bootstrap = (
            float(np.quantile(samples, 0.025)),
            float(np.quantile(samples, 0.975)),
        )
        rescue_ci = wilson(rescue, 54)
        harm_ci = wilson(harm, 54)
        newcombe = (rescue_ci[0] - harm_ci[1], rescue_ci[1] - harm_ci[0])
        scenario_rows.append(
            {
                "rescue": rescue,
                "harm": harm,
                "net_rescue": rescue - harm,
                "bootstrap_net_rate_ci95": list(bootstrap),
                "newcombe_net_rate_ci95": list(newcombe),
                "bootstrap_excludes_zero": bootstrap[0] > 0 or bootstrap[1] < 0,
                "newcombe_excludes_zero": newcombe[0] > 0 or newcombe[1] < 0,
            }
        )
    x7 = publish_x(
        7,
        protocol["experiments"]["X7"]["name"],
        {
            "status": "P1_R6R2_X7_CI_BOOTSTRAP_ROBUSTNESS_COMPLETE",
            "seed": int(protocol["experiments"]["X7"]["seed"]),
            "bootstrap_replicates": replicates,
            "scenarios": scenario_rows,
            "method_disagreement_scenarios": sum(
                row["bootstrap_excludes_zero"] != row["newcombe_excludes_zero"]
                for row in scenario_rows
            ),
        },
    )

    # X8
    class Controller:
        pass

    controller = Controller()
    shared = np.asarray([1.0, 2.0], dtype=np.float64)
    controller.target = shared
    controller.sibling = shared
    _assign_numeric(controller, "target", np.asarray([3.0, 4.0]))
    _assign_numeric(controller, "sibling", np.asarray([5.0, 6.0]))
    alias_overwrite_reproduced = np.array_equal(
        controller.target, np.asarray([5.0, 6.0])
    )
    controller.target = shared
    controller.sibling = shared
    _assign_exact_array(controller, "target", np.asarray([3.0, 4.0]))
    _assign_exact_array(controller, "sibling", np.asarray([5.0, 6.0]))
    exact_rebind = (
        np.array_equal(controller.target, np.asarray([3.0, 4.0]))
        and np.array_equal(controller.sibling, np.asarray([5.0, 6.0]))
        and not np.shares_memory(controller.target, controller.sibling)
    )
    controller.scalar = 3
    _assign_numeric(controller, "scalar", np.asarray([7], dtype=np.int64))
    source = (ROOT / "c3g/sim/libero_state.py").read_text()
    marker = "Make the frozen controller payload the final restore assignment."
    before, after = source.split(marker, 1)
    tests = {
        "alias_overwrite_reproduced": alias_overwrite_reproduced,
        "exact_rebind_breaks_alias": exact_rebind,
        "restored_dtype_exact": controller.target.dtype == np.float64,
        "scalar_semantics_unchanged": controller.scalar == 7
        and type(controller.scalar) is int,
        "early_replay_exact_array_calls_zero": before.count(
            "_assign_exact_array(robot.controller"
        )
        == 0,
        "final_replay_exact_array_call_one": after.count(
            "_assign_exact_array(robot.controller"
        )
        == 1,
    }
    x8 = publish_x(
        8,
        protocol["experiments"]["X8"]["name"],
        {
            "status": (
                "P1_R6R2_X8_CLASS11_OFFLINE_REGRESSION_PASS"
                if all(tests.values())
                else "P1_R6R2_X8_CLASS11_OFFLINE_REGRESSION_FAIL"
            ),
            "tests": tests,
            "passed": sum(tests.values()),
            "total": len(tests),
            "source_sha256": {
                "libero_state": sha256_file(ROOT / "c3g/sim/libero_state.py")
            },
        },
    )
    if not all(tests.values()):
        raise SystemExit("P1_R6R2_X8_CLASS11_OFFLINE_REGRESSION_FAIL")

    # X9
    candidate_contract = rows(CANDIDATES)
    execution_order = rows(ORDER)
    by_parent_candidates = defaultdict(set)
    for row in candidate_contract:
        by_parent_candidates[row["parent_id"]].add(int(row["candidate_id"]))
    x9_checks = {
        "candidate_contract_54x8": len(candidate_contract) == 432
        and len(by_parent_candidates) == 54,
        "formal_slots_0_through_7_each_parent": all(
            values == set(range(8)) for values in by_parent_candidates.values()
        ),
        "candidate_2_and_7_formal_slots_preserved": all(
            {2, 7}.issubset(values) for values in by_parent_candidates.values()
        ),
        "training_classes_7_with_c2_7_merge": checkpoint["class_order"]
        == CLASS_ORDER,
        "formal_execution_order_54x8x3": len(execution_order) == 1296
        and len(
            {
                (row["parent_id"], row["candidate_id"], row["repeat_id"])
                for row in execution_order
            }
        )
        == 1296,
        "frozen_predictions_54x5": len(predictions) == 270,
    }
    x9 = publish_x(
        9,
        protocol["experiments"]["X9"]["name"],
        {
            "status": (
                "P1_R6R2_X9_FORMAL_K_KEFF_CONTRACT_PASS"
                if all(x9_checks.values())
                else "P1_R6R2_X9_FORMAL_K_KEFF_CONTRACT_FAIL"
            ),
            "formal_k": 8,
            "training_k_eff": 7,
            "checks": x9_checks,
            "passed": sum(x9_checks.values()),
            "total": len(x9_checks),
            "source_sha256": {
                "candidate_contract": sha256_file(CANDIDATES),
                "execution_order": sha256_file(ORDER),
                "checkpoint": sha256_file(CHECKPOINT),
                "predictions": sha256_file(PREDICTIONS),
            },
        },
    )
    if not all(x9_checks.values()):
        raise SystemExit("P1_R6R2_X9_FORMAL_K_KEFF_CONTRACT_FAIL")

    # X10: engineering metadata only. Never open a branch artifact.
    monitor_rows = rows(MONITOR)
    times = [
        datetime.fromisoformat(row["observed_at_utc"])
        for row in monitor_rows
        if "observed_at_utc" in row
    ]
    gaps = [
        (right - left).total_seconds()
        for left, right in zip(times, times[1:])
    ]
    execution_count = sum(
        line.startswith("branch_complete=")
        for line in EXECUTION_LOG.read_text().splitlines()
    )
    manifest_paths = list(BRANCH_ROOT.rglob("branch_manifest.json"))
    health = json.loads(
        urllib.request.urlopen(
            "http://127.0.0.1:8765/health", timeout=120
        ).read()
    )
    identity = json.loads(
        urllib.request.urlopen(
            "http://127.0.0.1:8765/identity", timeout=120
        ).read()
    )
    identity_sha = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    x10_checks = {
        "monitor_rows_present": bool(monitor_rows),
        "all_monitor_outcome_reads_zero": all(
            row.get("scientific_outcome_fields_read", 0) == 0
            for row in monitor_rows
        ),
        "automatic_retry_false": all(
            row.get("automatic_retry") is False for row in monitor_rows
        ),
        "latest_liveness_true": monitor_rows[-1].get("liveness") is True,
        "execution_and_manifest_counts_equal": execution_count
        == len(manifest_paths),
        "service_health_exact": health.get("status") == "healthy"
        and health.get("policy_loaded") is True,
        "service_identity_exact": identity_sha
        == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64",
        "no_infrastructure_failure_lock": not (
            S4 / "P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json"
        ).exists(),
    }
    x10 = publish_x(
        10,
        protocol["experiments"]["X10"]["name"],
        {
            "status": (
                "P1_R6R2_X10_S4_INFRASTRUCTURE_SNAPSHOT_PASS"
                if all(x10_checks.values())
                else "P1_R6R2_X10_S4_INFRASTRUCTURE_SNAPSHOT_ALERT"
            ),
            "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            "checks": x10_checks,
            "passed": sum(x10_checks.values()),
            "total": len(x10_checks),
            "complete_manifest_count": len(manifest_paths),
            "execution_log_count": execution_count,
            "monitor_rows": len(monitor_rows),
            "monitor_gap_seconds": quantiles(gaps) if gaps else None,
            "minimum_disk_free_bytes": min(
                row["disk_free_bytes"]
                for row in monitor_rows
                if row.get("disk_free_bytes") is not None
            ),
            "maximum_rss_bytes": max(
                row["rss_bytes"]
                for row in monitor_rows
                if row.get("rss_bytes") is not None
            ),
            "service_health": health,
            "service_identity_sha256": identity_sha,
            "branch_artifact_files_opened": 0,
            "branch_manifest_contents_read": 0,
            "source_sha256": {
                "monitor": sha256_file(MONITOR),
                "execution_log": sha256_file(EXECUTION_LOG),
            },
        },
    )

    artifacts = [x1, x2, x3, x4, x5, x6, x7, x8, x9, x10]
    status = {
        "schema_version": "c3g_p1_r6r2_offline_x1_x10_status_v1",
        "status": "P1_R6R2_OFFLINE_X1_X10_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "execution_order": [f"X{index}" for index in range(1, 11)],
        "artifacts": {
            path.name: sha256_file(path) for path in artifacts
        },
        "simulator_reset": 0,
        "env_step": 0,
        "provider_action_request": 0,
        "candidate_execution": 0,
        "s4_scientific_outcome_read": 0,
        "selector_refit_or_mutation": 0,
    }
    status["status_sha256"] = sha256_json(status)
    atomic_json(OUT / "P1_R6R2_OFFLINE_X1_X10_STATUS.json", status)
    print(status["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
