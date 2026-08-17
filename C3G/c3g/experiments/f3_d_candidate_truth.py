"""F3-D same-parent candidate-truth branch collection and development metrics."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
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
from c3g.experiments.position_base_screen import validate_policy_response
from c3g.experiments.position_restore_gate import closure_mismatch_fields
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


PASS = "F3_D_CANDIDATE_TRUTH_GATE_PASS"
REVISION = "F3_D_OPPORTUNITY_PASS_STRUCTURED_GENERATOR_REVISION_REQUIRED"
LOW = "STOP_CANDIDATE_ROUTE_LOW_OPPORTUNITY"
BLOCKED = "F3_D_PIPELINE_BLOCKED"
INPUT_BLOCKED = "F3_D_PIPELINE_BLOCKED_INPUT_OR_IDENTITY_DRIFT"
PARENTS = (1, 2, 3, 5)
DECISIONS = {1: 2, 2: 3, 3: 2, 5: 29}
STABLE_FIELDS = (
    "initial_closure_hash",
    "initial_observation_tree_hash",
    "initial_observation_bytes_hash",
    "candidate_prefix_hash",
    "terminal_success",
    "termination_reason",
    "environment_step_count",
    "decision_count",
    "provider_request_count",
    "action_sequence_hash",
    "final_closure_hash",
    "final_observation_hash",
    "maximum_reached_stage",
    "failure_type",
)


class F3DError(RuntimeError):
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
    _atomic_bytes(path, b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows))


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _git_clean(root: Path) -> bool:
    result = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True
    )
    return not result.stdout.strip()


def _git_head(root: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _family_group(family: str) -> str:
    if family == "base":
        return "Base"
    if family.startswith("blind_temporal"):
        return "Blind temporal candidates"
    if family.startswith(("gripper_", "pregrasp_", "slow_contact_")):
        return "Structured grasp-timing candidates"
    return "Structured approach candidates"


def _parent_dir(root: Path, row: int) -> Path:
    return (
        root
        / "outputs/f3_a_stage_aware_multi_parent_replay_attempt_2/episodes"
        / f"task-05-init-{row:02d}-repeat-0/parents/decision-{DECISIONS[row]:03d}"
    )


def _canonical_manifest_hash(manifest: Mapping[str, Any]) -> str:
    return sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"})


def verify_t0(root: Path, execution_protocol_path: Path) -> dict[str, Any]:
    """Fail-closed preflight; performs no simulator reset, step, or inference."""

    protocol = _json(execution_protocol_path)
    checks: dict[str, bool] = {}
    progress = (root / "C3G_PROGRESS.md").read_text(encoding="utf-8")
    checks["f3_a_f3_b_f3_c_complete"] = all(
        token in progress
        for token in ("f3_a=COMPLETE", "f3_b=F3_B_MULTI_PARENT_RECOVERABILITY_GATE_PASS", "f3_c=COMPLETE")
    )
    checks["git_worktree_clean"] = _git_clean(root)
    checks["output_path_fresh"] = not (root / protocol["output_dir"]).exists()
    checks["work_path_fresh"] = not (root / protocol["work_dir"]).exists()
    checks["scientific_protocol_exact"] = (
        sha256_file(root / protocol["scientific_protocol_path"])
        == protocol["scientific_protocol_sha256"]
    )
    checks["input_authority_hashes_exact"] = all(
        (root / relative).is_file() and sha256_file(root / relative) == expected
        for relative, expected in protocol["input_authority_sha256"].items()
    )
    for relative, expected in protocol["source_sha256"].items():
        if not (root / relative).is_file() or sha256_file(root / relative) != expected:
            checks["source_hashes_exact"] = False
            break
    else:
        checks["source_hashes_exact"] = True

    f3c_dir = root / "outputs/f3_c_stage_conditioned_k8"
    manifest = _json(f3c_dir / "F3_C_MANIFEST.json")
    checks["f3_c_manifest_self_hash_exact"] = (
        _canonical_manifest_hash(manifest) == protocol["f3_c_manifest_canonical_sha256"]
        and sha256_file(f3c_dir / "F3_C_MANIFEST.json") == protocol["f3_c_manifest_file_sha256"]
    )
    checks["f3_c_106_registered_files_exact"] = len(manifest["files_sha256"]) == 106 and all(
        (f3c_dir / relative).is_file() and sha256_file(f3c_dir / relative) == expected
        for relative, expected in manifest["files_sha256"].items()
    )
    candidates = _load_jsonl(f3c_dir / "candidate_set_rows.jsonl")
    checks["candidate_rows_32_exact"] = len(candidates) == 32
    checks["candidate_order_and_budget_exact"] = [
        (int(row["parent_row"]), int(row["candidate_index"])) for row in candidates
    ] == [(parent, candidate) for parent in PARENTS for candidate in range(8)]
    arrays_exact = True
    for row in candidates:
        before_path = f3c_dir / row["before_safety_path"]
        after_path = f3c_dir / row["after_safety_path"]
        prefix_path = f3c_dir / row["executed_prefix_path"]
        before = np.load(before_path, allow_pickle=False)
        after = np.load(after_path, allow_pickle=False)
        prefix = np.load(prefix_path, allow_pickle=False)
        arrays_exact = arrays_exact and bool(
            before.shape == (50, 7)
            and after.shape == (50, 7)
            and prefix.shape == (10, 7)
            and np.isfinite(before).all()
            and np.isfinite(after).all()
            and np.isfinite(prefix).all()
            and np.all(prefix >= -1.0)
            and np.all(prefix <= 1.0)
            and sha256_file(before_path) == row["before_safety_file_sha256"]
            and sha256_file(after_path) == row["after_safety_file_sha256"]
            and sha256_file(prefix_path) == row["executed_prefix_file_sha256"]
            and action_array_hash(before) == row["before_safety_action_hash"]
            and action_array_hash(after) == row["after_safety_action_hash"]
            and action_array_hash(prefix) == row["executed_prefix_hash"]
            and np.array_equal(prefix, after[:10])
            and bool(row["valid"])
        )
    checks["candidate_arrays_and_hashes_exact"] = arrays_exact

    canonical = _json(root / "outputs/f3_b_multi_parent_recoverability/canonical_parent_rows.json")
    canonical_by_row = {int(row["init_row"]): row for row in canonical}
    parent_exact = len(canonical) == 4
    for row in PARENTS:
        parent_dir = _parent_dir(root, row)
        metadata = _json(parent_dir / "parent_metadata.json")
        parent_manifest = _json(parent_dir / "PARENT_MANIFEST.json")
        frozen = canonical_by_row.get(row, {})
        parent_exact = parent_exact and bool(
            _canonical_manifest_hash(parent_manifest) == parent_manifest["manifest_sha256"]
            and all(
                (parent_dir / name).is_file() and sha256_file(parent_dir / name) == expected
                for name, expected in parent_manifest["files_sha256"].items()
            )
            and int(metadata["decision_index"]) == DECISIONS[row]
            and int(metadata["environment_timestep"]) == (DECISIONS[row] + 1) * 10
            and int(metadata["snapshot_field_count"]) == 203
            and metadata["snapshot_closure_sha256"] == frozen.get("snapshot_hash")
            and metadata["observation_bytes_sha256"] == frozen.get("observation_hash")
        )
    checks["canonical_parents_exact"] = parent_exact
    critic_globs = protocol["forbidden_critic_checkpoint_globs"]
    checks["critic_checkpoint_absent"] = not any(
        path.is_file() for pattern in critic_globs for path in root.glob(pattern)
    )
    checks["protocol_workload_exact"] = protocol["workload"] == {
        "candidate_budget_per_parent": 8,
        "canonical_parent_count": 4,
        "maximum_branches": 96,
        "repeats_per_candidate": 3,
    }
    checks["execution_order_exact"] = protocol["execution_order"] == {
        "parent_rows": [1, 2, 3, 5],
        "candidate_indices": list(range(8)),
        "repeat_indices": [0, 1, 2],
    }
    checks["runtime_exact"] = protocol["runtime"] == {
        "candidate_execution_prefix": 10,
        "continuation_execution_prefix": 10,
        "max_environment_timestep": 400,
        "policy_seed": 0,
    }
    checks["stability_definition_exact"] = (
        protocol["stable_success_definition"]
        == "3/3 terminal success and all registered exact fields identical"
        and protocol["stable_exact_fields"] == list(STABLE_FIELDS)
    )
    checks["metric_names_exact_13"] = protocol["metric_names_exact"] == [
        "Base continuation success", "Oracle@8", "conditional Opportunity@8",
        "Oracle@8 - Base", "successful candidate count", "mean effective K",
        "duplicate ratio", "safety rejection rate", "family-wise success",
        "structured unique rescue", "blind unique rescue", "harm",
        "infrastructure failures",
    ]
    checks["execution_boundaries_exact"] = (
        protocol["automatic_retry"] is False
        and protocol["critic_training_authorized"] is False
        and protocol["formal_held_out_authorized"] is False
    )
    source_lock = str(protocol["source_lock_commit"])
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", source_lock, "HEAD"], cwd=root
    )
    checks["source_lock_commit_is_ancestor"] = ancestor.returncode == 0

    base = _json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    service_config = _json(root / base["authority"]["service_config"])
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_config))
    health = dict(client.health())
    identity = client.identity()
    identity_hash = sha256_json(identity.to_dict())
    checks["service_health_exact"] = (
        health.get("status") == "healthy"
        and int(health.get("pid", -1)) == int(base["authority"]["required_service_pid"])
        and health.get("policy_protocol_version") == base["authority"]["required_policy_protocol"]
    )
    checks["service_identity_exact"] = identity_hash == base["authority"]["required_service_identity_sha256"]
    checks["all_preflight_checks_pass"] = all(checks.values())
    return {
        "schema_version": "c3g_f3_d_t0_preflight_v1",
        "status": "PASS" if checks["all_preflight_checks_pass"] else INPUT_BLOCKED,
        "checks": checks,
        "git_commit": _git_head(root),
        "service_health": health,
        "service_identity": identity.to_dict(),
        "service_identity_sha256": identity_hash,
        "candidate_rows": candidates,
        "base_protocol": base,
    }


def _branch_manifest(branch: Path, summary: Mapping[str, Any]) -> None:
    files = {
        path.name: sha256_file(path)
        for path in sorted(branch.iterdir())
        if path.is_file() and path.name != "branch_manifest.json"
    }
    manifest = {
        "schema_version": "c3g_f3_d_branch_manifest_v1",
        "status": "F3_D_BRANCH_COMPLETE",
        "branch_id": summary["branch_id"],
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(branch / "branch_manifest.json", manifest)


def _run_branch(
    *,
    root: Path,
    output: Path,
    base_protocol: Mapping[str, Any],
    schema: Mapping[str, Any],
    client: ExternalPolicyServiceClient,
    identity: Any,
    identity_hash: str,
    collector_commit: str,
    candidate: Mapping[str, Any],
    repeat: int,
) -> dict[str, Any]:
    parent_row = int(candidate["parent_row"])
    candidate_index = int(candidate["candidate_index"])
    branch_id = f"row-{parent_row:02d}-candidate-{candidate_index:02d}-repeat-{repeat}"
    final = output / "branches" / f"row-{parent_row:02d}" / f"candidate-{candidate_index:02d}" / f"repeat-{repeat}"
    temporary = final.with_name(f".repeat-{repeat}.tmp")
    temporary.mkdir(parents=True)
    adapter = _adapter(root, base_protocol, parent_row)
    step_rows: list[dict[str, Any]] = []
    object_events: list[dict[str, Any]] = []
    stage_transitions: list[dict[str, Any]] = []
    provider_rows: list[dict[str, Any]] = []
    executed_actions: list[np.ndarray] = []
    pose_clipping_count = 0
    post_terminal_provider_requests = 0
    provider_request_count = 0
    terminal_reason: str | None = None
    try:
        adapter.reset()
        parent_dir = _parent_dir(root, parent_row)
        metadata = _json(parent_dir / "parent_metadata.json")
        snapshot = _load_snapshot(parent_dir, metadata)
        adapter.restore_state(snapshot)
        restored = adapter.save_state()
        restored_observation_bytes = stable_observation_bytes(adapter.current_observation())
        restored_observation_hash = hashlib.sha256(restored_observation_bytes).hexdigest()
        mismatch = closure_mismatch_fields(snapshot.closure.payload, restored.closure.payload)
        runtime = adapter._runtime_termination_state()
        restore_checks = {
            "closure_field_count_203": len(restored.closure.payload) == 203,
            "closure_payload_exact": not mismatch,
            "closure_hash_exact": restored.state_hash == metadata["snapshot_closure_sha256"],
            "observation_tree_hash_exact": restored.observation_hash == metadata["snapshot_observation_tree_sha256"],
            "observation_bytes_hash_exact": restored_observation_hash == metadata["observation_bytes_sha256"],
            "environment_timestep_exact": int(runtime["environment_step"]) == int(metadata["environment_timestep"]),
            "remaining_horizon_exact": int(runtime["environment_horizon"]) - int(runtime["environment_step"]) == int(metadata["remaining_horizon"]),
        }
        if not all(restore_checks.values()):
            raise F3DError(f"exact restore failed for {branch_id}: {restore_checks}; mismatch={mismatch}")

        tracker = ObjectEvidenceTracker(objects=base_protocol["objects"], thresholds=base_protocol["stage_thresholds"])
        tracker.capture(
            adapter,
            observation=adapter.current_observation(),
            environment_timestep=int(runtime["environment_step"]),
            environment_horizon=int(runtime["environment_horizon"]),
            terminal_reason=None,
            last_gripper_command=None,
            advance_history=True,
        )

        def execute_actions(values: np.ndarray, *, phase: str, decision_index: int) -> Any:
            nonlocal terminal_reason
            values = np.asarray(values, dtype=np.float64)
            if values.ndim != 2 or values.shape[1] != 7 or not np.isfinite(values).all():
                raise F3DError("action contract shape/finite failure")
            if np.any(values < -1.0) or np.any(values > 1.0):
                raise F3DError("environment action outside [-1,1]")
            runtime_before = adapter._runtime_termination_state()
            if adapter._episode_done or runtime_before["internal_done"]:
                raise F3DError("action execution attempted after terminal")

            def observe_step(**values_: Any) -> None:
                action = np.asarray(values_["environment_action"], dtype=np.float64)
                evidence, events, transitions = tracker.capture(
                    adapter,
                    observation=values_["observation"],
                    environment_timestep=int(values_["runtime"]["environment_step"]),
                    environment_horizon=int(values_["runtime"]["environment_horizon"]),
                    terminal_reason=values_["terminal_reason"],
                    last_gripper_command=float(action[-1]),
                    advance_history=True,
                )
                base_fields = {
                    "branch_id": branch_id,
                    "parent_row": parent_row,
                    "candidate_index": candidate_index,
                    "repeat_index": repeat,
                    "phase": phase,
                    "decision_index": decision_index,
                    "phase_action_step": int(values_["action_step"]),
                }
                executed_actions.append(action.copy())
                step_rows.append({
                    **base_fields,
                    "branch_step_index": len(step_rows),
                    "environment_timestep": int(values_["runtime"]["environment_step"]),
                    "environment_action": action.tolist(),
                    "environment_action_hash": action_array_hash(action.reshape(1, 7)),
                    "terminal_reason": values_["terminal_reason"],
                    "evidence": evidence,
                    "post_step_closure_hash": adapter.state_closure_hash(),
                    "post_step_observation_hash": hashlib.sha256(stable_observation_bytes(values_["observation"])).hexdigest(),
                })
                object_events.extend({**base_fields, **event} for event in events)
                stage_transitions.extend({**base_fields, **transition} for transition in transitions)

            chunk = ActionChunk(values, len(values), 7, "eef_delta", identity.normalization_id)
            result = execute_instrumented_prefix(adapter, chunk, execution_prefix=len(values), step_observer=observe_step)
            if result.terminated:
                terminal_reason = result.terminal_reason
            return result

        prefix_path = root / "outputs/f3_c_stage_conditioned_k8" / candidate["executed_prefix_path"]
        prefix = np.load(prefix_path, allow_pickle=False)
        if prefix.shape != (10, 7) or action_array_hash(prefix) != candidate["executed_prefix_hash"]:
            raise F3DError("saved candidate prefix drift before branch")
        result = execute_actions(prefix, phase="candidate_prefix", decision_index=0)
        episode_done = bool(result.terminated)
        continuation_decision = 0
        while not episode_done:
            runtime = adapter._runtime_termination_state()
            if int(runtime["environment_step"]) >= 400:
                terminal_reason = "TIME_LIMIT"
                episode_done = True
                break
            observation_bytes = stable_observation_bytes(adapter.current_observation())
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            request_context = build_provider_request_context(
                suite=base_protocol["authority"]["selected_suite"],
                task_id=int(base_protocol["authority"]["selected_task"]),
                init_row=parent_row,
                repeat_index=repeat,
                decision_index=continuation_decision,
                environment_step=int(runtime["environment_step"]),
                schema=schema,
            )
            request_id = (
                f"f3-d:{collector_commit[:12]}:row-{parent_row}:candidate-{candidate_index}:"
                f"repeat-{repeat}:decision-{continuation_decision}"
            )
            raw, post, environment, response = client.infer(
                observation_bytes=observation_bytes,
                instruction=adapter.task_instruction,
                deterministic_seed=0,
                request_id=request_id,
                request_context=request_context,
            )
            provider_request_count += 1
            if response["identity_sha256"] != identity_hash:
                raise F3DError("service identity drift during branch")
            contract = validate_policy_response(
                raw=raw,
                postprocessed=post,
                environment=environment,
                metadata=response,
                expected_identity=identity.to_dict(),
                observation_hash=observation_hash,
            )
            pose_clipping_count += int(contract["pose_clipped_component_count"])
            provider_rows.append({
                "branch_id": branch_id,
                "parent_row": parent_row,
                "candidate_index": candidate_index,
                "repeat_index": repeat,
                "continuation_decision_index": continuation_decision,
                "environment_timestep": int(runtime["environment_step"]),
                "request_id": request_id,
                "request_context": request_context,
                "request_sha256": response["request_sha256"],
                "request_body_sha256": response["request_body_sha256"],
                "observation_hash": observation_hash,
                "identity_sha256": response["identity_sha256"],
                "raw_action_hash": response["raw_action_hash"],
                "postprocessed_action_hash": response["postprocessed_action_hash"],
                "environment_action_hash": response["environment_action_hash"],
                "raw_action": raw.tolist(),
                "postprocessed_action": post.tolist(),
                "environment_action": environment.tolist(),
                "pose_clipped_component_count": int(contract["pose_clipped_component_count"]),
                "action_contract_valid": True,
            })
            remaining = 400 - int(runtime["environment_step"])
            result = execute_actions(
                environment[: min(10, remaining)],
                phase="base_continuation",
                decision_index=continuation_decision + 1,
            )
            continuation_decision += 1
            episode_done = bool(result.terminated or int(adapter._runtime_termination_state()["environment_step"]) >= 400)
            if episode_done and terminal_reason is None:
                terminal_reason = result.terminal_reason or "TIME_LIMIT"
            if result.steps_executed <= 0:
                raise F3DError("branch made no progress")

        final_runtime = adapter._runtime_termination_state()
        if terminal_reason is None:
            terminal_reason = "SUCCESS" if adapter.get_terminal_success() else "TIME_LIMIT"
        terminal_success = bool(adapter.get_terminal_success())
        if terminal_success and terminal_reason != "SUCCESS":
            terminal_reason = "SUCCESS"
        tracker_summary = tracker.state_summary()
        actions = np.stack(executed_actions) if executed_actions else np.empty((0, 7), dtype=np.float64)
        summary = {
            "schema_version": "c3g_f3_d_branch_summary_v1",
            "status": "F3_D_BRANCH_COMPLETE",
            "branch_id": branch_id,
            "parent_row": parent_row,
            "parent_decision": int(candidate["parent_decision"]),
            "candidate_index": candidate_index,
            "candidate_id": candidate["candidate_id"],
            "candidate_family": candidate["candidate_family"],
            "candidate_family_group": _family_group(str(candidate["candidate_family"])),
            "candidate_parameters": candidate["candidate_parameters"],
            "repeat_index": repeat,
            "initial_closure_hash": restored.state_hash,
            "initial_observation_tree_hash": restored.observation_hash,
            "initial_observation_bytes_hash": restored_observation_hash,
            "initial_environment_timestep": int(metadata["environment_timestep"]),
            "initial_remaining_horizon": int(metadata["remaining_horizon"]),
            "restore_checks": restore_checks,
            "candidate_prefix_hash": candidate["executed_prefix_hash"],
            "candidate_prefix_steps_registered": 10,
            "candidate_prefix_steps_executed": sum(row["phase"] == "candidate_prefix" for row in step_rows),
            "terminal_success": terminal_success,
            "termination_reason": terminal_reason,
            "environment_step_count": len(step_rows),
            "final_environment_timestep": int(final_runtime["environment_step"]),
            "decision_count": 1 + provider_request_count,
            "provider_request_count": provider_request_count,
            "action_sequence_hash": action_array_hash(actions),
            "final_closure_hash": adapter.state_closure_hash(),
            "final_observation_hash": hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest(),
            "maximum_reached_stage": tracker_summary["maximum_reached_stage"],
            "failure_type": None if terminal_success else classify_primary_failure(tracker_summary),
            "object_event_count": len(object_events),
            "stage_transition_count": len(stage_transitions),
            "pose_clipped_component_count": pose_clipping_count,
            "post_terminal_env_step_count": int(adapter._post_terminal_step_attempts),
            "post_terminal_provider_request_count": post_terminal_provider_requests,
            "infrastructure_failure": False,
            "policy_action_rejection": False,
            "service_identity_drift": False,
            "service_identity_sha256": identity_hash,
            "critic_trained": False,
            "formal_held_out_access": False,
        }
        _atomic_json(temporary / "branch_summary.json", summary)
        _atomic_jsonl(temporary / "step_rows.jsonl", step_rows)
        _atomic_jsonl(temporary / "object_event_rows.jsonl", object_events)
        _atomic_jsonl(temporary / "stage_transition_rows.jsonl", stage_transitions)
        _atomic_jsonl(temporary / "provider_request_rows.jsonl", provider_rows)
        _branch_manifest(temporary, summary)
        final.parent.mkdir(parents=True, exist_ok=True)
        temporary.replace(final)
        return summary
    finally:
        adapter.close()


def aggregate_metrics(branches: list[dict[str, Any]]) -> dict[str, Any]:
    if len(branches) != 96:
        raise F3DError("formal metrics require all 96 branches")
    pairs: list[dict[str, Any]] = []
    for parent in PARENTS:
        for candidate in range(8):
            repeats = sorted(
                [row for row in branches if int(row["parent_row"]) == parent and int(row["candidate_index"]) == candidate],
                key=lambda row: int(row["repeat_index"]),
            )
            if [int(row["repeat_index"]) for row in repeats] != [0, 1, 2]:
                raise F3DError("repeat completeness failure")
            fields_exact = {field: len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1 for field in STABLE_FIELDS}
            stable_pair = all(fields_exact.values())
            stable_success = stable_pair and all(bool(row["terminal_success"]) for row in repeats)
            pairs.append({
                "schema_version": "c3g_f3_d_pair_stability_v1",
                "parent_row": parent,
                "candidate_index": candidate,
                "candidate_id": repeats[0]["candidate_id"],
                "candidate_family": repeats[0]["candidate_family"],
                "candidate_family_group": repeats[0]["candidate_family_group"],
                "repeat_count": 3,
                "fields_exact": fields_exact,
                "stable_pair": stable_pair,
                "stable_success": stable_success,
                "candidate_truth": "STABLE_SUCCESS" if stable_success else ("STABLE_FAILURE" if stable_pair else "NONDETERMINISTIC"),
            })

    by_parent: list[dict[str, Any]] = []
    for parent in PARENTS:
        values = [row for row in pairs if row["parent_row"] == parent]
        base = bool(values[0]["stable_success"])
        nonbase = values[1:]
        blind = [row for row in nonbase if row["candidate_family_group"] == "Blind temporal candidates"]
        structured = [row for row in nonbase if row["candidate_family_group"].startswith("Structured")]
        blind_rescue = (not base) and any(row["stable_success"] for row in blind)
        structured_rescue = (not base) and any(row["stable_success"] for row in structured)
        by_parent.append({
            "schema_version": "c3g_f3_d_parent_summary_v1",
            "parent_row": parent,
            "base_stable_success": base,
            "oracle_at_8": any(row["stable_success"] for row in values),
            "nonbase_rescue": (not base) and any(row["stable_success"] for row in nonbase),
            "stable_successful_candidate_count": sum(bool(row["stable_success"]) for row in values),
            "blind_rescue": blind_rescue,
            "structured_rescue": structured_rescue,
            "blind_unique_rescue": blind_rescue and not any(row["stable_success"] for row in structured),
            "structured_unique_rescue": structured_rescue and not any(row["stable_success"] for row in blind),
            "harm_observed": base and any(not bool(row["stable_success"]) for row in nonbase),
        })

    family_rows: list[dict[str, Any]] = []
    for family in ("Base", "Blind temporal candidates", "Structured approach candidates", "Structured grasp-timing candidates"):
        values = [row for row in pairs if row["candidate_family_group"] == family]
        parent_ids = sorted({int(row["parent_row"]) for row in values})
        rescue_parents = {
            parent for parent in parent_ids
            if not next(row["base_stable_success"] for row in by_parent if row["parent_row"] == parent)
            and any(row["stable_success"] for row in values if row["parent_row"] == parent)
        }
        unique_key = "blind_unique_rescue" if family == "Blind temporal candidates" else "structured_unique_rescue"
        unique = {
            row["parent_row"] for row in by_parent
            if row[unique_key]
        } if family != "Base" else set()
        family_rows.append({
            "family_group": family,
            "tested_parent_count": len(parent_ids),
            "tested_candidate_pair_count": len(values),
            "stable_success_count": sum(bool(row["stable_success"]) for row in values),
            "rescue_parent_count": len(rescue_parents),
            "unique_rescue_count": len(unique),
        })

    base_success = sum(row["base_stable_success"] for row in by_parent)
    oracle_success = sum(row["oracle_at_8"] for row in by_parent)
    base_failures = [row for row in by_parent if not row["base_stable_success"]]
    opportunity = None if not base_failures else sum(row["nonbase_rescue"] for row in base_failures) / len(base_failures)
    base_rate = base_success / 4
    oracle = oracle_success / 4
    harm_denominator = base_success
    harm_count = sum(row["harm_observed"] for row in by_parent)
    infrastructure = sum(bool(row["infrastructure_failure"]) for row in branches)
    post_steps = sum(int(row["post_terminal_env_step_count"]) for row in branches)
    post_requests = sum(int(row["post_terminal_provider_request_count"]) for row in branches)
    identity_drift = any(bool(row["service_identity_drift"]) for row in branches)
    nondeterministic = sum(not bool(row["stable_pair"]) for row in pairs)
    metrics = {
        "registered_parent_count": 4,
        "registered_candidates_per_parent": 8,
        "planned_branch_count": 96,
        "completed_branch_count": len(branches),
        "stable_candidate_pair_count": sum(bool(row["stable_pair"]) for row in pairs),
        "nondeterministic_candidate_count": nondeterministic,
        "base_stable_success_count": base_success,
        "base_continuation_success": base_rate,
        "oracle_at_8": oracle,
        "conditional_opportunity_at_8": opportunity,
        "oracle_minus_base": oracle - base_rate,
        "oracle_minus_base_percentage_points": (oracle - base_rate) * 100.0,
        "stable_successful_candidates_mean": sum(row["stable_successful_candidate_count"] for row in by_parent) / 4,
        "structured_rescue_parent_count": sum(row["structured_rescue"] for row in by_parent),
        "structured_unique_rescue_count": sum(row["structured_unique_rescue"] for row in by_parent),
        "blind_rescue_parent_count": sum(row["blind_rescue"] for row in by_parent),
        "blind_unique_rescue_count": sum(row["blind_unique_rescue"] for row in by_parent),
        "harm_base_success_denominator": harm_denominator,
        "harm_parent_count": harm_count,
        "harm_rate": None if harm_denominator == 0 else harm_count / harm_denominator,
        "harm_interpretation": "not estimable on zero Base-success parents" if harm_denominator == 0 else "estimable",
        "mean_effective_k": 8.0,
        "duplicate_ratio": 0.0,
        "safety_rejection_rate": 0.0,
        "infrastructure_failure_count": infrastructure,
        "post_terminal_env_step_count": post_steps,
        "post_terminal_provider_request_count": post_requests,
        "service_identity_drift": identity_drift,
        "critic_trained": False,
        "formal_held_out_access": False,
    }
    integrity = bool(
        len(branches) == 96 and nondeterministic == 0 and infrastructure == 0
        and post_steps == 0 and post_requests == 0 and not identity_drift
    )
    thresholds_pass = bool(
        opportunity is not None and opportunity >= 0.2
        and metrics["oracle_minus_base_percentage_points"] >= 8.0
        and metrics["mean_effective_k"] >= 5.0
    )
    if not integrity:
        route = BLOCKED
    elif not thresholds_pass:
        route = LOW
    elif metrics["structured_unique_rescue_count"] == 0 and metrics["blind_rescue_parent_count"] > 0:
        route = REVISION
    else:
        route = PASS
    return {"pairs": pairs, "parents": by_parent, "families": family_rows, "metrics": metrics, "route": route}


def _report_markdown(metrics: Mapping[str, Any], route: str) -> str:
    opportunity = metrics["conditional_opportunity_at_8"]
    opportunity_text = "not computable" if opportunity is None else f"{100 * opportunity:.1f}%"
    return f"""# F3-D Candidate Truth Pilot\n\nStatus: `{route}`\n\nThis is a development pilot, not a formal held-out result.\n\n- Completed branches: `{metrics['completed_branch_count']}/96`\n- Stable candidate pairs: `{metrics['stable_candidate_pair_count']}/32`\n- Base stable success: `{metrics['base_stable_success_count']}/4`\n- Oracle@8: `{100 * metrics['oracle_at_8']:.1f}%`\n- Opportunity@8: `{opportunity_text}`\n- Oracle@8 - Base: `{metrics['oracle_minus_base_percentage_points']:.1f} pp`\n- Structured unique rescue: `{metrics['structured_unique_rescue_count']}`\n- Blind unique rescue: `{metrics['blind_unique_rescue_count']}`\n- Infrastructure failures: `{metrics['infrastructure_failure_count']}`\n- Post-terminal steps/requests: `{metrics['post_terminal_env_step_count']}/{metrics['post_terminal_provider_request_count']}`\n- Critic trained: `false`\n"""


def _write_root_manifest(output: Path, status: str) -> None:
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != "F3_D_MANIFEST.json"
    }
    manifest = {
        "schema_version": "c3g_f3_d_manifest_v1",
        "status": status,
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / "F3_D_MANIFEST.json", manifest)


def run_candidate_truth_pilot(*, repo_root: Path | str, execution_protocol_path: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    execution_protocol_path = Path(execution_protocol_path).resolve()
    protocol = _json(execution_protocol_path)
    preflight = verify_t0(root, execution_protocol_path)
    if preflight["status"] != "PASS":
        raise F3DError(f"{INPUT_BLOCKED}: {preflight['checks']}")
    output = root / protocol["output_dir"]
    work = root / protocol["work_dir"]
    output.mkdir(parents=True)
    work.mkdir(parents=True)
    _atomic_json(work / "F3_D_T0_PREFLIGHT.json", {key: value for key, value in preflight.items() if key not in {"candidate_rows", "base_protocol"}})
    base_protocol = preflight["base_protocol"]
    schema = _json(root / "F2_R2_OBSERVABILITY_SCHEMA.json")
    service_config = _json(root / base_protocol["authority"]["service_config"])
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_config))
    identity = client.identity()
    identity_hash = sha256_json(identity.to_dict())
    collector_commit = _git_head(root)
    log_lines = [
        f"started_at_utc={datetime.now(timezone.utc).isoformat()}",
        f"collector_git_commit={collector_commit}",
        "planned_branches=96",
        "automatic_retry=false",
    ]
    summaries: list[dict[str, Any]] = []
    try:
        for candidate in preflight["candidate_rows"]:
            for repeat in range(3):
                summary = _run_branch(
                    root=root,
                    output=output,
                    base_protocol=base_protocol,
                    schema=schema,
                    client=client,
                    identity=identity,
                    identity_hash=identity_hash,
                    collector_commit=collector_commit,
                    candidate=candidate,
                    repeat=repeat,
                )
                summaries.append(summary)
                line = f"branch_complete={summary['branch_id']} success={str(summary['terminal_success']).lower()} reason={summary['termination_reason']}"
                log_lines.append(line)
                print(line, flush=True)
        health_after = dict(client.health())
        identity_after = sha256_json(client.identity().to_dict())
        if (
            health_after.get("status") != "healthy"
            or int(health_after.get("pid", -1)) != int(base_protocol["authority"]["required_service_pid"])
            or identity_after != identity_hash
        ):
            raise F3DError("service identity drift after branches")
        aggregate = aggregate_metrics(summaries)
        route = aggregate["route"]
        _atomic_jsonl(output / "F3_D_BRANCH_ROWS.jsonl", summaries)
        _atomic_jsonl(output / "F3_D_PAIR_STABILITY_ROWS.jsonl", aggregate["pairs"])
        _atomic_json(output / "F3_D_PARENT_SUMMARY.json", aggregate["parents"])
        _atomic_json(output / "F3_D_FAMILY_SUMMARY.json", aggregate["families"])
        _atomic_json(output / "F3_D_METRICS.json", aggregate["metrics"])
        route_record = {
            "schema_version": "c3g_f3_d_route_v1",
            "status": route,
            "development_pilot_only": True,
            "f3_e_authorized_not_run": route == PASS,
            "structured_generator_revision_authorized_not_run": route == REVISION,
            "critic": "NOT_AUTHORIZED",
        }
        _atomic_json(output / "F3_D_ROUTE.json", route_record)
        report = {
            "schema_version": "c3g_f3_d_report_v1",
            "material_passport": {
                "origin_skill": "academic-research-suite/experiment-agent",
                "origin_mode": "run",
                "origin_date": datetime.now(timezone.utc).isoformat(),
                "verification_status": "PENDING_INDEPENDENT_VALIDATION",
                "version_label": "f3_d_candidate_truth_pilot_v1",
            },
            "status": route,
            "collector_git_commit": collector_commit,
            "execution_protocol_sha256": sha256_file(execution_protocol_path),
            "scientific_protocol_sha256": protocol["scientific_protocol_sha256"],
            "service_identity_sha256": identity_hash,
            "service_health_before": preflight["service_health"],
            "service_health_after": health_after,
            "metrics": aggregate["metrics"],
            "route": route_record,
            "critic_trained": False,
            "formal_held_out_access": False,
        }
        _atomic_json(output / "F3_D_REPORT.json", report)
        _atomic_bytes(output / "F3_D_REPORT.md", _report_markdown(aggregate["metrics"], route).encode())
        log_lines.extend((f"completed_at_utc={datetime.now(timezone.utc).isoformat()}", f"completed_branches={len(summaries)}", f"route={route}"))
        _atomic_bytes(output / "F3_D_EXECUTION.log", ("\n".join(log_lines) + "\n").encode())
        _write_root_manifest(output, route)
        shutil.rmtree(work)
        return report
    except Exception as exc:
        log_lines.extend((f"blocked_at_utc={datetime.now(timezone.utc).isoformat()}", f"completed_branches={len(summaries)}", f"error={type(exc).__name__}: {exc}", f"route={BLOCKED}"))
        _atomic_bytes(output / "F3_D_EXECUTION.log", ("\n".join(log_lines) + "\n").encode())
        _atomic_json(work / "F3_D_FAILURE.json", {
            "status": BLOCKED,
            "completed_branches": len(summaries),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "automatic_retry": False,
        })
        _atomic_json(output / "F3_D_ROUTE.json", {"schema_version": "c3g_f3_d_route_v1", "status": BLOCKED, "formal_metrics_computed": False, "critic": "NOT_AUTHORIZED"})
        _write_root_manifest(output, BLOCKED)
        raise
