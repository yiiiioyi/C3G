"""Freeze the outcome-blind F5 task5 equal-budget family protocol."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash
from c3g.experiments.f2_r2_instrumented_replay import _json
from c3g.experiments.f4_task5_generator import PARENTS, _variant_targets
from c3g.utils.hashing import sha256_file, sha256_json


OUT_NAME = "f5_task5_generator_family_evaluation"
FAMILIES = (
    "FULL_GRAPH_K8",
    "OBJECT_CENTRIC_GEOMETRY_ONLY_K8",
    "WORLD_FRAME_GEOMETRY_ONLY_K8",
    "MAGNITUDE_MATCHED_BLIND_K8",
    "TIME_MATCHED_HOLD",
)
NEW_K8_FAMILIES = FAMILIES[1:4]
UNIFIED_GRIPPER_RULE = "OPEN_UNTIL_OBJECT_CONTACT_THEN_CLOSE"
HISTORY_FILES = (
    "F4_TASK5_COMPLETION.json",
    "F4_TASK5_MECHANISM_COMPLETION.json",
    "outputs/f4_task5_generator_go_no_go/F4_TASK5_REPORT.json",
    "outputs/f4_task5_generator_go_no_go/F4_TASK5_MANIFEST.json",
    "outputs/f4_task5_mechanism_attribution/F4_TASK5_MECHANISM_REPORT.json",
    "outputs/f4_task5_mechanism_attribution/F4_TASK5_MECHANISM_MANIFEST.json",
)


class F5ProtocolError(RuntimeError):
    pass


def atomic_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def atomic_json(path: Path, value: Any) -> None:
    atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def atomic_jsonl(path: Path, values: list[Mapping[str, Any]]) -> None:
    atomic_bytes(path, b"".join((json.dumps(value, sort_keys=True) + "\n").encode() for value in values))


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def canonical_manifest(root: Path, relative: str) -> bool:
    manifest = _json(root / relative)
    output = (root / relative).parent
    return (
        sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"})
        == manifest["manifest_sha256"]
        and all((output / name).is_file() and sha256_file(output / name) == digest for name, digest in manifest["files_sha256"].items())
    )


def skill_actions(root: Path, parent: int, candidate: int, repeat: int) -> np.ndarray:
    path = root / "outputs/f4_task5_generator_go_no_go/branches" / f"row-{parent:02d}" / f"candidate-{candidate:02d}" / f"repeat-{repeat}" / "step_rows.jsonl"
    actions = [row["environment_action"] for row in jsonl(path) if str(row["phase"]).startswith("skill/")]
    return np.asarray(actions, dtype=np.float64).reshape(-1, 7)


def deterministic_blind_actions(parent: int, candidate: int, reference: np.ndarray) -> tuple[int, np.ndarray]:
    material = f"F5_TASK5_FAMILY:v1:{parent}:{candidate}:MAGNITUDE_MATCHED_BLIND_K8"
    seed = int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    blind = np.zeros_like(reference)
    for index, action in enumerate(reference):
        for start, stop in ((0, 3), (3, 6)):
            magnitude = float(np.linalg.norm(action[start:stop]))
            direction = rng.normal(size=stop - start)
            direction /= float(np.linalg.norm(direction))
            blind[index, start:stop] = direction * magnitude
        blind[index, 6] = action[6]
    return seed, blind


def source_world_targets(root: Path, graph: Mapping[str, Any], descriptor: Mapping[str, Any]) -> list[dict[str, Any]]:
    source_row = int(graph["source_row"])
    source_path = root / f"outputs/f4_a1a_raw_success_collection/rollouts/row-{source_row:02d}/repeat-0/step_object_rows.jsonl"
    by_step = {int(row["environment_timestep"]): row for row in jsonl(source_path)}
    relative = _variant_targets(graph, descriptor)
    result = []
    for node in graph["geometry_nodes"]:
        step = int(node["environment_timestep"])
        source = by_step[step]
        target = np.asarray(source["T_world_bowl"], dtype=np.float64) @ relative[node["kind"]]
        result.append({
            "node": node["kind"], "source_environment_timestep": step,
            "target_T_world_eef": target.tolist(),
        })
    return result


def coordinate_mapping(root: Path) -> list[dict[str, Any]]:
    matrix = _json(root / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json")["descriptors"]
    descriptors = {int(row["candidate_index"]): row for row in matrix}
    graphs = {
        "source_template_row0": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    rows = []
    for parent in PARENTS:
        parent_metadata = _json(root / "outputs/f3_a_stage_aware_multi_parent_replay_attempt_2/episodes" / f"task-05-init-{parent:02d}-repeat-0/parents" / ({1: "decision-002", 2: "decision-003", 3: "decision-002", 5: "decision-029"}[parent]) / "parent_metadata.json")
        for candidate in range(8):
            descriptor = descriptors[candidate]
            repeats = [skill_actions(root, parent, candidate, repeat) for repeat in range(3)]
            hashes = [action_array_hash(value) for value in repeats]
            if len(set(hashes)) != 1:
                raise F5ProtocolError(f"full graph intervention drift at parent={parent}, candidate={candidate}")
            reference = repeats[0]
            translation = [float(np.linalg.norm(action[:3])) for action in reference]
            rotation = [float(np.linalg.norm(action[3:6])) for action in reference]
            gripper = [float(action[6]) for action in reference]
            gripper_changes = [abs(gripper[index] - gripper[index - 1]) for index in range(1, len(gripper))]
            seed, blind = deterministic_blind_actions(parent, candidate, reference)
            source = descriptor["source_template"]
            if candidate == 0:
                oc_targets: list[dict[str, Any]] = []
                world_targets: list[dict[str, Any]] = []
            else:
                graph = graphs[str(source)]
                relative = _variant_targets(graph, descriptor)
                oc_targets = [{"node": node["kind"], "target_T_bowl_eef": relative[node["kind"]].tolist()} for node in graph["geometry_nodes"]]
                world_targets = source_world_targets(root, graph, descriptor)
            full_paths = [
                f"outputs/f4_task5_generator_go_no_go/branches/row-{parent:02d}/candidate-{candidate:02d}/repeat-{repeat}"
                for repeat in range(3)
            ]
            row = {
                "schema_version": "c3g_f5_task5_candidate_family_mapping_v1",
                "parent_id": parent, "candidate_id": candidate,
                "coordinate_id": f"row-{parent:02d}-candidate-{candidate:02d}",
                "full_graph_descriptor": descriptor,
                "oc_geometry_only_descriptor": {
                    "family_id": NEW_K8_FAMILIES[0], "base_no_intervention": candidate == 0,
                    "source_template": source, "geometric_targets": oc_targets,
                    "unified_gripper_rule": UNIFIED_GRIPPER_RULE,
                },
                "world_frame_descriptor": {
                    "family_id": NEW_K8_FAMILIES[1], "base_no_intervention": candidate == 0,
                    "source_template": source, "geometric_targets": world_targets,
                    "unified_gripper_rule": UNIFIED_GRIPPER_RULE,
                },
                "blind_descriptor": {
                    "family_id": NEW_K8_FAMILIES[2], "base_no_intervention": candidate == 0,
                    "seed": seed, "seed_material": f"F5_TASK5_FAMILY:v1:{parent}:{candidate}:MAGNITUDE_MATCHED_BLIND_K8",
                    "environment_actions": blind.tolist(),
                    "reads_object_pose": False, "reads_graph_target": False,
                },
                "duration": int(reference.shape[0]),
                "translation_magnitude_sequence": translation,
                "translation_magnitude_hash": sha256_json(translation),
                "rotation_magnitude_sequence": rotation,
                "rotation_magnitude_hash": sha256_json(rotation),
                "gripper_authority": {
                    "full_graph_commands": gripper, "blind_commands": blind[:, 6].tolist(),
                    "change_magnitudes": gripper_changes,
                    "change_magnitude_hash": sha256_json(gripper_changes),
                    "geometry_rule": UNIFIED_GRIPPER_RULE,
                    "geometry_rule_source": "F4 Task5 mechanism CONTROL_GEOMETRY_ONLY authority",
                },
                "continuation_authority": {
                    "policy": "frozen pi0.5", "seed": 0, "execution_prefix": 10,
                    "max_environment_timestep": 400,
                    "parent_snapshot_closure_sha256": parent_metadata["snapshot_closure_sha256"],
                    "parent_observation_bytes_sha256": parent_metadata["observation_bytes_sha256"],
                },
                "full_graph_reference": {
                    "branch_directories": full_paths,
                    "intervention_action_hash": hashes[0],
                },
                "mapping_outcome_fields_read": 0,
            }
            row["mapping_fingerprint"] = sha256_json(row)
            rows.append(row)
    return rows


def full_graph_reuse_inventory(root: Path) -> dict[str, Any]:
    rows = []
    for parent in PARENTS:
        for candidate in range(8):
            for repeat in range(3):
                branch = root / "outputs/f4_task5_generator_go_no_go/branches" / f"row-{parent:02d}" / f"candidate-{candidate:02d}" / f"repeat-{repeat}"
                summary = _json(branch / "branch_summary.json")
                manifest = _json(branch / "branch_manifest.json")
                if sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) != manifest["manifest_sha256"]:
                    raise F5ProtocolError(f"noncanonical full graph branch manifest: {branch}")
                rows.append({
                    "parent_id": parent, "candidate_id": candidate, "repeat": repeat,
                    "branch_id": summary["branch_id"], "terminal_success": summary["terminal_success"],
                    "termination_reason": summary["termination_reason"],
                    "branch_manifest_path": str((branch / "branch_manifest.json").relative_to(root)),
                    "branch_manifest_file_sha256": sha256_file(branch / "branch_manifest.json"),
                    "branch_manifest_embedded_sha256": manifest["manifest_sha256"],
                })
    return {
        "schema_version": "c3g_f5_task5_full_graph_reuse_inventory_v1",
        "status": "READ_ONLY_REUSE_EXACT", "branch_count": len(rows),
        "formal_full_graph_reruns": 0, "rows": rows,
    }


def build(root: Path, output: Path | None = None) -> dict[str, Any]:
    output = output or root / "outputs" / OUT_NAME
    if output.exists():
        raise F5ProtocolError(f"F5 protocol output is not fresh: {output}")
    if not canonical_manifest(root, "outputs/f4_task5_generator_go_no_go/F4_TASK5_MANIFEST.json"):
        raise F5ProtocolError("original F4 task5 manifest/files are not exact")
    if not canonical_manifest(root, "outputs/f4_task5_mechanism_attribution/F4_TASK5_MECHANISM_MANIFEST.json"):
        raise F5ProtocolError("F4 mechanism manifest/files are not exact")
    f4 = _json(root / "F4_TASK5_COMPLETION.json")
    mechanism = _json(root / "F4_TASK5_MECHANISM_COMPLETION.json")
    if f4["status"] != "TASK5_GENERATOR_GO_NO_GO_PASS" or mechanism["status"] != "TASK5_MECHANISM_ATTRIBUTION_INCONCLUSIVE":
        raise F5ProtocolError("frozen F4 route mismatch")
    mapping = coordinate_mapping(root)
    if len(mapping) != 32 or {(row["parent_id"], row["candidate_id"]) for row in mapping} != {(parent, candidate) for parent in PARENTS for candidate in range(8)}:
        raise F5ProtocolError("candidate mapping is not exact 32/32")
    durations = {
        str(parent): int(np.median([row["duration"] for row in mapping if row["parent_id"] == parent and row["candidate_id"] != 0]))
        for parent in PARENTS
    }
    inventory = full_graph_reuse_inventory(root)
    history_hashes = {path: sha256_file(root / path) for path in HISTORY_FILES}
    protocol = {
        "schema_version": "c3g_f5_task5_family_protocol_v1",
        "status": "FROZEN_AUTHORIZED_NOT_RUN",
        "scientific_goal": "equal-budget same-parent Generator family evaluation for task5",
        "families": list(FAMILIES),
        "canonical_parents": list(PARENTS),
        "k": 8, "repeats_per_parent_candidate": 3,
        "base_coordinate_policy": "candidate 0 is the common zero-intervention frozen-pi0.5 coordinate in every K8 family",
        "workload": {
            "full_graph_reused_branches": 96, "full_graph_reruns": 0,
            "oc_geometry_only_new_branches": 96, "world_frame_new_branches": 96,
            "blind_new_branches": 96, "hold_new_branches": 12,
            "total_new_branches": 300,
            "execution_order": "OC then WORLD then BLIND, parent [1,2,3,5], candidate [0..7], repeat [0,1,2]; HOLD parent [1,2,3,5], repeat [0,1,2]",
        },
        "candidate_mapping_path": f"outputs/{OUT_NAME}/candidate_family_mapping.jsonl",
        "full_graph_reuse_inventory_path": f"outputs/{OUT_NAME}/full_graph_reuse_inventory.json",
        "unified_gripper_rule": UNIFIED_GRIPPER_RULE,
        "unified_gripper_rule_authority": "outputs/f4_task5_mechanism_attribution/matched_control_protocol.json",
        "blind_direction_authority": "SHA256-derived deterministic seed per parent-candidate, frozen before F5 outcomes",
        "hold_duration_authority": {
            "rule": "median of all seven non-Base Full Graph intervention durations for the parent; no outcome filter",
            "durations_by_parent": durations,
        },
        "continuation": {"policy": "frozen pi0.5", "seed": 0, "execution_prefix": 10, "max_environment_timestep": 400},
        "stable_success": {"definition": "3/3 terminal success with exact registered stable fields", "automatic_retry": False},
        "causal_routes": {
            "event_factorization": {"minimum_parent_advantage": 1, "minimum_pair_advantage": 2},
            "object_centric": {"minimum_oc_rescue_parents": 2, "minimum_parent_advantage": 1, "minimum_pair_advantage": 2, "requires_oc_only_pair": True},
            "structured_geometry": {
                "oc_world_close_requires_equal_rescue_parent_count": True,
                "oc_world_close_maximum_pair_difference": 1,
                "minimum_structured_parent_advantage_over_blind": 1,
                "minimum_structured_pair_advantage_over_blind": 2,
            },
            "generic_perturbation_not_rejected": {"same_rescue_parent_coverage_as_best_structured": True, "maximum_pair_deficit": 1},
            "no_family_recovery": {"all_new_families_zero_stable_rescue": True},
            "primary_route_precedence": ["E", "D", "A", "B", "C", "INCONCLUSIVE"],
        },
        "frozen_history_sha256": history_hashes,
        "mapping_outcome_guided": False,
        "new_tasks": 0, "critic_training_runs": 0, "selector_training_runs": 0,
        "generator_parameter_tuning": 0, "new_source_trajectories": 0,
        "new_candidate_family_after_result_inspection": 0, "automatic_retry": False,
    }
    output.mkdir(parents=True)
    atomic_jsonl(output / "candidate_family_mapping.jsonl", mapping)
    atomic_json(output / "full_graph_reuse_inventory.json", inventory)
    protocol["candidate_mapping_sha256"] = sha256_file(output / "candidate_family_mapping.jsonl")
    protocol["full_graph_reuse_inventory_sha256"] = sha256_file(output / "full_graph_reuse_inventory.json")
    protocol["protocol_fingerprint"] = sha256_json(protocol)
    atomic_json(output / "family_protocol.json", protocol)
    return protocol


if __name__ == "__main__":
    print(json.dumps(build(Path(__file__).resolve().parents[2]), sort_keys=True))
