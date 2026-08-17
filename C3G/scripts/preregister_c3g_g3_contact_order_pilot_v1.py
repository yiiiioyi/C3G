#!/usr/bin/env python3
"""Freeze the outcome-blind G3-D CONTACT_ORDER pilot coordinates."""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_g3_contact_order_pilot/v1"
SPLIT = ROOT / "outputs/c3g_g3_contact_order_split/v1/G3_CONTACT_ORDER_SOURCE_HELDOUT_SPLIT_PREFLIGHT_V1.json"
SPLIT_VALIDATION = ROOT / "outputs/c3g_g3_contact_order_split/v1/G3_CONTACT_ORDER_SOURCE_HELDOUT_SPLIT_PREFLIGHT_V1_INDEPENDENT_VALIDATION.json"
GENERATOR = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_REPORT_V2.json"
GENERATOR_VALIDATION = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_INDEPENDENT_VALIDATION_V2.json"
TASK4_ROOT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v8/screened_parents"
TASK5_ROOT = ROOT / "outputs/f4_a1a_raw_success_collection/rollouts"
TASK5_PROTOCOL = ROOT / "protocols/F4_A1A_RAW_SUCCESS_COLLECTION_PROTOCOL.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def parent_row(parent_id: str, task_key: str, role: str, episode: int, seed: int, *, origin: str, closure: str | None, closure_hash: str | None, observation: str | None, observation_hash: str | None, source_row: int | None = None) -> dict:
    suite, task_text = task_key.split("/")
    task_id = int(task_text.replace("task", ""))
    row = {
        "parent_id": parent_id,
        "task_key": task_key,
        "suite": suite,
        "suite_task_index": task_id,
        "analysis_role": role,
        "episode_index": episode,
        "environment_seed": seed,
        "origin": origin,
        "source_row": source_row,
        "target_outcome_used_for_selection": False,
        "closure_file": closure,
        "closure_sha256": closure_hash,
        "observation_file": observation,
        "observation_sha256": observation_hash,
        "materialized": False,
    }
    row["parent_coordinate_sha256"] = sha256_json(row)
    return row


def main() -> int:
    if OUT.exists():
        raise SystemExit("G3D_PILOT_PROTOCOL_OUTPUT_NOT_FRESH")
    split = json.loads(SPLIT.read_text())
    split_validation = json.loads(SPLIT_VALIDATION.read_text())
    generator = json.loads(GENERATOR.read_text())
    generator_validation = json.loads(GENERATOR_VALIDATION.read_text())
    task5 = json.loads(TASK5_PROTOCOL.read_text())
    if split.get("status") != "G3_CONTACT_ORDER_SPLIT_PREFLIGHT_PASS_G3C_READY_NOT_EXECUTED":
        raise SystemExit("G3D_SPLIT_GATE_FAIL")
    if split_validation.get("status") != "PASS":
        raise SystemExit("G3D_SPLIT_VALIDATION_GATE_FAIL")
    if generator.get("status") != "G3C_V2_OUTCOME_BLIND_GENERATOR_AUDIT_PASS_G3D_READY_NOT_EXECUTED":
        raise SystemExit("G3D_GENERATOR_GATE_FAIL")
    if generator_validation.get("status") != "PASS":
        raise SystemExit("G3D_GENERATOR_VALIDATION_GATE_FAIL")

    task4_e29 = TASK4_ROOT / "OFG-PRIMARY-3-E29"
    task4_e21 = TASK4_ROOT / "OFG-PRIMARY-3-E21"
    task5_r0 = TASK5_ROOT / "row-00/repeat-0/decisions/decision-000"
    task5_r4 = TASK5_ROOT / "row-04/repeat-0/decisions/decision-000"
    parents = [
        parent_row("G3D-T4-P0", "libero_spatial_swap/task4", "SOURCE_SANITY", 29, 20261429, origin="frozen_ofg_base", closure=str((task4_e29 / "parent_closure.npz").relative_to(ROOT)), closure_hash=sha256_file(task4_e29 / "parent_closure.npz"), observation=str((task4_e29 / "parent_observation.bin").relative_to(ROOT)), observation_hash=sha256_file(task4_e29 / "parent_observation.bin")),
        parent_row("G3D-T4-P1", "libero_spatial_swap/task4", "SOURCE_SANITY", 21, 20261421, origin="frozen_ofg_base", closure=str((task4_e21 / "parent_closure.npz").relative_to(ROOT)), closure_hash=sha256_file(task4_e21 / "parent_closure.npz"), observation=str((task4_e21 / "parent_observation.bin").relative_to(ROOT)), observation_hash=sha256_file(task4_e21 / "parent_observation.bin")),
        parent_row("G3D-T5-P0", "libero_spatial_swap/task5", "SOURCE_SANITY", 0, 20261215, origin="frozen_f4_a1a_base", closure=str((task5_r0 / "closure_203_fields.npz").relative_to(ROOT)), closure_hash="c064bf59cf388ad5c51fcdf93e9c7167e84926038e25c3b47ac012e4ed6796b3", observation=str((task5_r0 / "observation_bytes.bin").relative_to(ROOT)), observation_hash="fd0e69af1a59183e87ce291cbfdc2c192cfeaf3ab5f9d348340f091429cf1a97", source_row=0),
        parent_row("G3D-T5-P1", "libero_spatial_swap/task5", "SOURCE_SANITY", 4, 20261219, origin="frozen_f4_a1a_base", closure=str((task5_r4 / "closure_203_fields.npz").relative_to(ROOT)), closure_hash="905e1a9951fc250382b260823216d2bc4d1576c47ed52f65cdf2c97a39858ebb", observation=str((task5_r4 / "observation_bytes.bin").relative_to(ROOT)), observation_hash="9abd46a9704ad365e8a5282bd19c5397b1da62cb2509d45732dcbce4fca501c5", source_row=4),
        parent_row("G3D-T6-P0", "libero_spatial_swap/task6", "PRIMARY_HELDOUT", 0, 20266060, origin="canonical_reset", closure=None, closure_hash=None, observation=None, observation_hash=None),
        parent_row("G3D-T6-P1", "libero_spatial_swap/task6", "PRIMARY_HELDOUT", 1, 20266061, origin="canonical_reset", closure=None, closure_hash=None, observation=None, observation_hash=None),
    ]
    arms = [
        {"arm_index": 0, "arm_id": "BASE", "role": "baseline", "deployable": True},
        {"arm_index": 1, "arm_id": "SOURCE_TEMPLATE_TASK4", "role": "source_template", "deployable": True},
        {"arm_index": 2, "arm_id": "SOURCE_TEMPLATE_TASK5", "role": "source_template", "deployable": True},
        {"arm_index": 3, "arm_id": "GEOMETRY_NOMINAL", "role": "geometry_only", "deployable": True},
        {"arm_index": 4, "arm_id": "GEOMETRY_LATERAL_NEG", "role": "geometry_only", "deployable": True},
        {"arm_index": 5, "arm_id": "SHUFFLED_BLIND_SOURCE", "role": "negative_control", "deployable": False},
        {"arm_index": 6, "arm_id": "ABSTAIN_TO_BASE", "role": "abstain", "deployable": True},
        {"arm_index": 7, "arm_id": "ORACLE_AT_K", "role": "analysis_only_upper_bound", "deployable": False, "execution": "analysis_only"},
    ]
    order = []
    index = 0
    for task_key in ("libero_spatial_swap/task4", "libero_spatial_swap/task5", "libero_spatial_swap/task6"):
        for parent in [row for row in parents if row["task_key"] == task_key]:
            for arm in arms:
                for repeat in range(3):
                    coordinate = {"execution_index": index, "task_key": task_key, "parent_id": parent["parent_id"], "arm_index": arm["arm_index"], "arm_id": arm["arm_id"], "repeat_id": repeat, "analysis_only": arm.get("execution") == "analysis_only"}
                    coordinate["coordinate_sha256"] = sha256_json(coordinate)
                    order.append(coordinate)
                    index += 1
    protocol = {
        "schema_version": "c3g_g3_contact_order_pilot_protocol_v1",
        "status": "G3D_OUTCOME_BLIND_PILOT_PREFLIGHT_PROTOCOL_FROZEN_PARENT_MATERIALIZATION_PENDING",
        "class_id": "CONTACT_ORDER",
        "tasks": {"source": ["libero_spatial_swap/task4", "libero_spatial_swap/task5"], "primary_heldout": "libero_spatial_swap/task6", "confirmatory_heldout": "libero_spatial_swap/task7"},
        "parents_per_task": 2,
        "repeats_per_branch": 3,
        "registered_workload": {"arithmetic": "3 x 2 x 8 x 3", "coordinates": 144, "physical_rollout_coordinates": 126, "analysis_only_oracle_coordinates": 18},
        "branch_order": "task_key -> parent order -> arm order -> repeat_id",
        "arms": arms,
        "oracle_policy": "ORACLE_AT_K is analysis-only upper bound; no simulator Candidate rollout, provider request, or deployable selection may use it.",
        "selection_freeze": {"outcome_blind": True, "frozen_before_target_outcome": True, "selection_map": {"primary_metric": "terminal_success", "source_template_arms": ["SOURCE_TEMPLATE_TASK4", "SOURCE_TEMPLATE_TASK5"], "geometry_control_arms": ["GEOMETRY_NOMINAL", "GEOMETRY_LATERAL_NEG"], "negative_control": "SHUFFLED_BLIND_SOURCE", "fallback": "ABSTAIN_TO_BASE"}, "thresholds": {"primary_heldout_gain_strictly_positive": True, "source_template_beats_matched_geometry": True, "shuffled_control_gain_nonpositive": True, "harm_rate_max": 0.16666666666666666, "abstention_rate_max": 0.8333333333333334}},
        "metrics": ["rescue", "harm", "tie", "coverage", "abstention", "terminal_success", "realized_k_eff", "semantic_witness_rate", "ranking_stability", "action_hash", "state_hash", "contact_hash"],
        "forbidden": ["target_outcome_guided_order", "target_outcome_guided_parent_or_arm_mutation", "provider_request_before_authorized_run", "oracle_candidate_execution", "automatic_retry", "threshold_change"],
        "source_artifacts": {"split": str(SPLIT.relative_to(ROOT)), "split_sha256": sha256_file(SPLIT), "generator_report": str(GENERATOR.relative_to(ROOT)), "generator_report_sha256": sha256_file(GENERATOR), "task5_protocol": str(TASK5_PROTOCOL.relative_to(ROOT)), "task5_protocol_sha256": sha256_file(TASK5_PROTOCOL)},
        "execution_boundary": {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False},
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    OUT.mkdir(parents=True)
    atomic_json(OUT / "G3_CONTACT_ORDER_PILOT_PROTOCOL_V1.json", protocol)
    with (OUT / "G3_CONTACT_ORDER_PILOT_PLANNED_PARENT_INVENTORY_V1.jsonl").open("w") as handle:
        for row in parents:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    with (OUT / "G3_CONTACT_ORDER_PILOT_EXECUTION_ORDER_V1.jsonl").open("w") as handle:
        for row in order:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    atomic_json(OUT / "G3_CONTACT_ORDER_PILOT_PREREGISTRATION_STATUS_V1.json", {"schema_version": "c3g_g3_contact_order_pilot_preregistration_status_v1", "status": "G3D_PROTOCOL_FROZEN_PARENT_MATERIALIZATION_PENDING", "parents": 6, "registered_coordinates": 144, "physical_rollout_coordinates": 126, "analysis_only_oracle_coordinates": 18, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False})
    print(json.dumps({"status": protocol["status"], "protocol": str((OUT / "G3_CONTACT_ORDER_PILOT_PROTOCOL_V1.json").relative_to(ROOT)), "coordinates": len(order)}, sort_keys=True))


if __name__ == "__main__":
    raise SystemExit(main())
