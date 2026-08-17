"""Validation helpers for the F2-T3 Position policy contract gate."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

import numpy as np

from c3g.sim.libero_pro_task_transplant import build_libero_policy_state


PASS = "POSITION_TASK_POLICY_CONTRACT_PASS"
FAIL = "POSITION_TASK_POLICY_CONTRACT_FAIL"
POLICY_PROTOCOL = "c3g_frozen_policy_v3"


class PositionPolicyContractError(RuntimeError):
    pass


def validate_position_observation(
    observation: Mapping[str, Any], config: Mapping[str, Any]
) -> dict[str, Any]:
    image_key = str(config["observation_contract"]["image_key"])
    image2_key = str(config["observation_contract"]["image2_key"])
    expected_shape = tuple(config["observation_contract"]["image_shape"])
    expected_dtype = str(config["observation_contract"]["image_dtype"])
    if image_key not in observation or image2_key not in observation:
        raise PositionPolicyContractError("required policy image key is missing")
    image = np.asarray(observation[image_key])
    image2 = np.asarray(observation[image2_key])
    if image.shape != expected_shape or image2.shape != expected_shape:
        raise PositionPolicyContractError("policy image shape mismatch")
    if image.dtype.str != expected_dtype or image2.dtype.str != expected_dtype:
        raise PositionPolicyContractError("policy image dtype mismatch")
    state = build_libero_policy_state(observation)
    if state.shape != (8,) or not np.isfinite(state).all():
        raise PositionPolicyContractError("policy state must be finite 8D")
    return {
        "image_key_exists": True,
        "image2_key_exists": True,
        "image_key": image_key,
        "image2_key": image2_key,
        "image_shape": list(image.shape),
        "image2_shape": list(image2.shape),
        "image_dtype": image.dtype.str,
        "image2_dtype": image2.dtype.str,
        "state_shape": list(state.shape),
        "state_dtype": state.dtype.str,
        "state_all_finite": True,
    }


def validate_policy_response(
    *,
    raw: np.ndarray,
    postprocessed: np.ndarray,
    environment: np.ndarray,
    metadata: Mapping[str, Any],
    expected_identity: Mapping[str, Any],
    observation_hash: str,
) -> dict[str, Any]:
    raw = np.asarray(raw)
    postprocessed = np.asarray(postprocessed)
    environment = np.asarray(environment)
    shape = (int(expected_identity["chunk_size"]), 7)
    if raw.shape != shape or postprocessed.shape != shape or environment.shape != shape:
        raise PositionPolicyContractError("policy action stage shape mismatch")
    if not all(np.isfinite(value).all() for value in (raw, postprocessed, environment)):
        raise PositionPolicyContractError("policy action stage contains non-finite values")
    expected_pose = np.clip(postprocessed[:, :6], -1.0, 1.0)
    expected_gripper = np.sign(postprocessed[:, 6])
    pose_exact = np.array_equal(environment[:, :6], expected_pose)
    gripper_exact = np.array_equal(environment[:, 6], expected_gripper)
    in_range = bool(np.all(environment >= -1.0) and np.all(environment <= 1.0))
    if not pose_exact or not gripper_exact or not in_range:
        raise PositionPolicyContractError("environment action transform mismatch")
    if metadata.get("observation_hash") != observation_hash:
        raise PositionPolicyContractError("policy observation echo mismatch")
    if metadata.get("request_id_echo_exact") is not True:
        raise PositionPolicyContractError("policy request echo mismatch")
    if metadata.get("response_schema_version") != expected_identity[
        "response_schema_version"
    ]:
        raise PositionPolicyContractError("policy response schema mismatch")
    if metadata.get("request_schema_version") != "c3g_frozen_policy_request_v3":
        raise PositionPolicyContractError("policy request schema mismatch")
    return {
        "raw_action_shape": list(raw.shape),
        "postprocessed_action_shape": list(postprocessed.shape),
        "environment_action_shape": list(environment.shape),
        "raw_action_dtype": raw.dtype.str,
        "postprocessed_action_dtype": postprocessed.dtype.str,
        "environment_action_dtype": environment.dtype.str,
        "all_action_arrays_finite": True,
        "environment_pose_transform_exact": pose_exact,
        "environment_gripper_transform_exact": gripper_exact,
        "environment_action_in_valid_range": in_range,
        "pose_clipped_component_count": int(
            np.count_nonzero(postprocessed[:, :6] != environment[:, :6])
        ),
        "gripper_sign_component_count": int(environment.shape[0]),
        "request_id_echo_exact": True,
        "observation_hash_echo_exact": True,
    }


def compare_closed_loop_repeats(
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    if len(rows) != 3:
        raise PositionPolicyContractError("F2-T3 requires exactly three repeats")
    fields = (
        "initial_state_closure_hash",
        "initial_observation_hash",
        "terminal_success",
        "termination_reason",
        "episode_steps",
        "decision_count",
        "provider_call_count",
        "action_sequence_hash",
        "final_state_closure_hash",
        "final_observation_hash",
        "failure_signals",
        "pose_clipped_component_count",
        "gripper_sign_component_count",
    )
    exact = {
        field: all(row[field] == rows[0][field] for row in rows) for field in fields
    }
    return {"exact_fields": exact, "all_exact": all(exact.values())}
