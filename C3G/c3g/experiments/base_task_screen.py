"""F0-T4 base-policy-only LIBERO task screening.

No candidate generator is imported or called by this module.  Task selection
uses only frozen base-policy terminal rollouts from the registered screen.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA = "c3g_f0_t4_base_only_task_screen_v1"
PASS_STATUS = "F0_T4_BASE_ONLY_TASK_SELECTED"


class BaseTaskScreenError(RuntimeError):
    pass


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise BaseTaskScreenError(f"JSON object required: {path}")
    return value


def validate_config(config: Mapping[str, Any]) -> None:
    expected = {
        "schema_version": SCHEMA,
        "device": "cpu",
        "suite": "libero_spatial",
        "task_ids": [0, 1, 2, 3, 4, 5],
        "episode_indices": list(range(8)),
        "execution_prefix": 10,
        "max_steps": 400,
        "policy_seed": 0,
        "observation_size": 64,
        "settle_steps": 10,
        "renderer_offsamples": 0,
        "candidate_generation": False,
        "eligible_success_rate_min": 0.30,
        "eligible_success_rate_max": 0.75,
        "minimum_base_failures": 4,
    }
    mismatches = {
        key: {"expected": expected_value, "observed": config.get(key)}
        for key, expected_value in expected.items()
        if config.get(key) != expected_value
    }
    if mismatches:
        raise BaseTaskScreenError(f"F0-T4 config differs from registered protocol: {mismatches}")
    for key in ("service_config", "output_dir", "required_service_identity_sha256"):
        value = str(config.get(key, "")).strip()
        if not value or value.upper() == "UNKNOWN":
            raise BaseTaskScreenError(f"F0-T4 config field is not explicit: {key}")


def summarize_tasks(
    rollout_rows: Sequence[Mapping[str, Any]], config: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    summaries: list[dict[str, Any]] = []
    expected_states = len(config["episode_indices"])
    for task_id in config["task_ids"]:
        rows = [row for row in rollout_rows if int(row["task_id"]) == int(task_id)]
        if len(rows) != expected_states:
            raise BaseTaskScreenError(f"task {task_id} does not have the frozen state count")
        successes = sum(bool(row["terminal_success"]) for row in rows)
        failures = len(rows) - successes
        abnormalities = sum(bool(row["environment_abnormal"]) for row in rows)
        inactive_failures = sum(
            (not bool(row["terminal_success"]))
            and bool(row["obvious_language_goal_error_proxy"])
            for row in rows
        )
        rate = successes / len(rows)
        eligible = bool(
            config["eligible_success_rate_min"] <= rate <= config["eligible_success_rate_max"]
            and failures >= int(config["minimum_base_failures"])
            and abnormalities == 0
            and inactive_failures == 0
        )
        summaries.append(
            {
                "task_id": int(task_id),
                "task_instruction": str(rows[0]["task_instruction"]),
                "parent_count": len(rows),
                "success_count": successes,
                "failure_count": failures,
                "success_rate": rate,
                "environment_abnormal_count": abnormalities,
                "obvious_language_goal_error_proxy_count": inactive_failures,
                "eligible_primary_gate": eligible,
            }
        )
    eligible_rows = [row for row in summaries if row["eligible_primary_gate"]]
    selected = (
        min(eligible_rows, key=lambda row: (abs(row["success_rate"] - 0.5), row["task_id"]))
        if eligible_rows
        else None
    )
    return summaries, selected


def _git_state(root: Path) -> tuple[str, bool, list[str]]:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=False
    )
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=False
    )
    if commit.returncode or status.returncode:
        raise BaseTaskScreenError("git state is unavailable")
    rows = status.stdout.splitlines()
    return commit.stdout.strip(), not rows, rows


def run_base_task_screen(*, config_path: Path | str, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    path = Path(config_path).resolve()
    config = _load_json(path)
    validate_config(config)
    commit, clean, porcelain = _git_state(root)
    if not clean:
        raise BaseTaskScreenError(f"F0-T4 requires a clean commit: {porcelain}")
    output = root / str(config["output_dir"])
    temporary = output.with_name(f".{output.name}.tmp")
    if output.exists() or temporary.exists():
        raise BaseTaskScreenError("F0-T4 output or temporary output already exists")

    service_config = ExternalPolicyServiceConfig.from_mapping(
        _load_json(root / str(config["service_config"]))
    )
    client = ExternalPolicyServiceClient(service_config)
    identity = client.identity()
    identity_hash = sha256_json(identity.to_dict())
    if identity_hash != config["required_service_identity_sha256"]:
        raise BaseTaskScreenError("frozen service identity differs from F0-T4 config")

    rollout_rows: list[dict[str, Any]] = []
    step_rows: list[dict[str, Any]] = []
    for task_id in config["task_ids"]:
        for episode_index in config["episode_indices"]:
            environment_seed = int(config["environment_seed_base"]) + 100 * int(task_id) + int(
                episode_index
            )
            adapter = LiberoSimulationAdapter(
                LiberoAdapterConfig(
                    suite=str(config["suite"]),
                    task_id=int(task_id),
                    episode_index=int(episode_index),
                    seed=environment_seed,
                    observation_size=int(config["observation_size"]),
                    settle_steps=int(config["settle_steps"]),
                    renderer_offsamples=int(config["renderer_offsamples"]),
                )
            )
            try:
                adapter.reset()
                total_steps = 0
                decision_index = 0
                action_sequence: list[dict[str, Any]] = []
                max_motion = 0.0
                termination_reason = "max_steps"
                while total_steps < int(config["max_steps"]):
                    observation_bytes = stable_observation_bytes(adapter.current_observation())
                    observation_hash = hashlib.sha256(observation_bytes).hexdigest()
                    request_id = (
                        f"f0-t4:{commit[:12]}:task-{task_id}:episode-{episode_index}:"
                        f"decision-{decision_index}"
                    )
                    raw, post, environment, metadata = client.infer(
                        observation_bytes=observation_bytes,
                        instruction=adapter.task_instruction,
                        deterministic_seed=int(config["policy_seed"]),
                        request_id=request_id,
                    )
                    if metadata["identity_sha256"] != identity_hash:
                        raise BaseTaskScreenError("service identity changed during F0-T4")
                    if metadata["observation_hash"] != observation_hash:
                        raise BaseTaskScreenError("service observation echo changed during F0-T4")
                    remaining = int(config["max_steps"]) - total_steps
                    prefix = min(int(config["execution_prefix"]), remaining)
                    action = ActionChunk(
                        environment,
                        identity.chunk_size,
                        7,
                        identity.action_space,
                        identity.normalization_id,
                    )
                    max_motion = max(max_motion, float(np.max(np.abs(environment[:, :6]))))
                    result = adapter.step_action_chunk(action, execution_prefix=prefix)
                    total_steps += int(result.steps_executed)
                    step = {
                        "task_id": int(task_id),
                        "episode_index": int(episode_index),
                        "environment_seed": environment_seed,
                        "decision_index": decision_index,
                        "request_id": metadata["request_id"],
                        "identity_sha256": metadata["identity_sha256"],
                        "observation_hash": observation_hash,
                        "raw_action_hash": metadata["raw_action_hash"],
                        "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                        "environment_action_hash": metadata["environment_action_hash"],
                        "executed_prefix_hash": action_array_hash(environment[:prefix]),
                        "steps_executed": int(result.steps_executed),
                        "cumulative_steps": total_steps,
                        "terminal_success": bool(result.terminal_success),
                        "terminated": bool(result.terminated),
                    }
                    step_rows.append(step)
                    action_sequence.append(
                        {
                            "raw": metadata["raw_action_hash"],
                            "postprocessed": metadata["postprocessed_action_hash"],
                            "environment": metadata["environment_action_hash"],
                            "executed_prefix": step["executed_prefix_hash"],
                            "steps_executed": step["steps_executed"],
                        }
                    )
                    decision_index += 1
                    if result.terminated:
                        termination_reason = (
                            "terminal_success" if result.terminal_success else "environment_done"
                        )
                        break
                    if result.steps_executed <= 0:
                        raise BaseTaskScreenError("base rollout made no progress")
                success = bool(adapter.get_terminal_success())
                rollout_rows.append(
                    {
                        "task_id": int(task_id),
                        "task_instruction": adapter.task_instruction,
                        "episode_index": int(episode_index),
                        "environment_seed": environment_seed,
                        "terminal_success": success,
                        "termination_reason": termination_reason,
                        "step_count": total_steps,
                        "decision_count": decision_index,
                        "action_sequence_hash": sha256_json(action_sequence),
                        "final_state_hash": adapter.state_closure_hash(),
                        "environment_abnormal": False,
                        "obvious_language_goal_error_proxy": bool(not success and max_motion < 1e-6),
                        "max_nongripper_action_abs": max_motion,
                        "failure_signals": dict(adapter.get_failure_signals()),
                    }
                )
            finally:
                adapter.close()

    summaries, selected = summarize_tasks(rollout_rows, config)
    status = PASS_STATUS if selected is not None else "F0_T4_NO_ELIGIBLE_TASK"
    report = {
        "schema_version": SCHEMA,
        "status": status,
        "collector_git_commit": commit,
        "config_sha256": sha256_file(path),
        "service_identity_sha256": identity_hash,
        "candidate_generation_used": False,
        "critic_used": False,
        "legacy_cache_used": False,
        "local_policy_loaded": False,
        "service_started_by_collector": False,
        "task_count": len(config["task_ids"]),
        "parent_count": len(rollout_rows),
        "task_summaries": summaries,
        "selected_primary_gate_task": selected,
    }

    temporary.mkdir(parents=True)
    (temporary / "config.snapshot.json").write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (temporary / "base_rollouts.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rollout_rows),
        encoding="utf-8",
    )
    (temporary / "base_step_rows.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in step_rows),
        encoding="utf-8",
    )
    (temporary / "task_screen_summary.json").write_text(
        json.dumps(summaries, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (temporary / "F0_T4_REPORT.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    files = {
        str(item.relative_to(temporary)): sha256_file(item)
        for item in sorted(temporary.iterdir())
        if item.is_file()
    }
    manifest = {"schema_version": SCHEMA, "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    (temporary / "F0_T4_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(output)
    return report


def validate_output(output_dir: Path | str) -> dict[str, Any]:
    root = Path(output_dir)
    report = _load_json(root / "F0_T4_REPORT.json")
    manifest = _load_json(root / "F0_T4_MANIFEST.json")
    if report.get("schema_version") != SCHEMA or manifest.get("schema_version") != SCHEMA:
        raise BaseTaskScreenError("F0-T4 schema mismatch")
    for relative, expected in manifest.get("files_sha256", {}).items():
        if sha256_file(root / relative) != expected:
            raise BaseTaskScreenError(f"F0-T4 artifact hash mismatch: {relative}")
    rows = [json.loads(line) for line in (root / "base_rollouts.jsonl").read_text().splitlines()]
    if len(rows) != 48 or report.get("parent_count") != 48:
        raise BaseTaskScreenError("F0-T4 parent count mismatch")
    if report.get("candidate_generation_used") or report.get("critic_used"):
        raise BaseTaskScreenError("F0-T4 used a prohibited component")
    return report
