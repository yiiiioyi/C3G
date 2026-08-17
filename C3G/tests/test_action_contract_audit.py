import numpy as np

from c3g.action.contract_audit import (
    panda_gripper_direction,
    service_array_hash,
    summarize_action_array,
    summarize_gripper_contract,
)


def test_action_summary_preserves_shape_dtype_and_extrema():
    action = np.zeros((2, 7), dtype=np.float64)
    action[1, 3] = 0.5
    summary = summarize_action_array(action)
    assert summary["shape"] == [2, 7]
    assert summary["dtype"] == "float64"
    assert summary["finite"] is True
    assert summary["per_dimension_max"][3] == 0.5


def test_gripper_summary_records_every_offending_step_without_clipping():
    action = np.zeros((4, 7), dtype=np.float64)
    action[:, 6] = [-1.0001, -1.0, 1.0, 1.25]
    original = action.copy()
    summary = summarize_gripper_contract(action)
    assert summary["offending_step_indices"] == [0, 3]
    assert summary["first_offending_value"] == -1.0001
    assert np.isclose(summary["distance_beyond_lower_bound"], 0.0001)
    assert summary["distance_beyond_upper_bound"] == 0.25
    assert np.array_equal(action, original)


def test_service_array_hash_is_dtype_canonical_but_value_sensitive():
    float32 = np.asarray([[0.25] * 7], dtype=np.float32)
    float64 = float32.astype(np.float64)
    assert service_array_hash(float32) == service_array_hash(float64)
    float64[0, 6] = 0.5
    assert service_array_hash(float32) != service_array_hash(float64)


def test_panda_gripper_direction_is_sign_only_and_does_not_clip_pose():
    action = np.zeros((3, 7), dtype=np.float64)
    action[:, 0] = [0.25, -0.5, 0.75]
    action[:, 6] = [-1.008, 0.0, 1.014]
    result = panda_gripper_direction(action)
    assert result.dtype == np.float32
    assert np.array_equal(result[:, 0], action[:, 0].astype(np.float32))
    assert result[:, 6].tolist() == [-1.0, 0.0, 1.0]
