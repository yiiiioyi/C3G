#!/usr/bin/env python3
"""Save one real frozen-service action response without validation or execution."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from c3g.action.contract_audit import summarize_action_array, summarize_gripper_contract
from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.policy.http_provider import HttpPolicyProvider
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.utils.hashing import sha256_file, sha256_json
from c3g.utils.logging import atomic_write_json
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--request-id", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    config = json.loads(args.config.read_text(encoding="utf-8"))
    provider = HttpPolicyProvider.from_external_service_config(config)
    adapter = LiberoSimulationAdapter(
        LiberoAdapterConfig(
            suite="libero_spatial",
            task_id=0,
            episode_index=0,
            seed=20260713,
            observation_size=64,
            settle_steps=10,
            renderer_offsamples=0,
        )
    )
    try:
        observation = adapter.reset()
        observation_bytes = stable_observation_bytes(observation)
        instruction = adapter.task_instruction
        raw, post, environment_action, metadata = provider.get_frozen_action(
            observation_bytes=observation_bytes,
            instruction=instruction,
            deterministic_seed=0,
            request_id=args.request_id,
        )
        post = np.asarray(post)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        raw_path = args.output_dir / "raw_action.npy"
        post_path = args.output_dir / "postprocessed_action.npy"
        np.save(raw_path, np.asarray(raw), allow_pickle=False)
        np.save(post_path, post, allow_pickle=False)
        result = {
            "action_executed": False,
            "artifact_labels": ["DIAGNOSTIC_ONLY", "NOT_FOR_PAPER", "NOT_EXECUTED"],
            "deterministic_seed": 0,
            "environment_config": {
                "episode_index": 0,
                "observation_size": 64,
                "renderer_offsamples": 0,
                "seed": 20260713,
                "settle_steps": 10,
                "suite": "libero_spatial",
                "task_id": 0,
            },
            "instruction": instruction,
            "observation_byte_count": len(observation_bytes),
            "observation_hash": metadata["observation_hash"],
            "postprocessed_action": {
                **summarize_action_array(post),
                "array_hash": metadata["postprocessed_action_hash"],
                "file_path": str(post_path),
                "file_sha256": sha256_file(post_path),
                "gripper_contract": summarize_gripper_contract(post),
            },
            "raw_action": {
                **summarize_action_array(np.asarray(raw)),
                "array_hash": metadata["raw_action_hash"],
                "file_path": str(raw_path),
                "file_sha256": sha256_file(raw_path),
                "gripper_contract": summarize_gripper_contract(np.asarray(raw)),
            },
            "request_hash": metadata["request_sha256"],
            "request_id": metadata["request_id"],
            "request_schema": "c3g_frozen_policy_request_v2",
            "response_identity": metadata["response_identity"],
            "response_identity_hash": metadata["identity_sha256"],
            "response_schema": "c3g_frozen_policy_response_v2",
            "service_config_sha256": sha256_file(args.config),
            "status": "ACTION_CONTRACT_DIAGNOSTIC_CAPTURED",
            "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        result["diagnostic_payload_sha256"] = sha256_json(result)
        atomic_write_json(args.output_dir / "service_action_diagnostic.json", result)
        print(json.dumps(result, sort_keys=True))
        return 0
    finally:
        adapter.close()


if __name__ == "__main__":
    raise SystemExit(main())
