#!/usr/bin/env python3
"""Aggregate frozen B2 parent metrics and scientific route after 144 validation."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import tempfile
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


def atomic_text(path: Path, text: str) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-root", type=Path, default=CONTROL / "recovery_v2")
    args = parser.parse_args()
    run_root = args.run_root.resolve()
    validation_path = run_root / "B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json"
    if not validation_path.is_file() or load(validation_path).get("status") != "B2_FORMAL_144_INDEPENDENT_COMPLETION_VALIDATION_PASS":
        raise SystemExit("B2_AGGREGATION_REQUIRES_INDEPENDENT_COMPLETION_PASS")
    analysis = load(CONTROL / "B2_FROZEN_ANALYSIS_PROTOCOL.json")
    if analysis.get("status") != "B2_ANALYSIS_FROZEN_BEFORE_FORMAL_OUTCOMES":
        raise SystemExit("B2_ANALYSIS_PROTOCOL_NOT_FROZEN")
    metrics_path = run_root / "B2_FROZEN_METRICS.json"
    route_path = run_root / "B2_SCIENTIFIC_ROUTE.json"
    quotient_path = run_root / "B2_REALIZED_QUOTIENT_ROWS.jsonl"
    if any(path.exists() for path in (metrics_path, route_path, quotient_path)):
        raise SystemExit("B2_AGGREGATION_OUTPUT_NOT_FRESH")

    parents = {row["parent_id"]: row for row in (json.loads(line) for line in (CONTROL / "B2_FROZEN_PARENT_INVENTORY.jsonl").read_text().splitlines() if line)}
    branch_summaries = []
    signatures = {}
    quotient_rows = []
    for path in sorted((run_root / "formal_144" / "branches").rglob("branch_summary.json")):
        summary = load(path)
        directory = path.parent
        with np.load(directory / "trajectory.npz", allow_pickle=False) as archive:
            actions = np.asarray(archive["actions"], dtype=np.float64)
            states = np.asarray(archive["states"], dtype=np.float64)
            contacts = np.asarray(archive["target_contacts"], dtype=np.bool_)
        arm = int(summary["arm_id"])
        prefix = int(summary["candidate_prefix_steps"])
        if arm == 0:
            signature = (0, "BASE_EMPTY", "BASE_EMPTY", "BASE_EMPTY")
        else:
            signature = (
                prefix,
                ahash(actions[:prefix]),
                ahash(states[:prefix]),
                hashlib.sha256(json.dumps(contacts[:prefix].tolist(), separators=(",", ":")).encode()).hexdigest(),
            )
        key = (summary["parent_id"], int(summary["repeat_id"]), arm)
        signatures[key] = signature
        branch_summaries.append(summary)

    parent_repeat_k = {}
    for parent_id in parents:
        for repeat in range(3):
            arm_signatures = {arm: signatures[(parent_id, repeat, arm)] for arm in range(8)}
            classes = {}
            for arm, signature in arm_signatures.items():
                classes.setdefault(signature, []).append(arm)
            parent_repeat_k[(parent_id, repeat)] = len(classes)
            quotient_rows.append({
                "parent_id": parent_id,
                "task_id": parents[parent_id]["task_id"],
                "repeat_id": repeat,
                "formal_k": 8,
                "realized_k_eff": len(classes),
                "duplicate_ratio": 1.0 - len(classes) / 8.0,
                "realized_classes": sorted(sorted(arms) for arms in classes.values()),
            })

    grouped = defaultdict(list)
    for row in branch_summaries:
        grouped[(row["parent_id"], int(row["arm_id"]))].append(row)
    parent_arm = {}
    repeat_action_stable = True
    for key, values in grouped.items():
        values.sort(key=lambda row: int(row["repeat_id"]))
        outcomes = {bool(row["terminal_success"]) for row in values}
        action_hashes = {row["action_sequence_sha256"] for row in values}
        parent_arm[key] = next(iter(outcomes)) if len(outcomes) == 1 else None
        repeat_action_stable = repeat_action_stable and len(action_hashes) == 1
    repeat_outcome_stable = all(value is not None for value in parent_arm.values())

    tasks = sorted({row["task_id"] for row in parents.values()})
    overall = {arm: sum(parent_arm[(parent_id, arm)] is True for parent_id in parents) for arm in range(8)}
    by_task = {
        task: {arm: sum(parent_arm[(parent_id, arm)] is True for parent_id, parent in parents.items() if parent["task_id"] == task) for arm in range(8)}
        for task in tasks
    }
    base_relative = {}
    for arm in range(1, 8):
        rescue = sum(parent_arm[(parent_id, 0)] is False and parent_arm[(parent_id, arm)] is True for parent_id in parents)
        harm = sum(parent_arm[(parent_id, 0)] is True and parent_arm[(parent_id, arm)] is False for parent_id in parents)
        base_relative[arm] = {"rescue": rescue, "harm": harm, "net_rescue": rescue - harm}
    best_count = max(overall.values())
    strongest = [arm for arm, count in overall.items() if count == best_count]
    oracle = sum(any(parent_arm[(parent_id, arm)] is True for arm in range(8)) for parent_id in parents)

    inversions = []
    for first_task, second_task in itertools.combinations(tasks, 2):
        for first_arm, second_arm in itertools.combinations(range(8), 2):
            first_delta = by_task[first_task][first_arm] - by_task[first_task][second_arm]
            second_delta = by_task[second_task][first_arm] - by_task[second_task][second_arm]
            if first_delta * second_delta < 0:
                inversions.append({"task_a": first_task, "task_b": second_task, "arm_a": first_arm, "arm_b": second_arm, "delta_task_a": first_delta, "delta_task_b": second_delta})
    mismatch_tasks = []
    for task in tasks:
        task_parents = [parent_id for parent_id, parent in parents.items() if parent["task_id"] == task]
        values = [parent_repeat_k[(parent_id, repeat)] for parent_id in task_parents for repeat in range(3)]
        if values and all(value < 8 for value in values):
            mismatch_tasks.append(task)
    semantic_witness = {
        task: {
            "eligible_non_base_branches": sum(row["task_id"] == task and int(row["arm_id"]) > 0 for row in branch_summaries),
            "full_24_step_witness_branches": sum(row["task_id"] == task and int(row["arm_id"]) > 0 and int(row["candidate_prefix_steps"]) == 24 for row in branch_summaries),
        }
        for task in tasks
    }
    for value in semantic_witness.values():
        value["rate"] = value["full_24_step_witness_branches"] / value["eligible_non_base_branches"] if value["eligible_non_base_branches"] else 0.0

    gate_signal = len(mismatch_tasks) >= 2 or bool(inversions)
    route = (
        "B2_CROSS_TASK_AUDIT_SIGNAL_PRESENT_B3_PROTOCOL_AUTHORIZED_NOT_RUN"
        if gate_signal and repeat_outcome_stable
        else "B2_NO_CROSS_TASK_EFFECT_STOP_B3_CONTINUE_SELECTOR_METHOD_TREE"
    )
    metrics = {
        "schema_version": "c3g_post_d1_b2_frozen_metrics_v1",
        "status": "B2_FROZEN_METRICS_PUBLISHED",
        "parents": 6,
        "formal_branches": 144,
        "formal_k": 8,
        "realized_k_eff_min": min(parent_repeat_k.values()),
        "realized_k_eff_max": max(parent_repeat_k.values()),
        "realized_k_eff_mean": sum(parent_repeat_k.values()) / len(parent_repeat_k),
        "mismatch_tasks": mismatch_tasks,
        "success_parents_by_arm": overall,
        "success_parents_by_task_arm": by_task,
        "base_relative": base_relative,
        "strongest_fixed_arms": strongest,
        "strongest_fixed_success_parents": best_count,
        "oracle_at_8_success_parents": oracle,
        "repeat_outcome_stable": repeat_outcome_stable,
        "repeat_action_stable": repeat_action_stable,
        "pairwise_task_ranking_inversions": inversions,
        "semantic_witness": semantic_witness,
        "pilot_only_not_confirmatory": True,
        "source_sha256": {
            "analysis_protocol": sha256_file(CONTROL / "B2_FROZEN_ANALYSIS_PROTOCOL.json"),
            "completion_validation": sha256_file(validation_path),
        },
    }
    metrics["metrics_sha256"] = sha256_json(metrics)
    atomic_text(metrics_path, json.dumps(metrics, indent=2, sort_keys=True) + "\n")
    atomic_text(quotient_path, "".join(json.dumps(row, sort_keys=True) + "\n" for row in quotient_rows))
    route_value = {
        "schema_version": "c3g_post_d1_b2_scientific_route_v1",
        "status": route,
        "gate_inputs": {"mismatch_task_count": len(mismatch_tasks), "ranking_inversion_count": len(inversions), "repeat_outcome_stable": repeat_outcome_stable},
        "b3_executed": False,
        "selector_training": False,
        "calibration": False,
        "locked": False,
        "automatic_retry": False,
        "metrics_sha256": sha256_file(metrics_path),
        "quotient_rows_sha256": sha256_file(quotient_path),
    }
    route_value["route_sha256"] = sha256_json(route_value)
    atomic_text(route_path, json.dumps(route_value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
