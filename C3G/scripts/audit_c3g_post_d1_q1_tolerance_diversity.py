#!/usr/bin/env python3
"""Q1 tolerance-aware realized diversity audit on frozen G1 prefixes."""

from __future__ import annotations

import hashlib
import itertools
import json
import tempfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs" / "c3g_post_d1_staged_research_v1"
Q1 = POST / "q1_tolerance_diversity_v1"
PROTOCOL = Q1 / "Q1_TOLERANCE_DIVERSITY_PROTOCOL.json"
G1 = POST / "g1_eqcrg_runtime_witness_v1" / "G1_RUNTIME_WITNESS_REPORT.json"
REPORT = Q1 / "Q1_TOLERANCE_DIVERSITY_REPORT.json"
PAIRS = Q1 / "Q1_PAIRWISE_DISTANCES.jsonl"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    temporary.replace(path)


def components(classes: list[str], edges: list[tuple[str, str]]) -> list[list[str]]:
    parent = {item: item for item in classes}

    def find(item: str) -> str:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    for first, second in edges:
        a, b = find(first), find(second)
        if a != b:
            parent[max(a, b)] = min(a, b)
    groups: dict[str, list[str]] = {}
    for item in classes:
        groups.setdefault(find(item), []).append(item)
    return sorted((sorted(group) for group in groups.values()), key=lambda row: row[0])


def main() -> int:
    if REPORT.exists() or PAIRS.exists():
        raise SystemExit("Q1_OUTPUT_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    if protocol["status"] != "Q1_TOLERANCE_DIVERSITY_PROTOCOL_FROZEN_BEFORE_DISTANCE_COMPUTATION":
        raise SystemExit("Q1_PROTOCOL_NOT_FROZEN")
    if protocol["sources"][G1.name] != sha256(G1):
        raise SystemExit("Q1_G1_SOURCE_DRIFT")
    rows = json.loads(G1.read_text())["rows"]
    tasks = sorted({row["task_id"] for row in rows})
    pair_rows = []
    for task in tasks:
        task_rows = {row["class_id"]: row for row in rows if row["task_id"] == task}
        for first, second in itertools.combinations(sorted(task_rows), 2):
            a = np.asarray(task_rows[first]["action_prefix"], dtype=np.float64)
            b = np.asarray(task_rows[second]["action_prefix"], dtype=np.float64)
            trans_step = np.linalg.norm((a[:, :3] - b[:, :3]) * protocol["action_to_physical_scale"]["translation_m_per_action_unit"], axis=1)
            rot_step = np.linalg.norm((a[:, 3:6] - b[:, 3:6]) * protocol["action_to_physical_scale"]["rotation_rad_per_action_unit"], axis=1)
            pair_rows.append({
                "task_id": task,
                "class_a": first,
                "class_b": second,
                "max_translation_command_difference_m": float(trans_step.max()),
                "rms_translation_command_difference_m": float(np.sqrt(np.mean(trans_step ** 2))),
                "max_rotation_command_difference_rad": float(rot_step.max()),
                "rms_rotation_command_difference_rad": float(np.sqrt(np.mean(rot_step ** 2))),
                "gripper_sequence_exact": bool(np.array_equal(a[:, 6], b[:, 6])),
            })
    atomic(PAIRS, "".join(json.dumps(row, sort_keys=True) + "\n" for row in pair_rows))

    by_tolerance = {}
    nearest = {}
    for task in tasks:
        task_pairs = [row for row in pair_rows if row["task_id"] == task]
        classes = sorted({row["class_a"] for row in task_pairs} | {row["class_b"] for row in task_pairs})
        nearest_row = min(task_pairs, key=lambda row: np.hypot(row["max_translation_command_difference_m"] / 0.0005, row["max_rotation_command_difference_rad"] / 0.008726646259971648))
        nearest[task] = nearest_row
        by_tolerance[task] = {}
        for tolerance in protocol["tolerance_grid"]:
            edges = [
                (row["class_a"], row["class_b"])
                for row in task_pairs
                if row["gripper_sequence_exact"]
                and row["max_translation_command_difference_m"] <= tolerance["translation_m"]
                and row["max_rotation_command_difference_rad"] <= tolerance["rotation_rad"]
            ]
            groups = components(classes, edges)
            by_tolerance[task][tolerance["label"]] = {"K_eff": len(groups), "classes": groups, "equivalent_edges": len(edges)}
    primary_values = [by_tolerance[task]["primary_physical"]["K_eff"] for task in tasks]
    if all(value == 7 for value in primary_values):
        route = "Q1_PHYSICAL_TOLERANCE_DIVERSITY_PASS_7_OF_7_ALL_TASKS"
    elif min(primary_values) >= 5:
        route = "Q1_PHYSICAL_TOLERANCE_DIVERSITY_CAUTION_REDUCED_CLASSES"
    else:
        route = "Q1_PHYSICAL_TOLERANCE_DIVERSITY_FAIL_EXACT_HASH_OVERSTATES_DIVERSITY"
    positive_trans = [row["max_translation_command_difference_m"] for row in pair_rows if row["max_translation_command_difference_m"] > 0]
    positive_rot = [row["max_rotation_command_difference_rad"] for row in pair_rows if row["max_rotation_command_difference_rad"] > 0]
    report = {
        "schema_version": "c3g_post_d1_q1_tolerance_diversity_report_v1",
        "status": route,
        "tasks": len(tasks),
        "classes_per_task": 7,
        "pair_rows": len(pair_rows),
        "by_task_tolerance": by_tolerance,
        "nearest_pair_by_task": nearest,
        "minimum_nonzero_max_translation_difference_m": min(positive_trans),
        "minimum_nonzero_max_rotation_difference_rad": min(positive_rot),
        "primary_tolerance": next(row for row in protocol["tolerance_grid"] if row["label"] == "primary_physical"),
        "primary_k_eff_by_task": {task: by_tolerance[task]["primary_physical"]["K_eff"] for task in tasks},
        "limitations": protocol["limitations"],
        "scientific_outcome_claim": False,
        "counters": protocol["counters"],
        "sources": {"protocol": sha256(PROTOCOL), "g1_report": sha256(G1), "pair_rows": sha256(PAIRS)},
    }
    atomic(REPORT, json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": route, "primary_k_eff_by_task": report["primary_k_eff_by_task"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
