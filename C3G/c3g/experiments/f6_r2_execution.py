"""Execute frozen F6-R2 family phases and aggregate stable geometry outcomes."""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.experiments.f2_r2_observability import (
    ObjectEvidenceTracker,
    build_provider_request_context,
    classify_primary_failure,
    execute_instrumented_prefix,
)
from c3g.experiments.f4_task5_generator import _controller_action, _world_poses
from c3g.experiments.f4_task5_mechanism_controls import current_world_eef
from c3g.experiments.f6_r2_protocol import FAMILIES, OUT_NAME, UNIFIED_GRIPPER_RULE
from c3g.experiments.position_base_screen import validate_policy_response
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


EXPECTED_SERVICE_SHA256 = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
EXPECTED_TASK_SHA256 = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"
PHASES = {
    "c1_oc": ("discovery", FAMILIES[0]),
    "c1_blind": ("discovery", FAMILIES[2]),
    "c2_world": ("discovery", FAMILIES[1]),
    "c2_residual": ("discovery", FAMILIES[3]),
    "d_calibration": ("calibration", None),
}
SLUGS = {
    FAMILIES[0]: "oc",
    FAMILIES[1]: "world",
    FAMILIES[2]: "blind",
    FAMILIES[3]: "residual",
}
STABLE_FIELDS = (
    "terminal_success",
    "termination_reason",
    "final_environment_timestep",
    "maximum_reached_stage",
    "failure_type",
    "action_sequence_hash",
    "intervention_steps_executed",
    "continuation_duration",
)


class F6R2ExecutionError(RuntimeError):
    pass


def recovery_prefix_allowed(phase: str, prefix_count: int, contiguous_prefix: bool) -> bool:
    """Return whether a separately authorized exact-prefix recovery is admissible."""

    return contiguous_prefix and prefix_count == 3 and phase in {"c1_oc", "c2_world"}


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


def _atomic_npz(path: Path, arrays: Mapping[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        np.savez_compressed(handle, **arrays)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _append_log(path: Path, value: str) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(value.rstrip() + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _canonical_self_hash(value: Mapping[str, Any], field: str) -> bool:
    return sha256_json({key: item for key, item in value.items() if key != field}) == value.get(field)


def residual_profile(*, duration: int, seed: int, amplitude: float) -> np.ndarray:
    """Frozen smooth six-axis Gaussian-RBF residual with exact zero endpoints."""

    if duration <= 0 or amplitude == 0:
        return np.zeros((max(duration, 0), 6), dtype=np.float64)
    rng = np.random.default_rng(seed)
    x = np.linspace(0.0, 1.0, duration)
    centers = np.asarray([0.2, 0.5, 0.8])
    basis = np.exp(-0.5 * ((x[:, None] - centers[None, :]) / 0.18) ** 2)
    weights = rng.normal(size=(3, 6))
    profile = basis @ weights
    profile *= np.sin(np.pi * x)[:, None]
    scale = float(np.max(np.linalg.norm(profile, axis=1)))
    if scale > 0:
        profile *= float(amplitude) / scale
    profile[0] = 0.0
    profile[-1] = 0.0
    return profile


def _adapter(root: Path, base_protocol: Mapping[str, Any], init_row: int) -> PositionTaskTransplantAdapter:
    runtime = base_protocol["runtime"]
    authority = base_protocol["authority"]
    seed = int(runtime["environment_seed_base"]) + int(authority["selected_task"]) * 100 + init_row
    return PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
        suite=authority["selected_suite"], task_id=authority["selected_task"], episode_index=init_row,
        seed=seed, code_root=Path(runtime["code_root"]), data_root=Path(runtime["data_root"]),
        identity_path=root / runtime["benchmark_identity_path"], canonical_runtime_root=Path(runtime["canonical_runtime_root"]),
        observation_size=runtime["observation_size"], settle_steps=runtime["settle_steps"],
        renderer_offsamples=runtime["renderer_offsamples"], control_mode=runtime["control_mode"],
        max_episode_steps=runtime["max_episode_steps"],
    ))


def _target_error(current: np.ndarray, target: np.ndarray) -> tuple[float, float]:
    _, telemetry = _controller_action(
        current, target, gripper=-1.0,
        controller={
            "maximum_translation_step_m": 1.0,
            "maximum_rotation_step_rad": 3.2,
            "translation_environment_scale_m": 1.0,
            "rotation_environment_scale_rad": 1.0,
        },
    )
    return float(telemetry["translation_error_m"]), float(telemetry["rotation_error_rad"])


def _branch_directory(output: Path, family: str, row: int, candidate: int, repeat: int) -> Path:
    return output / "branches" / SLUGS[family] / f"row-{row:02d}" / f"candidate-{candidate:02d}" / f"repeat-{repeat}"


def _branch_manifest(directory: Path, branch_id: str) -> None:
    files = {
        path.name: sha256_file(path)
        for path in sorted(directory.iterdir()) if path.is_file() and path.name != "branch_manifest.json"
    }
    manifest = {
        "schema_version": "c3g_f6_r2_branch_manifest_v1",
        "status": "COMPLETE",
        "branch_id": branch_id,
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(directory / "branch_manifest.json", manifest)


def _materialize_base_reuse(
    *, root: Path, output: Path, family: str, parent: Mapping[str, Any], candidate: int, repeat: int,
    coordinate: Mapping[str, Any], collector_commit: str,
) -> dict[str, Any]:
    row = int(parent["canonical_row"])
    branch_id = f"{SLUGS[family]}-row-{row:02d}-candidate-{candidate:02d}-repeat-{repeat}"
    final = _branch_directory(output, family, row, candidate, repeat)
    if final.exists():
        raise F6R2ExecutionError(f"branch path not fresh: {branch_id}")
    source_dir = root / "outputs/f6_r1_task5_geometry_expansion/base_branches" / f"row-{row:02d}" / f"repeat-{repeat}"
    source = _json(source_dir / "branch_summary.json")
    if source["terminal_success"] or source["service_identity_sha256"] != EXPECTED_SERVICE_SHA256:
        raise F6R2ExecutionError(f"selected parent Base evidence drift: row {row}")
    summary = {
        "schema_version": "c3g_f6_r2_branch_summary_v1",
        "status": "COMPLETE_BASE_REUSE",
        "branch_id": branch_id,
        "family_id": family,
        "canonical_row": row,
        "split": parent["split"],
        "geometry_bin": parent["geometry_bin"],
        "geometry_fingerprint": parent["geometry_fingerprint"],
        "candidate_index": candidate,
        "repeat": repeat,
        "base_evidence_reused": True,
        "simulator_reset_count": 0,
        "simulator_step_count": 0,
        "provider_request_count": 0,
        "source_branch_summary_path": str((source_dir / "branch_summary.json").relative_to(root)),
        "source_branch_summary_sha256": sha256_file(source_dir / "branch_summary.json"),
        "source_branch_manifest_sha256": sha256_file(source_dir / "branch_manifest.json"),
        "parent_state_closure_sha256": parent["parent_state_closure_sha256"],
        "parent_observation_sha256": parent["parent_observation_sha256"],
        "mapping_coordinate_sha256": coordinate["coordinate_sha256"],
        "maximum_intervention_duration": 0,
        "intervention_steps_executed": 0,
        "continuation_duration": int(source["executed_environment_steps"]),
        "terminal_success": bool(source["terminal_success"]),
        "termination_reason": source["termination_reason"],
        "final_environment_timestep": int(source["terminal_timestep"]),
        "maximum_reached_stage": source["maximum_reached_stage"],
        "failure_type": source["failure_mechanism"],
        "action_sequence_hash": source["action_sequence_hash"],
        "post_terminal_env_step_count": int(source["post_terminal_step_attempts"]),
        "post_terminal_provider_request_count": int(source["provider_calls_after_terminal"]),
        "service_identity_sha256": source["service_identity_sha256"],
        "service_identity_drift": False,
        "automatic_retry": False,
        "candidate_outcome_inspection_for_mapping": False,
        "locked_geometry_test": False,
        "collector_git_commit": collector_commit,
    }
    final.mkdir(parents=True)
    _atomic_json(final / "branch_summary.json", summary)
    _atomic_jsonl(final / "step_rows.jsonl", [])
    _atomic_jsonl(final / "provider_rows.jsonl", [])
    _branch_manifest(final, branch_id)
    return summary


def _policy_chunk(
    *, adapter: Any, client: Any, identity: Any, identity_sha: str, schema: Mapping[str, Any],
    base_protocol: Mapping[str, Any], row: int, repeat: int, decision: int, request_prefix: str,
) -> tuple[np.ndarray, dict[str, Any]]:
    runtime = adapter._runtime_termination_state()
    observation_bytes = stable_observation_bytes(adapter.current_observation())
    observation_hash = hashlib.sha256(observation_bytes).hexdigest()
    context = build_provider_request_context(
        suite=base_protocol["authority"]["selected_suite"], task_id=int(base_protocol["authority"]["selected_task"]),
        init_row=row, repeat_index=repeat, decision_index=decision,
        environment_step=int(runtime["environment_step"]), schema=schema,
    )
    request_id = f"{request_prefix}:decision-{decision}"
    raw, post, environment, response = client.infer(
        observation_bytes=observation_bytes,
        instruction=adapter.task_instruction,
        deterministic_seed=0,
        request_id=request_id,
        request_context=context,
    )
    if response["identity_sha256"] != identity_sha:
        raise F6R2ExecutionError("service identity drift")
    validate_policy_response(
        raw=raw, postprocessed=post, environment=environment, metadata=response,
        expected_identity=identity.to_dict(), observation_hash=observation_hash,
    )
    provider = {
        "request_id": request_id,
        "environment_timestep": int(runtime["environment_step"]),
        "observation_hash": observation_hash,
        "request_sha256": response["request_sha256"],
        "request_body_sha256": response["request_body_sha256"],
        "identity_sha256": response["identity_sha256"],
        "raw_action_hash": response["raw_action_hash"],
        "postprocessed_action_hash": response["postprocessed_action_hash"],
        "environment_action_hash": response["environment_action_hash"],
        "privileged_fields_in_request": [],
    }
    return np.asarray(environment, dtype=np.float64), provider


def _run_branch(
    *, root: Path, output: Path, family: str, parent: Mapping[str, Any], coordinate: Mapping[str, Any],
    repeat: int, base_protocol: Mapping[str, Any], schema: Mapping[str, Any], client: Any,
    identity: Any, identity_sha: str, graphs: Mapping[str, Any], controller: Mapping[str, Any],
    collector_commit: str, temporary_namespace: str = "",
    summary_extras: Mapping[str, Any] | None = None,
    write_branch_launcher_artifacts: bool = False,
    capture_handoff_snapshot: bool = False,
    request_namespace: str = "",
    capture_intervention_checkpoints: Mapping[str, int] | None = None,
    force_execute_base: bool = False,
    adapter_factory: Any | None = None,
) -> dict[str, Any]:
    row = int(parent["canonical_row"])
    candidate = int(coordinate["candidate_index"])
    if candidate == 0 and not force_execute_base:
        return _materialize_base_reuse(
            root=root, output=output, family=family, parent=parent, candidate=candidate,
            repeat=repeat, coordinate=coordinate, collector_commit=collector_commit,
        )
    branch_id = f"{SLUGS[family]}-row-{row:02d}-candidate-{candidate:02d}-repeat-{repeat}"
    final = _branch_directory(output, family, row, candidate, repeat)
    suffix = f".{temporary_namespace}.tmp" if temporary_namespace else ".tmp"
    temporary = final.with_name(f".repeat-{repeat}{suffix}")
    if final.exists() or temporary.exists():
        raise F6R2ExecutionError(f"branch path not fresh: {branch_id}")
    temporary.mkdir(parents=True)
    adapter = (
        _adapter(root, base_protocol, row)
        if adapter_factory is None
        else adapter_factory(root, base_protocol, row)
    )
    steps: list[dict[str, Any]] = []
    providers: list[dict[str, Any]] = []
    actions: list[np.ndarray] = []
    duration = int(coordinate["maximum_intervention_duration"])
    start_wall = time.perf_counter()
    terminal_reason: str | None = None
    try:
        observation = adapter.reset()
        definition = adapter.task_definition
        if definition is None or definition.identity["identity_sha256"] != EXPECTED_TASK_SHA256:
            raise F6R2ExecutionError("task definition identity drift")
        initial_closure = adapter.state_closure_hash()
        initial_observation = hashlib.sha256(stable_observation_bytes(observation)).hexdigest()
        runtime = adapter._runtime_termination_state()
        if (
            initial_closure != parent["parent_state_closure_sha256"]
            or initial_observation != parent["parent_observation_sha256"]
            or int(runtime["environment_step"]) != int(parent["parent_environment_timestep"])
        ):
            raise F6R2ExecutionError(f"reconstructed parent identity drift: row {row}")
        tracker = ObjectEvidenceTracker(objects=base_protocol["objects"], thresholds=base_protocol["stage_thresholds"])
        last_evidence, _, _ = tracker.capture(
            adapter, observation=observation, environment_timestep=int(runtime["environment_step"]),
            environment_horizon=int(runtime["environment_horizon"]), terminal_reason=None,
            last_gripper_command=None, advance_history=True,
        )
        intervention_checkpoint_metadata: dict[str, dict[str, Any]] = {}

        def execute_one(action: np.ndarray, *, phase: str, phase_step: int, isolation: Mapping[str, Any]) -> bool:
            nonlocal terminal_reason, last_evidence
            if adapter._episode_done or adapter._runtime_termination_state()["internal_done"]:
                raise F6R2ExecutionError("post-terminal action attempt")

            def observer(**values: Any) -> None:
                nonlocal last_evidence
                executed = np.asarray(values["environment_action"], dtype=np.float64)
                evidence, _, _ = tracker.capture(
                    adapter, observation=values["observation"], environment_timestep=int(values["runtime"]["environment_step"]),
                    environment_horizon=int(values["runtime"]["environment_horizon"]), terminal_reason=values["terminal_reason"],
                    last_gripper_command=float(executed[-1]), advance_history=True,
                )
                last_evidence = evidence
                actions.append(executed.copy())
                steps.append({
                    "branch_id": branch_id,
                    "branch_step_index": len(steps),
                    "phase": phase,
                    "phase_step": phase_step,
                    "environment_timestep": int(values["runtime"]["environment_step"]),
                    "environment_action": executed.tolist(),
                    "environment_action_hash": action_array_hash(executed.reshape(1, 7)),
                    "terminal_reason": values["terminal_reason"],
                    "post_step_closure_hash": adapter.state_closure_hash(),
                    "post_step_observation_hash": hashlib.sha256(stable_observation_bytes(values["observation"])).hexdigest(),
                    "evidence": {key: evidence.get(key) for key in (
                        "gripper_to_bowl_contact", "bowl_grasp_state", "bowl_vertical_displacement_from_initial",
                        "drop_slip_event", "maximum_reached_stage", "bowl_stable_on_plate_evidence",
                        "object_attributed_collision_pairs",
                    )},
                    "action_path_isolation": dict(isolation),
                })
                for checkpoint_name, checkpoint_step in (capture_intervention_checkpoints or {}).items():
                    if (
                        phase == "family_intervention"
                        and phase_step + 1 == int(checkpoint_step)
                        and checkpoint_name not in intervention_checkpoint_metadata
                    ):
                        snapshot = adapter.save_state()
                        _atomic_npz(
                            temporary / f"intervention_checkpoint_{checkpoint_name}.npz",
                            snapshot.closure.payload,
                        )
                        metadata = {
                            "schema_version": snapshot.schema_version,
                            "checkpoint_name": checkpoint_name,
                            "checkpoint_intervention_step": int(checkpoint_step),
                            "snapshot_closure_sha256": snapshot.state_hash,
                            "snapshot_observation_sha256": snapshot.observation_hash,
                            "snapshot_field_count": len(snapshot.closure.payload),
                            "environment_timestep": int(values["runtime"]["environment_step"]),
                            "last_step_closure_sha256": steps[-1]["post_step_closure_hash"],
                            "last_step_observation_sha256": steps[-1]["post_step_observation_hash"],
                        }
                        metadata["metadata_sha256"] = sha256_json(metadata)
                        intervention_checkpoint_metadata[checkpoint_name] = metadata
                        _atomic_json(
                            temporary / f"intervention_checkpoint_{checkpoint_name}_metadata.json",
                            metadata,
                        )

            result = execute_instrumented_prefix(
                adapter,
                ActionChunk(np.asarray(action, dtype=np.float64).reshape(1, 7), 1, 7, "eef_delta", identity.normalization_id),
                execution_prefix=1,
                step_observer=observer,
            )
            if result.terminated:
                terminal_reason = result.terminal_reason
            return bool(result.terminated)

        descriptor = coordinate["descriptor"]
        object_reads = graph_reads = world_reads = paired_oc_outcome_reads = 0
        node_index = stable_count = 0
        contact_seen = bool(last_evidence.get("gripper_to_bowl_contact"))
        targets: list[Mapping[str, Any]] = []
        graph: Mapping[str, Any] | None = None
        blind_actions: np.ndarray | None = None
        residual: np.ndarray | None = None
        if candidate == 0:
            targets = []
            graph = None
        elif family in FAMILIES[:2]:
            targets = list(descriptor["geometric_targets"])
            graph = graphs[str(descriptor["source_descriptor"]["source_template"])]
        elif family == FAMILIES[2]:
            oc_dir = _branch_directory(output, FAMILIES[0], row, candidate, repeat)
            if not (oc_dir / "step_rows.jsonl").is_file():
                raise F6R2ExecutionError(f"paired OC action reference missing: {branch_id}")
            oc_steps = [item for item in _jsonl(oc_dir / "step_rows.jsonl") if item["phase"] == "family_intervention"]
            directions = np.asarray(descriptor["unit_directions_translation_rotation"], dtype=np.float64)
            blind_rows = []
            for index, source in enumerate(oc_steps):
                oc_action = np.asarray(source["environment_action"], dtype=np.float64)
                action = np.zeros(7, dtype=np.float64)
                action[:3] = directions[index, 0] * np.linalg.norm(oc_action[:3])
                action[3:6] = directions[index, 1] * np.linalg.norm(oc_action[3:6])
                action[6] = oc_action[6]
                blind_rows.append(action)
            blind_actions = np.asarray(blind_rows, dtype=np.float64).reshape(-1, 7)
        else:
            slot = descriptor["frozen_protocol_slot"]
            residual = residual_profile(duration=duration, seed=int(slot["seed"]), amplitude=float(slot["amplitude"]))

        intervention_executed = 0
        residual_chunk = np.empty((0, 7), dtype=np.float64)
        residual_chunk_index = 0
        residual_decision = 0
        for index in range(duration):
            if family in FAMILIES[:2]:
                assert graph is not None
                contact_seen = contact_seen or bool(last_evidence.get("gripper_to_bowl_contact"))
                gripper = 1.0 if contact_seen else -1.0
                current = current_world_eef(adapter)
                node = targets[min(node_index, len(targets) - 1)]
                if family == FAMILIES[0]:
                    _, bowl = _world_poses(adapter)
                    target = bowl @ np.asarray(node["target_T_bowl_eef"], dtype=np.float64)
                    object_reads += 1
                    graph_reads += 1
                    isolation: dict[str, Any] = {"object_pose_read": True, "graph_target_read": True, "source_world_target_read": False}
                else:
                    target = np.asarray(node["target_T_world_eef"], dtype=np.float64)
                    world_reads += 1
                    isolation = {"object_pose_read": False, "graph_target_read": False, "source_world_target_read": True}
                translation_error, rotation_error = _target_error(current, target)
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
                    if family == FAMILIES[0]:
                        target = bowl @ np.asarray(node["target_T_bowl_eef"], dtype=np.float64)
                    else:
                        target = np.asarray(node["target_T_world_eef"], dtype=np.float64)
                action, telemetry = _controller_action(current, target, gripper=gripper, controller=controller)
                isolation = {**isolation, "node": str(node["node"]), **telemetry}
            elif family == FAMILIES[2]:
                assert blind_actions is not None
                if index >= len(blind_actions):
                    break
                action = blind_actions[index]
                isolation = {
                    "object_pose_read": False, "graph_target_read": False, "source_world_target_read": False,
                    "paired_oc_action_magnitude_read": True, "paired_oc_outcome_read": False,
                }
            else:
                assert residual is not None
                if residual_chunk_index >= len(residual_chunk):
                    request_scope = f":{request_namespace}" if request_namespace else ""
                    residual_chunk, provider = _policy_chunk(
                        adapter=adapter, client=client, identity=identity, identity_sha=identity_sha,
                        schema=schema, base_protocol=base_protocol, row=row, repeat=repeat,
                        decision=residual_decision,
                        request_prefix=f"f6-r2:{collector_commit[:12]}{request_scope}:residual-intervention:row-{row}:candidate-{candidate}:repeat-{repeat}",
                    )
                    providers.append({**provider, "phase": "residual_base_action"})
                    residual_chunk_index = 0
                    residual_decision += 1
                action = residual_chunk[residual_chunk_index].copy()
                residual_chunk_index += 1
                action[:6] = np.clip(action[:6] + residual[index], -1.0, 1.0)
                isolation = {
                    "object_pose_read": False, "graph_target_read": False, "source_world_target_read": False,
                    "old_temporal_residual": True, "residual_seed": descriptor["frozen_protocol_slot"]["seed"],
                }
            intervention_executed += 1
            if execute_one(action, phase="family_intervention", phase_step=index, isolation=isolation):
                break

        handoff_snapshot_metadata: dict[str, Any] | None = None
        if capture_handoff_snapshot:
            handoff_snapshot = adapter.save_state()
            _atomic_npz(temporary / "handoff_snapshot.npz", handoff_snapshot.closure.payload)
            handoff_snapshot_metadata = {
                "schema_version": handoff_snapshot.schema_version,
                "snapshot_closure_sha256": handoff_snapshot.state_hash,
                "snapshot_observation_sha256": handoff_snapshot.observation_hash,
                "snapshot_field_count": len(handoff_snapshot.closure.payload),
                "environment_timestep": int(adapter._runtime_termination_state()["environment_step"]),
                "intervention_steps_executed": intervention_executed,
                "last_step_closure_sha256": steps[-1]["post_step_closure_hash"] if steps else initial_closure,
                "last_step_observation_sha256": steps[-1]["post_step_observation_hash"] if steps else initial_observation,
            }
            handoff_snapshot_metadata["metadata_sha256"] = sha256_json(handoff_snapshot_metadata)
            _atomic_json(temporary / "handoff_snapshot_metadata.json", handoff_snapshot_metadata)

        continuation_start = int(adapter._runtime_termination_state()["environment_step"])
        continuation_decision = 0
        while not adapter._episode_done and not adapter._runtime_termination_state()["internal_done"] and int(adapter._runtime_termination_state()["environment_step"]) < 400:
            request_scope = f":{request_namespace}" if request_namespace else ""
            environment, provider = _policy_chunk(
                adapter=adapter, client=client, identity=identity, identity_sha=identity_sha,
                schema=schema, base_protocol=base_protocol, row=row, repeat=repeat,
                decision=continuation_decision,
                request_prefix=f"f6-r2:{collector_commit[:12]}{request_scope}:{SLUGS[family]}:row-{row}:candidate-{candidate}:repeat-{repeat}",
            )
            providers.append({**provider, "phase": "pi05_continuation"})
            runtime = adapter._runtime_termination_state()
            prefix = environment[:min(10, 400 - int(runtime["environment_step"]))]
            for offset, action in enumerate(prefix):
                if execute_one(
                    action, phase="pi05_continuation", phase_step=offset,
                    isolation={"object_pose_read": False, "graph_target_read": False, "source_world_target_read": False},
                ):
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
            "schema_version": "c3g_f6_r2_branch_summary_v1",
            "status": "COMPLETE",
            "branch_id": branch_id,
            "family_id": family,
            "canonical_row": row,
            "split": parent["split"],
            "geometry_bin": parent["geometry_bin"],
            "geometry_fingerprint": parent["geometry_fingerprint"],
            "candidate_index": candidate,
            "repeat": repeat,
            "base_evidence_reused": False,
            "simulator_reset_count": 1,
            "simulator_step_count": len(steps),
            "provider_request_count": len(providers),
            "parent_state_closure_sha256": initial_closure,
            "parent_observation_sha256": initial_observation,
            "mapping_coordinate_sha256": coordinate["coordinate_sha256"],
            "maximum_intervention_duration": duration,
            "intervention_steps_executed": intervention_executed,
            "continuation_start_timestep": continuation_start,
            "continuation_duration": int(final_runtime["environment_step"]) - continuation_start,
            "terminal_success": success,
            "termination_reason": terminal_reason,
            "final_environment_timestep": int(final_runtime["environment_step"]),
            "maximum_reached_stage": tracker_summary["maximum_reached_stage"],
            "failure_type": None if success else classify_primary_failure(tracker_summary),
            "action_sequence_hash": action_array_hash(action_values),
            "action_path_object_pose_reads": object_reads,
            "action_path_graph_target_reads": graph_reads,
            "action_path_source_world_target_reads": world_reads,
            "paired_oc_outcome_reads": paired_oc_outcome_reads,
            "post_terminal_env_step_count": int(adapter._post_terminal_step_attempts),
            "post_terminal_provider_request_count": 0,
            "service_identity_sha256": identity_sha,
            "service_identity_drift": False,
            "automatic_retry": False,
            "candidate_outcome_inspection_for_mapping": False,
            "locked_geometry_test": False,
            "collector_git_commit": collector_commit,
            "wall_time_seconds": time.perf_counter() - start_wall,
            "handoff_snapshot_captured": capture_handoff_snapshot,
            "handoff_snapshot_closure_sha256": None if handoff_snapshot_metadata is None else handoff_snapshot_metadata["snapshot_closure_sha256"],
            "handoff_snapshot_observation_sha256": None if handoff_snapshot_metadata is None else handoff_snapshot_metadata["snapshot_observation_sha256"],
            "handoff_snapshot_field_count": 0 if handoff_snapshot_metadata is None else handoff_snapshot_metadata["snapshot_field_count"],
            "intervention_checkpoints_requested": dict(capture_intervention_checkpoints or {}),
            "intervention_checkpoints_captured": sorted(intervention_checkpoint_metadata),
        }
        if summary_extras:
            summary.update(dict(summary_extras))
        _atomic_json(temporary / "branch_summary.json", summary)
        _atomic_jsonl(temporary / "step_rows.jsonl", steps)
        _atomic_jsonl(temporary / "provider_rows.jsonl", providers)
        if write_branch_launcher_artifacts:
            _atomic_bytes(
                temporary / "stdout.log",
                f"branch_complete={branch_id} terminal_success={str(success).lower()}\n".encode(),
            )
            _atomic_bytes(temporary / "stderr.log", b"")
            _atomic_json(temporary / "launcher.json", {
                "schema_version": "c3g_f7_b3_branch_launcher_v1",
                "branch_id": branch_id,
                "launcher_exit_code": 0,
                "python_runner_complete": True,
                "automatic_retry": False,
            })
        _branch_manifest(temporary, branch_id)
        final.parent.mkdir(parents=True, exist_ok=True)
        temporary.replace(final)
        return summary
    except Exception:
        if temporary.exists():
            failure = temporary.with_name(temporary.name + ".failed")
            if not failure.exists():
                temporary.replace(failure)
        raise
    finally:
        adapter.close()


def _preflight(root: Path, phase: str) -> dict[str, Any]:
    if phase not in PHASES:
        raise F6R2ExecutionError(f"unknown phase: {phase}")
    output = root / "outputs" / OUT_NAME
    protocol = _json(output / "F6_R2_PROTOCOL.json")
    manifest = _json(output / "F6_R2_OFFLINE_MANIFEST.json")
    validation = _json(output / "F6_R2_OFFLINE_INDEPENDENT_VALIDATION.json")
    if (
        protocol["status"] != "F6_R2_OFFLINE_READY_AUTHORIZED_NOT_RUN"
        or not _canonical_self_hash(protocol, "protocol_sha256")
        or not _canonical_self_hash(manifest, "manifest_sha256")
        or validation["status"] != "F6_R2_OFFLINE_INDEPENDENT_VALIDATION_PASS"
        or not validation["checks"]["all_checks_pass"]
    ):
        raise F6R2ExecutionError("offline protocol/validation is not canonical PASS")
    for name, expected in manifest["files_sha256"].items():
        if sha256_file(output / name) != expected:
            raise F6R2ExecutionError(f"offline manifest file drift: {name}")
    for name, expected in protocol["source_sha256"].items():
        if sha256_file(root / name) != expected:
            raise F6R2ExecutionError(f"frozen source drift: {name}")
    config = _json(root / "configs/external_policy_identity.json")
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    health = dict(client.health())
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    if health.get("status") != "healthy" or identity_sha != EXPECTED_SERVICE_SHA256:
        raise F6R2ExecutionError("frozen policy service health/identity drift")
    return {
        "output": output,
        "protocol": protocol,
        "parents": _json(output / "selected_parent_inventory.json")["rows"],
        "mapping": _jsonl(output / "candidate_family_mapping.jsonl"),
        "base_protocol": _json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"),
        "schema": _json(root / "F2_R2_OBSERVABILITY_SCHEMA.json"),
        "client": client,
        "identity": identity,
        "identity_sha": identity_sha,
        "health": health,
    }


def _load_preserved_branch(directory: Path) -> dict[str, Any]:
    summary = _json(directory / "branch_summary.json")
    manifest = _json(directory / "branch_manifest.json")
    if not _canonical_self_hash(manifest, "manifest_sha256") or not all(
        sha256_file(directory / name) == expected for name, expected in manifest["files_sha256"].items()
    ):
        raise F6R2ExecutionError(f"noncanonical preserved branch: {directory}")
    return summary


def run_phase(root: Path, phase: str, *, resume_exact_prefix: bool = False) -> dict[str, Any]:
    root = root.resolve()
    preflight = _preflight(root, phase)
    output = preflight["output"]
    split, family_or_none = PHASES[phase]
    families = list(FAMILIES) if family_or_none is None else [family_or_none]
    parents = [row for row in preflight["parents"] if row["split"] == split]
    mapping_by = {
        (int(row["canonical_row"]), row["family_id"], int(row["candidate_index"])): row
        for row in preflight["mapping"]
    }
    expected_count = len(parents) * len(families) * 8 * 3
    ordered_directories = [
        _branch_directory(output, family, int(parent["canonical_row"]), candidate, repeat)
        for parent in parents for family in families for candidate in range(8) for repeat in range(3)
    ]
    existing_flags = [directory.exists() for directory in ordered_directories]
    existing = [directory for directory, present in zip(ordered_directories, existing_flags) if present]
    prefix_count = 0
    while prefix_count < len(existing_flags) and existing_flags[prefix_count]:
        prefix_count += 1
    contiguous_prefix = all(not present for present in existing_flags[prefix_count:])
    if existing and not resume_exact_prefix:
        raise F6R2ExecutionError(f"phase is not fresh; automatic retry forbidden: {phase} existing={len(existing)}")
    if resume_exact_prefix and not recovery_prefix_allowed(phase, prefix_count, contiguous_prefix):
        raise F6R2ExecutionError(
            f"recovery prefix must be an explicitly authorized exact three-row Base reuse: phase={phase} prefix={prefix_count} contiguous={contiguous_prefix}"
        )
    if resume_exact_prefix and phase == "c2_world":
        failure_lock = _json(output / "F6_R2_C2_WORLD_ATTEMPT_1_FAILURE_LOCK.json")
        failed_temporary = output / "branches/world/row-31/candidate-01/.repeat-0.tmp.failed"
        if (
            failure_lock.get("status") != "F6_R2_C2_WORLD_ATTEMPT_1_ENGINEERING_FAIL_RECOVERY_NOT_AUTHORIZED"
            or sha256_file(output / "F6_R2_C2_WORLD_ATTEMPT_1_FAILURE_LOCK.json") != "be8f793242e67c5e045763154cf8dc491a262dc378544b7a048d4f4aca96cf80"
            or not failed_temporary.is_dir()
            or any(failed_temporary.iterdir())
            or not (output / "F6_R2_C2_WORLD_RECOVERY_ATTEMPT_2_LOCK.json").is_file()
        ):
            raise F6R2ExecutionError("World recovery authority/failure disposition drift")
    if phase == "c1_blind":
        oc_expected = len(parents) * 8 * 3
        oc_present = sum(
            _branch_directory(output, FAMILIES[0], int(parent["canonical_row"]), candidate, repeat).is_dir()
            for parent in parents for candidate in range(8) for repeat in range(3)
        )
        if oc_present != oc_expected:
            raise F6R2ExecutionError("C1 OC is incomplete before Blind")
    controller = _json(root / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"]
    graphs = {
        "source_template_row0": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    collector_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    started = datetime.now(timezone.utc).isoformat()
    _append_log(
        output / "F6_R2_EXECUTION.log",
        f"phase_started={phase} at={started} collector_commit={collector_commit} "
        f"recovery={str(resume_exact_prefix).lower()} preserved_prefix_rows={prefix_count}",
    )
    branches: list[dict[str, Any]] = []
    ordered_index = 0
    for parent in parents:
        row = int(parent["canonical_row"])
        for family in families:
            for candidate in range(8):
                coordinate = mapping_by[(row, family, candidate)]
                for repeat in range(3):
                    directory = ordered_directories[ordered_index]
                    if ordered_index < prefix_count:
                        summary = _load_preserved_branch(directory)
                    else:
                        summary = _run_branch(
                            root=root, output=output, family=family, parent=parent, coordinate=coordinate,
                            repeat=repeat, base_protocol=preflight["base_protocol"], schema=preflight["schema"],
                            client=preflight["client"], identity=preflight["identity"], identity_sha=preflight["identity_sha"],
                            graphs=graphs, controller=controller, collector_commit=collector_commit,
                            temporary_namespace="recovery-2" if resume_exact_prefix and phase == "c2_world" else "recovery-3" if resume_exact_prefix else "",
                        )
                    branches.append(summary)
                    if ordered_index >= prefix_count:
                        _append_log(
                            output / "F6_R2_EXECUTION.log",
                            f"branch_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} "
                            f"reused={str(summary['base_evidence_reused']).lower()} steps={summary['simulator_step_count']}",
                        )
                    ordered_index += 1
    if len(branches) != expected_count:
        raise F6R2ExecutionError(f"phase branch count drift: {len(branches)} != {expected_count}")
    _atomic_jsonl(output / f"{phase}_branch_rows.jsonl", branches)
    result = {
        "schema_version": "c3g_f6_r2_phase_completion_v1",
        "status": f"F6_R2_{phase.upper()}_COMPLETE",
        "phase": phase,
        "split": split,
        "families": families,
        "formal_branch_rows": len(branches),
        "base_reuse_rows": sum(row["base_evidence_reused"] for row in branches),
        "new_simulator_branches": sum(not row["base_evidence_reused"] for row in branches),
        "simulator_resets": sum(row["simulator_reset_count"] for row in branches),
        "simulator_steps": sum(row["simulator_step_count"] for row in branches),
        "provider_requests": sum(row["provider_request_count"] for row in branches),
        "terminal_success_branches": sum(row["terminal_success"] for row in branches),
        "automatic_retry": False,
        "recovery_from_failed_attempt": resume_exact_prefix,
        "preserved_prefix_rows": prefix_count,
        "rerun_prefix_rows": 0,
        "locked_geometry_test_branches": 0,
        "service_pid": int(preflight["health"].get("pid", -1)),
        "service_identity_sha256": preflight["identity_sha"],
        "collector_git_commit": collector_commit,
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "branch_rows_sha256": sha256_file(output / f"{phase}_branch_rows.jsonl"),
    }
    result["completion_sha256"] = sha256_json(result)
    _atomic_json(output / f"{phase}_completion.json", result)
    _append_log(output / "F6_R2_EXECUTION.log", f"phase_completed={phase} formal_rows={len(branches)} new_simulator={result['new_simulator_branches']} rerun_prefix_rows=0")
    return result


def pair_rows(branches: list[dict[str, Any]], *, parents: list[int], families: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for family in families:
        for parent in parents:
            for candidate in range(8):
                repeats = sorted(
                    (row for row in branches if row["family_id"] == family and int(row["canonical_row"]) == parent and int(row["candidate_index"]) == candidate),
                    key=lambda row: int(row["repeat"]),
                )
                exact = {
                    field: len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1
                    for field in STABLE_FIELDS
                }
                stable = len(repeats) == 3 and [int(row["repeat"]) for row in repeats] == [0, 1, 2] and all(exact.values())
                success = stable and all(row["terminal_success"] for row in repeats)
                rows.append({
                    "family_id": family,
                    "canonical_row": parent,
                    "candidate_index": candidate,
                    "repeat_count": len(repeats),
                    "exact_fields": exact,
                    "stable": stable,
                    "stable_success": success,
                    "truth": "STABLE_SUCCESS" if success else "STABLE_FAILURE" if stable else "NONDETERMINISTIC",
                })
    return rows


def family_metrics(
    family: str, pairs: list[dict[str, Any]], branches: list[dict[str, Any]], parents: list[int],
) -> dict[str, Any]:
    relevant_pairs = [row for row in pairs if row["family_id"] == family]
    relevant_branches = [row for row in branches if row["family_id"] == family]
    success_pairs = [row for row in relevant_pairs if row["stable_success"]]
    rescue = sorted({int(row["canonical_row"]) for row in success_pairs if int(row["candidate_index"]) != 0})
    oracle = sorted({int(row["canonical_row"]) for row in success_pairs})
    effective_by_parent = {
        str(parent): sum(row["stable"] for row in relevant_pairs if int(row["canonical_row"]) == parent)
        for parent in parents
    }
    return {
        "formal_branch_rows": len(relevant_branches),
        "new_simulator_branches": sum(not row["base_evidence_reused"] for row in relevant_branches),
        "stable_candidate_pairs": sum(row["stable"] for row in relevant_pairs),
        "stable_successful_pairs": len(success_pairs),
        "stable_rescue_geometries": len(rescue),
        "rescue_geometry_rows": rescue,
        "opportunity_at_8": len(rescue) / len(parents),
        "oracle_at_8": len(oracle) / len(parents),
        "oracle_geometry_rows": oracle,
        "mean_effective_k": float(np.mean(list(effective_by_parent.values()))),
        "effective_k_by_parent": effective_by_parent,
        "branch_success_rate": sum(row["terminal_success"] for row in relevant_branches) / len(relevant_branches),
        "terminal_success_branches": sum(row["terminal_success"] for row in relevant_branches),
    }


def paired_comparison(first: str, second: str, pairs: list[dict[str, Any]]) -> dict[str, Any]:
    a = {(int(row["canonical_row"]), int(row["candidate_index"])): bool(row["stable_success"]) for row in pairs if row["family_id"] == first}
    b = {(int(row["canonical_row"]), int(row["candidate_index"])): bool(row["stable_success"]) for row in pairs if row["family_id"] == second}
    keys = sorted(set(a) & set(b))
    wins = [list(key) for key in keys if a[key] and not b[key]]
    losses = [list(key) for key in keys if b[key] and not a[key]]
    ties = [list(key) for key in keys if a[key] == b[key]]
    return {
        "first_family": first,
        "second_family": second,
        "paired_coordinates": len(keys),
        "first_wins": len(wins),
        "first_losses": len(losses),
        "ties": len(ties),
        "first_only_pairs": wins,
        "second_only_pairs": losses,
    }


def aggregate_phase(root: Path, stage: str) -> dict[str, Any]:
    root = root.resolve()
    output = root / "outputs" / OUT_NAME
    protocol = _json(output / "F6_R2_PROTOCOL.json")
    parent_rows = _json(output / "selected_parent_inventory.json")["rows"]
    if stage == "c1":
        split = "discovery"
        families = [FAMILIES[0], FAMILIES[2]]
        phase_files = ["c1_oc_branch_rows.jsonl", "c1_blind_branch_rows.jsonl"]
    elif stage == "discovery":
        split = "discovery"
        families = list(FAMILIES)
        phase_files = ["c1_oc_branch_rows.jsonl", "c1_blind_branch_rows.jsonl", "c2_world_branch_rows.jsonl", "c2_residual_branch_rows.jsonl"]
    elif stage == "calibration":
        split = "calibration"
        families = list(FAMILIES)
        phase_files = ["d_calibration_branch_rows.jsonl"]
    else:
        raise F6R2ExecutionError(f"unknown aggregation stage: {stage}")
    branches = [row for name in phase_files for row in _jsonl(output / name)]
    parents = sorted(int(row["canonical_row"]) for row in parent_rows if row["split"] == split)
    pairs = pair_rows(branches, parents=parents, families=families)
    metrics = {family: family_metrics(family, pairs, branches, parents) for family in families}
    comparisons = {
        f"{first}__vs__{second}": paired_comparison(first, second, pairs)
        for index, first in enumerate(families) for second in families[index + 1:]
    }
    success_sets = {
        family: {(int(row["canonical_row"]), int(row["candidate_index"])) for row in pairs if row["family_id"] == family and row["stable_success"]}
        for family in families
    }
    unique = {
        family: [list(key) for key in sorted(values - set().union(*(other for name, other in success_sets.items() if name != family)))]
        for family, values in success_sets.items()
    }
    bins: dict[str, dict[str, Any]] = {}
    parent_bin = {int(row["canonical_row"]): row["geometry_bin"] for row in parent_rows}
    for geometry_bin in sorted(set(parent_bin[parent] for parent in parents)):
        bin_parents = [parent for parent in parents if parent_bin[parent] == geometry_bin]
        bins[geometry_bin] = {
            family: {
                "parent_count": len(bin_parents),
                "stable_rescue_geometries": len({row["canonical_row"] for row in pairs if row["family_id"] == family and row["stable_success"] and row["candidate_index"] != 0 and row["canonical_row"] in bin_parents}),
                "stable_successful_pairs": sum(row["stable_success"] and row["canonical_row"] in bin_parents for row in pairs if row["family_id"] == family),
            }
            for family in families
        }
    result = {
        "schema_version": "c3g_f6_r2_stage_aggregate_v1",
        "stage": stage,
        "split": split,
        "parents": parents,
        "families": families,
        "formal_branch_rows": len(branches),
        "pair_rows": pairs,
        "family_metrics": metrics,
        "paired_comparisons": comparisons,
        "family_only_stable_pairs": unique,
        "geometry_bin_results": bins,
        "automatic_retry": False,
        "locked_geometry_test_branches": 0,
    }
    if stage == "c1":
        oc = metrics[FAMILIES[0]]
        blind = metrics[FAMILIES[2]]
        comparison = comparisons[f"{FAMILIES[0]}__vs__{FAMILIES[2]}"]
        alternatives = {
            "oc_rescue_advantage_at_least_1": oc["stable_rescue_geometries"] >= blind["stable_rescue_geometries"] + 1,
            "oc_pair_advantage_at_least_3": oc["stable_successful_pairs"] >= blind["stable_successful_pairs"] + 3,
            "at_least_2_oc_success_blind_failure_pairs": comparison["first_wins"] >= 2,
        }
        passed = oc["stable_rescue_geometries"] >= 2 and any(alternatives.values())
        result["gate"] = {
            "minimum_oc_rescue_2_of_6": oc["stable_rescue_geometries"] >= 2,
            "alternative_checks": alternatives,
            "pass": passed,
            "status": "F6_R2_DISCOVERY_C1_PASS" if passed else "F6_R2_DISCOVERY_OC_NOT_BETTER_THAN_BLIND",
            "next": "C2_WORLD_RESIDUAL_AUTHORIZED_NOT_RUN" if passed else "STOP_BEFORE_WORLD_RESIDUAL_CALIBRATION",
        }
    result["aggregate_sha256"] = sha256_json(result)
    _atomic_json(output / f"{stage}_aggregate.json", result)
    return result
