#!/usr/bin/env python3
"""Independent offline validator for the 54 B3 frozen parents."""

from __future__ import annotations

import argparse
import json
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from c3g.sim.libero_state import LiberoStateClosure
from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1"


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--parent-root", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    out = args.parent_root.resolve()
    inventory_path = out / "B3_FROZEN_PARENT_INVENTORY.jsonl"
    report_path = out / "B3_PARENT_GATE_REPORT.json"
    validation_path = out / "B3_PARENT_GATE_INDEPENDENT_VALIDATION.json"
    if validation_path.exists():
        raise SystemExit("B3_PARENT_VALIDATION_OUTPUT_NOT_FRESH")
    report = json.loads(report_path.read_text())
    rows = [json.loads(line) for line in inventory_path.read_text().splitlines() if line]
    closure_exact = True
    for row in rows:
        path = ROOT / row["closure_file"]
        if sha256_file(path) != row["closure_file_sha256"]:
            closure_exact = False
            continue
        with np.load(path, allow_pickle=False) as archive:
            payload = {key: np.asarray(archive[key]).copy() for key in archive.files}
        closure_exact = closure_exact and LiberoStateClosure.from_payload(payload).state_hash == row["closure_sha256"]
    task_counts = Counter(row["task_id"] for row in rows)
    cell_counts = Counter((row["task_id"], row["severity"], row["sign"]) for row in rows)
    checks = {
        "fifty_four_unique_parents": len(rows) == len({row["parent_id"] for row in rows}) == 54,
        "three_tasks_18_each": len(task_counts) == 3 and set(task_counts.values()) == {18},
        "severity_sign_cells_3_each": len(cell_counts) == 18 and set(cell_counts.values()) == {3},
        "episode_indices_1_to_18": all(sorted(row["episode_index"] for row in rows if row["task_id"] == task) == list(range(1, 19)) for task in task_counts),
        "closure_files_and_payload_hashes_exact": closure_exact,
        "passive_repeats_3x60": all(len(row["passive_repeats"]) == 3 and all(item["passive_steps"] == 60 for item in row["passive_repeats"]) for row in rows),
        "repeat_equality_exact": all(row["repeat_equality"] and len({item["trajectory_sha256"] for item in row["passive_repeats"]}) == 1 for row in rows),
        "drift_gate_recomputed": all(row["passive_stable"] and max(item["maximum_target_drift_m"] for item in row["passive_repeats"]) <= 0.002 for row in rows),
        "fresh_restore_three_layers_exact": all(row["fresh_restore_closure_exact"] and row["fresh_restore_observation_exact"] and row["fresh_restore_contact_exact"] for row in rows),
        "all_parent_gate_pass": all(row["parent_gate_pass"] for row in rows),
        "zero_provider_candidate_outcome": all(row["provider_request"] == row["candidate_execution"] == row["outcome_read"] == 0 for row in rows),
        "report_counts_exact": report["passed"] == report["total"] == 54 and report["simulator_reset"] == 108 and report["passive_validation_env_steps"] == 9720,
        "inventory_hash_exact": report["inventory_sha256"] == sha256_file(inventory_path),
        "formal_not_started_no_retry": report["formal_execution_started"] is False and report["automatic_retry"] is False,
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b3_parent_independent_validation_v1",
        "status": "B3_PARENT_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_1296_AUTHORIZED" if passed == len(checks) else "B3_PARENT_GATE_INDEPENDENT_VALIDATION_FAIL_FORMAL_BLOCKED",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
    }
    atomic(validation_path, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
