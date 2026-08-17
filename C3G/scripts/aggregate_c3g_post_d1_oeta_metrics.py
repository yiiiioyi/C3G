#!/usr/bin/env python3
"""Frozen OETA twin-ceiling aggregation after independent completion."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
STATS = CONTROL / "OETA_STATISTICAL_CLARIFICATION_V2.json"


def load(path: Path):
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic(path: Path, value: object) -> None:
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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--pair-root", type=Path, required=True)
    args = parser.parse_args()
    run_root, pair_root = args.run_root.resolve(), args.pair_root.resolve()
    validation = load(run_root / "OETA_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json")
    if validation.get("status") != "OETA_FORMAL_1008_INDEPENDENT_COMPLETION_VALIDATION_PASS":
        raise SystemExit("OETA_COMPLETION_VALIDATION_NOT_PASS")
    outputs = [run_root / name for name in ("OETA_PAIR_CEILING_ROWS.jsonl", "OETA_FROZEN_METRICS.json", "OETA_SCIENTIFIC_ROUTE.json")]
    if any(path.exists() for path in outputs):
        raise SystemExit("OETA_METRICS_OUTPUT_NOT_FRESH")
    stats = load(STATS)["resolved_contract"]
    inventory = rows(pair_root / "OETA_FROZEN_TWIN_INVENTORY.jsonl")
    cell = {}
    for path in sorted((run_root / "formal_1008/branches").rglob("branch_summary.json")):
        row = load(path)
        pair_id, side_id = row["parent_id"].split("--", 1)
        key = (pair_id, side_id, int(row["arm_id"]))
        cell.setdefault(key, []).append(bool(row["terminal_success"]))
    pair_rows = []
    for pair in inventory:
        side_a, side_b = pair["sides"][0]["side_id"], pair["sides"][1]["side_id"]
        outcomes_a = [int(cell[(pair["pair_id"], side_a, arm)][0]) for arm in range(8)]
        outcomes_b = [int(cell[(pair["pair_id"], side_b, arm)][0]) for arm in range(8)]
        v_obs_by_arm = [(first + second) / 2.0 for first, second in zip(outcomes_a, outcomes_b)]
        v_obs = max(v_obs_by_arm)
        v_full = (max(outcomes_a) + max(outcomes_b)) / 2.0
        gap = v_full - v_obs
        item = {
            "pair_id": pair["pair_id"],
            "pair_kind": pair["pair_kind"],
            "task_id": pair["task_id"],
            "side_a_id": side_a,
            "side_b_id": side_b,
            "outcomes_side_a_k8": outcomes_a,
            "outcomes_side_b_k8": outcomes_b,
            "shared_arm_values": v_obs_by_arm,
            "shared_best_arms": [arm for arm, value in enumerate(v_obs_by_arm) if value == v_obs],
            "side_a_best_arms": [arm for arm, value in enumerate(outcomes_a) if value == max(outcomes_a)],
            "side_b_best_arms": [arm for arm, value in enumerate(outcomes_b) if value == max(outcomes_b)],
            "V_obs": v_obs,
            "V_full": v_full,
            "A": gap,
        }
        item["row_sha256"] = sha256_json(item)
        pair_rows.append(item)
    experimental = [row for row in pair_rows if row["pair_kind"] == "hidden_friction_experimental"]
    controls = [row for row in pair_rows if row["pair_kind"] == "identical_physics_control"]
    values = np.asarray([row["A"] for row in experimental], dtype=np.float64)
    rng = np.random.default_rng(int(stats["seed"]))
    bootstrap = np.empty(int(stats["resamples"]), dtype=np.float64)
    for index in range(len(bootstrap)):
        bootstrap[index] = float(rng.choice(values, size=len(values), replace=True).mean())
    interval = [float(value) for value in np.quantile(bootstrap, stats["quantiles"])]
    positive = [row for row in experimental if row["A"] > 0]
    positive_tasks = sorted({row["task_id"] for row in positive})
    control_exact = all(row["A"] == 0 and row["outcomes_side_a_k8"] == row["outcomes_side_b_k8"] for row in controls)
    gate = {
        "bootstrap_lower_above_zero": interval[0] > 0,
        "positive_gap_pairs_at_least_four": len(positive) >= 4,
        "positive_gap_tasks_at_least_two": len(positive_tasks) >= 2,
        "controls_three_exact_zero": len(controls) == 3 and control_exact,
        "completion_validation_pass": True,
    }
    supported = all(gate.values())
    metrics = {
        "status": "OETA_FROZEN_METRICS_PUBLISHED",
        "formal_branches": 1008,
        "formal_k": 8,
        "experimental_pairs": len(experimental),
        "control_pairs": len(controls),
        "mean_aliasing_gap": float(values.mean()),
        "bootstrap_95_interval": interval,
        "bootstrap_replicates": len(bootstrap),
        "bootstrap_seed": stats["seed"],
        "positive_gap_pairs": len(positive),
        "positive_gap_pair_ids": [row["pair_id"] for row in positive],
        "positive_gap_tasks": positive_tasks,
        "control_exact": control_exact,
        "gate": gate,
        "identifiability_gap_supported": supported,
        "source_sha256": {"completion_validation": sha256_file(run_root / "OETA_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json"), "pair_inventory": sha256_file(pair_root / "OETA_FROZEN_TWIN_INVENTORY.jsonl"), "statistical_contract_v2": sha256_file(STATS)},
    }
    metrics["metrics_sha256"] = sha256_json(metrics)
    pair_path, metrics_path, route_path = outputs
    atomic_jsonl(pair_path, pair_rows)
    atomic(metrics_path, metrics)
    route = {
        "status": "OETA_OBSERVATION_INTERFACE_IDENTIFIABILITY_GAP_SUPPORTED" if supported else "OETA_HIDDEN_FRICTION_GAP_NOT_SUPPORTED",
        "identifiability_gap_supported": supported,
        "pair_rows_sha256": sha256_file(pair_path),
        "metrics_sha256": sha256_file(metrics_path),
        "claim_scope": "registered observation bytes, hidden target-object sliding friction 0.5x/1.5x, frozen EQCRG K8, three registered simulator tasks",
        "general_pomdp_impossibility_claim": False,
        "selector_training": False,
        "generator_mutation": False,
        "calibration": False,
        "locked": False,
        "automatic_next_stage": False,
    }
    route["route_sha256"] = sha256_json(route)
    atomic(route_path, route)
    print(json.dumps({"route": route["status"], "mean_A": metrics["mean_aliasing_gap"], "interval": interval, "positive_pairs": len(positive)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
