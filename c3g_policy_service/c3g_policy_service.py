"""Frozen PI0.5 runtime and strict C3G request handling."""

from __future__ import annotations

import base64
import hashlib
import json
import random
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping

import numpy as np


REQUEST_SCHEMA = "c3g_frozen_policy_request_v3"
RESPONSE_SCHEMA = "c3g_frozen_policy_response_v3"
PROTOCOL_VERSION = "c3g_frozen_policy_v3"
PREFLIGHT_BYTES = b"C3G external policy deterministic preflight observation v1"
ENVIRONMENT_ACTION_TRANSFORM_ID = "libero_osc_pose_clip_panda_gripper_sign_v2"
ENVIRONMENT_POSE_MIN = -1.0
ENVIRONMENT_POSE_MAX = 1.0
# The trusted Ghost runner's pre-execution diagnostic limit is 5.0. This is a
# source-output sanity bound only; the environment action remains exactly ±1/0.
POSTPROCESSED_GRIPPER_ABS_LIMIT = 5.0
IDENTITY_FIELDS = (
    "policy_checkpoint_revision",
    "policy_checkpoint_hash",
    "preprocessor_hash",
    "postprocessor_hash",
    "normalization_id",
    "action_space",
    "chunk_size",
    "server_code_commit",
    "server_config_hash",
    "policy_protocol_version",
    "response_schema_version",
    "environment_action_transform_id",
    "environment_action_transform_hash",
)


class ContractError(ValueError):
    """A fail-closed request or deployment contract violation."""


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def array_hash(array: np.ndarray) -> str:
    value = np.ascontiguousarray(array, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(value.shape).encode("ascii"))
    digest.update(value.tobytes())
    return digest.hexdigest()


def environment_action_transform_spec() -> dict[str, Any]:
    """Return the complete, hashable LIBERO environment-action transform."""
    return {
        "action_space": "eef_delta",
        "environment_gripper_bounds": [-1.0, 1.0],
        "environment_pose_bounds": [-1.0, 1.0],
        "gripper_input_abs_limit": POSTPROCESSED_GRIPPER_ABS_LIMIT,
        "gripper_mapping": "numpy.sign",
        "gripper_negative_semantic": "open",
        "gripper_positive_semantic": "close",
        "gripper_zero_semantic": "hold",
        "id": ENVIRONMENT_ACTION_TRANSFORM_ID,
        "input_layer": "postprocessed_action_chunk",
        "output_dtype": "float64",
        "pose_mapping": "numpy.clip_to_robosuite_controller_input_bounds",
    }


def environment_action_transform_hash() -> str:
    return sha256_bytes(canonical_json_bytes(environment_action_transform_spec()))


def to_environment_action(postprocessed: np.ndarray) -> np.ndarray:
    """Apply robosuite's deterministic controller and gripper canonicalization.

    The postprocessor output remains unchanged. A distinct environment-action
    array clips the six OSC pose inputs to the controller's documented input
    bounds and reduces the Panda gripper scalar to its documented sign.
    """
    post = np.asarray(postprocessed, dtype=np.float64)
    if post.ndim != 2 or post.shape[1] != 7:
        raise ContractError("postprocessed action must have shape [H, 7]")
    if post.shape[0] <= 0:
        raise ContractError("postprocessed action horizon must be positive")
    if not np.isfinite(post).all():
        raise ContractError("postprocessed action contains non-finite values")
    if np.any(np.abs(post[:, 6]) > POSTPROCESSED_GRIPPER_ABS_LIMIT):
        raise ContractError("postprocessed gripper exceeds the trusted source sanity limit")
    environment = post.copy()
    environment[:, :6] = np.clip(
        environment[:, :6], ENVIRONMENT_POSE_MIN, ENVIRONMENT_POSE_MAX
    )
    environment[:, 6] = np.sign(environment[:, 6])
    return environment


def load_contract_identity(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    identity = raw.get("contract_identity", raw)
    if set(identity) != set(IDENTITY_FIELDS):
        raise ContractError("deployment identity does not contain the exact C3G identity fields")
    if identity["policy_protocol_version"] != PROTOCOL_VERSION:
        raise ContractError("unsupported policy protocol version")
    if identity["response_schema_version"] != RESPONSE_SCHEMA:
        raise ContractError("deployment response schema does not match service code")
    if identity["environment_action_transform_id"] != ENVIRONMENT_ACTION_TRANSFORM_ID:
        raise ContractError("deployment environment action transform ID mismatch")
    if identity["environment_action_transform_hash"] != environment_action_transform_hash():
        raise ContractError("deployment environment action transform hash mismatch")
    if int(identity["chunk_size"]) <= 0:
        raise ContractError("chunk_size must be positive")
    for field in IDENTITY_FIELDS:
        if identity[field] in (None, "", "UNKNOWN"):
            raise ContractError(f"identity field is not explicit: {field}")
    return dict(identity)


def decode_stable_observation(payload: bytes, *, max_bytes: int) -> dict[str, np.ndarray]:
    if len(payload) > max_bytes:
        raise ContractError("observation payload exceeds configured byte limit")
    try:
        encoded = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractError("observation bytes are not C3G stable-observation JSON") from exc
    if not isinstance(encoded, dict) or not encoded:
        raise ContractError("stable observation must be a non-empty object")
    result: dict[str, np.ndarray] = {}
    for key in sorted(encoded):
        item = encoded[key]
        if not isinstance(item, dict) or set(item) != {"dtype", "shape", "bytes_base64"}:
            raise ContractError(f"invalid stable observation entry: {key}")
        try:
            dtype = np.dtype(str(item["dtype"]))
            shape = tuple(int(value) for value in item["shape"])
            raw = base64.b64decode(str(item["bytes_base64"]), validate=True)
        except (TypeError, ValueError) as exc:
            raise ContractError(f"invalid observation array encoding: {key}") from exc
        if any(value < 0 for value in shape):
            raise ContractError(f"negative observation shape: {key}")
        expected = int(np.prod(shape, dtype=np.int64)) * dtype.itemsize
        if len(raw) != expected:
            raise ContractError(f"observation byte length mismatch: {key}")
        result[str(key)] = np.frombuffer(raw, dtype=dtype).reshape(shape).copy()
    return result


def raw_libero_to_lerobot(observation: Mapping[str, np.ndarray]) -> dict[str, Any]:
    """Map C3G's raw LIBERO observation to the exact LeRobot env input schema."""
    if "pixels" in observation and "robot_state" in observation:
        return dict(observation)
    required = (
        "agentview_image",
        "robot0_eye_in_hand_image",
        "robot0_eef_pos",
        "robot0_eef_quat",
        "robot0_gripper_qpos",
    )
    missing = [key for key in required if key not in observation]
    if missing:
        raise ContractError(f"raw LIBERO observation missing required keys: {missing}")
    agent = np.asarray(observation["agentview_image"])
    wrist = np.asarray(observation["robot0_eye_in_hand_image"])
    for name, image in (("agentview_image", agent), ("robot0_eye_in_hand_image", wrist)):
        if image.ndim != 3 or image.shape[-1] != 3 or image.dtype != np.uint8:
            raise ContractError(f"{name} must be uint8 HxWx3")
    return {
        "pixels": {"image": agent, "image2": wrist},
        "robot_state": {
            "eef": {
                "pos": np.asarray(observation["robot0_eef_pos"]),
                "quat": np.asarray(observation["robot0_eef_quat"]),
            },
            "gripper": {"qpos": np.asarray(observation["robot0_gripper_qpos"])},
        },
    }


def synthetic_preflight_observation(size: int) -> dict[str, np.ndarray]:
    """Registered contract-only input for C3G's non-JSON preflight sentinel.

    The returned actions still come from the loaded frozen policy. This input is
    never used for collection and is reported as a distinct input mode.
    """
    return {
        "agentview_image": np.zeros((size, size, 3), dtype=np.uint8),
        "robot0_eye_in_hand_image": np.zeros((size, size, 3), dtype=np.uint8),
        "robot0_eef_pos": np.zeros(3, dtype=np.float64),
        "robot0_eef_quat": np.asarray([0.0, 0.0, 0.0, 1.0], dtype=np.float64),
        "robot0_gripper_qpos": np.zeros(2, dtype=np.float64),
    }


class FrozenPI05Runtime:
    def __init__(self, config: Mapping[str, Any], identity: Mapping[str, Any]) -> None:
        self.config = dict(config)
        self.identity = dict(identity)
        self.lock = threading.Lock()
        self.response_cache: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        self.request_fingerprints: dict[str, str] = {}
        repo_parent = str(Path(self.config["ghost_gripper_repo"]).resolve().parent)
        if repo_parent not in sys.path:
            sys.path.insert(0, repo_parent)
        from ghost_gripper_experiments import libero_runner as runner

        self.runner = runner
        args = SimpleNamespace(
            lerobot_src=str(Path(self.config["lerobot_src"]).resolve()),
            policy_path=str(Path(self.config["policy_path"]).resolve()),
            device=str(self.config["device"]),
            suite=str(self.config["suite"]),
            observation_size=int(self.config["observation_size"]),
        )
        libs = runner._lazy_imports(args.lerobot_src)
        self.torch = libs["torch"]
        self.args = args
        self._configure_determinism()
        self.runtime = runner.load_runtime(args)
        devices = {str(parameter.device) for parameter in self.runtime.policy.parameters()}
        expected_device = str(self.config["device"])
        if not all(value.startswith(expected_device) for value in devices):
            raise RuntimeError(f"policy loaded on unexpected devices: {sorted(devices)}")
        self.loaded = True

    def _configure_determinism(self) -> None:
        torch = self.torch
        torch.set_num_threads(int(self.config["torch_threads"]))
        torch.set_num_interop_threads(1)
        torch.use_deterministic_algorithms(True, warn_only=False)
        if hasattr(torch.backends, "cudnn"):
            torch.backends.cudnn.benchmark = False
            torch.backends.cudnn.deterministic = True

    def _set_seed(self, seed: int) -> None:
        random.seed(seed)
        np.random.seed(seed % (2**32))
        self.torch.manual_seed(seed)
        if self.torch.cuda.is_available():
            self.torch.cuda.manual_seed_all(seed)

    def infer(self, request: Mapping[str, Any]) -> dict[str, Any]:
        required = {
            "schema_version",
            "request_id",
            "observation_bytes_base64",
            "observation_hash",
            "instruction",
            "deterministic_seed",
            "expected_identity",
        }
        if set(request) != required:
            raise ContractError(f"inference request fields differ from contract: {sorted(set(request) ^ required)}")
        if request["schema_version"] != REQUEST_SCHEMA:
            raise ContractError("unsupported inference request schema")
        request_id = str(request["request_id"])
        if not request_id:
            raise ContractError("request_id must not be empty")
        if request["expected_identity"] != self.identity:
            raise ContractError("expected_identity does not exactly match frozen deployment")
        try:
            observation_bytes = base64.b64decode(str(request["observation_bytes_base64"]), validate=True)
        except (ValueError, TypeError) as exc:
            raise ContractError("invalid observation base64") from exc
        observation_hash = sha256_bytes(observation_bytes)
        if request["observation_hash"] != observation_hash:
            raise ContractError("observation SHA256 does not match supplied bytes")
        seed = int(request["deterministic_seed"])
        instruction = str(request["instruction"])
        if not instruction:
            raise ContractError("instruction must not be empty")
        request_fingerprint = sha256_bytes(
            canonical_json_bytes({key: request[key] for key in sorted(request) if key != "request_id"})
        )
        with self.lock:
            previous = self.request_fingerprints.get(request_id)
            if previous is not None and previous != request_fingerprint:
                raise ContractError("duplicate request_id used with a different payload")
            self.request_fingerprints[request_id] = request_fingerprint
            cache_key = sha256_bytes(
                canonical_json_bytes(
                    {
                        "observation_hash": observation_hash,
                        "instruction": instruction,
                        "seed": seed,
                        "identity": self.identity,
                    }
                )
            )
            cached = self.response_cache.get(cache_key)
            input_mode = (
                "registered_synthetic_preflight"
                if observation_bytes == PREFLIGHT_BYTES
                else "request_observation"
            )
            if cached is None:
                decoded = (
                    synthetic_preflight_observation(int(self.config["observation_size"]))
                    if observation_bytes == PREFLIGHT_BYTES
                    else decode_stable_observation(
                        observation_bytes, max_bytes=int(self.config["max_observation_bytes"])
                    )
                )
                policy_observation = raw_libero_to_lerobot(decoded)
                self._set_seed(seed)
                batch = self.runner.prepare_batch(
                    self.runtime, policy_observation, instruction, self.args.lerobot_src
                )
                with self.torch.inference_mode():
                    raw_tensor = self.runtime.policy.predict_action_chunk(batch)
                    post_tensor = self.runtime.postprocessor(raw_tensor)
                raw = raw_tensor[0].detach().cpu().numpy()
                post = post_tensor[0].detach().cpu().numpy()
                expected_shape = (int(self.identity["chunk_size"]), 7)
                if raw.shape != expected_shape or post.shape != expected_shape:
                    raise ContractError(
                        f"policy output shape mismatch: raw={raw.shape}, post={post.shape}, expected={expected_shape}"
                    )
                if not np.isfinite(raw).all() or not np.isfinite(post).all():
                    raise ContractError("policy output contains non-finite values")
                raw = np.asarray(raw, dtype=np.float64)
                post = np.asarray(post, dtype=np.float64)
                environment = to_environment_action(post)
                self.response_cache[cache_key] = (raw, post, environment)
            else:
                raw, post, environment = cached
        return {
            "schema_version": RESPONSE_SCHEMA,
            "request_id": request_id,
            "observation_hash": observation_hash,
            **self.identity,
            "raw_action_chunk": raw.tolist(),
            "postprocessed_action_chunk": post.tolist(),
            "environment_action_chunk": environment.tolist(),
            "raw_action_shape": list(raw.shape),
            "postprocessed_action_shape": list(post.shape),
            "environment_action_shape": list(environment.shape),
            "action_dtype": "float64",
            "raw_action_hash": array_hash(raw),
            "postprocessed_action_hash": array_hash(post),
            "environment_action_hash": array_hash(environment),
            "environment_action_transform_id": ENVIRONMENT_ACTION_TRANSFORM_ID,
            "environment_action_transform_hash": environment_action_transform_hash(),
            "environment_action_normalization_applied": False,
            "input_mode": input_mode,
        }
