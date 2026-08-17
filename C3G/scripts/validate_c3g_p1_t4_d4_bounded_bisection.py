#!/usr/bin/env python3
"""Independently validate T3 raw probes, trajectory, and repaired inventory."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
RUN = P1 / "p1_t4_d4_t3_bounded_bisection_v1"
REPORT = RUN / "P1_T4_D4_T3_BISECTION_REPORT.json"
PROTOCOL = P1 / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL.json"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
OUTPUT = RUN / "P1_T4_D4_T3_INDEPENDENT_VALIDATION.json"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def pos(row: dict, label: str) -> np.ndarray:
    return np.asarray(row["poses"][label]["position_xyz_m"], dtype=np.float64)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T3_VALIDATION_NOT_FRESH")
    report = json.loads(REPORT.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    gates = protocol["physical_gates"]
    raw_coordinates: set[tuple[str, int, int]] = set()
    statuses: dict[str, bool] = {}
    raw_hashes = True
    sequences_exact = True
    gates_exact = True
    zero_external = True
    for target in protocol["bisection_contract"]["targets"]:
        source_id = target["source_parent_id"]
        low = float(target["lower_bound_m"])
        high = float(target["upper_bound_m"])
        for iteration in range(4):
            probe_id = f"D4B-{source_id}-I{iteration}"
            probe_dir = RUN / "probes" / probe_id
            probe = json.loads((probe_dir / "probe_summary.json").read_text())
            repeat_passes = []
            repeat_hashes = []
            for repeat in range(3):
                repeat_dir = probe_dir / f"repeat-{repeat}"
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
                repeat_hashes.append(sequence)
                raw_coordinates.update(
                    (probe_id, repeat, row["passive_step"]) for row in steps
                )
                origin = summary["parent_poses"]
                bowl0 = np.asarray(
                    origin["black_bowl"]["position_xyz_m"], dtype=np.float64
                )
                source0 = np.asarray(
                    origin["ramekin"]["position_xyz_m"], dtype=np.float64
                )
                goal0 = np.asarray(
                    origin["plate"]["position_xyz_m"], dtype=np.float64
                )
                bowl = [
                    float(np.linalg.norm(pos(row, "black_bowl") - bowl0))
                    for row in steps
                ]
                vertical = [
                    abs(float(pos(row, "black_bowl")[2] - bowl0[2])) for row in steps
                ]
                source = [
                    float(np.linalg.norm(pos(row, "ramekin") - source0))
                    for row in steps
                ]
                goal = [
                    float(np.linalg.norm(pos(row, "plate") - goal0))
                    for row in steps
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
                repeat_passes.append(repeat_pass)
                zero_external &= all(
                    row["provider_requests"] == 0
                    and row["candidate_execution"] == 0
                    and row["formal_k8_execution"] == 0
                    and row["environment_action"] == [0, 0, 0, 0, 0, 0, -1]
                    for row in steps
                )
            probe_pass = all(repeat_passes) and len(set(repeat_hashes)) == 1
            statuses[probe_id] = probe_pass
            sequences_exact &= (
                len(set(repeat_hashes)) == 1
                and probe["repeat_sequence_hashes_exact"]
            )
            gates_exact &= probe_pass == probe["pass"]
            midpoint = (low + high) / 2
            gates_exact &= abs(midpoint - probe["magnitude_m"]) <= 1e-15
            if probe_pass:
                low = midpoint
            else:
                high = midpoint

    repaired = jsonl(INVENTORY)
    levels = report["repaired_object_levels_m"]
    ids = [f"P1D4R-{index:02d}" for index in range(18)]
    per_parent_hashes = all(
        row["parent_spec_sha256"]
        == sha256_json(
            {key: value for key, value in row.items() if key != "parent_spec_sha256"}
        )
        for row in repaired
    )
    checks = {
        "report_self_hash": sha256_json(
            {key: value for key, value in report.items() if key != "report_sha256"}
        )
        == report["report_sha256"],
        "complete_8x3x60": len(raw_coordinates) == 8 * 3 * 60,
        "raw_hashes": raw_hashes,
        "repeat_sequences_exact": sequences_exact,
        "physical_gates_recomputed": gates_exact,
        "bisection_statuses": statuses
        == {
            "D4B-P1P-02-I0": False,
            "D4B-P1P-02-I1": True,
            "D4B-P1P-02-I2": True,
            "D4B-P1P-02-I3": True,
            "D4B-P1P-04-I0": True,
            "D4B-P1P-04-I1": False,
            "D4B-P1P-04-I2": True,
            "D4B-P1P-04-I3": False,
        },
        "projected_levels_exact": levels
        == {"mild": 0.0024609375, "medium": 0.00328125, "severe": 0.00625}
        and levels["mild"] < levels["medium"] < levels["severe"],
        "new_inventory_ids_hashes": len(repaired) == 18
        and [row["pilot_parent_id"] for row in repaired] == ids
        and per_parent_hashes
        and sha256_file(INVENTORY) == report["new_inventory_sha256"],
        "both_signs_same_object_levels": all(
            len(
                {
                    row["magnitude_m"]
                    for row in repaired
                    if row["perturbation_type"] == "object_translation"
                    and row["severity"] == severity
                }
            )
            == 1
            for severity in ("mild", "medium", "severe")
        ),
        "zero_outcome_or_external_use": zero_external
        and report["provider_requests"] == 0
        and report["candidate_execution"] == 0
        and report["formal_k8_execution"] == 0
        and report["candidate_outcome_reads"] == 0
        and report["k8_outcome_reads"] == 0
        and not report["automatic_retry"],
    }
    passed = sum(checks.values())
    validation = {
        "schema_version": "c3g_p1_t4_d4_t3_independent_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T3-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "repaired_object_levels_m": levels,
        "provider_requests": 0,
        "candidate_execution": 0,
        "formal_k8_execution": 0,
        "env_steps": 0,
    }
    OUTPUT.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": validation["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if validation["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
