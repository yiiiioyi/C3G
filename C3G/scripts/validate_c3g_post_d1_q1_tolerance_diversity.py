#!/usr/bin/env python3
"""Independent Q1 validator; does not import the Q1 auditor."""

from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs" / "c3g_post_d1_staged_research_v1"
Q1 = POST / "q1_tolerance_diversity_v1"
PROTOCOL = Q1 / "Q1_TOLERANCE_DIVERSITY_PROTOCOL.json"
G1 = POST / "g1_eqcrg_runtime_witness_v1" / "G1_RUNTIME_WITNESS_REPORT.json"
REPORT = Q1 / "Q1_TOLERANCE_DIVERSITY_REPORT.json"
PAIRS = Q1 / "Q1_PAIRWISE_DISTANCES.jsonl"
VALIDATION = Q1 / "Q1_TOLERANCE_DIVERSITY_INDEPENDENT_VALIDATION.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    p, g, r = json.loads(PROTOCOL.read_text()), json.loads(G1.read_text()), json.loads(REPORT.read_text())
    published = [json.loads(line) for line in PAIRS.read_text().splitlines() if line]
    recomputed = []
    for task in sorted({row["task_id"] for row in g["rows"]}):
        task_rows = {row["class_id"]: row for row in g["rows"] if row["task_id"] == task}
        for first, second in itertools.combinations(sorted(task_rows), 2):
            a, b = np.asarray(task_rows[first]["action_prefix"], dtype=np.float64), np.asarray(task_rows[second]["action_prefix"], dtype=np.float64)
            td = np.linalg.norm((a[:, :3] - b[:, :3]) * 0.05, axis=1)
            rd = np.linalg.norm((a[:, 3:6] - b[:, 3:6]) * 0.5, axis=1)
            recomputed.append((task, first, second, float(td.max()), float(rd.max()), bool(np.array_equal(a[:, 6], b[:, 6]))))
    published_tuples = [(x["task_id"], x["class_a"], x["class_b"], x["max_translation_command_difference_m"], x["max_rotation_command_difference_rad"], x["gripper_sequence_exact"]) for x in published]
    primary = next(x for x in p["tolerance_grid"] if x["label"] == "primary_physical")
    k_values = {}
    for task in sorted({x[0] for x in recomputed}):
        nodes = sorted({x[1] for x in recomputed if x[0] == task} | {x[2] for x in recomputed if x[0] == task})
        parent = {x: x for x in nodes}
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]; x = parent[x]
            return x
        for _, a, b, td, rd, grip in [x for x in recomputed if x[0] == task]:
            if grip and td <= primary["translation_m"] and rd <= primary["rotation_rad"]:
                fa, fb = find(a), find(b)
                if fa != fb: parent[max(fa, fb)] = min(fa, fb)
        k_values[task] = len({find(x) for x in nodes})
    checks = {
        "source_hash_exact": p["sources"][G1.name] == digest(G1),
        "coordinates_3x21": len(recomputed) == len(published) == 63,
        "pair_distances_exact": published_tuples == recomputed,
        "primary_tolerance_frozen": primary == {"label": "primary_physical", "translation_m": 0.0005, "rotation_rad": 0.008726646259971648},
        "primary_k_eff_exact": r["primary_k_eff_by_task"] == k_values,
        "route_exact": r["status"] == ("Q1_PHYSICAL_TOLERANCE_DIVERSITY_PASS_7_OF_7_ALL_TASKS" if all(x == 7 for x in k_values.values()) else "Q1_PHYSICAL_TOLERANCE_DIVERSITY_CAUTION_REDUCED_CLASSES" if min(k_values.values()) >= 5 else "Q1_PHYSICAL_TOLERANCE_DIVERSITY_FAIL_EXACT_HASH_OVERSTATES_DIVERSITY"),
        "pair_file_hash_exact": r["sources"]["pair_rows"] == digest(PAIRS),
        "zero_runtime_and_partial_outcome": all(value == 0 for value in r["counters"].values()),
        "limitations_preserved": r["limitations"] == p["limitations"],
    }
    value = {"schema_version": "c3g_post_d1_q1_tolerance_diversity_independent_validation_v1", "status": "Q1_TOLERANCE_DIVERSITY_INDEPENDENT_VALIDATION_PASS" if all(checks.values()) else "Q1_TOLERANCE_DIVERSITY_INDEPENDENT_VALIDATION_FAIL", "checks": checks, "passed": sum(checks.values()), "total": len(checks), "imports_auditor": False}
    VALIDATION.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": value["status"], "passed": value["passed"], "total": value["total"]}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
