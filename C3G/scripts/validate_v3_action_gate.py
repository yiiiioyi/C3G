#!/usr/bin/env python3
"""Run the frozen v3 three-layer action gate on one preserved observation."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np

from c3g.policy.registration import atomic_write_json
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json


def _bytes_sha256(array: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(array, dtype=np.float64).tobytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--observation", type=Path, required=True)
    parser.add_argument("--instruction", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--request-prefix", required=True)
    parser.add_argument("--success-status", required=True)
    parser.add_argument("--source-request-metadata", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    if args.repeats != 3:
        raise ValueError("v3 action gate requires exactly three repeats")
    if not args.instruction.strip():
        raise ValueError("instruction must not be empty")

    config_raw = json.loads(args.config.read_text(encoding="utf-8"))
    if config_raw.get("registration_status") != "S1_D2_V3_IDENTITY_REGISTERED":
        raise ValueError("v3 action gate requires registered v3 identity")
    config = ExternalPolicyServiceConfig.from_mapping(config_raw)
    if (
        config.expected_identity is None
        or config.expected_identity.policy_protocol_version != "c3g_frozen_policy_v3"
    ):
        raise ValueError("configured policy identity is not v3")

    observation = args.observation.read_bytes()
    observation_sha256 = hashlib.sha256(observation).hexdigest()
    client = ExternalPolicyServiceClient(config)
    health = dict(client.health())
    identity = client.identity().to_dict()
    identity_sha256 = sha256_json(identity)
    if health.get("policy_protocol_version") != "c3g_frozen_policy_v3":
        raise ValueError("health endpoint does not report v3")
    if identity_sha256 != config_raw.get("identity_response_sha256"):
        raise ValueError("live identity hash differs from registered raw identity hash")

    rows: list[dict[str, Any]] = []
    for repeat_index in range(args.repeats):
        request_id = f"{args.request_prefix}-{repeat_index}"
        raw, post, environment, metadata = client.infer(
            observation_bytes=observation,
            instruction=args.instruction,
            deterministic_seed=args.seed,
            request_id=request_id,
        )
        row = {
            **metadata,
            "repeat_index": repeat_index,
            "raw_action_bytes_sha256": _bytes_sha256(raw),
            "postprocessed_action_bytes_sha256": _bytes_sha256(post),
            "environment_action_bytes_sha256": _bytes_sha256(environment),
            "raw_action_chunk": raw.tolist(),
            "postprocessed_action_chunk": post.tolist(),
            "environment_action_chunk": environment.tolist(),
        }
        rows.append(row)

    exact_fields = (
        "raw_action_hash",
        "postprocessed_action_hash",
        "environment_action_hash",
        "raw_action_bytes_sha256",
        "postprocessed_action_bytes_sha256",
        "environment_action_bytes_sha256",
        "identity_sha256",
        "observation_hash",
    )
    exact = {field: len({row[field] for row in rows}) == 1 for field in exact_fields}
    boolean_fields = (
        "request_id_echo_exact",
        "observation_hash_echo_exact",
        "all_finite",
        "environment_pose_transform_exact",
        "environment_gripper_transform_exact",
        "environment_action_in_valid_range",
    )
    all_contract_checks = all(
        bool(row[field]) for row in rows for field in boolean_fields
    )
    passed = all(exact.values()) and all_contract_checks
    if not passed:
        raise RuntimeError("v3 action determinism or transform gate failed")

    source_metadata = None
    source_metadata_sha256 = None
    if args.source_request_metadata is not None:
        source_metadata_sha256 = sha256_file(args.source_request_metadata)
        source_metadata = json.loads(
            args.source_request_metadata.read_text(encoding="utf-8")
        )

    result = {
        "status": args.success_status,
        "endpoint": config.base_url,
        "health": health,
        "identity": identity,
        "identity_sha256": identity_sha256,
        "registered_config_sha256": sha256_file(args.config),
        "observation_file": str(args.observation),
        "observation_byte_count": len(observation),
        "observation_sha256": observation_sha256,
        "instruction": args.instruction,
        "instruction_sha256": hashlib.sha256(args.instruction.encode("utf-8")).hexdigest(),
        "deterministic_seed": args.seed,
        "repeat_count": args.repeats,
        "exact_across_repeats": exact,
        "all_contract_checks": all_contract_checks,
        "pose_clipped_component_count": rows[0]["pose_clipped_component_count"],
        "gripper_sign_component_count": rows[0]["gripper_sign_component_count"],
        "source_request_metadata_path": (
            None if args.source_request_metadata is None else str(args.source_request_metadata)
        ),
        "source_request_metadata_sha256": source_metadata_sha256,
        "source_request_metadata": source_metadata,
        "requests": rows,
        "local_policy_loaded": False,
        "service_started_by_client": False,
        "simulation_created_or_stepped": False,
        "candidate_generation": False,
        "critic": False,
    }
    atomic_write_json(args.output, result)
    print(
        json.dumps(
            {
                "environment_action_hash": rows[0]["environment_action_hash"],
                "observation_sha256": observation_sha256,
                "pose_clipped_component_count": result["pose_clipped_component_count"],
                "raw_action_hash": rows[0]["raw_action_hash"],
                "postprocessed_action_hash": rows[0]["postprocessed_action_hash"],
                "status": result["status"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
