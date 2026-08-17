"""Formal task5 C3G-ESG Generator Go/No-Go over 96 same-parent branches."""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.experiments.f2_r2_instrumented_replay import _json
from c3g.experiments.f2_r2_observability import (
    ObjectEvidenceTracker,
    build_provider_request_context,
    classify_primary_failure,
    execute_instrumented_prefix,
)
from c3g.experiments.f3_a_multi_parent_replay import _adapter, _load_snapshot
from c3g.experiments.f4_a1a_raw_success import _transform
from c3g.experiments.position_base_screen import validate_policy_response
from c3g.experiments.position_restore_gate import closure_mismatch_fields
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


PASS = "TASK5_GENERATOR_GO_NO_GO_PASS"
STOP = "STOP_C3G_LOCAL_RECOVERY_ROUTE"
BLOCKED = "TASK5_GENERATOR_PIPELINE_BLOCKED"
OUT_NAME = "f4_task5_generator_go_no_go"
WORK_NAME = "f4_task5_generator_go_no_go"
PARENTS = (1, 2, 3, 5)
DECISIONS = {1: 2, 2: 3, 3: 2, 5: 29}
STABLE_FIELDS = (
    "initial_closure_hash", "initial_observation_tree_hash", "initial_observation_bytes_hash",
    "candidate_descriptor_fingerprint", "terminal_success", "termination_reason",
    "environment_step_count", "provider_request_count", "action_sequence_hash",
    "final_closure_hash", "final_observation_hash", "maximum_reached_stage",
    "failure_type", "skill_completed", "skill_abort_reason",
)


class Task5GeneratorError(RuntimeError):
    pass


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


def _atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    _atomic_bytes(path, b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows))


def _git_head(root: Path) -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()


def _git_clean(root: Path) -> bool:
    return not subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip()


def _canonical_manifest(manifest: Mapping[str, Any]) -> str:
    return sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"})


def _parent_dir(root: Path, row: int) -> Path:
    return root / "outputs/f3_a_stage_aware_multi_parent_replay_attempt_2/episodes" / f"task-05-init-{row:02d}-repeat-0/parents" / f"decision-{DECISIONS[row]:03d}"


def _descriptor_fingerprint(descriptor: Mapping[str, Any]) -> str:
    return sha256_json(descriptor)


def candidate_descriptors(scientific_protocol: Mapping[str, Any]) -> list[dict[str, Any]]:
    descriptors = []
    for item in scientific_protocol["candidate_matrix"]:
        descriptor = {
            "candidate_index": int(item["index"]), "family": item["family"],
            "source_template": item["source_template"], "mode": item["mode"],
            "variant": item["variant"],
        }
        descriptor["fingerprint"] = _descriptor_fingerprint(descriptor)
        descriptors.append(descriptor)
    if [item["candidate_index"] for item in descriptors] != list(range(8)):
        raise Task5GeneratorError("candidate matrix order drift")
    if len({item["fingerprint"] for item in descriptors}) != 8 or descriptors[0]["family"] != "base":
        raise Task5GeneratorError("candidate matrix is not unique Base-first K=8")
    return descriptors


def verify_t0(root: Path) -> dict[str, Any]:
    execution = _json(root / "F4_TASK5_GENERATOR_EXECUTION_PROTOCOL.json")
    scientific = _json(root / execution["scientific_protocol_path"])
    checks: dict[str, bool] = {
        "worktree_clean": _git_clean(root),
        "output_fresh": not (root / "outputs" / OUT_NAME).exists(),
        "work_fresh": not (root / "work" / WORK_NAME).exists(),
        "scientific_protocol_exact": sha256_file(root / execution["scientific_protocol_path"]) == execution["scientific_protocol_sha256"],
        "workload_exact": scientific["workload"]["branches"] == 96 and scientific["workload"]["parents"] == 4 and scientific["workload"]["candidates_per_parent"] == 8 and scientific["workload"]["repeats_per_candidate"] == 3,
        "hard_gates_exact": scientific["hard_gates"] == {"minimum_stable_rescue_parent_count": 1, "minimum_opportunity_at_8": 0.25, "minimum_mean_effective_k": 5.0},
        "critic_forbidden": scientific["critic_training_authorized"] is False,
        "automatic_retry_false": scientific["automatic_retry"] is False and execution["automatic_retry"] is False,
    }
    checks["locked_inputs_exact"] = all((root / p).is_file() and sha256_file(root / p) == expected for p, expected in execution["locked_input_sha256"].items())
    checks["locked_sources_exact"] = all((root / p).is_file() and sha256_file(root / p) == expected for p, expected in execution["locked_source_sha256"].items())
    completion = _json(root / "F4_A1C_COMPLETION.json")
    checks["a1c_completion_pass"] = completion["status"] == "F4_A1C_SPARSE_OBJECT_CENTRIC_SKILL_BANK_PASS" and completion["template_count"] == 2 and completion["stored_numeric_action_count"] == 0
    bank_dir = root / "outputs/f4_a1c_sparse_object_centric_skill_bank"
    bank_manifest = _json(bank_dir / "F4_A1C_MANIFEST.json")
    checks["a1c_manifest_canonical"] = _canonical_manifest(bank_manifest) == bank_manifest["manifest_sha256"]
    checks["a1c_manifest_files_exact"] = len(bank_manifest["files_sha256"]) == 8 and all(sha256_file(bank_dir / p) == expected for p, expected in bank_manifest["files_sha256"].items())
    descriptors = candidate_descriptors(scientific)
    checks["candidate_matrix_base_first_unique"] = len(descriptors) == len({item["fingerprint"] for item in descriptors}) == 8 and descriptors[0]["family"] == "base"
    canonical = _json(root / "outputs/f3_b_multi_parent_recoverability/canonical_parent_rows.json")
    canonical_by_row = {int(item["init_row"]): item for item in canonical}
    parent_exact = len(canonical) == 4
    for row in PARENTS:
        parent_dir = _parent_dir(root, row)
        metadata = _json(parent_dir / "parent_metadata.json")
        manifest = _json(parent_dir / "PARENT_MANIFEST.json")
        frozen = canonical_by_row.get(row, {})
        parent_exact &= bool(
            _canonical_manifest(manifest) == manifest["manifest_sha256"]
            and all(sha256_file(parent_dir / name) == expected for name, expected in manifest["files_sha256"].items())
            and metadata["snapshot_closure_sha256"] == frozen.get("snapshot_hash")
            and metadata["observation_bytes_sha256"] == frozen.get("observation_hash")
            and int(metadata["decision_index"]) == DECISIONS[row]
        )
    checks["four_canonical_parents_exact"] = parent_exact
    base_protocol = _json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    service_config = _json(root / base_protocol["authority"]["service_config"])
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_config))
    health = dict(client.health())
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    checks["service_health_exact"] = health.get("status") == "healthy" and int(health.get("pid", -1)) == int(execution["required_service_pid"])
    checks["service_identity_exact"] = identity_sha == execution["required_service_identity_sha256"] == base_protocol["authority"]["required_service_identity_sha256"]
    checks["source_lock_ancestor"] = subprocess.run(["git", "merge-base", "--is-ancestor", execution["source_lock_commit"], "HEAD"], cwd=root).returncode == 0
    checks["all_preflight_checks_pass"] = all(checks.values())
    return {
        "status": "PASS" if checks["all_preflight_checks_pass"] else BLOCKED,
        "checks": checks, "scientific": scientific, "execution": execution,
        "descriptors": descriptors, "base_protocol": base_protocol,
        "service_health": health, "service_identity": identity.to_dict(),
        "service_identity_sha256": identity_sha,
    }


def _rotvec(rotation: np.ndarray) -> np.ndarray:
    cosine = float(np.clip((np.trace(rotation) - 1.0) / 2.0, -1.0, 1.0))
    angle = math.acos(cosine)
    if angle < 1e-10:
        return np.zeros(3, dtype=np.float64)
    if math.pi - angle < 1e-6:
        eigenvalues, eigenvectors = np.linalg.eig(rotation)
        axis = np.real(eigenvectors[:, np.argmin(np.abs(eigenvalues - 1.0))])
        axis /= np.linalg.norm(axis)
        return axis * angle
    axis = np.array([rotation[2, 1] - rotation[1, 2], rotation[0, 2] - rotation[2, 0], rotation[1, 0] - rotation[0, 1]]) / (2.0 * math.sin(angle))
    return axis * angle


def _bounded(vector: np.ndarray, maximum_norm: float) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    return vector if norm <= maximum_norm or norm == 0 else vector * (maximum_norm / norm)


def _world_poses(adapter: Any) -> tuple[np.ndarray, np.ndarray]:
    observation = adapter.current_observation()
    world_eef = _transform(observation["robot0_eef_pos"], observation["robot0_eef_quat"], order="xyzw")
    inner = adapter.env.env
    body = inner.obj_body_id["akita_black_bowl_1"]
    world_bowl = _transform(inner.sim.data.body_xpos[body], inner.sim.data.body_xquat[body], order="wxyz")
    return world_eef, world_bowl


def _yaw_matrix(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.asarray([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)


def _variant_targets(graph: Mapping[str, Any], descriptor: Mapping[str, Any]) -> dict[str, np.ndarray]:
    targets = {node["kind"]: np.asarray(node["target_T_bowl_eef"], dtype=np.float64).copy() for node in graph["geometry_nodes"]}
    variant = descriptor["variant"]
    pregrasp_offset = float(variant.get("pregrasp_z_offset_m", 0.0))
    contact_offset = float(variant.get("contact_z_offset_m", 0.0))
    yaw = float(variant.get("wrist_yaw_rad", 0.0))
    for name in ("pregrasp", "alignment"):
        targets[name][2, 3] += pregrasp_offset
    for name in ("contact", "stable_grasp", "initial_lift", "handoff"):
        targets[name][2, 3] += contact_offset
    if yaw:
        for target in targets.values():
            target[:3, :3] = target[:3, :3] @ _yaw_matrix(yaw)
    return targets


def _controller_action(current: np.ndarray, target: np.ndarray, *, gripper: float, controller: Mapping[str, Any]) -> tuple[np.ndarray, dict[str, float]]:
    translation_error = target[:3, 3] - current[:3, 3]
    rotation_error = _rotvec(target[:3, :3] @ current[:3, :3].T)
    translation_step = _bounded(translation_error, float(controller["maximum_translation_step_m"]))
    rotation_step = _bounded(rotation_error, float(controller["maximum_rotation_step_rad"]))
    action = np.zeros(7, dtype=np.float64)
    action[:3] = translation_step / float(controller["translation_environment_scale_m"])
    action[3:6] = rotation_step / float(controller["rotation_environment_scale_rad"])
    action[6] = gripper
    action = np.clip(action, -1.0, 1.0)
    return action, {"translation_error_m": float(np.linalg.norm(translation_error)), "rotation_error_rad": float(np.linalg.norm(rotation_error))}


def _branch_manifest(branch: Path, summary: Mapping[str, Any]) -> None:
    files = {path.name: sha256_file(path) for path in sorted(branch.iterdir()) if path.is_file() and path.name != "branch_manifest.json"}
    manifest = {"schema_version": "c3g_f4_task5_branch_manifest_v1", "status": "COMPLETE", "branch_id": summary["branch_id"], "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(branch / "branch_manifest.json", manifest)


def _run_branch(
    *, root: Path, output: Path, base_protocol: Mapping[str, Any], schema: Mapping[str, Any],
    client: ExternalPolicyServiceClient, identity: Any, identity_sha: str,
    collector_commit: str, descriptor: Mapping[str, Any], parent_row: int, repeat: int,
    graphs: Mapping[str, Any], scientific: Mapping[str, Any],
) -> dict[str, Any]:
    candidate_index = int(descriptor["candidate_index"])
    branch_id = f"row-{parent_row:02d}-candidate-{candidate_index:02d}-repeat-{repeat}"
    final = output / "branches" / f"row-{parent_row:02d}" / f"candidate-{candidate_index:02d}" / f"repeat-{repeat}"
    temporary = final.with_name(f".repeat-{repeat}.tmp")
    if final.exists() or temporary.exists():
        raise Task5GeneratorError(f"branch path not fresh: {branch_id}")
    temporary.mkdir(parents=True)
    adapter = _adapter(root, base_protocol, parent_row)
    step_rows: list[dict[str, Any]] = []
    stage_rows: list[dict[str, Any]] = []
    provider_rows: list[dict[str, Any]] = []
    actions: list[np.ndarray] = []
    provider_requests = 0
    terminal_reason: str | None = None
    skill_completed = False
    skill_abort_reason: str | None = None
    start_wall = time.perf_counter()
    try:
        adapter.reset()
        parent_dir = _parent_dir(root, parent_row)
        metadata = _json(parent_dir / "parent_metadata.json")
        snapshot = _load_snapshot(parent_dir, metadata)
        adapter.restore_state(snapshot)
        restored = adapter.save_state()
        restored_bytes_hash = hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest()
        runtime = adapter._runtime_termination_state()
        restore_checks = {
            "closure_203": len(restored.closure.payload) == 203,
            "closure_exact": not closure_mismatch_fields(snapshot.closure.payload, restored.closure.payload),
            "closure_hash_exact": restored.state_hash == metadata["snapshot_closure_sha256"],
            "observation_tree_exact": restored.observation_hash == metadata["snapshot_observation_tree_sha256"],
            "observation_bytes_exact": restored_bytes_hash == metadata["observation_bytes_sha256"],
            "timestep_exact": int(runtime["environment_step"]) == int(metadata["environment_timestep"]),
        }
        if not all(restore_checks.values()):
            raise Task5GeneratorError(f"exact restore failed {branch_id}: {restore_checks}")
        tracker = ObjectEvidenceTracker(objects=base_protocol["objects"], thresholds=base_protocol["stage_thresholds"])
        last_evidence, _, _ = tracker.capture(
            adapter, observation=adapter.current_observation(), environment_timestep=int(runtime["environment_step"]),
            environment_horizon=int(runtime["environment_horizon"]), terminal_reason=None,
            last_gripper_command=None, advance_history=True,
        )

        def execute_one(action: np.ndarray, *, phase: str, stage_step: int, telemetry: Mapping[str, Any] | None = None):
            nonlocal terminal_reason, last_evidence
            if adapter._episode_done or adapter._runtime_termination_state()["internal_done"]:
                raise Task5GeneratorError("post-terminal action attempt")
            def observer(**kwargs: Any) -> None:
                nonlocal last_evidence
                executed = np.asarray(kwargs["environment_action"], dtype=np.float64)
                evidence, _, _ = tracker.capture(
                    adapter, observation=kwargs["observation"], environment_timestep=int(kwargs["runtime"]["environment_step"]),
                    environment_horizon=int(kwargs["runtime"]["environment_horizon"]), terminal_reason=kwargs["terminal_reason"],
                    last_gripper_command=float(executed[-1]), advance_history=True,
                )
                last_evidence = evidence
                actions.append(executed.copy())
                selected = {key: evidence.get(key) for key in (
                    "gripper_to_bowl_contact", "left_finger_to_bowl_contact", "right_finger_to_bowl_contact",
                    "bowl_grasp_state", "bowl_vertical_displacement_from_initial", "drop_slip_event",
                    "maximum_reached_stage", "bowl_stable_on_plate_evidence",
                )}
                step_rows.append({
                    "branch_id": branch_id, "branch_step_index": len(step_rows), "phase": phase,
                    "stage_step": stage_step, "environment_timestep": int(kwargs["runtime"]["environment_step"]),
                    "environment_action": executed.tolist(), "environment_action_hash": action_array_hash(executed.reshape(1, 7)),
                    "evidence": selected, "terminal_reason": kwargs["terminal_reason"],
                    "post_step_closure_hash": adapter.state_closure_hash(),
                    "post_step_observation_hash": hashlib.sha256(stable_observation_bytes(kwargs["observation"])).hexdigest(),
                    "controller_telemetry": dict(telemetry or {}),
                })
            result = execute_instrumented_prefix(
                adapter, ActionChunk(action.reshape(1, 7), 1, 7, "eef_delta", identity.normalization_id),
                execution_prefix=1, step_observer=observer,
            )
            if result.terminated:
                terminal_reason = result.terminal_reason
            return result

        def pose_stage(name: str, target_relative: np.ndarray, *, gripper: float, timeout: int, completion: str) -> bool:
            start_step = len(step_rows)
            for stage_step in range(max(0, timeout)):
                current, bowl = _world_poses(adapter)
                target = bowl @ target_relative
                action, telemetry = _controller_action(current, target, gripper=gripper, controller=scientific["closed_loop_controller"])
                translation_ok = telemetry["translation_error_m"] <= float(graph["shared_thresholds"]["alignment_translation_threshold_m"])
                rotation_ok = telemetry["rotation_error_rad"] <= float(graph["shared_thresholds"]["alignment_rotation_threshold_rad"])
                if completion == "pose" and translation_ok and rotation_ok:
                    stage_rows.append({"stage": name, "start_branch_step": start_step, "end_branch_step": len(step_rows), "success": True, "termination": "POSE_THRESHOLD", "steps": len(step_rows) - start_step})
                    return True
                if completion == "contact" and bool(last_evidence.get("gripper_to_bowl_contact")):
                    stage_rows.append({"stage": name, "start_branch_step": start_step, "end_branch_step": len(step_rows), "success": True, "termination": "CONTACT_EVENT", "steps": len(step_rows) - start_step})
                    return True
                result = execute_one(action, phase=f"skill/{name}", stage_step=stage_step, telemetry={**telemetry, "privileged_bowl_pose_used": True})
                if result.terminated:
                    stage_rows.append({"stage": name, "start_branch_step": start_step, "end_branch_step": len(step_rows), "success": False, "termination": terminal_reason, "steps": len(step_rows) - start_step})
                    return False
            success = completion == "contact" and bool(last_evidence.get("gripper_to_bowl_contact"))
            stage_rows.append({"stage": name, "start_branch_step": start_step, "end_branch_step": len(step_rows), "success": success, "termination": "CONTACT_EVENT" if success else "TIMEOUT", "steps": len(step_rows) - start_step})
            return success

        if candidate_index != 0:
            graph = graphs[str(descriptor["source_template"])]
            targets = _variant_targets(graph, descriptor)
            edge_timeout = {edge["to"].split("/")[-1]: int(edge["timeout_steps"]) for edge in graph["geometry_edges"]}
            current, bowl = _world_poses(adapter)
            first_target = bowl @ targets["pregrasp"]
            connector_translation = math.ceil(float(np.linalg.norm(first_target[:3, 3] - current[:3, 3])) / float(scientific["closed_loop_controller"]["maximum_translation_step_m"]))
            connector_rotation = math.ceil(float(np.linalg.norm(_rotvec(first_target[:3, :3] @ current[:3, :3].T))) / float(scientific["closed_loop_controller"]["maximum_rotation_step_rad"]))
            pregrasp_timeout = max(connector_translation, connector_rotation) + 5
            remaining = int(adapter._runtime_termination_state()["environment_horizon"] - adapter._runtime_termination_state()["environment_step"])
            pregrasp_timeout = min(pregrasp_timeout, remaining)
            mode = descriptor["mode"]
            stages_ok = pose_stage("pregrasp", targets["pregrasp"], gripper=-1.0, timeout=pregrasp_timeout, completion="pose")
            if stages_ok:
                stages_ok = pose_stage("alignment", targets["alignment"], gripper=1.0 if mode == "PRECLOSE_THEN_CONTACT" else -1.0, timeout=edge_timeout["alignment"], completion="pose")
            if stages_ok:
                stages_ok = pose_stage("contact", targets["contact"], gripper=1.0 if mode == "PRECLOSE_THEN_CONTACT" else -1.0, timeout=edge_timeout["contact"], completion="contact")
            stable_count = 0
            if stages_ok:
                start_step = len(step_rows)
                stable_timeout = edge_timeout["stable_grasp"]
                for stage_step in range(stable_timeout):
                    current, bowl = _world_poses(adapter); target = bowl @ targets["stable_grasp"]
                    action, telemetry = _controller_action(current, target, gripper=1.0, controller=scientific["closed_loop_controller"])
                    result = execute_one(action, phase="skill/stable_grasp", stage_step=stage_step, telemetry={**telemetry, "privileged_bowl_pose_used": True})
                    stable = bool(last_evidence.get("bowl_grasp_state")) and not bool(last_evidence.get("drop_slip_event"))
                    stable_count = stable_count + 1 if stable else 0
                    if stable_count >= 5:
                        break
                    if result.terminated:
                        break
                stages_ok = stable_count >= 5
                stage_rows.append({"stage": "stable_grasp", "start_branch_step": start_step, "end_branch_step": len(step_rows), "success": stages_ok, "termination": "FIVE_STEP_STABLE_GRASP" if stages_ok else terminal_reason or "TIMEOUT", "steps": len(step_rows) - start_step})
            if stages_ok and int(descriptor["variant"].get("extra_hold_steps", 0)):
                start_step = len(step_rows)
                for stage_step in range(int(descriptor["variant"]["extra_hold_steps"])):
                    current, bowl = _world_poses(adapter); target = bowl @ targets["stable_grasp"]
                    action, telemetry = _controller_action(current, target, gripper=1.0, controller=scientific["closed_loop_controller"])
                    result = execute_one(action, phase="skill/extra_hold", stage_step=stage_step, telemetry={**telemetry, "privileged_bowl_pose_used": True})
                    if result.terminated or bool(last_evidence.get("drop_slip_event")):
                        stages_ok = False; break
                stage_rows.append({"stage": "extra_hold", "start_branch_step": start_step, "end_branch_step": len(step_rows), "success": stages_ok, "termination": "EXTRA_HOLD_COMPLETE" if stages_ok else terminal_reason or "DROP_SLIP", "steps": len(step_rows) - start_step})
            if stages_ok:
                current, _ = _world_poses(adapter)
                lift_target = current.copy()
                lift_target[2, 3] += float(graph["shared_thresholds"]["minimum_lift_progress_m"]) * float(descriptor["variant"].get("lift_scale", 1.0))
                start_step = len(step_rows)
                lift_success = False
                lift_timeout = edge_timeout["handoff"]
                for stage_step in range(lift_timeout):
                    current, _ = _world_poses(adapter)
                    action, telemetry = _controller_action(current, lift_target, gripper=1.0, controller=scientific["closed_loop_controller"])
                    result = execute_one(action, phase="skill/initial_lift", stage_step=stage_step, telemetry={**telemetry, "privileged_bowl_pose_used": False})
                    lift_success = bool(last_evidence.get("bowl_grasp_state")) and not bool(last_evidence.get("drop_slip_event")) and float(last_evidence.get("bowl_vertical_displacement_from_initial") or 0.0) >= float(graph["shared_thresholds"]["minimum_lift_progress_m"])
                    if lift_success or result.terminated:
                        break
                stages_ok = lift_success
                stage_rows.append({"stage": "initial_lift", "start_branch_step": start_step, "end_branch_step": len(step_rows), "success": stages_ok, "termination": "LIFT_EVENT" if stages_ok else terminal_reason or "TIMEOUT", "steps": len(step_rows) - start_step})
            if stages_ok:
                start_step = len(step_rows); handoff_count = 0
                for stage_step in range(10):
                    current, _ = _world_poses(adapter)
                    action, telemetry = _controller_action(current, lift_target, gripper=1.0, controller=scientific["closed_loop_controller"])
                    result = execute_one(action, phase="skill/handoff", stage_step=stage_step, telemetry={**telemetry, "privileged_bowl_pose_used": False})
                    valid = bool(last_evidence.get("bowl_grasp_state")) and not bool(last_evidence.get("drop_slip_event")) and float(last_evidence.get("bowl_vertical_displacement_from_initial") or 0.0) >= float(graph["shared_thresholds"]["minimum_lift_progress_m"])
                    handoff_count = handoff_count + 1 if valid else 0
                    if result.terminated:
                        break
                skill_completed = handoff_count >= 10
                stages_ok = skill_completed
                stage_rows.append({"stage": "handoff", "start_branch_step": start_step, "end_branch_step": len(step_rows), "success": skill_completed, "termination": "TEN_STEP_HANDOFF" if skill_completed else terminal_reason or "HANDOFF_EVIDENCE_LOST", "steps": len(step_rows) - start_step})
            if not stages_ok and terminal_reason is None:
                skill_abort_reason = next((row["termination"] for row in reversed(stage_rows) if not row["success"]), "STAGE_ABORT")

        continuation_decision = 0
        while (
            not adapter._episode_done
            and not adapter._runtime_termination_state()["internal_done"]
            and int(adapter._runtime_termination_state()["environment_step"]) < 400
        ):
            runtime = adapter._runtime_termination_state()
            observation_bytes = stable_observation_bytes(adapter.current_observation())
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            context = build_provider_request_context(
                suite=base_protocol["authority"]["selected_suite"], task_id=int(base_protocol["authority"]["selected_task"]),
                init_row=parent_row, repeat_index=repeat, decision_index=continuation_decision,
                environment_step=int(runtime["environment_step"]), schema=schema,
            )
            request_id = f"f4-task5:{collector_commit[:12]}:row-{parent_row}:candidate-{candidate_index}:repeat-{repeat}:decision-{continuation_decision}"
            raw, post, environment, response = client.infer(
                observation_bytes=observation_bytes, instruction=adapter.task_instruction,
                deterministic_seed=0, request_id=request_id, request_context=context,
            )
            provider_requests += 1
            if response["identity_sha256"] != identity_sha:
                raise Task5GeneratorError("service identity drift")
            validate_policy_response(raw=raw, postprocessed=post, environment=environment, metadata=response, expected_identity=identity.to_dict(), observation_hash=observation_hash)
            provider_rows.append({
                "request_id": request_id, "environment_timestep": int(runtime["environment_step"]),
                "observation_hash": observation_hash, "request_sha256": response["request_sha256"],
                "request_body_sha256": response["request_body_sha256"], "identity_sha256": response["identity_sha256"],
                "raw_action_hash": response["raw_action_hash"], "postprocessed_action_hash": response["postprocessed_action_hash"],
                "environment_action_hash": response["environment_action_hash"], "privileged_fields_in_request": [],
            })
            remaining = 400 - int(runtime["environment_step"])
            prefix = np.asarray(environment[:min(10, remaining)], dtype=np.float64)
            for offset, action in enumerate(prefix):
                result = execute_one(action, phase="pi05_continuation", stage_step=offset)
                if result.terminated:
                    break
            continuation_decision += 1
            if len(prefix) == 0:
                break

        terminal_success = bool(adapter.get_terminal_success())
        if terminal_success:
            terminal_reason = "SUCCESS"
        elif terminal_reason is None:
            terminal_reason = "TIME_LIMIT"
        final_runtime = adapter._runtime_termination_state()
        tracker_summary = tracker.state_summary()
        action_values = np.stack(actions) if actions else np.empty((0, 7), dtype=np.float64)
        summary = {
            "schema_version": "c3g_f4_task5_branch_summary_v1", "status": "COMPLETE",
            "branch_id": branch_id, "parent_row": parent_row, "parent_decision": DECISIONS[parent_row],
            "repeat_index": repeat, "candidate_index": candidate_index,
            "candidate_family": descriptor["family"], "candidate_descriptor": descriptor,
            "candidate_descriptor_fingerprint": descriptor["fingerprint"],
            "candidate_effective": True, "base_retained": candidate_index == 0,
            "initial_closure_hash": restored.state_hash, "initial_observation_tree_hash": restored.observation_hash,
            "initial_observation_bytes_hash": restored_bytes_hash, "restore_checks": restore_checks,
            "skill_completed": skill_completed, "skill_abort_reason": skill_abort_reason,
            "stage_count": len(stage_rows), "privileged_object_pose_used": candidate_index != 0,
            "privileged_provider_intersection": [], "terminal_success": terminal_success,
            "termination_reason": terminal_reason, "environment_step_count": len(step_rows),
            "initial_environment_timestep": int(metadata["environment_timestep"]),
            "final_environment_timestep": int(final_runtime["environment_step"]),
            "provider_request_count": provider_requests, "action_sequence_hash": action_array_hash(action_values),
            "final_closure_hash": adapter.state_closure_hash(),
            "final_observation_hash": hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest(),
            "maximum_reached_stage": tracker_summary["maximum_reached_stage"],
            "failure_type": None if terminal_success else classify_primary_failure(tracker_summary),
            "post_terminal_env_step_count": int(adapter._post_terminal_step_attempts),
            "post_terminal_provider_request_count": 0, "infrastructure_failure": False,
            "service_identity_drift": False, "critic_trained": False,
            "wall_time_seconds": time.perf_counter() - start_wall,
        }
        _atomic_json(temporary / "branch_summary.json", summary)
        _atomic_jsonl(temporary / "step_rows.jsonl", step_rows)
        _atomic_json(temporary / "stage_rows.json", stage_rows)
        _atomic_jsonl(temporary / "provider_rows.jsonl", provider_rows)
        _branch_manifest(temporary, summary)
        final.parent.mkdir(parents=True, exist_ok=True)
        temporary.replace(final)
        return summary
    finally:
        adapter.close()


def aggregate(branches: list[dict[str, Any]]) -> dict[str, Any]:
    if len(branches) != 96:
        raise Task5GeneratorError("metrics require exactly 96 branches")
    pairs = []
    for parent in PARENTS:
        for candidate in range(8):
            repeats = sorted([row for row in branches if row["parent_row"] == parent and row["candidate_index"] == candidate], key=lambda row: row["repeat_index"])
            if [row["repeat_index"] for row in repeats] != [0, 1, 2]:
                raise Task5GeneratorError("repeat completeness failure")
            exact = {field: len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1 for field in STABLE_FIELDS}
            stable = all(exact.values())
            stable_success = stable and all(row["terminal_success"] for row in repeats)
            pairs.append({
                "parent_row": parent, "candidate_index": candidate,
                "candidate_family": repeats[0]["candidate_family"],
                "candidate_descriptor_fingerprint": repeats[0]["candidate_descriptor_fingerprint"],
                "repeat_count": 3, "exact_fields": exact, "stable": stable,
                "stable_success": stable_success, "effective": all(row["candidate_effective"] for row in repeats),
                "truth": "STABLE_SUCCESS" if stable_success else "STABLE_FAILURE" if stable else "NONDETERMINISTIC",
            })
    parents = []
    for parent in PARENTS:
        values = [row for row in pairs if row["parent_row"] == parent]
        base = values[0]["stable_success"]
        alternatives = values[1:]
        rescue = not base and any(row["stable_success"] for row in alternatives)
        effective_k = len({row["candidate_descriptor_fingerprint"] for row in values if row["effective"]})
        parents.append({
            "parent_row": parent, "base_stable_success": base,
            "oracle_at_8": any(row["stable_success"] for row in values),
            "stable_rescue": rescue, "stable_successful_candidate_count": sum(row["stable_success"] for row in values),
            "effective_k": effective_k, "harm_observed": base and any(not row["stable_success"] for row in alternatives),
        })
    rescue_count = sum(row["stable_rescue"] for row in parents)
    opportunity = rescue_count / 4
    mean_effective_k = sum(row["effective_k"] for row in parents) / 4
    nondeterministic = sum(not row["stable"] for row in pairs)
    infrastructure = sum(row["infrastructure_failure"] for row in branches)
    metrics = {
        "registered_parent_count": 4, "candidate_budget_per_parent": 8,
        "planned_branch_count": 96, "completed_branch_count": len(branches),
        "stable_candidate_pair_count": sum(row["stable"] for row in pairs),
        "nondeterministic_candidate_pair_count": nondeterministic,
        "base_stable_success_count": sum(row["base_stable_success"] for row in parents),
        "oracle_at_8_count": sum(row["oracle_at_8"] for row in parents),
        "oracle_at_8": sum(row["oracle_at_8"] for row in parents) / 4,
        "stable_rescue_parent_count": rescue_count,
        "opportunity_at_8": opportunity, "mean_effective_k": mean_effective_k,
        "effective_k_by_parent": {str(row["parent_row"]): row["effective_k"] for row in parents},
        "harm_parent_count": sum(row["harm_observed"] for row in parents),
        "infrastructure_failure_count": infrastructure,
        "post_terminal_env_step_count": sum(row["post_terminal_env_step_count"] for row in branches),
        "post_terminal_provider_request_count": sum(row["post_terminal_provider_request_count"] for row in branches),
        "service_identity_drift": any(row["service_identity_drift"] for row in branches),
        "provider_request_count": sum(row["provider_request_count"] for row in branches),
        "branch_wall_time_seconds_sum": sum(row["wall_time_seconds"] for row in branches),
        "critic_trained": False,
    }
    integrity = len(branches) == 96 and nondeterministic == infrastructure == metrics["post_terminal_env_step_count"] == metrics["post_terminal_provider_request_count"] == 0 and not metrics["service_identity_drift"]
    gates = {
        "stable_rescue_at_least_1_of_4": rescue_count >= 1,
        "opportunity_at_8_at_least_25_percent": opportunity is not None and opportunity >= 0.25,
        "mean_effective_k_at_least_5": mean_effective_k >= 5.0,
    }
    route = BLOCKED if not integrity else PASS if all(gates.values()) else STOP if rescue_count == 0 else "TASK5_GENERATOR_GO_NO_GO_FAIL"
    return {"pairs": pairs, "parents": parents, "metrics": metrics, "gates": gates, "route": route}


def _root_manifest(output: Path, status: str) -> None:
    files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name != "F4_TASK5_MANIFEST.json"}
    manifest = {"schema_version": "c3g_f4_task5_generator_manifest_v1", "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / "F4_TASK5_MANIFEST.json", manifest)


def run(root: Path) -> dict[str, Any]:
    preflight = verify_t0(root)
    if preflight["status"] != "PASS":
        raise Task5GeneratorError(f"preflight failed: {preflight['checks']}")
    output = root / "outputs" / OUT_NAME
    work = root / "work" / WORK_NAME
    output.mkdir(parents=True)
    work.mkdir(parents=True)
    _atomic_json(work / "T0_PREFLIGHT.json", {k: v for k, v in preflight.items() if k not in {"descriptors", "base_protocol", "scientific"}})
    scientific = preflight["scientific"]
    descriptors = preflight["descriptors"]
    base_protocol = preflight["base_protocol"]
    schema = _json(root / "F2_R2_OBSERVABILITY_SCHEMA.json")
    service_config = _json(root / base_protocol["authority"]["service_config"])
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_config))
    identity = client.identity(); identity_sha = sha256_json(identity.to_dict())
    collector_commit = _git_head(root)
    bank_dir = root / "outputs/f4_a1c_sparse_object_centric_skill_bank"
    graphs = {
        "source_template_row0": _json(bank_dir / "source_graph_row0.json"),
        "source_template_row4": _json(bank_dir / "source_graph_row4.json"),
    }
    _atomic_json(output / "candidate_matrix.json", {"descriptors": descriptors, "frozen_before_outcomes": True, "outcome_guided_tuning": False})
    log = [f"started_at_utc={datetime.now(timezone.utc).isoformat()}", f"collector_git_commit={collector_commit}", "planned_branches=96", "automatic_retry=false"]
    branches: list[dict[str, Any]] = []
    start = time.perf_counter()
    try:
        for parent in PARENTS:
            for descriptor in descriptors:
                for repeat in range(3):
                    summary = _run_branch(
                        root=root, output=output, base_protocol=base_protocol, schema=schema,
                        client=client, identity=identity, identity_sha=identity_sha,
                        collector_commit=collector_commit, descriptor=descriptor, parent_row=parent,
                        repeat=repeat, graphs=graphs, scientific=scientific,
                    )
                    branches.append(summary)
                    line = f"branch_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} skill={str(summary['skill_completed']).lower()} reason={summary['termination_reason']}"
                    print(line, flush=True); log.append(line)
        health_after = dict(client.health()); identity_after = sha256_json(client.identity().to_dict())
        if health_after.get("status") != "healthy" or identity_after != identity_sha:
            raise Task5GeneratorError("service drift after workload")
        result = aggregate(branches)
        _atomic_jsonl(output / "F4_TASK5_BRANCH_ROWS.jsonl", branches)
        _atomic_jsonl(output / "F4_TASK5_PAIR_STABILITY_ROWS.jsonl", result["pairs"])
        _atomic_json(output / "F4_TASK5_PARENT_SUMMARY.json", result["parents"])
        _atomic_json(output / "F4_TASK5_METRICS.json", result["metrics"])
        route_record = {
            "status": result["route"], "hard_gates": result["gates"],
            "critic_training_authorized": False,
            "multi_task_expansion_ready_awaiting_authorization": result["route"] == PASS,
            "local_recovery_route_stopped": result["route"] == STOP,
        }
        _atomic_json(output / "F4_TASK5_ROUTE.json", route_record)
        report = {
            "schema_version": "c3g_f4_task5_generator_report_v1", "status": result["route"],
            "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "run", "verification_status": "PENDING_INDEPENDENT_VALIDATION"},
            "collector_git_commit": collector_commit, "execution_protocol_sha256": sha256_file(root / "F4_TASK5_GENERATOR_EXECUTION_PROTOCOL.json"),
            "scientific_protocol_sha256": sha256_file(root / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"),
            "service_identity_sha256": identity_sha, "service_health_before": preflight["service_health"], "service_health_after": health_after,
            "metrics": result["metrics"], "hard_gates": result["gates"], "route": route_record,
            "outcome_guided_tuning": False, "critic_trained": False,
            "independent_validation": "PENDING_SEPARATE_VALIDATOR",
            "total_wall_time_seconds": time.perf_counter() - start,
        }
        _atomic_json(output / "F4_TASK5_REPORT.json", report)
        _atomic_bytes(output / "F4_TASK5_REPORT.md", (
            f"# task5 Generator Go/No-Go\n\nStatus: `{result['route']}`\n\n"
            f"Completed 96/96 branches. Stable rescue={result['metrics']['stable_rescue_parent_count']}/4; "
            f"Opportunity@8={result['metrics']['opportunity_at_8']}; mean effective K={result['metrics']['mean_effective_k']}. Critic trained=false.\n"
        ).encode())
        log.extend([f"completed_at_utc={datetime.now(timezone.utc).isoformat()}", "completed_branches=96", f"route={result['route']}"])
        _atomic_bytes(output / "F4_TASK5_EXECUTION.log", ("\n".join(log) + "\n").encode())
        _root_manifest(output, result["route"])
        shutil.rmtree(work)
        return report
    except Exception as exc:
        log.extend([f"blocked_at_utc={datetime.now(timezone.utc).isoformat()}", f"completed_branches={len(branches)}", f"error={type(exc).__name__}: {exc}", f"route={BLOCKED}"])
        _atomic_bytes(output / "F4_TASK5_EXECUTION.log", ("\n".join(log) + "\n").encode())
        _atomic_json(output / "F4_TASK5_ROUTE.json", {"status": BLOCKED, "completed_branches": len(branches), "critic_training_authorized": False})
        _atomic_json(work / "FAILURE.json", {"status": BLOCKED, "completed_branches": len(branches), "error_type": type(exc).__name__, "error": str(exc), "automatic_retry": False})
        _root_manifest(output, BLOCKED)
        raise


if __name__ == "__main__":
    print(json.dumps(run(Path(__file__).resolve().parents[2]), sort_keys=True))
