"""Exact F0-R1 replay of the frozen F0-T4 failing episode."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes, stable_snapshot_bytes
from c3g.experiments.diagnostic_journal import DecisionDiagnosticJournal
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
    PolicyServiceHTTPError,
    build_inference_payload,
    inference_request_body,
)
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_json


class F0R1DiagnosticError(RuntimeError):
    pass


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise F0R1DiagnosticError(f"JSON object required: {path}")
    return value


def validate_replay_config(config: Mapping[str, Any]) -> None:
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
    }
    mismatches = {
        key: {"expected": value, "observed": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise F0R1DiagnosticError(f"replay config differs from frozen episode: {mismatches}")


def run_replay(*, config_path: Path | str, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    path = Path(config_path).resolve()
    config = _load_json(path)
    validate_replay_config(config)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    if status:
        raise F0R1DiagnosticError(f"diagnostic replay requires clean commit: {status}")
    output = root / str(config["output_dir"])
    journal = DecisionDiagnosticJournal(output, protocol=config)
    service_config = ExternalPolicyServiceConfig.from_mapping(
        _load_json(root / str(config["service_config"]))
    )
    client = ExternalPolicyServiceClient(service_config)
    identity = client.identity()
    identity_hash = sha256_json(identity.to_dict())
    if identity_hash != config["required_service_identity_sha256"]:
        raise F0R1DiagnosticError("service identity differs from frozen replay config")
    adapter = LiberoSimulationAdapter(
        LiberoAdapterConfig(
            suite=config["suite"],
            task_id=config["task_id"],
            episode_index=config["episode_index"],
            seed=config["environment_seed"],
            observation_size=config["observation_size"],
            settle_steps=config["settle_steps"],
            renderer_offsamples=config["renderer_offsamples"],
        )
    )
    total_steps = 0
    decision_index = 0
    last_environment_hash = None
    action_sequence: list[dict[str, Any]] = []
    try:
        adapter.reset()
        while total_steps < config["max_steps"]:
            observation_bytes = stable_observation_bytes(adapter.current_observation())
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            snapshot = adapter.save_state()
            closure_bytes = stable_snapshot_bytes(snapshot.closure.payload)
            request_id = (
                f"f0-r1-t3:{commit[:12]}:attempt-{config['attempt_index']}:"
                f"task-0:episode-0:decision-{decision_index}"
            )
            payload = build_inference_payload(
                identity=identity,
                observation_bytes=observation_bytes,
                instruction=adapter.task_instruction,
                deterministic_seed=config["policy_seed"],
                request_id=request_id,
            )
            request_hash = hashlib.sha256(inference_request_body(payload)).hexdigest()
            pending = {
                "task_id": 0,
                "episode_index": 0,
                "decision_index": decision_index,
                "environment_step": total_steps,
                "state_closure_hash": snapshot.state_hash,
                "observation_hash": observation_hash,
                "request_id": request_id,
                "request_hash": request_hash,
                "instruction_hash": hashlib.sha256(adapter.task_instruction.encode()).hexdigest(),
                "policy_seed": config["policy_seed"],
                "last_successful_environment_action_hash": last_environment_hash,
                "service_identity_hash": identity_hash,
            }
            journal.record_before(
                decision_index=decision_index,
                evidence=pending,
                observation_bytes=observation_bytes,
                state_closure_bytes=closure_bytes,
            )
            try:
                raw, post, environment, metadata = client.infer(
                    observation_bytes=observation_bytes,
                    instruction=adapter.task_instruction,
                    deterministic_seed=config["policy_seed"],
                    request_id=request_id,
                    request_context={
                        "task_id": 0,
                        "episode_index": 0,
                        "decision_index": decision_index,
                        "environment_step": total_steps,
                    },
                )
            except PolicyServiceHTTPError as error:
                journal.record_failure(decision_index=decision_index, error=error)
                summary = {
                    "status": "F0_T4_422_REPRODUCED",
                    "collector_git_commit": commit,
                    "attempt_index": config["attempt_index"],
                    "failure_decision_index": decision_index,
                    "failure_environment_step": total_steps,
                    "action_executed_after_failure": False,
                    "error": error.to_evidence_dict(),
                    "completed_decision_count": decision_index,
                }
                journal.finalize_attempt(summary)
                return summary
            if metadata["request_body_sha256"] != request_hash:
                raise F0R1DiagnosticError("client request body hash differs from pending journal")
            journal.record_success(
                decision_index=decision_index,
                evidence={
                    "raw_action_hash": metadata["raw_action_hash"],
                    "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                    "environment_action_hash": metadata["environment_action_hash"],
                    "response_identity_hash": metadata["identity_sha256"],
                },
            )
            remaining = config["max_steps"] - total_steps
            prefix = min(config["execution_prefix"], remaining)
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
            total_steps += result.steps_executed
            last_environment_hash = metadata["environment_action_hash"]
            action_sequence.append(
                {
                    "environment": last_environment_hash,
                    "executed_prefix": action_array_hash(environment[:prefix]),
                    "steps_executed": result.steps_executed,
                }
            )
            decision_index += 1
            if result.terminated:
                break
        summary = {
            "status": "F0_T4_422_NOT_REPRODUCED",
            "collector_git_commit": commit,
            "attempt_index": config["attempt_index"],
            "terminal_success": adapter.get_terminal_success(),
            "step_count": total_steps,
            "decision_count": decision_index,
            "action_sequence_hash": sha256_json(action_sequence),
        }
        journal.finalize_attempt(summary)
        return summary
    finally:
        adapter.close()
