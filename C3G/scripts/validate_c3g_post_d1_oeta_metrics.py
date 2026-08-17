#!/usr/bin/env python3
"""Independently recompute OETA pair ceilings, statistics, and route."""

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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--pair-root", type=Path, required=True)
    args = parser.parse_args()
    run_root, pair_root = args.run_root.resolve(), args.pair_root.resolve()
    output = run_root / "OETA_METRICS_ROUTE_INDEPENDENT_VALIDATION.json"
    if output.exists():
        raise SystemExit("OETA_METRICS_VALIDATION_NOT_FRESH")

    completion_path = run_root / "OETA_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json"
    pair_rows_path = run_root / "OETA_PAIR_CEILING_ROWS.jsonl"
    metrics_path = run_root / "OETA_FROZEN_METRICS.json"
    route_path = run_root / "OETA_SCIENTIFIC_ROUTE.json"
    completion = load(completion_path)
    published_rows = rows(pair_rows_path)
    published_metrics = load(metrics_path)
    published_route = load(route_path)
    inventory = rows(pair_root / "OETA_FROZEN_TWIN_INVENTORY.jsonl")
    stats = load(STATS)["resolved_contract"]

    cells: dict[tuple[str, str, int], list[bool]] = {}
    for path in sorted((run_root / "formal_1008/branches").rglob("branch_summary.json")):
        branch = load(path)
        pair_id, side_id = branch["parent_id"].split("--", 1)
        cells.setdefault((pair_id, side_id, int(branch["arm_id"])), []).append(bool(branch["terminal_success"]))

    recomputed = []
    repeat_exact = True
    for pair in inventory:
        side_a, side_b = pair["sides"][0]["side_id"], pair["sides"][1]["side_id"]
        outcomes = []
        for side_id in (side_a, side_b):
            side_values = []
            for arm in range(8):
                repeats = cells.get((pair["pair_id"], side_id, arm), [])
                repeat_exact = repeat_exact and len(repeats) == 3 and len(set(repeats)) == 1
                side_values.append(int(repeats[0]) if repeats else 0)
            outcomes.append(side_values)
        side_a_values, side_b_values = outcomes
        shared = [(a + b) / 2.0 for a, b in zip(side_a_values, side_b_values)]
        v_obs = max(shared)
        v_full = (max(side_a_values) + max(side_b_values)) / 2.0
        row = {
            "pair_id": pair["pair_id"],
            "pair_kind": pair["pair_kind"],
            "task_id": pair["task_id"],
            "side_a_id": side_a,
            "side_b_id": side_b,
            "outcomes_side_a_k8": side_a_values,
            "outcomes_side_b_k8": side_b_values,
            "shared_arm_values": shared,
            "shared_best_arms": [arm for arm, value in enumerate(shared) if value == v_obs],
            "side_a_best_arms": [arm for arm, value in enumerate(side_a_values) if value == max(side_a_values)],
            "side_b_best_arms": [arm for arm, value in enumerate(side_b_values) if value == max(side_b_values)],
            "V_obs": v_obs,
            "V_full": v_full,
            "A": v_full - v_obs,
        }
        row["row_sha256"] = sha256_json(row)
        recomputed.append(row)

    experimental = [row for row in recomputed if row["pair_kind"] == "hidden_friction_experimental"]
    controls = [row for row in recomputed if row["pair_kind"] == "identical_physics_control"]
    values = np.asarray([row["A"] for row in experimental], dtype=np.float64)
    rng = np.random.default_rng(int(stats["seed"]))
    bootstrap = np.asarray(
        [rng.choice(values, size=len(values), replace=True).mean() for _ in range(int(stats["resamples"]))],
        dtype=np.float64,
    )
    interval = [float(value) for value in np.quantile(bootstrap, stats["quantiles"])]
    positive = [row for row in experimental if row["A"] > 0]
    positive_tasks = sorted({row["task_id"] for row in positive})
    control_exact = len(controls) == 3 and all(
        row["A"] == 0 and row["outcomes_side_a_k8"] == row["outcomes_side_b_k8"] for row in controls
    )
    gate = {
        "bootstrap_lower_above_zero": interval[0] > 0,
        "positive_gap_pairs_at_least_four": len(positive) >= 4,
        "positive_gap_tasks_at_least_two": len(positive_tasks) >= 2,
        "controls_three_exact_zero": control_exact,
        "completion_validation_pass": True,
    }
    supported = all(gate.values())
    expected_route = (
        "OETA_OBSERVATION_INTERFACE_IDENTIFIABILITY_GAP_SUPPORTED"
        if supported
        else "OETA_HIDDEN_FRICTION_GAP_NOT_SUPPORTED"
    )
    expected_metrics_fields = {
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
    }
    checks = {
        "completion_validation_pass": completion.get("status") == "OETA_FORMAL_1008_INDEPENDENT_COMPLETION_VALIDATION_PASS",
        "inventory_21_exact": len(inventory) == len(recomputed) == 21 and len(experimental) == 18 and len(controls) == 3,
        "all_repeats_exact": repeat_exact and len(cells) == 21 * 2 * 8,
        "pair_rows_exact": published_rows == recomputed,
        "pair_row_self_hashes": all(row["row_sha256"] == sha256_json({key: value for key, value in row.items() if key != "row_sha256"}) for row in published_rows),
        "metrics_fields_exact": all(published_metrics.get(key) == value for key, value in expected_metrics_fields.items()),
        "metrics_self_hash": published_metrics.get("metrics_sha256") == sha256_json({key: value for key, value in published_metrics.items() if key != "metrics_sha256"}),
        "metrics_sources_exact": published_metrics.get("source_sha256") == {
            "completion_validation": sha256_file(completion_path),
            "pair_inventory": sha256_file(pair_root / "OETA_FROZEN_TWIN_INVENTORY.jsonl"),
            "statistical_contract_v2": sha256_file(STATS),
        },
        "route_exact": published_route.get("status") == expected_route and published_route.get("identifiability_gap_supported") is supported,
        "route_sources_exact": published_route.get("pair_rows_sha256") == sha256_file(pair_rows_path) and published_route.get("metrics_sha256") == sha256_file(metrics_path),
        "route_self_hash": published_route.get("route_sha256") == sha256_json({key: value for key, value in published_route.items() if key != "route_sha256"}),
        "claim_scope_bounded": published_route.get("general_pomdp_impossibility_claim") is False,
        "no_training_or_mutation": all(published_route.get(key) is False for key in ("selector_training", "generator_mutation", "calibration", "locked", "automatic_next_stage")),
    }
    passed = sum(checks.values())
    value = {
        "status": "OETA_METRICS_ROUTE_INDEPENDENT_VALIDATION_PASS" if passed == len(checks) else "OETA_METRICS_ROUTE_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "recomputed_route": expected_route,
        "imports_aggregator": False,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
    }
    atomic(output, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
