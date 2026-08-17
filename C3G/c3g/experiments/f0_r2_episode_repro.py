"""Three-run v3 reproducibility gate for the original F0-T4 failed episode."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA = "c3g_f0_r2_episode_0_v3_reproducibility_v1"
PASS_STATUS = "F0_T4_EPISODE_0_V3_REPRODUCIBLE"
V3_PROTOCOL = "c3g_frozen_policy_v3"


class EpisodeReproducibilityError(RuntimeError):
    pass


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise EpisodeReproducibilityError(f"required JSON missing: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise EpisodeReproducibilityError(f"JSON object required: {path}")
    return value


def validate_config(config: Mapping[str, Any]) -> None:
    expected = {
        "device": "cpu",
        "suite": "libero_spatial",
        "task_id": 0,
        "episode_index": 0,
        "environment_seed": 20260720,
        "execution_prefix": 10,
        "max_steps": 400,
        "policy_seed": 0,
        "observation_size": 64,
        "settle_steps": 10,
        "renderer_offsamples": 0,
        "repeats": 3,
        "candidate_generation": False,
        "critic": False,
        "required_policy_protocol_version": V3_PROTOCOL,
        "output_dir": "outputs/f0_r2_episode_0_v3_reproducibility",
    }
    mismatches = {
        key: {"expected": value, "observed": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise EpisodeReproducibilityError(f"R2-T6 frozen config mismatch: {mismatches}")
    for field in ("service_config", "required_service_identity_sha256"):
        value = str(config.get(field, "")).strip()
        if not value or value.upper() == "UNKNOWN":
            raise EpisodeReproducibilityError(f"R2-T6 config field is not explicit: {field}")
    if len(str(config["required_service_identity_sha256"])) != 64:
        raise EpisodeReproducibilityError("R2-T6 service identity SHA256 is malformed")


def compare_repeats(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if len(rows) != 3:
        raise EpisodeReproducibilityError("R2-T6 requires exactly three complete repeats")
    fields = (
        "initial_state_hash",
        "initial_observation_hash",
        "terminal_success",
        "termination_reason",
        "step_count",
        "decision_count",
        "action_sequence_hash",
        "final_state_hash",
        "final_observation_hash",
        "failure_signals",
        "pose_clipped_component_count",
        "gripper_sign_component_count",
    )
    exact = {field: all(row[field] == rows[0][field] for row in rows) for field in fields}
    return {"exact_fields": exact, "all_exact": all(exact.values())}


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(dict(row), sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def run_episode_reproducibility(
    *, config_path: Path | str, repo_root: Path | str
) -> dict[str, Any]:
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
        raise EpisodeReproducibilityError(f"R2-T6 requires a clean commit: {porcelain}")
    output = root / str(config["output_dir"])
    temporary = output.with_name(f".{output.name}.tmp")
    if output.exists() or temporary.exists():
        raise EpisodeReproducibilityError("R2-T6 output or temporary output already exists")

    client = ExternalPolicyServiceClient(
        ExternalPolicyServiceConfig.from_mapping(
            _load_json(root / str(config["service_config"]))
        )
    )
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    if identity.policy_protocol_version != V3_PROTOCOL:
        raise EpisodeReproducibilityError("R2-T6 live policy service is not v3")
    if identity_sha != config["required_service_identity_sha256"]:
        raise EpisodeReproducibilityError("R2-T6 live service identity differs from frozen config")

    step_rows: list[dict[str, Any]] = []
    repeat_rows: list[dict[str, Any]] = []
    for repeat_index in range(int(config["repeats"])):
        adapter = LiberoSimulationAdapter(
            LiberoAdapterConfig(
                suite=str(config["suite"]),
                task_id=int(config["task_id"]),
                episode_index=int(config["episode_index"]),
                seed=int(config["environment_seed"]),
                observation_size=int(config["observation_size"]),
                settle_steps=int(config["settle_steps"]),
                renderer_offsamples=int(config["renderer_offsamples"]),
            )
        )
        try:
            adapter.reset()
            initial_state_hash = adapter.state_closure_hash()
            initial_observation = stable_observation_bytes(adapter.current_observation())
            initial_observation_hash = hashlib.sha256(initial_observation).hexdigest()
            total_steps = 0
            decision_index = 0
            action_sequence: list[dict[str, Any]] = []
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
                        f"f0-r2-t6:{commit[:12]}:repeat-{repeat_index}:"
                        f"decision-{decision_index}"
                    ),
                    request_context={
                        "task_id": 0,
                        "episode_index": 0,
                        "repeat_index": repeat_index,
                        "decision_index": decision_index,
                        "environment_step": total_steps,
                    },
                )
                if metadata["identity_sha256"] != identity_sha:
                    raise EpisodeReproducibilityError("R2-T6 service identity drifted")
                if metadata["observation_hash"] != observation_hash:
                    raise EpisodeReproducibilityError("R2-T6 observation echo drifted")
                if not (
                    metadata["environment_pose_transform_exact"]
                    and metadata["environment_gripper_transform_exact"]
                    and metadata["environment_action_in_valid_range"]
                ):
                    raise EpisodeReproducibilityError("R2-T6 v3 environment transform failed")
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
                pose_clip_count += int(metadata["pose_clipped_component_count"])
                gripper_sign_count += int(metadata["gripper_sign_component_count"])
                step_row = {
                    "repeat_index": repeat_index,
                    "decision_index": decision_index,
                    "request_id": metadata["request_id"],
                    "request_sha256": metadata["request_sha256"],
                    "observation_hash": observation_hash,
                    "identity_sha256": metadata["identity_sha256"],
                    "policy_protocol_version": identity.policy_protocol_version,
                    "environment_action_transform_id": metadata[
                        "environment_action_transform_id"
                    ],
                    "environment_action_transform_hash": metadata[
                        "environment_action_transform_hash"
                    ],
                    "raw_action_hash": metadata["raw_action_hash"],
                    "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                    "environment_action_hash": metadata["environment_action_hash"],
                    "executed_prefix_hash": action_array_hash(environment[:prefix]),
                    "pose_clipped_component_count": metadata[
                        "pose_clipped_component_count"
                    ],
                    "gripper_sign_component_count": metadata[
                        "gripper_sign_component_count"
                    ],
                    "steps_executed": int(result.steps_executed),
                    "cumulative_steps": total_steps,
                    "terminal_success": bool(result.terminal_success),
                    "terminated": bool(result.terminated),
                }
                step_rows.append(step_row)
                action_sequence.append(
                    {
                        "raw": metadata["raw_action_hash"],
                        "postprocessed": metadata["postprocessed_action_hash"],
                        "environment": metadata["environment_action_hash"],
                        "executed_prefix": step_row["executed_prefix_hash"],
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
                    raise EpisodeReproducibilityError("R2-T6 rollout made no progress")
            final_observation = stable_observation_bytes(adapter.current_observation())
            repeat_rows.append(
                {
                    "repeat_index": repeat_index,
                    "initial_state_hash": initial_state_hash,
                    "initial_observation_hash": initial_observation_hash,
                    "terminal_success": bool(adapter.get_terminal_success()),
                    "termination_reason": termination_reason,
                    "step_count": total_steps,
                    "decision_count": decision_index,
                    "action_sequence_hash": sha256_json(action_sequence),
                    "final_state_hash": adapter.state_closure_hash(),
                    "final_observation_hash": hashlib.sha256(final_observation).hexdigest(),
                    "failure_signals": dict(adapter.get_failure_signals()),
                    "pose_clipped_component_count": pose_clip_count,
                    "gripper_sign_component_count": gripper_sign_count,
                    "provider_call_count": decision_index,
                    "http_422_count": 0,
                }
            )
        finally:
            adapter.close()

    comparison = compare_repeats(repeat_rows)
    if not comparison["all_exact"]:
        raise EpisodeReproducibilityError("R2-T6 episode repeats are not exact")
    report = {
        "schema_version": SCHEMA,
        "status": PASS_STATUS,
        "collector_git_commit": commit,
        "config_sha256": sha256_file(path),
        "policy_protocol_version": identity.policy_protocol_version,
        "service_identity_sha256": identity_sha,
        "service_identity": identity.to_dict(),
        "repeat_count": len(repeat_rows),
        "all_exact": True,
        "comparison": comparison,
        "terminal_success": repeat_rows[0]["terminal_success"],
        "step_count": repeat_rows[0]["step_count"],
        "decision_count": repeat_rows[0]["decision_count"],
        "action_sequence_hash": repeat_rows[0]["action_sequence_hash"],
        "pose_clipped_component_count": repeat_rows[0][
            "pose_clipped_component_count"
        ],
        "gripper_sign_component_count": repeat_rows[0][
            "gripper_sign_component_count"
        ],
        "http_422_count": 0,
        "candidate_generation_used": False,
        "critic_used": False,
        "legacy_cache_used": False,
        "local_policy_loaded": False,
        "service_started_by_collector": False,
    }
    temporary.mkdir(parents=True)
    _write_json(temporary / "config.snapshot.json", config)
    _write_jsonl(temporary / "step_rows.jsonl", step_rows)
    _write_json(temporary / "repeat_summaries.json", repeat_rows)
    _write_json(temporary / "R2_T6_REPORT.json", report)
    files = {
        str(item.relative_to(temporary)): sha256_file(item)
        for item in sorted(temporary.iterdir())
        if item.is_file()
    }
    manifest = {"schema_version": SCHEMA, "status": PASS_STATUS, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _write_json(temporary / "R2_T6_MANIFEST.json", manifest)
    temporary.replace(output)
    return report


def validate_output(output_dir: Path | str) -> dict[str, Any]:
    root = Path(output_dir)
    report = _load_json(root / "R2_T6_REPORT.json")
    manifest = _load_json(root / "R2_T6_MANIFEST.json")
    if report.get("status") != PASS_STATUS or report.get("schema_version") != SCHEMA:
        raise EpisodeReproducibilityError("R2-T6 report is not PASS")
    if report.get("policy_protocol_version") != V3_PROTOCOL:
        raise EpisodeReproducibilityError("R2-T6 output is not v3")
    if report.get("repeat_count") != 3 or report.get("all_exact") is not True:
        raise EpisodeReproducibilityError("R2-T6 repeat gate is incomplete")
    if report.get("http_422_count") != 0:
        raise EpisodeReproducibilityError("R2-T6 output contains HTTP 422")
    for field in (
        "candidate_generation_used",
        "critic_used",
        "legacy_cache_used",
        "local_policy_loaded",
        "service_started_by_collector",
    ):
        if report.get(field):
            raise EpisodeReproducibilityError(f"R2-T6 prohibited field enabled: {field}")
    for relative, expected in manifest.get("files_sha256", {}).items():
        item = root / relative
        if not item.is_file() or sha256_file(item) != expected:
            raise EpisodeReproducibilityError(f"R2-T6 artifact hash mismatch: {relative}")
    canonical = {
        "schema_version": manifest["schema_version"],
        "status": manifest["status"],
        "files_sha256": manifest["files_sha256"],
    }
    if sha256_json(canonical) != manifest.get("manifest_sha256"):
        raise EpisodeReproducibilityError("R2-T6 manifest SHA256 mismatch")
    repeats = json.loads((root / "repeat_summaries.json").read_text(encoding="utf-8"))
    if not isinstance(repeats, list) or not compare_repeats(repeats)["all_exact"]:
        raise EpisodeReproducibilityError("R2-T6 repeat summaries are inconsistent")
    return report
