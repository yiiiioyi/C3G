"""Simulator-free M0 mechanism audit over frozen task5 successful branches."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

import numpy as np


OUT_NAME = "f4_task5_mechanism_attribution"
TASK5_OUT = "f4_task5_generator_go_no_go"
PASS = "TASK5_MECHANISM_M0_PASS"
NONDETERMINISTIC = "TASK5_MECHANISM_NONDETERMINISTIC"
MISSING = "NOT_RECORDED_IN_FROZEN_TASK5_ARTIFACT"


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def atomic_jsonl(path: Path, values: list[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text("".join(json.dumps(value, sort_keys=True) + "\n" for value in values), encoding="utf-8")
    os.replace(temporary, path)


def decode_observation(path: Path) -> dict[str, np.ndarray]:
    encoded = load(path)
    result = {}
    for key, value in encoded.items():
        array = np.frombuffer(base64.b64decode(value["bytes_base64"]), dtype=np.dtype(value["dtype"]))
        result[key] = array.reshape(value["shape"]).copy()
    return result


def transform(position: np.ndarray, quaternion: np.ndarray, *, order: str) -> np.ndarray:
    q = np.asarray(quaternion, dtype=np.float64)
    if order == "wxyz":
        w, x, y, z = q
    else:
        x, y, z, w = q
    n = np.linalg.norm(q)
    w, x, y, z = np.asarray([w, x, y, z]) / n
    rotation = np.asarray([
        [1 - 2 * (y*y + z*z), 2 * (x*y - z*w), 2 * (x*z + y*w)],
        [2 * (x*y + z*w), 1 - 2 * (x*x + z*z), 2 * (y*z - x*w)],
        [2 * (x*z - y*w), 2 * (y*z + x*w), 1 - 2 * (x*x + y*y)],
    ])
    matrix = np.eye(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = position
    return matrix


def parent_state(root: Path, row: int, decision: int) -> dict[str, Any]:
    path = root / "outputs/f3_a_stage_aware_multi_parent_replay_attempt_2/episodes" / f"task-05-init-{row:02d}-repeat-0/parents" / f"decision-{decision:03d}/observation.bin"
    obs = decode_observation(path)
    world_eef = transform(obs["robot0_eef_pos"], obs["robot0_eef_quat"], order="xyzw")
    world_bowl = transform(obs["akita_black_bowl_1_pos"], obs["akita_black_bowl_1_quat"], order="wxyz")
    bowl_eef = np.linalg.inv(world_bowl) @ world_eef
    return {
        "observation_path": str(path.relative_to(root)),
        "observation_sha256": sha(path),
        "eef_pose": world_eef.tolist(),
        "bowl_pose": world_bowl.tolist(),
        "T_bowl_eef": bowl_eef.tolist(),
        "eef_to_bowl_distance_m": float(np.linalg.norm(world_eef[:3, 3] - world_bowl[:3, 3])),
        "gripper_qpos": obs["robot0_gripper_qpos"].tolist(),
    }


def branch_path(output: Path, summary: Mapping[str, Any]) -> Path:
    return output / "branches" / f"row-{summary['parent_row']:02d}" / f"candidate-{summary['candidate_index']:02d}" / f"repeat-{summary['repeat_index']}"


def run(root: Path) -> dict[str, Any]:
    protocol_path = root / "protocols/F4_TASK5_MECHANISM_ATTRIBUTION_PROTOCOL.json"
    protocol = load(protocol_path)
    task5 = root / "outputs" / TASK5_OUT
    for key in ("completion", "report", "independent_validation", "manifest"):
        relative = protocol["frozen_history"][key]
        if sha(root / relative) != protocol["frozen_history"][f"{key}_sha256"]:
            raise RuntimeError(f"FROZEN_TASK5_{key.upper()}_DRIFT")
    task5_manifest_before = sha(task5 / "F4_TASK5_MANIFEST.json")
    all_branches = jsonl(task5 / "F4_TASK5_BRANCH_ROWS.jsonl")
    successful = [row for row in all_branches if row["terminal_success"]]
    if len(all_branches) != 96 or len(successful) != 15:
        raise RuntimeError("FROZEN_TASK5_INVENTORY_DRIFT")
    graphs = {
        "source_template_row0": load(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": load(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    branch_inventory = []
    boundary_rows = []
    branch_labels = []
    parent_cache: dict[tuple[int, int], dict[str, Any]] = {}
    for summary in successful:
        branch = branch_path(task5, summary)
        stages = load(branch / "stage_rows.json")
        steps = jsonl(branch / "step_rows.jsonl")
        if len(stages) != 1 or stages[0]["stage"] != "pregrasp" or stages[0]["termination"] != "TIMEOUT":
            raise RuntimeError("SUCCESS_BRANCH_TIMEOUT_NODE_DRIFT")
        duration = int(stages[0]["end_branch_step"])
        if duration <= 0 or steps[duration - 1]["phase"] != "skill/pregrasp" or steps[duration]["phase"] != "pi05_continuation":
            raise RuntimeError("SUCCESS_BRANCH_BOUNDARY_DRIFT")
        first, boundary, first_continuation = steps[0], steps[duration - 1], steps[duration]
        descriptor = summary["candidate_descriptor"]
        graph = graphs[descriptor["source_template"]]
        minimum_lift = float(graph["shared_thresholds"]["minimum_lift_progress_m"])
        clearance = float(graph["shared_thresholds"]["handoff_lift_clearance_m"])
        evidence = boundary["evidence"]
        bilateral = bool(evidence["left_finger_to_bowl_contact"] and evidence["right_finger_to_bowl_contact"])
        lift = float(evidence["bowl_vertical_displacement_from_initial"])
        physical = {
            "stable_grasp": bool(evidence["bowl_grasp_state"] and bilateral),
            "bowl_ramekin_separation": MISSING,
            "minimum_lift_progress": lift >= minimum_lift,
            "handoff_clearance": lift >= clearance,
            "no_drop_slip": not bool(evidence["drop_slip_event"]),
        }
        physical_handoff = bool(
            physical["stable_grasp"]
            and physical["minimum_lift_progress"]
            and physical["handoff_clearance"]
            and physical["no_drop_slip"]
            and physical["bowl_ramekin_separation"] is True
        )
        initial_translation = float(first["controller_telemetry"]["translation_error_m"])
        boundary_translation = float(boundary["controller_telemetry"]["translation_error_m"])
        initial_rotation = float(first["controller_telemetry"]["rotation_error_rad"])
        boundary_rotation = float(boundary["controller_telemetry"]["rotation_error_rad"])
        improvements = {
            "alignment_translation_error_reduction_m": initial_translation - boundary_translation,
            "alignment_rotation_error_reduction_rad": initial_rotation - boundary_rotation,
            "contact_acquired": bool(evidence["gripper_to_bowl_contact"]),
            "grasp_acquired": bool(evidence["bowl_grasp_state"]),
            "positive_lift_progress": lift > 0.0,
        }
        meaningful = improvements["alignment_translation_error_reduction_m"] > 0 and improvements["alignment_rotation_error_reduction_rad"] > 0
        if physical_handoff and not summary["skill_completed"]:
            label = "PHYSICAL_HANDOFF_REACHED_BUT_DETECTOR_FALSE_NEGATIVE"
        elif not physical_handoff and meaningful and summary["terminal_success"]:
            label = "PARTIAL_GRAPH_STATE_STEERING"
        elif not physical_handoff and not meaningful:
            label = "NO_MEANINGFUL_GRAPH_PROGRESS"
        else:
            label = "UNRESOLVED"
        cache_key = (int(summary["parent_row"]), int(summary["parent_decision"]))
        if cache_key not in parent_cache:
            parent_cache[cache_key] = parent_state(root, *cache_key)
        item = {
            "branch_id": summary["branch_id"], "parent_id": int(summary["parent_row"]),
            "candidate_id": int(summary["candidate_index"]), "source_template": descriptor["source_template"],
            "skill_mode": descriptor["mode"], "repeat": int(summary["repeat_index"]),
            "skill_start_timestep": int(summary["initial_environment_timestep"]),
            "skill_timeout_timestep": int(boundary["environment_timestep"]),
            "pi05_continuation_start_timestep": int(boundary["environment_timestep"]),
            "first_pi05_action_timestep": int(first_continuation["environment_timestep"]),
            "terminal_success_timestep": int(summary["final_environment_timestep"]),
            "remaining_horizon_at_continuation": 400 - int(boundary["environment_timestep"]),
            "maximum_intervention_duration": duration,
            "mechanism_classification": label,
        }
        branch_inventory.append(item)
        boundary_rows.append({
            **item,
            "boundary_evidence_availability": "PARTIAL_FROZEN_TASK5_TELEMETRY",
            "eef_pose": MISSING, "bowl_pose": MISSING, "T_bowl_eef": MISSING,
            "eef_to_bowl_distance_m": MISSING,
            "left_finger_contact": bool(evidence["left_finger_to_bowl_contact"]),
            "right_finger_contact": bool(evidence["right_finger_to_bowl_contact"]),
            "bilateral_contact": bilateral,
            "gripper_command": float(boundary["environment_action"][6]),
            "gripper_state": MISSING,
            "stable_grasp_evidence": bool(evidence["bowl_grasp_state"]),
            "bowl_ramekin_contact": MISSING,
            "bowl_vertical_displacement_m": lift,
            "minimum_lift_progress_m": minimum_lift,
            "handoff_clearance_m": clearance,
            "lift_progress_reached": lift >= minimum_lift,
            "drop_slip": bool(evidence["drop_slip_event"]),
            "skill_graph_node_reached": None,
            "attempted_timeout_node": "geometry/pregrasp",
            "next_graph_target": {"node": "geometry/pregrasp", "target_T_bowl_eef": graph["geometry_nodes"][0]["target_T_bowl_eef"]},
            "initial_controller_error": {"translation_m": initial_translation, "rotation_rad": initial_rotation},
            "last_pre_action_controller_error": {"translation_m": boundary_translation, "rotation_rad": boundary_rotation},
            "pre_registered_metric_improvements": improvements,
            "physical_handoff_conditions": physical,
            "physical_handoff_reached": physical_handoff,
            "parent_initial_state": parent_cache[cache_key],
        })
        branch_labels.append({
            "branch_id": summary["branch_id"], "parent_id": int(summary["parent_row"]),
            "candidate_id": int(summary["candidate_index"]), "repeat": int(summary["repeat_index"]),
            "classification": label, "physical_handoff_reached": physical_handoff,
            "meaningful_pre_registered_progress": meaningful,
            "basis": "stable grasp/lift/clearance necessary conditions fail; both registered pregrasp alignment errors decrease before frozen pi0.5 succeeds",
        })
    pair_inventory = []
    nondeterministic = False
    for parent, candidate in sorted({(row["parent_id"], row["candidate_id"]) for row in branch_inventory}):
        repeats = [row for row in branch_inventory if row["parent_id"] == parent and row["candidate_id"] == candidate]
        labels = {row["mechanism_classification"] for row in repeats}
        outcomes = len(repeats) == 3
        stable = outcomes and len(labels) == 1
        nondeterministic |= not stable
        pair_inventory.append({
            "parent_id": parent, "candidate_id": candidate,
            "source_template": repeats[0]["source_template"], "skill_mode": repeats[0]["skill_mode"],
            "repeat_count": len(repeats), "stable_terminal_success": outcomes,
            "mechanism_classification": next(iter(labels)) if len(labels) == 1 else NONDETERMINISTIC,
            "mechanism_repeat_consistent": len(labels) == 1,
            "timeout_node": "geometry/pregrasp",
            "maximum_intervention_duration": repeats[0]["maximum_intervention_duration"],
        })
    counts = {
        "stable_successful_candidate_pair_count": len(pair_inventory),
        "successful_pairs_per_parent": {str(parent): sum(row["parent_id"] == parent for row in pair_inventory) for parent in sorted({x["parent_id"] for x in pair_inventory})},
        "successful_pairs_per_source_template": {source: sum(row["source_template"] == source for row in pair_inventory) for source in sorted({x["source_template"] for x in pair_inventory})},
        "successful_pairs_per_skill_mode": {mode: sum(row["skill_mode"] == mode for row in pair_inventory) for mode in sorted({x["skill_mode"] for x in pair_inventory})},
        "successful_pairs_per_timeout_node": {"geometry/pregrasp": len(pair_inventory)},
    }
    status = NONDETERMINISTIC if nondeterministic else PASS
    output = root / "outputs" / OUT_NAME
    if output.exists():
        raise RuntimeError("F4_TASK5_MECHANISM_OUTPUT_NOT_FRESH")
    output.mkdir(parents=True)
    atomic_jsonl(output / "successful_branch_inventory.jsonl", branch_inventory)
    atomic_json(output / "successful_pair_inventory.json", {"status": status, "pairs": pair_inventory, "counts": counts})
    atomic_jsonl(output / "timeout_boundary_state_rows.jsonl", boundary_rows)
    atomic_json(output / "mechanism_classification.json", {
        "status": status, "branch_classifications": branch_labels,
        "pair_classifications": [{"parent_id": x["parent_id"], "candidate_id": x["candidate_id"], "classification": x["mechanism_classification"], "repeat_consistent": x["mechanism_repeat_consistent"]} for x in pair_inventory],
        "classification_counts": {label: sum(x["mechanism_classification"] == label for x in pair_inventory) for label in protocol["m0"]["classification_order"]},
        "simulator_resets": 0, "provider_requests": 0,
        "missing_boundary_fields": ["eef_pose", "bowl_pose", "T_bowl_eef", "eef_to_bowl_distance_m", "gripper_state", "bowl_ramekin_contact"],
        "missing_field_reason": MISSING,
    })
    input_lock = {
        "status": status, "protocol_sha256": sha(protocol_path),
        "task5_manifest_before_sha256": task5_manifest_before,
        "task5_manifest_after_sha256": sha(task5 / "F4_TASK5_MANIFEST.json"),
        "original_96_unchanged": task5_manifest_before == sha(task5 / "F4_TASK5_MANIFEST.json"),
        "successful_branch_count": len(branch_inventory), "successful_pair_count": len(pair_inventory),
        "matched_controls_authorized_to_prepare": status == PASS,
    }
    atomic_json(output / "M0_INPUT_LOCK.json", input_lock)
    return input_lock


if __name__ == "__main__":
    print(json.dumps(run(Path(__file__).resolve().parents[2]), sort_keys=True))
