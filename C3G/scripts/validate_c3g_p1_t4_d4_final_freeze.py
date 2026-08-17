#!/usr/bin/env python3
"""Independent raw-row validation and final D4 range-freeze publication."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
RUN = P1 / "p1_t4_d4_t4_final_validation_v1"
REPORT = RUN / "P1_T4_D4_T4_FINAL_REPORT.json"
T0 = P1 / "P1_T4_D4_T4_EXECUTION_T0.json"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
OUTPUT = RUN / "P1_T4_D4_T4_INDEPENDENT_VALIDATION.json"
FREEZE = P1 / "P1_PERTURBATION_RANGE_FROZEN.json"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def pos(row: dict, label: str) -> np.ndarray:
    return np.asarray(row["poses"][label]["position_xyz_m"], dtype=np.float64)


def main() -> int:
    if OUTPUT.exists() or FREEZE.exists():
        raise SystemExit("P1_T4_D4_T4_VALIDATION_NOT_FRESH")
    report = json.loads(REPORT.read_text())
    t0 = json.loads(T0.read_text())
    gates = t0["physical_gates"]
    inventory = jsonl(INVENTORY)
    expected_ids = [f"P1D4R-{index:02d}" for index in range(18)]
    coordinates: set[tuple[str, int, int]] = set()
    raw_hashes = True
    sequence_hashes = True
    contact_evidence = True
    gates_exact = True
    zero_external = True
    cells = []
    for parent in inventory:
        parent_id = parent["pilot_parent_id"]
        parent_dir = RUN / "parents" / parent_id
        runner_parent = json.loads((parent_dir / "probe_summary.json").read_text())
        repeat_passes = []
        sequences = []
        for repeat in range(3):
            repeat_dir = parent_dir / f"repeat-{repeat}"
            step_path = repeat_dir / "step_rows.jsonl"
            summary = json.loads((repeat_dir / "repeat_summary.json").read_text())
            steps = jsonl(step_path)
            raw_hashes &= sha256_file(step_path) == summary["step_rows_sha256"]
            sequence = sha256_json(
                [
                    {key: value for key, value in row.items() if key != "repeat"}
                    for row in steps
                ]
            )
            sequences.append(sequence)
            sequence_hashes &= sequence == summary["sequence_sha256"]
            coordinates.update(
                (parent_id, repeat, row["passive_step"]) for row in steps
            )
            baseline = {tuple(value) for value in summary["baseline_contact_classes"]}
            for row in steps:
                current = {
                    tuple(sorted((pair["object_a"], pair["object_b"])))
                    for pair in row["contact_pairs"]
                }
                recorded_current = {
                    tuple(value) for value in row["current_contact_classes"]
                }
                recorded_new = {tuple(value) for value in row["new_contact_classes"]}
                unexpected = {
                    tuple(sorted((pair["object_a"], pair["object_b"])))
                    for pair in row["unexpected_collision_pairs"]
                }
                contact_evidence &= (
                    current == recorded_current
                    and current - baseline == recorded_new == unexpected
                )
                zero_external &= (
                    row["provider_requests"] == 0
                    and row["candidate_execution"] == 0
                    and row["formal_k8_execution"] == 0
                    and row["environment_action"] == [0, 0, 0, 0, 0, 0, -1]
                )
            origin = summary["parent_poses"]
            bowl0 = np.asarray(
                origin["black_bowl"]["position_xyz_m"], dtype=np.float64
            )
            source0 = np.asarray(
                origin["ramekin"]["position_xyz_m"], dtype=np.float64
            )
            goal0 = np.asarray(origin["plate"]["position_xyz_m"], dtype=np.float64)
            bowl = [
                float(np.linalg.norm(pos(row, "black_bowl") - bowl0)) for row in steps
            ]
            vertical = [
                abs(float(pos(row, "black_bowl")[2] - bowl0[2])) for row in steps
            ]
            source = [
                float(np.linalg.norm(pos(row, "ramekin") - source0)) for row in steps
            ]
            goal = [
                float(np.linalg.norm(pos(row, "plate") - goal0)) for row in steps
            ]
            checks = {
                "step_count_exact": len(steps) == 60,
                "maximum_bowl_translation": max(bowl)
                <= gates["maximum_bowl_translation_from_parent_m"],
                "maximum_bowl_vertical_displacement": max(vertical)
                <= gates["maximum_bowl_vertical_displacement_from_parent_m"],
                "maximum_source_support_translation": max(source)
                <= gates["maximum_source_support_translation_from_parent_m"],
                "maximum_goal_support_translation": max(goal)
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
                "restore_exact": summary["restore_exact"],
            }
            repeat_pass = all(checks.values())
            gates_exact &= checks == summary["gate"]["checks"]
            gates_exact &= repeat_pass == summary["pass"]
            repeat_passes.append(repeat_pass)
        repeat_exact = len(set(sequences)) == 1
        parent_pass = all(repeat_passes) and repeat_exact
        sequence_hashes &= repeat_exact
        gates_exact &= (
            parent_pass == runner_parent["pass"]
            and repeat_exact == runner_parent["repeat_sequence_hashes_exact"]
        )
        cells.append(
            {
                "pilot_parent_id": parent_id,
                "source_parent_id": parent["source_parent_id"],
                "perturbation_type": parent["perturbation_type"],
                "severity": parent["severity"],
                "direction_sign": parent["direction_sign"],
                "magnitude_m": parent["magnitude_m"],
                "pass": parent_pass,
                "status": (
                    "DYNAMICALLY_STABLE"
                    if parent_pass
                    else "DYNAMICALLY_UNSTABLE"
                ),
                "repeat_sequence_hashes_exact": repeat_exact,
            }
        )
    source_tree = ast.parse(Path(__file__).read_text())
    imports = {
        node.module or ""
        for node in ast.walk(source_tree)
        if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in ast.walk(source_tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    expected_coordinates = {
        (parent_id, repeat, step)
        for parent_id in expected_ids
        for repeat in range(3)
        for step in range(60)
    }
    stable = sum(row["pass"] for row in cells)
    route = (
        "P1_PERTURBATION_RANGE_FROZEN"
        if stable == 18
        else "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED"
    )
    checks = {
        "no_runner_import": not any("run_c3g" in name for name in imports),
        "report_self_hash": sha256_json(
            {key: value for key, value in report.items() if key != "report_sha256"}
        )
        == report["report_sha256"],
        "inventory_ids_hash": [row["pilot_parent_id"] for row in inventory]
        == expected_ids
        and sha256_file(INVENTORY) == report["inventory_sha256"],
        "complete_18x3x60": coordinates == expected_coordinates,
        "raw_hashes": raw_hashes,
        "repeat_sequences_exact": sequence_hashes,
        "contact_evidence_recomputed": contact_evidence,
        "physical_gates_recomputed": gates_exact,
        "all_18_stable": stable == 18,
        "route_recomputed": route == report["status"]
        == "P1_PERTURBATION_RANGE_FROZEN",
        "zero_external_or_outcome_use": zero_external
        and report["provider_requests"] == 0
        and report["candidate_execution"] == 0
        and report["candidate_outcome_reads"] == 0
        and report["k8_outcome_reads"] == 0
        and report["formal_k8_execution"] == 0
        and not report["formal_k8_started"]
        and not report["automatic_retry"],
    }
    passed = sum(checks.values())
    validation = {
        "schema_version": "c3g_p1_t4_d4_t4_independent_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T4-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "published_route": route if passed == len(checks) else None,
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "stable_parents": stable,
        "parents": 18,
        "raw_passive_steps": len(coordinates),
        "cells": cells,
        "provider_requests": 0,
        "candidate_execution": 0,
        "formal_k8_execution": 0,
        "env_steps": 0,
    }
    OUTPUT.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    if validation["status"] == "PASS":
        freeze = {
            "schema_version": "c3g_p1_perturbation_range_frozen_v1",
            "status": "P1_PERTURBATION_RANGE_FROZEN",
            "range_version": "P1_D4_V3",
            "inventory": INVENTORY.name,
            "inventory_sha256": sha256_file(INVENTORY),
            "object_translation_levels_m": {
                severity: next(
                    row["magnitude_m"]
                    for row in inventory
                    if row["perturbation_type"] == "object_translation"
                    and row["severity"] == severity
                )
                for severity in ("mild", "medium", "severe")
            },
            "source_support_translation_levels_m": {
                severity: next(
                    row["magnitude_m"]
                    for row in inventory
                    if row["perturbation_type"] == "source_support_translation"
                    and row["severity"] == severity
                )
                for severity in ("mild", "medium", "severe")
            },
            "goal_support_translation_levels_m": {
                severity: next(
                    row["magnitude_m"]
                    for row in inventory
                    if row["perturbation_type"] == "goal_support_translation"
                    and row["severity"] == severity
                )
                for severity in ("mild", "medium", "severe")
            },
            "final_validation": {
                "parents": 18,
                "stable": 18,
                "repeats": 54,
                "passive_steps": len(coordinates),
                "provider_requests": 0,
                "candidate_execution": 0,
                "k8_outcome_reads": 0,
                "formal_k8_execution": 0,
            },
            "formal_k8_started": False,
            "source_sha256": {
                "t4_report": sha256_file(REPORT),
                "t4_independent_validation": sha256_file(OUTPUT),
                "inventory": sha256_file(INVENTORY),
            },
        }
        freeze["freeze_sha256"] = sha256_json(freeze)
        FREEZE.write_text(json.dumps(freeze, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": validation["status"],
                "checks": f"{passed}/{len(checks)}",
                "route": validation["published_route"],
            }
        )
    )
    return 0 if validation["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
