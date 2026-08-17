#!/usr/bin/env python3
"""Freeze narrowed-primary B3 while preserving the authorized 1296-branch K8 design."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs" / "c3g_post_d1_staged_research_v1"
OUT = POST / "b3_narrowed_confirmatory_v1"
STATIC = POST / "b0_b1_static_identity_v1" / "B0_STATIC_TASK_IDENTITY_AUDIT.json"
SOURCES = {
    "C3G_POST_D1_STAGED_AUTONOMOUS_AUTHORIZATION.md": ROOT / "C3G_POST_D1_STAGED_AUTONOMOUS_AUTHORIZATION.md",
    "C3G_POST_D1_EXPERIMENT_TASK_TREE.md": ROOT / "C3G_POST_D1_EXPERIMENT_TASK_TREE.md",
    "B2_SCIENTIFIC_ROUTE.json": POST / "b2_eqcrg_pilot_v1/recovery_v2/B2_SCIENTIFIC_ROUTE.json",
    "B2_FROZEN_METRICS.json": POST / "b2_eqcrg_pilot_v1/recovery_v2/B2_FROZEN_METRICS.json",
    "B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION.json": POST / "b2_eqcrg_pilot_v1/recovery_v2/B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION.json",
    "Q2_B3_POWER_REPORT.json": POST / "q2_b3_power_v1/Q2_B3_POWER_REPORT.json",
    "Q2_B3_POWER_INDEPENDENT_VALIDATION.json": POST / "q2_b3_power_v1/Q2_B3_POWER_INDEPENDENT_VALIDATION.json",
    "B0_RUNTIME_INDEPENDENT_VALIDATION.json": POST / "b0_position_runtime_preflight_v1/B0_RUNTIME_INDEPENDENT_VALIDATION.json",
    "G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json": POST / "g1_eqcrg_runtime_witness_v1/G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json",
    "G1_EQCRG_V2_FROZEN_DESIGN.json": POST / "b1_g1_executable_contract_v1/G1_EQCRG_V2_FROZEN_DESIGN.json",
    "B0_STATIC_TASK_IDENTITY_AUDIT.json": STATIC,
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jhash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("B3_PROTOCOL_OUTPUT_NOT_FRESH")
    for path in SOURCES.values():
        if not path.is_file():
            raise SystemExit(f"B3_SOURCE_MISSING:{path}")
    route = json.loads(SOURCES["B2_SCIENTIFIC_ROUTE.json"].read_text())
    route_validation = json.loads(SOURCES["B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION.json"].read_text())
    power = json.loads(SOURCES["Q2_B3_POWER_REPORT.json"].read_text())
    power_validation = json.loads(SOURCES["Q2_B3_POWER_INDEPENDENT_VALIDATION.json"].read_text())
    b0 = json.loads(SOURCES["B0_RUNTIME_INDEPENDENT_VALIDATION.json"].read_text())
    g1 = json.loads(SOURCES["G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json"].read_text())
    if route.get("status") != "B2_CROSS_TASK_AUDIT_SIGNAL_PRESENT_B3_PROTOCOL_AUTHORIZED_NOT_RUN":
        raise SystemExit("B3_B2_ROUTE_NOT_AUTHORIZED")
    if route_validation.get("status") != "B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION_PASS":
        raise SystemExit("B3_B2_ROUTE_VALIDATION_NOT_PASS")
    if power.get("frozen_n18_assessment") != "UNDERPOWERED_ACROSS_REGISTERED_EFFECT_GRID":
        raise SystemExit("B3_Q2_POWER_EVIDENCE_UNEXPECTED")
    if power_validation.get("status") != "Q2_B3_POWER_INDEPENDENT_VALIDATION_PASS":
        raise SystemExit("B3_Q2_POWER_VALIDATION_NOT_PASS")
    if b0.get("status") != "B0_POSITION_V2_RUNTIME_INDEPENDENT_VALIDATION_PASS":
        raise SystemExit("B3_B0_NOT_PASS")
    if g1.get("status") != "G1_EQCRG_RUNTIME_WITNESS_INDEPENDENT_VALIDATION_PASS":
        raise SystemExit("B3_G1_NOT_PASS")

    static = json.loads(STATIC.read_text())
    tasks = static["outcome_blind_position_v2_reselection"]
    if len(tasks) != 3:
        raise SystemExit("B3_TASK_COUNT_NOT_THREE")
    magnitudes = {"mild": 0.005, "medium": 0.0125, "severe": 0.02}
    parents = []
    for task_index, task in enumerate(tasks):
        local_index = 0
        for geometry_block in range(3):
            for severity in ("mild", "medium", "severe"):
                for sign in (-1, 1):
                    episode_index = 1 + geometry_block * 6 + (0 if severity == "mild" else 2 if severity == "medium" else 4) + (0 if sign < 0 else 1)
                    row = {
                        "parent_id": f"B3P-{task_index}-{local_index:02d}",
                        "task_id": task["task_id"],
                        "suite": task["suite"],
                        "suite_task_index": task["suite_task_index"],
                        "episode_index": episode_index,
                        "environment_seed": 20260830 + task_index * 100 + local_index,
                        "target_object": task["target_object"],
                        "perturbation_family": "target_object_translation_x",
                        "severity": severity,
                        "sign": sign,
                        "geometry_block": geometry_block,
                        "translation_xyz_m": [sign * magnitudes[severity], 0.0, 0.0],
                        "selection_uses_b2_outcome": False,
                        "selection_uses_candidate_outcome": False,
                        "b2_parent_reuse": False,
                        "materialized": False,
                    }
                    row["coordinate_sha256"] = jhash(row)
                    parents.append(row)
                    local_index += 1
    if len(parents) != 54 or len({row["parent_id"] for row in parents}) != 54:
        raise SystemExit("B3_PARENT_PLAN_NOT_54_UNIQUE")

    order = []
    execution_index = 0
    for parent in parents:
        for arm in range(8):
            for repeat in range(3):
                row = {
                    "execution_index": execution_index,
                    "parent_id": parent["parent_id"],
                    "arm_id": arm,
                    "repeat_id": repeat,
                }
                row["coordinate_sha256"] = jhash(row)
                order.append(row)
                execution_index += 1
    if len(order) != 1296:
        raise SystemExit("B3_ORDER_NOT_1296")

    protocol = {
        "schema_version": "c3g_post_d1_b3_narrowed_confirmatory_protocol_v1",
        "status": "B3_NARROWED_PRIMARY_PROTOCOL_FROZEN_PARENT_GATE_AUTHORIZED",
        "authorization_basis": "Stage B2 PASS authorizes B3 preparation and one 3x18x8x3 formal execution; scientific multiplicity is narrowed without changing workload, arms or runner semantics",
        "design": "3 tasks x 18 fresh outcome-blind parents x 8 frozen arms x 3 repeats",
        "formal_workload": 1296,
        "parents": 54,
        "tasks": 3,
        "parents_per_task": 18,
        "formal_k": 8,
        "arms": {
            "0": "Base frozen pi0.5 continuation",
            "1": "EQ_NOMINAL",
            "2": "EQ_DEPTH_NEG",
            "3": "EQ_DEPTH_POS",
            "4": "EQ_YAW_NEG",
            "5": "EQ_YAW_POS",
            "6": "EQ_LATERAL_NEG",
            "7": "EQ_LATERAL_POS"
        },
        "primary_hypothesis": {
            "name": "C3_C6_TASK0_TASK1_RANKING_INTERACTION",
            "arm_a": 3,
            "arm_b": 6,
            "task_a": "P2T0_SPATIAL_BOWL_TO_PLATE",
            "task_b": "P2T1_GOAL_BOWL_TO_STOVE",
            "parent_contrast": "D_p=Y_p(arm3)-Y_p(arm6)",
            "estimand": "Delta=mean_task0(D)-mean_task1(D)",
            "direction_frozen_from_b2_pilot": "Delta<0",
            "test": "one-sided parent-label permutation test on Delta with exact enumeration if feasible, otherwise 100000 Monte Carlo permutations seed 20260803",
            "alpha": 0.05,
            "confidence_interval": "95% parent bootstrap interval, 100000 resamples, seed 20260804",
            "success_gate": [
                "one-sided primary p<0.05",
                "bootstrap upper endpoint for Delta<0",
                "negative Delta in at least two of three severity strata",
                "three-repeat outcome stability for every primary cell"
            ]
        },
        "secondary_only": {
            "all_other_83_task_pair_by_arm_pair_interactions": "descriptive with effect sizes and multiplicity-adjusted q-values; cannot rescue a failed primary",
            "base_relative_rescue_harm": "descriptive",
            "oracle_at_8": "descriptive opportunity ceiling",
            "realized_quotient": "descriptive audit",
            "task2": "external-validity and floor-effect stratum, not part of the primary interaction"
        },
        "power_scope": {
            "q2_n18_bonferroni84": "underpowered across the registered grid",
            "n18_single_primary_unadjusted_power": {
                "interaction_0.4": 0.5192,
                "interaction_0.6": 0.895
            },
            "claim_limit": "confirmatory for a large pilot-derived interaction only; a null result does not exclude moderate task interaction"
        },
        "parent_registration": {
            "episode_indices_per_task": list(range(1, 19)),
            "geometry_blocks": 3,
            "severity_magnitudes_m": magnitudes,
            "signs": [-1, 1],
            "axis": "x",
            "b2_episode0_excluded": True,
            "outcome_blind": True
        },
        "parent_gate": {
            "fresh_restore_closure_observation_contact_exact": True,
            "passive_action": [0, 0, 0, 0, 0, 0, -1],
            "passive_steps": 60,
            "repeats": 3,
            "maximum_target_drift_m": 0.002,
            "requires_54_of_54": True
        },
        "formal_rules": {
            "reuse": 0,
            "automatic_retry": False,
            "fresh_output": True,
            "execution_order_frozen": True,
            "scientific_negative_result_does_not_stop_execution": True,
            "infrastructure_failure_hard_stop": True,
            "post_terminal_env_step": 0,
            "post_terminal_provider_request": 0
        },
        "forbidden": [
            "outcome_guided_parent_selection",
            "outcome_guided_arm_mutation",
            "primary_contrast_change",
            "threshold_change",
            "automatic_retry",
            "Selector_training",
            "Generator_mutation",
            "Calibration",
            "Locked"
        ],
        "sources": {name: sha256(path) for name, path in SOURCES.items()},
    }
    protocol["protocol_sha256"] = jhash(protocol)
    OUT.mkdir(parents=True)
    atomic_json(OUT / "B3_PROTOCOL.json", protocol)
    atomic_jsonl(OUT / "B3_PLANNED_PARENT_INVENTORY.jsonl", parents)
    atomic_jsonl(OUT / "B3_EXECUTION_ORDER.jsonl", order)
    status = {
        "schema_version": "c3g_post_d1_b3_preregistration_status_v1",
        "status": "B3_NARROWED_PRIMARY_PROTOCOL_READY_PARENT_GATE_NOT_RUN",
        "parents": 54,
        "formal_coordinates": 1296,
        "primary_hypotheses": 1,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "formal_execution_started": False,
    }
    atomic_json(OUT / "B3_PREREGISTRATION_STATUS.json", status)
    print(json.dumps({"status": status["status"], "parents": 54, "formal_coordinates": 1296}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
