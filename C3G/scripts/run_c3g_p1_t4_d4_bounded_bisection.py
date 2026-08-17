#!/usr/bin/env python3
"""Run the preregistered outcome-blind passive bisection for unstable D4 cells."""

from __future__ import annotations

import hashlib
import json
import os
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
PROTOCOL = P1 / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL.json"
VALIDATION = P1 / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL_VALIDATION.json"
INVENTORY = P1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl"
OUTPUT = P1 / "p1_t4_d4_t3_bounded_bisection_v1"
NEW_INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
EXPECTED_TASK = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"


def run_probe(
    *,
    parent: dict[str, Any],
    magnitude: float,
    probe_id: str,
    output_dir: Path,
    base_protocol: dict[str, Any],
    chunk: ActionChunk,
    action: np.ndarray,
    gate_protocol: dict[str, Any],
) -> dict[str, Any]:
    direction = np.asarray(parent["translation_xyz_m"], dtype=np.float64)
    direction = direction / float(np.linalg.norm(direction))
    probe_parent = dict(parent)
    probe_parent["magnitude_m"] = magnitude
    probe_parent["translation_xyz_m"] = (direction * magnitude).tolist()
    probe_parent["pilot_parent_id"] = probe_id
    adapter = build_perturbed_adapter(
        root=ROOT,
        base_protocol=base_protocol,
        init_row=int(parent["canonical_row"]),
        spec=PerturbationSpec.from_mapping(probe_parent),
    )
    try:
        observation = adapter.reset()
        if (
            adapter.task_definition is None
            or adapter.task_definition.identity["identity_sha256"] != EXPECTED_TASK
        ):
            raise RuntimeError("P1_T4_D4_T3_TASK_IDENTITY_DRIFT")
        snapshot = adapter.save_state()
        parent_observation_hash = hashlib.sha256(
            stable_observation_bytes(observation)
        ).hexdigest()
        parent_poses = object_and_eef_poses(adapter)
        baseline_pairs = contact_pairs(adapter)
        baseline_classes = {
            semantic_contact_class(pair) for pair in baseline_pairs
        }
        baseline_classes_json = [list(value) for value in sorted(baseline_classes)]
        if ("black_bowl", "ramekin") not in baseline_classes:
            raise RuntimeError("P1_T4_D4_T3_BASELINE_SUPPORT_ABSENT")
        repeats: list[dict[str, Any]] = []
        for repeat in range(3):
            adapter.restore_state(snapshot)
            restored_observation_hash = hashlib.sha256(
                stable_observation_bytes(adapter.current_observation())
            ).hexdigest()
            restored_state_hash = adapter.state_closure_hash()
            restored_classes = set(
                map(tuple, semantic_contact_classes(contact_pairs(adapter)))
            )
            restore_exact = (
                restored_state_hash == snapshot.state_hash
                and restored_observation_hash == parent_observation_hash
                and restored_classes == baseline_classes
            )
            steps: list[dict[str, Any]] = []
            for passive_step in range(60):
                result = adapter.step_action_chunk(chunk, execution_prefix=1)
                pairs = contact_pairs(adapter)
                new_pairs = new_contact_pairs(pairs, baseline_classes)
                steps.append(
                    {
                        "schema_version": "c3g_p1_t4_d4_t3_probe_step_v1",
                        "probe_id": probe_id,
                        "source_parent_id": parent["pilot_parent_id"],
                        "canonical_row": int(parent["canonical_row"]),
                        "perturbation_type": parent["perturbation_type"],
                        "severity": parent["severity"],
                        "direction_sign": int(parent["direction_sign"]),
                        "magnitude_m": magnitude,
                        "repeat": repeat,
                        "passive_step": passive_step,
                        "environment_action": action.tolist(),
                        "poses": object_and_eef_poses(adapter),
                        "baseline_contact_classes": baseline_classes_json,
                        "current_contact_classes": semantic_contact_classes(pairs),
                        "new_contact_classes": semantic_contact_classes(new_pairs),
                        "bowl_ramekin_support_contact": any(
                            pair_is(pair, "black_bowl", "ramekin") for pair in pairs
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
                steps=steps,
                parent_poses=parent_poses,
                protocol=gate_protocol,
                restore_exact=restore_exact,
            )
            step_path = output_dir / f"repeat-{repeat}" / "step_rows.jsonl"
            atomic_jsonl(step_path, steps)
            sequence_hash = sha256_json(
                [
                    {key: value for key, value in row.items() if key != "repeat"}
                    for row in steps
                ]
            )
            repeat_summary = {
                "schema_version": "c3g_p1_t4_d4_t3_probe_repeat_v1",
                "probe_id": probe_id,
                "repeat": repeat,
                "pass": gate["pass"],
                "gate": gate,
                "parent_state_closure_sha256": snapshot.state_hash,
                "parent_observation_sha256": parent_observation_hash,
                "parent_poses": parent_poses,
                "baseline_contact_classes": baseline_classes_json,
                "restore_exact": restore_exact,
                "sequence_sha256": sequence_hash,
                "step_rows_sha256": sha256_file(step_path),
                "env_steps": len(steps),
                "provider_requests": 0,
                "candidate_execution": 0,
                "formal_k8_execution": 0,
            }
            atomic_json(
                output_dir / f"repeat-{repeat}" / "repeat_summary.json",
                repeat_summary,
            )
            repeats.append(repeat_summary)
        sequence_exact = len({row["sequence_sha256"] for row in repeats}) == 1
        probe_pass = all(row["pass"] for row in repeats) and sequence_exact
        summary = {
            "schema_version": "c3g_p1_t4_d4_t3_probe_v1",
            "probe_id": probe_id,
            "source_parent_id": parent["pilot_parent_id"],
            "canonical_row": int(parent["canonical_row"]),
            "perturbation_type": parent["perturbation_type"],
            "severity": parent["severity"],
            "direction_sign": int(parent["direction_sign"]),
            "magnitude_m": magnitude,
            "translation_xyz_m": probe_parent["translation_xyz_m"],
            "pass": probe_pass,
            "status": "DYNAMICALLY_STABLE" if probe_pass else "DYNAMICALLY_UNSTABLE",
            "repeat_sequence_hashes_exact": sequence_exact,
            "repeat_summaries": repeats,
            "simulator_resets": 1,
            "env_steps": sum(row["env_steps"] for row in repeats),
            "provider_requests": 0,
            "candidate_execution": 0,
            "formal_k8_execution": 0,
        }
        atomic_json(output_dir / "probe_summary.json", summary)
        return summary
    finally:
        adapter.close()


def main() -> int:
    if OUTPUT.exists() or NEW_INVENTORY.exists():
        raise SystemExit("P1_T4_D4_T3_OUTPUT_NOT_FRESH")
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise SystemExit("P1_T4_D4_T3_CPU_GUARD_FAIL")
    protocol = json.loads(PROTOCOL.read_text())
    validation = json.loads(VALIDATION.read_text())
    if protocol["status"] != "P1_T4_D4_T3_PROTOCOL_LOCKED_NOT_RUN" or validation[
        "status"
    ] != "PASS":
        raise SystemExit("P1_T4_D4_T3_AUTHORITY_INVALID")
    if protocol["source_sha256"]["t3_runner"] != sha256_file(Path(__file__)):
        raise SystemExit("P1_T4_D4_T3_RUNNER_HASH_DRIFT")

    inventory = jsonl(INVENTORY)
    by_id = {row["pilot_parent_id"]: row for row in inventory}
    contract = protocol["bisection_contract"]
    gate_protocol = {
        "execution": {"passive_hold_steps": 60},
        "parent_pass_gates": protocol["physical_gates"],
    }
    action = np.asarray(contract["environment_action"], dtype=np.float64)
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
    target_results: dict[str, Any] = {}
    all_probes: list[dict[str, Any]] = []
    for target in contract["targets"]:
        parent = by_id[target["source_parent_id"]]
        low = float(target["lower_bound_m"])
        high = float(target["upper_bound_m"])
        stable_values: list[float] = []
        probes: list[dict[str, Any]] = []
        for iteration in range(int(contract["maximum_iterations_per_target"])):
            midpoint = (low + high) / 2.0
            probe_id = f"D4B-{parent['pilot_parent_id']}-I{iteration}"
            summary = run_probe(
                parent=parent,
                magnitude=midpoint,
                probe_id=probe_id,
                output_dir=OUTPUT / "probes" / probe_id,
                base_protocol=base_protocol,
                chunk=chunk,
                action=action,
                gate_protocol=gate_protocol,
            )
            probes.append(summary)
            all_probes.append(summary)
            if summary["pass"]:
                low = midpoint
                stable_values.append(midpoint)
            else:
                high = midpoint
            print(
                json.dumps(
                    {
                        "probe": probe_id,
                        "magnitude_m": midpoint,
                        "status": summary["status"],
                        "new_bounds_m": [low, high],
                    }
                ),
                flush=True,
            )
        target_results[parent["pilot_parent_id"]] = {
            "source_parent_id": parent["pilot_parent_id"],
            "final_lower_bound_m": low,
            "final_upper_bound_m": high,
            "largest_tested_stable_m": max(stable_values) if stable_values else 0.0,
            "probes": [
                {
                    "probe_id": row["probe_id"],
                    "magnitude_m": row["magnitude_m"],
                    "pass": row["pass"],
                }
                for row in probes
            ],
        }

    medium_cap = target_results["P1P-02"]["largest_tested_stable_m"]
    severe_cap = target_results["P1P-04"]["largest_tested_stable_m"]
    repair_feasible = medium_cap > 0 and severe_cap > 0
    if not repair_feasible:
        report = {
            "schema_version": "c3g_p1_t4_d4_t3_bisection_report_v1",
            "status": "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED",
            "reason": "no tested stable positive bound for at least one target",
            "target_results": target_results,
            "provider_requests": 0,
            "candidate_execution": 0,
            "formal_k8_execution": 0,
        }
        atomic_json(OUTPUT / "P1_T4_D4_T3_BISECTION_REPORT.json", report)
        return 0

    severe_new = min(float(contract["original_object_levels_m"]["severe"]), severe_cap)
    medium_new = min(
        float(contract["original_object_levels_m"]["medium"]),
        medium_cap,
        severe_new * float(contract["ordering_ratio"]),
    )
    mild_new = min(
        float(contract["original_object_levels_m"]["mild"]),
        medium_new * float(contract["ordering_ratio"]),
    )
    levels = {"mild": mild_new, "medium": medium_new, "severe": severe_new}
    if not (0 < mild_new < medium_new < severe_new):
        raise RuntimeError("P1_T4_D4_T3_ORDERING_REPAIR_FAILED")

    repaired: list[dict[str, Any]] = []
    for index, parent in enumerate(inventory):
        row = dict(parent)
        row["source_parent_id"] = parent["pilot_parent_id"]
        row["pilot_parent_id"] = f"P1D4R-{index:02d}"
        row["range_version"] = "P1_D4_V3"
        row["range_repair_evidence"] = (
            "T2 passive stability map and T3 bounded bisection only"
        )
        row["candidate_outcome_fields_read_for_d4_repair"] = 0
        row["k8_outcome_fields_read_for_d4_repair"] = 0
        if parent["perturbation_type"] == "object_translation":
            magnitude = levels[parent["severity"]]
            direction = np.asarray(parent["translation_xyz_m"], dtype=np.float64)
            direction = direction / float(np.linalg.norm(direction))
            row["magnitude_m"] = magnitude
            row["translation_xyz_m"] = (direction * magnitude).tolist()
            row["d4_range_repair"] = "symmetric conservative projection below tested sign-negative stable bounds"
        else:
            row["d4_range_repair"] = "unchanged magnitude; T2 6/6 type cells stable"
        row["parent_spec_sha256"] = sha256_json(row)
        repaired.append(row)
    atomic_jsonl(NEW_INVENTORY, repaired)
    report = {
        "schema_version": "c3g_p1_t4_d4_t3_bisection_report_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T3",
            "mode": "run",
            "verification_status": "EXECUTED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_D4_T3_REPAIRED_RANGE_READY_FOR_T4",
        "target_results": target_results,
        "repaired_object_levels_m": levels,
        "ordering_preserved": mild_new < medium_new < severe_new,
        "symmetric_sign_ranges": True,
        "new_parent_ids": [row["pilot_parent_id"] for row in repaired],
        "new_inventory": NEW_INVENTORY.name,
        "new_inventory_sha256": sha256_file(NEW_INVENTORY),
        "parent_spec_sha256": {
            row["pilot_parent_id"]: row["parent_spec_sha256"] for row in repaired
        },
        "probes": len(all_probes),
        "simulator_resets": len(all_probes),
        "env_steps": sum(row["env_steps"] for row in all_probes),
        "provider_requests": 0,
        "candidate_execution": 0,
        "formal_k8_execution": 0,
        "candidate_outcome_reads": 0,
        "k8_outcome_reads": 0,
        "automatic_retry": False,
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "protocol_validation": sha256_file(VALIDATION),
            "source_inventory": sha256_file(INVENTORY),
            "t2_map": sha256_file(
                P1
                / "p1_t4_d4_t2_independent_range_map_v1"
                / "P1_T4_D4_T2_INDEPENDENT_VALIDATION.json"
            ),
            "t3_runner": sha256_file(Path(__file__)),
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(OUTPUT / "P1_T4_D4_T3_BISECTION_REPORT.json", report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "levels_m": levels,
                "probes": len(all_probes),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
