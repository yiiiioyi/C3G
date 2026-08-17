"""Atomic Base-only difficulty screen for official Position tasks."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.experiments.position_policy_contract import (
    POLICY_PROTOCOL,
    validate_policy_response,
)
from c3g.experiments.position_restore_gate import array_identity_hash
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero import _load_init_states
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
)
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA = "c3g_f2_t4_position_base_screen_v1"
SELECTED = "POSITION_BASE_TASK_SELECTED"
TOO_EASY = "DATASET_TOO_EASY"
NOT_RESCUABLE = "DATASET_NOT_ACTION_RESCUABLE"


class PositionBaseScreenError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise PositionBaseScreenError(f"required JSON missing: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise PositionBaseScreenError(f"JSON object required: {path}")
    return value


def validate_config(config: Mapping[str, Any]) -> None:
    expected = {
        "schema_version": SCHEMA,
        "device": "cpu",
        "suite_order": ["libero_spatial_swap", "libero_goal_swap"],
        "task_ids": list(range(6)),
        "episode_indices": list(range(6)),
        "total_episodes": 72,
        "policy_seed": 0,
        "execution_prefix": 10,
        "max_steps": 400,
        "eligible_success_rate_min": 0.20,
        "eligible_success_rate_max": 0.70,
        "preferred_success_rate_min": 0.30,
        "preferred_success_rate_max": 0.60,
        "selection_target_success_rate": 0.45,
        "minimum_base_failures": 4,
        "required_policy_protocol": POLICY_PROTOCOL,
        "candidate_generation": False,
        "critic": False,
        "selector": False,
        "legacy_cache": False,
        "local_policy": False,
    }
    mismatches = {
        key: {"expected": value, "actual": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise PositionBaseScreenError(f"F2-T4 frozen config mismatch: {mismatches}")


def environment_seed(
    config: Mapping[str, Any], suite_index: int, task_id: int, episode_index: int
) -> int:
    return (
        int(config["environment_seed_base"])
        + int(suite_index) * 10000
        + int(task_id) * 100
        + int(episode_index)
    )


def summarize_position_tasks(
    rollout_rows: Sequence[Mapping[str, Any]], config: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    expected_per_task = len(config["episode_indices"])
    summaries: list[dict[str, Any]] = []
    for suite_index, suite in enumerate(config["suite_order"]):
        for task_id in config["task_ids"]:
            rows = [
                row
                for row in rollout_rows
                if row["suite"] == suite and int(row["task_id"]) == int(task_id)
            ]
            if len(rows) != expected_per_task:
                raise PositionBaseScreenError(
                    f"screen task has incomplete parents: {suite}/{task_id}"
                )
            successes = sum(bool(row["terminal_success"]) for row in rows)
            failures = len(rows) - successes
            rate = successes / len(rows)
            infrastructure_failures = sum(
                int(row["infrastructure_failure_count"]) for row in rows
            )
            action_rejections = sum(
                int(row["policy_action_rejection_count"]) for row in rows
            )
            eligible = bool(
                float(config["eligible_success_rate_min"])
                <= rate
                <= float(config["eligible_success_rate_max"])
                and failures >= int(config["minimum_base_failures"])
                and infrastructure_failures == 0
                and action_rejections == 0
            )
            summaries.append(
                {
                    "suite": suite,
                    "suite_index": suite_index,
                    "task_id": int(task_id),
                    "task_instruction": rows[0]["task_instruction"],
                    "task_definition_identity_sha256": rows[0][
                        "task_definition_identity_sha256"
                    ],
                    "parent_count": len(rows),
                    "success_count": successes,
                    "failure_count": failures,
                    "success_rate": rate,
                    "preferred_range": bool(
                        float(config["preferred_success_rate_min"])
                        <= rate
                        <= float(config["preferred_success_rate_max"])
                    ),
                    "eligible_primary_task": eligible,
                    "infrastructure_failure_count": infrastructure_failures,
                    "policy_action_rejection_count": action_rejections,
                    "provider_request_count": sum(
                        int(row["provider_request_count"]) for row in rows
                    ),
                    "pose_clipped_component_count": sum(
                        int(row["pose_clipped_component_count"]) for row in rows
                    ),
                    "mean_steps": float(
                        np.mean([int(row["step_count"]) for row in rows])
                    ),
                    "mean_decisions": float(
                        np.mean([int(row["decision_count"]) for row in rows])
                    ),
                    "valid_progress_proxy_count": sum(
                        bool(row["valid_progress_proxy"]) for row in rows
                    ),
                }
            )
    eligible = [row for row in summaries if row["eligible_primary_task"]]
    selected = (
        min(
            eligible,
            key=lambda row: (
                abs(
                    float(row["success_rate"])
                    - float(config["selection_target_success_rate"])
                ),
                int(row["suite_index"]),
                int(row["task_id"]),
            ),
        )
        if eligible
        else None
    )
    if selected is not None:
        status = SELECTED
    elif all(
        float(row["success_rate"]) < float(config["all_extremely_low_threshold"])
        for row in summaries
    ) and sum(int(row["valid_progress_proxy_count"]) for row in summaries) == 0:
        status = NOT_RESCUABLE
    else:
        status = TOO_EASY
    return summaries, selected, status


def _atomic_text(path: Path, value: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def _write_episode(
    work: Path,
    *,
    suite_index: int,
    suite: str,
    task_id: int,
    episode_index: int,
    summary: Mapping[str, Any],
    steps: Sequence[Mapping[str, Any]],
) -> None:
    root = work / "episodes"
    root.mkdir(parents=True, exist_ok=True)
    name = (
        f"suite-{suite_index:02d}-{suite}-task-{task_id:02d}-episode-{episode_index:02d}"
    )
    final = root / name
    temporary = root / f".{name}.tmp"
    if final.exists() or temporary.exists():
        raise PositionBaseScreenError(f"episode output exists: {name}")
    temporary.mkdir()
    _atomic_json(temporary / "episode_summary.json", dict(summary))
    _atomic_text(
        temporary / "step_rows.jsonl",
        "".join(json.dumps(dict(row), sort_keys=True) + "\n" for row in steps),
    )
    manifest = {
        "schema_version": SCHEMA,
        "suite": suite,
        "task_id": task_id,
        "episode_index": episode_index,
        "bundle_complete": True,
        "files_sha256": {
            item.name: sha256_file(item)
            for item in sorted(temporary.iterdir())
            if item.is_file()
        },
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(temporary / "EPISODE_MANIFEST.json", manifest)
    temporary.replace(final)


def _run_episode(
    *,
    root: Path,
    config: Mapping[str, Any],
    client: ExternalPolicyServiceClient,
    identity: Any,
    identity_sha256: str,
    expected_task_identities: Mapping[tuple[str, int], str],
    commit: str,
    suite_index: int,
    suite: str,
    task_id: int,
    episode_index: int,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    seed = environment_seed(config, suite_index, task_id, episode_index)
    adapter = PositionTaskTransplantAdapter(
        PositionTaskTransplantConfig(
            suite=suite,
            task_id=task_id,
            episode_index=episode_index,
            seed=seed,
            code_root=Path(config["code_root"]),
            data_root=Path(config["data_root"]),
            identity_path=root / config["benchmark_identity_path"],
            canonical_runtime_root=Path(config["canonical_runtime_root"]),
            observation_size=int(config["observation_size"]),
            settle_steps=int(config["settle_steps"]),
            renderer_offsamples=int(config["renderer_offsamples"]),
            control_mode=config["control_mode"],
            max_episode_steps=int(config["max_episode_steps"]),
        )
    )
    steps: list[dict[str, Any]] = []
    try:
        adapter.reset()
        definition = adapter.task_definition
        if definition is None:
            raise PositionBaseScreenError("Position task definition missing")
        expected_task_sha = expected_task_identities[(suite, task_id)]
        if definition.identity["identity_sha256"] != expected_task_sha:
            raise PositionBaseScreenError("Position task-definition identity drift")
        init_table = _load_init_states(definition.init_state_path)
        init_row_sha = array_identity_hash(init_table[episode_index])
        initial_state_hash = adapter.state_closure_hash()
        initial_observation = stable_observation_bytes(adapter.current_observation())
        initial_observation_hash = hashlib.sha256(initial_observation).hexdigest()
        total_steps = 0
        decision_index = 0
        max_motion = 0.0
        pose_clip_count = 0
        gripper_sign_count = 0
        action_sequence: list[dict[str, Any]] = []
        termination_reason = "TIME_LIMIT"
        post_terminal_step_attempts = 0
        provider_calls_after_terminal = 0
        episode_done = False
        while total_steps < int(config["max_steps"]):
            if episode_done:
                raise PositionBaseScreenError(
                    "runner attempted policy request after terminal episode"
                )
            observation_bytes = stable_observation_bytes(adapter.current_observation())
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            request_id = (
                f"f2-t4:{commit[:12]}:suite-{suite_index}:task-{task_id}:"
                f"episode-{episode_index}:decision-{decision_index}"
            )
            raw, post, environment, metadata = client.infer(
                observation_bytes=observation_bytes,
                instruction=adapter.task_instruction,
                deterministic_seed=int(config["policy_seed"]),
                request_id=request_id,
                request_context={
                    "suite": suite,
                    "task_id": task_id,
                    "episode_index": episode_index,
                    "decision_index": decision_index,
                    "environment_step": total_steps,
                },
            )
            if metadata["identity_sha256"] != identity_sha256:
                raise PositionBaseScreenError("service identity drift during Base screen")
            contract = validate_policy_response(
                raw=raw,
                postprocessed=post,
                environment=environment,
                metadata=metadata,
                expected_identity=identity.to_dict(),
                observation_hash=observation_hash,
            )
            remaining = int(config["max_steps"]) - total_steps
            prefix = min(int(config["execution_prefix"]), remaining)
            result = adapter.step_action_chunk(
                ActionChunk(
                    environment,
                    identity.chunk_size,
                    7,
                    identity.action_space,
                    identity.normalization_id,
                ),
                execution_prefix=prefix,
            )
            total_steps += int(result.steps_executed)
            max_motion = max(max_motion, float(np.max(np.abs(environment[:, :6]))))
            pose_clip_count += int(contract["pose_clipped_component_count"])
            gripper_sign_count += int(contract["gripper_sign_component_count"])
            executed_hash = action_array_hash(environment[: result.steps_executed])
            runner_limit_reached = total_steps >= int(config["max_steps"])
            episode_done = bool(result.terminated or runner_limit_reached)
            decision_terminal_reason = result.terminal_reason
            if decision_terminal_reason is None and runner_limit_reached:
                decision_terminal_reason = "TIME_LIMIT"
            post_terminal_step_attempts += int(result.post_terminal_step_attempts)
            row = {
                "suite": suite,
                "suite_index": suite_index,
                "task_id": task_id,
                "episode_index": episode_index,
                "environment_seed": seed,
                "decision_index": decision_index,
                "request_id": request_id,
                "request_sha256": metadata["request_sha256"],
                "observation_hash": observation_hash,
                "identity_sha256": metadata["identity_sha256"],
                "policy_protocol": identity.policy_protocol_version,
                "raw_action_hash": metadata["raw_action_hash"],
                "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                "environment_action_hash": metadata["environment_action_hash"],
                "executed_prefix_hash": executed_hash,
                "pose_clipped_component_count": contract[
                    "pose_clipped_component_count"
                ],
                "gripper_sign_component_count": contract[
                    "gripper_sign_component_count"
                ],
                "steps_executed": int(result.steps_executed),
                "cumulative_steps": total_steps,
                "terminal_success": bool(result.terminal_success),
                "terminated": episode_done,
                "truncated": bool(result.truncated or runner_limit_reached),
                "terminal_reason": decision_terminal_reason,
                "environment_step": result.environment_step,
                "environment_horizon": result.environment_horizon,
                "returned_done": result.returned_done,
                "returned_terminated": result.returned_terminated,
                "returned_truncated": result.returned_truncated,
                "time_limit_reached": bool(
                    result.time_limit_reached or runner_limit_reached
                ),
                "info_keys": list(result.info_keys),
                "final_observation_hash": result.final_observation_hash,
                "final_state_closure_hash": result.final_state_hash,
                "post_terminal_step_attempts": result.post_terminal_step_attempts,
            }
            steps.append(row)
            action_sequence.append(
                {
                    "raw": metadata["raw_action_hash"],
                    "postprocessed": metadata["postprocessed_action_hash"],
                    "environment": metadata["environment_action_hash"],
                    "executed_prefix": executed_hash,
                    "steps_executed": int(result.steps_executed),
                }
            )
            decision_index += 1
            if episode_done:
                termination_reason = str(decision_terminal_reason)
                break
            if result.steps_executed <= 0:
                raise PositionBaseScreenError("Base episode made no progress")
        final_observation = stable_observation_bytes(adapter.current_observation())
        summary = {
            "suite": suite,
            "suite_index": suite_index,
            "task_id": task_id,
            "task_instruction": adapter.task_instruction,
            "episode_index": episode_index,
            "environment_seed": seed,
            "task_definition_identity_sha256": definition.identity["identity_sha256"],
            "position_init_state_identity_sha256": init_row_sha,
            "initial_state_closure_hash": initial_state_hash,
            "initial_observation_hash": initial_observation_hash,
            "terminal_success": bool(adapter.get_terminal_success()),
            "termination_reason": termination_reason,
            "step_count": total_steps,
            "decision_count": decision_index,
            "provider_request_count": decision_index,
            "action_sequence_hash": sha256_json(action_sequence),
            "final_state_closure_hash": adapter.state_closure_hash(),
            "final_observation_hash": hashlib.sha256(final_observation).hexdigest(),
            "pose_clipped_component_count": pose_clip_count,
            "gripper_sign_component_count": gripper_sign_count,
            "policy_action_rejection_count": 0,
            "infrastructure_failure_count": 0,
            "post_terminal_step_attempts": post_terminal_step_attempts,
            "provider_calls_after_terminal": provider_calls_after_terminal,
            "max_nongripper_action_abs": max_motion,
            "valid_progress_proxy": bool(total_steps > 0 and max_motion > 1e-6),
            "failure_signals": dict(adapter.get_failure_signals()),
        }
        return summary, steps
    finally:
        adapter.close()


def run_position_base_screen(
    *, config_path: Path | str, protocol_path: Path | str, repo_root: Path | str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    config_path = Path(config_path).resolve()
    protocol_path = Path(protocol_path).resolve()
    config = _json(config_path)
    protocol = _json(protocol_path)
    validate_config(config)
    for path_field, hash_field in (
        ("task_transplant_report", "task_transplant_report_sha256"),
        ("policy_contract_report", "policy_contract_report_sha256"),
        ("service_config", "service_config_sha256"),
    ):
        if sha256_file(root / config[path_field]) != config[hash_field]:
            raise PositionBaseScreenError(f"F2-T4 frozen input drift: {path_field}")
    if protocol.get("status") != "F2_T4_PROTOCOL_LOCKED_NOT_EXECUTED":
        raise PositionBaseScreenError("F2-T4 protocol not locked")
    if protocol.get("config_sha256") != sha256_file(config_path):
        raise PositionBaseScreenError("F2-T4 config hash drift")
    for relative, expected in protocol["source_sha256"].items():
        if sha256_file(root / relative) != expected:
            raise PositionBaseScreenError(f"F2-T4 source drift: {relative}")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip():
        raise PositionBaseScreenError("F2-T4 requires a clean commit")
    output = root / config["output_dir"]
    work = output.with_name(f".{output.name}.work")
    if output.exists() or work.exists():
        raise PositionBaseScreenError("F2-T4 output/work exists; refusing overwrite")
    work.mkdir(parents=True)
    _atomic_json(work / "config.snapshot.json", config)
    _atomic_json(work / "protocol.snapshot.json", protocol)

    t1_report = _json(root / config["task_transplant_report"])
    expected_task_identities = {
        (row["suite"], int(row["task_id"])): row["task_definition_identity"][
            "identity_sha256"
        ]
        for row in t1_report["task_rows"]
    }
    client = ExternalPolicyServiceClient(
        ExternalPolicyServiceConfig.from_mapping(_json(root / config["service_config"]))
    )
    identity = client.identity()
    identity_sha256 = sha256_json(identity.to_dict())
    if identity.policy_protocol_version != POLICY_PROTOCOL:
        raise PositionBaseScreenError("F2-T4 live service is not v3")
    if identity_sha256 != config["required_service_identity_sha256"]:
        raise PositionBaseScreenError("F2-T4 live service identity drift")

    rollout_rows: list[dict[str, Any]] = []
    all_steps: list[dict[str, Any]] = []
    for suite_index, suite in enumerate(config["suite_order"]):
        for task_id in config["task_ids"]:
            for episode_index in config["episode_indices"]:
                summary, steps = _run_episode(
                    root=root,
                    config=config,
                    client=client,
                    identity=identity,
                    identity_sha256=identity_sha256,
                    expected_task_identities=expected_task_identities,
                    commit=commit,
                    suite_index=suite_index,
                    suite=suite,
                    task_id=int(task_id),
                    episode_index=int(episode_index),
                )
                _write_episode(
                    work,
                    suite_index=suite_index,
                    suite=suite,
                    task_id=int(task_id),
                    episode_index=int(episode_index),
                    summary=summary,
                    steps=steps,
                )
                rollout_rows.append(summary)
                all_steps.extend(steps)
    if len(rollout_rows) != int(config["total_episodes"]):
        raise PositionBaseScreenError("F2-T4 did not complete 72 episodes")
    final_identity = client.identity().to_dict()
    if final_identity != identity.to_dict():
        raise PositionBaseScreenError("service identity drift after Base screen")
    summaries, selected, status = summarize_position_tasks(rollout_rows, config)
    report = {
        "schema_version": SCHEMA,
        "status": status,
        "collector_git_commit": commit,
        "config_sha256": sha256_file(config_path),
        "protocol_sha256": sha256_file(protocol_path),
        "service_identity": identity.to_dict(),
        "service_identity_sha256": identity_sha256,
        "service_identity_drift": False,
        "suite_count": 2,
        "task_count": 12,
        "episode_count": len(rollout_rows),
        "provider_request_count": len(all_steps),
        "policy_action_rejection_count": 0,
        "infrastructure_failure_count": 0,
        "terminal_reason_counts": {
            reason: sum(row["termination_reason"] == reason for row in rollout_rows)
            for reason in (
                "SUCCESS",
                "TIME_LIMIT",
                "ENV_TERMINATED_FAILURE",
                "ENV_TRUNCATED_FAILURE",
                "OTHER_TERMINAL_FAILURE",
            )
        },
        "success_count": sum(bool(row["terminal_success"]) for row in rollout_rows),
        "time_limit_failure_count": sum(
            row["termination_reason"] == "TIME_LIMIT" for row in rollout_rows
        ),
        "environment_terminated_failure_count": sum(
            row["termination_reason"]
            in {
                "ENV_TERMINATED_FAILURE",
                "ENV_TRUNCATED_FAILURE",
                "OTHER_TERMINAL_FAILURE",
            }
            for row in rollout_rows
        ),
        "post_terminal_step_attempts": sum(
            int(row["post_terminal_step_attempts"]) for row in rollout_rows
        ),
        "provider_calls_after_terminal": sum(
            int(row["provider_calls_after_terminal"]) for row in rollout_rows
        ),
        "pose_clipped_component_count": sum(
            int(row["pose_clipped_component_count"]) for row in rollout_rows
        ),
        "task_summaries": summaries,
        "selected_primary_task": selected,
        "task_selection_used_base_only": True,
        "candidate_outcomes_available_to_selector": False,
        "candidate_generation_used": False,
        "selector_or_critic_trained": False,
        "legacy_cache_used": False,
        "local_policy_loaded": False,
        "service_started_or_restarted_by_collector": False,
    }
    _atomic_text(
        work / "base_rollouts.jsonl",
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rollout_rows),
    )
    _atomic_text(
        work / "base_step_rows.jsonl",
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in all_steps),
    )
    _atomic_json(work / "task_screen_summary.json", summaries)
    _atomic_json(work / "F2_T4_REPORT.json", report)
    files = {
        str(item.relative_to(work)): sha256_file(item)
        for item in sorted(work.rglob("*"))
        if item.is_file()
    }
    manifest = {
        "schema_version": SCHEMA,
        "status": status,
        "f2_t5_authorized": selected is not None,
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(work / "F2_T4_MANIFEST.json", manifest)
    work.replace(output)
    return report


def validate_output(output_dir: Path | str) -> dict[str, Any]:
    output = Path(output_dir)
    report = _json(output / "F2_T4_REPORT.json")
    manifest = _json(output / "F2_T4_MANIFEST.json")
    if report.get("status") not in {SELECTED, TOO_EASY, NOT_RESCUABLE}:
        raise PositionBaseScreenError("F2-T4 status invalid")
    if report.get("episode_count") != 72 or report.get("task_count") != 12:
        raise PositionBaseScreenError("F2-T4 registered counts incomplete")
    if report.get("infrastructure_failure_count") or report.get(
        "policy_action_rejection_count"
    ):
        raise PositionBaseScreenError("F2-T4 contains infrastructure/action failures")
    episode_manifests = sorted((output / "episodes").glob("*/EPISODE_MANIFEST.json"))
    if len(episode_manifests) != 72:
        raise PositionBaseScreenError("F2-T4 atomic episode count incomplete")
    for path in episode_manifests:
        value = _json(path)
        if value.get("bundle_complete") is not True:
            raise PositionBaseScreenError("F2-T4 episode bundle incomplete")
        for relative, expected in value["files_sha256"].items():
            if sha256_file(path.parent / relative) != expected:
                raise PositionBaseScreenError("F2-T4 episode hash mismatch")
    for relative, expected in manifest["files_sha256"].items():
        if sha256_file(output / relative) != expected:
            raise PositionBaseScreenError(f"F2-T4 artifact hash mismatch: {relative}")
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if sha256_json(canonical) != manifest["manifest_sha256"]:
        raise PositionBaseScreenError("F2-T4 manifest hash mismatch")
    steps = [
        json.loads(line)
        for line in (output / "base_step_rows.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    if len(steps) != int(report["provider_request_count"]):
        raise PositionBaseScreenError("F2-T4 provider request accounting mismatch")
    return report
