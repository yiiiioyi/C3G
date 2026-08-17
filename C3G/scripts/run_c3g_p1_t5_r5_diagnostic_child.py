#!/usr/bin/env python3
"""Diagnostic-only child used by the repaired formal supervisor path."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_perturbation import PerturbationSpec, build_perturbed_adapter
from c3g.experiments.c3g_p1_t5_exact_vector import (
    load_frozen_exact_perturbation_vector,
    validate_runtime_vector,
)
from c3g.experiments.c3g_p1_t5_r5_runtime import runtime_identity
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R5 = P1 / "p1_t5_r5_runtime_recovery_v1"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
EXPECTED_TASK = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def adapter_for(item: dict):
    frozen = load_frozen_exact_perturbation_vector(
        item["pilot_parent_id"], expected_magnitude_m=float(item["magnitude_m"])
    )
    validate_runtime_vector(item["pilot_parent_id"], frozen.vector)
    spec = PerturbationSpec(
        perturbation_type=item["perturbation_type"],
        translation_xyz_m=tuple(float(value) for value in frozen.vector),
    )
    protocol = json.loads(
        (ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json").read_text()
    )
    return build_perturbed_adapter(
        root=ROOT,
        base_protocol=protocol,
        init_row=int(item["canonical_row"]),
        spec=spec,
    ), frozen


def check_parent(item: dict) -> dict:
    adapter, frozen = adapter_for(item)
    try:
        observation = adapter.reset()
        snapshot = adapter.save_state()
        observation_sha = hashlib.sha256(
            stable_observation_bytes(observation)
        ).hexdigest()
        runtime = adapter._runtime_termination_state()
        finite = all(np.isfinite(np.asarray(value)).all() for value in observation.values())
        row = {
            "parent_id": item["pilot_parent_id"],
            "exact_vector_sha256": frozen.vector_sha256,
            "closure_sha256": snapshot.state_hash,
            "expected_closure_sha256": frozen.expected_parent_closure_sha256,
            "observation_sha256": observation_sha,
            "expected_observation_sha256": frozen.expected_parent_observation_sha256,
            "task_identity_sha256": adapter.task_definition.identity["identity_sha256"],
            "environment_timestep": int(runtime["environment_step"]),
            "non_terminal": not adapter._episode_done and not bool(runtime["internal_done"]),
            "finite_observation": finite,
            "candidate_execution": 0,
            "provider_inference": 0,
            "continuation_steps": 0,
            "outcomes_read": 0,
        }
        row["pass"] = (
            row["closure_sha256"] == row["expected_closure_sha256"]
            and row["observation_sha256"] == row["expected_observation_sha256"]
            and row["task_identity_sha256"] == EXPECTED_TASK
            and row["non_terminal"]
            and row["finite_observation"]
        )
        row["row_sha256"] = sha256_json(row)
        return row
    finally:
        adapter.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("import", "smoke", "reconstruct"), required=True)
    args = parser.parse_args()
    identity = runtime_identity(import_modules=True)
    if args.mode == "import":
        report = {
            "schema_version": "c3g_p1_t5_r5_import_contract_v1",
            "status": "P1_T5_R5_FORMAL_CHILD_IMPORT_PASS",
            "runtime_identity": identity,
            "registered_task_identity_sha256": EXPECTED_TASK,
            "formal_branches": 0,
            "candidate_execution": 0,
            "provider_inference": 0,
            "outcomes_read": 0,
        }
        report["report_sha256"] = sha256_json(report)
        atomic_json(R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json", report)
        return 0

    inventory = [
        json.loads(line) for line in INVENTORY.read_text().splitlines() if line.strip()
    ]
    if args.mode == "smoke":
        row = check_parent(sorted(inventory, key=lambda value: value["pilot_parent_id"])[0])
        report = {
            "schema_version": "c3g_p1_t5_r5_one_reset_smoke_v1",
            "status": "P1_T5_R5_ONE_RESET_SMOKE_PASS" if row["pass"] else "FAIL",
            "runtime_identity": identity,
            "parent_probe": row,
            "simulator_instances": 1,
            "reset_calls": 1,
            "formal_branches": 0,
            "candidate_execution": 0,
            "provider_inference": 0,
            "env_step_after_reset": 0,
            "outcomes_read": 0,
            "automatic_retry": 0,
        }
        report["report_sha256"] = sha256_json(report)
        atomic_json(R5 / "P1_T5_R5_ONE_RESET_SMOKE_REPORT.json", report)
        if not row["pass"]:
            raise SystemExit("P1_T5_R5_ONE_RESET_SMOKE_FAIL")
        return 0

    rows = []
    parent_dir = R5 / "reconstruction_parents"
    parent_dir.mkdir(parents=True, exist_ok=False)
    for item in sorted(inventory, key=lambda value: value["pilot_parent_id"]):
        row = check_parent(item)
        atomic_json(parent_dir / f"{item['pilot_parent_id']}.json", row)
        rows.append(row)
        print(json.dumps({"parent_id": row["parent_id"], "pass": row["pass"]}), flush=True)
        if not row["pass"]:
            raise SystemExit(f"P1_T5_R5_RECONSTRUCTION_FAIL:{row['parent_id']}")
    report = {
        "schema_version": "c3g_p1_t5_r5_reconstruction_v1",
        "status": "P1_T5_R5_18_PARENT_RECONSTRUCTION_PASS",
        "runtime_identity": identity,
        "parents": 18,
        "parents_passed": sum(row["pass"] for row in rows),
        "parent_report_sha256": {
            row["parent_id"]: sha256_file(parent_dir / f"{row['parent_id']}.json")
            for row in rows
        },
        "simulator_instances": 18,
        "formal_branches": 0,
        "candidate_execution": 0,
        "provider_inference": 0,
        "continuation_steps": 0,
        "terminal_rollout_steps": 0,
        "outcomes_read": 0,
        "automatic_retry": 0,
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(R5 / "P1_T5_R5_18_PARENT_RECONSTRUCTION_REPORT.json", report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

