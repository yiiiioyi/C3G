#!/usr/bin/env python3
"""Outcome-blind multiscale quotient audit over frozen B2 trajectories."""

from __future__ import annotations

import hashlib
import itertools
import json
import statistics
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs" / "c3g_post_d1_staged_research_v1"
CONTROL = POST / "b2_eqcrg_pilot_v1"
RUN = CONTROL / "recovery_v2"
FORMAL = RUN / "formal_144" / "branches"
OUT = POST / "b4_o1_multiscale_trajectory_quotient_v1"
PROTOCOL = OUT / "B4_O1_PROTOCOL.json"
PAIR_ROWS = OUT / "B4_O1_PAIR_HORIZON_DISTANCES.jsonl"
QUOTIENT_ROWS = OUT / "B4_O1_QUOTIENT_ROWS.jsonl"
REPORT = OUT / "B4_O1_REPORT.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    temporary.replace(path)


def load_json(path: Path):
    return json.loads(path.read_text())


def connected_components(items: list[int], equivalent: set[tuple[int, int]]) -> list[list[int]]:
    parent = {item: item for item in items}

    def find(item: int) -> int:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    for first, second in sorted(equivalent):
        a, b = find(first), find(second)
        if a != b:
            parent[max(a, b)] = min(a, b)
    groups: dict[int, list[int]] = defaultdict(list)
    for item in items:
        groups[find(item)].append(item)
    return sorted((sorted(group) for group in groups.values()), key=lambda group: group[0])


def complete_link(items: list[int], equivalent: set[tuple[int, int]]) -> list[list[int]]:
    clusters = [[item] for item in sorted(items)]
    while True:
        merge = None
        for left_index, right_index in itertools.combinations(range(len(clusters)), 2):
            left, right = clusters[left_index], clusters[right_index]
            if all(tuple(sorted((a, b))) in equivalent for a in left for b in right):
                merge = (left_index, right_index)
                break
        if merge is None:
            return clusters
        left_index, right_index = merge
        combined = sorted(clusters[left_index] + clusters[right_index])
        clusters = [
            cluster for index, cluster in enumerate(clusters)
            if index not in {left_index, right_index}
        ]
        clusters.append(combined)
        clusters.sort(key=lambda group: group[0])


def horizon_length(label: str, steps: int | None, first_length: int, second_length: int) -> tuple[int, bool]:
    if label == "full":
        return min(first_length, second_length), first_length == second_length
    assert steps is not None
    return min(steps, first_length, second_length), first_length >= steps and second_length >= steps


def distance_row(first: dict, second: dict, horizon: dict) -> dict:
    actions_a, actions_b = first["actions"], second["actions"]
    states_a, states_b = first["states"], second["states"]
    contacts_a, contacts_b = first["contacts"], second["contacts"]
    length, available = horizon_length(
        horizon["label"], horizon["steps"], len(actions_a), len(actions_b)
    )
    if length <= 0:
        raise RuntimeError("B4_O1_EMPTY_COMMON_HORIZON")
    action_delta = actions_a[:length] - actions_b[:length]
    state_a, state_b = states_a[:length], states_b[:length]
    denominator = np.maximum(1.0, np.maximum(np.abs(state_a), np.abs(state_b)))
    state_relative = (state_a - state_b) / denominator
    contact_delta = np.logical_xor(contacts_a[:length], contacts_b[:length])
    return {
        "parent_id": first["parent_id"],
        "task_id": first["task_id"],
        "repeat_id": first["repeat_id"],
        "arm_a": first["arm_id"],
        "arm_b": second["arm_id"],
        "horizon": horizon["label"],
        "compared_steps": length,
        "horizon_available_both": bool(available),
        "trajectory_length_a": len(actions_a),
        "trajectory_length_b": len(actions_b),
        "length_difference_steps": abs(len(actions_a) - len(actions_b)),
        "max_translation_difference_m": float(
            np.max(np.linalg.norm(action_delta[:, :3], axis=1)) * 0.05
        ),
        "max_rotation_difference_rad": float(
            np.max(np.linalg.norm(action_delta[:, 3:6], axis=1)) * 0.5
        ),
        "max_gripper_action_difference": float(np.max(np.abs(action_delta[:, 6]))),
        "state_relative_rms": float(np.sqrt(np.mean(np.square(state_relative)))),
        "state_relative_max": float(np.max(np.abs(state_relative))),
        "contact_mismatch_fraction": float(np.mean(contact_delta)),
    }


def equivalent(row: dict, tolerance: dict) -> bool:
    if not row["horizon_available_both"]:
        return False
    if row["horizon"] == "full" and row["length_difference_steps"] != 0:
        return False
    return (
        row["max_translation_difference_m"] <= tolerance["translation_m"]
        and row["max_rotation_difference_rad"] <= tolerance["rotation_rad"]
        and row["max_gripper_action_difference"] <= tolerance["gripper_action"]
        and row["state_relative_rms"] <= tolerance["state_relative_rms"]
        and row["contact_mismatch_fraction"] <= tolerance["contact_mismatch_fraction"]
    )


def main() -> int:
    if PAIR_ROWS.exists() or QUOTIENT_ROWS.exists() or REPORT.exists():
        raise SystemExit("B4_O1_OUTPUT_NOT_FRESH")
    protocol = load_json(PROTOCOL)
    if protocol.get("status") != "B4_O1_PROTOCOL_FROZEN_BEFORE_TRAJECTORY_DISTANCE_COMPUTATION":
        raise SystemExit("B4_O1_PROTOCOL_NOT_FROZEN")
    source_paths = {
        "B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json": RUN / "B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json",
        "B2_FORMAL_COMPLETION.json": RUN / "B2_FORMAL_COMPLETION.json",
        "B2_FORMAL_EXECUTION_CONTRACT.json": CONTROL / "B2_FORMAL_EXECUTION_CONTRACT.json",
        "B2_FROZEN_PARENT_INVENTORY.jsonl": CONTROL / "B2_FROZEN_PARENT_INVENTORY.jsonl",
        "Q1_TOLERANCE_DIVERSITY_PROTOCOL.json": POST / "q1_tolerance_diversity_v1" / "Q1_TOLERANCE_DIVERSITY_PROTOCOL.json",
        "Q1_TOLERANCE_DIVERSITY_REPORT.json": POST / "q1_tolerance_diversity_v1" / "Q1_TOLERANCE_DIVERSITY_REPORT.json",
    }
    for name, path in source_paths.items():
        if sha256(path) != protocol["sources"][name]:
            raise SystemExit(f"B4_O1_SOURCE_DRIFT:{name}")
    validation = load_json(source_paths["B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json"])
    if validation.get("status") != "B2_FORMAL_144_INDEPENDENT_COMPLETION_VALIDATION_PASS":
        raise SystemExit("B4_O1_REQUIRES_B2_COMPLETION_PASS")

    parent_rows = [
        json.loads(line)
        for line in source_paths["B2_FROZEN_PARENT_INVENTORY.jsonl"].read_text().splitlines()
        if line
    ]
    parents = {row["parent_id"]: row for row in parent_rows}
    trajectories: dict[tuple[str, int, int], dict] = {}
    for trajectory_path in sorted(FORMAL.rglob("trajectory.npz")):
        relative = trajectory_path.relative_to(FORMAL)
        if len(relative.parts) != 4:
            raise SystemExit("B4_O1_UNEXPECTED_TRAJECTORY_PATH")
        parent_id, arm_part, repeat_part, filename = relative.parts
        if filename != "trajectory.npz" or not arm_part.startswith("arm-") or not repeat_part.startswith("repeat-"):
            raise SystemExit("B4_O1_UNEXPECTED_TRAJECTORY_COORDINATE")
        arm_id = int(arm_part.removeprefix("arm-"))
        repeat_id = int(repeat_part.removeprefix("repeat-"))
        if parent_id not in parents:
            raise SystemExit("B4_O1_UNKNOWN_PARENT")
        with np.load(trajectory_path, allow_pickle=False) as archive:
            actions = np.asarray(archive["actions"], dtype=np.float64)
            states = np.asarray(archive["states"], dtype=np.float64)
            contacts = np.asarray(archive["target_contacts"], dtype=np.bool_)
        if not (len(actions) == len(states) == len(contacts)):
            raise SystemExit("B4_O1_TRAJECTORY_CHANNEL_LENGTH_MISMATCH")
        key = (parent_id, repeat_id, arm_id)
        if key in trajectories:
            raise SystemExit("B4_O1_DUPLICATE_COORDINATE")
        trajectories[key] = {
            "parent_id": parent_id,
            "task_id": parents[parent_id]["task_id"],
            "repeat_id": repeat_id,
            "arm_id": arm_id,
            "actions": actions,
            "states": states,
            "contacts": contacts,
        }
    expected_coordinates = {
        (parent_id, repeat, arm)
        for parent_id in parents for repeat in range(3) for arm in range(8)
    }
    if set(trajectories) != expected_coordinates:
        raise SystemExit("B4_O1_COORDINATE_SET_NOT_6X3X8")

    pair_rows = []
    for parent_id in sorted(parents):
        for repeat in range(3):
            for first_arm, second_arm in itertools.combinations(range(8), 2):
                first = trajectories[(parent_id, repeat, first_arm)]
                second = trajectories[(parent_id, repeat, second_arm)]
                for horizon in protocol["horizons"]:
                    pair_rows.append(distance_row(first, second, horizon))
    if len(pair_rows) != 2520:
        raise SystemExit("B4_O1_PAIR_ROW_COUNT_NOT_2520")
    atomic_text(PAIR_ROWS, "".join(json.dumps(row, sort_keys=True) + "\n" for row in pair_rows))

    lookup = {
        (row["parent_id"], row["repeat_id"], row["horizon"], row["arm_a"], row["arm_b"]): row
        for row in pair_rows
    }
    quotient_rows = []
    for parent_id in sorted(parents):
        task_id = parents[parent_id]["task_id"]
        for repeat in range(3):
            for horizon in protocol["horizons"]:
                label = horizon["label"]
                for tolerance in protocol["tolerance_grid"]:
                    edges = {
                        (first, second)
                        for first, second in itertools.combinations(range(8), 2)
                        if equivalent(lookup[(parent_id, repeat, label, first, second)], tolerance)
                    }
                    for scope, items in (
                        ("all_arms", list(range(8))),
                        ("candidate_only", protocol["candidate_only_arms"]),
                    ):
                        scoped_edges = {edge for edge in edges if edge[0] in items and edge[1] in items}
                        for rule, function in (
                            ("connected_components", connected_components),
                            ("deterministic_complete_link", complete_link),
                        ):
                            groups = function(items, scoped_edges)
                            quotient_rows.append({
                                "parent_id": parent_id,
                                "task_id": task_id,
                                "repeat_id": repeat,
                                "horizon": label,
                                "tolerance": tolerance["label"],
                                "scope": scope,
                                "cluster_rule": rule,
                                "K_eff": len(groups),
                                "classes": groups,
                                "equivalent_edges": len(scoped_edges),
                            })
    atomic_text(QUOTIENT_ROWS, "".join(json.dumps(row, sort_keys=True) + "\n" for row in quotient_rows))

    primary_rows = [
        row for row in quotient_rows
        if row["tolerance"] == "primary_physical"
        and row["scope"] == "candidate_only"
        and row["cluster_rule"] == "deterministic_complete_link"
    ]
    repeat_stability = {}
    repeat_stable = True
    for parent_id in sorted(parents):
        repeat_stability[parent_id] = {}
        for horizon in [row["label"] for row in protocol["horizons"]]:
            rows = [row for row in primary_rows if row["parent_id"] == parent_id and row["horizon"] == horizon]
            signatures = {json.dumps(row["classes"], separators=(",", ":")) for row in rows}
            stable = len(signatures) == 1 and len(rows) == 3
            repeat_stability[parent_id][horizon] = stable
            repeat_stable = repeat_stable and stable

    task_summary = {}
    for task in sorted({row["task_id"] for row in parent_rows}):
        task_summary[task] = {}
        for horizon in [row["label"] for row in protocol["horizons"]]:
            values = [
                row["K_eff"] for row in primary_rows
                if row["task_id"] == task and row["horizon"] == horizon and row["repeat_id"] == 0
            ]
            task_summary[task][horizon] = {
                "min_K_eff": min(values),
                "median_K_eff": statistics.median(values),
                "max_K_eff": max(values),
                "parents": len(values),
            }

    persistent_pairs = []
    for task in sorted(task_summary):
        task_parents = sorted(parent_id for parent_id, row in parents.items() if row["task_id"] == task)
        for first, second in itertools.combinations(protocol["candidate_only_arms"], 2):
            stable_all = all(
                equivalent(lookup[(parent_id, repeat, "h120", first, second)], next(
                    tolerance for tolerance in protocol["tolerance_grid"] if tolerance["label"] == "primary_physical"
                ))
                for parent_id in task_parents for repeat in range(3)
            )
            if stable_all:
                persistent_pairs.append({"task_id": task, "arm_a": first, "arm_b": second})

    h003_tasks = sum(task_summary[task]["h003"]["min_K_eff"] < 7 for task in task_summary)
    h120_tasks = len({row["task_id"] for row in persistent_pairs})
    if repeat_stable and h120_tasks >= 2:
        route = "B4_O1_PERSISTENT_REALIZED_QUOTIENT_COLLAPSE_ACROSS_HORIZONS"
    elif repeat_stable and h003_tasks >= 2 and h120_tasks < 2:
        route = "B4_O1_TRANSIENT_PREFIX_COLLAPSE_POLICY_AMPLIFICATION"
    else:
        route = "B4_O1_NO_ROBUST_MULTISCALE_QUOTIENT_SIGNAL"

    chaining_rows = []
    key_fields = ("parent_id", "repeat_id", "horizon", "tolerance", "scope")
    grouped_rules: dict[tuple, dict[str, int]] = defaultdict(dict)
    for row in quotient_rows:
        key = tuple(row[field] for field in key_fields)
        grouped_rules[key][row["cluster_rule"]] = row["K_eff"]
    for key, values in grouped_rules.items():
        if values.get("connected_components") != values.get("deterministic_complete_link"):
            chaining_rows.append({**dict(zip(key_fields, key)), **values})

    report = {
        "schema_version": "c3g_post_d1_b4_o1_multiscale_trajectory_quotient_report_v1",
        "status": route,
        "formal_branches_reused_read_only": 144,
        "new_branches": 0,
        "parents": len(parents),
        "tasks": len(task_summary),
        "pair_horizon_rows": len(pair_rows),
        "quotient_rows": len(quotient_rows),
        "branch_summary_files_opened": 0,
        "forbidden_summary_fields_read": [],
        "outcome_values_read": 0,
        "repeat_partition_stable": repeat_stable,
        "repeat_stability": repeat_stability,
        "primary_task_summary": task_summary,
        "persistent_equivalent_pairs_h120": persistent_pairs,
        "tasks_with_h003_collapse": h003_tasks,
        "tasks_with_h120_persistent_pair": h120_tasks,
        "chaining_sensitivity_rows": len(chaining_rows),
        "chaining_sensitivity_examples": chaining_rows[:20],
        "pilot_only_not_confirmatory": True,
        "interpretation_limits": protocol["interpretation_limits"],
        "sources": {
            "protocol": sha256(PROTOCOL),
            "pair_rows": sha256(PAIR_ROWS),
            "quotient_rows": sha256(QUOTIENT_ROWS),
        },
        "counters": protocol["counters"],
    }
    atomic_text(REPORT, json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "status": route,
        "repeat_partition_stable": repeat_stable,
        "tasks_with_h003_collapse": h003_tasks,
        "tasks_with_h120_persistent_pair": h120_tasks,
        "primary_task_summary": task_summary,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
