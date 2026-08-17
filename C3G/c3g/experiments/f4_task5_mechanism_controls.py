"""Execute the single frozen 60-branch task5 matched-control workload."""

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
from c3g.experiments.f4_task5_generator import (
    _controller_action,
    _parent_dir,
    _variant_targets,
    _world_poses,
)
from c3g.experiments.position_base_screen import validate_policy_response
from c3g.experiments.position_restore_gate import closure_mismatch_fields
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


OUT_NAME = "f4_task5_mechanism_attribution"
WORK_NAME = "f4_task5_mechanism_attribution"
PASS_M1 = "TASK5_MATCHED_CONTROLS_COMPLETE"
BLOCKED = "TASK5_MECHANISM_PIPELINE_BLOCKED"
CONTROLS = (
    "CONTROL_TIME_MATCHED_HOLD",
    "CONTROL_MAGNITUDE_MATCHED_BLIND",
    "CONTROL_WORLD_FRAME_REPLAY",
    "CONTROL_GEOMETRY_ONLY",
)
STABLE_FIELDS = (
    "initial_closure_hash", "initial_observation_tree_hash", "initial_observation_bytes_hash",
    "treatment_fingerprint", "terminal_success", "termination_reason", "environment_step_count",
    "provider_request_count", "action_sequence_hash", "boundary_closure_hash",
    "boundary_observation_hash", "final_closure_hash", "final_observation_hash",
    "maximum_reached_stage", "failure_type", "intervention_duration",
    "continuation_duration", "contact_at_continuation", "stable_grasp_at_continuation",
    "lift_progress_at_continuation",
)


class MechanismControlError(RuntimeError):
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


def git_clean(root: Path) -> bool:
    return not subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip()


def git_head(root: Path) -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()


def manifest_canonical(manifest: Mapping[str, Any]) -> bool:
    return sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"]


def verify_t0(root: Path) -> dict[str, Any]:
    execution = _json(root / "F4_TASK5_MECHANISM_EXECUTION_PROTOCOL.json")
    output = root / "outputs" / OUT_NAME
    matched = _json(output / "matched_control_protocol.json")
    task5 = root / "outputs/f4_task5_generator_go_no_go"
    existing = {path.name for path in output.iterdir() if path.is_file()}
    expected_m0 = {
        "M0_INPUT_LOCK.json", "successful_branch_inventory.jsonl", "successful_pair_inventory.json",
        "timeout_boundary_state_rows.jsonl", "mechanism_classification.json", "matched_control_protocol.json",
    }
    checks = {
        "worktree_clean": git_clean(root),
        "work_fresh": not (root / "work" / WORK_NAME).exists(),
        "m1_output_fresh": existing == expected_m0 and not (output / "matched_controls").exists(),
        "locked_inputs_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_input_sha256"].items()),
        "locked_sources_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_source_sha256"].items()),
        "original_task5_unchanged": sha256_file(task5 / "F4_TASK5_MANIFEST.json") == execution["original_task5_manifest_sha256"],
        "m0_pass": _json(output / "M0_INPUT_LOCK.json")["status"] == "TASK5_MECHANISM_M0_PASS",
        "matched_protocol_exact": sha256_file(output / "matched_control_protocol.json") == execution["matched_control_protocol_sha256"],
        "workload_exact": matched["pair_count"] == 5 and matched["control_count"] == 4 and matched["repeats"] == 3 and matched["planned_branch_count"] == 60,
        "control_order_exact": tuple(matched["controls"]) == CONTROLS,
        "no_outcome_adaptation": matched["outcomes_visible_before_protocol_freeze"] == 0,
        "forbidden_runs_zero": matched["critic_training_runs"] == matched["selector_training_runs"] == matched["generator_parameter_tuning"] == matched["new_task_count"] == matched["new_candidate_family_creation"] == 0,
        "automatic_retry_false": matched["automatic_retry"] is False and execution["automatic_retry"] is False,
        "source_lock_ancestor": subprocess.run(["git", "merge-base", "--is-ancestor", execution["source_lock_commit"], "HEAD"], cwd=root).returncode == 0,
    }
    base_protocol = _json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    service_config = _json(root / base_protocol["authority"]["service_config"])
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_config))
    health = dict(client.health())
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    checks["service_health_exact"] = health.get("status") == "healthy" and int(health.get("pid", -1)) == int(execution["required_service_pid"])
    checks["service_identity_exact"] = identity_sha == execution["required_service_identity_sha256"]
    checks["all_checks_pass"] = all(checks.values())
    return {
        "status": "PASS" if checks["all_checks_pass"] else BLOCKED,
        "checks": checks, "execution": execution, "matched": matched,
        "base_protocol": base_protocol, "health": health, "identity": identity.to_dict(),
        "identity_sha256": identity_sha,
    }


def contact_pair(evidence: Mapping[str, Any], first: str, second: str) -> bool:
    return any(
        {row.get("object_a"), row.get("object_b")} == {first, second}
        for row in evidence.get("object_attributed_contact_pairs", [])
    )


def current_world_eef(adapter: Any) -> np.ndarray:
    observation = adapter.current_observation()
    return _transform(observation["robot0_eef_pos"], observation["robot0_eef_quat"], order="xyzw")


def boundary_state(adapter: Any, evidence: Mapping[str, Any], action: np.ndarray, graph: Mapping[str, Any]) -> dict[str, Any]:
    observation = adapter.current_observation()
    world_eef = _transform(observation["robot0_eef_pos"], observation["robot0_eef_quat"], order="xyzw")
    world_bowl = _transform(observation["akita_black_bowl_1_pos"], observation["akita_black_bowl_1_quat"], order="wxyz")
    bowl_eef = np.linalg.inv(world_bowl) @ world_eef
    lift = float(evidence["bowl_vertical_displacement_from_initial"])
    return {
        "environment_timestep": int(adapter._runtime_termination_state()["environment_step"]),
        "eef_pose": world_eef.tolist(), "bowl_pose": world_bowl.tolist(), "T_bowl_eef": bowl_eef.tolist(),
        "eef_to_bowl_distance_m": float(np.linalg.norm(world_eef[:3, 3] - world_bowl[:3, 3])),
        "left_finger_contact": bool(evidence["left_finger_to_bowl_contact"]),
        "right_finger_contact": bool(evidence["right_finger_to_bowl_contact"]),
        "bilateral_contact": bool(evidence["left_finger_to_bowl_contact"] and evidence["right_finger_to_bowl_contact"]),
        "gripper_command": float(action[6]), "gripper_state": np.asarray(observation["robot0_gripper_qpos"]).tolist(),
        "stable_grasp_evidence": bool(evidence["bowl_grasp_state"]),
        "bowl_ramekin_contact": contact_pair(evidence, "black_bowl", "ramekin"),
        "bowl_vertical_displacement_m": lift,
        "minimum_lift_progress_m": float(graph["shared_thresholds"]["minimum_lift_progress_m"]),
        "lift_progress_reached": lift >= float(graph["shared_thresholds"]["minimum_lift_progress_m"]),
        "drop_slip": bool(evidence["drop_slip_event"]),
        "closure_hash": adapter.state_closure_hash(),
        "observation_hash": hashlib.sha256(stable_observation_bytes(observation)).hexdigest(),
    }


def branch_manifest(directory: Path, branch_id: str) -> None:
    files = {path.name: sha256_file(path) for path in sorted(directory.iterdir()) if path.is_file() and path.name != "branch_manifest.json"}
    manifest = {"schema_version": "c3g_f4_task5_mechanism_control_branch_manifest_v1", "status": "COMPLETE", "branch_id": branch_id, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(directory / "branch_manifest.json", manifest)


def run_branch(
    *, root: Path, output: Path, pair: Mapping[str, Any], control: str, repeat: int,
    base_protocol: Mapping[str, Any], schema: Mapping[str, Any], client: Any,
    identity: Any, identity_sha: str, collector_commit: str, graph: Mapping[str, Any],
    descriptor: Mapping[str, Any], scientific: Mapping[str, Any],
) -> dict[str, Any]:
    parent, candidate = int(pair["parent_id"]), int(pair["candidate_id"])
    control_slug = control.removeprefix("CONTROL_").lower()
    branch_id = f"row-{parent:02d}-candidate-{candidate:02d}-{control_slug}-repeat-{repeat}"
    final = output / "matched_controls" / f"row-{parent:02d}" / f"candidate-{candidate:02d}" / control_slug / f"repeat-{repeat}"
    temporary = final.with_name(f".repeat-{repeat}.tmp")
    if final.exists() or temporary.exists():
        raise MechanismControlError(f"control branch not fresh: {branch_id}")
    temporary.mkdir(parents=True)
    adapter = _adapter(root, base_protocol, parent)
    step_rows: list[dict[str, Any]] = []
    provider_rows: list[dict[str, Any]] = []
    actions: list[np.ndarray] = []
    terminal_reason: str | None = None
    provider_requests = 0
    start_wall = time.perf_counter()
    try:
        adapter.reset()
        parent_dir = _parent_dir(root, parent)
        metadata = _json(parent_dir / "parent_metadata.json")
        snapshot = _load_snapshot(parent_dir, metadata)
        adapter.restore_state(snapshot)
        restored = adapter.save_state()
        observation_bytes_hash = hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest()
        runtime = adapter._runtime_termination_state()
        restore_checks = {
            "closure_203": len(restored.closure.payload) == 203,
            "closure_exact": not closure_mismatch_fields(snapshot.closure.payload, restored.closure.payload),
            "closure_hash_exact": restored.state_hash == metadata["snapshot_closure_sha256"],
            "observation_tree_exact": restored.observation_hash == metadata["snapshot_observation_tree_sha256"],
            "observation_bytes_exact": observation_bytes_hash == metadata["observation_bytes_sha256"],
            "timestep_exact": int(runtime["environment_step"]) == int(metadata["environment_timestep"]),
        }
        if not all(restore_checks.values()):
            raise MechanismControlError(f"restore drift: {branch_id}")
        tracker = ObjectEvidenceTracker(objects=base_protocol["objects"], thresholds=base_protocol["stage_thresholds"])
        last_evidence, _, _ = tracker.capture(
            adapter, observation=adapter.current_observation(), environment_timestep=int(runtime["environment_step"]),
            environment_horizon=int(runtime["environment_horizon"]), terminal_reason=None,
            last_gripper_command=None, advance_history=True,
        )

        def execute_one(action: np.ndarray, *, phase: str, phase_step: int, isolation: Mapping[str, Any]) -> Any:
            nonlocal terminal_reason, last_evidence
            if adapter._episode_done or adapter._runtime_termination_state()["internal_done"]:
                raise MechanismControlError("post-terminal action attempt")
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
                step_rows.append({
                    "branch_id": branch_id, "branch_step_index": len(step_rows), "phase": phase,
                    "phase_step": phase_step, "environment_timestep": int(kwargs["runtime"]["environment_step"]),
                    "environment_action": executed.tolist(), "environment_action_hash": action_array_hash(executed.reshape(1, 7)),
                    "evidence": {key: evidence.get(key) for key in (
                        "gripper_to_bowl_contact", "left_finger_to_bowl_contact", "right_finger_to_bowl_contact",
                        "bowl_grasp_state", "bowl_vertical_displacement_from_initial", "drop_slip_event",
                        "maximum_reached_stage", "bowl_stable_on_plate_evidence", "object_attributed_contact_pairs",
                    )},
                    "terminal_reason": kwargs["terminal_reason"], "post_step_closure_hash": adapter.state_closure_hash(),
                    "post_step_observation_hash": hashlib.sha256(stable_observation_bytes(kwargs["observation"])).hexdigest(),
                    "control_isolation": dict(isolation),
                })
            result = execute_instrumented_prefix(
                adapter, ActionChunk(np.asarray(action, dtype=np.float64).reshape(1, 7), 1, 7, "eef_delta", identity.normalization_id),
                execution_prefix=1, step_observer=observer,
            )
            if result.terminated:
                terminal_reason = result.terminal_reason
            return result

        duration = int(pair["maximum_intervention_duration"])
        targets = _variant_targets(graph, descriptor)
        blind_actions = np.asarray(pair["blind_environment_actions"], dtype=np.float64)
        source_target = np.asarray(pair["world_frame_pregrasp"]["target_T_world_eef"], dtype=np.float64)
        original_gripper = np.asarray(pair["full_graph_reference"]["gripper_commands"], dtype=np.float64)
        isolation_totals = {"object_pose_reads": 0, "graph_node_reads": 0, "source_world_target_reads": 0}
        last_action = np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float64)
        for index in range(duration):
            if control == "CONTROL_TIME_MATCHED_HOLD":
                action = np.asarray([0, 0, 0, 0, 0, 0, pair["hold_gripper_command"]], dtype=np.float64)
                isolation = {"object_pose_read": False, "graph_node_read": False, "source_world_target_read": False}
            elif control == "CONTROL_MAGNITUDE_MATCHED_BLIND":
                action = blind_actions[index].copy()
                isolation = {"object_pose_read": False, "graph_node_read": False, "source_world_target_read": False}
            elif control == "CONTROL_WORLD_FRAME_REPLAY":
                current = current_world_eef(adapter)
                action, _ = _controller_action(current, source_target, gripper=float(original_gripper[index]), controller=scientific["closed_loop_controller"])
                isolation = {"object_pose_read": False, "graph_node_read": False, "source_world_target_read": True}
            elif control == "CONTROL_GEOMETRY_ONLY":
                current, bowl = _world_poses(adapter)
                target = bowl @ targets["pregrasp"]
                gripper = 1.0 if bool(last_evidence.get("gripper_to_bowl_contact")) else -1.0
                action, _ = _controller_action(current, target, gripper=gripper, controller=scientific["closed_loop_controller"])
                isolation = {"object_pose_read": True, "graph_node_read": True, "source_world_target_read": False}
            else:
                raise MechanismControlError(f"unknown control {control}")
            for total_key, step_key in (("object_pose_reads", "object_pose_read"), ("graph_node_reads", "graph_node_read"), ("source_world_target_reads", "source_world_target_read")):
                isolation_totals[total_key] += int(isolation[step_key])
            last_action = action.copy()
            result = execute_one(action, phase="matched_intervention", phase_step=index, isolation=isolation)
            if result.terminated:
                break
        if len(step_rows) != duration or terminal_reason is not None:
            raise MechanismControlError("control did not reach exact matched continuation boundary")
        boundary = boundary_state(adapter, last_evidence, last_action, graph)
        continuation_start = int(adapter._runtime_termination_state()["environment_step"])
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
                init_row=parent, repeat_index=repeat, decision_index=continuation_decision,
                environment_step=int(runtime["environment_step"]), schema=schema,
            )
            request_id = f"f4-task5-mechanism:{collector_commit[:12]}:{pair['pair_id']}:{control}:{repeat}:{continuation_decision}"
            raw, post, environment, response = client.infer(
                observation_bytes=observation_bytes, instruction=adapter.task_instruction,
                deterministic_seed=0, request_id=request_id, request_context=context,
            )
            provider_requests += 1
            if response["identity_sha256"] != identity_sha:
                raise MechanismControlError("service identity drift")
            validate_policy_response(raw=raw, postprocessed=post, environment=environment, metadata=response, expected_identity=identity.to_dict(), observation_hash=observation_hash)
            provider_rows.append({
                "request_id": request_id, "environment_timestep": int(runtime["environment_step"]),
                "observation_hash": observation_hash, "identity_sha256": response["identity_sha256"],
                "request_sha256": response["request_sha256"], "request_body_sha256": response["request_body_sha256"],
                "raw_action_hash": response["raw_action_hash"], "postprocessed_action_hash": response["postprocessed_action_hash"],
                "environment_action_hash": response["environment_action_hash"], "privileged_fields_in_request": [],
            })
            prefix = np.asarray(environment[:min(10, 400 - int(runtime["environment_step"]))], dtype=np.float64)
            for offset, action in enumerate(prefix):
                result = execute_one(
                    action, phase="pi05_continuation", phase_step=offset,
                    isolation={"object_pose_read": False, "graph_node_read": False, "source_world_target_read": False},
                )
                if result.terminated:
                    break
            continuation_decision += 1
            if len(prefix) == 0:
                break
        success = bool(adapter.get_terminal_success())
        terminal_reason = "SUCCESS" if success else terminal_reason or "TIME_LIMIT"
        final_runtime = adapter._runtime_termination_state()
        tracker_summary = tracker.state_summary()
        action_values = np.stack(actions) if actions else np.empty((0, 7), dtype=np.float64)
        treatment_payload = {
            "pair_control_fingerprint": pair["pair_control_fingerprint"], "control": control,
            "duration": duration, "blind_seed": pair["blind_seed"] if control == "CONTROL_MAGNITUDE_MATCHED_BLIND" else None,
            "world_target_fingerprint": pair["world_frame_pregrasp"]["target_fingerprint"] if control == "CONTROL_WORLD_FRAME_REPLAY" else None,
            "geometry_rule": pair["geometry_only_gripper_rule"] if control == "CONTROL_GEOMETRY_ONLY" else None,
        }
        summary = {
            "schema_version": "c3g_f4_task5_mechanism_control_branch_v1", "status": "COMPLETE",
            "branch_id": branch_id, "pair_id": pair["pair_id"], "parent_id": parent, "candidate_id": candidate,
            "source_template": pair["source_template"], "skill_mode": pair["skill_mode"],
            "control": control, "repeat": repeat, "treatment": treatment_payload,
            "treatment_fingerprint": sha256_json(treatment_payload),
            "initial_closure_hash": restored.state_hash, "initial_observation_tree_hash": restored.observation_hash,
            "initial_observation_bytes_hash": observation_bytes_hash, "restore_checks": restore_checks,
            "intervention_duration": duration, "continuation_start_timestep": continuation_start,
            "continuation_duration": int(final_runtime["environment_step"]) - continuation_start,
            "boundary_closure_hash": boundary["closure_hash"], "boundary_observation_hash": boundary["observation_hash"],
            "contact_at_continuation": bool(boundary["left_finger_contact"] or boundary["right_finger_contact"]),
            "stable_grasp_at_continuation": bool(boundary["stable_grasp_evidence"]),
            "lift_progress_at_continuation": bool(boundary["lift_progress_reached"]),
            "terminal_success": success, "termination_reason": terminal_reason,
            "environment_step_count": len(step_rows), "provider_request_count": provider_requests,
            "action_sequence_hash": action_array_hash(action_values),
            "final_environment_timestep": int(final_runtime["environment_step"]),
            "final_closure_hash": adapter.state_closure_hash(),
            "final_observation_hash": hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest(),
            "maximum_reached_stage": tracker_summary["maximum_reached_stage"],
            "failure_type": None if success else classify_primary_failure(tracker_summary),
            "control_isolation_totals": isolation_totals,
            "post_terminal_env_step_count": int(adapter._post_terminal_step_attempts),
            "post_terminal_provider_request_count": 0, "service_identity_drift": False,
            "infrastructure_failure": False, "critic_trained": False, "selector_trained": False,
            "generator_parameters_tuned": False, "new_task_executed": False,
            "wall_time_seconds": time.perf_counter() - start_wall,
        }
        atomic_json(temporary / "branch_summary.json", summary)
        atomic_json(temporary / "boundary_state.json", boundary)
        atomic_jsonl(temporary / "step_rows.jsonl", step_rows)
        atomic_jsonl(temporary / "provider_rows.jsonl", provider_rows)
        branch_manifest(temporary, branch_id)
        final.parent.mkdir(parents=True, exist_ok=True)
        temporary.replace(final)
        return summary
    finally:
        adapter.close()


def aggregate(root: Path, branches: list[dict[str, Any]], matched: Mapping[str, Any]) -> dict[str, Any]:
    if len(branches) != 60:
        raise MechanismControlError("aggregate requires 60 branches")
    pair_rows = []
    for pair in matched["pairs"]:
        for control in CONTROLS:
            repeats = sorted([row for row in branches if row["pair_id"] == pair["pair_id"] and row["control"] == control], key=lambda row: row["repeat"])
            exact = {field: len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1 for field in STABLE_FIELDS}
            stable = len(repeats) == 3 and [row["repeat"] for row in repeats] == [0, 1, 2] and all(exact.values())
            stable_success = stable and all(row["terminal_success"] for row in repeats)
            pair_rows.append({
                "pair_id": pair["pair_id"], "parent_id": pair["parent_id"], "candidate_id": pair["candidate_id"],
                "control": control, "repeat_count": len(repeats), "exact_fields": exact,
                "stable": stable, "stable_success": stable_success,
                "truth": "STABLE_SUCCESS" if stable_success else "STABLE_FAILURE" if stable else "NONDETERMINISTIC",
            })
    m0_boundaries = [json.loads(line) for line in (root / "outputs" / OUT_NAME / "timeout_boundary_state_rows.jsonl").read_text().splitlines()]
    methods: dict[str, dict[str, Any]] = {}
    full_pairs = matched["pairs"]
    methods["FULL_GRAPH"] = {
        "stable_successful_candidate_pairs": 5, "stable_rescue_parents": 2,
        "branch_success_count": 15, "branch_count": 15, "branch_success_rate": 1.0,
        "parent_level_opportunity": 0.5,
        "mean_intervention_duration": float(np.mean([row["maximum_intervention_duration"] for row in m0_boundaries])),
        "mean_pi05_continuation_duration": float(np.mean([row["terminal_success_timestep"] - row["pi05_continuation_start_timestep"] for row in m0_boundaries])),
        "contact_at_continuation_rate": 0.0, "stable_grasp_at_continuation_rate": 0.0,
        "lift_progress_at_continuation_rate": 0.0,
    }
    for control in CONTROLS:
        control_branches = [row for row in branches if row["control"] == control]
        control_pairs = [row for row in pair_rows if row["control"] == control]
        successful_parents = {row["parent_id"] for row in control_pairs if row["stable_success"]}
        methods[control] = {
            "stable_successful_candidate_pairs": sum(row["stable_success"] for row in control_pairs),
            "stable_rescue_parents": len(successful_parents),
            "branch_success_count": sum(row["terminal_success"] for row in control_branches),
            "branch_count": len(control_branches),
            "branch_success_rate": sum(row["terminal_success"] for row in control_branches) / len(control_branches),
            "parent_level_opportunity": len(successful_parents) / 4,
            "mean_intervention_duration": float(np.mean([row["intervention_duration"] for row in control_branches])),
            "mean_pi05_continuation_duration": float(np.mean([row["continuation_duration"] for row in control_branches])),
            "contact_at_continuation_rate": sum(row["contact_at_continuation"] for row in control_branches) / len(control_branches),
            "stable_grasp_at_continuation_rate": sum(row["stable_grasp_at_continuation"] for row in control_branches) / len(control_branches),
            "lift_progress_at_continuation_rate": sum(row["lift_progress_at_continuation"] for row in control_branches) / len(control_branches),
        }
    unique = []
    for pair in full_pairs:
        controls = {row["control"]: row["stable_success"] for row in pair_rows if row["pair_id"] == pair["pair_id"]}
        if not any(controls.values()):
            unique.append({"pair_id": pair["pair_id"], "parent_id": pair["parent_id"], "candidate_id": pair["candidate_id"], "all_controls_stable_fail": True})
    world_success = methods["CONTROL_WORLD_FRAME_REPLAY"]["stable_successful_candidate_pairs"]
    geometry_success = methods["CONTROL_GEOMETRY_ONLY"]["stable_successful_candidate_pairs"]
    hold_parents = methods["CONTROL_TIME_MATCHED_HOLD"]["stable_rescue_parents"]
    blind_pairs = methods["CONTROL_MAGNITUDE_MATCHED_BLIND"]["stable_successful_candidate_pairs"]
    blind_parents = methods["CONTROL_MAGNITUDE_MATCHED_BLIND"]["stable_rescue_parents"]
    world_parents = methods["CONTROL_WORLD_FRAME_REPLAY"]["stable_rescue_parents"]
    blind_significant = blind_pairs == 0
    world_significant = world_success == 0
    geometry_significant = geometry_success == 0
    if hold_parents == 2:
        route = "TASK5_RESCUE_EXPLAINED_BY_DELAY_CONTROL"
    elif blind_pairs == 5 and blind_parents == 2:
        route = "TASK5_RESCUE_NOT_UNIQUE_TO_GRAPH_CONDITIONING"
    elif hold_parents == 0 and blind_significant and len(unique) >= 1:
        route = "TASK5_GRAPH_CONDITIONED_BASIN_STEERING_CONFIRMED"
    elif world_success == 5 and world_parents == 2:
        route = "TASK5_STATE_STEERING_SUPPORTED_OBJECT_CENTRIC_RETARGETING_NOT_SUPPORTED"
    else:
        route = "TASK5_MECHANISM_ATTRIBUTION_INCONCLUSIVE"
    integrity = (
        all(row["stable"] for row in pair_rows)
        and not any(row["infrastructure_failure"] or row["service_identity_drift"] for row in branches)
        and sum(row["post_terminal_env_step_count"] + row["post_terminal_provider_request_count"] for row in branches) == 0
    )
    if not integrity:
        route = BLOCKED
    return {
        "pair_rows": pair_rows, "methods": methods, "unique": unique,
        "object_contribution": {
            "full_graph_stable_success_pairs": 5, "world_frame_stable_success_pairs": world_success,
            "stable_pair_count_difference": 5 - world_success,
            "full_graph_stable_rescue_parents": 2, "world_frame_stable_rescue_parents": world_parents,
            "paired_exact_significant_at_0_05": world_significant,
            "object_centric_retargeting_supported": world_significant,
        },
        "event_contribution": {
            "full_graph_stable_success_pairs": 5, "geometry_only_stable_success_pairs": geometry_success,
            "stable_pair_count_difference": 5 - geometry_success,
            "paired_exact_significant_at_0_05": geometry_significant,
            "event_factorization_supported": geometry_significant,
        },
        "blind_significant": blind_significant, "route": route, "integrity": integrity,
    }


def root_manifest(output: Path, status: str) -> None:
    files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name != "F4_TASK5_MECHANISM_MANIFEST.json"}
    manifest = {"schema_version": "c3g_f4_task5_mechanism_manifest_v1", "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(output / "F4_TASK5_MECHANISM_MANIFEST.json", manifest)


def run(root: Path) -> dict[str, Any]:
    preflight = verify_t0(root)
    if preflight["status"] != "PASS":
        raise MechanismControlError(f"T0 failed: {preflight['checks']}")
    output = root / "outputs" / OUT_NAME
    work = root / "work" / WORK_NAME
    work.mkdir(parents=True)
    atomic_json(work / "T0_PREFLIGHT.json", {key: value for key, value in preflight.items() if key not in {"execution", "matched", "base_protocol", "identity"}})
    matched, base_protocol = preflight["matched"], preflight["base_protocol"]
    scientific = _json(root / matched["scientific_protocol_path"])
    task5_scientific = _json(root / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")
    schema = _json(root / "F2_R2_OBSERVABILITY_SCHEMA.json")
    service_config = _json(root / base_protocol["authority"]["service_config"])
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_config))
    identity = client.identity(); identity_sha = sha256_json(identity.to_dict())
    collector_commit = git_head(root)
    descriptors = {int(item["index"]): item for item in task5_scientific["candidate_matrix"]}
    graphs = {
        "source_template_row0": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    original_manifest_before = sha256_file(root / "outputs/f4_task5_generator_go_no_go/F4_TASK5_MANIFEST.json")
    log = [f"started_at_utc={datetime.now(timezone.utc).isoformat()}", f"collector_git_commit={collector_commit}", "planned_branches=60", "automatic_retry=false"]
    branches = []
    start = time.perf_counter()
    try:
        for pair in matched["pairs"]:
            item = descriptors[int(pair["candidate_id"])]
            descriptor = {"candidate_index": int(item["index"]), "family": item["family"], "source_template": item["source_template"], "mode": item["mode"], "variant": item["variant"]}
            for control in CONTROLS:
                for repeat in range(3):
                    summary = run_branch(
                        root=root, output=output, pair=pair, control=control, repeat=repeat,
                        base_protocol=base_protocol, schema=schema, client=client, identity=identity,
                        identity_sha=identity_sha, collector_commit=collector_commit,
                        graph=graphs[pair["source_template"]], descriptor=descriptor,
                        scientific=task5_scientific,
                    )
                    branches.append(summary)
                    line = f"branch_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} reason={summary['termination_reason']}"
                    print(line, flush=True); log.append(line)
        health_after = dict(client.health()); identity_after = sha256_json(client.identity().to_dict())
        if health_after.get("status") != "healthy" or identity_after != identity_sha:
            raise MechanismControlError("service drift after controls")
        if sha256_file(root / "outputs/f4_task5_generator_go_no_go/F4_TASK5_MANIFEST.json") != original_manifest_before:
            raise MechanismControlError("original task5 manifest changed")
        result = aggregate(root, branches, matched)
        atomic_jsonl(output / "matched_control_branch_rows.jsonl", branches)
        atomic_json(output / "matched_control_pair_summary.json", {"pair_controls": result["pair_rows"], "method_metrics": result["methods"]})
        atomic_json(output / "unique_graph_rescue.json", {"count": len(result["unique"]), "pairs": result["unique"]})
        atomic_json(output / "object_centric_contribution.json", result["object_contribution"])
        atomic_json(output / "event_factorization_contribution.json", result["event_contribution"])
        report = {
            "schema_version": "c3g_f4_task5_mechanism_report_v1", "status": result["route"],
            "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "run", "verification_status": "PENDING_INDEPENDENT_VALIDATION"},
            "m0_status": "TASK5_MECHANISM_M0_PASS", "m0_classification": "PARTIAL_GRAPH_STATE_STEERING",
            "planned_control_branches": 60, "completed_control_branches": len(branches),
            "method_metrics": result["methods"], "unique_graph_rescue_count": len(result["unique"]),
            "object_centric_contribution": result["object_contribution"], "event_factorization_contribution": result["event_contribution"],
            "route": result["route"], "integrity": result["integrity"],
            "original_task5_manifest_before_sha256": original_manifest_before,
            "original_task5_manifest_after_sha256": sha256_file(root / "outputs/f4_task5_generator_go_no_go/F4_TASK5_MANIFEST.json"),
            "service_identity_sha256": identity_sha, "service_health_before": preflight["health"], "service_health_after": health_after,
            "automatic_retry": False, "formal_full_graph_reruns": 0, "critic_training_runs": 0,
            "selector_training_runs": 0, "generator_parameter_tuning": 0, "new_task_count": 0,
            "new_candidate_family_creation": 0, "independent_validation": "PENDING_SEPARATE_VALIDATOR",
            "total_wall_time_seconds": time.perf_counter() - start,
        }
        atomic_json(output / "F4_TASK5_MECHANISM_REPORT.json", report)
        atomic_bytes(output / "F4_TASK5_MECHANISM_REPORT.md", (
            f"# F4 Task5 Mechanism Attribution\n\nStatus: `{result['route']}`\n\n"
            f"M0 classified 5/5 pairs as partial graph state steering. Matched controls completed 60/60. "
            f"UniqueGraphRescue={len(result['unique'])}. Independent validation pending.\n"
        ).encode())
        log.extend([f"completed_at_utc={datetime.now(timezone.utc).isoformat()}", "completed_branches=60", f"route={result['route']}"])
        atomic_bytes(output / "F4_TASK5_MECHANISM_EXECUTION.log", ("\n".join(log) + "\n").encode())
        root_manifest(output, result["route"])
        shutil.rmtree(work)
        return report
    except Exception as exc:
        log.extend([f"blocked_at_utc={datetime.now(timezone.utc).isoformat()}", f"completed_branches={len(branches)}", f"error={type(exc).__name__}: {exc}"])
        atomic_bytes(output / "F4_TASK5_MECHANISM_EXECUTION.log", ("\n".join(log) + "\n").encode())
        atomic_json(work / "FAILURE.json", {"status": BLOCKED, "completed_branches": len(branches), "error": str(exc), "automatic_retry": False})
        root_manifest(output, BLOCKED)
        raise


if __name__ == "__main__":
    print(json.dumps(run(Path(__file__).resolve().parents[2]), sort_keys=True))
