"""Execute the frozen 300-branch F5 task5 Generator family evaluation."""

from __future__ import annotations

import hashlib
import json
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
from c3g.experiments.f4_task5_generator import DECISIONS, PARENTS, _controller_action, _parent_dir, _world_poses
from c3g.experiments.f4_task5_mechanism_controls import current_world_eef
from c3g.experiments.f5_task5_family_protocol import (
    FAMILIES,
    HISTORY_FILES,
    NEW_K8_FAMILIES,
    OUT_NAME,
    UNIFIED_GRIPPER_RULE,
    atomic_bytes,
    atomic_json,
    atomic_jsonl,
    jsonl,
)
from c3g.experiments.position_base_screen import validate_policy_response
from c3g.experiments.position_restore_gate import closure_mismatch_fields
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


WORK_NAME = OUT_NAME
BLOCKED = "F5_TASK5_FAMILY_PIPELINE_BLOCKED"
INCONCLUSIVE = "TASK5_FAMILY_CAUSAL_ATTRIBUTION_INCONCLUSIVE"
FAMILY_SLUGS = {
    "OBJECT_CENTRIC_GEOMETRY_ONLY_K8": "oc_geometry_only",
    "WORLD_FRAME_GEOMETRY_ONLY_K8": "world_frame",
    "MAGNITUDE_MATCHED_BLIND_K8": "blind",
    "TIME_MATCHED_HOLD": "hold",
}
ROW_FILES = {
    "OBJECT_CENTRIC_GEOMETRY_ONLY_K8": "oc_geometry_only_branch_rows.jsonl",
    "WORLD_FRAME_GEOMETRY_ONLY_K8": "world_frame_branch_rows.jsonl",
    "MAGNITUDE_MATCHED_BLIND_K8": "blind_branch_rows.jsonl",
    "TIME_MATCHED_HOLD": "hold_branch_rows.jsonl",
}
STABLE_FIELDS = (
    "initial_closure_hash", "initial_observation_tree_hash", "initial_observation_bytes_hash",
    "treatment_fingerprint", "terminal_success", "termination_reason", "environment_step_count",
    "provider_request_count", "action_sequence_hash", "final_closure_hash", "final_observation_hash",
    "maximum_reached_stage", "failure_type", "intervention_duration", "continuation_duration",
    "action_path_object_pose_reads", "action_path_graph_target_reads", "action_path_source_world_target_reads",
)


class F5FamilyError(RuntimeError):
    pass


def git_clean(root: Path) -> bool:
    return not subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip()


def git_head(root: Path) -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()


def verify_t0(root: Path) -> dict[str, Any]:
    execution = _json(root / "F5_TASK5_FAMILY_EXECUTION_PROTOCOL.json")
    output = root / "outputs" / OUT_NAME
    protocol = _json(output / "family_protocol.json")
    expected = {"family_protocol.json", "candidate_family_mapping.jsonl", "full_graph_reuse_inventory.json"}
    existing = {path.name for path in output.iterdir() if path.is_file()}
    checks = {
        "worktree_clean": git_clean(root),
        "work_fresh": not (root / "work" / WORK_NAME).exists(),
        "formal_output_fresh": existing == expected and not (output / "branches").exists(),
        "protocol_exact": sha256_file(output / "family_protocol.json") == execution["family_protocol_sha256"],
        "mapping_exact": sha256_file(output / "candidate_family_mapping.jsonl") == protocol["candidate_mapping_sha256"],
        "reuse_inventory_exact": sha256_file(output / "full_graph_reuse_inventory.json") == protocol["full_graph_reuse_inventory_sha256"],
        "locked_inputs_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_input_sha256"].items()),
        "locked_sources_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_source_sha256"].items()),
        "frozen_history_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in protocol["frozen_history_sha256"].items()),
        "workload_exact": protocol["workload"]["total_new_branches"] == 300 and protocol["workload"]["full_graph_reruns"] == 0,
        "coordinates_exact": len(jsonl(output / "candidate_family_mapping.jsonl")) == 32,
        "families_exact": tuple(protocol["families"]) == FAMILIES,
        "unified_gripper_rule_exact": protocol["unified_gripper_rule"] == UNIFIED_GRIPPER_RULE,
        "outcome_blind_mapping": protocol["mapping_outcome_guided"] is False,
        "automatic_retry_false": protocol["automatic_retry"] is False and execution["automatic_retry"] is False,
        "forbidden_counts_zero": protocol["new_tasks"] == protocol["critic_training_runs"] == protocol["selector_training_runs"] == protocol["generator_parameter_tuning"] == protocol["new_source_trajectories"] == protocol["new_candidate_family_after_result_inspection"] == 0,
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
        "checks": checks, "execution": execution, "protocol": protocol,
        "base_protocol": base_protocol, "service_health": health,
        "service_identity": identity.to_dict(), "service_identity_sha256": identity_sha,
    }


def branch_manifest(directory: Path, branch_id: str) -> None:
    files = {path.name: sha256_file(path) for path in sorted(directory.iterdir()) if path.is_file() and path.name != "branch_manifest.json"}
    manifest = {"schema_version": "c3g_f5_task5_family_branch_manifest_v1", "status": "COMPLETE", "branch_id": branch_id, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(directory / "branch_manifest.json", manifest)


def target_error(current: np.ndarray, target: np.ndarray) -> tuple[float, float]:
    _, telemetry = _controller_action(
        current, target, gripper=-1.0,
        controller={
            "maximum_translation_step_m": 1.0, "maximum_rotation_step_rad": 3.2,
            "translation_environment_scale_m": 1.0, "rotation_environment_scale_rad": 1.0,
        },
    )
    return telemetry["translation_error_m"], telemetry["rotation_error_rad"]


def run_branch(
    *, root: Path, output: Path, family: str, parent: int, candidate: int | None, repeat: int,
    mapping: Mapping[str, Any] | None, duration: int, base_protocol: Mapping[str, Any],
    schema: Mapping[str, Any], client: Any, identity: Any, identity_sha: str,
    collector_commit: str, scientific: Mapping[str, Any], graphs: Mapping[str, Any],
) -> dict[str, Any]:
    slug = FAMILY_SLUGS[family]
    candidate_label = f"candidate-{candidate:02d}" if candidate is not None else "canonical-hold"
    branch_id = f"{slug}-row-{parent:02d}-{candidate_label}-repeat-{repeat}"
    final = output / "branches" / slug / f"row-{parent:02d}" / candidate_label / f"repeat-{repeat}"
    temporary = final.with_name(f".repeat-{repeat}.tmp")
    if final.exists() or temporary.exists():
        raise F5FamilyError(f"branch not fresh: {branch_id}")
    temporary.mkdir(parents=True)
    adapter = _adapter(root, base_protocol, parent)
    actions: list[np.ndarray] = []
    step_rows: list[dict[str, Any]] = []
    provider_rows: list[dict[str, Any]] = []
    provider_requests = 0
    terminal_reason: str | None = None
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
            raise F5FamilyError(f"restore drift: {branch_id}")
        tracker = ObjectEvidenceTracker(objects=base_protocol["objects"], thresholds=base_protocol["stage_thresholds"])
        last_evidence, _, _ = tracker.capture(
            adapter, observation=adapter.current_observation(), environment_timestep=int(runtime["environment_step"]),
            environment_horizon=int(runtime["environment_horizon"]), terminal_reason=None,
            last_gripper_command=None, advance_history=True,
        )

        def execute_one(action: np.ndarray, *, phase: str, phase_step: int, isolation: Mapping[str, bool]) -> Any:
            nonlocal terminal_reason, last_evidence
            if adapter._episode_done or adapter._runtime_termination_state()["internal_done"]:
                raise F5FamilyError("post-terminal action attempt")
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
                    "terminal_reason": kwargs["terminal_reason"], "post_step_closure_hash": adapter.state_closure_hash(),
                    "post_step_observation_hash": hashlib.sha256(stable_observation_bytes(kwargs["observation"])).hexdigest(),
                    "evidence": {key: evidence.get(key) for key in (
                        "gripper_to_bowl_contact", "left_finger_to_bowl_contact", "right_finger_to_bowl_contact",
                        "bowl_grasp_state", "bowl_vertical_displacement_from_initial", "drop_slip_event",
                        "maximum_reached_stage", "bowl_stable_on_plate_evidence",
                    )},
                    "action_path_isolation": dict(isolation),
                })
            result = execute_instrumented_prefix(
                adapter, ActionChunk(np.asarray(action, dtype=np.float64).reshape(1, 7), 1, 7, "eef_delta", identity.normalization_id),
                execution_prefix=1, step_observer=observer,
            )
            if result.terminated:
                terminal_reason = result.terminal_reason
            return result

        object_reads = graph_reads = world_reads = 0
        node_index = 0
        stable_count = 0
        contact_seen = bool(last_evidence.get("gripper_to_bowl_contact"))
        targets: list[Mapping[str, Any]] = []
        graph: Mapping[str, Any] | None = None
        if mapping is not None and candidate != 0 and family in NEW_K8_FAMILIES[:2]:
            descriptor_key = "oc_geometry_only_descriptor" if family == NEW_K8_FAMILIES[0] else "world_frame_descriptor"
            targets = list(mapping[descriptor_key]["geometric_targets"])
            graph = graphs[str(mapping["full_graph_descriptor"]["source_template"])]
        blind_actions = np.asarray(mapping["blind_descriptor"]["environment_actions"], dtype=np.float64) if mapping is not None and family == NEW_K8_FAMILIES[2] else np.empty((0, 7))
        treatment = {
            "family": family, "parent": parent, "candidate": candidate,
            "duration": duration, "mapping_fingerprint": mapping.get("mapping_fingerprint") if mapping else None,
            "hold_duration_authority": scientific["hold_duration_authority"] if family == "TIME_MATCHED_HOLD" else None,
        }
        treatment_fingerprint = sha256_json(treatment)
        controller = _json(root / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"]
        for index in range(duration):
            if family == "TIME_MATCHED_HOLD":
                action = np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float64)
                isolation = {"object_pose_read": False, "graph_target_read": False, "source_world_target_read": False}
            elif family == NEW_K8_FAMILIES[2]:
                action = blind_actions[index].copy()
                isolation = {"object_pose_read": False, "graph_target_read": False, "source_world_target_read": False}
            elif family in NEW_K8_FAMILIES[:2]:
                if candidate == 0:
                    raise F5FamilyError("Base coordinate cannot have nonzero intervention duration")
                assert graph is not None
                contact_seen = contact_seen or bool(last_evidence.get("gripper_to_bowl_contact"))
                gripper = 1.0 if contact_seen else -1.0
                current = current_world_eef(adapter)
                node = targets[min(node_index, len(targets) - 1)]
                if family == NEW_K8_FAMILIES[0]:
                    _, bowl = _world_poses(adapter)
                    target = bowl @ np.asarray(node["target_T_bowl_eef"], dtype=np.float64)
                    object_reads += 1; graph_reads += 1
                    isolation = {"object_pose_read": True, "graph_target_read": True, "source_world_target_read": False}
                else:
                    target = np.asarray(node["target_T_world_eef"], dtype=np.float64)
                    world_reads += 1
                    isolation = {"object_pose_read": False, "graph_target_read": False, "source_world_target_read": True}
                translation_error, rotation_error = target_error(current, target)
                kind = str(node["node"])
                thresholds = graph["shared_thresholds"]
                reached = False
                if kind in {"pregrasp", "alignment"}:
                    reached = translation_error <= float(thresholds["alignment_translation_threshold_m"]) and rotation_error <= float(thresholds["alignment_rotation_threshold_rad"])
                elif kind == "contact":
                    reached = contact_seen
                elif kind == "stable_grasp":
                    stable = bool(last_evidence.get("bowl_grasp_state")) and not bool(last_evidence.get("drop_slip_event"))
                    stable_count = stable_count + 1 if stable else 0
                    reached = stable_count >= 5
                elif kind == "initial_lift":
                    reached = float(last_evidence.get("bowl_vertical_displacement_from_initial") or 0.0) >= float(thresholds["minimum_lift_progress_m"])
                if reached and node_index < len(targets) - 1:
                    node_index += 1
                    node = targets[node_index]
                    if family == NEW_K8_FAMILIES[0]:
                        target = bowl @ np.asarray(node["target_T_bowl_eef"], dtype=np.float64)
                    else:
                        target = np.asarray(node["target_T_world_eef"], dtype=np.float64)
                action, telemetry = _controller_action(current, target, gripper=gripper, controller=controller)
                isolation = {**isolation, "node": str(node["node"]), **telemetry}
            else:
                raise F5FamilyError(f"unknown family: {family}")
            result = execute_one(action, phase="family_intervention", phase_step=index, isolation=isolation)
            if result.terminated:
                break
        if len(step_rows) != duration or terminal_reason is not None:
            raise F5FamilyError(f"intervention did not reach exact continuation boundary: {branch_id}")
        continuation_start = int(adapter._runtime_termination_state()["environment_step"])
        continuation_decision = 0
        while not adapter._episode_done and not adapter._runtime_termination_state()["internal_done"] and int(adapter._runtime_termination_state()["environment_step"]) < 400:
            runtime = adapter._runtime_termination_state()
            observation_bytes = stable_observation_bytes(adapter.current_observation())
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            context = build_provider_request_context(
                suite=base_protocol["authority"]["selected_suite"], task_id=int(base_protocol["authority"]["selected_task"]),
                init_row=parent, repeat_index=repeat, decision_index=continuation_decision,
                environment_step=int(runtime["environment_step"]), schema=schema,
            )
            request_id = f"f5-task5:{collector_commit[:12]}:{slug}:row-{parent}:candidate-{candidate}:repeat-{repeat}:decision-{continuation_decision}"
            raw, post, environment, response = client.infer(
                observation_bytes=observation_bytes, instruction=adapter.task_instruction,
                deterministic_seed=0, request_id=request_id, request_context=context,
            )
            provider_requests += 1
            if response["identity_sha256"] != identity_sha:
                raise F5FamilyError("service identity drift")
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
                result = execute_one(
                    action, phase="pi05_continuation", phase_step=offset,
                    isolation={"object_pose_read": False, "graph_target_read": False, "source_world_target_read": False},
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
        summary = {
            "schema_version": "c3g_f5_task5_family_branch_summary_v1", "status": "COMPLETE",
            "branch_id": branch_id, "family_id": family, "parent_id": parent,
            "parent_decision": DECISIONS[parent], "candidate_id": candidate, "repeat": repeat,
            "treatment_fingerprint": treatment_fingerprint, "mapping_fingerprint": mapping.get("mapping_fingerprint") if mapping else None,
            "initial_closure_hash": restored.state_hash, "initial_observation_tree_hash": restored.observation_hash,
            "initial_observation_bytes_hash": observation_bytes_hash, "restore_checks": restore_checks,
            "intervention_duration": duration, "continuation_start_timestep": continuation_start,
            "continuation_duration": int(final_runtime["environment_step"]) - continuation_start,
            "terminal_success": success, "termination_reason": terminal_reason,
            "environment_step_count": len(step_rows), "provider_request_count": provider_requests,
            "action_sequence_hash": action_array_hash(action_values),
            "final_environment_timestep": int(final_runtime["environment_step"]),
            "final_closure_hash": adapter.state_closure_hash(),
            "final_observation_hash": hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest(),
            "maximum_reached_stage": tracker_summary["maximum_reached_stage"],
            "failure_type": None if success else classify_primary_failure(tracker_summary),
            "action_path_object_pose_reads": object_reads,
            "action_path_graph_target_reads": graph_reads,
            "action_path_source_world_target_reads": world_reads,
            "post_terminal_env_step_count": int(adapter._post_terminal_step_attempts),
            "post_terminal_provider_request_count": 0, "service_identity_drift": False,
            "infrastructure_failure": False, "automatic_retry": False,
            "critic_training_runs": 0, "selector_training_runs": 0, "generator_parameter_tuning": 0,
            "new_task_count": 0, "new_source_trajectory_count": 0,
            "wall_time_seconds": time.perf_counter() - start_wall,
        }
        atomic_json(temporary / "branch_summary.json", summary)
        atomic_jsonl(temporary / "step_rows.jsonl", step_rows)
        atomic_jsonl(temporary / "provider_rows.jsonl", provider_rows)
        branch_manifest(temporary, branch_id)
        final.parent.mkdir(parents=True, exist_ok=True)
        temporary.replace(final)
        return summary
    finally:
        adapter.close()


def pair_rows_for_family(family: str, branches: list[dict[str, Any]], mapping: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    coordinates = [(row["parent_id"], row["candidate_id"]) for row in mapping] if family != "TIME_MATCHED_HOLD" else [(parent, None) for parent in PARENTS]
    for parent, candidate in coordinates:
        repeats = sorted([row for row in branches if row["family_id"] == family and row["parent_id"] == parent and row["candidate_id"] == candidate], key=lambda row: row["repeat"])
        exact = {field: len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1 for field in STABLE_FIELDS}
        stable = len(repeats) == 3 and [row["repeat"] for row in repeats] == [0, 1, 2] and all(exact.values())
        success = stable and all(row["terminal_success"] for row in repeats)
        rows.append({
            "family_id": family, "parent_id": parent, "candidate_id": candidate,
            "repeat_count": len(repeats), "exact_fields": exact, "stable": stable,
            "stable_success": success,
            "truth": "STABLE_SUCCESS" if success else "STABLE_FAILURE" if stable else "NONDETERMINISTIC",
        })
    return rows


def full_graph_pair_rows(root: Path) -> list[dict[str, Any]]:
    return [{
        "family_id": "FULL_GRAPH_K8", "parent_id": int(row["parent_row"]),
        "candidate_id": int(row["candidate_index"]), "repeat_count": int(row["repeat_count"]),
        "exact_fields": row["exact_fields"], "stable": bool(row["stable"]),
        "stable_success": bool(row["stable_success"]), "truth": row["truth"],
    } for row in jsonl(root / "outputs/f4_task5_generator_go_no_go/F4_TASK5_PAIR_STABILITY_ROWS.jsonl")]


def family_metrics(family: str, pair_rows: list[dict[str, Any]], branches: list[dict[str, Any]], *, k: int) -> dict[str, Any]:
    success_pairs = [row for row in pair_rows if row["stable_success"]]
    base = {row["parent_id"]: row["stable_success"] for row in pair_rows if row["candidate_id"] == 0}
    oracle_parents = {row["parent_id"] for row in success_pairs}
    rescue_parents = {
        parent for parent in PARENTS
        if not base.get(parent, False) and any(row["parent_id"] == parent and row["stable_success"] and row["candidate_id"] not in {0, None} for row in pair_rows)
    }
    if family == "TIME_MATCHED_HOLD":
        rescue_parents = {row["parent_id"] for row in success_pairs}
        oracle_parents = set(rescue_parents)
        base = {parent: False for parent in PARENTS}
    return {
        "completed_branches": len(branches), "stable_candidate_pairs": sum(row["stable"] for row in pair_rows),
        "stable_successful_pairs": len(success_pairs), "stable_rescue_parents": len(rescue_parents),
        "rescue_parent_ids": sorted(rescue_parents), "opportunity_at_8": len(rescue_parents) / 4,
        "oracle_at_8": len(oracle_parents) / 4, "oracle_at_8_count": len(oracle_parents),
        "base_success": sum(base.values()) / 4, "base_success_count": sum(base.values()),
        "oracle_minus_base": len(oracle_parents) / 4 - sum(base.values()) / 4,
        "mean_effective_k": float(k),
        "branch_success_rate": sum(row["terminal_success"] for row in branches) / len(branches),
        "mean_intervention_duration": float(np.mean([row["intervention_duration"] for row in branches])),
        "mean_continuation_duration": float(np.mean([row["continuation_duration"] for row in branches])),
    }


def full_graph_metrics(root: Path, mapping: list[dict[str, Any]], pairs: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    original = jsonl(root / "outputs/f4_task5_generator_go_no_go/F4_TASK5_BRANCH_ROWS.jsonl")
    duration = {(row["parent_id"], row["candidate_id"]): row["duration"] for row in mapping}
    branches = []
    for row in original:
        intervention = duration[(int(row["parent_row"]), int(row["candidate_index"]))]
        branches.append({
            **row, "family_id": "FULL_GRAPH_K8", "parent_id": int(row["parent_row"]),
            "candidate_id": int(row["candidate_index"]), "repeat": int(row["repeat_index"]),
            "intervention_duration": intervention,
            "continuation_duration": int(row["final_environment_timestep"]) - int(row["initial_environment_timestep"]) - intervention,
        })
    return family_metrics("FULL_GRAPH_K8", pairs, branches, k=8), branches


def comparison(first: str, second: str, pairs: list[dict[str, Any]]) -> dict[str, Any]:
    a = {(row["parent_id"], row["candidate_id"]): row["stable_success"] for row in pairs if row["family_id"] == first}
    b = {(row["parent_id"], row["candidate_id"]): row["stable_success"] for row in pairs if row["family_id"] == second}
    keys = sorted(set(a) & set(b))
    set_a, set_b = {key for key in keys if a[key]}, {key for key in keys if b[key]}
    parent_a = {parent for parent in PARENTS if any(key[0] == parent and key[1] != 0 for key in set_a)}
    parent_b = {parent for parent in PARENTS if any(key[0] == parent and key[1] != 0 for key in set_b)}
    return {
        "first_family": first, "second_family": second,
        "pair_level": {
            "first_wins": sum(a[key] and not b[key] for key in keys),
            "first_losses": sum(not a[key] and b[key] for key in keys),
            "ties": sum(a[key] == b[key] for key in keys),
        },
        "parent_level": {
            "first_wins": len(parent_a - parent_b), "first_losses": len(parent_b - parent_a),
            "ties": 4 - len(parent_a - parent_b) - len(parent_b - parent_a),
        },
        "success_pair_overlap": [list(key) for key in sorted(set_a & set_b)],
        "jaccard_overlap": len(set_a & set_b) / len(set_a | set_b) if set_a | set_b else 1.0,
        "first_unique_stable_successful_pairs": [list(key) for key in sorted(set_a - set_b)],
        "second_unique_stable_successful_pairs": [list(key) for key in sorted(set_b - set_a)],
        "first_unique_rescue_parents": sorted(parent_a - parent_b),
        "second_unique_rescue_parents": sorted(parent_b - parent_a),
    }


def route_decision(metrics: Mapping[str, Mapping[str, Any]], pairs: list[dict[str, Any]]) -> dict[str, Any]:
    full, oc, world, blind, hold = (metrics[family] for family in FAMILIES)
    set_for = lambda family: {(row["parent_id"], row["candidate_id"]) for row in pairs if row["family_id"] == family and row["stable_success"]}
    oc_only = sorted(key for key in set_for(NEW_K8_FAMILIES[0]) - set_for(NEW_K8_FAMILIES[1]) - set_for(NEW_K8_FAMILIES[2]) if key[1] != 0)
    event = full["stable_rescue_parents"] >= oc["stable_rescue_parents"] + 1 and full["stable_successful_pairs"] >= oc["stable_successful_pairs"] + 2
    object_advantage = (
        oc["stable_rescue_parents"] >= world["stable_rescue_parents"] + 1
        or oc["stable_rescue_parents"] >= blind["stable_rescue_parents"] + 1
        or oc["stable_successful_pairs"] >= world["stable_successful_pairs"] + 2
        or oc["stable_successful_pairs"] >= blind["stable_successful_pairs"] + 2
    )
    object_centric = oc["stable_rescue_parents"] >= 2 and object_advantage and bool(oc_only)
    close = oc["stable_rescue_parents"] == world["stable_rescue_parents"] and abs(oc["stable_successful_pairs"] - world["stable_successful_pairs"]) <= 1
    structured_above_blind = (
        max(oc["stable_rescue_parents"], world["stable_rescue_parents"]) >= blind["stable_rescue_parents"] + 1
        or max(oc["stable_successful_pairs"], world["stable_successful_pairs"]) >= blind["stable_successful_pairs"] + 2
    )
    structured = close and structured_above_blind
    best_structured = max((oc, world), key=lambda row: (row["stable_rescue_parents"], row["stable_successful_pairs"]))
    generic = blind["stable_rescue_parents"] == best_structured["stable_rescue_parents"] and best_structured["stable_successful_pairs"] - blind["stable_successful_pairs"] <= 1
    no_recovery = all(metrics[family]["stable_rescue_parents"] == 0 for family in (*NEW_K8_FAMILIES, "TIME_MATCHED_HOLD"))
    if no_recovery:
        route = "TASK5_FAMILY_LEVEL_RECOVERY_NOT_REPRODUCED"
    elif generic:
        route = "TASK5_GENERIC_PERTURBATION_EXPLANATION_NOT_REJECTED"
    elif event:
        route = "TASK5_EVENT_FACTORIZATION_SUPPORTED"
    elif object_centric:
        route = "TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED"
    elif structured:
        route = "TASK5_STRUCTURED_GEOMETRIC_BASIN_STEERING_SUPPORTED"
    else:
        route = INCONCLUSIVE
    return {
        "primary_route": route,
        "route_tests": {
            "A_event_factorization_supported": event,
            "B_object_centric_basin_steering_supported": object_centric,
            "C_structured_geometry_supported_object_centric_unsupported": structured,
            "D_generic_perturbation_explanation_not_rejected": generic,
            "E_no_family_level_rescue": no_recovery,
        },
        "oc_only_stable_pairs": [list(key) for key in oc_only],
        "event_factorization_removed_from_main_method": not event,
        "object_centric_causal_claim_supported": object_centric,
        "multitask_expansion_authorized_not_run": route in {
            "TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED",
            "TASK5_STRUCTURED_GEOMETRIC_BASIN_STEERING_SUPPORTED",
        },
        "stop_structured_generator_claim": route == "TASK5_GENERIC_PERTURBATION_EXPLANATION_NOT_REJECTED",
    }


def aggregate(root: Path, branches: list[dict[str, Any]], mapping: list[dict[str, Any]]) -> dict[str, Any]:
    if len(branches) != 300:
        raise F5FamilyError("aggregate requires exactly 300 new branches")
    pairs = full_graph_pair_rows(root)
    for family in (*NEW_K8_FAMILIES, "TIME_MATCHED_HOLD"):
        pairs.extend(pair_rows_for_family(family, branches, mapping))
    metrics: dict[str, dict[str, Any]] = {}
    metrics["FULL_GRAPH_K8"], full_branches = full_graph_metrics(root, mapping, [row for row in pairs if row["family_id"] == "FULL_GRAPH_K8"])
    for family in NEW_K8_FAMILIES:
        family_branches = [row for row in branches if row["family_id"] == family]
        metrics[family] = family_metrics(family, [row for row in pairs if row["family_id"] == family], family_branches, k=8)
    hold_branches = [row for row in branches if row["family_id"] == "TIME_MATCHED_HOLD"]
    metrics["TIME_MATCHED_HOLD"] = family_metrics("TIME_MATCHED_HOLD", [row for row in pairs if row["family_id"] == "TIME_MATCHED_HOLD"], hold_branches, k=1)
    comparisons = [
        comparison("FULL_GRAPH_K8", NEW_K8_FAMILIES[0], pairs),
        comparison(NEW_K8_FAMILIES[0], NEW_K8_FAMILIES[1], pairs),
        comparison(NEW_K8_FAMILIES[0], NEW_K8_FAMILIES[2], pairs),
        comparison(NEW_K8_FAMILIES[1], NEW_K8_FAMILIES[2], pairs),
    ]
    success_sets = {family: {(row["parent_id"], row["candidate_id"]) for row in pairs if row["family_id"] == family and row["stable_success"]} for family in FAMILIES[:4]}
    unique_pairs = {
        family: [list(key) for key in sorted(values - set().union(*(other for name, other in success_sets.items() if name != family)))]
        for family, values in success_sets.items()
    }
    parent_sets = {family: {key[0] for key in values if key[1] != 0} for family, values in success_sets.items()}
    unique_parents = {
        family: sorted(values - set().union(*(other for name, other in parent_sets.items() if name != family)))
        for family, values in parent_sets.items()
    }
    decision = route_decision(metrics, pairs)
    integrity = (
        len(pairs) == 132 and all(row["stable"] for row in pairs)
        and not any(row["infrastructure_failure"] or row["service_identity_drift"] for row in branches)
        and sum(row["post_terminal_env_step_count"] + row["post_terminal_provider_request_count"] for row in branches) == 0
    )
    if not integrity:
        decision["primary_route"] = BLOCKED
    return {
        "pairs": pairs, "metrics": metrics, "comparisons": comparisons,
        "overlap": {"comparisons": comparisons, "success_pair_sets": {family: [list(key) for key in sorted(values)] for family, values in success_sets.items()}},
        "unique": {"family_unique_stable_successful_pairs": unique_pairs, "family_unique_rescue_parents": unique_parents},
        "decision": decision, "integrity": integrity, "full_branches": full_branches,
    }


def root_manifest(output: Path, status: str) -> None:
    excluded = {"F5_TASK5_FAMILY_MANIFEST.json", "F5_TASK5_FAMILY_INDEPENDENT_VALIDATION.json"}
    files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name not in excluded}
    manifest = {"schema_version": "c3g_f5_task5_family_manifest_v1", "status": status, "files_sha256": files, "excluded_self_and_independent_validation": sorted(excluded)}
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(output / "F5_TASK5_FAMILY_MANIFEST.json", manifest)


def run(root: Path) -> dict[str, Any]:
    preflight = verify_t0(root)
    if preflight["status"] != "PASS":
        raise F5FamilyError(f"T0 failed: {preflight['checks']}")
    output = root / "outputs" / OUT_NAME
    work = root / "work" / WORK_NAME
    work.mkdir(parents=True)
    atomic_json(work / "T0_PREFLIGHT.json", {key: value for key, value in preflight.items() if key not in {"execution", "protocol", "base_protocol", "service_identity"}})
    protocol, base_protocol = preflight["protocol"], preflight["base_protocol"]
    mapping = jsonl(output / "candidate_family_mapping.jsonl")
    mapping_by_coordinate = {(row["parent_id"], row["candidate_id"]): row for row in mapping}
    schema = _json(root / "F2_R2_OBSERVABILITY_SCHEMA.json")
    service_config = _json(root / base_protocol["authority"]["service_config"])
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_config))
    identity = client.identity(); identity_sha = sha256_json(identity.to_dict())
    collector_commit = git_head(root)
    scientific = _json(root / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")
    graphs = {
        "source_template_row0": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    history_before = {path: sha256_file(root / path) for path in HISTORY_FILES}
    log = [
        f"started_at_utc={datetime.now(timezone.utc).isoformat()}", f"collector_git_commit={collector_commit}",
        "planned_new_branches=300", "formal_full_graph_reruns=0", "automatic_retry=false",
    ]
    branches: list[dict[str, Any]] = []
    start = time.perf_counter()
    try:
        for family in NEW_K8_FAMILIES:
            for parent in PARENTS:
                for candidate in range(8):
                    row = mapping_by_coordinate[(parent, candidate)]
                    for repeat in range(3):
                        summary = run_branch(
                            root=root, output=output, family=family, parent=parent, candidate=candidate,
                            repeat=repeat, mapping=row, duration=int(row["duration"]),
                            base_protocol=base_protocol, schema=schema, client=client, identity=identity,
                            identity_sha=identity_sha, collector_commit=collector_commit,
                            scientific=protocol, graphs=graphs,
                        )
                        branches.append(summary)
                        line = f"branch_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} reason={summary['termination_reason']}"
                        print(line, flush=True); log.append(line)
        for parent in PARENTS:
            duration = int(protocol["hold_duration_authority"]["durations_by_parent"][str(parent)])
            for repeat in range(3):
                summary = run_branch(
                    root=root, output=output, family="TIME_MATCHED_HOLD", parent=parent,
                    candidate=None, repeat=repeat, mapping=None, duration=duration,
                    base_protocol=base_protocol, schema=schema, client=client, identity=identity,
                    identity_sha=identity_sha, collector_commit=collector_commit,
                    scientific=protocol, graphs=graphs,
                )
                branches.append(summary)
                line = f"branch_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} reason={summary['termination_reason']}"
                print(line, flush=True); log.append(line)
        health_after = dict(client.health()); identity_after = sha256_json(client.identity().to_dict())
        if health_after.get("status") != "healthy" or identity_after != identity_sha:
            raise F5FamilyError("service drift after formal workload")
        if history_before != {path: sha256_file(root / path) for path in HISTORY_FILES}:
            raise F5FamilyError("frozen F4 history changed")
        result = aggregate(root, branches, mapping)
        for family, filename in ROW_FILES.items():
            atomic_jsonl(output / filename, [row for row in branches if row["family_id"] == family])
        atomic_json(output / "family_pair_summaries.json", {"pair_rows": result["pairs"], "family_metrics": result["metrics"]})
        parent_rows = []
        for family in FAMILIES:
            family_pairs = [row for row in result["pairs"] if row["family_id"] == family]
            for parent in PARENTS:
                rows = [row for row in family_pairs if row["parent_id"] == parent]
                parent_rows.append({
                    "family_id": family, "parent_id": parent,
                    "stable_successful_pairs": sum(row["stable_success"] for row in rows),
                    "stable_rescue": any(row["stable_success"] and row["candidate_id"] not in {0, None} for row in rows) if family != "TIME_MATCHED_HOLD" else any(row["stable_success"] for row in rows),
                })
        atomic_json(output / "family_parent_summaries.json", {"parent_rows": parent_rows})
        atomic_json(output / "family_overlap_analysis.json", result["overlap"])
        atomic_json(output / "unique_family_rescue.json", result["unique"])
        atomic_json(output / "causal_route_decision.json", result["decision"])
        report = {
            "schema_version": "c3g_f5_task5_family_report_v1", "status": result["decision"]["primary_route"],
            "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "run", "verification_status": "PENDING_INDEPENDENT_VALIDATION"},
            "planned_new_branches": 300, "completed_new_branches": len(branches),
            "formal_full_graph_reused_branches": 96, "formal_full_graph_reruns": 0,
            "family_metrics": result["metrics"], "paired_comparisons": result["comparisons"],
            "unique_family_rescue": result["unique"], "causal_route_decision": result["decision"],
            "integrity": result["integrity"], "service_identity_sha256": identity_sha,
            "service_health_before": preflight["service_health"], "service_health_after": health_after,
            "frozen_history_before_sha256": history_before,
            "frozen_history_after_sha256": {path: sha256_file(root / path) for path in HISTORY_FILES},
            "automatic_retry": False, "critic_training_runs": 0, "selector_training_runs": 0,
            "generator_parameter_tuning": 0, "new_task_count": 0, "new_source_trajectory_count": 0,
            "new_candidate_family_after_result_inspection": 0,
            "independent_validation": "PENDING_SEPARATE_VALIDATOR",
            "total_wall_time_seconds": time.perf_counter() - start,
        }
        atomic_json(output / "F5_TASK5_FAMILY_REPORT.json", report)
        atomic_bytes(output / "F5_TASK5_FAMILY_REPORT.md", (
            "# F5 Task5 Equal-Budget Generator Family Evaluation\n\n"
            f"Status: `{report['status']}`\n\nCompleted 300/300 new branches; reused Full Graph 96/96 without rerun. "
            "Independent validation pending. Critic/Selector/tuning/new-task runs remain zero.\n"
        ).encode())
        log.extend([f"completed_at_utc={datetime.now(timezone.utc).isoformat()}", "completed_new_branches=300", f"route={report['status']}"])
        atomic_bytes(output / "F5_TASK5_FAMILY_EXECUTION.log", ("\n".join(log) + "\n").encode())
        root_manifest(output, report["status"])
        shutil.rmtree(work)
        return report
    except Exception as exc:
        log.extend([f"blocked_at_utc={datetime.now(timezone.utc).isoformat()}", f"completed_new_branches={len(branches)}", f"error={type(exc).__name__}: {exc}", f"route={BLOCKED}"])
        atomic_bytes(output / "F5_TASK5_FAMILY_EXECUTION.log", ("\n".join(log) + "\n").encode())
        atomic_json(work / "FAILURE.json", {"status": BLOCKED, "completed_new_branches": len(branches), "error_type": type(exc).__name__, "error": str(exc), "automatic_retry": False})
        root_manifest(output, BLOCKED)
        raise


if __name__ == "__main__":
    print(json.dumps(run(Path(__file__).resolve().parents[2]), sort_keys=True))
