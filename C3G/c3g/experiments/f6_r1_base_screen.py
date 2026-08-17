"""F6-R1 frozen-Base screening over the preregistered task5 geometries."""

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

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.f2_r2_observability import (
    ObjectEvidenceTracker,
    build_provider_request_context,
    execute_instrumented_prefix,
)
from c3g.experiments.f4_a1a_raw_success import _transform
from c3g.experiments.position_base_screen import validate_policy_response
from c3g.experiments.position_restore_gate import array_identity_hash
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero import _load_init_states
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


OUT_NAME = "f6_r1_task5_geometry_expansion"
EXPECTED_PREREG_MANIFEST_CANONICAL_SHA256 = "05af41d75e7f70261f662c6c327ba31b09db77d006f81b8f86c7b640ab89b68a"
EXPECTED_PREREG_MANIFEST_FILE_SHA256 = "a9cb34490b0fa5f4749447cc7236452827a60fae7a686f2db2e8d98e77356a69"
EXPECTED_PREREG_COMMIT = "e4b0c83"
EXPECTED_SERVICE_SHA256 = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
EXPECTED_SERVICE_PID = 656874
EXPECTED_TASK_SHA256 = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"
STABLE_GRASP_STEPS = 3


class F6R1BaseScreenError(RuntimeError):
    pass


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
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


def _atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    _atomic_bytes(path, b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows))


def _append_log(path: Path, line: str) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line.rstrip() + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _pose_vector(pose: Mapping[str, Any]) -> list[float]:
    return [*pose["position_xyz_m"], *pose["quaternion"]]


def classify_failure(raw: Mapping[str, Any]) -> str:
    """Frozen task5 five-way taxonomy using only raw trajectory evidence."""

    if bool(raw["terminal_success"]):
        raise F6R1BaseScreenError("failure taxonomy called on successful branch")
    if not bool(raw["had_contact"]):
        return "NO_CONTACT"
    if not bool(raw["had_stable_grasp"]):
        return "FAILED_GRASP"
    if bool(raw["stable_grasp_lost_after_acquisition"]) and not bool(raw["had_lift"]):
        return "POLICY_REVERSION"
    if str(raw["termination_reason"]) == "TIME_LIMIT" and (
        bool(raw["had_stable_grasp"]) or bool(raw["had_lift"])
    ):
        return "TIME_LIMIT_AFTER_PARTIAL_PROGRESS"
    return "OTHER"


def candidate_parent_window(
    *, mechanism: str, decision_boundaries: list[dict[str, Any]],
    first_close: int | None, first_contact: int | None,
    stable_grasp: int | None, had_lift: bool,
) -> dict[str, Any]:
    """Qualify a temporal window without selecting a Generator parent."""

    legal: list[dict[str, Any]] = []
    rule = "NOT_RECOVERABLE_APPROACH_CONTACT_GRASP_FAILURE"
    if mechanism == "NO_CONTACT" and decision_boundaries:
        minimum = min(decision_boundaries, key=lambda row: (row["eef_to_bowl_distance_m"], row["decision_index"]))
        legal = [row for row in decision_boundaries if row["decision_index"] <= minimum["decision_index"]]
        rule = "BOUNDARIES_THROUGH_GLOBAL_MINIMUM_EEF_TO_BOWL_DISTANCE"
    elif mechanism == "FAILED_GRASP":
        events = [value for value in (first_close, first_contact) if value is not None]
        boundary = min(events) if events else None
        legal = [row for row in decision_boundaries if boundary is not None and row["environment_timestep"] < boundary]
        rule = "BOUNDARIES_STRICTLY_BEFORE_FIRST_CLOSE_OR_OBJECT_CONTACT"
    elif mechanism in {"POLICY_REVERSION", "TIME_LIMIT_AFTER_PARTIAL_PROGRESS"} and not had_lift:
        legal = [row for row in decision_boundaries if stable_grasp is not None and row["environment_timestep"] < stable_grasp]
        rule = "GRASP_PHASE_ONLY_BOUNDARIES_BEFORE_FIRST_STABLE_GRASP"
    legal = [row for row in legal if int(row["remaining_horizon"]) >= 100]
    if not legal:
        return {
            "recoverable_approach_contact_grasp_failure": False,
            "rule": rule,
            "candidate_parent_selection_performed": False,
            "window": None,
        }
    return {
        "recoverable_approach_contact_grasp_failure": True,
        "rule": rule,
        "candidate_parent_selection_performed": False,
        "window": {
            "start_decision_index": int(legal[0]["decision_index"]),
            "start_environment_timestep": int(legal[0]["environment_timestep"]),
            "end_decision_index": int(legal[-1]["decision_index"]),
            "end_environment_timestep": int(legal[-1]["environment_timestep"]),
            "end_remaining_horizon": int(legal[-1]["remaining_horizon"]),
            "legal_boundary_count": len(legal),
        },
    }


def summarize_states(branches: list[dict[str, Any]], rows: list[int]) -> dict[str, Any]:
    states = []
    for init_row in rows:
        values = sorted((row for row in branches if row["canonical_row"] == init_row), key=lambda row: row["repeat_index"])
        first_two = values[:2]
        first_two_consistent = len(first_two) == 2 and first_two[0]["terminal_success"] == first_two[1]["terminal_success"]
        if not first_two_consistent:
            status = "BASE_SCREEN_UNSTABLE"
        elif len(values) == 3 and all(value["terminal_success"] for value in values):
            status = "STABLE_SUCCESS_3_OF_3"
        elif len(values) == 3 and all(not value["terminal_success"] for value in values):
            status = "STABLE_FAILURE_3_OF_3"
        else:
            status = "INCOMPLETE_CONFIRMATION"
        mechanisms = sorted({value["failure_mechanism"] for value in values if not value["terminal_success"]})
        states.append({
            "canonical_row": init_row,
            "geometry_fingerprint": values[0]["geometry_fingerprint"] if values else None,
            "geometry_bin": values[0]["geometry_bin"] if values else None,
            "split": values[0]["split"] if values else None,
            "repeat_count": len(values),
            "repeat_outcomes": [bool(value["terminal_success"]) for value in values],
            "first_two_consistent": first_two_consistent,
            "automatic_retry": False,
            "status": status,
            "failure_mechanism": mechanisms[0] if len(mechanisms) == 1 else "OTHER" if mechanisms else None,
            "failure_mechanism_repeat_consistent": len(mechanisms) <= 1,
            "recoverable_failure_all_repeats": bool(values) and all(
                value["recoverable_failure_readiness"]["recoverable_approach_contact_grasp_failure"]
                for value in values if not value["terminal_success"]
            ) if status == "STABLE_FAILURE_3_OF_3" else False,
        })
    return {
        "schema_version": "c3g_f6_r1_base_screen_state_summary_v1",
        "screened_state_count": len(rows),
        "branch_count": len(branches),
        "screen_repeats": 2,
        "confirmation_repeat_for_consistent_states_only": True,
        "automatic_retry": False,
        "states": states,
        "counts": {
            "stable_success": sum(row["status"] == "STABLE_SUCCESS_3_OF_3" for row in states),
            "stable_failure": sum(row["status"] == "STABLE_FAILURE_3_OF_3" for row in states),
            "unstable": sum(row["status"] == "BASE_SCREEN_UNSTABLE" for row in states),
            "stable_recoverable_failure": sum(row["status"] == "STABLE_FAILURE_3_OF_3" and row["recoverable_failure_all_repeats"] for row in states),
        },
    }


def _preflight(root: Path) -> dict[str, Any]:
    output = root / "outputs" / OUT_NAME
    execution = _read_json(root / "F6_R1_BASE_SCREEN_PROTOCOL.json")
    manifest_path = output / "preregistered_split_manifest.json"
    manifest = _read_json(manifest_path)
    validation = _read_json(output / "preregistered_split_independent_validation.json")
    checks = {
        "preregistration_manifest_file_exact": sha256_file(manifest_path) == EXPECTED_PREREG_MANIFEST_FILE_SHA256,
        "preregistration_manifest_canonical": sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"] == EXPECTED_PREREG_MANIFEST_CANONICAL_SHA256,
        "preregistration_files_exact": all(sha256_file(output / name) == value for name, value in manifest["files_sha256"].items()),
        "preregistration_independent_validation_pass": validation["status"] == "F6_R1_PREREGISTRATION_INDEPENDENT_VALIDATION_PASS" and validation["checks"]["all_checks_pass"],
        "preregistration_commit_is_ancestor": subprocess.run(["git", "merge-base", "--is-ancestor", EXPECTED_PREREG_COMMIT, "HEAD"], cwd=root).returncode == 0,
        "base_outputs_fresh": not (output / "base_screen_branch_rows.jsonl").exists() and not (output / "base_branches").exists(),
        "execution_protocol_authorized_not_run": execution.get("status") == "F6_R1_BASE_SCREEN_AUTHORIZED_NOT_RUN",
        "execution_protocol_preregistration_exact": execution.get("preregistered_split_manifest_file_sha256") == EXPECTED_PREREG_MANIFEST_FILE_SHA256,
        "tracked_worktree_clean": subprocess.run(["git", "diff", "--quiet", "HEAD", "--"], cwd=root).returncode == 0,
    }
    checks["execution_protocol_sources_exact"] = all(
        (root / name).is_file() and sha256_file(root / name) == expected
        for name, expected in execution.get("source_sha256", {}).items()
    )
    if not all(checks.values()):
        raise F6R1BaseScreenError(f"Base screen preflight failed: {[key for key,value in checks.items() if not value]}")
    protocol = _read_json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    schema = _read_json(root / "F2_R2_OBSERVABILITY_SCHEMA.json")
    config = _read_json(root / "configs/external_policy_identity.json")
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    health = dict(client.health())
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    checks["service_health_exact"] = health.get("status") == "healthy" and int(health.get("pid", -1)) == EXPECTED_SERVICE_PID
    checks["service_identity_exact"] = identity_sha == EXPECTED_SERVICE_SHA256
    if not checks["service_health_exact"] or not checks["service_identity_exact"]:
        raise F6R1BaseScreenError("frozen service health or identity drift")
    return {
        "checks": checks, "manifest": manifest, "protocol": protocol, "schema": schema, "execution": execution,
        "client": client, "identity": identity, "identity_sha": identity_sha,
        "health": health,
    }


def _run_branch(
    *, root: Path, init_row: int, repeat_index: int, assignment: Mapping[str, Any],
    inventory: Mapping[str, Any], protocol: Mapping[str, Any], schema: Mapping[str, Any], client: Any,
    identity: Any, identity_sha: str, collector_commit: str,
) -> dict[str, Any]:
    output = root / "outputs" / OUT_NAME
    branch_id = f"row-{init_row:02d}-repeat-{repeat_index}"
    final = output / "base_branches" / f"row-{init_row:02d}" / f"repeat-{repeat_index}"
    temporary = final.with_name(f".repeat-{repeat_index}.tmp")
    if final.exists() or temporary.exists():
        raise F6R1BaseScreenError(f"branch path not fresh: {branch_id}")
    temporary.mkdir(parents=True)
    runtime = protocol["runtime"]
    authority = protocol["authority"]
    seed = int(runtime["environment_seed_base"]) + int(authority["selected_task"]) * 100 + init_row
    adapter = PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
        suite=authority["selected_suite"], task_id=authority["selected_task"], episode_index=init_row,
        seed=seed, code_root=Path(runtime["code_root"]), data_root=Path(runtime["data_root"]),
        identity_path=root / runtime["benchmark_identity_path"], canonical_runtime_root=Path(runtime["canonical_runtime_root"]),
        observation_size=runtime["observation_size"], settle_steps=runtime["settle_steps"],
        renderer_offsamples=runtime["renderer_offsamples"], control_mode=runtime["control_mode"],
        max_episode_steps=runtime["max_episode_steps"],
    ))
    decision_rows: list[dict[str, Any]] = []
    step_rows: list[dict[str, Any]] = []
    action_identities: list[dict[str, str]] = []
    first_close: int | None = None
    first_contact: int | None = None
    first_stable_grasp: int | None = None
    first_lift: int | None = None
    stable_grasp_counter = 0
    stable_grasp_lost = False
    start = time.perf_counter()
    try:
        observation = adapter.reset()
        definition = adapter.task_definition
        if definition is None or definition.identity["identity_sha256"] != EXPECTED_TASK_SHA256:
            raise F6R1BaseScreenError("task definition drift")
        table = _load_init_states(definition.init_state_path)
        if array_identity_hash(table[init_row]) != inventory["initial_state_array_identity_sha256"]:
            raise F6R1BaseScreenError("canonical init row identity drift")
        initial_closure = adapter.state_closure_hash()
        if initial_closure != inventory["post_settle_state_closure_sha256"]:
            raise F6R1BaseScreenError("post-settle closure drift")
        initial_bytes = stable_observation_bytes(observation)
        initial_observation_hash = hashlib.sha256(initial_bytes).hexdigest()
        tracker = ObjectEvidenceTracker(objects=protocol["objects"], thresholds=protocol["stage_thresholds"])
        runtime_state = adapter._runtime_termination_state()
        initial_evidence, initial_events, _ = tracker.capture(
            adapter, observation=observation,
            environment_timestep=runtime_state["environment_step"], environment_horizon=runtime_state["environment_horizon"],
            terminal_reason=None, last_gripper_command=None, advance_history=True,
        )
        if initial_events:
            first_contact = min(int(event["environment_timestep"]) for event in initial_events if event["event"] == "FIRST_BOWL_CONTACT") if any(event["event"] == "FIRST_BOWL_CONTACT" for event in initial_events) else None
        step_rows.append({
            "environment_timestep": runtime_state["environment_step"], "decision_index": -1, "action_step": -1,
            "eef_pose": _pose_vector(initial_evidence["eef_pose"]), "black_bowl_pose": _pose_vector(initial_evidence["black_bowl_pose"]),
            "ramekin_pose": _pose_vector(initial_evidence["ramekin_pose"]), "plate_pose": _pose_vector(initial_evidence["plate_pose"]),
            "gripper_command": None, "object_contact": initial_evidence["gripper_to_bowl_contact"],
            "bilateral_grasp": initial_evidence["bowl_grasp_state"], "lift": False,
            "eef_to_bowl_distance_m": initial_evidence["eef_to_black_bowl_distance"],
            "bowl_vertical_displacement_m": initial_evidence["bowl_vertical_displacement_from_initial"],
            "task_success": initial_evidence["task_success"],
        })
        decision_index = 0
        termination_reason: str | None = None
        provider_calls_after_terminal = 0
        while not adapter._episode_done:
            state = adapter._runtime_termination_state()
            if state["environment_step"] >= state["environment_horizon"]:
                termination_reason = "TIME_LIMIT"
                break
            current = adapter.current_observation()
            observation_bytes = stable_observation_bytes(current)
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            boundary, _, _ = tracker.capture(
                adapter, observation=current, environment_timestep=state["environment_step"], environment_horizon=state["environment_horizon"],
                terminal_reason=None, last_gripper_command=step_rows[-1]["gripper_command"], advance_history=False,
            )
            context = build_provider_request_context(
                suite=authority["selected_suite"], task_id=authority["selected_task"], init_row=init_row,
                repeat_index=repeat_index, decision_index=decision_index, environment_step=state["environment_step"],
                schema=schema,
            )
            request_id = f"f6-r1:{collector_commit[:12]}:row-{init_row}:repeat-{repeat_index}:decision-{decision_index}"
            raw, post, environment, metadata = client.infer(
                observation_bytes=observation_bytes, instruction=adapter.task_instruction,
                deterministic_seed=runtime["policy_seed"], request_id=request_id, request_context=context,
            )
            if metadata["identity_sha256"] != identity_sha:
                raise F6R1BaseScreenError("service identity drift during Base screen")
            validate_policy_response(raw=raw, postprocessed=post, environment=environment, metadata=metadata,
                                     expected_identity=identity.to_dict(), observation_hash=observation_hash)
            decision_rows.append({
                "decision_index": decision_index, "environment_timestep": state["environment_step"],
                "remaining_horizon": state["environment_horizon"] - state["environment_step"],
                "eef_to_bowl_distance_m": boundary["eef_to_black_bowl_distance"],
                "observation_hash": observation_hash, "state_closure_hash": adapter.state_closure_hash(),
                "raw_action_hash": metadata["raw_action_hash"], "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                "environment_action_hash": metadata["environment_action_hash"],
            })
            action_identities.append({"raw": metadata["raw_action_hash"], "postprocessed": metadata["postprocessed_action_hash"], "environment": metadata["environment_action_hash"]})

            def observe_step(**values: Any) -> None:
                nonlocal first_close, first_contact, first_stable_grasp, first_lift
                nonlocal stable_grasp_counter, stable_grasp_lost
                evidence, events, _ = tracker.capture(
                    adapter, observation=values["observation"], environment_timestep=values["runtime"]["environment_step"],
                    environment_horizon=values["runtime"]["environment_horizon"], terminal_reason=values["terminal_reason"],
                    last_gripper_command=float(values["environment_action"][-1]), advance_history=True,
                )
                timestep = int(values["runtime"]["environment_step"])
                closing = float(values["environment_action"][-1]) > 0
                if closing and first_close is None:
                    first_close = timestep
                for event in events:
                    if event["event"] == "FIRST_BOWL_CONTACT" and first_contact is None:
                        first_contact = int(event["environment_timestep"])
                grasp = bool(evidence["bowl_grasp_state"])
                stable_grasp_counter = stable_grasp_counter + 1 if grasp else 0
                if stable_grasp_counter >= STABLE_GRASP_STEPS and first_stable_grasp is None:
                    first_stable_grasp = timestep - STABLE_GRASP_STEPS + 1
                if first_stable_grasp is not None and not grasp:
                    stable_grasp_lost = True
                lift = bool(evidence["bowl_vertical_displacement_from_initial"] >= protocol["stage_thresholds"]["lift_delta_from_initial_m"])
                if lift and first_lift is None:
                    first_lift = timestep
                step_rows.append({
                    "environment_timestep": timestep, "decision_index": decision_index, "action_step": int(values["action_step"]),
                    "eef_pose": _pose_vector(evidence["eef_pose"]), "black_bowl_pose": _pose_vector(evidence["black_bowl_pose"]),
                    "ramekin_pose": _pose_vector(evidence["ramekin_pose"]), "plate_pose": _pose_vector(evidence["plate_pose"]),
                    "gripper_command": float(values["environment_action"][-1]), "object_contact": evidence["gripper_to_bowl_contact"],
                    "bilateral_grasp": grasp, "lift": lift,
                    "eef_to_bowl_distance_m": evidence["eef_to_black_bowl_distance"],
                    "bowl_vertical_displacement_m": evidence["bowl_vertical_displacement_from_initial"],
                    "task_success": evidence["task_success"],
                })

            result = execute_instrumented_prefix(
                adapter, ActionChunk(environment, identity.chunk_size, 7, identity.action_space, identity.normalization_id),
                execution_prefix=min(runtime["execution_prefix"], state["environment_horizon"] - state["environment_step"]),
                step_observer=observe_step,
            )
            decision_index += 1
            if result.terminated:
                termination_reason = result.terminal_reason
                break
            if result.steps_executed <= 0:
                raise F6R1BaseScreenError("Base branch made no progress")
        terminal_success = bool(adapter.get_terminal_success())
        termination_reason = termination_reason or ("SUCCESS" if terminal_success else "TIME_LIMIT")
        tracker_summary = tracker.state_summary()
        terminal = step_rows[-1]
        raw_classification = {
            "terminal_success": terminal_success, "termination_reason": termination_reason,
            "had_contact": tracker_summary["had_contact"], "had_stable_grasp": first_stable_grasp is not None,
            "stable_grasp_lost_after_acquisition": stable_grasp_lost, "had_lift": first_lift is not None,
        }
        mechanism = None if terminal_success else classify_failure(raw_classification)
        readiness = {
            "recoverable_approach_contact_grasp_failure": False, "rule": "SUCCESS_NOT_FAILURE",
            "candidate_parent_selection_performed": False, "window": None,
        } if terminal_success else candidate_parent_window(
            mechanism=mechanism, decision_boundaries=decision_rows, first_close=first_close,
            first_contact=first_contact, stable_grasp=first_stable_grasp, had_lift=first_lift is not None,
        )
        summary = {
            "schema_version": "c3g_f6_r1_base_screen_branch_v1", "branch_id": branch_id,
            "canonical_row": init_row, "repeat_index": repeat_index,
            "repeat_role": "SCREEN" if repeat_index < 2 else "STABLE_CONFIRMATION",
            "geometry_fingerprint": assignment["geometry_fingerprint"], "geometry_bin": assignment["geometry_bin"], "split": assignment["split"],
            "environment_seed": seed, "task_definition_identity_sha256": EXPECTED_TASK_SHA256,
            "environment_contract_identity_sha256": inventory["environment_contract_identity_sha256"],
            "initial_state_array_identity_sha256": inventory["initial_state_array_identity_sha256"],
            "initial_state_closure_sha256": initial_closure, "initial_observation_sha256": initial_observation_hash,
            "service_identity_sha256": identity_sha, "automatic_retry": False,
            "terminal_success": terminal_success, "termination_reason": termination_reason,
            "terminal_timestep": int(terminal["environment_timestep"]), "executed_environment_steps": len(step_rows) - 1,
            "decision_count": len(decision_rows), "provider_request_count": len(decision_rows),
            "provider_calls_after_terminal": provider_calls_after_terminal,
            "post_terminal_step_attempts": int(adapter._post_terminal_step_attempts),
            "action_sequence_hash": sha256_json(action_identities),
            "maximum_reached_stage": tracker_summary["maximum_reached_stage"],
            "first_close_onset_timestep": first_close, "first_object_attributed_contact_timestep": first_contact,
            "stable_grasp_evidence": {"required_consecutive_steps": STABLE_GRASP_STEPS, "onset_timestep": first_stable_grasp, "observed": first_stable_grasp is not None, "lost_after_acquisition": stable_grasp_lost},
            "lift_evidence": {"threshold_m": protocol["stage_thresholds"]["lift_delta_from_initial_m"], "onset_timestep": first_lift, "observed": first_lift is not None},
            "failure_mechanism": mechanism,
            "failure_taxonomy": ["NO_CONTACT", "FAILED_GRASP", "POLICY_REVERSION", "TIME_LIMIT_AFTER_PARTIAL_PROGRESS", "OTHER"],
            "recoverable_failure_readiness": readiness,
            "remaining_horizon_at_window_end": readiness["window"]["end_remaining_horizon"] if readiness["window"] else None,
            "initial_object_and_eef_poses_complete": all(key in inventory for key in ("T_world_bowl", "T_world_ramekin", "T_world_plate", "T_world_eef")),
            "per_step_object_and_eef_pose_evidence_complete": all(all(key in row and len(row[key]) == 7 for key in ("eef_pose", "black_bowl_pose", "ramekin_pose", "plate_pose")) for row in step_rows),
            "raw_contact_grasp_lift_evidence_available": True,
            "terminal_evidence": terminal,
            "wall_seconds": time.perf_counter() - start,
            "collector_git_commit": collector_commit,
        }
        _atomic_jsonl(temporary / "decision_boundaries.jsonl", decision_rows)
        arrays = {
            "environment_timestep": np.asarray([row["environment_timestep"] for row in step_rows], dtype=np.int32),
            "eef_pose": np.asarray([row["eef_pose"] for row in step_rows], dtype=np.float64),
            "black_bowl_pose": np.asarray([row["black_bowl_pose"] for row in step_rows], dtype=np.float64),
            "ramekin_pose": np.asarray([row["ramekin_pose"] for row in step_rows], dtype=np.float64),
            "plate_pose": np.asarray([row["plate_pose"] for row in step_rows], dtype=np.float64),
            "gripper_command": np.asarray([np.nan if row["gripper_command"] is None else row["gripper_command"] for row in step_rows], dtype=np.float64),
            "object_contact": np.asarray([row["object_contact"] for row in step_rows], dtype=np.bool_),
            "bilateral_grasp": np.asarray([row["bilateral_grasp"] for row in step_rows], dtype=np.bool_),
            "lift": np.asarray([row["lift"] for row in step_rows], dtype=np.bool_),
            "eef_to_bowl_distance_m": np.asarray([row["eef_to_bowl_distance_m"] for row in step_rows], dtype=np.float64),
            "bowl_vertical_displacement_m": np.asarray([row["bowl_vertical_displacement_m"] for row in step_rows], dtype=np.float64),
            "task_success": np.asarray([row["task_success"] for row in step_rows], dtype=np.bool_),
        }
        np.savez_compressed(temporary / "step_evidence.npz", **arrays)
        _atomic_json(temporary / "branch_summary.json", summary)
        files = {path.name: sha256_file(path) for path in sorted(temporary.iterdir()) if path.is_file()}
        branch_manifest = {"schema_version": "c3g_f6_r1_base_branch_manifest_v1", "branch_id": branch_id, "status": "COMPLETE", "files_sha256": files}
        branch_manifest["manifest_sha256"] = sha256_json(branch_manifest)
        _atomic_json(temporary / "branch_manifest.json", branch_manifest)
        final.parent.mkdir(parents=True, exist_ok=True)
        temporary.replace(final)
        return summary
    except Exception:
        if temporary.exists():
            failure = temporary.with_name(temporary.name + ".failed")
            if failure.exists():
                shutil.rmtree(failure)
            temporary.replace(failure)
        raise
    finally:
        adapter.close()


def run(root: Path) -> dict[str, Any]:
    root = root.resolve()
    output = root / "outputs" / OUT_NAME
    preflight = _preflight(root)
    protocol = preflight["protocol"]
    assignments = {int(row["canonical_row"]): row for row in _read_jsonl(output / "geometry_bin_assignments.jsonl")}
    inventory = {int(row["canonical_row"]): row for row in _read_jsonl(output / "canonical_init_inventory.jsonl")}
    split = _read_json(output / "preregistered_split.json")
    rows = sorted(split["rows"]["discovery"] + split["rows"]["calibration"])
    if len(rows) != 35 or any(assignments[row]["split"] == "locked_geometry_test" for row in rows):
        raise F6R1BaseScreenError("preregistered Base-screen row set drift")
    collector_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    _append_log(output / "F6_R1_EXECUTION.log", f"base_screen_started_at_utc={_utc()}")
    _append_log(output / "F6_R1_EXECUTION.log", f"base_screen_collector_git_commit={collector_commit}")
    _append_log(output / "F6_R1_EXECUTION.log", f"service_pid={preflight['health']['pid']} service_identity_sha256={preflight['identity_sha']}")
    _append_log(output / "F6_R1_EXECUTION.log", "automatic_retry=false locked_geometry_test_executed=0")
    branches: list[dict[str, Any]] = []
    for init_row in rows:
        first_two = []
        for repeat_index in (0, 1):
            summary = _run_branch(
                root=root, init_row=init_row, repeat_index=repeat_index, assignment=assignments[init_row], inventory=inventory[init_row],
                protocol=protocol, schema=preflight["schema"], client=preflight["client"], identity=preflight["identity"], identity_sha=preflight["identity_sha"], collector_commit=collector_commit,
            )
            branches.append(summary); first_two.append(summary)
            _append_log(output / "F6_R1_EXECUTION.log", f"base_branch_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} reason={summary['termination_reason']} steps={summary['executed_environment_steps']}")
        if first_two[0]["terminal_success"] == first_two[1]["terminal_success"]:
            summary = _run_branch(
                root=root, init_row=init_row, repeat_index=2, assignment=assignments[init_row], inventory=inventory[init_row],
                protocol=protocol, schema=preflight["schema"], client=preflight["client"], identity=preflight["identity"], identity_sha=preflight["identity_sha"], collector_commit=collector_commit,
            )
            branches.append(summary)
            _append_log(output / "F6_R1_EXECUTION.log", f"base_confirmation_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} reason={summary['termination_reason']} steps={summary['executed_environment_steps']}")
        else:
            _append_log(output / "F6_R1_EXECUTION.log", f"base_state_unstable=row-{init_row:02d} confirmation_not_run=true")
    branches.sort(key=lambda row: (row["canonical_row"], row["repeat_index"]))
    state_summary = summarize_states(branches, rows)
    if any(row["status"] == "INCOMPLETE_CONFIRMATION" for row in state_summary["states"]):
        raise F6R1BaseScreenError("consistent state missing confirmation repeat")
    _atomic_jsonl(output / "base_screen_branch_rows.jsonl", branches)
    _atomic_json(output / "base_screen_state_summary.json", state_summary)
    _append_log(output / "F6_R1_EXECUTION.log", f"base_screen_completed_at_utc={_utc()}")
    _append_log(output / "F6_R1_EXECUTION.log", f"base_screen_branch_count={len(branches)} state_counts={state_summary['counts']}")
    return state_summary
