"""Atomic, from-scratch frozen-policy-v3 F0-T4 base-only task screen."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.experiments.base_task_screen import summarize_tasks
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA = "c3g_f0_t4_base_only_task_screen_v3"
PASS_STATUS = "F0_T4_V3_BASE_ONLY_TASK_SELECTED"
NO_ELIGIBLE_STATUS = "F0_T4_V3_NO_ELIGIBLE_TASK"
V3_PROTOCOL = "c3g_frozen_policy_v3"
V3_TRANSFORM_ID = "libero_osc_pose_clip_panda_gripper_sign_v2"
V3_TRANSFORM_HASH = "0a10b74702f67f8c88664493df820bd78786c763cfe4964a1e624b3350efa883"


class BaseTaskScreenV3Error(RuntimeError):
    pass


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise BaseTaskScreenV3Error(f"required JSON missing: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise BaseTaskScreenV3Error(f"JSON object required: {path}")
    return value


def validate_config(config: Mapping[str, Any]) -> None:
    expected = {
        "schema_version": SCHEMA,
        "device": "cpu",
        "suite": "libero_spatial",
        "task_ids": list(range(6)),
        "episode_indices": list(range(8)),
        "execution_prefix": 10,
        "max_steps": 400,
        "policy_seed": 0,
        "observation_size": 64,
        "settle_steps": 10,
        "renderer_offsamples": 0,
        "candidate_generation": False,
        "critic": False,
        "eligible_success_rate_min": 0.30,
        "eligible_success_rate_max": 0.75,
        "minimum_base_failures": 4,
        "required_policy_protocol_version": V3_PROTOCOL,
        "output_dir": "outputs/f0_t4_base_only_task_screen_v3",
    }
    mismatches = {
        key: {"expected": value, "observed": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise BaseTaskScreenV3Error(f"F0-T4 v3 config mismatch: {mismatches}")
    for field in ("service_config", "required_service_identity_sha256"):
        value = str(config.get(field, "")).strip()
        if not value or value.upper() == "UNKNOWN":
            raise BaseTaskScreenV3Error(f"F0-T4 v3 config field is not explicit: {field}")
    if len(str(config["required_service_identity_sha256"])) != 64:
        raise BaseTaskScreenV3Error("F0-T4 v3 service identity SHA256 is malformed")


def _atomic_text(path: Path, value: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def write_episode_atomic(
    work_root: Path,
    *,
    task_id: int,
    episode_index: int,
    summary: Mapping[str, Any],
    steps: Sequence[Mapping[str, Any]],
) -> Path:
    episodes = work_root / "episodes"
    episodes.mkdir(parents=True, exist_ok=True)
    name = f"task-{int(task_id):02d}-episode-{int(episode_index):02d}"
    final = episodes / name
    temporary = episodes / f".{name}.tmp"
    if final.exists() or temporary.exists():
        raise BaseTaskScreenV3Error(f"episode output already exists: {name}")
    temporary.mkdir()
    _atomic_json(temporary / "episode_summary.json", dict(summary))
    _atomic_text(
        temporary / "step_rows.jsonl",
        "".join(json.dumps(dict(row), sort_keys=True) + "\n" for row in steps),
    )
    files = {
        item.name: sha256_file(item)
        for item in sorted(temporary.iterdir())
        if item.is_file()
    }
    episode_manifest = {
        "schema_version": SCHEMA,
        "task_id": int(task_id),
        "episode_index": int(episode_index),
        "bundle_complete": True,
        "files_sha256": files,
    }
    episode_manifest["manifest_sha256"] = sha256_json(episode_manifest)
    _atomic_json(temporary / "EPISODE_MANIFEST.json", episode_manifest)
    temporary.replace(final)
    return final


def _run_episode(
    *,
    config: Mapping[str, Any],
    client: ExternalPolicyServiceClient,
    identity: Any,
    identity_sha: str,
    commit: str,
    task_id: int,
    episode_index: int,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    environment_seed = int(config["environment_seed_base"]) + 100 * task_id + episode_index
    adapter = LiberoSimulationAdapter(
        LiberoAdapterConfig(
            suite=str(config["suite"]),
            task_id=task_id,
            episode_index=episode_index,
            seed=environment_seed,
            observation_size=int(config["observation_size"]),
            settle_steps=int(config["settle_steps"]),
            renderer_offsamples=int(config["renderer_offsamples"]),
        )
    )
    steps: list[dict[str, Any]] = []
    try:
        adapter.reset()
        total_steps = 0
        decision_index = 0
        action_sequence: list[dict[str, Any]] = []
        max_motion = 0.0
        pose_clip_count = 0
        gripper_sign_count = 0
        termination_reason = "max_steps"
        while total_steps < int(config["max_steps"]):
            observation_bytes = stable_observation_bytes(adapter.current_observation())
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            raw, post, environment, metadata = client.infer(
                observation_bytes=observation_bytes,
                instruction=adapter.task_instruction,
                deterministic_seed=int(config["policy_seed"]),
                request_id=(
                    f"f0-t4-v3:{commit[:12]}:task-{task_id}:episode-{episode_index}:"
                    f"decision-{decision_index}"
                ),
                request_context={
                    "task_id": task_id,
                    "episode_index": episode_index,
                    "decision_index": decision_index,
                    "environment_step": total_steps,
                },
            )
            if metadata["identity_sha256"] != identity_sha:
                raise BaseTaskScreenV3Error("service identity changed during F0-T4 v3")
            if metadata["observation_hash"] != observation_hash:
                raise BaseTaskScreenV3Error("observation echo changed during F0-T4 v3")
            if metadata["environment_action_transform_id"] != V3_TRANSFORM_ID:
                raise BaseTaskScreenV3Error("F0-T4 v3 transform ID changed")
            if metadata["environment_action_transform_hash"] != V3_TRANSFORM_HASH:
                raise BaseTaskScreenV3Error("F0-T4 v3 transform hash changed")
            if not (
                metadata["environment_pose_transform_exact"]
                and metadata["environment_gripper_transform_exact"]
                and metadata["environment_action_in_valid_range"]
            ):
                raise BaseTaskScreenV3Error("F0-T4 v3 environment transform failed")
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
            pose_clip_count += int(metadata["pose_clipped_component_count"])
            gripper_sign_count += int(metadata["gripper_sign_component_count"])
            row = {
                "task_id": task_id,
                "episode_index": episode_index,
                "environment_seed": environment_seed,
                "decision_index": decision_index,
                "request_id": metadata["request_id"],
                "request_sha256": metadata["request_sha256"],
                "identity_sha256": metadata["identity_sha256"],
                "policy_protocol_version": identity.policy_protocol_version,
                "observation_hash": observation_hash,
                "raw_action_hash": metadata["raw_action_hash"],
                "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                "environment_action_hash": metadata["environment_action_hash"],
                "executed_prefix_hash": action_array_hash(environment[:prefix]),
                "environment_action_transform_id": metadata[
                    "environment_action_transform_id"
                ],
                "environment_action_transform_hash": metadata[
                    "environment_action_transform_hash"
                ],
                "pose_clipped_component_count": int(
                    metadata["pose_clipped_component_count"]
                ),
                "gripper_sign_component_count": int(
                    metadata["gripper_sign_component_count"]
                ),
                "steps_executed": int(result.steps_executed),
                "cumulative_steps": total_steps,
                "terminal_success": bool(result.terminal_success),
                "terminated": bool(result.terminated),
            }
            steps.append(row)
            action_sequence.append(
                {
                    "raw": metadata["raw_action_hash"],
                    "postprocessed": metadata["postprocessed_action_hash"],
                    "environment": metadata["environment_action_hash"],
                    "executed_prefix": row["executed_prefix_hash"],
                    "steps_executed": result.steps_executed,
                }
            )
            decision_index += 1
            if result.terminated:
                termination_reason = (
                    "terminal_success" if result.terminal_success else "environment_done"
                )
                break
            if result.steps_executed <= 0:
                raise BaseTaskScreenV3Error("F0-T4 v3 rollout made no progress")
        success = bool(adapter.get_terminal_success())
        summary = {
            "task_id": task_id,
            "task_instruction": adapter.task_instruction,
            "episode_index": episode_index,
            "environment_seed": environment_seed,
            "terminal_success": success,
            "termination_reason": termination_reason,
            "step_count": total_steps,
            "decision_count": decision_index,
            "provider_request_count": decision_index,
            "action_sequence_hash": sha256_json(action_sequence),
            "final_state_hash": adapter.state_closure_hash(),
            "environment_abnormal": False,
            "obvious_language_goal_error_proxy": bool(not success and max_motion < 1e-6),
            "max_nongripper_action_abs": max_motion,
            "pose_clipped_component_count": pose_clip_count,
            "gripper_sign_component_count": gripper_sign_count,
            "policy_action_rejection_count": 0,
            "infrastructure_failure_count": 0,
            "failure_signals": dict(adapter.get_failure_signals()),
        }
        return summary, steps
    finally:
        adapter.close()


def _task_scientific_summary(
    task_rows: Sequence[Mapping[str, Any]], config: Mapping[str, Any]
) -> list[dict[str, Any]]:
    base, _ = summarize_tasks(task_rows, config)
    result: list[dict[str, Any]] = []
    for row in base:
        episodes = [x for x in task_rows if int(x["task_id"]) == int(row["task_id"])]
        result.append(
            {
                **row,
                "mean_steps": float(np.mean([int(x["step_count"]) for x in episodes])),
                "mean_decisions": float(
                    np.mean([int(x["decision_count"]) for x in episodes])
                ),
                "provider_request_count": sum(
                    int(x["provider_request_count"]) for x in episodes
                ),
                "pose_clipped_component_count": sum(
                    int(x["pose_clipped_component_count"]) for x in episodes
                ),
                "episodes_with_pose_clipping": sum(
                    int(x["pose_clipped_component_count"]) > 0 for x in episodes
                ),
                "policy_action_rejection_count": sum(
                    int(x["policy_action_rejection_count"]) for x in episodes
                ),
                "infrastructure_failure_count": sum(
                    int(x["infrastructure_failure_count"]) for x in episodes
                ),
            }
        )
    return result


def run_base_task_screen_v3(*, config_path: Path | str, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    path = Path(config_path).resolve()
    config = _load_json(path)
    validate_config(config)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.strip()
    porcelain = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    if porcelain:
        raise BaseTaskScreenV3Error(f"F0-T4 v3 requires a clean commit: {porcelain}")
    output = root / str(config["output_dir"])
    work = output.with_name(f".{output.name}.work")
    if output.exists() or work.exists():
        raise BaseTaskScreenV3Error("F0-T4 v3 output or work directory already exists")
    work.mkdir(parents=True)
    _atomic_json(work / "config.snapshot.json", config)

    client = ExternalPolicyServiceClient(
        ExternalPolicyServiceConfig.from_mapping(
            _load_json(root / str(config["service_config"]))
        )
    )
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    if identity.policy_protocol_version != V3_PROTOCOL:
        raise BaseTaskScreenV3Error("F0-T4 live service is not v3")
    if identity_sha != config["required_service_identity_sha256"]:
        raise BaseTaskScreenV3Error("F0-T4 live service identity differs from v3 config")
    if (
        identity.environment_action_transform_id != V3_TRANSFORM_ID
        or identity.environment_action_transform_hash != V3_TRANSFORM_HASH
    ):
        raise BaseTaskScreenV3Error("F0-T4 live v3 transform identity mismatch")

    rollout_rows: list[dict[str, Any]] = []
    all_steps: list[dict[str, Any]] = []
    for task_id in config["task_ids"]:
        for episode_index in config["episode_indices"]:
            summary, steps = _run_episode(
                config=config,
                client=client,
                identity=identity,
                identity_sha=identity_sha,
                commit=commit,
                task_id=int(task_id),
                episode_index=int(episode_index),
            )
            write_episode_atomic(
                work,
                task_id=int(task_id),
                episode_index=int(episode_index),
                summary=summary,
                steps=steps,
            )
            rollout_rows.append(summary)
            all_steps.extend(steps)

    task_summaries = _task_scientific_summary(rollout_rows, config)
    eligible = [row for row in task_summaries if row["eligible_primary_gate"]]
    selected = (
        min(eligible, key=lambda row: (abs(row["success_rate"] - 0.5), row["task_id"]))
        if eligible
        else None
    )
    status = PASS_STATUS if selected is not None else NO_ELIGIBLE_STATUS
    report = {
        "schema_version": SCHEMA,
        "status": status,
        "collector_git_commit": commit,
        "config_sha256": sha256_file(path),
        "policy_protocol_version": identity.policy_protocol_version,
        "service_identity_sha256": identity_sha,
        "service_identity": identity.to_dict(),
        "candidate_generation_used": False,
        "critic_used": False,
        "legacy_cache_used": False,
        "local_policy_loaded": False,
        "service_started_by_collector": False,
        "task_count": len(config["task_ids"]),
        "parent_count": len(rollout_rows),
        "provider_request_count": len(all_steps),
        "policy_action_rejection_count": 0,
        "infrastructure_failure_count": 0,
        "pose_clipped_component_count": sum(
            int(row["pose_clipped_component_count"]) for row in rollout_rows
        ),
        "episodes_with_pose_clipping": sum(
            int(row["pose_clipped_component_count"]) > 0 for row in rollout_rows
        ),
        "mean_steps": float(np.mean([int(row["step_count"]) for row in rollout_rows])),
        "mean_decisions": float(
            np.mean([int(row["decision_count"]) for row in rollout_rows])
        ),
        "task_summaries": task_summaries,
        "selected_primary_gate_task": selected,
    }
    _atomic_text(
        work / "base_rollouts.jsonl",
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rollout_rows),
    )
    _atomic_text(
        work / "base_step_rows.jsonl",
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in all_steps),
    )
    _atomic_json(work / "task_screen_summary.json", task_summaries)
    _atomic_json(work / "F0_T4_REPORT.json", report)
    files = {
        str(item.relative_to(work)): sha256_file(item)
        for item in sorted(work.rglob("*"))
        if item.is_file()
    }
    manifest = {"schema_version": SCHEMA, "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(work / "F0_T4_MANIFEST.json", manifest)
    work.replace(output)
    return report


def validate_output(output_dir: Path | str) -> dict[str, Any]:
    root = Path(output_dir)
    report = _load_json(root / "F0_T4_REPORT.json")
    manifest = _load_json(root / "F0_T4_MANIFEST.json")
    if report.get("schema_version") != SCHEMA or manifest.get("schema_version") != SCHEMA:
        raise BaseTaskScreenV3Error("F0-T4 v3 schema mismatch")
    if report.get("status") not in {PASS_STATUS, NO_ELIGIBLE_STATUS}:
        raise BaseTaskScreenV3Error("F0-T4 v3 status is invalid")
    if report.get("policy_protocol_version") != V3_PROTOCOL:
        raise BaseTaskScreenV3Error("F0-T4 output is not v3")
    if report.get("parent_count") != 48 or report.get("task_count") != 6:
        raise BaseTaskScreenV3Error("F0-T4 v3 fixed counts differ")
    if report.get("policy_action_rejection_count") or report.get(
        "infrastructure_failure_count"
    ):
        raise BaseTaskScreenV3Error("F0-T4 v3 contains action/infrastructure failures")
    for field in (
        "candidate_generation_used",
        "critic_used",
        "legacy_cache_used",
        "local_policy_loaded",
        "service_started_by_collector",
    ):
        if report.get(field):
            raise BaseTaskScreenV3Error(f"F0-T4 v3 prohibited field enabled: {field}")
    for relative, expected in manifest.get("files_sha256", {}).items():
        item = root / relative
        if not item.is_file() or sha256_file(item) != expected:
            raise BaseTaskScreenV3Error(f"F0-T4 v3 artifact hash mismatch: {relative}")
    canonical = {
        "schema_version": manifest["schema_version"],
        "status": manifest["status"],
        "files_sha256": manifest["files_sha256"],
    }
    if sha256_json(canonical) != manifest.get("manifest_sha256"):
        raise BaseTaskScreenV3Error("F0-T4 v3 manifest SHA256 mismatch")
    episode_manifests = sorted((root / "episodes").glob("*/EPISODE_MANIFEST.json"))
    if len(episode_manifests) != 48:
        raise BaseTaskScreenV3Error("F0-T4 v3 atomic episode count differs")
    for path in episode_manifests:
        value = _load_json(path)
        if value.get("bundle_complete") is not True:
            raise BaseTaskScreenV3Error("F0-T4 v3 episode is incomplete")
        for relative, expected in value.get("files_sha256", {}).items():
            item = path.parent / relative
            if not item.is_file() or sha256_file(item) != expected:
                raise BaseTaskScreenV3Error("F0-T4 v3 episode artifact hash mismatch")
    steps = [
        json.loads(line)
        for line in (root / "base_step_rows.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    if len(steps) != int(report["provider_request_count"]):
        raise BaseTaskScreenV3Error("F0-T4 provider request accounting differs")
    for row in steps:
        if row.get("policy_protocol_version") != V3_PROTOCOL:
            raise BaseTaskScreenV3Error("F0-T4 contains a non-v3 response")
        if row.get("identity_sha256") != report["service_identity_sha256"]:
            raise BaseTaskScreenV3Error("F0-T4 response identity drifted")
        if row.get("environment_action_transform_id") != V3_TRANSFORM_ID:
            raise BaseTaskScreenV3Error("F0-T4 response transform ID drifted")
        if row.get("environment_action_transform_hash") != V3_TRANSFORM_HASH:
            raise BaseTaskScreenV3Error("F0-T4 response transform hash drifted")
    return report
