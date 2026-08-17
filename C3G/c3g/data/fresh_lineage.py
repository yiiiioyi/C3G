"""Fresh lineage identities and frozen-policy client contracts."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Any, Callable, Mapping, Optional
from urllib.request import Request, urlopen

import numpy as np

from c3g.utils.hashing import sha256_json


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _required(value: Any, name: str) -> str:
    text = str(value).strip()
    if not text or text.upper() == "UNKNOWN":
        raise ValueError(f"{name} must be explicit and must not be UNKNOWN")
    return text


def _hash(value: Any, name: str) -> str:
    text = _required(value, name).lower()
    if not _SHA256.fullmatch(text):
        raise ValueError(f"{name} must be a lowercase SHA256")
    return text


@dataclass(frozen=True)
class FreshLineageIdentity:
    checkpoint_revision: str
    checkpoint_immutable_hash: str
    preprocessor_hash: str
    postprocessor_hash: str
    normalization_id: str
    policy_provider_type: str
    policy_endpoint_identity: str
    policy_protocol_version: str
    action_space: str
    chunk_size: int
    execution_prefix: int
    environment_versions: Mapping[str, str]
    collector_code_commit: str
    collector_config_hash: str
    response_schema_version: Optional[str] = None
    environment_action_transform_id: Optional[str] = None
    environment_action_transform_hash: Optional[str] = None

    def __post_init__(self) -> None:
        for field in (
            "checkpoint_revision",
            "normalization_id",
            "policy_provider_type",
            "policy_endpoint_identity",
            "policy_protocol_version",
            "action_space",
            "collector_code_commit",
        ):
            object.__setattr__(self, field, _required(getattr(self, field), field))
        for field in (
            "checkpoint_immutable_hash",
            "preprocessor_hash",
            "postprocessor_hash",
            "collector_config_hash",
        ):
            object.__setattr__(self, field, _hash(getattr(self, field), field))
        if int(self.chunk_size) <= 0:
            raise ValueError("chunk_size must be positive")
        if not 0 < int(self.execution_prefix) <= int(self.chunk_size):
            raise ValueError("execution_prefix must be in [1, chunk_size]")
        versions = {str(key): _required(value, str(key)) for key, value in self.environment_versions.items()}
        for required_name in ("LIBERO", "robosuite", "mujoco"):
            if required_name not in versions:
                raise ValueError(f"environment_versions missing {required_name}")
        object.__setattr__(self, "chunk_size", int(self.chunk_size))
        object.__setattr__(self, "execution_prefix", int(self.execution_prefix))
        object.__setattr__(self, "environment_versions", versions)
        if self.policy_protocol_version in {
            "c3g_frozen_policy_v2",
            "c3g_frozen_policy_v3",
        }:
            for field in ("response_schema_version", "environment_action_transform_id"):
                object.__setattr__(self, field, _required(getattr(self, field), field))
            object.__setattr__(
                self,
                "environment_action_transform_hash",
                _hash(
                    self.environment_action_transform_hash,
                    "environment_action_transform_hash",
                ),
            )
            expected_schema = (
                "c3g_frozen_policy_response_v3"
                if self.policy_protocol_version == "c3g_frozen_policy_v3"
                else "c3g_frozen_policy_response_v2"
            )
            if self.response_schema_version != expected_schema:
                raise ValueError(
                    f"{self.policy_protocol_version} lineage requires {expected_schema}"
                )

    @property
    def lineage_id(self) -> str:
        # Optional v2-only fields must not perturb historical v1 lineage IDs.
        # Hash exactly the same payload that is serialized into the manifest.
        return sha256_json(
            {key: value for key, value in asdict(self).items() if value is not None}
        )

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        return {"lineage_id": self.lineage_id, **{k: v for k, v in result.items() if v is not None}}


@dataclass(frozen=True)
class PolicyServiceIdentity:
    policy_checkpoint_revision: str
    policy_checkpoint_hash: str
    preprocessor_hash: str
    postprocessor_hash: str
    normalization_id: str
    action_space: str
    chunk_size: int
    server_code_commit: str
    server_config_hash: str
    policy_protocol_version: str = "c3g_frozen_policy_v1"
    response_schema_version: Optional[str] = None
    environment_action_transform_id: Optional[str] = None
    environment_action_transform_hash: Optional[str] = None

    def __post_init__(self) -> None:
        for field in (
            "policy_checkpoint_revision",
            "normalization_id",
            "action_space",
            "server_code_commit",
            "policy_protocol_version",
        ):
            object.__setattr__(self, field, _required(getattr(self, field), field))
        for field in (
            "policy_checkpoint_hash",
            "preprocessor_hash",
            "postprocessor_hash",
            "server_config_hash",
        ):
            object.__setattr__(self, field, _hash(getattr(self, field), field))
        if int(self.chunk_size) <= 0:
            raise ValueError("chunk_size must be positive")
        if self.policy_protocol_version in {
            "c3g_frozen_policy_v2",
            "c3g_frozen_policy_v3",
        }:
            for field in ("response_schema_version", "environment_action_transform_id"):
                object.__setattr__(self, field, _required(getattr(self, field), field))
            object.__setattr__(
                self,
                "environment_action_transform_hash",
                _hash(
                    self.environment_action_transform_hash,
                    "environment_action_transform_hash",
                ),
            )
            expected_schema = (
                "c3g_frozen_policy_response_v3"
                if self.policy_protocol_version == "c3g_frozen_policy_v3"
                else "c3g_frozen_policy_response_v2"
            )
            if self.response_schema_version != expected_schema:
                raise ValueError(
                    f"{self.policy_protocol_version} policy identity requires {expected_schema}"
                )
        object.__setattr__(self, "chunk_size", int(self.chunk_size))

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        return {key: value for key, value in result.items() if value is not None}


FreshTransport = Callable[[Mapping[str, Any]], Mapping[str, Any]]


class FreshHttpPolicyClient:
    """Identity-pinned HTTP client; it never starts a policy service."""

    def __init__(
        self,
        endpoint: str,
        expected_identity: PolicyServiceIdentity,
        *,
        timeout_seconds: float = 30.0,
        transport: Optional[FreshTransport] = None,
    ) -> None:
        if not str(endpoint).startswith(("http://", "https://")):
            raise ValueError("endpoint must be HTTP(S)")
        if float(timeout_seconds) <= 0:
            raise ValueError("timeout must be positive")
        self.endpoint = str(endpoint).rstrip("/")
        self.expected_identity = expected_identity
        self.timeout_seconds = float(timeout_seconds)
        self.transport = transport

    def _post(self, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        request = Request(
            self.endpoint + "/actions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=self.timeout_seconds) as response:
            value = json.loads(response.read().decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("policy response must be an object")
        return value

    def request_actions(
        self, *, request_id: str, observation_hash: str, deterministic_seed: int
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        if self.expected_identity.policy_protocol_version != "c3g_frozen_policy_v2":
            raise ValueError("v1 policy response has no explicit environment action")
        payload = {
            "schema_version": "c3g_frozen_policy_request_v2",
            "request_id": _required(request_id, "request_id"),
            "observation_hash": _hash(observation_hash, "observation_hash"),
            "deterministic_seed": int(deterministic_seed),
            "expected_identity": self.expected_identity.to_dict(),
        }
        response = self.transport(payload) if self.transport is not None else self._post(payload)
        if response.get("schema_version") != "c3g_frozen_policy_response_v2":
            raise ValueError("unsupported policy response schema")
        if response.get("request_id") != payload["request_id"]:
            raise ValueError("request_id mismatch")
        for field, expected in self.expected_identity.to_dict().items():
            if response.get(field) != expected:
                raise ValueError(f"policy service identity mismatch: {field}")
        raw = np.asarray(response.get("raw_action_chunk"), dtype=np.float64)
        post = np.asarray(response.get("postprocessed_action_chunk"), dtype=np.float64)
        environment = np.asarray(response.get("environment_action_chunk"), dtype=np.float64)
        expected_shape = (self.expected_identity.chunk_size, 7)
        if raw.shape != expected_shape or post.shape != expected_shape or environment.shape != expected_shape:
            raise ValueError("policy action chunk shape mismatch")
        if not all(np.isfinite(value).all() for value in (raw, post, environment)):
            raise ValueError("policy action chunks must be finite")
        return raw, post, environment


def make_mock_service_identity() -> PolicyServiceIdentity:
    return PolicyServiceIdentity(
        policy_checkpoint_revision="mock-policy-revision-v1",
        policy_checkpoint_hash=sha256_json("mock-checkpoint"),
        preprocessor_hash=sha256_json("mock-preprocessor"),
        postprocessor_hash=sha256_json("mock-postprocessor"),
        normalization_id="mock-normalization-v1",
        action_space="eef_delta",
        chunk_size=50,
        server_code_commit="mock-server-commit",
        server_config_hash=sha256_json("mock-server-config"),
        policy_protocol_version="c3g_frozen_policy_v2",
        response_schema_version="c3g_frozen_policy_response_v2",
        environment_action_transform_id="libero_panda_gripper_sign_v1",
        environment_action_transform_hash=sha256_json("mock-environment-transform"),
    )


def mock_policy_transport(identity: PolicyServiceIdentity) -> FreshTransport:
    def transport(request: Mapping[str, Any]) -> Mapping[str, Any]:
        material = f"{request['request_id']}|{request['observation_hash']}|{request['deterministic_seed']}"
        seed = int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big")
        rng = np.random.default_rng(seed)
        raw = rng.uniform(-0.1, 0.1, size=(identity.chunk_size, 7))
        post = raw * 0.5
        environment = post.copy()
        environment[:, 6] = np.sign(environment[:, 6])
        return {
            "schema_version": "c3g_frozen_policy_response_v2",
            "request_id": request["request_id"],
            **identity.to_dict(),
            "raw_action_chunk": raw.tolist(),
            "postprocessed_action_chunk": post.tolist(),
            "environment_action_chunk": environment.tolist(),
        }

    return transport
