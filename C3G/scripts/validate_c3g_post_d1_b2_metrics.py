#!/usr/bin/env python3
"""Independent recomputation of B2 quotient, metrics, and frozen route."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def load(path: Path):
    return json.loads(path.read_text())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-root", type=Path, default=CONTROL / "recovery_v2")
    args = parser.parse_args()
    run_root = args.run_root.resolve()
    metrics_path = run_root / "B2_FROZEN_METRICS.json"
    route_path = run_root / "B2_SCIENTIFIC_ROUTE.json"
    quotient_path = run_root / "B2_REALIZED_QUOTIENT_ROWS.jsonl"
    if not all(path.is_file() for path in (metrics_path, route_path, quotient_path)):
        raise SystemExit("B2_METRICS_NOT_PUBLISHED_NO_OUTCOME_RECOMPUTATION")
    completion_validation = load(run_root / "B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json")
    if completion_validation.get("status") != "B2_FORMAL_144_INDEPENDENT_COMPLETION_VALIDATION_PASS":
        raise SystemExit("B2_COMPLETION_VALIDATION_NOT_PASS")
    metrics, route = load(metrics_path), load(route_path)
    published_quotient = [json.loads(line) for line in quotient_path.read_text().splitlines() if line]
    parents = {row["parent_id"]: row for row in (json.loads(line) for line in (CONTROL / "B2_FROZEN_PARENT_INVENTORY.jsonl").read_text().splitlines() if line)}
    grouped = defaultdict(list)
    signatures = {}
    witness_counts = defaultdict(lambda: [0, 0])
    for path in sorted((run_root / "formal_144" / "branches").rglob("branch_summary.json")):
        summary = load(path)
        grouped[(summary["parent_id"], int(summary["arm_id"]))].append(summary)
        directory = path.parent
        with np.load(directory / "trajectory.npz", allow_pickle=False) as archive:
            actions = np.asarray(archive["actions"], dtype=np.float64)
            states = np.asarray(archive["states"], dtype=np.float64)
            contacts = np.asarray(archive["target_contacts"], dtype=np.bool_)
        arm, repeat, prefix = int(summary["arm_id"]), int(summary["repeat_id"]), int(summary["candidate_prefix_steps"])
        signature = (0, "BASE_EMPTY", "BASE_EMPTY", "BASE_EMPTY") if arm == 0 else (prefix, ahash(actions[:prefix]), ahash(states[:prefix]), hashlib.sha256(json.dumps(contacts[:prefix].tolist(), separators=(",", ":")).encode()).hexdigest())
        signatures[(summary["parent_id"], repeat, arm)] = signature
        if arm > 0:
            witness_counts[summary["task_id"]][0] += 1
            witness_counts[summary["task_id"]][1] += int(prefix == 24)

    parent_arm = {}
    repeat_action_stable = True
    for key, values in grouped.items():
        outcomes = {bool(row["terminal_success"]) for row in values}
        parent_arm[key] = next(iter(outcomes)) if len(outcomes) == 1 else None
        repeat_action_stable = repeat_action_stable and len({row["action_sequence_sha256"] for row in values}) == 1
    repeat_outcome_stable = all(value is not None for value in parent_arm.values())
    tasks = sorted({row["task_id"] for row in parents.values()})
    overall = {arm: sum(parent_arm[(parent_id, arm)] is True for parent_id in parents) for arm in range(8)}
    by_task = {task: {arm: sum(parent_arm[(parent_id, arm)] is True for parent_id, parent in parents.items() if parent["task_id"] == task) for arm in range(8)} for task in tasks}
    base_relative = {}
    for arm in range(1, 8):
        rescue = sum(parent_arm[(parent_id, 0)] is False and parent_arm[(parent_id, arm)] is True for parent_id in parents)
        harm = sum(parent_arm[(parent_id, 0)] is True and parent_arm[(parent_id, arm)] is False for parent_id in parents)
        base_relative[arm] = {"rescue": rescue, "harm": harm, "net_rescue": rescue - harm}
    quotient = []
    k_values = {}
    mismatch_tasks = []
    for parent_id, parent in parents.items():
        for repeat in range(3):
            classes = {}
            for arm in range(8):
                classes.setdefault(signatures[(parent_id, repeat, arm)], []).append(arm)
            k_values[(parent_id, repeat)] = len(classes)
            quotient.append({"parent_id": parent_id, "task_id": parent["task_id"], "repeat_id": repeat, "formal_k": 8, "realized_k_eff": len(classes), "duplicate_ratio": 1.0 - len(classes) / 8.0, "realized_classes": sorted(sorted(arms) for arms in classes.values())})
    for task in tasks:
        task_parent_ids = [parent_id for parent_id, parent in parents.items() if parent["task_id"] == task]
        if all(k_values[(parent_id, repeat)] < 8 for parent_id in task_parent_ids for repeat in range(3)):
            mismatch_tasks.append(task)
    inversions = []
    for task_a, task_b in itertools.combinations(tasks, 2):
        for arm_a, arm_b in itertools.combinations(range(8), 2):
            delta_a = by_task[task_a][arm_a] - by_task[task_a][arm_b]
            delta_b = by_task[task_b][arm_a] - by_task[task_b][arm_b]
            if delta_a * delta_b < 0:
                inversions.append({"task_a": task_a, "task_b": task_b, "arm_a": arm_a, "arm_b": arm_b, "delta_task_a": delta_a, "delta_task_b": delta_b})
    best = max(overall.values())
    strongest = [arm for arm, count in overall.items() if count == best]
    oracle = sum(any(parent_arm[(parent_id, arm)] is True for arm in range(8)) for parent_id in parents)
    expected_route = "B2_CROSS_TASK_AUDIT_SIGNAL_PRESENT_B3_PROTOCOL_AUTHORIZED_NOT_RUN" if repeat_outcome_stable and (len(mismatch_tasks) >= 2 or bool(inversions)) else "B2_NO_CROSS_TASK_EFFECT_STOP_B3_CONTINUE_SELECTOR_METHOD_TREE"
    semantic = {task: {"eligible_non_base_branches": witness_counts[task][0], "full_24_step_witness_branches": witness_counts[task][1], "rate": witness_counts[task][1] / witness_counts[task][0] if witness_counts[task][0] else 0.0} for task in tasks}
    checks = {
        "metrics_self_hash": metrics["metrics_sha256"] == sha256_json({key: value for key, value in metrics.items() if key != "metrics_sha256"}),
        "quotient_rows_exact": published_quotient == quotient,
        "k_eff_exact": metrics["realized_k_eff_min"] == min(k_values.values()) and metrics["realized_k_eff_max"] == max(k_values.values()) and metrics["realized_k_eff_mean"] == sum(k_values.values()) / len(k_values),
        "mismatch_tasks_exact": metrics["mismatch_tasks"] == mismatch_tasks,
        "success_counts_exact": {int(key): value for key, value in metrics["success_parents_by_arm"].items()} == overall,
        "task_counts_exact": {task: {int(key): value for key, value in values.items()} for task, values in metrics["success_parents_by_task_arm"].items()} == by_task,
        "base_relative_exact": {int(key): value for key, value in metrics["base_relative"].items()} == base_relative,
        "strongest_and_oracle_exact": metrics["strongest_fixed_arms"] == strongest and metrics["strongest_fixed_success_parents"] == best and metrics["oracle_at_8_success_parents"] == oracle,
        "repeat_stability_exact": metrics["repeat_outcome_stable"] == repeat_outcome_stable and metrics["repeat_action_stable"] == repeat_action_stable,
        "ranking_inversions_exact": metrics["pairwise_task_ranking_inversions"] == inversions,
        "semantic_witness_exact": metrics["semantic_witness"] == semantic,
        "route_exact": route["status"] == expected_route and route["metrics_sha256"] == sha256_file(metrics_path) and route["quotient_rows_sha256"] == sha256_file(quotient_path),
        "no_automatic_b3_or_training": route["b3_executed"] is False and route["selector_training"] is False and route["calibration"] is False and route["locked"] is False,
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b2_metrics_independent_validation_v1",
        "status": "B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION_PASS" if passed else "B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "formal_outcomes_recomputed_after_completion": 144,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "automatic_retry": False,
    }
    target = run_root / "B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
