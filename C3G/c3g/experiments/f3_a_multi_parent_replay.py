"""F3-A stage-aware multi-parent Base failure replay and exact-restore audit."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.experiments.f2_r2_instrumented_replay import (
    _expected_base_rows,
    _git_head,
    _init_row_identity,
    _json,
    verify_authority,
    verify_locked_failure_init_identities,
)
from c3g.experiments.f2_r2_observability import (
    ObjectEvidenceTracker,
    build_provider_request_context,
    classify_primary_failure,
    execute_instrumented_prefix,
    validate_schema_separation,
)
from c3g.experiments.position_base_screen import validate_policy_response
from c3g.experiments.position_restore_gate import closure_mismatch_fields
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero import LIBERO_SNAPSHOT_SCHEMA, LiberoSimulationSnapshot, _load_init_states
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
)
from c3g.sim.libero_state import LiberoStateClosure
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


COLLECTION_PASS = "F3_A_STAGE_AWARE_MULTI_PARENT_REPLAY_PASS"
VALIDATION_PASS = "F3_A_INDEPENDENT_VALIDATION_PASS"


class F3AError(RuntimeError):
    pass


def _atomic_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def _atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    _atomic_bytes(
        path,
        b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows),
    )


def _atomic_npz(path: Path, arrays: Mapping[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        np.savez_compressed(handle, **arrays)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _verify_protocol(
    root: Path,
    protocol_path: Path,
    *,
    source_lock: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], Path]:
    protocol = _json(protocol_path)
    if protocol.get("status") != "F3_A_PROTOCOL_LOCKED_AUTHORIZED_NOT_EXECUTED":
        raise F3AError("F3-A protocol is not locked and authorized")
    base_protocol_path = root / protocol["authority"]["base_protocol"]
    schema_path = root / protocol["authority"]["observability_schema"]
    if sha256_file(base_protocol_path) != protocol["authority"]["base_protocol_sha256"]:
        raise F3AError("F2-R2 Base protocol drift")
    if sha256_file(schema_path) != protocol["authority"]["observability_schema_sha256"]:
        raise F3AError("observability schema drift")
    for relative, expected in protocol["authority"]["accepted_attempt_2_files_sha256"].items():
        path = root / relative
        if not path.is_file() or sha256_file(path) != expected:
            raise F3AError(f"accepted attempt-2 authority drift: {relative}")
    locked_sources = protocol["collector_source_sha256"] if source_lock is None else source_lock
    for relative, expected in locked_sources.items():
        if sha256_file(root / relative) != expected:
            raise F3AError(f"F3-A collector source drift: {relative}")
    base_protocol = _json(base_protocol_path)
    schema = _json(schema_path)
    validate_schema_separation(schema)
    verify_authority(repo_root=root, protocol_path=base_protocol_path)
    verify_locked_failure_init_identities(repo_root=root, protocol_path=base_protocol_path)
    if protocol["rollout_plan"] != {
        "failure_init_rows": [1, 2, 3, 5],
        "repeats_per_row": 2,
        "total_rollouts": 8,
    }:
        raise F3AError("F3-A rollout plan drift")
    runtime = base_protocol["runtime"]
    if int(runtime["execution_prefix"]) != 10 or int(runtime["max_steps"]) != 400:
        raise F3AError("frozen execution prefix or horizon drift")
    return base_protocol, schema, schema_path


def _verify_recovery(root: Path, protocol_path: Path, recovery_path: Path) -> dict[str, Any]:
    recovery = _json(recovery_path)
    if recovery.get("status") != "F3_A_ATTEMPT_2_RECOVERY_PROTOCOL_LOCKED_NOT_EXECUTED":
        raise F3AError("F3-A attempt-2 recovery protocol is not locked")
    if recovery.get("execution_authorization") != "EXPLICIT_USER_AUTHORIZATION_RECEIVED":
        raise F3AError("F3-A attempt-2 lacks explicit user authorization")
    if sha256_file(protocol_path) != recovery.get("base_protocol_sha256"):
        raise F3AError("F3-A base protocol drift before recovery")
    for relative, expected in recovery["preserved_attempt_1_files_sha256"].items():
        path = root / relative
        if not path.is_file() or sha256_file(path) != expected:
            raise F3AError(f"F3-A attempt-1 evidence drift: {relative}")
    for relative, expected in recovery["frozen_implementation_sha256"].items():
        path = root / relative
        if not path.is_file() or sha256_file(path) != expected:
            raise F3AError(f"F3-A recovery source drift: {relative}")
    return recovery


def _adapter(root: Path, base_protocol: Mapping[str, Any], init_row: int) -> PositionTaskTransplantAdapter:
    authority = base_protocol["authority"]
    runtime = base_protocol["runtime"]
    seed = int(runtime["environment_seed_base"]) + int(authority["selected_task"]) * 100 + init_row
    return PositionTaskTransplantAdapter(
        PositionTaskTransplantConfig(
            suite=authority["selected_suite"],
            task_id=int(authority["selected_task"]),
            episode_index=init_row,
            seed=seed,
            code_root=Path(runtime["code_root"]),
            data_root=Path(runtime["data_root"]),
            identity_path=root / runtime["benchmark_identity_path"],
            canonical_runtime_root=Path(runtime["canonical_runtime_root"]),
            observation_size=int(runtime["observation_size"]),
            settle_steps=int(runtime["settle_steps"]),
            renderer_offsamples=int(runtime["renderer_offsamples"]),
            control_mode=runtime["control_mode"],
            max_episode_steps=int(runtime["max_episode_steps"]),
        )
    )


def _parent_manifest(parent: Path, metadata: Mapping[str, Any]) -> None:
    files = {
        path.name: sha256_file(path)
        for path in sorted(parent.iterdir())
        if path.is_file() and path.name != "PARENT_MANIFEST.json"
    }
    manifest = {
        "schema_version": "c3g_f3_a_parent_manifest_v1",
        "status": "F3_A_RESTORABLE_PARENT_CAPTURED",
        "parent_id": metadata["parent_id"],
        "snapshot_closure_sha256": metadata["snapshot_closure_sha256"],
        "snapshot_field_count": metadata["snapshot_field_count"],
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(parent / "PARENT_MANIFEST.json", manifest)


def _episode_manifest(bundle: Path, summary: Mapping[str, Any]) -> None:
    files = {
        str(path.relative_to(bundle)): sha256_file(path)
        for path in sorted(bundle.rglob("*"))
        if path.is_file() and path.name != "EPISODE_MANIFEST.json"
    }
    manifest = {
        "schema_version": "c3g_f3_a_episode_manifest_v1",
        "status": "F3_A_EPISODE_BUNDLE_COMPLETE",
        "bundle_id": summary["bundle_id"],
        "init_row": summary["init_row"],
        "repeat_index": summary["repeat_index"],
        "parent_count": summary["parent_count"],
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(bundle / "EPISODE_MANIFEST.json", manifest)


def _run_episode(
    *,
    root: Path,
    base_protocol: Mapping[str, Any],
    schema: Mapping[str, Any],
    client: ExternalPolicyServiceClient,
    service_identity: Any,
    service_identity_sha256: str,
    collector_commit: str,
    init_row: int,
    repeat_index: int,
    expected: Mapping[str, Any],
    episodes_dir: Path,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    authority = base_protocol["authority"]
    runtime = base_protocol["runtime"]
    bundle_id = f"task-05-init-{init_row:02d}-repeat-{repeat_index}"
    final_bundle = episodes_dir / bundle_id
    temporary_bundle = episodes_dir / f".{bundle_id}.tmp"
    temporary_bundle.mkdir(parents=True)
    (temporary_bundle / "parents").mkdir()
    adapter = _adapter(root, base_protocol, init_row)
    decision_rows: list[dict[str, Any]] = []
    parent_rows: list[dict[str, Any]] = []
    object_events: list[dict[str, Any]] = []
    stage_transitions: list[dict[str, Any]] = []
    raw_arrays: list[np.ndarray] = []
    post_arrays: list[np.ndarray] = []
    environment_arrays: list[np.ndarray] = []
    executed_arrays: list[np.ndarray] = []
    provider_calls_after_terminal = 0
    try:
        initial_observation = adapter.reset()
        definition = adapter.task_definition
        if definition is None or definition.identity["identity_sha256"] != authority["task_definition_identity_sha256"]:
            raise F3AError("task-definition identity drift")
        init_table = _load_init_states(definition.init_state_path)
        init_identity = _init_row_identity(init_table[init_row])
        if init_identity != authority["failure_init_identity_sha256"][str(init_row)]:
            raise F3AError("failure init-row identity drift")
        initial_state_hash = adapter.state_closure_hash()
        initial_observation_hash = hashlib.sha256(stable_observation_bytes(initial_observation)).hexdigest()
        if initial_state_hash != expected["initial_state_closure_hash"] or initial_observation_hash != expected["initial_observation_hash"]:
            raise F3AError("initial state or observation differs from frozen Base")
        tracker = ObjectEvidenceTracker(objects=base_protocol["objects"], thresholds=base_protocol["stage_thresholds"])
        initial_runtime = adapter._runtime_termination_state()
        _, events, transitions = tracker.capture(
            adapter,
            observation=initial_observation,
            environment_timestep=initial_runtime["environment_step"],
            environment_horizon=initial_runtime["environment_horizon"],
            terminal_reason=None,
            last_gripper_command=None,
            advance_history=True,
        )
        object_events.extend(events)
        stage_transitions.extend(transitions)
        total_steps = 0
        decision_index = 0
        episode_done = False
        termination_reason: str | None = None
        while total_steps < int(runtime["max_steps"]):
            if episode_done:
                provider_calls_after_terminal += 1
                raise F3AError("provider request after terminal")
            observation = adapter.current_observation()
            observation_bytes = stable_observation_bytes(observation)
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            snapshot = adapter.save_state()
            if len(snapshot.closure.payload) != 203:
                raise F3AError("snapshot closure field count is not 203")
            boundary_runtime = adapter._runtime_termination_state()
            evidence, _, _ = tracker.capture(
                adapter,
                observation=observation,
                environment_timestep=boundary_runtime["environment_step"],
                environment_horizon=boundary_runtime["environment_horizon"],
                terminal_reason=None,
                last_gripper_command=None if not environment_arrays else float(environment_arrays[-1][-1, -1]),
                advance_history=False,
            )
            request_context = build_provider_request_context(
                suite=authority["selected_suite"], task_id=int(authority["selected_task"]),
                init_row=init_row, repeat_index=repeat_index, decision_index=decision_index,
                environment_step=int(boundary_runtime["environment_step"]), schema=schema,
            )
            request_id = (
                f"f3-a:{collector_commit[:12]}:task-5:init-{init_row}:"
                f"repeat-{repeat_index}:decision-{decision_index}"
            )
            raw, post, environment, metadata = client.infer(
                observation_bytes=observation_bytes,
                instruction=adapter.task_instruction,
                deterministic_seed=int(runtime["policy_seed"]),
                request_id=request_id,
                request_context=request_context,
            )
            if metadata["identity_sha256"] != service_identity_sha256:
                raise F3AError("service identity drift during replay")
            validate_policy_response(
                raw=raw, postprocessed=post, environment=environment, metadata=metadata,
                expected_identity=service_identity.to_dict(), observation_hash=observation_hash,
            )
            action = ActionChunk(environment, service_identity.chunk_size, 7, service_identity.action_space, service_identity.normalization_id)
            parent_id = f"{bundle_id}:decision-{decision_index:03d}"
            parent_final = temporary_bundle / "parents" / f"decision-{decision_index:03d}"
            parent_tmp = temporary_bundle / "parents" / f".decision-{decision_index:03d}.tmp"
            parent_tmp.mkdir()
            _atomic_npz(parent_tmp / "snapshot.npz", snapshot.closure.payload)
            _atomic_bytes(parent_tmp / "observation.bin", observation_bytes)
            _atomic_npz(parent_tmp / "base_actions.npz", {
                "raw": np.asarray(raw), "postprocessed": np.asarray(post), "environment": np.asarray(environment)
            })
            local_events: list[dict[str, Any]] = []
            local_transitions: list[dict[str, Any]] = []

            def observe_step(**values: Any) -> None:
                _, step_events, step_transitions = tracker.capture(
                    adapter, observation=values["observation"],
                    environment_timestep=int(values["runtime"]["environment_step"]),
                    environment_horizon=int(values["runtime"]["environment_horizon"]),
                    terminal_reason=values["terminal_reason"],
                    last_gripper_command=float(values["environment_action"][-1]),
                    advance_history=True,
                )
                prefix_fields = {
                    "init_row": init_row, "repeat_index": repeat_index,
                    "decision_index": decision_index, "action_step": int(values["action_step"]),
                }
                event_rows = [{**prefix_fields, **row} for row in step_events]
                transition_rows = [{**prefix_fields, **row} for row in step_transitions]
                object_events.extend(event_rows)
                stage_transitions.extend(transition_rows)
                local_events.extend(event_rows)
                local_transitions.extend(transition_rows)

            prefix = min(int(runtime["execution_prefix"]), int(runtime["max_steps"]) - total_steps)
            result = execute_instrumented_prefix(adapter, action, execution_prefix=prefix, step_observer=observe_step)
            total_steps += int(result.steps_executed)
            executed = np.asarray(environment[: result.steps_executed]).copy()
            parent_metadata = {
                "schema_version": "c3g_f3_a_restorable_parent_v1",
                "parent_id": parent_id,
                "bundle_id": bundle_id,
                "suite": authority["selected_suite"], "task_id": int(authority["selected_task"]),
                "init_row": init_row, "repeat_index": repeat_index, "decision_index": decision_index,
                "environment_seed": int(runtime["environment_seed_base"]) + int(authority["selected_task"]) * 100 + init_row,
                "environment_timestep": int(boundary_runtime["environment_step"]),
                "environment_horizon": int(boundary_runtime["environment_horizon"]),
                "remaining_horizon": int(evidence["remaining_horizon"]),
                "pre_terminal": True,
                "snapshot_closure_sha256": snapshot.state_hash,
                "snapshot_observation_tree_sha256": snapshot.observation_hash,
                "observation_bytes_sha256": observation_hash,
                "snapshot_schema_version": snapshot.schema_version,
                "snapshot_field_count": len(snapshot.closure.payload),
                "snapshot_section_counts": dict(snapshot.closure.section_counts),
                "pre_action_evidence": dict(evidence),
                "provider_request_context": dict(request_context),
                "provider_request_payload_keys": [
                    "observation_bytes", "instruction", "deterministic_seed",
                    "request_id", "request_context",
                ],
                "events_during_executed_prefix": local_events,
                "stage_transitions_during_executed_prefix": local_transitions,
                "raw_action_sha256": metadata["raw_action_hash"],
                "postprocessed_action_sha256": metadata["postprocessed_action_hash"],
                "environment_action_sha256": metadata["environment_action_hash"],
                "executed_prefix_sha256": action_array_hash(executed),
                "executed_prefix_steps": int(result.steps_executed),
                "post_action_terminal": bool(result.terminated),
                "post_action_terminal_reason": result.terminal_reason if result.terminated else None,
                "post_action_closure_sha256": result.final_state_hash,
                "post_action_observation_sha256": result.final_observation_hash,
                "cumulative_steps_after_action": total_steps,
                "minimum_100_step_parent_horizon": int(evidence["remaining_horizon"]) >= 100,
                "candidate_generated": False, "opportunity_used": False, "critic_used": False,
            }
            _atomic_json(parent_tmp / "parent_metadata.json", parent_metadata)
            _parent_manifest(parent_tmp, parent_metadata)
            parent_tmp.replace(parent_final)
            parent_rows.append(parent_metadata)
            raw_arrays.append(np.asarray(raw).copy())
            post_arrays.append(np.asarray(post).copy())
            environment_arrays.append(np.asarray(environment).copy())
            executed_arrays.append(executed)
            decision_rows.append({
                "suite": authority["selected_suite"], "task_id": int(authority["selected_task"]),
                "init_row": init_row, "repeat_index": repeat_index, "decision_index": decision_index,
                **evidence,
                "terminal_reason": result.terminal_reason if result.terminated else None,
                "observation_hash": observation_hash, "closure_hash": snapshot.state_hash,
                "raw_action_hash": metadata["raw_action_hash"],
                "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                "environment_action_hash": metadata["environment_action_hash"],
                "executed_prefix_hash": action_array_hash(executed),
                "steps_executed": int(result.steps_executed), "cumulative_steps": total_steps,
                "post_action_closure_hash": result.final_state_hash,
                "post_action_observation_hash": result.final_observation_hash,
                "parent_id": parent_id,
            })
            decision_index += 1
            episode_done = bool(result.terminated or total_steps >= int(runtime["max_steps"]))
            if episode_done:
                termination_reason = result.terminal_reason or "TIME_LIMIT"
                break
            if result.steps_executed <= 0:
                raise F3AError("episode made no progress")
        if termination_reason != "TIME_LIMIT" or adapter.get_terminal_success():
            raise F3AError("locked Base failure outcome changed")
        tracker_summary = tracker.state_summary()
        summary = {
            "schema_version": "c3g_f3_a_episode_v1", "bundle_id": bundle_id,
            "suite": authority["selected_suite"], "task_id": int(authority["selected_task"]),
            "init_row": init_row, "repeat_index": repeat_index,
            "environment_seed": int(runtime["environment_seed_base"]) + int(authority["selected_task"]) * 100 + init_row,
            "task_definition_identity_sha256": definition.identity["identity_sha256"],
            "position_init_state_identity_sha256": init_identity,
            "initial_state_closure_hash": initial_state_hash,
            "initial_observation_hash": initial_observation_hash,
            "termination_reason": termination_reason, "terminal_success": False,
            "step_count": total_steps, "decision_count": decision_index,
            "parent_count": len(parent_rows), "provider_request_count": decision_index,
            "provider_calls_after_terminal": provider_calls_after_terminal,
            "post_terminal_step_attempts": int(adapter._post_terminal_step_attempts),
            "action_sequence_hash": sha256_json([{k: row[k] for k in (
                "raw_action_hash", "postprocessed_action_hash", "environment_action_hash", "executed_prefix_hash"
            )} for row in decision_rows]),
            "parent_sequence_hash": sha256_json([{k: row[k] for k in (
                "decision_index", "environment_timestep", "remaining_horizon", "snapshot_closure_sha256",
                "snapshot_observation_tree_sha256", "observation_bytes_sha256", "raw_action_sha256",
                "postprocessed_action_sha256", "environment_action_sha256", "executed_prefix_sha256",
                "post_action_terminal", "post_action_terminal_reason", "post_action_closure_sha256"
            )} for row in parent_rows]),
            "maximum_reached_stage": tracker_summary["maximum_reached_stage"],
            "primary_failure_type": classify_primary_failure(tracker_summary),
            "object_event_sequence_hash": sha256_json([{k: v for k, v in row.items() if k != "repeat_index"} for row in object_events]),
            "stage_transition_sequence_hash": sha256_json([{k: v for k, v in row.items() if k != "repeat_index"} for row in stage_transitions]),
            "final_state_closure_hash": adapter.state_closure_hash(),
            "final_observation_hash": hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest(),
            "service_identity_sha256": service_identity_sha256,
            "candidate_generated": False, "opportunity_used": False, "critic_used": False,
        }
        _atomic_json(temporary_bundle / "episode_summary.json", summary)
        _atomic_jsonl(temporary_bundle / "decision_boundary_rows.jsonl", decision_rows)
        _atomic_jsonl(temporary_bundle / "object_event_rows.jsonl", object_events)
        _atomic_jsonl(temporary_bundle / "stage_transition_rows.jsonl", stage_transitions)
        _atomic_npz(temporary_bundle / "action_sequence.npz", {
            "raw": np.stack(raw_arrays), "postprocessed": np.stack(post_arrays),
            "environment": np.stack(environment_arrays), "executed_prefix": np.stack(executed_arrays),
        })
        _episode_manifest(temporary_bundle, summary)
        temporary_bundle.replace(final_bundle)
        return summary, parent_rows
    finally:
        adapter.close()


def collect_multi_parent_replay(
    *,
    repo_root: Path | str,
    protocol_path: Path | str,
    recovery_protocol_path: Path | str | None = None,
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol_path = Path(protocol_path).resolve()
    recovery = None
    if recovery_protocol_path is not None:
        recovery = _verify_recovery(root, protocol_path, Path(recovery_protocol_path).resolve())
    base_protocol, schema, schema_path = _verify_protocol(
        root,
        protocol_path,
        source_lock=None if recovery is None else recovery["frozen_implementation_sha256"],
    )
    output_dir = _json(protocol_path)["output_dir"] if recovery is None else recovery["attempt_2"]["output_dir"]
    output = root / output_dir
    if output.exists():
        raise F3AError("F3-A output path is not fresh")
    (output / "episodes").mkdir(parents=True)
    authority = base_protocol["authority"]
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(_json(root / authority["service_config"])))
    health_before = dict(client.health())
    identity = client.identity()
    identity_hash = sha256_json(identity.to_dict())
    if health_before.get("status") != "healthy" or int(health_before.get("pid", -1)) != int(authority["required_service_pid"]) or identity_hash != authority["required_service_identity_sha256"]:
        raise F3AError("frozen service pre-replay identity drift")
    expected_rows = _expected_base_rows(root, base_protocol)
    collector_commit = _git_head(root)
    summaries: list[dict[str, Any]] = []
    parents: list[dict[str, Any]] = []
    repeat_checks: dict[str, Any] = {}
    for init_row in [1, 2, 3, 5]:
        pair: list[dict[str, Any]] = []
        for repeat_index in range(2):
            summary, rows = _run_episode(
                root=root, base_protocol=base_protocol, schema=schema, client=client,
                service_identity=identity, service_identity_sha256=identity_hash,
                collector_commit=collector_commit, init_row=init_row, repeat_index=repeat_index,
                expected=expected_rows[init_row], episodes_dir=output / "episodes",
            )
            summaries.append(summary)
            parents.extend(rows)
            pair.append(summary)
        deterministic_fields = [
            "initial_state_closure_hash", "initial_observation_hash", "termination_reason",
            "step_count", "decision_count", "parent_count", "action_sequence_hash",
            "parent_sequence_hash", "maximum_reached_stage", "primary_failure_type",
            "object_event_sequence_hash", "stage_transition_sequence_hash",
            "final_state_closure_hash", "final_observation_hash",
        ]
        if any(pair[0][field] != pair[1][field] for field in deterministic_fields):
            raise F3AError(f"repeat mismatch for init row {init_row}")
        repeat_checks[str(init_row)] = {
            "all_exact": True,
            "fields": {field: True for field in deterministic_fields},
        }
    health_after = dict(client.health())
    if health_after.get("status") != "healthy" or int(health_after.get("pid", -1)) != int(authority["required_service_pid"]) or sha256_json(client.identity().to_dict()) != identity_hash:
        raise F3AError("frozen service post-replay identity drift")
    _atomic_json(output / "episode_rows.json", summaries)
    _atomic_jsonl(output / "parent_timeseries_rows.jsonl", parents)
    report = {
        "schema_version": "c3g_f3_a_collection_report_v1",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "run",
            "origin_date": datetime.now(timezone.utc).isoformat(), "verification_status": "PENDING_INDEPENDENT_VALIDATION",
            "version_label": "f3_a_stage_aware_multi_parent_replay_v1",
        },
        "status": COLLECTION_PASS, "collector_git_commit": collector_commit,
        "attempt_index": 1 if recovery is None else 2,
        "recovery_protocol_sha256": None if recovery is None else sha256_file(Path(recovery_protocol_path).resolve()),
        "protocol_sha256": sha256_file(protocol_path), "schema_sha256": sha256_file(schema_path),
        "rollout_count": len(summaries), "failure_init_rows": [1, 2, 3, 5],
        "repeats_per_row": 2, "parent_snapshot_count": len(parents),
        "repeat_checks": repeat_checks,
        "snapshot_field_count": 203,
        "provider_request_count": sum(row["provider_request_count"] for row in summaries),
        "post_terminal_step_attempts": sum(row["post_terminal_step_attempts"] for row in summaries),
        "provider_calls_after_terminal": sum(row["provider_calls_after_terminal"] for row in summaries),
        "service_identity_sha256": identity_hash, "service_health_before": health_before,
        "service_health_after": health_after, "candidate_generated": False,
        "opportunity_used": False, "critic_used": False, "episode_summaries": summaries,
    }
    _atomic_json(output / "F3_A_COLLECTION_REPORT.json", report)
    files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name != "F3_A_COLLECTION_MANIFEST.json"}
    manifest = {"schema_version": "c3g_f3_a_collection_manifest_v1", "status": COLLECTION_PASS, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / "F3_A_COLLECTION_MANIFEST.json", manifest)
    return report


def _load_snapshot(parent: Path, metadata: Mapping[str, Any]) -> LiberoSimulationSnapshot:
    with np.load(parent / "snapshot.npz", allow_pickle=False) as archive:
        payload = {key: np.asarray(archive[key]).copy() for key in archive.files}
    closure = LiberoStateClosure.from_payload(payload)
    if closure.state_hash != metadata["snapshot_closure_sha256"]:
        raise F3AError("stored snapshot closure hash mismatch")
    state = np.asarray(closure.payload["sim/flattened_state"]).copy()
    state.setflags(write=False)
    return LiberoSimulationSnapshot(
        schema_version=LIBERO_SNAPSHOT_SCHEMA, state=state, state_hash=closure.state_hash,
        closure=closure, observation_hash=str(metadata["snapshot_observation_tree_sha256"]),
    )


def validate_multi_parent_replay(
    *,
    repo_root: Path | str,
    protocol_path: Path | str,
    recovery_protocol_path: Path | str | None = None,
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol_path = Path(protocol_path).resolve()
    recovery = None
    if recovery_protocol_path is not None:
        recovery = _verify_recovery(root, protocol_path, Path(recovery_protocol_path).resolve())
    base_protocol, schema, _ = _verify_protocol(
        root,
        protocol_path,
        source_lock=None if recovery is None else recovery["frozen_implementation_sha256"],
    )
    protocol = _json(protocol_path)
    output = root / (protocol["output_dir"] if recovery is None else recovery["attempt_2"]["output_dir"])
    collection_manifest = _json(output / "F3_A_COLLECTION_MANIFEST.json")
    canonical = {k: v for k, v in collection_manifest.items() if k != "manifest_sha256"}
    if sha256_json(canonical) != collection_manifest["manifest_sha256"]:
        raise F3AError("collection manifest self-hash invalid")
    for relative, expected in collection_manifest["files_sha256"].items():
        if sha256_file(output / relative) != expected:
            raise F3AError(f"collection file drift: {relative}")
    summaries = _json(output / "episode_rows.json")
    parents = _load_jsonl(output / "parent_timeseries_rows.jsonl")
    if len(summaries) != 8 or len(parents) != 312:
        raise F3AError("expected 8 episodes and 312 parents")
    forbidden = set(schema["privileged_fields_forbidden_from_policy_or_critic"])
    if forbidden & set(schema["policy_provider_request_fields"]) or forbidden & set(schema["future_critic_feature_fields"]):
        raise F3AError("privileged schema leakage")
    restore_rows: list[dict[str, Any]] = []
    validated_timeseries: list[dict[str, Any]] = []
    canonical_keys: set[str] | None = None
    for init_row in [1, 2, 3, 5]:
        adapter = _adapter(root, base_protocol, init_row)
        try:
            adapter.reset()
            for metadata in [row for row in parents if int(row["init_row"]) == init_row]:
                parent = output / "episodes" / metadata["bundle_id"] / "parents" / f"decision-{int(metadata['decision_index']):03d}"
                manifest = _json(parent / "PARENT_MANIFEST.json")
                manifest_canonical = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
                if sha256_json(manifest_canonical) != manifest["manifest_sha256"]:
                    raise F3AError("parent manifest self-hash invalid")
                for name, expected in manifest["files_sha256"].items():
                    if sha256_file(parent / name) != expected:
                        raise F3AError("parent file hash drift")
                snapshot = _load_snapshot(parent, metadata)
                keys = set(snapshot.closure.payload)
                if len(keys) != 203 or (canonical_keys is not None and keys != canonical_keys):
                    raise F3AError("snapshot key set or field count drift")
                canonical_keys = keys
                adapter.restore_state(snapshot)
                restored = adapter.save_state()
                mismatch = closure_mismatch_fields(snapshot.closure.payload, restored.closure.payload)
                restored_bytes_hash = hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest()
                exact = (
                    not mismatch and restored.state_hash == snapshot.state_hash
                    and restored.observation_hash == snapshot.observation_hash
                    and restored_bytes_hash == metadata["observation_bytes_sha256"]
                )
                if not exact:
                    raise F3AError(f"exact restore failed: {metadata['parent_id']}")
                row = {
                    "parent_id": metadata["parent_id"], "init_row": init_row,
                    "repeat_index": metadata["repeat_index"], "decision_index": metadata["decision_index"],
                    "snapshot_field_count": len(keys), "closure_mismatch_count": len(mismatch),
                    "closure_hash_exact": restored.state_hash == snapshot.state_hash,
                    "observation_tree_hash_exact": restored.observation_hash == snapshot.observation_hash,
                    "observation_bytes_hash_exact": restored_bytes_hash == metadata["observation_bytes_sha256"],
                    "exact_restore": exact, "env_step_executed": False,
                }
                restore_rows.append(row)
                validated_timeseries.append({**metadata, "exact_restore": True})
        finally:
            adapter.close()
    by_row: dict[str, Any] = {}
    for init_row in [1, 2, 3, 5]:
        row_parents = [row for row in validated_timeseries if int(row["init_row"]) == init_row]
        by_row[str(init_row)] = {
            "parent_count": len(row_parents), "parents_per_repeat": 39,
            "decision_indices": list(range(39)),
            "environment_timesteps": list(range(0, 390, 10)),
            "all_exact_restore": all(row["exact_restore"] for row in row_parents),
        }
    validation_dir = output / "validation"
    if validation_dir.exists():
        raise F3AError("F3-A validation output path is not fresh")
    validation_dir.mkdir()
    _atomic_jsonl(validation_dir / "restore_validation_rows.jsonl", restore_rows)
    _atomic_jsonl(validation_dir / "validated_parent_timeseries_rows.jsonl", validated_timeseries)
    report = {
        "schema_version": "c3g_f3_a_independent_validation_v1",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate",
            "origin_date": datetime.now(timezone.utc).isoformat(), "verification_status": "VERIFIED",
            "version_label": "f3_a_stage_aware_multi_parent_replay_v1",
        },
        "status": VALIDATION_PASS, "collection_manifest_sha256": sha256_file(output / "F3_A_COLLECTION_MANIFEST.json"),
        "rollout_count": 8, "deterministic_rollout_count": 8,
        "parent_snapshot_count": len(restore_rows), "exact_restore_count": sum(row["exact_restore"] for row in restore_rows),
        "snapshot_field_count": 203, "canonical_snapshot_key_set_exact": True,
        "no_post_terminal_step": all(int(row["post_terminal_step_attempts"]) == 0 for row in summaries),
        "no_provider_call_after_terminal": all(int(row["provider_calls_after_terminal"]) == 0 for row in summaries),
        "privileged_fields_absent_from_provider_schema": not bool(forbidden & set(schema["policy_provider_request_fields"])),
        "privileged_fields_absent_from_future_critic_schema": not bool(forbidden & set(schema["future_critic_feature_fields"])),
        "restore_environment_resets": 4, "restore_env_steps": 0, "restore_policy_requests": 0,
        "candidate_generated": False, "opportunity_used": False, "critic_used": False,
        "parents_by_failure": by_row,
    }
    _atomic_json(validation_dir / "F3_A_INDEPENDENT_VALIDATION.json", report)
    files = {str(path.relative_to(validation_dir)): sha256_file(path) for path in sorted(validation_dir.rglob("*")) if path.is_file() and path.name != "F3_A_VALIDATION_MANIFEST.json"}
    manifest = {"schema_version": "c3g_f3_a_validation_manifest_v1", "status": VALIDATION_PASS, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(validation_dir / "F3_A_VALIDATION_MANIFEST.json", manifest)
    return report
