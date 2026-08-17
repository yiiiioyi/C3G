#!/usr/bin/env python3
"""Independently recompute the P1 dynamic-stability result from raw step rows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
DIAGNOSIS_DIR = (
    P1 / "p1_t4_execution" / "p1_t4_all_fail_mechanism_diagnosis_v1"
)
DEFAULT_OUTPUT = P1 / "p1_t4_dynamic_stability_preflight_v1"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def pos(row: dict, label: str) -> np.ndarray:
    return np.asarray(row["poses"][label]["position_xyz_m"], dtype=np.float64)


def pair_is(pair: dict, first: str, second: str) -> bool:
    return {pair["object_a"], pair["object_b"]} == {first, second}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    validation_path = output / "P1_T4_DYNAMIC_STABILITY_INDEPENDENT_VALIDATION.json"
    if validation_path.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_VALIDATION_NOT_FRESH")
    report_path = output / "P1_T4_DYNAMIC_STABILITY_PREFLIGHT_REPORT.json"
    summaries_path = output / "P1_T4_DYNAMIC_STABILITY_PARENT_SUMMARIES.jsonl"
    report = json.loads(report_path.read_text())
    summaries = jsonl(summaries_path)
    protocol = json.loads(
        (DIAGNOSIS_DIR / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json").read_text()
    )
    inventory = jsonl(P1 / protocol["parent_inventory"])
    summary_by_id = {row["pilot_parent_id"]: row for row in summaries}

    recomputed: dict[str, dict] = {}
    raw_hashes_exact = True
    raw_coordinates = set()
    zero_policy_candidate = True
    for parent in inventory:
        parent_id = parent["pilot_parent_id"]
        parent_summary = summary_by_id[parent_id]
        repeat_results = []
        for repeat in range(3):
            repeat_dir = output / "parents" / parent_id / f"repeat-{repeat}"
            step_path = repeat_dir / "step_rows.jsonl"
            repeat_summary = json.loads((repeat_dir / "repeat_summary.json").read_text())
            steps = jsonl(step_path)
            raw_hashes_exact &= sha256_file(step_path) == repeat_summary["step_rows_sha256"]
            raw_coordinates.update(
                (row["pilot_parent_id"], row["repeat"], row["passive_step"])
                for row in steps
            )
            zero_policy_candidate &= all(
                row["provider_requests"] == 0 and row["candidate_execution"] == 0
                for row in steps
            )
            runner_gate = repeat_summary["gate"]
            parent_poses = repeat_summary["parent_poses"]
            displacement = {
                label: [
                    float(
                        np.linalg.norm(
                            pos(row, label)
                            - np.asarray(
                                parent_poses[label]["position_xyz_m"],
                                dtype=np.float64,
                            )
                        )
                    )
                    for row in steps
                ]
                for label in ("black_bowl", "ramekin", "plate")
            }
            bowl_origin_z = float(
                parent_poses["black_bowl"]["position_xyz_m"][2]
            )
            vertical = [
                abs(float(pos(row, "black_bowl")[2] - bowl_origin_z))
                for row in steps
            ]
            support = all(
                any(
                    pair_is(pair, "black_bowl", "ramekin")
                    for pair in row["contact_pairs"]
                )
                for row in steps
            )
            no_unexpected = all(not row["unexpected_collision_pairs"] for row in steps)
            no_terminal = all(
                not row["terminal"] and not row["task_success"] for row in steps
            )
            categorical = (
                len(steps) == 60
                and support
                and no_unexpected
                and no_terminal
                and repeat_summary["restore_exact"]
            )
            bounds_exact = (
                abs(
                    max(displacement["black_bowl"])
                    - runner_gate["maximum_bowl_translation_from_parent_m"]
                )
                <= 1e-12
                and abs(
                    max(vertical)
                    - runner_gate[
                        "maximum_bowl_vertical_displacement_from_parent_m"
                    ]
                )
                <= 1e-12
                and abs(
                    max(displacement["ramekin"])
                    - runner_gate[
                        "maximum_source_support_translation_from_parent_m"
                    ]
                )
                <= 1e-12
                and abs(
                    max(displacement["plate"])
                    - runner_gate[
                        "maximum_goal_support_translation_from_parent_m"
                    ]
                )
                <= 1e-12
            )
            numeric_pass = (
                max(displacement["black_bowl"])
                <= protocol["parent_pass_gates"][
                    "maximum_bowl_translation_from_parent_m"
                ]
                and max(vertical)
                <= protocol["parent_pass_gates"][
                    "maximum_bowl_vertical_displacement_from_parent_m"
                ]
                and max(displacement["ramekin"])
                <= protocol["parent_pass_gates"][
                    "maximum_source_support_translation_from_parent_m"
                ]
                and max(displacement["plate"])
                <= protocol["parent_pass_gates"][
                    "maximum_goal_support_translation_from_parent_m"
                ]
            )
            recomputed_pass = categorical and numeric_pass
            repeat_results.append(
                {
                    "repeat": repeat,
                    "categorical_gates": categorical,
                    "bounds_exact": bounds_exact,
                    "recomputed_pass": recomputed_pass,
                    "runner_pass": repeat_summary["pass"],
                    "sequence_sha256": repeat_summary["sequence_sha256"],
                }
            )
        recomputed[parent_id] = {
            "repeat_results": repeat_results,
            "sequence_exact": len(
                {row["sequence_sha256"] for row in repeat_results}
            )
            == 1,
            "runner_parent_pass": parent_summary["pass"],
        }

    stable = sum(row["pass"] for row in summaries)
    expected_route = (
        protocol["global_routes"]["all_18_pass"]
        if stable == 18
        else protocol["global_routes"]["any_parent_fails"]
    )
    expected_coordinates = {
        (parent["pilot_parent_id"], repeat, step)
        for parent in inventory
        for repeat in range(3)
        for step in range(60)
    }
    checks = {
        "report_self_hash": sha256_json(
            {key: value for key, value in report.items() if key != "report_sha256"}
        )
        == report["report_sha256"],
        "summary_hash": sha256_file(summaries_path)
        == report["parent_summaries_sha256"],
        "source_hashes": all(
            sha256_file(
                {
                    "protocol": DIAGNOSIS_DIR
                    / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json",
                    "inventory": P1 / protocol["parent_inventory"],
                    "t0": P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0.json",
                    "t0_validation": P1
                    / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
                    "perturbation_implementation": ROOT
                    / "c3g/experiments/c3g_p1_perturbation.py",
                    "runner": ROOT
                    / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py",
                }[name]
            )
            == digest
            for name, digest in report["source_sha256"].items()
        ),
        "parent_factorial_exact": len(summaries) == 18
        and len(summary_by_id) == 18
        and set(summary_by_id) == {row["pilot_parent_id"] for row in inventory},
        "raw_coordinate_complete": raw_coordinates == expected_coordinates,
        "raw_file_hashes": raw_hashes_exact,
        "zero_policy_candidate": zero_policy_candidate
        and report["provider_requests"] == 0
        and report["candidate_execution"] == 0,
        "no_retry_or_formal_resume": not report["automatic_retry"]
        and not report["formal_k8_resumed"],
        "repeat_exact_recomputed": all(
            row["sequence_exact"] == summary_by_id[parent_id]["repeat_sequence_hashes_exact"]
            for parent_id, row in recomputed.items()
        ),
        "raw_bounds_exact": all(
            repeat["bounds_exact"]
            for row in recomputed.values()
            for repeat in row["repeat_results"]
        ),
        "repeat_gate_recomputed": all(
            repeat["recomputed_pass"] == repeat["runner_pass"]
            for row in recomputed.values()
            for repeat in row["repeat_results"]
        ),
        "route_recomputed": report["status"] == expected_route
        and report["dynamically_stable"] == stable
        and report["dynamically_unstable"] == 18 - stable,
    }
    passed = sum(checks.values())
    validation = {
        "schema_version": "c3g_p1_t4_dynamic_stability_independent_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-V",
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
    validation_path.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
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
