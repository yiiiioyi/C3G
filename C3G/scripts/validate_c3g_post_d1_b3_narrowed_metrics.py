#!/usr/bin/env python3
"""Independent B3 primary-statistics and route recomputation."""

from __future__ import annotations

import argparse
import json
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1"


def load(path: Path):
    return json.loads(path.read_text())


def jsonl(path: Path) -> list[dict]:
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
    parser.add_argument("--parent-root", type=Path, required=True)
    args = parser.parse_args()
    run_root, parent_root = args.run_root.resolve(), args.parent_root.resolve()
    output = run_root / "B3_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION.json"
    if output.exists():
        raise SystemExit("B3_METRICS_VALIDATION_OUTPUT_NOT_FRESH")
    primary_path = run_root / "B3_PRIMARY_ANALYSIS.json"
    secondary_path = run_root / "B3_SECONDARY_METRICS.json"
    quotient_path = run_root / "B3_REALIZED_QUOTIENT_ROWS.jsonl"
    route_path = run_root / "B3_SCIENTIFIC_ROUTE.json"
    if not all(path.is_file() for path in (primary_path, secondary_path, quotient_path, route_path)):
        raise SystemExit("B3_METRICS_NOT_COMPLETE")
    completion = load(run_root / "B3_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json")
    if completion.get("status") != "B3_FORMAL_1296_INDEPENDENT_COMPLETION_VALIDATION_PASS":
        raise SystemExit("B3_COMPLETION_VALIDATION_NOT_PASS")
    protocol = load(CONTROL / "B3_PROTOCOL.json")
    primary, secondary, route = load(primary_path), load(secondary_path), load(route_path)
    parents = {row["parent_id"]: row for row in jsonl(parent_root / "B3_FROZEN_PARENT_INVENTORY.jsonl")}
    grouped = defaultdict(list)
    for path in sorted((run_root / "formal_1296/branches").rglob("branch_summary.json")):
        row = load(path)
        grouped[(row["parent_id"], int(row["arm_id"]))].append(row)
    parent_arm = {}
    all_repeat_stable = True
    for key, values in grouped.items():
        outcomes = {bool(value["terminal_success"]) for value in values}
        all_repeat_stable = all_repeat_stable and len(values) == 3 and len(outcomes) == 1
        parent_arm[key] = next(iter(outcomes)) if len(outcomes) == 1 else sum(bool(value["terminal_success"]) for value in values) >= 2
    spec = protocol["primary_hypothesis"]
    task_a, task_b, arm_a, arm_b = spec["task_a"], spec["task_b"], int(spec["arm_a"]), int(spec["arm_b"])
    raw_rows = []
    for parent_id, parent in sorted(parents.items()):
        if parent["task_id"] in {task_a, task_b}:
            raw_rows.append({
                "parent_id": parent_id,
                "task_id": parent["task_id"],
                "severity": parent["severity"],
                "D": int(parent_arm[(parent_id, arm_a)]) - int(parent_arm[(parent_id, arm_b)]),
            })
    a = np.asarray([row["D"] for row in raw_rows if row["task_id"] == task_a], dtype=np.float64)
    b = np.asarray([row["D"] for row in raw_rows if row["task_id"] == task_b], dtype=np.float64)
    observed = float(a.mean() - b.mean())
    pooled = np.concatenate([a, b])
    rng = np.random.default_rng(20260803)
    extreme = 0
    for _ in range(100000):
        shuffled = rng.permutation(pooled)
        extreme += int(float(shuffled[:18].mean() - shuffled[18:].mean()) <= observed + 1e-15)
    p_value = (extreme + 1) / 100001
    rng = np.random.default_rng(20260804)
    bootstrap = np.empty(100000, dtype=np.float64)
    for index in range(100000):
        bootstrap[index] = rng.choice(a, size=18, replace=True).mean() - rng.choice(b, size=18, replace=True).mean()
    interval = [float(value) for value in np.quantile(bootstrap, [0.025, 0.975])]
    severity = {}
    for level in ("mild", "medium", "severe"):
        av = [row["D"] for row in raw_rows if row["task_id"] == task_a and row["severity"] == level]
        bv = [row["D"] for row in raw_rows if row["task_id"] == task_b and row["severity"] == level]
        severity[level] = float(np.mean(av) - np.mean(bv))
    primary_repeat_stable = all(
        len({bool(value["terminal_success"]) for value in grouped[(row["parent_id"], arm)]}) == 1
        for row in raw_rows for arm in (arm_a, arm_b)
    )
    gate = {
        "permutation_p_below_0_05": p_value < 0.05,
        "bootstrap_upper_below_zero": interval[1] < 0,
        "negative_in_at_least_two_severities": sum(value < 0 for value in severity.values()) >= 2,
        "primary_repeat_outcome_stable": primary_repeat_stable,
    }
    confirmed = all(gate.values())
    expected_route = "B3_PRIMARY_CROSS_TASK_RANKING_INTERACTION_CONFIRMED" if confirmed else "B3_PRIMARY_NOT_CONFIRMED_AUDIT_CLAIM_RESTRICTED"
    overall = {arm: sum(bool(parent_arm[(parent_id, arm)]) for parent_id in parents) for arm in range(8)}
    strongest_count = max(overall.values())
    checks = {
        "completion_1296_pass": completion.get("branch_count") == 1296,
        "parent_arm_cells_complete": len(grouped) == 432 and all(len(values) == 3 for values in grouped.values()),
        "primary_rows_18_18": a.shape == b.shape == (18,),
        "Delta_exact": primary["Delta"] == observed and primary["mean_D_task0"] == float(a.mean()) and primary["mean_D_task1"] == float(b.mean()),
        "permutation_exact": primary["one_sided_permutation_p"] == p_value and primary["permutation_replicates"] == 100000,
        "bootstrap_exact": primary["bootstrap_95_interval"] == interval and primary["bootstrap_replicates"] == 100000,
        "severity_exact": primary["severity_effects"] == severity,
        "gate_exact": primary["gate"] == gate and primary["primary_confirmed"] == confirmed,
        "primary_self_hash": primary["analysis_sha256"] == sha256_json({key: value for key, value in primary.items() if key != "analysis_sha256"}),
        "secondary_primary_separation": secondary["secondary_cannot_rescue_primary"] is True,
        "secondary_success_counts_exact": {int(key): value for key, value in secondary["success_parents_by_arm"].items()} == overall,
        "strongest_exact": secondary["strongest_fixed_success_parents"] == strongest_count and secondary["strongest_fixed_arms"] == [arm for arm, value in overall.items() if value == strongest_count],
        "repeat_stability_exact": secondary["repeat_outcome_stable"] == all_repeat_stable,
        "route_exact": (
            route["status"] == expected_route
            and route["primary_confirmed"] == confirmed
            and route["primary_analysis_sha256"] == sha256_file(primary_path)
            and route["secondary_metrics_sha256"] == sha256_file(secondary_path)
            and route["quotient_rows_sha256"] == sha256_file(quotient_path)
        ),
        "no_training_mutation_next_stage": (
            route["selector_training"] is False
            and route["generator_mutation"] is False
            and route["calibration"] is False
            and route["locked"] is False
            and route["automatic_next_stage"] is False
        ),
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b3_metrics_route_independent_validation_v1",
        "status": "B3_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION_PASS" if passed == len(checks) else "B3_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION_FAIL",
        "imports_aggregator": False,
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "independent_route": expected_route,
        "formal_outcomes_recomputed_after_completion": 1296,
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
