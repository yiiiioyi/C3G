#!/usr/bin/env python3
"""Independent validation of all S3 parent identities and passive gates."""

from __future__ import annotations

import json
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from c3g.experiments.f6_r1_geometry_expansion import geometry_close
from c3g.sim.libero_state import LiberoStateClosure
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
ROOT_OUT = P1 / "p1_s3_s6_execution_v1"
REPORT = ROOT_OUT / "P1_S3_PARENT_MATERIALIZATION_REPORT.json"
INVENTORY = ROOT_OUT / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
ATTEMPTS = ROOT_OUT / "P1_S3_MATERIALIZATION_ATTEMPT_ROWS.jsonl"
T0 = ROOT_OUT / "P1_S3_EXECUTION_T0.json"
OUTPUT = ROOT_OUT / "P1_S3_PARENT_INDEPENDENT_VALIDATION.json"
R6_GEOMETRY = (
    ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl"
)
R6_INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def position(pose: dict) -> np.ndarray:
    return np.asarray(pose["position_xyz_m"], dtype=np.float64)


def recompute_repeat(parent: dict, repeat: dict, step_rows: list[dict], gates: dict) -> bool:
    poses = parent["parent_poses"]
    bowl = position(poses["black_bowl"])
    ramekin = position(poses["ramekin"])
    plate = position(poses["plate"])
    bowl_dist = [
        float(np.linalg.norm(position(row["poses"]["black_bowl"]) - bowl))
        for row in step_rows
    ]
    bowl_z = [
        abs(float(position(row["poses"]["black_bowl"])[2] - bowl[2]))
        for row in step_rows
    ]
    ramekin_dist = [
        float(np.linalg.norm(position(row["poses"]["ramekin"]) - ramekin))
        for row in step_rows
    ]
    plate_dist = [
        float(np.linalg.norm(position(row["poses"]["plate"]) - plate))
        for row in step_rows
    ]
    exact = (
        len(step_rows) == 60
        and max(bowl_dist) <= gates["maximum_bowl_translation_from_parent_m"]
        and max(bowl_z) <= gates["maximum_bowl_vertical_displacement_from_parent_m"]
        and max(ramekin_dist)
        <= gates["maximum_source_support_translation_from_parent_m"]
        and max(plate_dist) <= gates["maximum_goal_support_translation_from_parent_m"]
        and all(row["bowl_ramekin_support_contact"] for row in step_rows)
        and all(not row["unexpected_collision_pairs"] for row in step_rows)
        and all(not row["terminal"] and not row["task_success"] for row in step_rows)
        and repeat["restore_exact"] is True
        and repeat["step_rows_sha256"]
        == sha256_file(
            ROOT
            / "outputs/c3g_p1_task_perturbation_feasibility_v1"
            / "p1_s3_s6_execution_v1/s3_parent_materialization/parents"
            / parent["formal_parent_id"]
            / (
                f"attempt-00-primary/repeat-{repeat['repeat']}/step_rows.jsonl"
                if parent["seed_source"] == "PRIMARY"
                else f"attempt-{parent['reserve_rank'] + 1:02d}-reserve/repeat-{repeat['repeat']}/step_rows.jsonl"
            )
        )
    )
    return bool(exact and repeat["pass"] and all(repeat["gate"]["checks"].values()))


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_S3_PARENT_VALIDATION_NOT_FRESH")
    report = load(REPORT)
    inventory = rows(INVENTORY)
    attempts = rows(ATTEMPTS)
    gates = load(T0)["physical_gates"]
    r6_rows = {int(row["canonical_row"]) for row in rows(R6_INVENTORY)}
    r6_geometry = [
        row for row in rows(R6_GEOMETRY) if int(row["canonical_row"]) in r6_rows
    ]
    expected_cells = {
        f"{family}|{severity}|{sign:+d}"
        for family in (
            "object_translation",
            "source_support_translation",
            "goal_support_translation",
        )
        for severity in ("mild", "medium", "severe")
        for sign in (-1, 1)
    }
    cells = Counter(row["cohort_cell"] for row in inventory)
    snapshots_exact = True
    repeats_exact = True
    files_exact = True
    for parent in inventory:
        closure_path = ROOT / parent["parent_closure_file"]
        vector_path = ROOT / parent["perturbation_vector_file"]
        files_exact &= (
            closure_path.is_file()
            and vector_path.is_file()
            and sha256_file(closure_path) == parent["parent_closure_file_sha256"]
            and sha256_file(vector_path)
            == parent["perturbation_vector_file_sha256"]
        )
        if closure_path.is_file():
            with np.load(closure_path, allow_pickle=False) as archive:
                payload = {
                    key: np.asarray(archive[key]).copy() for key in archive.files
                }
            closure = LiberoStateClosure.from_payload(payload)
            snapshots_exact &= (
                len(payload) == parent["closure_field_count"] == 203
                and closure.state_hash == parent["parent_state_closure_sha256"]
            )
        vector = np.load(vector_path, allow_pickle=False)
        snapshots_exact &= (
            vector.shape == (3,)
            and np.isfinite(vector).all()
            and np.isclose(
                np.linalg.norm(vector),
                parent["magnitude_m"],
                rtol=0.0,
                atol=1e-12,
            )
        )
        repeat_hashes = []
        for repeat in parent["repeat_summaries"]:
            attempt_number = (
                0 if parent["seed_source"] == "PRIMARY" else parent["reserve_rank"] + 1
            )
            step_path = (
                ROOT_OUT
                / "s3_parent_materialization/parents"
                / parent["formal_parent_id"]
                / f"attempt-{attempt_number:02d}-{parent['seed_source'].lower()}"
                / f"repeat-{repeat['repeat']}/step_rows.jsonl"
            )
            step_rows = rows(step_path)
            repeats_exact &= recompute_repeat(parent, repeat, step_rows, gates)
            repeat_hashes.append(
                sha256_json(
                    [
                        {key: value for key, value in row.items() if key != "repeat"}
                        for row in step_rows
                    ]
                )
            )
        repeats_exact &= len(set(repeat_hashes)) == 1
    unique_geometry = all(
        not geometry_close(inventory[left]["preperturbation_geometry"], inventory[right]["preperturbation_geometry"])
        for left in range(len(inventory))
        for right in range(left + 1, len(inventory))
    )
    no_r6_overlap = all(
        not geometry_close(parent["preperturbation_geometry"], old)
        for parent in inventory
        for old in r6_geometry
    )
    checks = {
        "materialization_report_54_of_54": report["status"]
        == "P1_S3_54_OF_54_MATERIALIZED_PENDING_INDEPENDENT_VALIDATION"
        and report["accepted_parents"] == 54,
        "inventory_ids_54_unique": len(inventory) == 54
        and [row["formal_parent_id"] for row in inventory]
        == [f"P1S3P-{index:03d}" for index in range(54)],
        "factorial_cells_18_x_3": set(cells) == expected_cells
        and all(value == 3 for value in cells.values()),
        "source_seeds_unique": len({row["reset_seed"] for row in inventory}) == 54,
        "geometry_unique_within_s3": unique_geometry,
        "geometry_disjoint_from_r6": no_r6_overlap,
        "snapshot_and_vector_files_exact": files_exact,
        "closure_203_and_vector_magnitude_exact": snapshots_exact,
        "three_repeat_restore_and_passive_gates_recomputed": repeats_exact,
        "all_selection_outcome_counters_zero": all(
            row["candidate_outcome_fields_read_for_selection"] == 0
            and row["r6_outcome_fields_read_for_selection"] == 0
            for row in inventory
        )
        and all(row["candidate_outcome_fields_read"] == 0 for row in attempts),
        "provider_and_candidate_execution_zero": report["provider_requests"] == 0
        and report["candidate_execution"] == 0,
        "no_automatic_retry": report["automatic_retry"] is False,
        "inventory_and_attempt_hashes_exact": report["inventory_sha256"]
        == sha256_file(INVENTORY)
        and report["attempt_rows_sha256"] == sha256_file(ATTEMPTS),
        "no_failure_lock": not (
            ROOT_OUT / "P1_S3_INFRASTRUCTURE_FAILURE_LOCK.json"
        ).exists(),
    }
    checks = {key: bool(value) for key, value in checks.items()}
    value = {
        "schema_version": "c3g_p1_s3_parent_independent_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-S3",
            "mode": "validate",
            "verification_status": "VERIFIED"
            if all(checks.values())
            else "FAILED",
        },
        "status": "P1_S3_54_OF_54_PARENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S3_PARENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "parents": 54,
        "source_sha256": {
            "report": sha256_file(REPORT),
            "inventory": sha256_file(INVENTORY),
            "attempts": sha256_file(ATTEMPTS),
            "t0": sha256_file(T0),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
