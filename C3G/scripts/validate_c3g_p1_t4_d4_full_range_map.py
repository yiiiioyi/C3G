#!/usr/bin/env python3
"""Independent T2 recomputation of the complete 18-parent passive range map.

This module deliberately does not import either D4 or Attempt 2 runner code.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PREFIX = P1 / "p1_t4_dynamic_stability_preflight_attempt_2"
SUFFIX = P1 / "p1_t4_d4_range_map_attempt_2"
INVENTORY = P1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl"
PROTOCOL = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
OUTPUT = P1 / "p1_t4_d4_t2_independent_range_map_v1"


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def atomic_json(path: Path, payload: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)
    )
    temporary.replace(path)


def semantic_class(pair: dict[str, Any]) -> tuple[str, str]:
    return tuple(sorted((str(pair["object_a"]), str(pair["object_b"]))))


def position(row: dict[str, Any], label: str) -> np.ndarray:
    return np.asarray(row["poses"][label]["position_xyz_m"], dtype=np.float64)


def first_step(values: list[bool]) -> int | None:
    return next((index for index, value in enumerate(values) if value), None)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T2_OUTPUT_NOT_FRESH")
    OUTPUT.mkdir(parents=True)
    inventory = jsonl(INVENTORY)
    gates = json.loads(PROTOCOL.read_text())["unchanged_contract"][
        "all_numeric_parent_pass_gates"
    ]
    expected_ids = [f"P1P-{index:02d}" for index in range(18)]
    if [row["pilot_parent_id"] for row in inventory] != expected_ids:
        raise SystemExit("P1_T4_D4_T2_INVENTORY_DRIFT")

    cells: list[dict[str, Any]] = []
    all_raw_hashes_exact = True
    all_sequence_hashes_exact = True
    all_runner_gates_exact = True
    all_contact_evidence_exact = True
    all_zero_external = True
    coordinates: set[tuple[str, int, int]] = set()
    input_hashes: dict[str, str] = {}

    for parent in inventory:
        parent_id = parent["pilot_parent_id"]
        run_root = PREFIX if int(parent_id[-2:]) < 3 else SUFFIX
        parent_dir = run_root / "parents" / parent_id
        runner_parent = json.loads((parent_dir / "parent_summary.json").read_text())
        input_hashes[f"{parent_id}_summary"] = sha256_file(
            parent_dir / "parent_summary.json"
        )
        repeat_rows: list[dict[str, Any]] = []
        sequence_hashes: list[str] = []
        for repeat in range(3):
            repeat_dir = parent_dir / f"repeat-{repeat}"
            step_path = repeat_dir / "step_rows.jsonl"
            summary_path = repeat_dir / "repeat_summary.json"
            steps = jsonl(step_path)
            runner_repeat = json.loads(summary_path.read_text())
            input_hashes[f"{parent_id}_r{repeat}_rows"] = sha256_file(step_path)
            input_hashes[f"{parent_id}_r{repeat}_summary"] = sha256_file(summary_path)
            all_raw_hashes_exact &= (
                runner_repeat["step_rows_sha256"] == sha256_file(step_path)
            )
            sequence_hash = sha256_json(
                [
                    {key: value for key, value in row.items() if key != "repeat"}
                    for row in steps
                ]
            )
            sequence_hashes.append(sequence_hash)
            all_sequence_hashes_exact &= (
                sequence_hash == runner_repeat["sequence_sha256"]
            )
            coordinates.update(
                (parent_id, repeat, int(row["passive_step"])) for row in steps
            )

            baseline = {
                tuple(value) for value in runner_repeat["baseline_contact_classes"]
            }
            contact_rows_exact = True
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
                contact_rows_exact &= (
                    baseline == recorded_baseline
                    and current == recorded_current
                    and new == recorded_new == unexpected
                )
                all_zero_external &= (
                    row["provider_requests"] == 0
                    and row["candidate_execution"] == 0
                    and row["environment_action"] == [0, 0, 0, 0, 0, 0, -1]
                )
                if "formal_k8_execution" in row:
                    all_zero_external &= row["formal_k8_execution"] == 0
            all_contact_evidence_exact &= contact_rows_exact

            origins = runner_repeat["parent_poses"]
            bowl_origin = np.asarray(
                origins["black_bowl"]["position_xyz_m"], dtype=np.float64
            )
            source_origin = np.asarray(
                origins["ramekin"]["position_xyz_m"], dtype=np.float64
            )
            goal_origin = np.asarray(
                origins["plate"]["position_xyz_m"], dtype=np.float64
            )
            bowl_translation = [
                float(np.linalg.norm(position(row, "black_bowl") - bowl_origin))
                for row in steps
            ]
            bowl_vertical = [
                abs(float(position(row, "black_bowl")[2] - bowl_origin[2]))
                for row in steps
            ]
            source_translation = [
                float(np.linalg.norm(position(row, "ramekin") - source_origin))
                for row in steps
            ]
            goal_translation = [
                float(np.linalg.norm(position(row, "plate") - goal_origin))
                for row in steps
            ]
            events = {
                "restore_mismatch": (
                    -1 if not bool(runner_repeat["restore_exact"]) else None
                ),
                "support_loss": first_step(
                    [not bool(row["bowl_ramekin_support_contact"]) for row in steps]
                ),
                "bowl_translation_threshold": first_step(
                    [
                        value > gates["maximum_bowl_translation_from_parent_m"]
                        for value in bowl_translation
                    ]
                ),
                "bowl_vertical_threshold": first_step(
                    [
                        value
                        > gates["maximum_bowl_vertical_displacement_from_parent_m"]
                        for value in bowl_vertical
                    ]
                ),
                "source_support_translation_threshold": first_step(
                    [
                        value
                        > gates["maximum_source_support_translation_from_parent_m"]
                        for value in source_translation
                    ]
                ),
                "goal_support_translation_threshold": first_step(
                    [
                        value
                        > gates["maximum_goal_support_translation_from_parent_m"]
                        for value in goal_translation
                    ]
                ),
                "new_contact": first_step(
                    [bool(row["unexpected_collision_pairs"]) for row in steps]
                ),
                "terminal_or_success": first_step(
                    [bool(row["terminal"] or row["task_success"]) for row in steps]
                ),
                "short_sequence": len(steps) if len(steps) != 60 else None,
            }
            checks = {
                "step_count_exact": len(steps) == 60,
                "maximum_bowl_translation": max(bowl_translation)
                <= gates["maximum_bowl_translation_from_parent_m"],
                "maximum_bowl_vertical_displacement": max(bowl_vertical)
                <= gates["maximum_bowl_vertical_displacement_from_parent_m"],
                "maximum_source_support_translation": max(source_translation)
                <= gates["maximum_source_support_translation_from_parent_m"],
                "maximum_goal_support_translation": max(goal_translation)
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
                "restore_exact": bool(runner_repeat["restore_exact"]),
            }
            metrics = {
                "maximum_bowl_translation_from_parent_m": max(bowl_translation),
                "maximum_bowl_vertical_displacement_from_parent_m": max(
                    bowl_vertical
                ),
                "maximum_source_support_translation_from_parent_m": max(
                    source_translation
                ),
                "maximum_goal_support_translation_from_parent_m": max(
                    goal_translation
                ),
            }
            repeat_pass = all(checks.values())
            runner_gate = runner_repeat["gate"]
            all_runner_gates_exact &= (
                runner_gate["checks"] == checks
                and runner_repeat["pass"] == repeat_pass
                and all(
                    abs(metrics[key] - float(runner_gate[key])) <= 1e-12
                    for key in metrics
                )
            )
            instability_steps = {
                name: step for name, step in events.items() if step is not None
            }
            first_instability_step = (
                min(instability_steps.values()) if instability_steps else None
            )
            first_mechanisms = sorted(
                name
                for name, step in instability_steps.items()
                if step == first_instability_step
            )
            repeat_rows.append(
                {
                    "repeat": repeat,
                    "pass": repeat_pass,
                    "checks": checks,
                    "metrics": metrics,
                    "events": events,
                    "first_instability_step": first_instability_step,
                    "first_instability_mechanisms": first_mechanisms,
                    "sequence_sha256": sequence_hash,
                    "raw_rows_sha256": sha256_file(step_path),
                }
            )

        repeat_equality = len(set(sequence_hashes)) == 1
        parent_pass = all(row["pass"] for row in repeat_rows) and repeat_equality
        all_runner_gates_exact &= (
            runner_parent["pass"] == parent_pass
            and runner_parent["repeat_sequence_hashes_exact"] == repeat_equality
        )
        parent_instabilities = [
            (row["first_instability_step"], row["first_instability_mechanisms"])
            for row in repeat_rows
            if row["first_instability_step"] is not None
        ]
        first_parent_step = (
            min(value[0] for value in parent_instabilities)
            if parent_instabilities
            else None
        )
        first_parent_mechanisms = sorted(
            {
                mechanism
                for step, mechanisms in parent_instabilities
                if step == first_parent_step
                for mechanism in mechanisms
            }
        )
        cells.append(
            {
                "schema_version": "c3g_p1_t4_d4_t2_stability_cell_v1",
                "pilot_parent_id": parent_id,
                "canonical_row": int(parent["canonical_row"]),
                "perturbation_type": parent["perturbation_type"],
                "severity": parent["severity"],
                "direction_sign": int(parent["direction_sign"]),
                "magnitude_m": float(parent["magnitude_m"]),
                "status": (
                    "DYNAMICALLY_STABLE"
                    if parent_pass
                    else "DYNAMICALLY_UNSTABLE"
                ),
                "pass": parent_pass,
                "repeat_sequence_hashes_exact": repeat_equality,
                "first_instability_step": first_parent_step,
                "first_instability_mechanisms": first_parent_mechanisms,
                "repeat_evidence": repeat_rows,
                "source": (
                    "ATTEMPT2_VERIFIED_PREFIX"
                    if int(parent_id[-2:]) < 3
                    else "D4_T1_ATTEMPT2_FRESH_SUFFIX"
                ),
            }
        )

    expected_coordinates = {
        (parent_id, repeat, step)
        for parent_id in expected_ids
        for repeat in range(3)
        for step in range(60)
    }
    source_tree = ast.parse(Path(__file__).read_text())
    imported_modules = {
        node.module or ""
        for node in ast.walk(source_tree)
        if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in ast.walk(source_tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    no_runner_imports = not any("run_c3g" in name for name in imported_modules)
    stable = sum(row["pass"] for row in cells)
    unstable = [row for row in cells if not row["pass"]]
    checks = {
        "no_runner_implementation_imported": no_runner_imports,
        "complete_18_cell_factorial": len(cells) == 18
        and {row["pilot_parent_id"] for row in cells} == set(expected_ids),
        "complete_18x3x60_coordinates": coordinates == expected_coordinates,
        "raw_file_hashes_recomputed": all_raw_hashes_exact,
        "repeat_sequence_hashes_recomputed": all_sequence_hashes_exact
        and all(row["repeat_sequence_hashes_exact"] for row in cells),
        "contact_evidence_recomputed": all_contact_evidence_exact,
        "physical_gates_recomputed": all_runner_gates_exact,
        "zero_provider_candidate_k8": all_zero_external,
        "verified_prefix_reused_only": all(
            row["source"] == "ATTEMPT2_VERIFIED_PREFIX"
            for row in cells[:3]
        ),
        "unpublished_p1p03_temp_excluded": cells[3]["source"]
        == "D4_T1_ATTEMPT2_FRESH_SUFFIX",
    }
    passed = sum(checks.values())
    cells_path = OUTPUT / "P1_T4_D4_T2_STABILITY_MAP.jsonl"
    atomic_jsonl(cells_path, cells)
    map_by_type = {
        perturbation_type: {
            severity: {
                str(sign): next(
                    row
                    for row in cells
                    if row["perturbation_type"] == perturbation_type
                    and row["severity"] == severity
                    and row["direction_sign"] == sign
                )["status"]
                for sign in (-1, 1)
            }
            for severity in ("mild", "medium", "severe")
        }
        for perturbation_type in (
            "object_translation",
            "source_support_translation",
            "goal_support_translation",
        )
    }
    report = {
        "schema_version": "c3g_p1_t4_d4_t2_independent_range_map_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T2",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "scientific_status": "P1_DYNAMIC_RANGE_REPAIR_REQUIRED"
        if unstable
        else "P1_DYNAMIC_RANGE_ALL_STABLE",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "parents": 18,
        "repeats": 54,
        "raw_passive_steps": len(coordinates),
        "dynamically_stable": stable,
        "dynamically_unstable": len(unstable),
        "unstable_cells": [
            {
                "pilot_parent_id": row["pilot_parent_id"],
                "perturbation_type": row["perturbation_type"],
                "severity": row["severity"],
                "direction_sign": row["direction_sign"],
                "magnitude_m": row["magnitude_m"],
                "first_instability_step": row["first_instability_step"],
                "first_instability_mechanisms": row[
                    "first_instability_mechanisms"
                ],
            }
            for row in unstable
        ],
        "stability_map": map_by_type,
        "provider_requests": 0,
        "candidate_execution": 0,
        "k8_outcome_fields_read": 0,
        "formal_k8_execution": 0,
        "simulator_resets": 0,
        "env_steps": 0,
        "source_sha256": {
            "inventory": sha256_file(INVENTORY),
            "protocol": sha256_file(PROTOCOL),
            "attempt2_prefix_validation": sha256_file(
                P1
                / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_STOP_INDEPENDENT_VALIDATION_V2.json"
            ),
            "d4_t1_report": sha256_file(
                SUFFIX / "P1_T4_D4_T1_RANGE_MAP_REPORT.json"
            ),
            "d4_t1_launch_log": sha256_file(
                P1 / "P1_T4_D4_T1_ATTEMPT2_LAUNCH.log"
            ),
            "t2_validator": sha256_file(Path(__file__)),
        },
        "input_evidence_sha256": input_hashes,
        "stability_map_sha256": sha256_file(cells_path),
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(OUTPUT / "P1_T4_D4_T2_INDEPENDENT_VALIDATION.json", report)

    markdown = [
        "# C3G-P1-T4-D4 T2 Independent Stability Map",
        "",
        f"- Verification: {report['status']} ({passed}/{len(checks)})",
        f"- Stable: {stable}/18",
        f"- Raw passive evidence: {len(coordinates)} steps",
        "- Provider/Candidate/K8 outcome use: 0/0/0",
        "",
        "| Type | Severity | Sign - | Sign + |",
        "|---|---|---:|---:|",
    ]
    for perturbation_type, severity_map in map_by_type.items():
        for severity, sign_map in severity_map.items():
            markdown.append(
                f"| {perturbation_type} | {severity} | "
                f"{sign_map['-1']} | {sign_map['1']} |"
            )
    markdown.extend(["", "## Unstable cells", ""])
    for row in report["unstable_cells"]:
        markdown.append(
            f"- {row['pilot_parent_id']}: first step "
            f"{row['first_instability_step']}, "
            f"{', '.join(row['first_instability_mechanisms'])}."
        )
    (OUTPUT / "P1_T4_D4_T2_STABILITY_MAP.md").write_text(
        "\n".join(markdown) + "\n"
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "checks": f"{passed}/{len(checks)}",
                "stable": f"{stable}/18",
                "unstable": [row["pilot_parent_id"] for row in unstable],
            }
        )
    )
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
