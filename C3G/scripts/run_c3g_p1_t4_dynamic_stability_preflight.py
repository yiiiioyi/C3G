#!/usr/bin/env python3
"""Run the preregistered candidate-blind P1 dynamic-stability preflight."""

from __future__ import annotations

import argparse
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


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
DIAGNOSIS_DIR = (
    P1
    / "p1_t4_execution"
    / "p1_t4_all_fail_mechanism_diagnosis_v1"
)
DEFAULT_OUTPUT = P1 / "p1_t4_dynamic_stability_preflight_v1"
EXPECTED_TASK = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"


class DynamicStabilityPreflightError(RuntimeError):
    pass


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def atomic_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def atomic_json(path: Path, value: Any) -> None:
    atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def atomic_jsonl(path: Path, values: list[Mapping[str, Any]]) -> None:
    atomic_bytes(
        path,
        b"".join((json.dumps(value, sort_keys=True) + "\n").encode() for value in values),
    )


def pair_is(pair: Mapping[str, str], first: str, second: str) -> bool:
    return {pair["object_a"], pair["object_b"]} == {first, second}


def unexpected_collision_pairs(pairs: list[dict[str, str]]) -> list[dict[str, str]]:
    """Reject object contacts other than the three expected support relations."""

    allowed = (
        ("black_bowl", "ramekin"),
        ("ramekin", "other:table_collision"),
        ("plate", "other:table_collision"),
    )
    return [
        pair
        for pair in pairs
        if not any(pair_is(pair, first, second) for first, second in allowed)
    ]


def position(pose: Mapping[str, Any]) -> np.ndarray:
    return np.asarray(pose["position_xyz_m"], dtype=np.float64)


def repeat_gate(
    *,
    steps: list[Mapping[str, Any]],
    parent_poses: Mapping[str, Mapping[str, Any]],
    protocol: Mapping[str, Any],
    restore_exact: bool,
) -> dict[str, Any]:
    gates = protocol["parent_pass_gates"]
    bowl_origin = position(parent_poses["black_bowl"])
    ramekin_origin = position(parent_poses["ramekin"])
    plate_origin = position(parent_poses["plate"])
    bowl_displacements = [
        float(np.linalg.norm(position(row["poses"]["black_bowl"]) - bowl_origin))
        for row in steps
    ]
    bowl_vertical = [
        abs(float(position(row["poses"]["black_bowl"])[2] - bowl_origin[2]))
        for row in steps
    ]
    ramekin_displacements = [
        float(np.linalg.norm(position(row["poses"]["ramekin"]) - ramekin_origin))
        for row in steps
    ]
    plate_displacements = [
        float(np.linalg.norm(position(row["poses"]["plate"]) - plate_origin))
        for row in steps
    ]
    checks = {
        "step_count_exact": len(steps) == protocol["execution"]["passive_hold_steps"],
        "maximum_bowl_translation": max(bowl_displacements)
        <= gates["maximum_bowl_translation_from_parent_m"],
        "maximum_bowl_vertical_displacement": max(bowl_vertical)
        <= gates["maximum_bowl_vertical_displacement_from_parent_m"],
        "maximum_source_support_translation": max(ramekin_displacements)
        <= gates["maximum_source_support_translation_from_parent_m"],
        "maximum_goal_support_translation": max(plate_displacements)
        <= gates["maximum_goal_support_translation_from_parent_m"],
        "support_contact_every_step": all(row["bowl_ramekin_support_contact"] for row in steps),
        "no_non_support_collision": all(not row["unexpected_collision_pairs"] for row in steps),
        "no_terminal_or_success": all(
            not row["terminal"] and not row["task_success"] for row in steps
        ),
        "restore_exact": restore_exact,
    }
    return {
        "pass": all(checks.values()),
        "checks": checks,
        "maximum_bowl_translation_from_parent_m": max(bowl_displacements),
        "maximum_bowl_vertical_displacement_from_parent_m": max(bowl_vertical),
        "maximum_source_support_translation_from_parent_m": max(ramekin_displacements),
        "maximum_goal_support_translation_from_parent_m": max(plate_displacements),
        "first_support_loss_step": next(
            (row["passive_step"] for row in steps if not row["bowl_ramekin_support_contact"]),
            None,
        ),
        "first_non_support_collision_step": next(
            (row["passive_step"] for row in steps if row["unexpected_collision_pairs"]),
            None,
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if output.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_OUTPUT_NOT_FRESH")
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_CPU_GUARD_FAIL")

    protocol_path = DIAGNOSIS_DIR / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json"
    protocol = json.loads(protocol_path.read_text())
    t0_path = P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0.json"
    t0_validation_path = (
        P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
    )
    t0 = json.loads(t0_path.read_text())
    t0_validation = json.loads(t0_validation_path.read_text())
    if (
        protocol["status"] != "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL_LOCKED_NOT_RUN"
        or t0["status"] != "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0_PASS_NOT_RUN"
        or t0_validation["status"] != "PASS"
    ):
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_AUTHORITY_INVALID")

    inventory_path = P1 / protocol["parent_inventory"]
    inventory = jsonl(inventory_path)
    if len(inventory) != protocol["parent_count"]:
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_PARENT_COUNT_DRIFT")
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
    action = np.asarray(protocol["execution"]["environment_action"], dtype=np.float64)
    chunk = ActionChunk(
        action.reshape(1, 7),
        horizon=1,
        action_dim=7,
        action_space="eef_delta",
        normalization_id="c3g_passive_hold_v1",
    )

    output.mkdir(parents=True)
    summaries: list[dict[str, Any]] = []
    for parent in inventory:
        parent_id = parent["pilot_parent_id"]
        parent_dir = output / "parents" / parent_id
        temporary = parent_dir.with_name(f".{parent_id}.tmp")
        if parent_dir.exists() or temporary.exists():
            raise DynamicStabilityPreflightError(f"parent path not fresh: {parent_id}")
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
                raise DynamicStabilityPreflightError("task identity drift")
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
                    f"reconstructed parent identity drift: {parent_id}"
                )
            parent_poses = object_and_eef_poses(adapter)
            repeat_summaries = []
            for repeat in range(protocol["execution"]["branches_per_parent"]):
                adapter.restore_state(snapshot)
                restored_observation_hash = hashlib.sha256(
                    stable_observation_bytes(adapter.current_observation())
                ).hexdigest()
                restored_state_closure_hash = adapter.state_closure_hash()
                restore_exact = (
                    restored_state_closure_hash == snapshot.state_hash
                    and restored_observation_hash == parent_observation_hash
                )
                step_rows: list[dict[str, Any]] = []
                for passive_step in range(protocol["execution"]["passive_hold_steps"]):
                    result = adapter.step_action_chunk(chunk, execution_prefix=1)
                    pairs = contact_pairs(adapter)
                    poses = object_and_eef_poses(adapter)
                    step_rows.append(
                        {
                            "schema_version": "c3g_p1_t4_dynamic_stability_step_v1",
                            "pilot_parent_id": parent_id,
                            "canonical_row": int(parent["canonical_row"]),
                            "repeat": repeat,
                            "passive_step": passive_step,
                            "environment_timestep": int(result.environment_step),
                            "environment_action": action.tolist(),
                            "poses": poses,
                            "bowl_ramekin_support_contact": any(
                                pair_is(pair, "black_bowl", "ramekin") for pair in pairs
                            ),
                            "contact_pairs": pairs,
                            "unexpected_collision_pairs": unexpected_collision_pairs(pairs),
                            "task_success": bool(result.terminal_success),
                            "terminal": bool(result.terminated),
                            "terminal_reason": result.terminal_reason,
                            "post_step_closure_sha256": result.final_state_hash,
                            "post_step_observation_sha256": result.final_observation_hash,
                            "provider_requests": 0,
                            "candidate_execution": 0,
                        }
                    )
                    if result.terminated:
                        break
                gate = repeat_gate(
                    steps=step_rows,
                    parent_poses=parent_poses,
                    protocol=protocol,
                    restore_exact=restore_exact,
                )
                sequence_payload = [
                    {key: value for key, value in row.items() if key != "repeat"}
                    for row in step_rows
                ]
                step_path = temporary / f"repeat-{repeat}" / "step_rows.jsonl"
                atomic_jsonl(step_path, step_rows)
                repeat_summary = {
                    "pilot_parent_id": parent_id,
                    "canonical_row": int(parent["canonical_row"]),
                    "repeat": repeat,
                    "pass": gate["pass"],
                    "gate": gate,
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
                "pilot_parent_id": parent_id,
                "canonical_row": int(parent["canonical_row"]),
                "perturbation_type": parent["perturbation_type"],
                "severity": parent["severity"],
                "direction_sign": int(parent["direction_sign"]),
                "status": "DYNAMICALLY_STABLE" if parent_pass else "DYNAMICALLY_UNSTABLE",
                "pass": parent_pass,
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
                        "parent": parent_id,
                        "status": parent_summary["status"],
                        "repeats": len(repeat_summaries),
                    }
                ),
                flush=True,
            )
        finally:
            adapter.close()

    summary_path = output / "P1_T4_DYNAMIC_STABILITY_PARENT_SUMMARIES.jsonl"
    atomic_jsonl(summary_path, summaries)
    stable = sum(row["pass"] for row in summaries)
    route = (
        protocol["global_routes"]["all_18_pass"]
        if stable == protocol["parent_count"]
        else protocol["global_routes"]["any_parent_fails"]
    )
    report = {
        "schema_version": "c3g_p1_t4_dynamic_stability_preflight_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3",
            "mode": "run",
            "verification_status": "EXECUTED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": route,
        "parents": len(summaries),
        "dynamically_stable": stable,
        "dynamically_unstable": len(summaries) - stable,
        "unstable_parent_ids": [row["pilot_parent_id"] for row in summaries if not row["pass"]],
        "all_repeat_sequence_hashes_exact": all(
            row["repeat_sequence_hashes_exact"] for row in summaries
        ),
        "simulator_resets": len(summaries),
        "env_steps": sum(row["env_steps"] for row in summaries),
        "provider_requests": 0,
        "candidate_execution": 0,
        "automatic_retry": False,
        "formal_k8_resumed": False,
        "source_sha256": {
            "protocol": sha256_file(protocol_path),
            "inventory": sha256_file(inventory_path),
            "t0": sha256_file(t0_path),
            "t0_validation": sha256_file(t0_validation_path),
            "perturbation_implementation": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_perturbation.py"
            ),
            "runner": sha256_file(Path(__file__)),
        },
        "parent_summaries_sha256": sha256_file(summary_path),
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(output / "P1_T4_DYNAMIC_STABILITY_PREFLIGHT_REPORT.json", report)
    print(json.dumps({"status": route, "stable": f"{stable}/{len(summaries)}"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
