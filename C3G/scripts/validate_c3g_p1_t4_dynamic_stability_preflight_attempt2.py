#!/usr/bin/env python3
"""Independently recompute Attempt 2 baseline-contact dynamic-stability gates."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
RUN = P1 / "p1_t4_dynamic_stability_preflight_attempt_2"
REPAIR = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
OUTPUT = RUN / "P1_T4_DYNAMIC_STABILITY_INDEPENDENT_VALIDATION.json"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def semantic_class(pair: dict) -> tuple[str, str]:
    return tuple(sorted((str(pair["object_a"]), str(pair["object_b"]))))


def pos(row: dict, label: str) -> np.ndarray:
    return np.asarray(row["poses"][label]["position_xyz_m"], dtype=np.float64)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_VALIDATION_NOT_FRESH")
    report_path = RUN / "P1_T4_DYNAMIC_STABILITY_PREFLIGHT_REPORT.json"
    summaries_path = RUN / "P1_T4_DYNAMIC_STABILITY_PARENT_SUMMARIES.jsonl"
    report = json.loads(report_path.read_text())
    summaries = jsonl(summaries_path)
    repair = json.loads(REPAIR.read_text())
    contract = repair["unchanged_contract"]
    gates = contract["all_numeric_parent_pass_gates"]
    inventory = jsonl(P1 / contract["parent_inventory"])
    summary_by_id = {row["pilot_parent_id"]: row for row in summaries}

    coordinates = set()
    raw_hashes_exact = True
    sequence_hashes_exact = True
    class_rows_exact = True
    new_pair_rows_exact = True
    gate_rows_exact = True
    repeat_exactness = True
    zero_policy_candidate = True
    recomputed_parent_pass: dict[str, bool] = {}
    for parent in inventory:
        parent_id = parent["pilot_parent_id"]
        parent_summary = summary_by_id[parent_id]
        repeat_passes = []
        repeat_sequence_hashes = []
        for repeat in range(3):
            repeat_dir = RUN / "parents" / parent_id / f"repeat-{repeat}"
            step_path = repeat_dir / "step_rows.jsonl"
            repeat_summary = json.loads(
                (repeat_dir / "repeat_summary.json").read_text()
            )
            steps = jsonl(step_path)
            raw_hashes_exact &= (
                sha256_file(step_path) == repeat_summary["step_rows_sha256"]
            )
            recomputed_sequence = sha256_json(
                [
                    {key: value for key, value in row.items() if key != "repeat"}
                    for row in steps
                ]
            )
            sequence_hashes_exact &= (
                recomputed_sequence == repeat_summary["sequence_sha256"]
            )
            repeat_sequence_hashes.append(recomputed_sequence)
            coordinates.update(
                (row["pilot_parent_id"], row["repeat"], row["passive_step"])
                for row in steps
            )
            baseline = {
                tuple(value) for value in repeat_summary["baseline_contact_classes"]
            }
            for row in steps:
                current = {semantic_class(pair) for pair in row["contact_pairs"]}
                recorded_current = {
                    tuple(value) for value in row["current_contact_classes"]
                }
                recorded_baseline = {
                    tuple(value) for value in row["baseline_contact_classes"]
                }
                new = current - baseline
                recorded_new = {
                    tuple(value) for value in row["new_contact_classes"]
                }
                unexpected = {
                    semantic_class(pair)
                    for pair in row["unexpected_collision_pairs"]
                }
                class_rows_exact &= (
                    current == recorded_current
                    and baseline == recorded_baseline
                    and new == recorded_new
                )
                new_pair_rows_exact &= unexpected == new and all(
                    (semantic_class(pair) in new)
                    == (pair in row["unexpected_collision_pairs"])
                    for pair in row["contact_pairs"]
                )
                zero_policy_candidate &= (
                    row["provider_requests"] == 0
                    and row["candidate_execution"] == 0
                )

            parent_poses = repeat_summary["parent_poses"]
            bowl_origin = np.asarray(
                parent_poses["black_bowl"]["position_xyz_m"], dtype=np.float64
            )
            ramekin_origin = np.asarray(
                parent_poses["ramekin"]["position_xyz_m"], dtype=np.float64
            )
            plate_origin = np.asarray(
                parent_poses["plate"]["position_xyz_m"], dtype=np.float64
            )
            bowl_translation = [
                float(np.linalg.norm(pos(row, "black_bowl") - bowl_origin))
                for row in steps
            ]
            bowl_vertical = [
                abs(float(pos(row, "black_bowl")[2] - bowl_origin[2]))
                for row in steps
            ]
            ramekin_translation = [
                float(np.linalg.norm(pos(row, "ramekin") - ramekin_origin))
                for row in steps
            ]
            plate_translation = [
                float(np.linalg.norm(pos(row, "plate") - plate_origin))
                for row in steps
            ]
            raw_checks = {
                "step_count_exact": len(steps) == 60,
                "maximum_bowl_translation": max(bowl_translation)
                <= gates["maximum_bowl_translation_from_parent_m"],
                "maximum_bowl_vertical_displacement": max(bowl_vertical)
                <= gates["maximum_bowl_vertical_displacement_from_parent_m"],
                "maximum_source_support_translation": max(ramekin_translation)
                <= gates["maximum_source_support_translation_from_parent_m"],
                "maximum_goal_support_translation": max(plate_translation)
                <= gates["maximum_goal_support_translation_from_parent_m"],
                "support_contact_every_step": all(
                    row["bowl_ramekin_support_contact"] for row in steps
                ),
                "no_non_support_collision": all(
                    not row["unexpected_collision_pairs"] for row in steps
                ),
                "no_terminal_or_success": all(
                    not row["terminal"] and not row["task_success"] for row in steps
                ),
                "restore_exact": repeat_summary["restore_exact"],
            }
            raw_metrics = {
                "maximum_bowl_translation_from_parent_m": max(bowl_translation),
                "maximum_bowl_vertical_displacement_from_parent_m": max(
                    bowl_vertical
                ),
                "maximum_source_support_translation_from_parent_m": max(
                    ramekin_translation
                ),
                "maximum_goal_support_translation_from_parent_m": max(
                    plate_translation
                ),
            }
            runner_gate = repeat_summary["gate"]
            gate_rows_exact &= raw_checks == runner_gate["checks"] and all(
                abs(raw_metrics[key] - runner_gate[key]) <= 1e-12
                for key in raw_metrics
            )
            raw_pass = all(raw_checks.values())
            gate_rows_exact &= raw_pass == repeat_summary["pass"]
            repeat_passes.append(raw_pass)
        exact = len(set(repeat_sequence_hashes)) == 1
        repeat_exactness &= exact == parent_summary["repeat_sequence_hashes_exact"]
        recomputed_parent_pass[parent_id] = all(repeat_passes) and exact
        gate_rows_exact &= (
            recomputed_parent_pass[parent_id] == parent_summary["pass"]
        )

    stable = sum(recomputed_parent_pass.values())
    expected_route = (
        contract["global_routes"]["all_18_pass"]
        if stable == 18
        else contract["global_routes"]["any_parent_fails"]
    )
    expected_coordinates = {
        (parent["pilot_parent_id"], repeat, step)
        for parent in inventory
        for repeat in range(3)
        for step in range(60)
    }
    source_paths = {
        "repair_protocol": REPAIR,
        "repair_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json",
        "inventory": P1 / contract["parent_inventory"],
        "attempt2_t0": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json",
        "attempt2_t0_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
        "perturbation_implementation": ROOT
        / "c3g/experiments/c3g_p1_perturbation.py",
        "attempt1_helper_runner": ROOT
        / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py",
        "attempt2_runner": ROOT
        / "scripts/run_c3g_p1_t4_dynamic_stability_preflight_attempt2.py",
    }
    checks = {
        "report_self_hash": sha256_json(
            {key: value for key, value in report.items() if key != "report_sha256"}
        )
        == report["report_sha256"],
        "summaries_hash": sha256_file(summaries_path)
        == report["parent_summaries_sha256"],
        "source_hashes": report["source_sha256"]
        == {name: sha256_file(path) for name, path in source_paths.items()},
        "attempt2_identity": report["attempt"] == 2
        and report["attempt1_preserved"]
        and not report["automatic_retry"],
        "factorial_parents": len(summaries) == len(summary_by_id) == 18
        and set(summary_by_id) == {row["pilot_parent_id"] for row in inventory},
        "raw_coordinates": coordinates == expected_coordinates,
        "raw_hashes": raw_hashes_exact,
        "sequence_hashes": sequence_hashes_exact and repeat_exactness,
        "semantic_classes_recomputed": class_rows_exact,
        "new_pairs_recomputed": new_pair_rows_exact,
        "gates_recomputed": gate_rows_exact,
        "route_recomputed": report["status"] == expected_route
        and report["dynamically_stable"] == stable
        and report["dynamically_unstable"] == 18 - stable,
        "zero_policy_candidate": zero_policy_candidate
        and report["provider_requests"] == 0
        and report["candidate_execution"] == 0
        and not report["formal_k8_resumed"],
    }
    passed = sum(checks.values())
    validation = {
        "schema_version": (
            "c3g_p1_t4_dynamic_stability_attempt2_independent_validation_v1"
        ),
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "observed_route": report["status"],
        "dynamically_stable": stable,
        "dynamically_unstable": 18 - stable,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_execution": 0,
    }
    OUTPUT.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": validation["status"],
                "checks": f"{passed}/{len(checks)}",
                "route": report["status"],
            }
        )
    )
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
