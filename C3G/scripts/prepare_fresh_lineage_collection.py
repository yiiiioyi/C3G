#!/usr/bin/env python3
"""Prepare a tiny fresh-lineage collection; currently mock-only."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

from c3g.data.atomic_bundle_writer import AtomicBundleWriter
from c3g.data.fresh_lineage import (
    FreshHttpPolicyClient,
    FreshLineageIdentity,
    make_mock_service_identity,
    mock_policy_transport,
)
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_json


def _git_commit() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    )
    return result.stdout.strip() if result.returncode == 0 else "git-unavailable"


def prepare_mock_collection(
    *, output_dir: Path, max_parent_states: int, candidates_per_state: int, seed: int
) -> dict:
    service = make_mock_service_identity()
    client = FreshHttpPolicyClient(
        "http://mock.invalid",
        service,
        transport=mock_policy_transport(service),
    )
    config = {
        "provider": "mock",
        "max_parent_states": int(max_parent_states),
        "candidates_per_state": int(candidates_per_state),
        "seed": int(seed),
        "execution_prefix": 20,
    }
    identity = FreshLineageIdentity(
        checkpoint_revision=service.policy_checkpoint_revision,
        checkpoint_immutable_hash=service.policy_checkpoint_hash,
        preprocessor_hash=service.preprocessor_hash,
        postprocessor_hash=service.postprocessor_hash,
        normalization_id=service.normalization_id,
        policy_provider_type="mock",
        policy_endpoint_identity=sha256_json(service.to_dict()),
        policy_protocol_version=service.policy_protocol_version,
        action_space=service.action_space,
        chunk_size=service.chunk_size,
        execution_prefix=20,
        environment_versions={
            "LIBERO": "mock-fixture",
            "robosuite": "mock-fixture",
            "mujoco": "mock-fixture",
        },
        collector_code_commit=_git_commit(),
        collector_config_hash=sha256_json(config),
        response_schema_version=service.response_schema_version,
        environment_action_transform_id=service.environment_action_transform_id,
        environment_action_transform_hash=service.environment_action_transform_hash,
    )
    writer = AtomicBundleWriter(output_dir)
    for parent_index in range(max_parent_states):
        parent_id = f"mock-parent-{seed}-{parent_index:03d}"
        rng = np.random.default_rng(seed + parent_index)
        observation = rng.integers(0, 256, size=(16, 16, 3), dtype=np.uint8)
        snapshot = rng.normal(size=(32,)).astype(np.float64)
        observation_hash = sha256_json(observation.tolist())
        raw_actions = []
        post_actions = []
        environment_actions = []
        for candidate_index in range(candidates_per_state):
            raw, post, environment = client.request_actions(
                request_id=f"{parent_id}:candidate-{candidate_index}",
                observation_hash=observation_hash,
                deterministic_seed=seed + candidate_index,
            )
            raw_actions.append(raw)
            post_actions.append(post)
            environment_actions.append(environment)
        raw_array = np.stack(raw_actions)
        post_array = np.stack(post_actions)
        environment_array = np.stack(environment_actions)
        writer.write_parent_bundle(
            identity=identity,
            task_id="mock-task",
            episode_seed=seed + parent_index,
            decision_step=0,
            parent_state_id=parent_id,
            snapshot=snapshot,
            observation=observation,
            raw_actions=raw_array,
            postprocessed_actions=post_array,
            executed_prefix=environment_array[:, : identity.execution_prefix],
            before_safety_actions=environment_array,
            after_safety_actions=environment_array,
            timestamp=f"debug-seed-{seed}-parent-{parent_index}",
        )
    summary = {
        "status": "PASS",
        "provider": "mock",
        "lineage_id": identity.lineage_id,
        "parent_state_count": int(max_parent_states),
        "candidate_count": int(max_parent_states * candidates_per_state),
        "labels": ["DEBUG_ONLY", "NOT_FOR_PAPER", "MOCK_POLICY"],
        "local_pi05_loaded": False,
        "external_service_called": False,
    }
    (output_dir / "collection_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("mock",), required=True)
    parser.add_argument("--max-parent-states", type=int, required=True)
    parser.add_argument("--candidates-per-state", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--cpu-only", action="store_true", required=True)
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu")
    if args.max_parent_states <= 0 or args.candidates_per_state <= 0:
        raise ValueError("collection sizes must be positive")
    result = prepare_mock_collection(
        output_dir=args.output_dir,
        max_parent_states=args.max_parent_states,
        candidates_per_state=args.candidates_per_state,
        seed=args.seed,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
