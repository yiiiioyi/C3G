#!/usr/bin/env python3
"""Execute the D4 T1 passive range map for original parents P1P-03..P1P-17."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_perturbation import (
    PerturbationSpec,
    build_perturbed_adapter,
    contact_pairs,
    object_and_eef_poses,
)
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json
from scripts.run_c3g_p1_t4_dynamic_stability_preflight import (
    DynamicStabilityPreflightError,
    atomic_json,
    atomic_jsonl,
    jsonl,
    pair_is,
    repeat_gate,
)
from scripts.run_c3g_p1_t4_dynamic_stability_preflight_attempt2 import (
    new_contact_pairs,
    semantic_contact_class,
    semantic_contact_classes,
)


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "p1_t4_d4_range_map_v1"
T0 = P1 / "P1_T4_D4_T0_EVIDENCE_LOCK.json"
T0_VALIDATION = P1 / "P1_T4_D4_T0_INDEPENDENT_VALIDATION.json"
INVENTORY = P1 / "P1_T0_PARENT_INVENTORY.jsonl"
STATIC_ROWS = (
    P1
    / "p1_t4_physics_preflight_repair_v2"
    / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl"
)
GATE_PROTOCOL = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
EXPECTED_TASK = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"
EXPECTED_IDS = [f"P1P-{index:02d}" for index in range(3, 18)]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T1_OUTPUT_NOT_FRESH")
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise SystemExit("P1_T4_D4_T1_CPU_GUARD_FAIL")
    t0 = json.loads(T0.read_text())
    validation = json.loads(T0_VALIDATION.read_text())
    if (
        t0["status"] != "P1_T4_D4_T0_EVIDENCE_LOCKED_NOT_RUN"
        or validation["status"] != "PASS"
    ):
        raise SystemExit("P1_T4_D4_T1_AUTHORITY_INVALID")
    if sha256_file(Path(__file__)) != t0["source_sha256"]["t1_runner"]:
        raise SystemExit("P1_T4_D4_T1_RUNNER_HASH_DRIFT")

    inventory = jsonl(INVENTORY)
    selected = inventory[3:]
    if [row["pilot_parent_id"] for row in selected] != EXPECTED_IDS:
        raise SystemExit("P1_T4_D4_T1_PARENT_SET_DRIFT")
    static_rows = {row["pilot_parent_id"]: row for row in jsonl(STATIC_ROWS)}
    contract = json.loads(GATE_PROTOCOL.read_text())["unchanged_contract"]
    if (
        contract["branches_per_parent"] != 3
        or contract["passive_hold_steps"] != 60
        or contract["environment_action"] != [0, 0, 0, 0, 0, 0, -1]
    ):
        raise SystemExit("P1_T4_D4_T1_PASSIVE_CONTRACT_DRIFT")
    gate_protocol = {
        "execution": {"passive_hold_steps": 60},
        "parent_pass_gates": contract["all_numeric_parent_pass_gates"],
    }
    base_protocol = json.loads(
        (ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json").read_text()
    )
    action = np.asarray(contract["environment_action"], dtype=np.float64)
    chunk = ActionChunk(
        action.reshape(1, 7),
        horizon=1,
        action_dim=7,
        action_space="eef_delta",
        normalization_id="c3g_passive_hold_v1",
    )

    OUTPUT.mkdir(parents=True)
    summaries: list[dict[str, Any]] = []
    for parent in selected:
        parent_id = parent["pilot_parent_id"]
        parent_dir = OUTPUT / "parents" / parent_id
        temporary = OUTPUT / "parents" / f".{parent_id}.d4-t1.tmp"
        if parent_dir.exists() or temporary.exists():
            raise DynamicStabilityPreflightError(f"D4 T1 path not fresh: {parent_id}")
        temporary.mkdir(parents=True)
        adapter = build_perturbed_adapter(
            root=ROOT,
            base_protocol=base_protocol,
            init_row=int(parent["canonical_row"]),
            spec=PerturbationSpec.from_mapping(parent),
        )
        start = time.perf_counter()
        try:
            observation = adapter.reset()
            if (
                adapter.task_definition is None
                or adapter.task_definition.identity["identity_sha256"] != EXPECTED_TASK
            ):
                raise DynamicStabilityPreflightError("D4 T1 task identity drift")
            snapshot = adapter.save_state()
            parent_observation_hash = hashlib.sha256(
                stable_observation_bytes(observation)
            ).hexdigest()
            static = static_rows[parent_id]
            if (
                snapshot.state_hash != static["parent_state_closure_sha256"]
                or parent_observation_hash != static["parent_observation_sha256"]
            ):
                raise DynamicStabilityPreflightError(
                    f"D4 T1 reconstructed parent identity drift: {parent_id}"
                )
            parent_poses = object_and_eef_poses(adapter)
            baseline_pairs = contact_pairs(adapter)
            baseline_classes = {
                semantic_contact_class(pair) for pair in baseline_pairs
            }
            baseline_classes_json = [list(value) for value in sorted(baseline_classes)]
            if ("black_bowl", "ramekin") not in baseline_classes:
                raise DynamicStabilityPreflightError(
                    f"D4 T1 baseline bowl support absent: {parent_id}"
                )

            repeat_summaries: list[dict[str, Any]] = []
            for repeat in range(3):
                adapter.restore_state(snapshot)
                restored_observation_hash = hashlib.sha256(
                    stable_observation_bytes(adapter.current_observation())
                ).hexdigest()
                restored_state_closure_hash = adapter.state_closure_hash()
                restored_classes = set(
                    map(tuple, semantic_contact_classes(contact_pairs(adapter)))
                )
                baseline_contact_restore_exact = restored_classes == baseline_classes
                restore_exact = (
                    restored_state_closure_hash == snapshot.state_hash
                    and restored_observation_hash == parent_observation_hash
                    and baseline_contact_restore_exact
                )
                step_rows: list[dict[str, Any]] = []
                for passive_step in range(60):
                    result = adapter.step_action_chunk(chunk, execution_prefix=1)
                    pairs = contact_pairs(adapter)
                    new_pairs = new_contact_pairs(pairs, baseline_classes)
                    step_rows.append(
                        {
                            "schema_version": "c3g_p1_t4_d4_t1_step_v1",
                            "pilot_parent_id": parent_id,
                            "canonical_row": int(parent["canonical_row"]),
                            "perturbation_type": parent["perturbation_type"],
                            "severity": parent["severity"],
                            "direction_sign": int(parent["direction_sign"]),
                            "magnitude_m": float(parent["magnitude_m"]),
                            "repeat": repeat,
                            "passive_step": passive_step,
                            "environment_timestep": int(result.environment_step),
                            "environment_action": action.tolist(),
                            "poses": object_and_eef_poses(adapter),
                            "baseline_contact_classes": baseline_classes_json,
                            "current_contact_classes": semantic_contact_classes(pairs),
                            "new_contact_classes": semantic_contact_classes(new_pairs),
                            "bowl_ramekin_support_contact": any(
                                pair_is(pair, "black_bowl", "ramekin")
                                for pair in pairs
                            ),
                            "contact_pairs": pairs,
                            "unexpected_collision_pairs": new_pairs,
                            "task_success": bool(result.terminal_success),
                            "terminal": bool(result.terminated),
                            "terminal_reason": result.terminal_reason,
                            "post_step_closure_sha256": result.final_state_hash,
                            "post_step_observation_sha256": result.final_observation_hash,
                            "provider_requests": 0,
                            "candidate_execution": 0,
                            "formal_k8_execution": 0,
                        }
                    )
                    if result.terminated:
                        break
                gate = repeat_gate(
                    steps=step_rows,
                    parent_poses=parent_poses,
                    protocol=gate_protocol,
                    restore_exact=restore_exact,
                )
                sequence_payload = [
                    {key: value for key, value in row.items() if key != "repeat"}
                    for row in step_rows
                ]
                step_path = temporary / f"repeat-{repeat}" / "step_rows.jsonl"
                atomic_jsonl(step_path, step_rows)
                repeat_summary = {
                    "schema_version": "c3g_p1_t4_d4_t1_repeat_v1",
                    "pilot_parent_id": parent_id,
                    "repeat": repeat,
                    "pass": gate["pass"],
                    "gate": gate,
                    "baseline_contact_pairs": baseline_pairs,
                    "baseline_contact_classes": baseline_classes_json,
                    "baseline_contact_restore_exact": baseline_contact_restore_exact,
                    "parent_state_closure_sha256": snapshot.state_hash,
                    "parent_observation_sha256": parent_observation_hash,
                    "parent_poses": parent_poses,
                    "restored_state_closure_sha256": restored_state_closure_hash,
                    "restored_observation_sha256": restored_observation_hash,
                    "restore_exact": restore_exact,
                    "sequence_sha256": sha256_json(sequence_payload),
                    "step_rows_sha256": sha256_file(step_path),
                    "env_steps": len(step_rows),
                    "provider_requests": 0,
                    "candidate_execution": 0,
                    "formal_k8_execution": 0,
                    "automatic_retry": False,
                }
                atomic_json(
                    temporary / f"repeat-{repeat}" / "repeat_summary.json",
                    repeat_summary,
                )
                repeat_summaries.append(repeat_summary)

            sequence_exact = len(
                {row["sequence_sha256"] for row in repeat_summaries}
            ) == 1
            parent_pass = all(row["pass"] for row in repeat_summaries) and sequence_exact
            parent_summary = {
                "schema_version": "c3g_p1_t4_d4_t1_parent_v1",
                "pilot_parent_id": parent_id,
                "canonical_row": int(parent["canonical_row"]),
                "perturbation_type": parent["perturbation_type"],
                "severity": parent["severity"],
                "direction_sign": int(parent["direction_sign"]),
                "magnitude_m": float(parent["magnitude_m"]),
                "status": (
                    "DYNAMICALLY_STABLE" if parent_pass else "DYNAMICALLY_UNSTABLE"
                ),
                "pass": parent_pass,
                "baseline_contact_classes": baseline_classes_json,
                "repeat_sequence_hashes_exact": sequence_exact,
                "repeat_summaries": repeat_summaries,
                "wall_seconds": time.perf_counter() - start,
                "simulator_resets": 1,
                "env_steps": sum(row["env_steps"] for row in repeat_summaries),
                "provider_requests": 0,
                "candidate_execution": 0,
                "formal_k8_execution": 0,
                "automatic_retry": False,
            }
            atomic_json(temporary / "parent_summary.json", parent_summary)
            temporary.replace(parent_dir)
            summaries.append(parent_summary)
            print(
                json.dumps(
                    {
                        "parent": parent_id,
                        "status": parent_summary["status"],
                        "repeats": len(repeat_summaries),
                    }
                ),
                flush=True,
            )
        finally:
            adapter.close()

    summary_path = OUTPUT / "P1_T4_D4_T1_PARENT_SUMMARIES.jsonl"
    atomic_jsonl(summary_path, summaries)
    stable = sum(row["pass"] for row in summaries)
    report = {
        "schema_version": "c3g_p1_t4_d4_t1_range_map_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T1",
            "mode": "run",
            "verification_status": "EXECUTED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_D4_T1_COMPLETE_PENDING_T2",
        "parents": len(summaries),
        "parent_ids": [row["pilot_parent_id"] for row in summaries],
        "dynamically_stable": stable,
        "dynamically_unstable": len(summaries) - stable,
        "unstable_parent_ids": [
            row["pilot_parent_id"] for row in summaries if not row["pass"]
        ],
        "continued_after_unstable": True,
        "p1p03_unpublished_temporary_reused": False,
        "simulator_resets": len(summaries),
        "env_steps": sum(row["env_steps"] for row in summaries),
        "provider_requests": 0,
        "candidate_execution": 0,
        "formal_k8_execution": 0,
        "formal_k8_route_published": False,
        "automatic_retry": False,
        "source_sha256": {
            "t0": sha256_file(T0),
            "t0_validation": sha256_file(T0_VALIDATION),
            "inventory": sha256_file(INVENTORY),
            "static_rows": sha256_file(STATIC_ROWS),
            "gate_protocol": sha256_file(GATE_PROTOCOL),
            "perturbation_implementation": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_perturbation.py"
            ),
            "t1_runner": sha256_file(Path(__file__)),
        },
        "parent_summaries_sha256": sha256_file(summary_path),
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(OUTPUT / "P1_T4_D4_T1_RANGE_MAP_REPORT.json", report)
    print(json.dumps({"status": report["status"], "stable": f"{stable}/15"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
