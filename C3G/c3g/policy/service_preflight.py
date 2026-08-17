"""Strict client-only preflight for a user-managed frozen policy service."""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import numpy as np

from c3g.data.fresh_lineage import PolicyServiceIdentity
from c3g.utils.hashing import sha256_json


ServiceTransport = Callable[[str, str, Optional[Mapping[str, Any]]], Mapping[str, Any]]


class ExternalPolicyServiceError(RuntimeError):
    pass


class ExternalPolicyServiceUnavailable(ExternalPolicyServiceError):
    pass


def _safe_http_headers(headers: Any) -> dict[str, str]:
    """Preserve response metadata while redacting credential-bearing headers."""

    secret_fragments = ("authorization", "cookie", "api-key", "apikey", "token", "secret")
    items = headers.items() if headers is not None and hasattr(headers, "items") else ()
    return {
        str(key): (
            "<redacted>"
            if any(fragment in str(key).lower() for fragment in secret_fragments)
            else str(value)
        )
        for key, value in items
    }


def _parse_http_error_detail(
    status_code: int, response_body: bytes
) -> tuple[Any | None, str, str]:
    parsed: Any | None = None
    try:
        parsed = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        pass
    error_code = f"HTTP_{int(status_code)}"
    error_stage = "service_http"
    if isinstance(parsed, Mapping):
        explicit_code = parsed.get("error_code", parsed.get("code"))
        explicit_stage = parsed.get("error_stage", parsed.get("stage"))
        if explicit_code is not None:
            error_code = str(explicit_code)
        if explicit_stage is not None:
            error_stage = str(explicit_stage)
        elif status_code == 422 and isinstance(parsed.get("detail"), list):
            error_stage = "request_validation"
    return parsed, error_code, error_stage


class PolicyServiceHTTPError(ExternalPolicyServiceError):
    """Evidence-preserving non-2xx response from the frozen policy service."""

    def __init__(
        self,
        *,
        status_code: int,
        reason: str,
        headers: Mapping[str, str],
        response_body: bytes,
        request_id: str,
        request_hash: str,
        observation_hash: str,
        service_identity_sha256: str,
        request_context: Mapping[str, Any] | None = None,
    ) -> None:
        parsed, error_code, error_stage = _parse_http_error_detail(
            status_code, response_body
        )
        self.status_code = int(status_code)
        self.reason = str(reason)
        self.headers = dict(headers)
        self.response_body = bytes(response_body)
        self.response_body_sha256 = hashlib.sha256(self.response_body).hexdigest()
        self.parsed_detail = parsed
        self.error_code = error_code
        self.error_stage = error_stage
        self.request_id = str(request_id)
        self.request_hash = str(request_hash)
        self.observation_hash = str(observation_hash)
        self.service_identity_sha256 = str(service_identity_sha256)
        context = dict(request_context or {})
        self.task_id = context.get("task_id")
        self.episode_id = context.get("episode_id", context.get("episode_index"))
        self.decision_index = context.get("decision_index")
        self.environment_step = context.get("environment_step")
        super().__init__(
            f"policy service HTTP {self.status_code} {self.reason}; "
            f"request_id={self.request_id}; error_code={self.error_code}; "
            f"error_stage={self.error_stage}; body_sha256={self.response_body_sha256}"
        )

    def to_evidence_dict(self) -> dict[str, Any]:
        return {
            "status_code": self.status_code,
            "reason": self.reason,
            "headers": dict(self.headers),
            "response_body_base64": base64.b64encode(self.response_body).decode("ascii"),
            "response_body_sha256": self.response_body_sha256,
            "parsed_detail": self.parsed_detail,
            "error_code": self.error_code,
            "error_stage": self.error_stage,
            "request_id": self.request_id,
            "request_hash": self.request_hash,
            "observation_hash": self.observation_hash,
            "service_identity_sha256": self.service_identity_sha256,
            "task_id": self.task_id,
            "episode_id": self.episode_id,
            "decision_index": self.decision_index,
            "environment_step": self.environment_step,
        }


def build_inference_payload(
    *,
    identity: PolicyServiceIdentity,
    observation_bytes: bytes,
    instruction: str,
    deterministic_seed: int,
    request_id: str,
) -> dict[str, Any]:
    if identity.policy_protocol_version == "c3g_frozen_policy_v3":
        request_schema = "c3g_frozen_policy_request_v3"
    elif identity.policy_protocol_version == "c3g_frozen_policy_v2":
        request_schema = "c3g_frozen_policy_request_v2"
    else:
        raise ExternalPolicyServiceError(
            "policy protocol has no explicit executable environment action"
        )
    return {
        "schema_version": request_schema,
        "request_id": str(request_id),
        "observation_bytes_base64": base64.b64encode(observation_bytes).decode("ascii"),
        "observation_hash": hashlib.sha256(observation_bytes).hexdigest(),
        "instruction": str(instruction),
        "deterministic_seed": int(deterministic_seed),
        "expected_identity": identity.to_dict(),
    }


def inference_request_body(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class ExternalPolicyServiceConfig:
    base_url: str
    health_path: str
    identity_path: str
    inference_path: str
    timeout_seconds: float
    expected_identity: Optional[PolicyServiceIdentity]

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ExternalPolicyServiceConfig":
        identity_raw = raw.get("expected_identity")
        identity = None if identity_raw is None else PolicyServiceIdentity(**identity_raw)
        return cls(
            base_url=str(raw["base_url"]).rstrip("/"),
            health_path=str(raw.get("health_path", "/health")),
            identity_path=str(raw.get("identity_path", "/identity")),
            inference_path=str(raw.get("inference_path", "/actions")),
            timeout_seconds=float(raw.get("timeout_seconds", 5.0)),
            expected_identity=identity,
        )

    def __post_init__(self) -> None:
        if not self.base_url.startswith(("http://", "https://")):
            raise ValueError("external policy base_url must be HTTP(S)")
        if self.timeout_seconds <= 0:
            raise ValueError("external policy timeout must be positive")
        for path in (self.health_path, self.identity_path, self.inference_path):
            if not path.startswith("/"):
                raise ValueError("service endpoint paths must start with /")


class ExternalPolicyServiceClient:
    """Network client only. It cannot start, load, or restart a policy."""

    def __init__(
        self,
        config: ExternalPolicyServiceConfig,
        *,
        transport: Optional[ServiceTransport] = None,
    ) -> None:
        self.config = config
        self.transport = transport

    def _request(
        self,
        method: str,
        path: str,
        payload: Optional[Mapping[str, Any]] = None,
        *,
        request_context: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        if self.transport is not None:
            result = self.transport(method, path, payload)
        else:
            data = None if payload is None else inference_request_body(payload)
            request = Request(
                self.config.base_url + path,
                data=data,
                method=method,
                headers={"Content-Type": "application/json"},
            )
            try:
                with urlopen(request, timeout=self.config.timeout_seconds) as response:
                    result = json.loads(response.read().decode("utf-8"))
            except HTTPError as exc:
                response_body = exc.read()
                payload_map = payload or {}
                identity_hash = (
                    ""
                    if self.config.expected_identity is None
                    else sha256_json(self.config.expected_identity.to_dict())
                )
                raise PolicyServiceHTTPError(
                    status_code=int(exc.code),
                    reason=str(exc.reason),
                    headers=_safe_http_headers(exc.headers),
                    response_body=response_body,
                    request_id=str(payload_map.get("request_id", "")),
                    request_hash=("" if data is None else hashlib.sha256(data).hexdigest()),
                    observation_hash=str(payload_map.get("observation_hash", "")),
                    service_identity_sha256=identity_hash,
                    request_context=request_context,
                ) from exc
            except (OSError, URLError, TimeoutError, json.JSONDecodeError) as exc:
                raise ExternalPolicyServiceUnavailable(
                    f"external policy service unavailable: {type(exc).__name__}: {exc}"
                ) from exc
        if not isinstance(result, Mapping):
            raise ExternalPolicyServiceError("service response must be a JSON object")
        return result

    def health(self) -> Mapping[str, Any]:
        response = self._request("GET", self.config.health_path)
        if response.get("status") not in {"ok", "healthy"}:
            raise ExternalPolicyServiceError("health endpoint did not report healthy status")
        if not str(response.get("policy_protocol_version", "")).strip():
            raise ExternalPolicyServiceError("health response missing policy protocol version")
        return response

    def identity(self) -> PolicyServiceIdentity:
        if self.config.expected_identity is None:
            raise ExternalPolicyServiceError("expected immutable service identity is not configured")
        response = self._request("GET", self.config.identity_path)
        observed = PolicyServiceIdentity(**response)
        if observed.to_dict() != self.config.expected_identity.to_dict():
            differing = sorted(
                key
                for key, expected in self.config.expected_identity.to_dict().items()
                if observed.to_dict().get(key) != expected
            )
            raise ExternalPolicyServiceError(
                f"external policy identity mismatch: {differing}"
            )
        return observed

    def infer(
        self,
        *,
        observation_bytes: bytes,
        instruction: str,
        deterministic_seed: int,
        request_id: str,
        request_context: Mapping[str, Any] | None = None,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
        identity = self.identity()
        if identity.policy_protocol_version not in {
            "c3g_frozen_policy_v2",
            "c3g_frozen_policy_v3",
        }:
            raise ExternalPolicyServiceError(
                "policy protocol has no explicit executable environment action"
            )
        payload = build_inference_payload(
            identity=identity,
            observation_bytes=observation_bytes,
            instruction=instruction,
            deterministic_seed=deterministic_seed,
            request_id=request_id,
        )
        observation_hash = str(payload["observation_hash"])
        response = self._request(
            "POST",
            self.config.inference_path,
            payload,
            request_context=request_context,
        )
        expected_response_schema = identity.response_schema_version
        if response.get("schema_version") != expected_response_schema:
            raise ExternalPolicyServiceError("unsupported inference response schema")
        if response.get("request_id") != request_id:
            raise ExternalPolicyServiceError("inference request_id mismatch")
        if response.get("observation_hash") != observation_hash:
            raise ExternalPolicyServiceError("inference observation hash mismatch")
        for field, expected in identity.to_dict().items():
            if response.get(field) != expected:
                raise ExternalPolicyServiceError(
                    f"inference identity silently changed: {field}"
                )
        shape = (identity.chunk_size, 7)
        raw = np.asarray(response.get("raw_action_chunk"), dtype=np.float64)
        post = np.asarray(response.get("postprocessed_action_chunk"), dtype=np.float64)
        environment = np.asarray(response.get("environment_action_chunk"), dtype=np.float64)
        if raw.shape != shape or post.shape != shape or environment.shape != shape:
            raise ExternalPolicyServiceError("inference action shape mismatch")
        if not all(np.isfinite(value).all() for value in (raw, post, environment)):
            raise ExternalPolicyServiceError("inference action contains non-finite values")
        if response.get("environment_action_transform_id") != identity.environment_action_transform_id:
            raise ExternalPolicyServiceError("environment action transform ID mismatch")
        if response.get("environment_action_transform_hash") != identity.environment_action_transform_hash:
            raise ExternalPolicyServiceError("environment action transform hash mismatch")
        if response.get("environment_action_normalization_applied") is not False:
            raise ExternalPolicyServiceError("double normalization or unspecified normalization rejected")
        if identity.policy_protocol_version == "c3g_frozen_policy_v3":
            expected_pose = np.clip(post[:, :6], -1.0, 1.0)
        else:
            expected_pose = post[:, :6]
        expected_gripper = np.sign(post[:, 6])
        pose_exact = np.array_equal(environment[:, :6], expected_pose)
        gripper_exact = np.array_equal(environment[:, 6], expected_gripper)
        environment_in_range = bool(
            np.all(environment >= -1.0) and np.all(environment <= 1.0)
        )
        if identity.policy_protocol_version == "c3g_frozen_policy_v3":
            if not pose_exact:
                raise ExternalPolicyServiceError("environment pose transform mismatch")
            if not gripper_exact:
                raise ExternalPolicyServiceError("environment gripper transform mismatch")
            if not environment_in_range:
                raise ExternalPolicyServiceError("environment action exceeds [-1,1]")
        observed_hashes = {
            "raw_action_hash": _array_hash(raw),
            "postprocessed_action_hash": _array_hash(post),
            "environment_action_hash": _array_hash(environment),
        }
        for field, expected in observed_hashes.items():
            if response.get(field) != expected:
                raise ExternalPolicyServiceError(f"inference {field} mismatch")
        metadata = {
            "request_id": request_id,
            "request_sha256": sha256_json(payload),
            "request_body_sha256": hashlib.sha256(inference_request_body(payload)).hexdigest(),
            "observation_hash": observation_hash,
            **observed_hashes,
            "environment_action_transform_id": identity.environment_action_transform_id,
            "environment_action_transform_hash": identity.environment_action_transform_hash,
            "environment_action_normalization_applied": False,
            "identity_sha256": sha256_json(identity.to_dict()),
            "request_id_echo_exact": True,
            "observation_hash_echo_exact": True,
            "request_schema_version": payload["schema_version"],
            "response_schema_version": response.get("schema_version"),
            "action_shape": list(shape),
            "action_dtype": str(environment.dtype),
            "all_finite": True,
            "environment_pose_transform_exact": pose_exact,
            "environment_gripper_transform_exact": gripper_exact,
            "environment_action_in_valid_range": environment_in_range,
            "pose_clipped_component_count": int(
                np.count_nonzero(post[:, :6] != environment[:, :6])
            ),
            "gripper_sign_component_count": int(environment.shape[0]),
        }
        return raw, post, environment, metadata


def _array_hash(array: np.ndarray) -> str:
    value = np.ascontiguousarray(array, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(value.shape).encode("ascii"))
    digest.update(value.tobytes())
    return digest.hexdigest()


def run_service_preflight(
    client: ExternalPolicyServiceClient,
    *,
    observation_bytes: bytes,
    instruction: str,
    deterministic_seed: int,
    repeats: int = 3,
) -> dict[str, Any]:
    if repeats != 3:
        raise ValueError("external policy determinism preflight is registered for 3 repeats")
    health = client.health()
    identity = client.identity()
    rows = []
    for index in range(repeats):
        _, _, _, metadata = client.infer(
            observation_bytes=observation_bytes,
            instruction=instruction,
            deterministic_seed=deterministic_seed,
            request_id=f"c3g-preflight-{index}",
        )
        rows.append(metadata)
    raw_exact = len({row["raw_action_hash"] for row in rows}) == 1
    post_exact = len({row["postprocessed_action_hash"] for row in rows}) == 1
    environment_exact = len({row["environment_action_hash"] for row in rows}) == 1
    observation_exact = len({row["observation_hash"] for row in rows}) == 1
    passed = raw_exact and post_exact and environment_exact and observation_exact
    return {
        "status": "EXTERNAL_POLICY_SERVICE_PASS" if passed else "EXTERNAL_POLICY_DETERMINISM_FAIL",
        "health": dict(health),
        "identity": identity.to_dict(),
        "identity_sha256": sha256_json(identity.to_dict()),
        "repeat_count": repeats,
        "raw_action_hash_exact": raw_exact,
        "postprocessed_action_hash_exact": post_exact,
        "environment_action_hash_exact": environment_exact,
        "observation_hash_exact": observation_exact,
        "requests": rows,
        "collection_authorized": passed,
        "local_policy_loaded": False,
        "service_started_by_client": False,
    }
