#!/usr/bin/env python3
"""Validate the deployed v2 service on one real observation without stepping it."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.utils.hashing import sha256_json
from c3g.utils.logging import atomic_write_json
from c3g.utils.cpu_guard import assert_cpu_only


def _array_bytes_sha256(value: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--request-prefix",
        default="c3g-v2-deployment-validation",
        help="Unique request ID prefix for an independent deployment revalidation.",
    )
    args = parser.parse_args()

    c3g_root = Path("/home/yixiuhong/C3G")
    assert_cpu_only(
        config_device="cpu",
        source_paths=(c3g_root / "c3g", c3g_root / "scripts"),
    )
    raw_config = json.loads(args.config.read_text(encoding="utf-8"))
    config = ExternalPolicyServiceConfig.from_mapping(raw_config)
    client = ExternalPolicyServiceClient(config)
    expected = config.expected_identity
    if expected is None:
        raise RuntimeError("expected v2 identity is required")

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
    started_at = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        observation = adapter.reset()
        observation_bytes = stable_observation_bytes(observation)
        instruction = adapter.task_instruction
        repeats = []
        arrays = []
        for repeat_index in range(3):
            raw, postprocessed, environment, metadata = client.infer(
                observation_bytes=observation_bytes,
                instruction=instruction,
                deterministic_seed=0,
                request_id=f"{args.request_prefix}-{repeat_index}",
            )
            arrays.append((raw, postprocessed, environment))
            repeats.append(
                {
                    **metadata,
                    "repeat_index": repeat_index,
                    "raw_action_bytes_sha256": _array_bytes_sha256(raw),
                    "postprocessed_action_bytes_sha256": _array_bytes_sha256(postprocessed),
                    "environment_action_bytes_sha256": _array_bytes_sha256(environment),
                    "raw_action_shape": list(raw.shape),
                    "postprocessed_action_shape": list(postprocessed.shape),
                    "environment_action_shape": list(environment.shape),
                    "raw_action_dtype": str(raw.dtype),
                    "postprocessed_action_dtype": str(postprocessed.dtype),
                    "environment_action_dtype": str(environment.dtype),
                    "raw_action_all_finite": bool(np.isfinite(raw).all()),
                    "postprocessed_action_all_finite": bool(np.isfinite(postprocessed).all()),
                    "environment_action_all_finite": bool(np.isfinite(environment).all()),
                    "environment_pose_exact_postprocessed_pose": bool(
                        np.array_equal(environment[..., :6], postprocessed[..., :6])
                    ),
                    "environment_gripper_exact_sign_transform": bool(
                        np.array_equal(environment[..., 6], np.sign(postprocessed[..., 6]))
                    ),
                    "environment_action_in_valid_range": bool(
                        np.all((environment >= -1.0) & (environment <= 1.0))
                    ),
                }
            )
    finally:
        adapter.close()

    hash_fields = (
        "raw_action_hash",
        "postprocessed_action_hash",
        "environment_action_hash",
        "raw_action_bytes_sha256",
        "postprocessed_action_bytes_sha256",
        "environment_action_bytes_sha256",
        "identity_sha256",
        "observation_hash",
    )
    exact_hashes = {
        field: len({row[field] for row in repeats}) == 1 for field in hash_fields
    }
    shape_dtype_finite = all(
        row["raw_action_shape"] == [50, 7]
        and row["postprocessed_action_shape"] == [50, 7]
        and row["environment_action_shape"] == [50, 7]
        and row["raw_action_dtype"] == "float64"
        and row["postprocessed_action_dtype"] == "float64"
        and row["environment_action_dtype"] == "float64"
        and row["raw_action_all_finite"]
        and row["postprocessed_action_all_finite"]
        and row["environment_action_all_finite"]
        for row in repeats
    )
    transform_exact = all(
        row["environment_pose_exact_postprocessed_pose"]
        and row["environment_gripper_exact_sign_transform"]
        and row["environment_action_in_valid_range"]
        and row["environment_action_transform_id"]
        == "libero_panda_gripper_sign_v1"
        and row["environment_action_transform_hash"]
        == "4e4252a6e99f822c5221f57c6ad9cfe42126e04033135556fa692f9f8801fabe"
        for row in repeats
    )
    action_layers_are_independent = all(
        row["raw_action_hash"] != row["postprocessed_action_hash"]
        and row["postprocessed_action_hash"] != row["environment_action_hash"]
        for row in repeats
    )
    passed = (
        all(exact_hashes.values())
        and shape_dtype_finite
        and transform_exact
        and action_layers_are_independent
    )
    result = {
        "status": "POLICY_SERVICE_V2_ACTION_VALIDATION_PASS"
        if passed
        else "POLICY_SERVICE_V2_ACTION_VALIDATION_FAIL",
        "started_at": started_at,
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "endpoint": config.base_url,
        "instruction": instruction,
        "deterministic_seed": 0,
        "repeat_count": 3,
        "observation_byte_count": len(observation_bytes),
        "observation_sha256": hashlib.sha256(observation_bytes).hexdigest(),
        "identity": expected.to_dict(),
        "identity_sha256": sha256_json(expected.to_dict()),
        "exact_hashes": exact_hashes,
        "shape_dtype_finite_pass": shape_dtype_finite,
        "transform_exact_pass": transform_exact,
        "three_action_layers_have_independent_hashes": action_layers_are_independent,
        "local_policy_loaded": False,
        "service_started_by_client": False,
        "environment_was_stepped": False,
        "fresh_lineage_or_experiment": False,
        "requests": repeats,
    }
    atomic_write_json(args.output, result)
    print(json.dumps(result, sort_keys=True))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
