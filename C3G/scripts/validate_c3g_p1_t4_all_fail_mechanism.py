#!/usr/bin/env python3
"""Independent validation of the P1P-02 dynamic-instability diagnosis."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_json


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def collision_pair_mentions(pair: dict, token: str) -> bool:
    return any(token in str(pair.get(field, "")).lower() for field in ("object_a", "object_b"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--p1-dir", type=Path, default=DEFAULT_P1)
    args = parser.parse_args()
    p1 = args.p1_dir.resolve()
    execution = p1 / "p1_t4_execution"
    output = execution / "p1_t4_all_fail_mechanism_diagnosis_v1"
    diagnosis = json.loads(
        (output / "P1_T4_ALL_FAIL_MECHANISM_DIAGNOSIS.json").read_text()
    )
    protocol = json.loads(
        (output / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json").read_text()
    )
    inventory = {
        row["pilot_parent_id"]: row
        for row in jsonl(p1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl")
    }

    arrays = []
    first_contacts = []
    first_violations = []
    early_gripper_collisions = 0
    first_table_collisions = []
    unique_action_sequences = set()
    repeat_hashes_exact = True
    for candidate in range(8):
        repeat_metrics = []
        for repeat in range(3):
            directory = (
                execution
                / "branches/oc/row-39"
                / f"candidate-{candidate:02d}"
                / f"repeat-{repeat}"
            )
            steps = jsonl(directory / "step_rows.jsonl")
            summary = json.loads((directory / "branch_summary.json").read_text())
            early = steps[:47]
            vertical = np.asarray(
                [
                    row["evidence"]["bowl_vertical_displacement_from_initial"]
                    for row in early
                ],
                dtype=np.float64,
            )
            violation = next(
                (
                    row["branch_step_index"]
                    for row in early
                    if abs(
                        row["evidence"]["bowl_vertical_displacement_from_initial"]
                    )
                    > 0.005
                ),
                None,
            )
            contact = next(
                (
                    row["branch_step_index"]
                    for row in steps
                    if row["evidence"]["gripper_to_bowl_contact"]
                ),
                None,
            )
            repeat_metrics.append(
                (
                    violation,
                    contact,
                    summary["terminal_success"],
                    summary["failure_type"],
                    summary["action_sequence_hash"],
                    float(vertical[-1]),
                )
            )
            if repeat == 0:
                arrays.append(vertical)
                first_contacts.append(contact)
                first_violations.append(violation)
                early_gripper_collisions += sum(
                    any(
                        collision_pair_mentions(pair, "gripper")
                        for pair in row["evidence"]["object_attributed_collision_pairs"]
                    )
                    for row in early
                )
                first_table_collisions.append(
                    next(
                        (
                            row["branch_step_index"]
                            for row in steps
                            if any(
                                collision_pair_mentions(pair, "table")
                                and collision_pair_mentions(pair, "black_bowl")
                                for pair in row["evidence"]["object_attributed_collision_pairs"]
                            )
                        ),
                        None,
                    )
                )
                unique_action_sequences.add(
                    json.dumps(
                        [row["environment_action"] for row in early],
                        separators=(",", ":"),
                    )
                )
        repeat_hashes_exact &= len(set(repeat_metrics)) == 1

    matrix = np.stack(arrays)
    spread = float(np.max(np.ptp(matrix, axis=0)))
    nonnull_contacts = [value for value in first_contacts if value is not None]
    first = diagnosis["primary_finding"]
    checks = {
        "diagnosis_self_hash": sha256_json(
            {k: v for k, v in diagnosis.items() if k != "diagnosis_sha256"}
        )
        == diagnosis["diagnosis_sha256"],
        "protocol_self_hash": sha256_json(
            {k: v for k, v in protocol.items() if k != "protocol_sha256"}
        )
        == protocol["protocol_sha256"],
        "p1p02_identity": inventory["P1P-02"]["canonical_row"] == 39
        and inventory["P1P-02"]["magnitude_m"] == 0.0075,
        "repeat_metrics_exact": repeat_hashes_exact,
        "dynamic_violation_step": set(first_violations) == {27}
        and first["first_abs_vertical_displacement_gt_5mm_step"] == 27,
        "contact_after_violation": min(nonnull_contacts) == 50
        and first["first_contact_step_minimum"] == 50,
        "cross_arm_drift_exact": spread < 1e-8
        and abs(spread - first["cross_arm_vertical_spread_first_47_m"]) < 1e-15,
        "different_actions_same_drift": len(unique_action_sequences) > 1
        and first["unique_early_action_sequences"] == len(unique_action_sequences),
        "no_early_gripper_collision": early_gripper_collisions == 0
        and first["early_gripper_attributed_collision_steps"] == 0,
        "bowl_hits_table_after_drift": set(first_table_collisions) == {28}
        and first["first_bowl_table_collision_step"] == 28,
        "revised_disposition": not diagnosis["revised_scientific_disposition"][
            "generator_coverage_gap_established"
        ]
        and diagnosis["revised_scientific_disposition"][
            "perturbation_implementation_repair_required"
        ],
        "repair_gate_exact": protocol["execution"]["passive_hold_steps"] == 60
        and protocol["parent_pass_gates"][
            "maximum_bowl_translation_from_parent_m"
        ]
        == 0.005
        and protocol["execution"]["policy_provider_requests"] == 0
        and protocol["execution"]["candidate_execution"] == 0,
        "repair_fail_closed": protocol["global_routes"]["any_parent_fails"]
        == "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED"
        and not protocol["selection_firewall"][
            "range_or_parent_replacement_in_this_protocol"
        ],
        "zero_new_work": all(value == 0 for value in diagnosis["boundaries"].values()),
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_all_fail_mechanism_independent_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D1-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "independent_recomputed": {
            "first_dynamic_violation_step": sorted(set(first_violations)),
            "earliest_contact_step": min(nonnull_contacts),
            "cross_arm_vertical_spread_first_47_m": spread,
            "unique_action_sequences_first_47": len(unique_action_sequences),
        },
        "simulator_resets": 0,
        "provider_requests": 0,
    }
    (
        output / "P1_T4_ALL_FAIL_MECHANISM_INDEPENDENT_VALIDATION.json"
    ).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
