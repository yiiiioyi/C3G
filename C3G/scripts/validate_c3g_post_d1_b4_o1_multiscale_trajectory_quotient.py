#!/usr/bin/env python3
"""Independent B4-O1 validator; does not import the analysis implementation."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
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
PAIRS = OUT / "B4_O1_PAIR_HORIZON_DISTANCES.jsonl"
QUOTIENT = OUT / "B4_O1_QUOTIENT_ROWS.jsonl"
REPORT = OUT / "B4_O1_REPORT.json"
FAILURE = OUT / "B4_O1_ATTEMPT1_ANALYSIS_FAILURE.json"
VALIDATION = OUT / "B4_O1_INDEPENDENT_VALIDATION.json"
ANALYZER = ROOT / "scripts" / "audit_c3g_post_d1_b4_o1_multiscale_trajectory_quotient.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text())


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def independent_complete_link(items: list[int], edges: set[tuple[int, int]]) -> list[list[int]]:
    groups = [[item] for item in sorted(items)]
    while True:
        candidates = []
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if all((min(a, b), max(a, b)) in edges for a in groups[i] for b in groups[j]):
                    candidates.append((tuple(groups[i]), tuple(groups[j]), i, j))
        if not candidates:
            return groups
        _, _, i, j = min(candidates)
        merged = sorted(groups[i] + groups[j])
        groups = [group for index, group in enumerate(groups) if index not in {i, j}]
        groups.append(merged)
        groups.sort(key=lambda group: group[0])


def close(first: float, second: float, *, atol: float = 1e-12) -> bool:
    return math.isclose(first, second, rel_tol=1e-10, abs_tol=atol)


def main() -> int:
    if VALIDATION.exists():
        raise SystemExit("B4_O1_VALIDATION_OUTPUT_NOT_FRESH")
    protocol = load_json(PROTOCOL)
    report = load_json(REPORT)
    pair_rows = load_jsonl(PAIRS)
    quotient_rows = load_jsonl(QUOTIENT)
    failure = load_json(FAILURE)

    checks = {}
    checks["protocol_frozen"] = protocol.get("status") == "B4_O1_PROTOCOL_FROZEN_BEFORE_TRAJECTORY_DISTANCE_COMPUTATION"
    checks["attempt1_failure_preserved"] = (
        failure.get("status") == "B4_O1_ATTEMPT1_FAILED_BEFORE_OUTPUT_PUBLICATION"
        and failure.get("pair_rows_published") is False
        and failure.get("outcome_values_read") == 0
    )
    source_paths = {
        "B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json": RUN / "B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json",
        "B2_FORMAL_COMPLETION.json": RUN / "B2_FORMAL_COMPLETION.json",
        "B2_FORMAL_EXECUTION_CONTRACT.json": CONTROL / "B2_FORMAL_EXECUTION_CONTRACT.json",
        "B2_FROZEN_PARENT_INVENTORY.jsonl": CONTROL / "B2_FROZEN_PARENT_INVENTORY.jsonl",
        "Q1_TOLERANCE_DIVERSITY_PROTOCOL.json": POST / "q1_tolerance_diversity_v1" / "Q1_TOLERANCE_DIVERSITY_PROTOCOL.json",
        "Q1_TOLERANCE_DIVERSITY_REPORT.json": POST / "q1_tolerance_diversity_v1" / "Q1_TOLERANCE_DIVERSITY_REPORT.json",
    }
    checks["source_hashes_exact"] = all(
        protocol["sources"].get(name) == sha256(path) for name, path in source_paths.items()
    )
    checks["publication_hashes_exact"] = (
        report["sources"]["protocol"] == sha256(PROTOCOL)
        and report["sources"]["pair_rows"] == sha256(PAIRS)
        and report["sources"]["quotient_rows"] == sha256(QUOTIENT)
    )
    checks["row_counts_exact"] = (
        len(pair_rows) == 2520
        and len(quotient_rows) == 1440
        and report.get("pair_horizon_rows") == 2520
        and report.get("quotient_rows") == 1440
    )
    checks["json_numbers_finite"] = all(
        math.isfinite(row[key])
        for row in pair_rows
        for key in (
            "max_translation_difference_m", "max_rotation_difference_rad",
            "max_gripper_action_difference", "state_relative_rms",
            "state_relative_max", "contact_mismatch_fraction",
        )
    )

    parents = {
        row["parent_id"]: row
        for row in load_jsonl(source_paths["B2_FROZEN_PARENT_INVENTORY.jsonl"])
    }
    arrays = {}
    summary_files_opened = 0
    for path in sorted(FORMAL.rglob("trajectory.npz")):
        parent_id, arm_part, repeat_part, _ = path.relative_to(FORMAL).parts
        key = (parent_id, int(repeat_part.split("-")[1]), int(arm_part.split("-")[1]))
        with np.load(path, allow_pickle=False) as archive:
            arrays[key] = (
                np.asarray(archive["actions"], dtype=np.float64),
                np.asarray(archive["states"], dtype=np.float64),
                np.asarray(archive["target_contacts"], dtype=np.bool_),
            )
    checks["raw_coordinate_set_exact"] = set(arrays) == {
        (parent_id, repeat, arm)
        for parent_id in parents for repeat in range(3) for arm in range(8)
    }
    checks["branch_summaries_not_opened"] = summary_files_opened == 0 and report.get("branch_summary_files_opened") == 0

    raw_lookup = {}
    distances_exact = True
    for row in pair_rows:
        key_a = (row["parent_id"], row["repeat_id"], row["arm_a"])
        key_b = (row["parent_id"], row["repeat_id"], row["arm_b"])
        actions_a, states_a, contacts_a = arrays[key_a]
        actions_b, states_b, contacts_b = arrays[key_b]
        requested = None if row["horizon"] == "full" else int(row["horizon"][1:])
        common = min(len(actions_a), len(actions_b)) if requested is None else min(requested, len(actions_a), len(actions_b))
        available = len(actions_a) == len(actions_b) if requested is None else len(actions_a) >= requested and len(actions_b) >= requested
        action_delta = actions_a[:common] - actions_b[:common]
        denominator = np.maximum(1.0, np.maximum(np.abs(states_a[:common]), np.abs(states_b[:common])))
        state_delta = (states_a[:common] - states_b[:common]) / denominator
        expected = {
            "compared_steps": common,
            "horizon_available_both": bool(available),
            "trajectory_length_a": len(actions_a),
            "trajectory_length_b": len(actions_b),
            "length_difference_steps": abs(len(actions_a) - len(actions_b)),
            "max_translation_difference_m": float(np.max(np.linalg.norm(action_delta[:, :3], axis=1)) * protocol["action_to_physical_scale"]["translation_m_per_action_unit"]),
            "max_rotation_difference_rad": float(np.max(np.linalg.norm(action_delta[:, 3:6], axis=1)) * protocol["action_to_physical_scale"]["rotation_rad_per_action_unit"]),
            "max_gripper_action_difference": float(np.max(np.abs(action_delta[:, 6]))),
            "state_relative_rms": float(np.sqrt(np.mean(np.square(state_delta)))),
            "state_relative_max": float(np.max(np.abs(state_delta))),
            "contact_mismatch_fraction": float(np.mean(np.logical_xor(contacts_a[:common], contacts_b[:common]))),
        }
        for key, value in expected.items():
            if isinstance(value, float):
                distances_exact = distances_exact and close(row[key], value)
            else:
                distances_exact = distances_exact and row[key] == value
        raw_lookup[(row["parent_id"], row["repeat_id"], row["horizon"], row["arm_a"], row["arm_b"])] = row
    checks["all_2520_distances_independently_recomputed"] = distances_exact

    tolerance = next(item for item in protocol["tolerance_grid"] if item["label"] == "primary_physical")
    expected_primary = {}
    for parent_id in sorted(parents):
        for repeat in range(3):
            for horizon in [item["label"] for item in protocol["horizons"]]:
                edges = set()
                for first, second in itertools.combinations(protocol["candidate_only_arms"], 2):
                    row = raw_lookup[(parent_id, repeat, horizon, first, second)]
                    good = row["horizon_available_both"]
                    if horizon == "full":
                        good = good and row["length_difference_steps"] == 0
                    good = good and row["max_translation_difference_m"] <= tolerance["translation_m"]
                    good = good and row["max_rotation_difference_rad"] <= tolerance["rotation_rad"]
                    good = good and row["max_gripper_action_difference"] <= tolerance["gripper_action"]
                    good = good and row["state_relative_rms"] <= tolerance["state_relative_rms"]
                    good = good and row["contact_mismatch_fraction"] <= tolerance["contact_mismatch_fraction"]
                    if good:
                        edges.add((first, second))
                expected_primary[(parent_id, repeat, horizon)] = independent_complete_link(protocol["candidate_only_arms"], edges)
    published_primary = {
        (row["parent_id"], row["repeat_id"], row["horizon"]): row["classes"]
        for row in quotient_rows
        if row["tolerance"] == "primary_physical"
        and row["scope"] == "candidate_only"
        and row["cluster_rule"] == "deterministic_complete_link"
    }
    checks["primary_partitions_independently_recomputed"] = published_primary == expected_primary

    repeat_stable = all(
        len({json.dumps(expected_primary[(parent_id, repeat, horizon)]) for repeat in range(3)}) == 1
        for parent_id in parents for horizon in [item["label"] for item in protocol["horizons"]]
    )
    tasks_with_h003 = len({
        parents[parent_id]["task_id"] for parent_id in parents
        if len(expected_primary[(parent_id, 0, "h003")]) < 7
    })
    persistent_tasks = set()
    for task in {row["task_id"] for row in parents.values()}:
        task_parents = [parent_id for parent_id in parents if parents[parent_id]["task_id"] == task]
        if any(
            all(
                first == second or any(first in group and second in group for group in expected_primary[(parent_id, repeat, "h120")])
                for parent_id in task_parents for repeat in range(3)
            )
            for first, second in itertools.combinations(protocol["candidate_only_arms"], 2)
        ):
            persistent_tasks.add(task)
    if repeat_stable and len(persistent_tasks) >= 2:
        expected_route = "B4_O1_PERSISTENT_REALIZED_QUOTIENT_COLLAPSE_ACROSS_HORIZONS"
    elif repeat_stable and tasks_with_h003 >= 2 and len(persistent_tasks) < 2:
        expected_route = "B4_O1_TRANSIENT_PREFIX_COLLAPSE_POLICY_AMPLIFICATION"
    else:
        expected_route = "B4_O1_NO_ROBUST_MULTISCALE_QUOTIENT_SIGNAL"
    checks["route_independently_recomputed"] = (
        expected_route == report.get("status")
        and repeat_stable == report.get("repeat_partition_stable")
        and tasks_with_h003 == report.get("tasks_with_h003_collapse")
        and len(persistent_tasks) == report.get("tasks_with_h120_persistent_pair")
    )
    analyzer_text = ANALYZER.read_text()
    checks["outcome_blind_static_access_audit"] = (
        'rglob("branch_summary.json")' not in analyzer_text
        and "load_json(summary_path)" not in analyzer_text
        and report.get("outcome_values_read") == 0
        and report.get("forbidden_summary_fields_read") == []
    )
    checks["zero_new_execution"] = (
        report.get("new_branches") == 0
        and all(value == 0 for value in report["counters"].values())
        and report.get("formal_branches_reused_read_only") == 144
    )
    checks["no_temporary_publication_files"] = not any(path.is_file() for path in OUT.iterdir() if path.name.startswith("tmp"))

    passed = sum(bool(value) for value in checks.values())
    result = {
        "schema_version": "c3g_post_d1_b4_o1_independent_validation_v1",
        "status": "B4_O1_INDEPENDENT_VALIDATION_PASS" if passed == len(checks) else "B4_O1_INDEPENDENT_VALIDATION_FAIL",
        "imports_analysis_implementation": False,
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "independent_route": expected_route,
        "independent_tasks_with_h003_collapse": tasks_with_h003,
        "independent_tasks_with_h120_persistent_pair": len(persistent_tasks),
    }
    atomic(VALIDATION, result)
    print(json.dumps(result, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
