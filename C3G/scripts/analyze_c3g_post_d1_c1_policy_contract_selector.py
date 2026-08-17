#!/usr/bin/env python3
"""Analyze C1 Policy-Contract Consensus features only after probe completion."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/selector_route_readiness_v1"
PROTOCOL = CONTROL / "C1_POLICY_CONTRACT_CONSENSUS_PROTOCOL.json"
LABELS = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_q2_d0_d1_baseline_separability_v1/Q2_D1_C1_C6_PARENT_DATASET.jsonl"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def thresholds(scores: np.ndarray) -> list[float]:
    unique = sorted(set(float(value) for value in scores))
    values = [float("-inf")]
    values.extend((left + right) / 2.0 for left, right in zip(unique[:-1], unique[1:]))
    values.extend(unique)
    values.append(float("inf"))
    return sorted(set(values))


def choose_threshold(scores: np.ndarray, y1: np.ndarray, y6: np.ndarray) -> float:
    values = np.asarray(thresholds(scores), dtype=np.float64)
    switch = scores[None, :] > values[:, None]
    harm = np.sum(switch & (y1 & ~y6)[None, :], axis=1)
    success = np.sum(np.where(switch, y6[None, :], y1[None, :]), axis=1)
    feasible = harm == 0
    if not np.any(feasible):
        return float("inf")
    best_success = int(np.max(success[feasible]))
    return float(np.max(values[feasible & (success == best_success)]))


def grouped_predictions(scores: np.ndarray, y1: np.ndarray, y6: np.ndarray, groups: list[object]) -> tuple[np.ndarray, dict[str, float]]:
    prediction = np.ones(len(scores), dtype=np.int64)
    learned = {}
    for group in sorted(set(groups), key=str):
        test = np.asarray([value == group for value in groups], dtype=np.bool_)
        train = ~test
        threshold = choose_threshold(scores[train], y1[train], y6[train])
        prediction[test & (scores > threshold)] = 6
        learned[str(group)] = threshold
    return prediction, learned


def metrics(prediction: np.ndarray, y1: np.ndarray, y6: np.ndarray, metadata: list[dict]) -> dict:
    switch = prediction == 6
    success = np.where(switch, y6, y1)
    rescue = switch & ~y1 & y6
    harm = switch & y1 & ~y6
    cells = sorted({f"{metadata[i]['perturbation_type']}|{metadata[i]['severity']}|{metadata[i]['direction_sign']}" for i in np.flatnonzero(rescue)})
    return {
        "success": int(success.sum()),
        "total": len(success),
        "rescue": int(rescue.sum()),
        "harm": int(harm.sum()),
        "net_rescue": int(rescue.sum() - harm.sum()),
        "switch_count": int(switch.sum()),
        "rescue_parent_ids": [metadata[i]["parent_id"] for i in np.flatnonzero(rescue)],
        "harm_parent_ids": [metadata[i]["parent_id"] for i in np.flatnonzero(harm)],
        "rescue_cells": cells,
    }


def serial_thresholds(values: dict[str, float]) -> dict[str, float | str]:
    return {
        key: ("INF" if np.isposinf(value) else "NEG_INF" if np.isneginf(value) else float(value))
        for key, value in values.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe-root", type=Path, required=True)
    args = parser.parse_args()
    probe = args.probe_root.resolve()
    completion_path = probe / "C1_PROVIDER_PROBE_COMPLETION.json"
    if not completion_path.is_file():
        raise SystemExit("C1_PROBES_NOT_COMPLETE_OUTCOME_ACCESS_REFUSED")
    completion = json.loads(completion_path.read_text())
    if completion.get("status") != "C1_PROVIDER_PROBES_54_OF_54_COMPLETE_FEATURES_OUTCOME_BLIND":
        raise SystemExit("C1_PROBE_COMPLETION_STATUS_INVALID")
    output = probe / "C1_POLICY_CONTRACT_SELECTOR_DIAGNOSTIC.json"
    if output.exists():
        raise SystemExit("C1_SELECTOR_DIAGNOSTIC_OUTPUT_NOT_FRESH")
    feature_path = probe / "C1_POLICY_CONTRACT_FEATURES.jsonl"
    if sha256_file(feature_path) != completion["feature_rows_sha256"]:
        raise SystemExit("C1_FEATURE_HASH_MISMATCH")
    protocol = json.loads(PROTOCOL.read_text())
    features = {row["parent_id"]: row for row in rows(feature_path)}
    labels = {row["parent_key"]: row for row in rows(LABELS)}
    if set(features) != set(labels) or len(features) != 54:
        raise SystemExit("C1_FEATURE_LABEL_COORDINATE_MISMATCH")
    ordered = sorted(features)
    metadata = [features[parent_id] for parent_id in ordered]
    score = np.asarray([features[parent_id]["robust_margin"] for parent_id in ordered], dtype=np.float64)
    y1 = np.asarray([bool(labels[parent_id]["success_c1"]) for parent_id in ordered], dtype=np.bool_)
    y6 = np.asarray([bool(labels[parent_id]["success_c6"]) for parent_id in ordered], dtype=np.bool_)

    prediction, thresholds_lopo = grouped_predictions(score, y1, y6, ordered)
    primary = metrics(prediction, y1, y6, metadata)
    family_prediction, thresholds_family = grouped_predictions(score, y1, y6, [row["perturbation_type"] for row in metadata])
    sign_prediction, thresholds_sign = grouped_predictions(score, y1, y6, [row["direction_sign"] for row in metadata])
    family = metrics(family_prediction, y1, y6, metadata)
    sign = metrics(sign_prediction, y1, y6, metadata)

    rng = np.random.default_rng(int(protocol["evaluation"]["permutation_seed"]))
    permuted_success = []
    for _ in range(int(protocol["evaluation"]["permutation_replicates"])):
        shuffled = rng.permutation(score)
        permuted, _ = grouped_predictions(shuffled, y1, y6, ordered)
        permuted_success.append(metrics(permuted, y1, y6, metadata)["success"])
    permutation_p = (1 + sum(value >= primary["success"] for value in permuted_success)) / (1 + len(permuted_success))
    gates = {
        "strictly_above_c1_51": primary["success"] > 51,
        "zero_harm": primary["harm"] == 0,
        "rescue_at_least_two_of_three_c1_misses": primary["rescue"] >= 2,
        "rescue_at_least_two_cells": len(primary["rescue_cells"]) >= 2,
        "leave_family_out_not_below_c1": family["success"] >= 51,
        "leave_sign_out_not_below_c1": sign["success"] >= 51,
        "permutation_p_below_0_05": permutation_p < 0.05,
        "nontrivial_switch_coverage": 0 < primary["switch_count"] < 54,
    }
    passed = all(gates.values())
    value = {
        "schema_version": "c3g_post_d1_c1_policy_contract_selector_diagnostic_v1",
        "status": "C1_POLICY_CONTRACT_SELECTOR_DIAGNOSTIC_PASS_NEW_COHORT_ONLY" if passed else "POLICY_INTERNAL_SIGNAL_NOT_SUFFICIENT_FOR_C1_C6_SELECTION",
        "development_only": True,
        "parents": 54,
        "baseline_c1_success": int(y1.sum()),
        "oracle_c1_c6_success": int(np.logical_or(y1, y6).sum()),
        "primary_lopo": primary,
        "leave_family_out": family,
        "leave_sign_out": sign,
        "learned_thresholds": {
            "lopo": serial_thresholds(thresholds_lopo),
            "family": serial_thresholds(thresholds_family),
            "sign": serial_thresholds(thresholds_sign),
        },
        "permutation": {
            "replicates": len(permuted_success),
            "seed": protocol["evaluation"]["permutation_seed"],
            "p_value": permutation_p,
            "success_quantiles": [float(value) for value in np.quantile(permuted_success, [0.025, 0.5, 0.975])],
        },
        "gates": gates,
        "risk_contract_authorized": passed,
        "independent_cohort_executed": False,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "source_sha256": {"features": sha256_file(feature_path), "labels": sha256_file(LABELS), "protocol": sha256_file(PROTOCOL)},
    }
    value["diagnostic_sha256"] = sha256_json(value)
    atomic(output, value)
    print(json.dumps({"status": value["status"], "primary": primary, "permutation_p": permutation_p}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
