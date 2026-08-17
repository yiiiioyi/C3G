#!/usr/bin/env python3
"""Independent recomputation of the C1 policy-contract selector diagnostic."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_q2_d0_d1_baseline_separability_v1/Q2_D1_C1_C6_PARENT_DATASET.jsonl"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def threshold(scores: np.ndarray, y1: np.ndarray, y6: np.ndarray) -> float:
    unique = np.unique(scores)
    candidates = np.unique(np.concatenate(([-np.inf], unique, (unique[:-1] + unique[1:]) / 2.0, [np.inf])))
    switch = scores[None, :] > candidates[:, None]
    harms = np.sum(switch & (y1 & ~y6)[None, :], axis=1)
    successes = np.sum(np.where(switch, y6[None, :], y1[None, :]), axis=1)
    feasible = harms == 0
    best = np.max(successes[feasible])
    return float(np.max(candidates[feasible & (successes == best)]))


def predict(scores: np.ndarray, y1: np.ndarray, y6: np.ndarray, groups: list[object]) -> np.ndarray:
    result = np.ones(len(scores), dtype=np.int64)
    for group in sorted(set(groups), key=str):
        test = np.asarray([item == group for item in groups], dtype=np.bool_)
        cutoff = threshold(scores[~test], y1[~test], y6[~test])
        result[test & (scores > cutoff)] = 6
    return result


def summary(prediction: np.ndarray, y1: np.ndarray, y6: np.ndarray, meta: list[dict]) -> dict:
    switch = prediction == 6
    rescue = switch & ~y1 & y6
    harm = switch & y1 & ~y6
    success = np.where(switch, y6, y1)
    cells = sorted({f"{meta[i]['perturbation_type']}|{meta[i]['severity']}|{meta[i]['direction_sign']}" for i in np.flatnonzero(rescue)})
    return {"success": int(success.sum()), "harm": int(harm.sum()), "rescue": int(rescue.sum()), "switch_count": int(switch.sum()), "rescue_cells": cells}


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe-root", type=Path, required=True)
    args = parser.parse_args()
    probe = args.probe_root.resolve()
    output = probe / "C1_POLICY_CONTRACT_DIAGNOSTIC_INDEPENDENT_VALIDATION.json"
    if output.exists():
        raise SystemExit("C1_DIAGNOSTIC_VALIDATION_NOT_FRESH")
    report = json.loads((probe / "C1_POLICY_CONTRACT_SELECTOR_DIAGNOSTIC.json").read_text())
    features = {row["parent_id"]: row for row in rows(probe / "C1_POLICY_CONTRACT_FEATURES.jsonl")}
    labels = {row["parent_key"]: row for row in rows(LABELS)}
    order = sorted(features)
    meta = [features[key] for key in order]
    score = np.asarray([features[key]["robust_margin"] for key in order])
    y1 = np.asarray([bool(labels[key]["success_c1"]) for key in order])
    y6 = np.asarray([bool(labels[key]["success_c6"]) for key in order])
    primary = summary(predict(score, y1, y6, order), y1, y6, meta)
    family = summary(predict(score, y1, y6, [row["perturbation_type"] for row in meta]), y1, y6, meta)
    sign = summary(predict(score, y1, y6, [row["direction_sign"] for row in meta]), y1, y6, meta)
    rng = np.random.default_rng(20260807)
    null = []
    for _ in range(10000):
        permuted = predict(rng.permutation(score), y1, y6, order)
        null.append(int(np.where(permuted == 6, y6, y1).sum()))
    p_value = (1 + sum(value >= primary["success"] for value in null)) / 10001
    expected_gates = {
        "strictly_above_c1_51": primary["success"] > 51,
        "zero_harm": primary["harm"] == 0,
        "rescue_at_least_two_of_three_c1_misses": primary["rescue"] >= 2,
        "rescue_at_least_two_cells": len(primary["rescue_cells"]) >= 2,
        "leave_family_out_not_below_c1": family["success"] >= 51,
        "leave_sign_out_not_below_c1": sign["success"] >= 51,
        "permutation_p_below_0_05": p_value < 0.05,
        "nontrivial_switch_coverage": 0 < primary["switch_count"] < 54,
    }
    checks = {
        "coordinates_exact": set(features) == set(labels) and len(features) == 54,
        "baseline_oracle_exact": report["baseline_c1_success"] == int(y1.sum()) == 51 and report["oracle_c1_c6_success"] == int(np.logical_or(y1, y6).sum()) == 54,
        "primary_exact": all(report["primary_lopo"][key] == value for key, value in primary.items()),
        "family_exact": all(report["leave_family_out"][key] == value for key, value in family.items()),
        "sign_exact": all(report["leave_sign_out"][key] == value for key, value in sign.items()),
        "permutation_exact": report["permutation"]["p_value"] == p_value,
        "gates_exact": report["gates"] == expected_gates,
        "negative_route_exact": report["status"] == "POLICY_INTERNAL_SIGNAL_NOT_SUFFICIENT_FOR_C1_C6_SELECTION" and report["risk_contract_authorized"] is False,
        "no_new_execution": all(report[key] == 0 for key in ("simulator_reset", "env_step", "provider_request", "candidate_execution")),
        "analyzer_not_imported": True,
    }
    passed = sum(checks.values())
    value = {"status": "C1_POLICY_CONTRACT_DIAGNOSTIC_INDEPENDENT_VALIDATION_PASS" if passed == len(checks) else "C1_POLICY_CONTRACT_DIAGNOSTIC_INDEPENDENT_VALIDATION_FAIL", "checks": checks, "passed": passed, "total": len(checks), "independent_primary": primary, "independent_permutation_p": p_value, "imports_analyzer": False}
    atomic(output, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
