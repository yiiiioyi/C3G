import json
from pathlib import Path

import numpy as np
import pytest

from c3g.experiments.position_policy_contract import (
    FAIL,
    PASS,
    POLICY_PROTOCOL,
    PositionPolicyContractError,
    compare_closed_loop_repeats,
    validate_policy_response,
    validate_position_observation,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs/f2_t3_position_policy_contract.json"


def _config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_f2_t3_config_is_frozen_to_registered_position_parent():
    config = _config()
    assert config["required_policy_protocol"] == POLICY_PROTOCOL
    assert (config["suite"], config["task_id"], config["episode_index"]) == (
        "libero_spatial_swap",
        0,
        0,
    )
    assert (config["environment_seed"], config["policy_seed"]) == (20260715, 0)
    assert (config["execution_prefix"], config["max_steps"], config["repeats"]) == (
        10,
        400,
        3,
    )
    assert config["official_task_map_instruction"] != config["bddl_language"]
    assert config["expected_action_shape"] == [50, 7]
    assert not any(
        config[field]
        for field in ("candidate_generation", "critic", "selector", "legacy_cache", "local_policy")
    )


def test_position_observation_contract_requires_two_uint8_images_and_8d_state():
    config = _config()
    observation = {
        "agentview_image": np.zeros((64, 64, 3), dtype=np.uint8),
        "robot0_eye_in_hand_image": np.zeros((64, 64, 3), dtype=np.uint8),
        "robot0_eef_pos": np.asarray([0.1, 0.2, 0.3]),
        "robot0_eef_quat": np.asarray([0.0, 0.0, 0.0, 1.0]),
        "robot0_gripper_qpos": np.asarray([0.01, -0.01]),
    }
    result = validate_position_observation(observation, config)
    assert result["image_shape"] == result["image2_shape"] == [64, 64, 3]
    assert result["image_dtype"] == result["image2_dtype"] == "|u1"
    assert result["state_shape"] == [8]
    bad = dict(observation)
    bad["agentview_image"] = np.zeros((32, 32, 3), dtype=np.uint8)
    with pytest.raises(PositionPolicyContractError, match="shape"):
        validate_position_observation(bad, config)


def test_v3_response_contract_requires_clip_sign_shape_finite_and_echo():
    identity = json.loads((ROOT / "configs/external_policy_identity.json").read_text())[
        "expected_identity"
    ]
    post = np.zeros((50, 7), dtype=np.float64)
    post[:, 0] = 1.5
    post[:, 6] = -0.2
    raw = post.copy()
    environment = post.copy()
    environment[:, :6] = np.clip(post[:, :6], -1, 1)
    environment[:, 6] = np.sign(post[:, 6])
    metadata = {
        "observation_hash": "obs",
        "request_id_echo_exact": True,
        "observation_hash_echo_exact": True,
        "request_schema_version": "c3g_frozen_policy_request_v3",
        "response_schema_version": "c3g_frozen_policy_response_v3",
    }
    result = validate_policy_response(
        raw=raw,
        postprocessed=post,
        environment=environment,
        metadata=metadata,
        expected_identity=identity,
        observation_hash="obs",
    )
    assert result["raw_action_shape"] == [50, 7]
    assert result["environment_pose_transform_exact"] is True
    assert result["environment_gripper_transform_exact"] is True
    assert result["pose_clipped_component_count"] == 50
    wrong = environment.copy()
    wrong[0, 6] = 0
    with pytest.raises(PositionPolicyContractError, match="transform"):
        validate_policy_response(
            raw=raw,
            postprocessed=post,
            environment=wrong,
            metadata=metadata,
            expected_identity=identity,
            observation_hash="obs",
        )


def test_three_closed_loop_repeats_must_match_every_registered_field():
    base = {
        "initial_state_closure_hash": "initial-state",
        "initial_observation_hash": "initial-observation",
        "terminal_success": False,
        "termination_reason": "max_steps",
        "episode_steps": 400,
        "decision_count": 40,
        "provider_call_count": 40,
        "action_sequence_hash": "actions",
        "final_state_closure_hash": "final-state",
        "final_observation_hash": "final-observation",
        "failure_signals": {"collision": False},
        "pose_clipped_component_count": 10,
        "gripper_sign_component_count": 2000,
    }
    rows = [{**base, "repeat_index": index} for index in range(3)]
    assert compare_closed_loop_repeats(rows)["all_exact"] is True
    rows[-1]["provider_call_count"] = 39
    result = compare_closed_loop_repeats(rows)
    assert result["all_exact"] is False
    assert result["exact_fields"]["provider_call_count"] is False


def test_f2_t3_registered_statuses_are_exact():
    assert PASS == "POSITION_TASK_POLICY_CONTRACT_PASS"
    assert FAIL == "POSITION_TASK_POLICY_CONTRACT_FAIL"
