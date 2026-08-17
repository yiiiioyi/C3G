#!/usr/bin/env python3
"""Independent offline validator for the six B2 frozen parents."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from c3g.sim.libero_state import LiberoStateClosure
from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"


def main() -> int:
    inventory_path = OUT / "B2_FROZEN_PARENT_INVENTORY.jsonl"
    report = json.loads((OUT / "B2_PARENT_GATE_REPORT.json").read_text())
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
    coordinates = {(row["task_id"], tuple(row["translation_xyz_m"])) for row in rows}
    checks = {
        "six_unique_task_sign_parents": len(rows) == len(coordinates) == 6,
        "two_parents_per_task": sorted(sum(row["task_id"] == task for row in rows) for task in {row["task_id"] for row in rows}) == [2, 2, 2],
        "closure_files_and_payload_hashes_exact": closure_exact,
        "passive_repeats_3x60": all(len(row["passive_repeats"]) == 3 and all(item["passive_steps"] == 60 for item in row["passive_repeats"]) for row in rows),
        "repeat_equality_exact": all(row["repeat_equality"] and len({item["trajectory_sha256"] for item in row["passive_repeats"]}) == 1 for row in rows),
        "drift_gate_recomputed": all(row["passive_stable"] and max(item["maximum_target_drift_m"] for item in row["passive_repeats"]) <= 0.002 for row in rows),
        "fresh_restore_three_layers_exact": all(row["fresh_restore_closure_exact"] and row["fresh_restore_observation_exact"] and row["fresh_restore_contact_exact"] for row in rows),
        "all_parent_gate_pass": all(row["parent_gate_pass"] for row in rows),
        "zero_provider_candidate_outcome": all(row["provider_request"] == row["candidate_execution"] == row["outcome_read"] == 0 for row in rows),
        "report_counts_exact": report["passed"] == report["total"] == 6 and report["simulator_reset"] == 12 and report["passive_validation_env_steps"] == 1080,
        "inventory_hash_exact": report["inventory_sha256"] == sha256_file(inventory_path),
        "formal_not_started_no_retry": report["formal_execution_started"] is False and report["automatic_retry"] is False,
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b2_parent_independent_validation_v1",
        "status": "B2_PARENT_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_144_AUTHORIZED" if passed else "B2_PARENT_GATE_INDEPENDENT_VALIDATION_FAIL_FORMAL_BLOCKED",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
    }
    target = OUT / "B2_PARENT_GATE_INDEPENDENT_VALIDATION.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
