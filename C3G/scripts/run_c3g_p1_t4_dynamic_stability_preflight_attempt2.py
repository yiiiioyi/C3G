#!/usr/bin/env python3
"""Run P1 dynamic-stability Attempt 2 with baseline contact semantics."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Mapping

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


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "p1_t4_dynamic_stability_preflight_attempt_2"
REPAIR_PROTOCOL = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
REPAIR_VALIDATION = (
    P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json"
)
T0 = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json"
T0_VALIDATION = (
    P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
)
EXPECTED_TASK = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"


def semantic_contact_class(pair: Mapping[str, str]) -> tuple[str, str]:
    return tuple(sorted((str(pair["object_a"]), str(pair["object_b"]))))


def semantic_contact_classes(pairs: list[dict[str, str]]) -> list[list[str]]:
    return [
        list(value)
        for value in sorted({semantic_contact_class(pair) for pair in pairs})
    ]


def new_contact_pairs(
    pairs: list[dict[str, str]], baseline_classes: set[tuple[str, str]]
) -> list[dict[str, str]]:
    return [
        pair for pair in pairs if semantic_contact_class(pair) not in baseline_classes
    ]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_OUTPUT_NOT_FRESH")
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_CPU_GUARD_FAIL")

    repair = json.loads(REPAIR_PROTOCOL.read_text())
    repair_validation = json.loads(REPAIR_VALIDATION.read_text())
    t0 = json.loads(T0.read_text())
    t0_validation = json.loads(T0_VALIDATION.read_text())
    if (
        repair["status"] != "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_LOCKED_NOT_RUN"
        or repair_validation["status"] != "PASS"
        or t0["status"]
        != "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_PASS_NOT_RUN"
        or t0_validation["status"] != "PASS"
    ):
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_AUTHORITY_INVALID")

    contract = repair["unchanged_contract"]
    inventory_path = P1 / contract["parent_inventory"]
    inventory = jsonl(inventory_path)
    if len(inventory) != contract["parent_count"]:
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARENT_COUNT_DRIFT")
    gate_protocol = {
        "execution": {"passive_hold_steps": contract["passive_hold_steps"]},
        "parent_pass_gates": contract["all_numeric_parent_pass_gates"],
    }
    base_protocol = json.loads(
        (ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json").read_text()
    )
    static_rows = {
        row["pilot_parent_id"]: row
        for row in jsonl(
            P1
            / "p1_t4_physics_preflight_repair_v2"
            / "P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl"
        )
    }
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
    for parent in inventory:
        parent_id = parent["pilot_parent_id"]
        parent_dir = OUTPUT / "parents" / parent_id
        temporary = parent_dir.with_name(f".{parent_id}.attempt2.tmp")
        if parent_dir.exists() or temporary.exists():
            raise DynamicStabilityPreflightError(
                f"Attempt 2 parent path not fresh: {parent_id}"
            )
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
                raise DynamicStabilityPreflightError("Attempt 2 task identity drift")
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
                    f"Attempt 2 reconstructed parent identity drift: {parent_id}"
                )
            parent_poses = object_and_eef_poses(adapter)
            baseline_pairs = contact_pairs(adapter)
            baseline_classes = {
                semantic_contact_class(pair) for pair in baseline_pairs
            }
            baseline_classes_json = [list(value) for value in sorted(baseline_classes)]
            if not any(
                set(value) == {"black_bowl", "ramekin"}
                for value in baseline_classes
            ):
                raise DynamicStabilityPreflightError(
                    f"Attempt 2 baseline bowl support absent: {parent_id}"
                )

            repeat_summaries = []
            for repeat in range(contract["branches_per_parent"]):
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
                for passive_step in range(contract["passive_hold_steps"]):
                    result = adapter.step_action_chunk(chunk, execution_prefix=1)
                    pairs = contact_pairs(adapter)
                    current_classes = semantic_contact_classes(pairs)
                    new_pairs = new_contact_pairs(pairs, baseline_classes)
                    poses = object_and_eef_poses(adapter)
                    step_rows.append(
                        {
                            "schema_version": (
                                "c3g_p1_t4_dynamic_stability_attempt2_step_v1"
                            ),
                            "attempt": 2,
                            "pilot_parent_id": parent_id,
                            "canonical_row": int(parent["canonical_row"]),
                            "repeat": repeat,
                            "passive_step": passive_step,
                            "environment_timestep": int(result.environment_step),
                            "environment_action": action.tolist(),
                            "poses": poses,
                            "baseline_contact_classes": baseline_classes_json,
                            "current_contact_classes": current_classes,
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
                            "post_step_observation_sha256": (
                                result.final_observation_hash
                            ),
                            "provider_requests": 0,
                            "candidate_execution": 0,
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
                    "schema_version": (
                        "c3g_p1_t4_dynamic_stability_attempt2_repeat_v1"
                    ),
                    "attempt": 2,
                    "pilot_parent_id": parent_id,
                    "canonical_row": int(parent["canonical_row"]),
                    "repeat": repeat,
                    "pass": gate["pass"],
                    "gate": gate,
                    "baseline_contact_pairs": baseline_pairs,
                    "baseline_contact_classes": baseline_classes_json,
                    "baseline_contact_restore_exact": (
                        baseline_contact_restore_exact
                    ),
                    "parent_state_closure_sha256": snapshot.state_hash,
                    "parent_observation_sha256": parent_observation_hash,
                    "parent_poses": parent_poses,
                    "restored_state_closure_sha256": restored_state_closure_hash,
                    "restored_observation_sha256": restored_observation_hash,
                    "restore_exact": restore_exact,
                    "sequence_sha256": sha256_json(sequence_payload),
                    "step_rows_sha256": sha256_file(step_path),
                    "simulator_resets": 0,
                    "env_steps": len(step_rows),
                    "provider_requests": 0,
                    "candidate_execution": 0,
                    "automatic_retry": False,
                }
                atomic_json(
                    temporary / f"repeat-{repeat}" / "repeat_summary.json",
                    repeat_summary,
                )
                repeat_summaries.append(repeat_summary)

            sequence_exact = (
                len({row["sequence_sha256"] for row in repeat_summaries}) == 1
            )
            parent_pass = (
                all(row["pass"] for row in repeat_summaries) and sequence_exact
            )
            parent_summary = {
                "schema_version": (
                    "c3g_p1_t4_dynamic_stability_attempt2_parent_v1"
                ),
                "attempt": 2,
                "pilot_parent_id": parent_id,
                "canonical_row": int(parent["canonical_row"]),
                "perturbation_type": parent["perturbation_type"],
                "severity": parent["severity"],
                "direction_sign": int(parent["direction_sign"]),
                "status": (
                    "DYNAMICALLY_STABLE"
                    if parent_pass
                    else "DYNAMICALLY_UNSTABLE"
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
                "automatic_retry": False,
            }
            atomic_json(temporary / "parent_summary.json", parent_summary)
            temporary.replace(parent_dir)
            summaries.append(parent_summary)
            print(
                json.dumps(
                    {
                        "attempt": 2,
                        "parent": parent_id,
                        "status": parent_summary["status"],
                        "repeats": len(repeat_summaries),
                    }
                ),
                flush=True,
            )
        finally:
            adapter.close()

    summary_path = OUTPUT / "P1_T4_DYNAMIC_STABILITY_PARENT_SUMMARIES.jsonl"
    atomic_jsonl(summary_path, summaries)
    stable = sum(row["pass"] for row in summaries)
    route = (
        contract["global_routes"]["all_18_pass"]
        if stable == contract["parent_count"]
        else contract["global_routes"]["any_parent_fails"]
    )
    report = {
        "schema_version": "c3g_p1_t4_dynamic_stability_attempt2_preflight_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2",
            "mode": "run",
            "verification_status": "EXECUTED_PENDING_INDEPENDENT_VALIDATION",
        },
        "attempt": 2,
        "status": route,
        "parents": len(summaries),
        "dynamically_stable": stable,
        "dynamically_unstable": len(summaries) - stable,
        "unstable_parent_ids": [
            row["pilot_parent_id"] for row in summaries if not row["pass"]
        ],
        "all_repeat_sequence_hashes_exact": all(
            row["repeat_sequence_hashes_exact"] for row in summaries
        ),
        "simulator_resets": len(summaries),
        "env_steps": sum(row["env_steps"] for row in summaries),
        "provider_requests": 0,
        "candidate_execution": 0,
        "automatic_retry": False,
        "formal_k8_resumed": False,
        "attempt1_preserved": True,
        "source_sha256": {
            "repair_protocol": sha256_file(REPAIR_PROTOCOL),
            "repair_validation": sha256_file(REPAIR_VALIDATION),
            "inventory": sha256_file(inventory_path),
            "attempt2_t0": sha256_file(T0),
            "attempt2_t0_validation": sha256_file(T0_VALIDATION),
            "perturbation_implementation": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_perturbation.py"
            ),
            "attempt1_helper_runner": sha256_file(
                ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py"
            ),
            "attempt2_runner": sha256_file(Path(__file__)),
        },
        "parent_summaries_sha256": sha256_file(summary_path),
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(
        OUTPUT / "P1_T4_DYNAMIC_STABILITY_PREFLIGHT_REPORT.json", report
    )
    print(
        json.dumps(
            {"attempt": 2, "status": route, "stable": f"{stable}/{len(summaries)}"}
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
