#!/usr/bin/env python3
"""Aggregate the preregistered B3 primary interaction after 1296 validation."""

from __future__ import annotations

import argparse
import hashlib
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


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: object) -> None:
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


def array_hash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--parent-root", type=Path, required=True)
    args = parser.parse_args()
    run_root = args.run_root.resolve()
    parent_root = args.parent_root.resolve()
    outputs = {
        "primary": run_root / "B3_PRIMARY_ANALYSIS.json",
        "secondary": run_root / "B3_SECONDARY_METRICS.json",
        "quotient": run_root / "B3_REALIZED_QUOTIENT_ROWS.jsonl",
        "route": run_root / "B3_SCIENTIFIC_ROUTE.json",
    }
    if any(path.exists() for path in outputs.values()):
        raise SystemExit("B3_AGGREGATION_OUTPUT_NOT_FRESH")
    completion_validation = load(run_root / "B3_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json")
    if completion_validation.get("status") != "B3_FORMAL_1296_INDEPENDENT_COMPLETION_VALIDATION_PASS":
        raise SystemExit("B3_AGGREGATION_REQUIRES_COMPLETION_VALIDATION_PASS")
    protocol = load(CONTROL / "B3_PROTOCOL.json")
    parents = {row["parent_id"]: row for row in rows(parent_root / "B3_FROZEN_PARENT_INVENTORY.jsonl")}
    grouped = defaultdict(list)
    signatures = {}
    for path in sorted((run_root / "formal_1296" / "branches").rglob("branch_summary.json")):
        summary = load(path)
        parent_id, arm, repeat = summary["parent_id"], int(summary["arm_id"]), int(summary["repeat_id"])
        grouped[(parent_id, arm)].append(summary)
        with np.load(path.parent / "trajectory.npz", allow_pickle=False) as archive:
            actions = np.asarray(archive["actions"], dtype=np.float64)
            states = np.asarray(archive["states"], dtype=np.float64)
            contacts = np.asarray(archive["target_contacts"], dtype=np.bool_)
        prefix = int(summary["candidate_prefix_steps"])
        if arm == 0:
            signature = (0, "BASE_EMPTY", "BASE_EMPTY", "BASE_EMPTY")
        else:
            signature = (
                prefix,
                array_hash(actions[:prefix]),
                array_hash(states[:prefix]),
                hashlib.sha256(json.dumps(contacts[:prefix].tolist(), separators=(",", ":")).encode()).hexdigest(),
            )
        signatures[(parent_id, repeat, arm)] = signature

    parent_arm = {}
    repeat_outcome_stable = True
    repeat_action_stable = True
    for key, values in grouped.items():
        values.sort(key=lambda value: int(value["repeat_id"]))
        outcomes = {bool(value["terminal_success"]) for value in values}
        actions = {value["action_sequence_sha256"] for value in values}
        repeat_outcome_stable = repeat_outcome_stable and len(outcomes) == 1
        repeat_action_stable = repeat_action_stable and len(actions) == 1
        parent_arm[key] = next(iter(outcomes)) if len(outcomes) == 1 else sum(bool(value["terminal_success"]) for value in values) >= 2

    primary_spec = protocol["primary_hypothesis"]
    task_a, task_b = primary_spec["task_a"], primary_spec["task_b"]
    arm_a, arm_b = int(primary_spec["arm_a"]), int(primary_spec["arm_b"])
    primary_rows = []
    for parent_id, parent in sorted(parents.items()):
        if parent["task_id"] not in {task_a, task_b}:
            continue
        contrast = int(parent_arm[(parent_id, arm_a)]) - int(parent_arm[(parent_id, arm_b)])
        primary_rows.append({
            "parent_id": parent_id,
            "task_id": parent["task_id"],
            "severity": parent["severity"],
            "sign": parent["sign"],
            "geometry_block": parent["geometry_block"],
            "Y_arm3": bool(parent_arm[(parent_id, arm_a)]),
            "Y_arm6": bool(parent_arm[(parent_id, arm_b)]),
            "D": contrast,
        })
    values_a = np.asarray([row["D"] for row in primary_rows if row["task_id"] == task_a], dtype=np.float64)
    values_b = np.asarray([row["D"] for row in primary_rows if row["task_id"] == task_b], dtype=np.float64)
    if values_a.shape != (18,) or values_b.shape != (18,):
        raise SystemExit("B3_PRIMARY_PARENT_COUNTS_NOT_18_18")
    observed = float(values_a.mean() - values_b.mean())
    pooled = np.concatenate([values_a, values_b])
    permutation_rng = np.random.default_rng(20260803)
    extreme = 0
    permutation_replicates = 100000
    for _ in range(permutation_replicates):
        shuffled = permutation_rng.permutation(pooled)
        simulated = float(shuffled[:18].mean() - shuffled[18:].mean())
        extreme += int(simulated <= observed + 1e-15)
    permutation_p = (extreme + 1) / (permutation_replicates + 1)
    bootstrap_rng = np.random.default_rng(20260804)
    bootstrap = np.empty(100000, dtype=np.float64)
    for index in range(len(bootstrap)):
        bootstrap[index] = float(
            bootstrap_rng.choice(values_a, size=18, replace=True).mean()
            - bootstrap_rng.choice(values_b, size=18, replace=True).mean()
        )
    interval = [float(value) for value in np.quantile(bootstrap, [0.025, 0.975])]
    severity_effects = {}
    for severity in ("mild", "medium", "severe"):
        a = [row["D"] for row in primary_rows if row["task_id"] == task_a and row["severity"] == severity]
        b = [row["D"] for row in primary_rows if row["task_id"] == task_b and row["severity"] == severity]
        severity_effects[severity] = float(np.mean(a) - np.mean(b))
    negative_severities = sum(value < 0 for value in severity_effects.values())
    gate = {
        "permutation_p_below_0_05": permutation_p < 0.05,
        "bootstrap_upper_below_zero": interval[1] < 0,
        "negative_in_at_least_two_severities": negative_severities >= 2,
        "primary_repeat_outcome_stable": all(
            len({bool(value["terminal_success"]) for value in grouped[(row["parent_id"], arm)]}) == 1
            for row in primary_rows for arm in (arm_a, arm_b)
        ),
    }
    primary_confirmed = all(gate.values())
    primary = {
        "schema_version": "c3g_post_d1_b3_primary_analysis_v1",
        "status": "B3_PRIMARY_ANALYSIS_PUBLISHED",
        "hypothesis": primary_spec,
        "parent_rows": primary_rows,
        "mean_D_task0": float(values_a.mean()),
        "mean_D_task1": float(values_b.mean()),
        "Delta": observed,
        "permutation_replicates": permutation_replicates,
        "one_sided_permutation_p": permutation_p,
        "bootstrap_replicates": len(bootstrap),
        "bootstrap_95_interval": interval,
        "severity_effects": severity_effects,
        "negative_severity_count": negative_severities,
        "gate": gate,
        "primary_confirmed": primary_confirmed,
        "power_limitation": protocol["power_scope"]["claim_limit"],
        "sources": {
            "protocol": sha256_file(CONTROL / "B3_PROTOCOL.json"),
            "completion_validation": sha256_file(run_root / "B3_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json"),
            "parent_inventory": sha256_file(parent_root / "B3_FROZEN_PARENT_INVENTORY.jsonl"),
        },
    }
    primary["analysis_sha256"] = sha256_json(primary)
    atomic_json(outputs["primary"], primary)

    tasks = sorted({parent["task_id"] for parent in parents.values()})
    overall = {arm: sum(bool(parent_arm[(parent_id, arm)]) for parent_id in parents) for arm in range(8)}
    by_task = {
        task: {
            arm: sum(bool(parent_arm[(parent_id, arm)]) for parent_id, parent in parents.items() if parent["task_id"] == task)
            for arm in range(8)
        }
        for task in tasks
    }
    base_relative = {}
    for arm in range(1, 8):
        rescue = sum(not parent_arm[(parent_id, 0)] and parent_arm[(parent_id, arm)] for parent_id in parents)
        harm = sum(parent_arm[(parent_id, 0)] and not parent_arm[(parent_id, arm)] for parent_id in parents)
        base_relative[str(arm)] = {"rescue": rescue, "harm": harm, "net_rescue": rescue - harm}
    strongest_count = max(overall.values())
    strongest = [arm for arm, count in overall.items() if count == strongest_count]
    oracle = sum(any(parent_arm[(parent_id, arm)] for arm in range(8)) for parent_id in parents)
    quotient_rows = []
    k_values = []
    for parent_id, parent in sorted(parents.items()):
        for repeat in range(3):
            classes = defaultdict(list)
            for arm in range(8):
                classes[signatures[(parent_id, repeat, arm)]].append(arm)
            groups = sorted((sorted(value) for value in classes.values()), key=lambda value: value[0])
            k_values.append(len(groups))
            quotient_rows.append({
                "parent_id": parent_id,
                "task_id": parent["task_id"],
                "repeat_id": repeat,
                "formal_k": 8,
                "realized_k_eff": len(groups),
                "duplicate_ratio": 1.0 - len(groups) / 8.0,
                "realized_classes": groups,
            })
    atomic_jsonl(outputs["quotient"], quotient_rows)
    secondary = {
        "schema_version": "c3g_post_d1_b3_secondary_metrics_v1",
        "status": "B3_SECONDARY_DESCRIPTIVE_METRICS_PUBLISHED",
        "parents": len(parents),
        "formal_branches": 1296,
        "success_parents_by_arm": {str(key): value for key, value in overall.items()},
        "success_parents_by_task_arm": {task: {str(key): value for key, value in values.items()} for task, values in by_task.items()},
        "base_relative": base_relative,
        "strongest_fixed_arms": strongest,
        "strongest_fixed_success_parents": strongest_count,
        "oracle_at_8_success_parents": oracle,
        "repeat_outcome_stable": repeat_outcome_stable,
        "repeat_action_stable": repeat_action_stable,
        "realized_k_eff_min": min(k_values),
        "realized_k_eff_max": max(k_values),
        "realized_k_eff_mean": float(np.mean(k_values)),
        "secondary_cannot_rescue_primary": True,
        "quotient_rows_sha256": sha256_file(outputs["quotient"]),
    }
    secondary["metrics_sha256"] = sha256_json(secondary)
    atomic_json(outputs["secondary"], secondary)
    route_status = (
        "B3_PRIMARY_CROSS_TASK_RANKING_INTERACTION_CONFIRMED"
        if primary_confirmed
        else "B3_PRIMARY_NOT_CONFIRMED_AUDIT_CLAIM_RESTRICTED"
    )
    route = {
        "schema_version": "c3g_post_d1_b3_scientific_route_v1",
        "status": route_status,
        "primary_confirmed": primary_confirmed,
        "primary_analysis_sha256": sha256_file(outputs["primary"]),
        "secondary_metrics_sha256": sha256_file(outputs["secondary"]),
        "quotient_rows_sha256": sha256_file(outputs["quotient"]),
        "selector_training": False,
        "generator_mutation": False,
        "calibration": False,
        "locked": False,
        "automatic_next_stage": False,
    }
    route["route_sha256"] = sha256_json(route)
    atomic_json(outputs["route"], route)
    print(json.dumps({"status": route_status, "Delta": observed, "p": permutation_p, "ci": interval}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
