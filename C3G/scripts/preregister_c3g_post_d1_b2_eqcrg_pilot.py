#!/usr/bin/env python3
"""Freeze B2 EQCRG falsification pilot and outcome-blind parent coordinates."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
B0 = ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_position_runtime_preflight_v1/B0_RUNTIME_INDEPENDENT_VALIDATION.json"
G1 = ROOT / "outputs/c3g_post_d1_staged_research_v1/g1_eqcrg_runtime_witness_v1/G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json"
STATIC = ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_b1_static_identity_v1/B0_STATIC_TASK_IDENTITY_AUDIT.json"
DESIGN = ROOT / "outputs/c3g_post_d1_staged_research_v1/b1_g1_executable_contract_v1/G1_EQCRG_V2_FROZEN_DESIGN.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jhash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("B2_PROTOCOL_OUTPUT_NOT_FRESH")
    b0, g1, static = (json.loads(path.read_text()) for path in (B0, G1, STATIC))
    if b0.get("status") != "B0_POSITION_V2_RUNTIME_INDEPENDENT_VALIDATION_PASS":
        raise SystemExit("B2_B0_GATE_FAIL")
    if g1.get("status") != "G1_EQCRG_RUNTIME_WITNESS_INDEPENDENT_VALIDATION_PASS":
        raise SystemExit("B2_G1_GATE_FAIL")
    parents = []
    for task_index, task in enumerate(static["outcome_blind_position_v2_reselection"]):
        for sign_index, sign in enumerate((-1, 1)):
            row = {
                "parent_id": f"B2P-{task_index}-{sign_index}",
                "task_id": task["task_id"],
                "suite": task["suite"],
                "suite_task_index": task["suite_task_index"],
                "episode_index": 0,
                "environment_seed": 20260802 + task_index * 10 + sign_index,
                "target_object": task["target_object"],
                "perturbation_family": "target_object_translation",
                "translation_xyz_m": [0.02 * sign, 0.0, 0.0],
                "selection_uses_outcome": False,
                "materialized": False,
            }
            row["coordinate_sha256"] = jhash(row)
            parents.append(row)
    order = []
    index = 0
    for parent in parents:
        for arm in range(8):
            for repeat in range(3):
                row = {"execution_index": index, "parent_id": parent["parent_id"], "arm_id": arm, "repeat_id": repeat}
                row["coordinate_sha256"] = jhash(row)
                order.append(row)
                index += 1
    protocol = {
        "schema_version": "c3g_post_d1_b2_eqcrg_pilot_protocol_v1",
        "status": "B2_EQCRG_144_PROTOCOL_FROZEN_PARENT_MATERIALIZATION_AUTHORIZED",
        "design": "3 tasks x 2 outcome-blind parents x 8 arms x 3 repeats",
        "formal_workload": 144,
        "arms": {"0": "Base frozen pi0.5", **{str(i + 1): name for i, name in enumerate(("EQ_NOMINAL", "EQ_DEPTH_NEG", "EQ_DEPTH_POS", "EQ_YAW_NEG", "EQ_YAW_POS", "EQ_LATERAL_NEG", "EQ_LATERAL_POS"))}},
        "primary_questions": [
            "Does declared K=8 remain realized K_eff=8 after full intervention and handoff?",
            "Are all semantic operators consumed across three tasks?",
            "Does strongest fixed arm ranking change by task?",
        ],
        "parent_gate": {"passive_steps": 60, "repeats": 3, "maximum_target_drift_m": 0.002, "fresh_restore_exact": True},
        "formal_execution_requires_parent_gate_6_of_6": True,
        "reuse": 0,
        "automatic_retry": False,
        "forbidden": ["outcome_guided_parent_selection", "outcome_guided_arm_mutation", "threshold_change", "automatic_retry", "Calibration", "Locked", "Selector_training"],
        "source_sha256": {path.name: digest(path) for path in (B0, G1, STATIC, DESIGN)},
    }
    protocol["protocol_sha256"] = jhash(protocol)
    OUT.mkdir(parents=True)
    atomic(OUT / "B2_PROTOCOL.json", protocol)
    with (OUT / "B2_PLANNED_PARENT_INVENTORY.jsonl").open("w") as handle:
        for row in parents:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    with (OUT / "B2_EXECUTION_ORDER.jsonl").open("w") as handle:
        for row in order:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    status = {
        "schema_version": "c3g_post_d1_b2_preregistration_status_v1",
        "status": "B2_EQCRG_PROTOCOL_READY_PARENT_GATE_NOT_RUN",
        "parents": 6,
        "formal_coordinates": 144,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
    }
    atomic(OUT / "B2_PREREGISTRATION_STATUS.json", status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
