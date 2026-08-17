"""F6-R1 outcome-blind task5 geometry inventory and split preregistration.

This module deliberately contains no policy client and no rollout code.  Its
only simulator use is resetting each authoritative Position init-state row to
extract the initial scene geometry under the frozen task5 settle contract.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np

from c3g.experiments.f4_a1a_raw_success import _transform
from c3g.experiments.position_restore_gate import array_identity_hash
from c3g.sim.libero import _load_init_states
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
    load_position_task_definition,
)
from c3g.utils.hashing import sha256_file, sha256_json


OUT_NAME = "f6_r1_task5_geometry_expansion"
SCHEMA = "c3g_f6_r1_task5_geometry_preregistration_v1"
HISTORICAL_ROWS = tuple(range(6))
EXPECTED_TABLE_SHAPE = (50, 92)
EXPECTED_INIT_FILE_SHA256 = "06bcf32eb88b0f3b51faf19d5cd4f0a8149024699f695f81673cb99113b32977"
EXPECTED_TASK_DEFINITION_SHA256 = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"
EXPECTED_INSTRUCTION = "pick up the black bowl on the ramekin and place it on the plate"

RUNTIME = {
    "suite": "libero_spatial_swap",
    "task_id": 5,
    "code_root": "/home/yixiuhong/c3g_benchmarks/LIBERO-PRO",
    "data_root": "/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA",
    "canonical_runtime_root": "/home/yixiuhong/.conda/envs/pi0lerobot",
    "benchmark_identity_path": "LIBERO_PRO_BENCHMARK_IDENTITY.json",
    "environment_seed_base": 20260715,
    "environment_seed_formula": "base + task_id*100 + init_row",
    "observation_size": 64,
    "settle_steps": 10,
    "renderer_offsamples": 0,
    "control_mode": "relative",
    "max_episode_steps": 400,
    "max_steps": 400,
    "execution_prefix": 10,
    "policy_seed": 0,
}

OBJECTS = {
    "black_bowl": "akita_black_bowl_1",
    "ramekin": "glazed_rim_porcelain_ramekin_1",
    "plate": "plate_1",
}

# The envelope is the exact union bounding box of all numeric main_table
# placement regions in the authoritative task5 BDDL.  It is a task-region
# margin, not a claim about the Panda's global reachable workspace.
WORKSPACE = {
    "authority": "authoritative_task5_bddl_numeric_main_table_region_union",
    "x_min_m": -0.42,
    "x_max_m": 0.21,
    "y_min_m": -0.28,
    "y_max_m": 0.33,
    "claim_exclusion": "NOT_A_ROBOT_GLOBAL_REACHABILITY_CLAIM",
}

TOLERANCE = {
    "translation_m": 1e-4,
    "rotation_rad": 1e-4,
    "canonical_round_decimals": 6,
}


class F6R1GeometryError(RuntimeError):
    pass


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _json(path: Path, value: Any) -> None:
    _atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def _jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    _atomic_bytes(
        path,
        b"".join((json.dumps(dict(row), sort_keys=True) + "\n").encode() for row in rows),
    )


def _array_bytes_sha256(value: Any) -> str:
    array = np.ascontiguousarray(np.asarray(value))
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def _round(value: Any) -> Any:
    array = np.asarray(value, dtype=np.float64)
    rounded = np.round(array, int(TOLERANCE["canonical_round_decimals"]))
    return float(rounded) if rounded.ndim == 0 else rounded.tolist()


def _rotation_distance(first: np.ndarray, second: np.ndarray) -> float:
    relative = first[:3, :3].T @ second[:3, :3]
    cosine = float(np.clip((np.trace(relative) - 1.0) / 2.0, -1.0, 1.0))
    return math.acos(cosine)


def _pose_close(first: np.ndarray, second: np.ndarray) -> bool:
    return bool(
        np.linalg.norm(first[:3, 3] - second[:3, 3]) <= TOLERANCE["translation_m"]
        and _rotation_distance(first, second) <= TOLERANCE["rotation_rad"]
    )


def geometry_close(first: Mapping[str, Any], second: Mapping[str, Any]) -> bool:
    """Frozen duplicate predicate over all four initial world poses."""

    for key in ("T_world_bowl", "T_world_ramekin", "T_world_plate", "T_world_eef"):
        if not _pose_close(np.asarray(first[key]), np.asarray(second[key])):
            return False
    return True


def _signed_xy_margins(position: np.ndarray) -> dict[str, float]:
    x, y = (float(position[0]), float(position[1]))
    values = {
        "to_x_min_m": x - WORKSPACE["x_min_m"],
        "to_x_max_m": WORKSPACE["x_max_m"] - x,
        "to_y_min_m": y - WORKSPACE["y_min_m"],
        "to_y_max_m": WORKSPACE["y_max_m"] - y,
    }
    values["minimum_signed_margin_m"] = min(values.values())
    return values


def _body_pose(adapter: PositionTaskTransplantAdapter, object_name: str) -> np.ndarray:
    inner = adapter.env.env
    body_id = inner.obj_body_id[object_name]
    return _transform(
        inner.sim.data.body_xpos[body_id],
        inner.sim.data.body_xquat[body_id],
        order="wxyz",
    )


def _environment_contract(root: Path, definition: Any) -> dict[str, Any]:
    value = {
        "benchmark": "LIBERO-PRO Position task transplant into canonical pi0lerobot runtime",
        "benchmark_identity_sha256": sha256_file(root / RUNTIME["benchmark_identity_path"]),
        "suite": RUNTIME["suite"],
        "task_id": RUNTIME["task_id"],
        "task_definition_identity_sha256": definition.identity["identity_sha256"],
        "bddl_sha256": definition.bddl_sha256,
        "init_state_file_sha256": definition.init_state_sha256,
        "task_instruction": EXPECTED_INSTRUCTION,
        "environment_seed_formula": RUNTIME["environment_seed_formula"],
        "settle_steps": RUNTIME["settle_steps"],
        "control_mode": RUNTIME["control_mode"],
        "max_episode_steps": RUNTIME["max_episode_steps"],
        "execution_prefix": RUNTIME["execution_prefix"],
        "success_definition": definition.goal_state,
    }
    return {**value, "environment_contract_identity_sha256": sha256_json(value)}


def _fingerprint_record(record: Mapping[str, Any]) -> dict[str, Any]:
    bowl = np.asarray(record["T_world_bowl"], dtype=np.float64)
    ramekin = np.asarray(record["T_world_ramekin"], dtype=np.float64)
    plate = np.asarray(record["T_world_plate"], dtype=np.float64)
    eef = np.asarray(record["T_world_eef"], dtype=np.float64)
    source = (bowl[:3, 3] + ramekin[:3, 3]) / 2.0
    target = plate[:3, 3]
    translation = target - source
    source_margin = _signed_xy_margins(source)
    target_margin = _signed_xy_margins(target)
    eef_margin = _signed_xy_margins(eef[:3, 3])
    representation = {
        "source_assembly_center_xyz_m": _round(source),
        "target_center_xyz_m": _round(target),
        "source_to_target_translation_xyz_m": _round(translation),
        "source_to_target_xy_distance_m": _round(np.linalg.norm(translation[:2])),
        "source_to_target_height_relation_m": _round(translation[2]),
        "T_bowl_ramekin": _round(np.linalg.inv(bowl) @ ramekin),
        "T_eef_bowl": _round(np.linalg.inv(eef) @ bowl),
        "T_eef_plate": _round(np.linalg.inv(eef) @ plate),
        "workspace_margins": {
            "source_assembly": {key: _round(value) for key, value in source_margin.items()},
            "target": {key: _round(value) for key, value in target_margin.items()},
            "eef": {key: _round(value) for key, value in eef_margin.items()},
        },
    }
    return {
        "canonical_row": int(record["canonical_row"]),
        "state_geometry_fingerprint": sha256_json(representation),
        "canonical_rounded_representation": representation,
        "source_target_xy_distance_m": float(np.linalg.norm(translation[:2])),
        "initial_eef_to_bowl_distance_m": float(np.linalg.norm(eef[:3, 3] - bowl[:3, 3])),
        "minimum_workspace_margin_m": float(
            min(
                source_margin["minimum_signed_margin_m"],
                target_margin["minimum_signed_margin_m"],
                eef_margin["minimum_signed_margin_m"],
            )
        ),
        "T_world_bowl": bowl.tolist(),
        "T_world_ramekin": ramekin.tolist(),
        "T_world_plate": plate.tolist(),
        "T_world_eef": eef.tolist(),
    }


def group_geometry(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministically merge tolerance-close rows using connected components."""

    parent = list(range(len(rows)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    for first in range(len(rows)):
        for second in range(first + 1, len(rows)):
            if geometry_close(rows[first], rows[second]):
                union(first, second)
    components: dict[int, list[int]] = {}
    for index in range(len(rows)):
        components.setdefault(find(index), []).append(index)
    groups: list[dict[str, Any]] = []
    for indices in sorted(components.values(), key=lambda values: min(rows[i]["canonical_row"] for i in values)):
        members = sorted(int(rows[i]["canonical_row"]) for i in indices)
        representative = min(indices, key=lambda i: (rows[i]["state_geometry_fingerprint"], rows[i]["canonical_row"]))
        group_fingerprint = str(rows[representative]["state_geometry_fingerprint"])
        historical = any(row in HISTORICAL_ROWS for row in members)
        group = {
            "geometry_fingerprint": group_fingerprint,
            "representative_row": int(rows[representative]["canonical_row"]),
            "member_rows": members,
            "member_count": len(members),
            "contains_historical_used_reference": historical,
        }
        groups.append(group)
        for index in indices:
            rows[index]["geometry_fingerprint"] = group_fingerprint
            rows[index]["geometry_group_representative_row"] = group["representative_row"]
            rows[index]["geometry_group_contains_historical_used_reference"] = historical
    return rows, groups


def _rank_bins(unique_rows: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, str]]:
    ordered = sorted(
        unique_rows,
        key=lambda row: (
            row["source_target_xy_distance_m"],
            row["initial_eef_to_bowl_distance_m"],
            -row["minimum_workspace_margin_m"],
            row["geometry_fingerprint"],
        ),
    )
    count = len(ordered)
    near_end = math.ceil(count / 3)
    mid_end = math.ceil(2 * count / 3)
    assignment: dict[str, str] = {}
    for index, row in enumerate(ordered):
        label = "NEAR_GEOMETRY" if index < near_end else "MID_GEOMETRY" if index < mid_end else "FAR_GEOMETRY"
        assignment[row["geometry_fingerprint"]] = label
    protocol = {
        "schema_version": "c3g_f6_r1_geometry_bin_protocol_v1",
        "outcome_blind": True,
        "population": "unused unique geometry groups excluding any group containing rows 0-5",
        "authority_order": [
            "source_target_xy_distance_m ascending",
            "initial_eef_to_bowl_distance_m ascending",
            "minimum_workspace_margin_m descending",
            "geometry_fingerprint ascending",
        ],
        "partition_rule": "rank tertiles with ceil(N/3) and ceil(2N/3) cut indices",
        "population_count": count,
        "near_end_exclusive": near_end,
        "mid_end_exclusive": mid_end,
        "workspace_authority": WORKSPACE,
    }
    return protocol, assignment


def _split_groups(fingerprints: list[str]) -> dict[str, list[str]]:
    ordered = sorted(fingerprints)
    count = len(ordered)
    weights = {"discovery": 0.60, "calibration": 0.20, "locked_geometry_test": 0.20}
    counts = {name: math.floor(weight * count) for name, weight in weights.items()}
    remaining = count - sum(counts.values())
    # Largest remainder with a frozen tie-break that preserves symmetry between
    # the two 20% partitions before assigning an extra item to discovery.
    priority = {"calibration": 0, "locked_geometry_test": 1, "discovery": 2}
    order = sorted(
        weights,
        key=lambda name: (-(weights[name] * count - counts[name]), priority[name]),
    )
    for name in order[:remaining]:
        counts[name] += 1
    discovery_count = counts["discovery"]
    calibration_count = counts["calibration"]
    return {
        "discovery": ordered[:discovery_count],
        "calibration": ordered[discovery_count : discovery_count + calibration_count],
        "locked_geometry_test": ordered[discovery_count + calibration_count :],
    }


def collect_inventory(root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    definition = load_position_task_definition(
        code_root=Path(RUNTIME["code_root"]),
        data_root=Path(RUNTIME["data_root"]),
        suite=RUNTIME["suite"],
        task_id=RUNTIME["task_id"],
    )
    table = np.asarray(_load_init_states(definition.init_state_path))
    if tuple(table.shape) != EXPECTED_TABLE_SHAPE or not np.isfinite(table).all():
        raise F6R1GeometryError(f"authoritative init table drift: {table.shape}")
    if definition.init_state_sha256 != EXPECTED_INIT_FILE_SHA256:
        raise F6R1GeometryError("authoritative init file SHA256 drift")
    if definition.identity["identity_sha256"] != EXPECTED_TASK_DEFINITION_SHA256:
        raise F6R1GeometryError("task definition identity drift")
    contract = _environment_contract(root, definition)
    records: list[dict[str, Any]] = []
    for row in range(table.shape[0]):
        seed = int(RUNTIME["environment_seed_base"]) + int(RUNTIME["task_id"]) * 100 + row
        adapter = PositionTaskTransplantAdapter(
            PositionTaskTransplantConfig(
                suite=RUNTIME["suite"], task_id=RUNTIME["task_id"], episode_index=row,
                seed=seed, code_root=Path(RUNTIME["code_root"]), data_root=Path(RUNTIME["data_root"]),
                identity_path=root / RUNTIME["benchmark_identity_path"],
                canonical_runtime_root=Path(RUNTIME["canonical_runtime_root"]),
                observation_size=RUNTIME["observation_size"], settle_steps=RUNTIME["settle_steps"],
                renderer_offsamples=RUNTIME["renderer_offsamples"], control_mode=RUNTIME["control_mode"],
                max_episode_steps=RUNTIME["max_episode_steps"],
            )
        )
        try:
            observation = adapter.reset()
            if adapter.task_instruction != EXPECTED_INSTRUCTION:
                raise F6R1GeometryError("task instruction drift")
            bowl = _body_pose(adapter, OBJECTS["black_bowl"])
            ramekin = _body_pose(adapter, OBJECTS["ramekin"])
            plate = _body_pose(adapter, OBJECTS["plate"])
            eef = _transform(observation["robot0_eef_pos"], observation["robot0_eef_quat"], order="xyzw")
            inner = adapter.env.env
            robot = adapter.env.robots[0]
            robot_state = {
                "joint_positions": np.asarray(robot._joint_positions, dtype=np.float64).tolist(),
                "joint_velocities": np.asarray(robot._joint_velocities, dtype=np.float64).tolist(),
                "gripper_qpos": np.asarray(observation["robot0_gripper_qpos"], dtype=np.float64).tolist(),
                "eef_position_xyz_m": np.asarray(observation["robot0_eef_pos"], dtype=np.float64).tolist(),
                "eef_quaternion_xyzw": np.asarray(observation["robot0_eef_quat"], dtype=np.float64).tolist(),
                "sim_qpos_sha256": _array_bytes_sha256(inner.sim.data.qpos),
                "sim_qvel_sha256": _array_bytes_sha256(inner.sim.data.qvel),
            }
            records.append({
                "schema_version": "c3g_f6_r1_canonical_init_record_v1",
                "canonical_row": row,
                "source_file": str(definition.init_state_path),
                "source_file_sha256": definition.init_state_sha256,
                "source_table_shape": list(table.shape),
                "source_table_dtype": str(table.dtype),
                "initial_state_array_identity_sha256": array_identity_hash(table[row]),
                "initial_state_bytes_sha256": _array_bytes_sha256(table[row]),
                "post_settle_state_closure_sha256": adapter.state_closure_hash(),
                "T_world_bowl": bowl.tolist(),
                "T_world_ramekin": ramekin.tolist(),
                "T_world_plate": plate.tolist(),
                "T_world_eef": eef.tolist(),
                "black_bowl_initial_pose": {"position_xyz_m": bowl[:3, 3].tolist(), "rotation_matrix": bowl[:3, :3].tolist()},
                "ramekin_initial_pose": {"position_xyz_m": ramekin[:3, 3].tolist(), "rotation_matrix": ramekin[:3, :3].tolist()},
                "plate_initial_pose": {"position_xyz_m": plate[:3, 3].tolist(), "rotation_matrix": plate[:3, :3].tolist()},
                "robot_initial_state": robot_state,
                "task_instruction": EXPECTED_INSTRUCTION,
                "task_instruction_identity_sha256": hashlib.sha256(EXPECTED_INSTRUCTION.encode()).hexdigest(),
                "task_definition_identity_sha256": EXPECTED_TASK_DEFINITION_SHA256,
                "environment_contract_identity_sha256": contract["environment_contract_identity_sha256"],
                "environment_seed": seed,
                "history_status": "HISTORICAL_USED_REFERENCE" if row in HISTORICAL_ROWS else "UNUSED_CANONICAL_INIT_STATE",
                "historical_formal_use": row in HISTORICAL_ROWS,
            })
        finally:
            adapter.close()
    return records, contract


def prepare(root: Path) -> dict[str, Any]:
    root = root.resolve()
    output = root / "outputs" / OUT_NAME
    if output.exists():
        raise F6R1GeometryError(f"preregistration output is not fresh: {output}")
    output.mkdir(parents=True)
    log = [f"started_at_utc={_utc()}", "phase=R1_A_OUTCOME_BLIND_PREREGISTRATION", "policy_inference_requests=0"]
    inventory, contract = collect_inventory(root)
    fingerprint_rows = [_fingerprint_record(row) for row in inventory]
    fingerprint_rows, groups = group_geometry(fingerprint_rows)
    by_fp = {row["geometry_fingerprint"]: row for row in fingerprint_rows}
    unused_fps = sorted(
        group["geometry_fingerprint"] for group in groups
        if not group["contains_historical_used_reference"]
    )
    unique_unused_rows = [by_fp[value] for value in unused_fps]
    bin_protocol, bin_by_fp = _rank_bins(unique_unused_rows)
    split = _split_groups(unused_fps)
    split_by_fp = {fp: name for name, values in split.items() for fp in values}
    assignments = []
    for row in sorted(fingerprint_rows, key=lambda value: value["canonical_row"]):
        fp = row["geometry_fingerprint"]
        assignments.append({
            "canonical_row": row["canonical_row"],
            "geometry_fingerprint": fp,
            "geometry_bin": bin_by_fp.get(fp, "HISTORICAL_REFERENCE_GEOMETRY"),
            "split": split_by_fp.get(fp, "HISTORICAL_USED_REFERENCE"),
            "historical_used_reference": row["geometry_group_contains_historical_used_reference"],
        })
    split_document = {
        "schema_version": "c3g_f6_r1_preregistered_split_v1",
        "created_at_utc": _utc(),
        "outcome_blind": True,
        "algorithm": "exclude any geometry group containing rows 0-5; sort unique geometry_fingerprint SHA256 ascending; allocate 60/20/20 by frozen largest-remainder counts",
        "group_leakage_forbidden": True,
        "locked_geometry_test_excluded_from_r1_base_screen": True,
        "counts": {name: len(values) for name, values in split.items()},
        "geometry_fingerprints": split,
        "rows": {
            name: sorted(row["canonical_row"] for row in assignments if row["split"] == name)
            for name in split
        },
    }
    historical = {
        "schema_version": "c3g_f6_r1_historical_used_rows_v1",
        "rows": list(HISTORICAL_ROWS),
        "status": "HISTORICAL_USED_REFERENCE",
        "read_only": True,
        "teacher_source_rows": [0, 4],
        "failure_parent_rows": [1, 2, 3, 5],
    }
    duplicate_document = {
        "schema_version": "c3g_f6_r1_geometry_duplicate_groups_v1",
        "tolerance": TOLERANCE,
        "predicate": "all T_world_{bowl,ramekin,plate,eef} translation and SO(3) distances within tolerance; connected components",
        "canonical_row_count": len(fingerprint_rows),
        "unique_group_count": len(groups),
        "unique_unused_group_count": len(unused_fps),
        "groups": groups,
    }
    _jsonl(output / "canonical_init_inventory.jsonl", inventory)
    _json(output / "historical_used_rows.json", historical)
    _jsonl(output / "geometry_fingerprint_rows.jsonl", fingerprint_rows)
    _json(output / "geometry_duplicate_groups.json", duplicate_document)
    _json(output / "geometry_bin_protocol.json", bin_protocol)
    _jsonl(output / "geometry_bin_assignments.jsonl", assignments)
    _json(output / "preregistered_split.json", split_document)
    prereg_files = [
        "canonical_init_inventory.jsonl", "historical_used_rows.json", "geometry_fingerprint_rows.jsonl",
        "geometry_duplicate_groups.json", "geometry_bin_protocol.json", "geometry_bin_assignments.jsonl",
        "preregistered_split.json",
    ]
    manifest = {
        "schema_version": SCHEMA,
        "created_at_utc": _utc(),
        "status": "F6_R1_PREREGISTERED_SPLIT_LOCKED_PRE_OUTCOME",
        "collector_git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
        "environment_contract": contract,
        "runtime": RUNTIME,
        "workspace_margin_protocol": WORKSPACE,
        "duplicate_tolerance": TOLERANCE,
        "files_sha256": {name: sha256_file(output / name) for name in prereg_files},
        "source_sha256": {
            "task5_init_state_file": EXPECTED_INIT_FILE_SHA256,
            "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json": sha256_file(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"),
            "F5_TASK5_FAMILY_MANIFEST.json": sha256_file(root / "outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_MANIFEST.json"),
            "C3G_OCBS_METHOD_LOCK.json": sha256_file(root / "C3G_OCBS_METHOD_LOCK.json"),
            "F6_MULTITASK_SELECTION_BLOCKED.json": sha256_file(root / "F6_MULTITASK_SELECTION_BLOCKED.json"),
        },
        "counts": {
            "canonical_rows": len(inventory), "historical_rows": len(HISTORICAL_ROWS),
            "unique_groups": len(groups), "unique_unused_groups": len(unused_fps),
            **split_document["counts"],
        },
        "zero_execution_counts": {
            "base_rollouts": 0, "policy_inference_requests": 0, "generator_branches": 0,
            "oc_candidates": 0, "world_frame_candidates": 0, "blind_candidates": 0,
            "old_residual_candidates": 0, "critic_training": 0, "selector_training": 0,
            "visual_student_training": 0, "world_model_training": 0,
            "outcome_guided_tuning": 0, "synthetic_init_creation": 0,
        },
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _json(output / "preregistered_split_manifest.json", manifest)
    log.extend([
        f"canonical_rows={len(inventory)}", f"unique_groups={len(groups)}",
        f"unique_unused_groups={len(unused_fps)}", f"split_counts={split_document['counts']}",
        "base_outcomes_observed=0", "generator_critic_selector_counts=0", f"completed_at_utc={_utc()}",
    ])
    _atomic_bytes(output / "F6_R1_EXECUTION.log", ("\n".join(log) + "\n").encode())
    return manifest
