#!/usr/bin/env python3
"""Materialize and candidate-blind validate 54 independent S3 parents."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_perturbation import (
    PerturbationSpec,
    contact_pairs,
    object_and_eef_poses,
)
from c3g.experiments.c3g_p1_s3_parent import build_s3_adapter
from c3g.experiments.f6_r1_geometry_expansion import (
    _fingerprint_record,
    geometry_close,
)
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json
from scripts.run_c3g_p1_t4_dynamic_stability_preflight import (
    atomic_json,
    atomic_jsonl,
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
S2 = P1 / "p1_s2_structured_selector_protocol_v1"
ROOT_OUT = P1 / "p1_s3_s6_execution_v1"
AUTH = ROOT_OUT / "P1_S3_S6_CONTINUOUS_EXECUTION_AUTHORIZATION.json"
T0 = ROOT_OUT / "P1_S3_EXECUTION_T0.json"
T0_VALIDATION = ROOT_OUT / "P1_S3_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
REGISTRATION = S2 / "P1_S2_OUTCOME_BLIND_PARENT_REGISTRATION.jsonl"
RESERVES = S2 / "P1_S2_OUTCOME_BLIND_RESERVE_REGISTRATION.jsonl"
R6_GEOMETRY = (
    ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl"
)
R6_INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
BASE_PROTOCOL = ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
OUTPUT = ROOT_OUT / "s3_parent_materialization"
INVENTORY = ROOT_OUT / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
REPORT = ROOT_OUT / "P1_S3_PARENT_MATERIALIZATION_REPORT.json"
FAILURE = ROOT_OUT / "P1_S3_INFRASTRUCTURE_FAILURE_LOCK.json"
EXPECTED_TASK = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_npz(path: Path, payload: dict[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        suffix=".npz", dir=path.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
    try:
        np.savez_compressed(temporary, **payload)
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def transform_record(adapter: Any, synthetic_row: int) -> dict[str, Any]:
    value = adapter.preperturbation_transforms
    return _fingerprint_record(
        {
            "canonical_row": synthetic_row,
            "T_world_bowl": value["black_bowl"],
            "T_world_ramekin": value["ramekin"],
            "T_world_plate": value["plate"],
            "T_world_eef": value["eef"],
        }
    )


def translation_vector(geometry: dict, magnitude: float, sign: int) -> np.ndarray:
    rounded = geometry["canonical_rounded_representation"]
    source = np.asarray(rounded["source_assembly_center_xyz_m"][:2], dtype=np.float64)
    target = np.asarray(rounded["target_center_xyz_m"][:2], dtype=np.float64)
    delta = target - source
    norm = float(np.linalg.norm(delta))
    if not np.isfinite(norm) or norm <= 1e-9:
        raise RuntimeError("P1_S3_INVALID_SOURCE_TARGET_DIRECTION")
    lateral = np.asarray([-delta[1] / norm, delta[0] / norm, 0.0])
    return lateral * float(magnitude) * int(sign)


def candidate_attempts(
    primary: dict, reserves: list[dict], consumed: set[int]
) -> list[dict]:
    result = [
        {
            "kind": "PRIMARY",
            "reset_seed": int(primary["reset_seed"]),
            "rank": -1,
            "derivation_sha256": primary["reset_seed_derivation_sha256"],
        }
    ]
    for reserve in sorted(reserves, key=lambda row: int(row["reserve_rank"])):
        seed = int(reserve["reset_seed"])
        if seed not in consumed:
            result.append(
                {
                    "kind": "RESERVE",
                    "reset_seed": seed,
                    "rank": int(reserve["reserve_rank"]),
                    "derivation_sha256": reserve["reset_seed_derivation_sha256"],
                }
            )
    return result


def materialize_attempt(
    *,
    registration: dict,
    attempt: dict,
    formal_parent_id: str,
    synthetic_row: int,
    attempt_dir: Path,
    base_protocol: dict,
    prior_geometry: list[dict],
    r6_geometry: list[dict],
    gate_protocol: dict,
    chunk: ActionChunk,
    action: np.ndarray,
) -> tuple[dict, dict | None]:
    reset_seed = int(attempt["reset_seed"])
    base = build_s3_adapter(
        root=ROOT,
        base_protocol=base_protocol,
        synthetic_row=synthetic_row,
        reset_seed=reset_seed,
    )
    try:
        base.reset()
        if (
            base.task_definition is None
            or base.task_definition.identity["identity_sha256"] != EXPECTED_TASK
        ):
            raise RuntimeError("P1_S3_TASK_IDENTITY_DRIFT")
        geometry = transform_record(base, synthetic_row)
    finally:
        base.close()
    duplicate_r6 = any(geometry_close(geometry, item) for item in r6_geometry)
    duplicate_s3 = any(geometry_close(geometry, item) for item in prior_geometry)
    vector = translation_vector(
        geometry,
        float(registration["magnitude_m"]),
        int(registration["direction_sign"]),
    )
    workspace_valid = (
        float(geometry["minimum_workspace_margin_m"])
        - float(registration["magnitude_m"])
        >= 0.005
    )
    prechecks = {
        "task_identity_exact": True,
        "geometry_not_in_r6": not duplicate_r6,
        "geometry_unique_within_s3": not duplicate_s3,
        "workspace_margin_at_least_5mm": workspace_valid,
        "finite_vector": bool(np.isfinite(vector).all()),
        "vector_magnitude_exact": bool(
            np.isclose(
                np.linalg.norm(vector),
                float(registration["magnitude_m"]),
                rtol=0.0,
                atol=1e-12,
            )
        ),
    }
    if not all(prechecks.values()):
        rejection = {
            "status": "REJECTED_PHYSICAL_OR_IDENTITY_PRECHECK",
            "formal_parent_id": formal_parent_id,
            "source_registered_parent_id": registration["registered_parent_id"],
            "attempt": attempt,
            "prechecks": prechecks,
            "candidate_outcome_fields_read": 0,
        }
        atomic_json(attempt_dir / "attempt_summary.json", rejection)
        return rejection, None

    spec = PerturbationSpec(
        perturbation_type=registration["perturbation_type"],
        translation_xyz_m=tuple(float(value) for value in vector),
    )
    adapter = build_s3_adapter(
        root=ROOT,
        base_protocol=base_protocol,
        synthetic_row=synthetic_row,
        reset_seed=reset_seed,
        perturbation=spec,
    )
    try:
        observation = adapter.reset()
        reconstructed_geometry = transform_record(adapter, synthetic_row)
        if not geometry_close(geometry, reconstructed_geometry):
            raise RuntimeError("P1_S3_SEEDED_BASE_GEOMETRY_NOT_DETERMINISTIC")
        snapshot = adapter.save_state()
        observation_hash = hashlib.sha256(
            stable_observation_bytes(observation)
        ).hexdigest()
        parent_poses = object_and_eef_poses(adapter)
        baseline_pairs = contact_pairs(adapter)
        baseline_classes = {
            semantic_contact_class(pair) for pair in baseline_pairs
        }
        if ("black_bowl", "ramekin") not in baseline_classes:
            rejection = {
                "status": "REJECTED_BASELINE_SUPPORT_ABSENT",
                "formal_parent_id": formal_parent_id,
                "source_registered_parent_id": registration["registered_parent_id"],
                "attempt": attempt,
                "prechecks": prechecks,
                "candidate_outcome_fields_read": 0,
            }
            atomic_json(attempt_dir / "attempt_summary.json", rejection)
            return rejection, None
        baseline_json = [list(value) for value in sorted(baseline_classes)]
        repeats = []
        for repeat in range(3):
            adapter.restore_state(snapshot)
            restored_observation_hash = hashlib.sha256(
                stable_observation_bytes(adapter.current_observation())
            ).hexdigest()
            restored_classes = set(
                map(tuple, semantic_contact_classes(contact_pairs(adapter)))
            )
            restore_exact = (
                adapter.state_closure_hash() == snapshot.state_hash
                and restored_observation_hash == observation_hash
                and restored_classes == baseline_classes
            )
            step_rows = []
            for passive_step in range(60):
                result = adapter.step_action_chunk(chunk, execution_prefix=1)
                pairs = contact_pairs(adapter)
                unexpected = new_contact_pairs(pairs, baseline_classes)
                step_rows.append(
                    {
                        "schema_version": "c3g_p1_s3_passive_step_v1",
                        "formal_parent_id": formal_parent_id,
                        "repeat": repeat,
                        "passive_step": passive_step,
                        "environment_action": action.tolist(),
                        "poses": object_and_eef_poses(adapter),
                        "baseline_contact_classes": baseline_json,
                        "current_contact_classes": semantic_contact_classes(pairs),
                        "new_contact_classes": semantic_contact_classes(unexpected),
                        "bowl_ramekin_support_contact": any(
                            pair_is(pair, "black_bowl", "ramekin") for pair in pairs
                        ),
                        "contact_pairs": pairs,
                        "unexpected_collision_pairs": unexpected,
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
                protocol=gate_protocol,
                restore_exact=restore_exact,
            )
            repeat_dir = attempt_dir / f"repeat-{repeat}"
            atomic_jsonl(repeat_dir / "step_rows.jsonl", step_rows)
            sequence_hash = sha256_json(
                [
                    {key: value for key, value in row.items() if key != "repeat"}
                    for row in step_rows
                ]
            )
            summary = {
                "schema_version": "c3g_p1_s3_passive_repeat_v1",
                "formal_parent_id": formal_parent_id,
                "repeat": repeat,
                "pass": gate["pass"],
                "gate": gate,
                "restore_exact": restore_exact,
                "parent_state_closure_sha256": snapshot.state_hash,
                "parent_observation_sha256": observation_hash,
                "sequence_sha256": sequence_hash,
                "step_rows_sha256": sha256_file(repeat_dir / "step_rows.jsonl"),
                "env_steps": len(step_rows),
                "provider_requests": 0,
                "candidate_execution": 0,
            }
            atomic_json(repeat_dir / "repeat_summary.json", summary)
            repeats.append(summary)
        sequence_exact = len({row["sequence_sha256"] for row in repeats}) == 1
        passed = all(row["pass"] for row in repeats) and sequence_exact
        if not passed:
            rejection = {
                "status": "REJECTED_PASSIVE_STABILITY",
                "formal_parent_id": formal_parent_id,
                "source_registered_parent_id": registration["registered_parent_id"],
                "attempt": attempt,
                "prechecks": prechecks,
                "repeat_summaries": repeats,
                "repeat_sequence_hashes_exact": sequence_exact,
                "candidate_outcome_fields_read": 0,
            }
            atomic_json(attempt_dir / "attempt_summary.json", rejection)
            return rejection, None

        vector_path = attempt_dir / "perturbation_vector.npy"
        np.save(vector_path, np.asarray(vector, dtype=np.float64), allow_pickle=False)
        snapshot_path = attempt_dir / "parent_closure.npz"
        atomic_npz(
            snapshot_path,
            {
                key: np.asarray(value)
                for key, value in snapshot.closure.payload.items()
            },
        )
        accepted = {
            "schema_version": "c3g_p1_s3_frozen_parent_v1",
            "status": "ACCEPTED_EXACT_RESTORE_PASSIVE_STABLE",
            "formal_parent_id": formal_parent_id,
            "source_registered_parent_id": registration["registered_parent_id"],
            "cohort_cell": registration["cohort_cell"],
            "perturbation_type": registration["perturbation_type"],
            "severity": registration["severity"],
            "direction_sign": int(registration["direction_sign"]),
            "magnitude_m": float(registration["magnitude_m"]),
            "translation_xyz_m": vector.tolist(),
            "synthetic_row": synthetic_row,
            "reset_seed": reset_seed,
            "seed_source": attempt["kind"],
            "reserve_rank": attempt["rank"],
            "seed_derivation_sha256": attempt["derivation_sha256"],
            "preperturbation_geometry": geometry,
            "geometry_fingerprint": geometry["state_geometry_fingerprint"],
            "minimum_workspace_margin_m": geometry["minimum_workspace_margin_m"],
            "parent_environment_timestep": 20,
            "parent_state_closure_sha256": snapshot.state_hash,
            "parent_observation_sha256": observation_hash,
            "parent_poses": parent_poses,
            "baseline_contact_classes": baseline_json,
            "closure_field_count": len(snapshot.closure.payload),
            "parent_closure_file": str(snapshot_path.relative_to(ROOT)),
            "parent_closure_file_sha256": sha256_file(snapshot_path),
            "perturbation_vector_file": str(vector_path.relative_to(ROOT)),
            "perturbation_vector_file_sha256": sha256_file(vector_path),
            "perturbation_vector_sha256": sha256_json(vector.tolist()),
            "repeat_summaries": repeats,
            "repeat_sequence_hashes_exact": sequence_exact,
            "exact_restore_repeats": 3,
            "passive_stability_repeats": 3,
            "passive_steps_per_repeat": 60,
            "candidate_outcome_fields_read_for_selection": 0,
            "r6_outcome_fields_read_for_selection": 0,
            "provider_requests": 0,
            "candidate_execution": 0,
        }
        accepted["parent_spec_sha256"] = sha256_json(accepted)
        atomic_json(attempt_dir / "attempt_summary.json", accepted)
        return accepted, geometry
    finally:
        adapter.close()


def main() -> int:
    if OUTPUT.exists() or INVENTORY.exists() or REPORT.exists() or FAILURE.exists():
        raise SystemExit("P1_S3_OUTPUT_NOT_FRESH")
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise SystemExit("P1_S3_CPU_GUARD_FAIL")
    auth = load(AUTH)
    t0 = load(T0)
    validation = load(T0_VALIDATION)
    if (
        auth["status"] != "P1_S3_S6_CONTINUOUS_EXECUTION_AUTHORIZED"
        or t0["status"] != "P1_S3_PARENT_MATERIALIZATION_READY"
        or validation["status"] != "P1_S3_EXECUTION_T0_INDEPENDENT_VALIDATION_PASS"
        or auth["source_sha256"]["s3_runner"] != sha256_file(Path(__file__))
    ):
        raise SystemExit("P1_S3_AUTHORITY_INVALID")
    base_protocol = load(BASE_PROTOCOL)
    registrations = rows(REGISTRATION)
    reserves_by_cell: dict[str, list[dict]] = defaultdict(list)
    for row in rows(RESERVES):
        reserves_by_cell[row["cohort_cell"]].append(row)
    r6_used_rows = {int(row["canonical_row"]) for row in rows(R6_INVENTORY)}
    r6_geometry = [
        row for row in rows(R6_GEOMETRY) if int(row["canonical_row"]) in r6_used_rows
    ]
    gate_protocol = {
        "execution": {"passive_hold_steps": 60},
        "parent_pass_gates": t0["physical_gates"],
    }
    action = np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float64)
    chunk = ActionChunk(
        action.reshape(1, 7),
        horizon=1,
        action_dim=7,
        action_space="eef_delta",
        normalization_id="c3g_passive_hold_v1",
    )
    OUTPUT.mkdir(parents=True)
    accepted_rows = []
    attempt_rows = []
    prior_geometry: list[dict] = []
    consumed_reserves: set[int] = set()
    try:
        for index, registration in enumerate(registrations):
            formal_parent_id = f"P1S3P-{index:03d}"
            attempts = candidate_attempts(
                registration,
                reserves_by_cell[registration["cohort_cell"]],
                consumed_reserves,
            )
            accepted = None
            for attempt_index, attempt in enumerate(attempts):
                attempt_dir = (
                    OUTPUT
                    / "parents"
                    / formal_parent_id
                    / f"attempt-{attempt_index:02d}-{attempt['kind'].lower()}"
                )
                result, geometry = materialize_attempt(
                    registration=registration,
                    attempt=attempt,
                    formal_parent_id=formal_parent_id,
                    synthetic_row=1000 + index,
                    attempt_dir=attempt_dir,
                    base_protocol=base_protocol,
                    prior_geometry=prior_geometry,
                    r6_geometry=r6_geometry,
                    gate_protocol=gate_protocol,
                    chunk=chunk,
                    action=action,
                )
                attempt_rows.append(
                    {
                        "formal_parent_id": formal_parent_id,
                        "attempt_index": attempt_index,
                        "seed_source": attempt["kind"],
                        "reset_seed": attempt["reset_seed"],
                        "status": result["status"],
                        "candidate_outcome_fields_read": 0,
                    }
                )
                print(json.dumps(attempt_rows[-1], sort_keys=True), flush=True)
                if result["status"] == "ACCEPTED_EXACT_RESTORE_PASSIVE_STABLE":
                    accepted = result
                    assert geometry is not None
                    prior_geometry.append(geometry)
                    if attempt["kind"] == "RESERVE":
                        consumed_reserves.add(int(attempt["reset_seed"]))
                    break
                if attempt["kind"] == "RESERVE":
                    consumed_reserves.add(int(attempt["reset_seed"]))
            if accepted is None:
                raise RuntimeError(
                    f"P1_S3_RESERVE_EXHAUSTED:{formal_parent_id}:{registration['cohort_cell']}"
                )
            accepted_rows.append(accepted)
    except Exception as exc:
        failure = {
            "schema_version": "c3g_p1_s3_failure_lock_v1",
            "status": "P1_S3_HARD_STOP",
            "failure_type": type(exc).__name__,
            "failure_message": str(exc),
            "accepted_parent_prefix": len(accepted_rows),
            "attempt_rows": len(attempt_rows),
            "automatic_retry": False,
            "candidate_outcome_fields_read": 0,
        }
        atomic_json(FAILURE, failure)
        raise
    atomic_jsonl(INVENTORY, accepted_rows)
    attempts_path = ROOT_OUT / "P1_S3_MATERIALIZATION_ATTEMPT_ROWS.jsonl"
    atomic_jsonl(attempts_path, attempt_rows)
    report = {
        "schema_version": "c3g_p1_s3_materialization_report_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-S3",
            "mode": "run",
            "verification_status": "EXECUTED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_S3_54_OF_54_MATERIALIZED_PENDING_INDEPENDENT_VALIDATION",
        "registered_slots": 54,
        "accepted_parents": len(accepted_rows),
        "unique_geometry_fingerprints": len(
            {row["geometry_fingerprint"] for row in accepted_rows}
        ),
        "exact_restore_passed": sum(
            row["exact_restore_repeats"] == 3 for row in accepted_rows
        ),
        "passive_stability_passed": sum(
            row["passive_stability_repeats"] == 3 for row in accepted_rows
        ),
        "primary_seed_accepts": sum(
            row["seed_source"] == "PRIMARY" for row in accepted_rows
        ),
        "reserve_seed_accepts": sum(
            row["seed_source"] == "RESERVE" for row in accepted_rows
        ),
        "rejected_attempts": sum(
            row["status"] != "ACCEPTED_EXACT_RESTORE_PASSIVE_STABLE"
            for row in attempt_rows
        ),
        "simulator_resets": len(attempt_rows) * 2,
        "passive_env_steps": len(accepted_rows) * 3 * 60,
        "provider_requests": 0,
        "candidate_execution": 0,
        "candidate_outcome_reads": 0,
        "r6_outcome_reads_for_selection": 0,
        "automatic_retry": False,
        "inventory_sha256": sha256_file(INVENTORY),
        "attempt_rows_sha256": sha256_file(attempts_path),
        "source_sha256": {
            "authorization": sha256_file(AUTH),
            "t0": sha256_file(T0),
            "t0_validation": sha256_file(T0_VALIDATION),
            "registration": sha256_file(REGISTRATION),
            "reserves": sha256_file(RESERVES),
            "runner": sha256_file(Path(__file__)),
            "parent_adapter": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_s3_parent.py"
            ),
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(report["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
