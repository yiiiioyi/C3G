#!/usr/bin/env python3
"""Execute T4 final 18x3x60 passive validation for repaired V3 parents."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json
from scripts.run_c3g_p1_t4_d4_bounded_bisection import run_probe
from scripts.run_c3g_p1_t4_dynamic_stability_preflight import (
    atomic_json,
    atomic_jsonl,
    jsonl,
)


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
T0 = P1 / "P1_T4_D4_T4_EXECUTION_T0.json"
T0_VALIDATION = P1 / "P1_T4_D4_T4_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
OUTPUT = P1 / "p1_t4_d4_t4_final_validation_v1"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T4_OUTPUT_NOT_FRESH")
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise SystemExit("P1_T4_D4_T4_CPU_GUARD_FAIL")
    t0 = json.loads(T0.read_text())
    validation = json.loads(T0_VALIDATION.read_text())
    if (
        t0["status"] != "P1_T4_D4_T4_EXECUTION_LOCKED_NOT_RUN"
        or validation["status"] != "PASS"
    ):
        raise SystemExit("P1_T4_D4_T4_AUTHORITY_INVALID")
    if t0["source_sha256"]["t4_runner"] != sha256_file(Path(__file__)):
        raise SystemExit("P1_T4_D4_T4_RUNNER_HASH_DRIFT")
    inventory = jsonl(INVENTORY)
    if [row["pilot_parent_id"] for row in inventory] != [
        f"P1D4R-{index:02d}" for index in range(18)
    ]:
        raise SystemExit("P1_T4_D4_T4_PARENT_ID_DRIFT")
    gate_protocol = {
        "execution": {"passive_hold_steps": 60},
        "parent_pass_gates": t0["physical_gates"],
    }
    action = np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float64)
    chunk = ActionChunk(
        action.reshape(1, 7),
        horizon=1,
        action_dim=7,
        action_space="eef_delta",
        normalization_id="c3g_passive_hold_v1",
    )
    base_protocol = json.loads(
        (ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json").read_text()
    )
    OUTPUT.mkdir(parents=True)
    summaries = []
    for parent in inventory:
        parent_id = parent["pilot_parent_id"]
        summary = run_probe(
            parent=parent,
            magnitude=float(parent["magnitude_m"]),
            probe_id=parent_id,
            output_dir=OUTPUT / "parents" / parent_id,
            base_protocol=base_protocol,
            chunk=chunk,
            action=action,
            gate_protocol=gate_protocol,
        )
        summaries.append(summary)
        print(
            json.dumps(
                {
                    "parent": parent_id,
                    "source_parent": parent["source_parent_id"],
                    "status": summary["status"],
                }
            ),
            flush=True,
        )
    summaries_path = OUTPUT / "P1_T4_D4_T4_PARENT_SUMMARIES.jsonl"
    atomic_jsonl(summaries_path, summaries)
    stable = sum(row["pass"] for row in summaries)
    route = (
        "P1_PERTURBATION_RANGE_FROZEN"
        if stable == 18
        else "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED"
    )
    report = {
        "schema_version": "c3g_p1_t4_d4_t4_final_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T4",
            "mode": "run",
            "verification_status": "EXECUTED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": route,
        "parents": 18,
        "dynamically_stable": stable,
        "dynamically_unstable": 18 - stable,
        "unstable_parent_ids": [
            row["probe_id"] for row in summaries if not row["pass"]
        ],
        "all_repeat_sequence_hashes_exact": all(
            row["repeat_sequence_hashes_exact"] for row in summaries
        ),
        "simulator_resets": 18,
        "env_steps": sum(row["env_steps"] for row in summaries),
        "provider_requests": 0,
        "candidate_execution": 0,
        "candidate_outcome_reads": 0,
        "k8_outcome_reads": 0,
        "formal_k8_execution": 0,
        "formal_k8_started": False,
        "automatic_retry": False,
        "inventory_sha256": sha256_file(INVENTORY),
        "parent_summaries_sha256": sha256_file(summaries_path),
        "source_sha256": {
            "t0": sha256_file(T0),
            "t0_validation": sha256_file(T0_VALIDATION),
            "t3_validation": sha256_file(
                P1
                / "p1_t4_d4_t3_bounded_bisection_v1"
                / "P1_T4_D4_T3_INDEPENDENT_VALIDATION.json"
            ),
            "inventory": sha256_file(INVENTORY),
            "t4_runner": sha256_file(Path(__file__)),
            "passive_execution_helper": sha256_file(
                ROOT / "scripts/run_c3g_p1_t4_d4_bounded_bisection.py"
            ),
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(OUTPUT / "P1_T4_D4_T4_FINAL_REPORT.json", report)
    print(json.dumps({"status": route, "stable": f"{stable}/18"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
