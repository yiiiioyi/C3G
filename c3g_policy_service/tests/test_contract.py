from __future__ import annotations

import base64
import json
import unittest

import numpy as np

from c3g_policy_service import (
    ContractError,
    ENVIRONMENT_ACTION_TRANSFORM_ID,
    POSTPROCESSED_GRIPPER_ABS_LIMIT,
    array_hash,
    decode_stable_observation,
    environment_action_transform_hash,
    environment_action_transform_spec,
    raw_libero_to_lerobot,
    to_environment_action,
)


def stable_bytes(values):
    encoded = {}
    for key, value in values.items():
        array = np.ascontiguousarray(value)
        encoded[key] = {
            "dtype": array.dtype.str,
            "shape": list(array.shape),
            "bytes_base64": base64.b64encode(array.tobytes()).decode("ascii"),
        }
    return json.dumps(encoded, sort_keys=True, separators=(",", ":")).encode()


class ContractTests(unittest.TestCase):
    def test_stable_observation_round_trip(self):
        source = {"x": np.arange(6, dtype=np.float32).reshape(2, 3)}
        observed = decode_stable_observation(stable_bytes(source), max_bytes=10000)
        self.assertTrue(np.array_equal(observed["x"], source["x"]))

    def test_stable_observation_rejects_bad_length(self):
        value = json.loads(stable_bytes({"x": np.arange(2, dtype=np.int8)}))
        value["x"]["shape"] = [3]
        with self.assertRaises(ContractError):
            decode_stable_observation(json.dumps(value).encode(), max_bytes=10000)

    def test_raw_libero_mapping(self):
        raw = {
            "agentview_image": np.zeros((64, 64, 3), dtype=np.uint8),
            "robot0_eye_in_hand_image": np.ones((64, 64, 3), dtype=np.uint8),
            "robot0_eef_pos": np.zeros(3),
            "robot0_eef_quat": np.asarray([0, 0, 0, 1.0]),
            "robot0_gripper_qpos": np.zeros(2),
        }
        mapped = raw_libero_to_lerobot(raw)
        self.assertEqual(mapped["pixels"]["image"].shape, (64, 64, 3))
        self.assertEqual(mapped["robot_state"]["eef"]["quat"].shape, (4,))

    def test_raw_libero_mapping_rejects_missing_key(self):
        with self.assertRaises(ContractError):
            raw_libero_to_lerobot({})

    def test_environment_action_boundary_exact(self):
        post = np.zeros((2, 7), dtype=np.float64)
        post[0, :6] = -1.0
        post[1, :6] = 1.0
        post[:, 6] = [-1.0, 1.0]
        environment = to_environment_action(post)
        self.assertTrue(np.array_equal(environment, post))

    def test_small_observed_gripper_overshoot_uses_explicit_sign_not_clip(self):
        post = np.zeros((2, 7), dtype=np.float64)
        post[:, 6] = [-1.008695363998413, 1.0143258571624756]
        environment = to_environment_action(post)
        self.assertEqual(environment[:, 6].tolist(), [-1.0, 1.0])
        self.assertTrue(np.array_equal(environment[:, :6], post[:, :6]))

    def test_large_gripper_overshoot_is_rejected(self):
        post = np.zeros((1, 7), dtype=np.float64)
        post[0, 6] = np.nextafter(POSTPROCESSED_GRIPPER_ABS_LIMIT, np.inf)
        with self.assertRaisesRegex(ContractError, "source sanity limit"):
            to_environment_action(post)

    def test_pose_overshoot_uses_official_controller_input_clipping(self):
        post = np.zeros((2, 7), dtype=np.float64)
        post[0, :6] = [-2.0, -1.0, -0.5, 0.5, 1.0, 2.0]
        post[1, :6] = [10.0, -10.0, 1.25, -1.25, 0.0, 0.25]
        original = post.copy()
        environment = to_environment_action(post)
        expected = np.clip(original[:, :6], -1.0, 1.0)
        self.assertTrue(np.array_equal(environment[:, :6], expected))
        self.assertTrue(np.array_equal(post, original))

    def test_environment_transform_is_deterministic_and_non_aliasing(self):
        post = np.asarray([[2.0, -2.0, 0.0, 0.5, -0.5, 1.0, -0.25]])
        first = to_environment_action(post)
        second = to_environment_action(post.copy())
        self.assertTrue(np.array_equal(first, second))
        self.assertIsNot(first, post)
        self.assertEqual(first.tolist(), [[1.0, -1.0, 0.0, 0.5, -0.5, 1.0, -1.0]])

    def test_non_finite_environment_source_is_rejected(self):
        for value in (np.nan, np.inf, -np.inf):
            with self.subTest(value=value):
                post = np.zeros((1, 7), dtype=np.float64)
                post[0, 6] = value
                with self.assertRaisesRegex(ContractError, "non-finite"):
                    to_environment_action(post)

    def test_gripper_open_close_and_hold_semantics(self):
        post = np.zeros((3, 7), dtype=np.float64)
        post[:, 6] = [-0.01, 0.0, 4.0]
        environment = to_environment_action(post)
        self.assertEqual(environment[:, 6].tolist(), [-1.0, 0.0, 1.0])

    def test_transform_identity_and_hash_are_deterministic(self):
        first = environment_action_transform_hash()
        second = environment_action_transform_hash()
        self.assertEqual(first, second)
        self.assertEqual(environment_action_transform_spec()["id"], ENVIRONMENT_ACTION_TRANSFORM_ID)
        self.assertEqual(len(first), 64)

    def test_raw_post_environment_hashes_remain_distinct_and_stable(self):
        raw = np.zeros((2, 7), dtype=np.float64)
        raw[:, 6] = [-1.1, 1.1]
        post = raw.copy()
        post[:, 6] = [-1.01, 1.01]
        environment = to_environment_action(post)
        hashes = [array_hash(value) for value in (raw, post, environment)]
        self.assertEqual(len(set(hashes)), 3)
        self.assertEqual(hashes, [array_hash(value.copy()) for value in (raw, post, environment)])


if __name__ == "__main__":
    unittest.main()
