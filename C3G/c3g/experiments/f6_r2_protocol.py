"""Freeze the F6-R2 task5 unseen-geometry protocol without running simulation."""

from __future__ import annotations

import hashlib
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.experiments.f4_task5_generator import _variant_targets
from c3g.experiments.f5_task5_family_protocol import source_world_targets
from c3g.utils.hashing import sha256_file, sha256_json


OUT_NAME = "f6_r2_task5_geometry_generalization"
R1_OUT = "outputs/f6_r1_task5_geometry_expansion"
FAMILIES = (
    "OBJECT_CENTRIC_GEOMETRY_K8",
    "WORLD_FRAME_GEOMETRY_K8",
    "MAGNITUDE_MATCHED_BLIND_K8",
    "OLD_TEMPORAL_RESIDUAL_K8",
)
BIN_ORDER = ("FAR_GEOMETRY", "MID_GEOMETRY", "NEAR_GEOMETRY")
SPLIT_TARGETS = {"discovery": 6, "calibration": 3}
UNIFIED_GRIPPER_RULE = "OPEN_UNTIL_OBJECT_CONTACT_THEN_CLOSE"
SOURCE_FILES = (
    "C3G_OCBS_METHOD_LOCK.json",
    "F6_R1_BASE_SCREEN_PROTOCOL.json",
    "outputs/f6_r1_task5_geometry_expansion/F6_R1_MANIFEST.json",
    "outputs/f6_r1_task5_geometry_expansion/F6_R1_INDEPENDENT_VALIDATION.json",
    "outputs/f6_r1_task5_geometry_expansion/recoverable_failure_readiness.json",
    "outputs/f6_r1_task5_geometry_expansion/preregistered_split.json",
    "outputs/f6_r1_task5_geometry_expansion/geometry_bin_assignments.jsonl",
    "outputs/f5_task5_generator_family_evaluation/candidate_family_mapping.jsonl",
    "outputs/f4_task5_generator_go_no_go/candidate_matrix.json",
    "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json",
    "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json",
    "protocols/F3_EQUAL_BUDGET_TEMPORAL_RESIDUAL_K8.json",
    "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json",
)


class F6R2ProtocolError(RuntimeError):
    pass


def _json(path: Path) -> Any:
    return json.loads(path.read_text())


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _atomic_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def _atomic_jsonl(path: Path, rows: list[Mapping[str, Any]]) -> None:
    _atomic_bytes(path, b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows))


def _canonical_manifest(path: Path) -> bool:
    manifest = _json(path)
    return (
        sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"})
        == manifest.get("manifest_sha256")
        and all(
            (path.parent / relative).is_file()
            and sha256_file(path.parent / relative) == expected
            for relative, expected in manifest["files_sha256"].items()
        )
    )


def select_parent_rows(readiness_rows: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Select 6/3 parents using only split, bin, hash, horizon and readiness."""

    eligible: dict[str, dict[str, list[dict[str, Any]]]] = {
        split: defaultdict(list) for split in SPLIT_TARGETS
    }
    for source in readiness_rows:
        split = str(source["split"])
        if split not in SPLIT_TARGETS or not bool(source["future_ocbs_parent_source_ready"]):
            continue
        repeat_readiness = list(source["repeat_readiness"])
        if len(repeat_readiness) != 3 or not all(
            bool(row["recoverable_approach_contact_grasp_failure"]) and row["window"] is not None
            for row in repeat_readiness
        ):
            continue
        windows = [row["window"] for row in repeat_readiness]
        if len({json.dumps(window, sort_keys=True) for window in windows}) != 1:
            continue
        window = windows[0]
        row = {
            "canonical_row": int(source["canonical_row"]),
            "split": split,
            "geometry_bin": str(source["geometry_bin"]),
            "geometry_fingerprint": str(source["geometry_fingerprint"]),
            "failure_mechanism": str(source["failure_mechanism"]),
            "recoverability_rule": str(repeat_readiness[0]["rule"]),
            "legal_window": dict(window),
            "parent_decision_index": int(window["start_decision_index"]),
            "parent_environment_timestep": int(window["start_environment_timestep"]),
            "parent_remaining_horizon": 400 - int(window["start_environment_timestep"]),
            "selection_outcome_fields_read": 0,
        }
        eligible[split][row["geometry_bin"]].append(row)

    selected: list[dict[str, Any]] = []
    for split, target in SPLIT_TARGETS.items():
        bins = eligible[split]
        for values in bins.values():
            values.sort(key=lambda row: (-row["parent_remaining_horizon"], row["geometry_fingerprint"]))
        available = sum(len(values) for values in bins.values())
        if available < target:
            raise F6R2ProtocolError(
                f"F6_R2_BLOCKED_INSUFFICIENT_RECOVERABLE_GEOMETRIES: {split} {available}<{target}"
            )
        split_selected: list[dict[str, Any]] = []
        while len(split_selected) < target:
            made_progress = False
            for geometry_bin in BIN_ORDER:
                if bins[geometry_bin] and len(split_selected) < target:
                    split_selected.append(bins[geometry_bin].pop(0))
                    made_progress = True
            if not made_progress:
                raise F6R2ProtocolError(f"parent selection stalled for {split}")
        for rank, row in enumerate(split_selected):
            row["selection_rank_within_split"] = rank
            selected.append(row)
    return selected


def _parent_identities(root: Path, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for row in rows:
        branch = root / R1_OUT / "base_branches" / f"row-{row['canonical_row']:02d}" / "repeat-0"
        boundaries = _jsonl(branch / "decision_boundaries.jsonl")
        matches = [item for item in boundaries if int(item["decision_index"]) == row["parent_decision_index"]]
        if len(matches) != 1:
            raise F6R2ProtocolError(f"missing frozen parent boundary for row {row['canonical_row']}")
        boundary = matches[0]
        if (
            int(boundary["environment_timestep"]) != row["parent_environment_timestep"]
            or int(boundary["remaining_horizon"]) != row["parent_remaining_horizon"]
        ):
            raise F6R2ProtocolError(f"parent horizon drift for row {row['canonical_row']}")
        row["parent_id"] = f"task5-row-{row['canonical_row']:02d}-decision-{row['parent_decision_index']:03d}"
        row["parent_state_closure_sha256"] = boundary["state_closure_hash"]
        row["parent_observation_sha256"] = boundary["observation_hash"]
        row["r1_boundary_file"] = str((branch / "decision_boundaries.jsonl").relative_to(root))
        row["r1_boundary_file_sha256"] = sha256_file(branch / "decision_boundaries.jsonl")
        row["same_parent_snapshot_across_families_and_repeats"] = True
    return rows


def _duration_caps(root: Path) -> dict[int, int]:
    rows = _jsonl(root / "outputs/f5_task5_generator_family_evaluation/candidate_family_mapping.jsonl")
    result: dict[int, int] = {}
    for candidate in range(8):
        values = [int(row["duration"]) for row in rows if int(row["candidate_id"]) == candidate]
        if len(values) != 4:
            raise F6R2ProtocolError(f"frozen F5 duration authority incomplete at candidate {candidate}")
        result[candidate] = max(values)
    return result


def _blind_directions(parent: int, candidate: int, duration: int) -> tuple[int, np.ndarray]:
    material = f"F6_R2:v1:{parent}:{candidate}:MAGNITUDE_MATCHED_BLIND_K8"
    seed = int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    directions = rng.normal(size=(duration, 2, 3))
    if duration:
        directions /= np.linalg.norm(directions, axis=2, keepdims=True)
    return seed, directions


def build_mapping(root: Path, parents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    matrix = _json(root / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json")["descriptors"]
    descriptors = {int(row["candidate_index"]): row for row in matrix}
    graphs = {
        "source_template_row0": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    residual = _json(root / "protocols/F3_EQUAL_BUDGET_TEMPORAL_RESIDUAL_K8.json")
    residual_slots = {int(row["index"]): row for row in residual["slots"]}
    durations = _duration_caps(root)
    rows: list[dict[str, Any]] = []
    for parent in parents:
        parent_row = int(parent["canonical_row"])
        for candidate in range(8):
            descriptor = descriptors[candidate]
            duration = durations[candidate]
            source = descriptor["source_template"]
            if candidate == 0:
                oc_targets: list[dict[str, Any]] = []
                world_targets: list[dict[str, Any]] = []
            else:
                graph = graphs[str(source)]
                relative = _variant_targets(graph, descriptor)
                oc_targets = [
                    {"node": node["kind"], "target_T_bowl_eef": relative[node["kind"]].tolist()}
                    for node in graph["geometry_nodes"]
                ]
                world_targets = source_world_targets(root, graph, descriptor)
            blind_seed, blind_directions = _blind_directions(parent_row, candidate, duration)
            for family in FAMILIES:
                coordinate = {
                    "schema_version": "c3g_f6_r2_candidate_family_coordinate_v1",
                    "parent_id": parent["parent_id"],
                    "canonical_row": parent_row,
                    "split": parent["split"],
                    "geometry_bin": parent["geometry_bin"],
                    "geometry_fingerprint": parent["geometry_fingerprint"],
                    "parent_decision_index": parent["parent_decision_index"],
                    "parent_state_closure_sha256": parent["parent_state_closure_sha256"],
                    "parent_observation_sha256": parent["parent_observation_sha256"],
                    "family_id": family,
                    "candidate_index": candidate,
                    "coordinate_id": f"row-{parent_row:02d}-{family.lower()}-candidate-{candidate:02d}",
                    "base_no_intervention": candidate == 0,
                    "maximum_intervention_duration": duration,
                    "controller_limits_authority": "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json",
                    "continuation": {
                        "policy": "frozen pi0.5",
                        "seed": 0,
                        "execution_prefix": 10,
                        "maximum_environment_timestep": 400,
                    },
                    "terminal_definition_authority": "F6_R1_BASE_SCREEN_PROTOCOL.json",
                    "repeats": 3,
                    "candidate_outcome_fields_read": 0,
                    "locked_geometry_test": False,
                }
                if family == FAMILIES[0]:
                    coordinate["descriptor"] = {
                        "source_descriptor": descriptor,
                        "geometric_targets": oc_targets,
                        "object_pose_recomputed_each_environment_step": candidate != 0,
                        "gripper_rule": UNIFIED_GRIPPER_RULE,
                    }
                elif family == FAMILIES[1]:
                    coordinate["descriptor"] = {
                        "source_descriptor": descriptor,
                        "geometric_targets": world_targets,
                        "current_object_pose_reads": 0,
                        "gripper_rule": UNIFIED_GRIPPER_RULE,
                    }
                elif family == FAMILIES[2]:
                    coordinate["descriptor"] = {
                        "seed": blind_seed,
                        "seed_material": f"F6_R2:v1:{parent_row}:{candidate}:MAGNITUDE_MATCHED_BLIND_K8",
                        "unit_directions_translation_rotation": blind_directions.tolist(),
                        "magnitude_authority": "paired OC executed translation/rotation magnitude sequence only",
                        "gripper_authority": "paired OC executed gripper sequence only",
                        "reads_paired_oc_outcome": False,
                        "reads_object_pose": False,
                        "reads_graph_targets": False,
                    }
                else:
                    coordinate["descriptor"] = {
                        "frozen_protocol_slot": residual_slots[candidate],
                        "basis_implementation": "deterministic Gaussian RBF mixture multiplied by endpoint-zero envelope",
                        "base_action_authority": "same-parent frozen pi0.5 action chunks",
                        "gripper_preserved": True,
                    }
                coordinate["coordinate_sha256"] = sha256_json(coordinate)
                rows.append(coordinate)
    return rows


def build(root: Path) -> dict[str, Any]:
    root = root.resolve()
    output = root / "outputs" / OUT_NAME
    if output.exists():
        raise F6R2ProtocolError(f"F6-R2 output must be fresh: {output}")
    if not _canonical_manifest(root / R1_OUT / "F6_R1_MANIFEST.json"):
        raise F6R2ProtocolError("F6-R1 manifest or registered evidence drift")
    validation = _json(root / R1_OUT / "F6_R1_INDEPENDENT_VALIDATION.json")
    if validation["status"] != "F6_R1_INDEPENDENT_VALIDATION_PASS" or not validation["checks"]["all_checks_pass"]:
        raise F6R2ProtocolError("F6-R1 independent validation is not PASS")
    method = _json(root / "C3G_OCBS_METHOD_LOCK.json")
    if method["status"] != "F6_A_METHOD_LOCKED" or method["main_generator_family"] != FAMILIES[0]:
        raise F6R2ProtocolError("C3G-OCBS method lock drift")
    readiness = _json(root / R1_OUT / "recoverable_failure_readiness.json")
    parents = _parent_identities(root, select_parent_rows(readiness["rows"]))
    if sum(row["split"] == "discovery" for row in parents) != 6 or sum(row["split"] == "calibration" for row in parents) != 3:
        raise F6R2ProtocolError("parent inventory count drift")
    mapping = build_mapping(root, parents)
    if len(mapping) != 9 * 4 * 8 or len({row["coordinate_id"] for row in mapping}) != len(mapping):
        raise F6R2ProtocolError("candidate mapping coordinate count drift")
    output.mkdir(parents=True)
    parent_doc = {
        "schema_version": "c3g_f6_r2_parent_inventory_v1",
        "status": "F6_R2_PARENT_INVENTORY_PASS",
        "selection_rule": {
            "eligible": "future_ocbs_parent_source_ready with identical three-repeat legal window",
            "balance": "round-robin FAR, MID, NEAR until split target",
            "within_bin_order": "descending parent remaining horizon then ascending geometry fingerprint",
            "parent_boundary": "legal window boundary with maximum remaining horizon",
            "fields_used": ["split", "geometry_bin", "geometry_fingerprint", "remaining_horizon", "recoverability_readiness"],
            "candidate_outcome_fields_used": 0,
        },
        "targets": SPLIT_TARGETS,
        "rows": parents,
        "locked_geometry_test_parent_count": 0,
    }
    _atomic_json(output / "selected_parent_inventory.json", parent_doc)
    _atomic_jsonl(output / "candidate_family_mapping.jsonl", mapping)
    source_hashes = {relative: sha256_file(root / relative) for relative in SOURCE_FILES}
    protocol = {
        "schema_version": "c3g_f6_r2_protocol_v1",
        "status": "F6_R2_OFFLINE_READY_AUTHORIZED_NOT_RUN",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "method": "C3G-OCBS",
        "task": {"suite": "libero_spatial_swap", "task_id": 5},
        "splits": {"discovery_parents": 6, "calibration_parents": 3, "locked_geometry_test_parents": 0},
        "families": list(FAMILIES),
        "k": 8,
        "repeats": 3,
        "same_parent_snapshot": True,
        "same_candidate_index": True,
        "same_maximum_intervention_duration": True,
        "same_controller_limits": True,
        "same_pi05_continuation": True,
        "same_terminal_definition": True,
        "automatic_retry": False,
        "execution_order": ["C1_OC", "C1_BLIND", "C1_GATE", "C2_WORLD", "C2_RESIDUAL", "DISCOVERY_GATE", "D_CALIBRATION"],
        "workload": {"c1": 288, "c2": 288, "calibration": 288, "maximum_total": 864},
        "c1_gate": {
            "minimum_oc_stable_rescue_geometries": 2,
            "alternatives": {
                "rescue_advantage_over_blind": 1,
                "stable_pair_advantage_over_blind": 3,
                "minimum_oc_success_blind_failure_pairs": 2,
            },
        },
        "final_routes": {
            "object_centric": {
                "minimum_opportunity_at_8": 0.25,
                "minimum_rescue_geometries": 3,
                "minimum_rescue_advantage_over_blind": 1,
                "minimum_pair_advantage_over_blind": 3,
                "minimum_calibration_oc_only_pairs": 1,
                "oc_world_alternative_rescue_advantage": 1,
                "oc_world_alternative_pair_advantage": 2,
            },
            "generic_perturbation": {"blind_equal_rescue_coverage": True, "maximum_pair_difference": 2},
            "low_opportunity": {"maximum_opportunity_exclusive": 0.25, "minimum_rescue_geometries": 2},
        },
        "parent_inventory_path": f"outputs/{OUT_NAME}/selected_parent_inventory.json",
        "candidate_mapping_path": f"outputs/{OUT_NAME}/candidate_family_mapping.jsonl",
        "parent_inventory_sha256": sha256_file(output / "selected_parent_inventory.json"),
        "candidate_mapping_sha256": sha256_file(output / "candidate_family_mapping.jsonl"),
        "source_sha256": source_hashes,
        "zero_execution_counts": {
            "simulator_resets": 0,
            "simulator_steps": 0,
            "provider_requests": 0,
            "candidate_outcomes": 0,
            "locked_geometry_test_branches": 0,
            "critic_training": 0,
            "selector_training": 0,
            "parameter_tuning": 0,
            "new_teacher_sources": 0,
            "new_teacher_trajectories": 0,
        },
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    _atomic_json(output / "F6_R2_PROTOCOL.json", protocol)
    files = {
        name: sha256_file(output / name)
        for name in ("selected_parent_inventory.json", "candidate_family_mapping.jsonl", "F6_R2_PROTOCOL.json")
    }
    manifest = {
        "schema_version": "c3g_f6_r2_offline_manifest_v1",
        "status": "F6_R2_OFFLINE_READY_AUTHORIZED_NOT_RUN",
        "files_sha256": files,
        "source_sha256": source_hashes,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / "F6_R2_OFFLINE_MANIFEST.json", manifest)
    _atomic_bytes(
        output / "F6_R2_EXECUTION.log",
        (
            f"offline_started_at_utc={protocol['created_at_utc']}\n"
            "phase=A_B_OFFLINE_PROTOCOL_AND_MAPPING\n"
            "simulator_resets=0 provider_requests=0 candidate_outcomes=0\n"
            f"selected_discovery=6 selected_calibration=3 mapping_coordinates={len(mapping)}\n"
            "locked_geometry_test_branches=0 automatic_retry=false\n"
        ).encode(),
    )
    return protocol
