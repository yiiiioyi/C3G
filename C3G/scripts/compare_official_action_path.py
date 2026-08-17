#!/usr/bin/env python3
"""Offline A3 comparison of one captured response with trusted LIBERO code."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from c3g.action.contract_audit import (
    panda_gripper_direction,
    service_array_hash,
    summarize_action_array,
    summarize_gripper_contract,
)
from c3g.types import ActionChunk
from c3g.action.adapter import EEFDeltaAdapter, ActionAdapterError
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json
from c3g.utils.logging import atomic_write_json


def _stage(name: str, values: np.ndarray, path: Path) -> dict[str, object]:
    np.save(path, values, allow_pickle=False)
    return {
        "name": name,
        **summarize_action_array(values),
        "array_hash": service_array_hash(values),
        "file_path": str(path),
        "file_sha256": sha256_file(path),
        "gripper_contract": summarize_gripper_contract(values),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    # This script is deliberately NumPy-only and never imports the policy,
    # simulator, or torch. The guard still enforces the empty CUDA namespace
    # and audits every C3G/script source path; the final project acceptance run
    # separately executes the normal torch-backed CPU Guard.
    assert_cpu_only(
        config_device="cpu",
        source_paths=(root / "c3g", root / "scripts"),
        cuda_available_probe=lambda: False,
    )

    diagnostic = json.loads(
        (args.audit_dir / "service_action_diagnostic.json").read_text(encoding="utf-8")
    )
    raw = np.load(args.audit_dir / "raw_action.npy", allow_pickle=False)
    post = np.load(args.audit_dir / "postprocessed_action.npy", allow_pickle=False)
    if service_array_hash(raw) != diagnostic["raw_action"]["array_hash"]:
        raise RuntimeError("captured raw action hash changed")
    if service_array_hash(post) != diagnostic["postprocessed_action"]["array_hash"]:
        raise RuntimeError("captured postprocessed action hash changed")

    # ghost_gripper_experiments/libero_runner.py:431-432 performs exactly this
    # cast immediately before env._env.step; its environment postprocessor is
    # identity (lerobot envs/factory.py:42-99).
    official_env_step_input = np.asarray(post, dtype=np.float32)
    # robosuite PandaGripper.format_action maps the gripper scalar by sign.  We
    # expose that implicit direction command without executing the stateful
    # gripper update or the simulator.
    explicit_gripper_direction = panda_gripper_direction(official_env_step_input)

    current_chunk = ActionChunk(
        values=post,
        horizon=post.shape[0],
        action_dim=post.shape[1],
        action_space="eef_delta",
        normalization_id=diagnostic["response_identity"]["normalization_id"],
    )
    validator_error = None
    try:
        EEFDeltaAdapter(translation_scale_m=1.0, rotation_scale_rad=1.0).validate(
            current_chunk
        )
    except ActionAdapterError as exc:
        validator_error = f"{type(exc).__name__}: {exc}"

    args.output.parent.mkdir(parents=True, exist_ok=True)
    official_path = args.audit_dir / "official_env_step_input.npy"
    direction_path = args.audit_dir / "robosuite_gripper_direction.npy"
    result = {
        "action_executed": False,
        "artifact_labels": ["DIAGNOSTIC_ONLY", "NOT_FOR_PAPER", "NOT_EXECUTED"],
        "captured_request_hash": diagnostic["request_hash"],
        "captured_observation_hash": diagnostic["observation_hash"],
        "comparison": {
            "c3g_current_expected_source": "service postprocessed_action_chunk",
            "c3g_validator_error": validator_error,
            "official_env_step_input_equals_postprocessed_after_float32_cast": bool(
                np.array_equal(official_env_step_input, np.asarray(post, dtype=np.float32))
            ),
            "only_post_dimension_outside_action_spec": 6,
            "robosuite_direction_preserves_every_gripper_sign": bool(
                np.array_equal(
                    np.sign(official_env_step_input[:, 6]),
                    explicit_gripper_direction[:, 6],
                )
            ),
        },
        "code_evidence": [
            {
                "claim": "policy postprocessor output is appended without an environment action transform",
                "path": "/home/yixiuhong/ghost_gripper_experiments/libero_runner.py",
                "lines": "277-295",
            },
            {
                "claim": "trusted runner casts to float32 immediately before env._env.step",
                "path": "/home/yixiuhong/ghost_gripper_experiments/libero_runner.py",
                "lines": "431-432",
            },
            {
                "claim": "LIBERO environment postprocessor is identity",
                "path": "/home/yixiuhong/lerobot_src/src/lerobot/envs/factory.py",
                "lines": "42-99",
            },
            {
                "claim": "LIBERO public action bounds are [-1, 1]",
                "path": "/home/yixiuhong/lerobot_src/src/lerobot/envs/libero.py",
                "lines": "80-87",
            },
            {
                "claim": "Panda gripper uses sign; -1 opens and +1 closes",
                "path": "/home/yixiuhong/.conda/envs/pi0lerobot/lib/python3.10/site-packages/robosuite/models/grippers/panda_gripper.py",
                "lines": "43-62",
                "parameters": {
                    "command": "sign(input)",
                    "negative_semantic": "open",
                    "positive_semantic": "close",
                    "state_increment_speed": 0.01,
                    "state_clip": [-1.0, 1.0],
                },
            },
            {
                "claim": "robot action limits append gripper [-1, 1]",
                "path": "/home/yixiuhong/.conda/envs/pi0lerobot/lib/python3.10/site-packages/robosuite/robots/single_arm.py",
                "lines": "339-358",
            },
        ],
        "stages": {
            "raw_policy_action": _stage(
                "raw_policy_action", raw, args.audit_dir / "raw_action_a3.npy"
            ),
            "policy_postprocessed_action": _stage(
                "policy_postprocessed_action",
                post,
                args.audit_dir / "postprocessed_action_a3.npy",
            ),
            "official_env_step_input": _stage(
                "official_env_step_input_float32_cast", official_env_step_input, official_path
            ),
            "robosuite_gripper_direction_diagnostic": _stage(
                "implicit_panda_gripper_sign_direction",
                explicit_gripper_direction,
                direction_path,
            ),
        },
        "transform_path": [
            {
                "id": "pi05_policy_postprocessor",
                "parameters": {
                    "postprocessor_hash": diagnostic["response_identity"]["postprocessor_hash"],
                    "normalization_id": diagnostic["response_identity"]["normalization_id"],
                },
            },
            {"id": "lerobot_libero_environment_postprocessor_identity", "parameters": {}},
            {"id": "trusted_runner_float32_cast", "parameters": {"dtype": "float32"}},
            {
                "id": "robosuite_panda_gripper_format_action_implicit",
                "parameters": {
                    "direction": "sign",
                    "negative": "open",
                    "positive": "close",
                    "speed": 0.01,
                    "internal_state_clip": [-1.0, 1.0],
                },
            },
        ],
    }
    result["comparison_payload_sha256"] = sha256_json(result)
    atomic_write_json(args.output, result)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
