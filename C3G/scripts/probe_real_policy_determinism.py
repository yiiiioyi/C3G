#!/usr/bin/env python3
"""Probe a registered HTTP policy three times on one real LIBERO observation."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from c3g.action.adapter import EEFDeltaAdapter
from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.policy.http_provider import HttpPolicyProvider
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.utils.hashing import sha256_json
from c3g.utils.logging import atomic_write_json
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--determinism-output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    if args.repeats != 3:
        raise ValueError("S1-D3 is frozen to exactly three repeats")
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    raw_config = json.loads(args.config.read_text(encoding="utf-8"))
    provider = HttpPolicyProvider.from_external_service_config(raw_config)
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
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        observation = adapter.reset()
        observation_bytes = stable_observation_bytes(observation)
        instruction = adapter.task_instruction
        rows = []
        validator = EEFDeltaAdapter(translation_scale_m=0.01, rotation_scale_rad=0.1)
        for repeat_index in range(args.repeats):
            raw, post, action, metadata = provider.get_frozen_action(
                observation_bytes=observation_bytes,
                instruction=instruction,
                deterministic_seed=args.seed,
                request_id=f"c3g-s1d3-real-20260713-{repeat_index}",
            )
            validator.validate(action)
            rows.append(
                {
                    **metadata,
                    "action_validator": "PASS",
                    "deterministic_seed": args.seed,
                    "raw_action_dtype": str(np.asarray(raw).dtype),
                    "raw_action_shape": list(np.asarray(raw).shape),
                    "postprocessed_action_dtype": str(np.asarray(post).dtype),
                    "postprocessed_action_shape": list(np.asarray(post).shape),
                    "repeat_index": repeat_index,
                }
            )
    finally:
        adapter.close()

    exact_fields = (
        "observation_hash",
        "identity_sha256",
        "raw_action_hash",
        "postprocessed_action_hash",
        "environment_action_hash",
        "action_shape",
        "action_dtype",
    )
    exact = {field: len({json.dumps(row[field], sort_keys=True) for row in rows}) == 1 for field in exact_fields}
    contract = raw_config["expected_identity"]
    structural_pass = all(
        row["action_shape"] == [contract["chunk_size"], 7]
        and row["raw_action_shape"] == [contract["chunk_size"], 7]
        and row["postprocessed_action_is_environment_action"] is False
        and row["environment_action_is_executable"] is True
        and row["normalization_applied_by_client"] is False
        and row["response_identity"] == contract
        and row["action_validator"] == "PASS"
        for row in rows
    )
    passed = all(exact.values()) and structural_pass
    protocol = contract["policy_protocol_version"]
    pass_status = (
        "C3G_POLICY_SERVICE_V2_PREFLIGHT_PASS"
        if protocol == "c3g_frozen_policy_v2"
        else "C3G_POLICY_SERVICE_PREFLIGHT_PASS"
    )
    result = {
        "action_space": contract["action_space"],
        "chunk_size": contract["chunk_size"],
        "collection_authorized": passed,
        "environment_identity": adapter.environment_identity,
        "exact_fields": exact,
        "identity": contract,
        "identity_sha256": sha256_json(contract),
        "instruction": instruction,
        "local_policy_loaded": False,
        "normalization_id": contract["normalization_id"],
        "observation_byte_count": len(observation_bytes),
        "observation_copy_count": 0,
        "repeat_count": args.repeats,
        "requests": rows,
        "service_started_by_client": False,
        "started_at": started,
        "status": pass_status if passed else "C3G_POLICY_SERVICE_PREFLIGHT_FAIL",
        "structural_and_action_validator_pass": structural_pass,
        "test_dev_or_paper_result": False,
    }
    atomic_write_json(args.output, result)
    determinism = dict(result)
    determinism["status"] = "EXTERNAL_POLICY_SERVICE_PASS" if passed else "EXTERNAL_POLICY_DETERMINISM_FAIL"
    atomic_write_json(args.determinism_output, determinism)
    print(json.dumps(result, sort_keys=True))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
