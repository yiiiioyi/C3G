"""F2-R2 authority lock and deterministic instrumented Base failure replay."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import (
    action_array_hash,
    stable_observation_bytes,
)
from c3g.experiments.f2_r2_observability import (
    F2R2ObservabilityError,
    ObjectEvidenceTracker,
    build_provider_request_context,
    classify_primary_failure,
    execute_instrumented_prefix,
    parent_is_eligible,
    validate_episode_bundle,
    validate_schema_separation,
    write_episode_bundle,
)
from c3g.experiments.position_base_screen import validate_policy_response
from c3g.experiments.position_restore_gate import array_identity_hash
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.sim.libero import _load_init_states
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
    load_position_task_definition,
)
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


LOCK_PASS = "F2_R2_T0_EVIDENCE_LOCK_PASS"
REPLAY_PASS = "F2_R2_INSTRUMENTED_BASE_REPLAY_PASS"


class F2R2ReplayError(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _http_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5.0) as response:
        return response.read()


def _atomic_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(
        path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    )


def _atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    _atomic_bytes(
        path,
        b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows),
    )


def _git_head(root: Path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def _verify_input_hashes(root: Path, protocol: Mapping[str, Any]) -> None:
    authority = protocol["authority"]
    for path_key, hash_key in (
        ("base_report", "base_report_sha256"),
        ("base_manifest", "base_manifest_file_sha256"),
        ("base_route", "base_route_sha256"),
        ("f2_t5_report", "f2_t5_report_sha256"),
        ("f2_t5_validation", "f2_t5_validation_sha256"),
        ("f2_t5_route", "f2_t5_route_sha256"),
        ("canonical_restore_report", "canonical_restore_report_sha256"),
        ("policy_contract_report", "policy_contract_report_sha256"),
        ("service_config", "service_config_sha256"),
    ):
        if sha256_file(root / authority[path_key]) != authority[hash_key]:
            raise F2R2ReplayError(f"authority hash drift: {path_key}")
    commit = subprocess.run(
        ["git", "cat-file", "-e", f"{authority['termination_patch_commit']}^{{commit}}"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if commit.returncode != 0:
        raise F2R2ReplayError("termination patch commit unavailable")


def verify_authority(
    *, repo_root: Path | str, protocol_path: Path | str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol_path = Path(protocol_path).resolve()
    protocol = _json(protocol_path)
    if protocol.get("status") != "F2_R2_PROTOCOL_LOCKED_NOT_EXECUTED":
        raise F2R2ReplayError("F2-R2 protocol is not locked")
    _verify_input_hashes(root, protocol)
    authority = protocol["authority"]
    manifest_path = root / authority["base_manifest"]
    manifest = _json(manifest_path)
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if (
        sha256_json(canonical) != authority["base_manifest_canonical_sha256"]
        or manifest.get("manifest_sha256")
        != authority["base_manifest_canonical_sha256"]
    ):
        raise F2R2ReplayError("formal Base manifest canonical hash drift")
    output = manifest_path.parent
    for relative, expected in manifest["files_sha256"].items():
        if sha256_file(output / relative) != expected:
            raise F2R2ReplayError(f"formal Base output hash drift: {relative}")
    episode_bundles = []
    for relative in sorted(manifest["files_sha256"]):
        if not relative.endswith("/EPISODE_MANIFEST.json"):
            continue
        episode_manifest = _json(output / relative)
        episode_canonical = {
            key: value
            for key, value in episode_manifest.items()
            if key != "manifest_sha256"
        }
        if sha256_json(episode_canonical) != episode_manifest.get("manifest_sha256"):
            raise F2R2ReplayError(f"Base episode manifest invalid: {relative}")
        episode_bundles.append(
            {
                "path": relative,
                "suite": episode_manifest["suite"],
                "task_id": int(episode_manifest["task_id"]),
                "init_row": int(episode_manifest["episode_index"]),
                "manifest_sha256": episode_manifest["manifest_sha256"],
            }
        )
    if len(episode_bundles) != 72:
        raise F2R2ReplayError("Base episode bundle count is not 72")
    base_report = _json(root / authority["base_report"])
    selected = base_report["selected_primary_task"]
    base_route = _json(root / authority["base_route"])
    f2_t5 = _json(root / authority["f2_t5_report"])
    if (
        selected["suite"] != authority["selected_suite"]
        or int(selected["task_id"]) != int(authority["selected_task"])
        or selected["task_definition_identity_sha256"]
        != authority["task_definition_identity_sha256"]
        or base_route.get("primary_task_status") != "PRIMARY_TASK_SELECTED"
        or f2_t5.get("status") != "PIPELINE_BLOCKED_INSUFFICIENT_FAILURE_EVIDENCE"
    ):
        raise F2R2ReplayError("selected task authority drift")
    rows = _jsonl(output / "base_rollouts.jsonl")
    failures = sorted(
        int(row["episode_index"])
        for row in rows
        if row["suite"] == authority["selected_suite"]
        and int(row["task_id"]) == int(authority["selected_task"])
        and not bool(row["terminal_success"])
    )
    if failures != authority["failure_init_rows"]:
        raise F2R2ReplayError("selected Base failure init rows drift")
    service_config = _json(root / authority["service_config"])
    base_url = str(service_config["base_url"]).rstrip("/")
    health_raw = _http_bytes(base_url + str(service_config["health_path"]))
    identity_raw = _http_bytes(base_url + str(service_config["identity_path"]))
    health = json.loads(health_raw)
    identity_hash = hashlib.sha256(identity_raw).hexdigest()
    if (
        health.get("status") != "healthy"
        or health.get("policy_loaded") is not True
        or int(health.get("pid", -1)) != int(authority["required_service_pid"])
        or identity_hash != authority["required_service_identity_sha256"]
    ):
        raise F2R2ReplayError("frozen service identity drift")
    return {
        "schema_version": "c3g_f2_r2_t0_evidence_lock_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": LOCK_PASS,
        "protocol_sha256": sha256_file(protocol_path),
        "old_evidence_hashes_exact": True,
        "episode_bundle_count": len(episode_bundles),
        "episode_bundles": episode_bundles,
        "service_health": health,
        "service_identity_sha256": identity_hash,
        "service_identity_exact": True,
        "selected_task_unchanged": True,
        "failure_init_rows": failures,
        "simulation_executed": False,
        "policy_inference_requested": False,
        "candidate_generated": False,
    }


def write_t0_lock(
    *, repo_root: Path | str, protocol_path: Path | str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol = _json(Path(protocol_path).resolve())
    result = verify_authority(repo_root=root, protocol_path=protocol_path)
    output = root / protocol["output_dir"] / "t0"
    if output.exists():
        raise F2R2ReplayError("F2-R2 T0 output path is not fresh")
    output.mkdir(parents=True)
    _atomic_json(output / "F2_R2_T0_EVIDENCE_LOCK.json", result)
    manifest = {
        "schema_version": "c3g_f2_r2_t0_manifest_v1",
        "status": LOCK_PASS,
        "files_sha256": {
            "F2_R2_T0_EVIDENCE_LOCK.json": sha256_file(
                output / "F2_R2_T0_EVIDENCE_LOCK.json"
            )
        },
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / "F2_R2_T0_MANIFEST.json", manifest)
    return result


def _init_row_identity(array: np.ndarray) -> str:
    """Use the canonical Position identity algorithm without reimplementation."""

    return array_identity_hash(array)


def verify_init_identity_rows(
    init_table: np.ndarray,
    *,
    failure_init_rows: list[int],
    expected_sha256: Mapping[str, str],
) -> dict[str, str]:
    """Recompute every locked failure-row identity before any environment reset."""

    table = np.asarray(init_table)
    if table.ndim != 2 or not np.isfinite(table).all():
        raise F2R2ReplayError("Position init-state table is invalid")
    rows = [int(value) for value in failure_init_rows]
    if rows != [1, 2, 3, 5] or sorted(expected_sha256) != [str(row) for row in rows]:
        raise F2R2ReplayError("locked failure init-row set drift")
    result: dict[str, str] = {}
    for row in rows:
        if row < 0 or row >= table.shape[0]:
            raise F2R2ReplayError("locked failure init row is out of range")
        identity = _init_row_identity(table[row])
        if identity != expected_sha256[str(row)]:
            raise F2R2ReplayError(f"failure init-row {row} identity drift")
        result[str(row)] = identity
    return result


def verify_locked_failure_init_identities(
    *, repo_root: Path | str, protocol_path: Path | str
) -> dict[str, Any]:
    """Offline task-definition and four-row identity gate; never creates a simulator."""

    root = Path(repo_root).resolve()
    protocol = _json(Path(protocol_path).resolve())
    authority = protocol["authority"]
    runtime = protocol["runtime"]
    definition = load_position_task_definition(
        code_root=Path(runtime["code_root"]),
        data_root=Path(runtime["data_root"]),
        suite=authority["selected_suite"],
        task_id=int(authority["selected_task"]),
    )
    if definition.identity["identity_sha256"] != authority[
        "task_definition_identity_sha256"
    ]:
        raise F2R2ReplayError("task definition identity drift in offline preflight")
    init_table = _load_init_states(definition.init_state_path)
    identities = verify_init_identity_rows(
        init_table,
        failure_init_rows=protocol["instrumented_base_replay"]["failure_init_rows"],
        expected_sha256=authority["failure_init_identity_sha256"],
    )
    return {
        "status": "F2_R2_LOCKED_FAILURE_INIT_IDENTITIES_PASS",
        "task_definition_identity_sha256": definition.identity["identity_sha256"],
        "init_state_file_sha256": definition.init_state_sha256,
        "init_table_dtype": str(init_table.dtype),
        "init_table_shape": list(init_table.shape),
        "failure_init_identity_sha256": identities,
        "simulation_executed": False,
        "environment_resets": 0,
        "policy_inference_requests": 0,
    }


def _expected_base_rows(root: Path, protocol: Mapping[str, Any]) -> dict[int, dict[str, Any]]:
    path = root / protocol["authority"]["base_manifest"]
    rows = _jsonl(path.parent / "base_rollouts.jsonl")
    selected = {
        int(row["episode_index"]): row
        for row in rows
        if row["suite"] == protocol["authority"]["selected_suite"]
        and int(row["task_id"]) == int(protocol["authority"]["selected_task"])
    }
    return selected


def _copy_payload(payload: Mapping[str, np.ndarray]) -> dict[str, np.ndarray]:
    return {key: np.asarray(value).copy() for key, value in payload.items()}


def _run_episode(
    *,
    root: Path,
    protocol: Mapping[str, Any],
    schema: Mapping[str, Any],
    client: ExternalPolicyServiceClient,
    service_identity: Any,
    service_identity_sha256: str,
    collector_commit: str,
    init_row: int,
    repeat_index: int,
    expected: Mapping[str, Any],
    output: Path,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    authority = protocol["authority"]
    runtime = protocol["runtime"]
    seed = int(runtime["environment_seed_base"]) + int(authority["selected_task"]) * 100 + int(init_row)
    adapter = PositionTaskTransplantAdapter(
        PositionTaskTransplantConfig(
            suite=authority["selected_suite"],
            task_id=int(authority["selected_task"]),
            episode_index=int(init_row),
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
    decision_rows: list[dict[str, Any]] = []
    object_events: list[dict[str, Any]] = []
    stage_transitions: list[dict[str, Any]] = []
    raw_arrays: list[np.ndarray] = []
    post_arrays: list[np.ndarray] = []
    environment_arrays: list[np.ndarray] = []
    executed_arrays: list[np.ndarray] = []
    selected_parent: dict[str, Any] | None = None
    provider_calls_after_terminal = 0
    try:
        initial_observation = adapter.reset()
        definition = adapter.task_definition
        if definition is None or definition.identity["identity_sha256"] != authority[
            "task_definition_identity_sha256"
        ]:
            raise F2R2ReplayError("task definition identity drift")
        init_table = _load_init_states(definition.init_state_path)
        init_identity = _init_row_identity(init_table[init_row])
        if init_identity != authority["failure_init_identity_sha256"][str(init_row)]:
            raise F2R2ReplayError("failure init-row identity drift")
        initial_state_hash = adapter.state_closure_hash()
        initial_observation_bytes = stable_observation_bytes(initial_observation)
        initial_observation_hash = hashlib.sha256(initial_observation_bytes).hexdigest()
        if (
            initial_state_hash != expected["initial_state_closure_hash"]
            or initial_observation_hash != expected["initial_observation_hash"]
        ):
            raise F2R2ReplayError("instrumented replay initial state/observation mismatch")
        tracker = ObjectEvidenceTracker(
            objects=protocol["objects"], thresholds=protocol["stage_thresholds"]
        )
        runtime_state = adapter._runtime_termination_state()
        _, events, transitions = tracker.capture(
            adapter,
            observation=initial_observation,
            environment_timestep=runtime_state["environment_step"],
            environment_horizon=runtime_state["environment_horizon"],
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
                raise F2R2ReplayError("provider request after terminal")
            observation = adapter.current_observation()
            observation_bytes = stable_observation_bytes(observation)
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            boundary_snapshot = adapter.save_state()
            boundary_runtime = adapter._runtime_termination_state()
            evidence, _, _ = tracker.capture(
                adapter,
                observation=observation,
                environment_timestep=boundary_runtime["environment_step"],
                environment_horizon=boundary_runtime["environment_horizon"],
                terminal_reason=None,
                last_gripper_command=(
                    None if not environment_arrays else float(environment_arrays[-1][-1, -1])
                ),
                advance_history=False,
            )
            request_context = build_provider_request_context(
                suite=authority["selected_suite"],
                task_id=int(authority["selected_task"]),
                init_row=init_row,
                repeat_index=repeat_index,
                decision_index=decision_index,
                environment_step=boundary_runtime["environment_step"],
                schema=schema,
            )
            request_id = (
                f"f2-r2:{collector_commit[:12]}:task-5:init-{init_row}:"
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
                raise F2R2ReplayError("service identity drift during replay")
            validate_policy_response(
                raw=raw,
                postprocessed=post,
                environment=environment,
                metadata=metadata,
                expected_identity=service_identity.to_dict(),
                observation_hash=observation_hash,
            )
            action = ActionChunk(
                environment,
                service_identity.chunk_size,
                7,
                service_identity.action_space,
                service_identity.normalization_id,
            )
            if parent_is_eligible(
                evidence,
                minimum_remaining=int(
                    protocol["stage_thresholds"]["minimum_parent_remaining_horizon"]
                ),
            ) and not tracker.drop_seen:
                selected_parent = {
                    "decision_index": decision_index,
                    "environment_timestep": boundary_runtime["environment_step"],
                    "remaining_horizon": evidence["remaining_horizon"],
                    "snapshot_hash": boundary_snapshot.state_hash,
                    "snapshot_payload": _copy_payload(boundary_snapshot.closure.payload),
                    "observation_bytes": observation_bytes,
                    "observation_hash": observation_hash,
                    "evidence": dict(evidence),
                    "raw": np.asarray(raw).copy(),
                    "postprocessed": np.asarray(post).copy(),
                    "environment": np.asarray(environment).copy(),
                }

            def observe_step(**values: Any) -> None:
                step_evidence, step_events, step_transitions = tracker.capture(
                    adapter,
                    observation=values["observation"],
                    environment_timestep=int(values["runtime"]["environment_step"]),
                    environment_horizon=int(values["runtime"]["environment_horizon"]),
                    terminal_reason=values["terminal_reason"],
                    last_gripper_command=float(values["environment_action"][-1]),
                    advance_history=True,
                )
                prefix = {
                    "init_row": init_row,
                    "repeat_index": repeat_index,
                    "decision_index": decision_index,
                    "action_step": int(values["action_step"]),
                }
                object_events.extend({**prefix, **row} for row in step_events)
                stage_transitions.extend({**prefix, **row} for row in step_transitions)

            remaining = int(runtime["max_steps"]) - total_steps
            prefix = min(int(runtime["execution_prefix"]), remaining)
            result = execute_instrumented_prefix(
                adapter,
                action,
                execution_prefix=prefix,
                step_observer=observe_step,
            )
            total_steps += int(result.steps_executed)
            executed = np.asarray(environment[: result.steps_executed]).copy()
            raw_arrays.append(np.asarray(raw).copy())
            post_arrays.append(np.asarray(post).copy())
            environment_arrays.append(np.asarray(environment).copy())
            executed_arrays.append(executed)
            decision_rows.append(
                {
                    "suite": authority["selected_suite"],
                    "task_id": int(authority["selected_task"]),
                    "init_row": init_row,
                    "repeat_index": repeat_index,
                    "decision_index": decision_index,
                    **evidence,
                    "terminal_reason": result.terminal_reason if result.terminated else None,
                    "observation_hash": observation_hash,
                    "closure_hash": boundary_snapshot.state_hash,
                    "raw_action_hash": metadata["raw_action_hash"],
                    "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                    "environment_action_hash": metadata["environment_action_hash"],
                    "executed_prefix_hash": action_array_hash(executed),
                    "steps_executed": int(result.steps_executed),
                    "cumulative_steps": total_steps,
                    "post_action_closure_hash": result.final_state_hash,
                    "post_action_observation_hash": result.final_observation_hash,
                }
            )
            decision_index += 1
            episode_done = bool(result.terminated or total_steps >= int(runtime["max_steps"]))
            if episode_done:
                termination_reason = result.terminal_reason or "TIME_LIMIT"
                break
            if result.steps_executed <= 0:
                raise F2R2ReplayError("instrumented episode made no progress")
        if selected_parent is None:
            raise F2R2ReplayError("no legal candidate parent snapshot selected")
        final_observation = stable_observation_bytes(adapter.current_observation())
        final_state_hash = adapter.state_closure_hash()
        final_observation_hash = hashlib.sha256(final_observation).hexdigest()
        tracker_summary = tracker.state_summary()
        if termination_reason != "TIME_LIMIT" or adapter.get_terminal_success():
            raise F2R2ReplayError("locked Base failure outcome changed")
        action_sequence_hash = sha256_json(
            [
                {
                    "raw": row["raw_action_hash"],
                    "postprocessed": row["postprocessed_action_hash"],
                    "environment": row["environment_action_hash"],
                    "executed": row["executed_prefix_hash"],
                }
                for row in decision_rows
            ]
        )
        summary = {
            "schema_version": "c3g_f2_r2_instrumented_episode_v1",
            "suite": authority["selected_suite"],
            "task_id": int(authority["selected_task"]),
            "init_row": init_row,
            "repeat_index": repeat_index,
            "repeat_role": protocol["instrumented_base_replay"]["repeat_roles"][repeat_index],
            "environment_seed": seed,
            "task_definition_identity_sha256": definition.identity["identity_sha256"],
            "position_init_state_identity_sha256": init_identity,
            "initial_state_closure_hash": initial_state_hash,
            "initial_observation_hash": initial_observation_hash,
            "termination_reason": termination_reason,
            "terminal_success": False,
            "step_count": total_steps,
            "decision_count": decision_index,
            "provider_request_count": decision_index,
            "provider_calls_after_terminal": provider_calls_after_terminal,
            "post_terminal_step_attempts": int(adapter._post_terminal_step_attempts),
            "action_sequence_hash": action_sequence_hash,
            "maximum_reached_stage": tracker_summary["maximum_reached_stage"],
            "primary_failure_type": classify_primary_failure(tracker_summary),
            "object_event_sequence_hash": sha256_json(
                [
                    {key: value for key, value in row.items() if key != "repeat_index"}
                    for row in object_events
                ]
            ),
            "stage_transition_sequence_hash": sha256_json(
                [
                    {key: value for key, value in row.items() if key != "repeat_index"}
                    for row in stage_transitions
                ]
            ),
            "final_state_closure_hash": final_state_hash,
            "final_observation_hash": final_observation_hash,
            "candidate_parent_decision_index": selected_parent["decision_index"],
            "candidate_parent_environment_timestep": selected_parent["environment_timestep"],
            "candidate_parent_remaining_horizon": selected_parent["remaining_horizon"],
            "candidate_parent_snapshot_hash": selected_parent["snapshot_hash"],
            "candidate_parent_observation_hash": selected_parent["observation_hash"],
            "candidate_parent_evidence": selected_parent["evidence"],
            "evidence_complete": True,
            "infrastructure_failure_count": 0,
            "service_identity_sha256": service_identity_sha256,
        }
        bundle_id = f"task-05-init-{init_row:02d}-repeat-{repeat_index}"
        bundle = write_episode_bundle(
            output,
            bundle_id=bundle_id,
            summary=summary,
            decision_rows=decision_rows,
            object_events=object_events,
            stage_transitions=stage_transitions,
            action_arrays={
                "raw": np.stack(raw_arrays),
                "postprocessed": np.stack(post_arrays),
                "environment": np.stack(environment_arrays),
                "executed_prefix": np.stack(executed_arrays),
            },
            parent_snapshot_payload=selected_parent["snapshot_payload"],
            parent_observation_bytes=selected_parent["observation_bytes"],
            parent_base_actions={
                "raw": selected_parent["raw"],
                "postprocessed": selected_parent["postprocessed"],
                "environment": selected_parent["environment"],
            },
        )
        validate_episode_bundle(bundle)
        return summary, object_events, stage_transitions
    finally:
        adapter.close()


def _compare_repeats(
    first: Mapping[str, Any], second: Mapping[str, Any], fields: list[str]
) -> dict[str, Any]:
    exact = {field: first.get(field) == second.get(field) for field in fields}
    if not all(exact.values()):
        raise F2R2ReplayError(f"deterministic repeat mismatch: {exact}")
    return {"all_exact": True, "fields": exact}


def verify_attempt_2_recovery_authority(
    *,
    repo_root: Path | str,
    protocol_path: Path | str,
    recovery_protocol_path: Path | str,
) -> dict[str, Any]:
    """Fail closed unless the preserved attempt-1 evidence and recovery lock are exact."""

    root = Path(repo_root).resolve()
    protocol_path = Path(protocol_path).resolve()
    recovery_protocol_path = Path(recovery_protocol_path).resolve()
    recovery = _json(recovery_protocol_path)
    if recovery.get("status") != "F2_R2_T2_RECOVERY_PROTOCOL_LOCKED_NOT_EXECUTED":
        raise F2R2ReplayError("F2-R2 T2 recovery protocol is not locked")
    if sha256_file(protocol_path) != recovery.get("base_protocol_sha256"):
        raise F2R2ReplayError("F2-R2 base protocol drift before recovery")
    if recovery.get("canonical_init_identity_helper") != (
        "c3g.experiments.position_restore_gate.array_identity_hash"
    ):
        raise F2R2ReplayError("F2-R2 recovery canonical init helper drift")
    if recovery.get("attempt_2", {}).get("attempt_index") != 2:
        raise F2R2ReplayError("F2-R2 recovery attempt index drift")
    output_subdir = recovery.get("attempt_2", {}).get("output_subdir")
    if (
        not isinstance(output_subdir, str)
        or not output_subdir
        or Path(output_subdir).name != output_subdir
        or output_subdir in {".", ".."}
    ):
        raise F2R2ReplayError("F2-R2 recovery output subdir is unsafe")
    for relative, expected in recovery.get("preserved_attempt_1_files_sha256", {}).items():
        path = root / relative
        if not path.is_file() or sha256_file(path) != expected:
            raise F2R2ReplayError(f"preserved attempt-1 evidence drift: {relative}")
    frozen_implementation = recovery.get("frozen_implementation_sha256")
    if not isinstance(frozen_implementation, dict) or not frozen_implementation:
        raise F2R2ReplayError("F2-R2 recovery implementation lock missing")
    for relative, expected in frozen_implementation.items():
        path = root / relative
        if not path.is_file() or sha256_file(path) != expected:
            raise F2R2ReplayError(f"F2-R2 recovery implementation drift: {relative}")
    if (root / recovery["base_output_dir"] / output_subdir).exists():
        raise F2R2ReplayError("F2-R2 attempt-2 output path is not fresh")
    return recovery


def run_instrumented_replay(
    *,
    repo_root: Path | str,
    protocol_path: Path | str,
    schema_path: Path | str,
    output_subdir: str = "instrumented_base_replay",
    attempt_index: int = 1,
    recovery_protocol_sha256: str | None = None,
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol_path = Path(protocol_path).resolve()
    schema_path = Path(schema_path).resolve()
    protocol = _json(protocol_path)
    schema = _json(schema_path)
    validate_schema_separation(schema)
    verify_authority(repo_root=root, protocol_path=protocol_path)
    locked_init_preflight = verify_locked_failure_init_identities(
        repo_root=root, protocol_path=protocol_path
    )
    t0 = root / protocol["output_dir"] / "t0" / "F2_R2_T0_EVIDENCE_LOCK.json"
    if not t0.is_file() or _json(t0).get("status") != LOCK_PASS:
        raise F2R2ReplayError("F2-R2 T0 evidence lock missing")
    if (
        not output_subdir
        or Path(output_subdir).name != output_subdir
        or output_subdir in {".", ".."}
    ):
        raise F2R2ReplayError("instrumented replay output subdir is unsafe")
    if int(attempt_index) < 1:
        raise F2R2ReplayError("instrumented replay attempt index is invalid")
    output = root / protocol["output_dir"] / output_subdir
    if output.exists():
        raise F2R2ReplayError("instrumented replay output path is not fresh")
    output.mkdir(parents=True)
    authority = protocol["authority"]
    service_config = ExternalPolicyServiceConfig.from_mapping(
        _json(root / authority["service_config"])
    )
    client = ExternalPolicyServiceClient(service_config)
    health_before = dict(client.health())
    identity = client.identity()
    identity_hash = sha256_json(identity.to_dict())
    if (
        health_before.get("status") != "healthy"
        or int(health_before.get("pid", -1)) != int(authority["required_service_pid"])
        or identity_hash != authority["required_service_identity_sha256"]
        or identity.policy_protocol_version != authority["required_policy_protocol"]
    ):
        raise F2R2ReplayError("frozen service pre-replay identity drift")
    expected_rows = _expected_base_rows(root, protocol)
    collector_commit = _git_head(root)
    summaries: list[dict[str, Any]] = []
    all_events: list[dict[str, Any]] = []
    all_transitions: list[dict[str, Any]] = []
    repeat_checks: dict[str, Any] = {}
    for init_row in protocol["instrumented_base_replay"]["failure_init_rows"]:
        pair = []
        for repeat_index in range(2):
            summary, events, transitions = _run_episode(
                root=root,
                protocol=protocol,
                schema=schema,
                client=client,
                service_identity=identity,
                service_identity_sha256=identity_hash,
                collector_commit=collector_commit,
                init_row=int(init_row),
                repeat_index=repeat_index,
                expected=expected_rows[int(init_row)],
                output=output,
            )
            summaries.append(summary)
            all_events.extend(events)
            all_transitions.extend(transitions)
            pair.append(summary)
        repeat_checks[str(init_row)] = _compare_repeats(
            pair[0], pair[1], protocol["instrumented_base_replay"]["exact_repeat_fields"]
        )
    health_after = dict(client.health())
    identity_after = sha256_json(client.identity().to_dict())
    if (
        health_after.get("status") != "healthy"
        or int(health_after.get("pid", -1)) != int(authority["required_service_pid"])
        or identity_after != identity_hash
    ):
        raise F2R2ReplayError("frozen service post-replay identity drift")
    _atomic_json(output / "instrumented_episode_rows.json", summaries)
    _atomic_jsonl(output / "object_event_rows.jsonl", all_events)
    _atomic_jsonl(output / "stage_transition_rows.jsonl", all_transitions)
    report = {
        "schema_version": "c3g_f2_r2_instrumented_base_replay_report_v1",
        "material_passport": {
            "origin_skill": "experiment-agent",
            "origin_mode": "run",
            "origin_date": datetime.now(timezone.utc).isoformat(),
            "verification_status": "UNVERIFIED",
            "version_label": "f2_r2_instrumented_base_replay_v1",
        },
        "status": REPLAY_PASS,
        "attempt_index": int(attempt_index),
        "output_subdir": output_subdir,
        "recovery_protocol_sha256": recovery_protocol_sha256,
        "locked_init_preflight": locked_init_preflight,
        "collector_git_commit": collector_commit,
        "protocol_sha256": sha256_file(protocol_path),
        "schema_sha256": sha256_file(schema_path),
        "rollout_count": len(summaries),
        "failure_init_rows": protocol["instrumented_base_replay"]["failure_init_rows"],
        "repeats_per_row": 2,
        "repeat_checks": repeat_checks,
        "provider_request_count": sum(row["provider_request_count"] for row in summaries),
        "post_terminal_step_attempts": sum(row["post_terminal_step_attempts"] for row in summaries),
        "provider_calls_after_terminal": sum(row["provider_calls_after_terminal"] for row in summaries),
        "infrastructure_failure_count": 0,
        "service_identity_drift": False,
        "service_identity_sha256": identity_hash,
        "service_health_before": health_before,
        "service_health_after": health_after,
        "candidate_generation_used": False,
        "critic_trained": False,
        "episode_summaries": summaries,
    }
    _atomic_json(output / "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.json", report)
    root_report = root / "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.json"
    _atomic_json(root_report, report)
    markdown = f"""## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: run
- Origin Date: {report['material_passport']['origin_date']}
- Verification Status: UNVERIFIED
- Version Label: f2_r2_instrumented_base_replay_v1

# F2-R2 Instrumented Base Failure Replay

Status: `{REPLAY_PASS}`

Attempt: `{report['attempt_index']}`. Exactly 8 Base rollouts were collected: failure init rows `[1,2,3,5]`, two repeats per row. All locked repeat fields are exact. Provider requests: {report['provider_request_count']}. Infrastructure failures, post-terminal steps, provider calls after terminal, and service identity drift are zero.

Candidate generation and Critic training were not run. Recoverability remains an offline T3 decision.
"""
    _atomic_bytes(root / "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.md", markdown.encode())
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != "F2_R2_INSTRUMENTED_BASE_REPLAY_MANIFEST.json"
    }
    manifest = {
        "schema_version": "c3g_f2_r2_instrumented_base_replay_manifest_v1",
        "status": REPLAY_PASS,
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / "F2_R2_INSTRUMENTED_BASE_REPLAY_MANIFEST.json", manifest)
    return report
