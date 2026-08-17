"""HTTP client for a user-managed frozen policy service."""

from __future__ import annotations

import json
from typing import Any, Callable, Mapping, Optional
from urllib.request import Request, urlopen

from c3g.action.adapter import EEFDeltaAdapter
from c3g.policy.base import PolicyProvider, PolicyProviderError, PolicyRequest
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
    ServiceTransport,
)
from c3g.types import ActionChunk


Transport = Callable[[Mapping[str, Any]], Mapping[str, Any]]


class HttpPolicyProvider(PolicyProvider):
    """Client only: this class never creates or starts a policy server."""

    def __init__(
        self,
        endpoint: str,
        *,
        timeout_seconds: float = 30.0,
        transport: Optional[Transport] = None,
    ) -> None:
        endpoint = str(endpoint).strip()
        if not endpoint.startswith(("http://", "https://")):
            raise ValueError("endpoint must use http:// or https://")
        if float(timeout_seconds) <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.endpoint = endpoint
        self.timeout_seconds = float(timeout_seconds)
        self._transport = transport
        self._external_client: Optional[ExternalPolicyServiceClient] = None

    @classmethod
    def from_external_service_config(
        cls,
        raw_config: Mapping[str, Any],
        *,
        service_transport: Optional[ServiceTransport] = None,
    ) -> "HttpPolicyProvider":
        """Bind to the registered frozen-service contract without loading a policy."""
        config = ExternalPolicyServiceConfig.from_mapping(raw_config)
        provider = cls(
            config.base_url + config.inference_path,
            timeout_seconds=config.timeout_seconds,
        )
        provider._external_client = ExternalPolicyServiceClient(
            config, transport=service_transport
        )
        return provider

    def get_frozen_action(
        self,
        *,
        observation_bytes: bytes,
        instruction: str,
        deterministic_seed: int,
        request_id: str,
    ) -> tuple[np.ndarray, np.ndarray, ActionChunk, dict[str, Any]]:
        """Return all three action layers; execute only the explicit environment layer."""
        if self._external_client is None:
            raise PolicyProviderError("provider is not bound to a frozen external service")
        try:
            raw, post, environment, metadata = self._external_client.infer(
                observation_bytes=observation_bytes,
                instruction=instruction,
                deterministic_seed=deterministic_seed,
                request_id=request_id,
            )
            identity = self._external_client.config.expected_identity
            if identity is None:
                raise PolicyProviderError("registered external identity is unavailable")
            action = ActionChunk(
                values=environment,
                horizon=identity.chunk_size,
                action_dim=7,
                action_space=identity.action_space,
                normalization_id=identity.normalization_id,
            )
            EEFDeltaAdapter(translation_scale_m=1.0, rotation_scale_rad=1.0).validate(action)
        except PolicyProviderError:
            raise
        except Exception as exc:
            raise PolicyProviderError(f"frozen HTTP policy request failed: {exc}") from exc
        enriched = dict(metadata)
        enriched.update(
            {
                "action_dtype": str(action.values.dtype),
                "action_shape": list(action.shape),
                "normalization_applied_by_client": False,
                "postprocessed_action_is_environment_action": False,
                "environment_action_is_executable": True,
                "raw_action_hash": metadata["raw_action_hash"],
                "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                "environment_action_hash": metadata["environment_action_hash"],
                "response_identity": identity.to_dict(),
            }
        )
        return raw, post, action, enriched

    def _post_json(self, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        request = Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                result = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise PolicyProviderError(f"HTTP policy request failed: {exc}") from exc
        if not isinstance(result, dict):
            raise PolicyProviderError("HTTP policy response must be an object")
        return result

    def get_action(self, request: PolicyRequest) -> ActionChunk:
        payload = {"schema_version": "c3g_policy_request_v1", **request.to_dict()}
        response = (
            self._transport(payload) if self._transport is not None else self._post_json(payload)
        )
        if response.get("schema_version") != "c3g_policy_response_v1":
            raise PolicyProviderError("unsupported HTTP policy response schema")
        for field_name in (
            "observation_hash",
            "checkpoint_id",
            "normalization_id",
            "action_space",
            "horizon",
            "action_dim",
        ):
            if response.get(field_name) != getattr(request, field_name):
                raise PolicyProviderError(f"HTTP policy response {field_name} mismatch")
        try:
            return ActionChunk(
                values=response["action_values"],
                horizon=request.horizon,
                action_dim=request.action_dim,
                action_space=request.action_space,
                normalization_id=request.normalization_id,
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise PolicyProviderError(f"invalid HTTP policy action payload: {exc}") from exc
