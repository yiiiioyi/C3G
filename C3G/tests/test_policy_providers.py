import json
from pathlib import Path

import numpy as np
import pytest

from c3g.policy import (
    CachedPolicyProvider,
    HttpPolicyProvider,
    MockPolicyProvider,
    PolicyProviderError,
    PolicyRequest,
)
from c3g.utils.hashing import sha256_file


OBSERVATION_HASH = "a" * 64


def _request(**updates) -> PolicyRequest:
    payload = {
        "cache_key": "task7-seed1-step2",
        "observation_hash": OBSERVATION_HASH,
        "checkpoint_id": "pi05-revision-test",
        "normalization_id": "env_action_v1",
        "action_space": "eef_delta",
        "horizon": 50,
        "action_dim": 7,
    }
    payload.update(updates)
    return PolicyRequest(**payload)


def _cached_provider(tmp_path: Path) -> CachedPolicyProvider:
    action_path = tmp_path / "action.npy"
    np.save(action_path, np.zeros((50, 7), dtype=np.float32), allow_pickle=False)
    manifest = {
        "schema_version": "c3g_policy_cache_v1",
        "entries": [
            {
                **_request().to_dict(),
                "action_path": action_path.name,
                "action_sha256": sha256_file(action_path),
            }
        ],
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return CachedPolicyProvider(manifest_path)


def test_cached_provider_loads_matching_action(tmp_path):
    action = _cached_provider(tmp_path).get_action(_request())
    assert action.shape == (50, 7)
    assert action.action_space == "eef_delta"


@pytest.mark.parametrize(
    "field,value",
    [
        ("observation_hash", "b" * 64),
        ("checkpoint_id", "other-checkpoint"),
        ("normalization_id", "other-normalization"),
    ],
)
def test_cached_provider_rejects_provenance_mismatch(tmp_path, field, value):
    provider = _cached_provider(tmp_path)
    with pytest.raises(PolicyProviderError, match="mismatch"):
        provider.get_action(_request(**{field: value}))


def test_cached_provider_rejects_modified_action(tmp_path):
    provider = _cached_provider(tmp_path)
    np.save(tmp_path / "action.npy", np.ones((50, 7)), allow_pickle=False)
    with pytest.raises(PolicyProviderError, match="SHA256 mismatch"):
        provider.get_action(_request())


def test_mock_provider_is_deterministic_and_checkpoint_bound():
    request = _request(checkpoint_id="mock_policy_v1")
    provider = MockPolicyProvider(seed=11)
    assert np.array_equal(provider.get_action(request).values, provider.get_action(request).values)
    with pytest.raises(PolicyProviderError, match="checkpoint"):
        provider.get_action(_request(checkpoint_id="wrong"))


def test_http_provider_uses_injected_transport_without_network():
    observed = []

    def transport(payload):
        observed.append(payload)
        return {
            "schema_version": "c3g_policy_response_v1",
            "observation_hash": payload["observation_hash"],
            "checkpoint_id": payload["checkpoint_id"],
            "normalization_id": payload["normalization_id"],
            "action_space": payload["action_space"],
            "horizon": payload["horizon"],
            "action_dim": payload["action_dim"],
            "action_values": np.zeros((50, 7)).tolist(),
        }

    provider = HttpPolicyProvider("http://user-managed.invalid", transport=transport)
    action = provider.get_action(_request())
    assert action.shape == (50, 7)
    assert observed[0]["schema_version"] == "c3g_policy_request_v1"


def test_http_provider_rejects_response_provenance_mismatch():
    def transport(payload):
        return {
            **payload,
            "schema_version": "c3g_policy_response_v1",
            "checkpoint_id": "unexpected",
            "action_values": np.zeros((50, 7)).tolist(),
        }

    provider = HttpPolicyProvider("http://user-managed.invalid", transport=transport)
    with pytest.raises(PolicyProviderError, match="checkpoint_id mismatch"):
        provider.get_action(_request())


def test_http_provider_frozen_service_executes_only_explicit_environment_action():
    identity = {
        "action_space": "eef_delta",
        "chunk_size": 50,
        "normalization_id": "normalization",
        "policy_checkpoint_hash": "a" * 64,
        "policy_checkpoint_revision": "checkpoint-revision",
        "policy_protocol_version": "c3g_frozen_policy_v2",
        "response_schema_version": "c3g_frozen_policy_response_v2",
        "environment_action_transform_id": "libero_panda_gripper_sign_v1",
        "environment_action_transform_hash": "f" * 64,
        "postprocessor_hash": "b" * 64,
        "preprocessor_hash": "c" * 64,
        "server_code_commit": "d" * 40,
        "server_config_hash": "e" * 64,
    }

    def transport(method, path, payload):
        if path == "/identity":
            return identity
        assert method == "POST" and path == "/actions"
        raw = np.zeros((50, 7), dtype=np.float64)
        post = np.full((50, 7), 0.25, dtype=np.float64)
        environment = post.copy()
        environment[:, 6] = 1.0
        from c3g.policy.service_preflight import _array_hash
        return {
            **identity,
            "schema_version": "c3g_frozen_policy_response_v2",
            "request_id": payload["request_id"],
            "observation_hash": payload["observation_hash"],
            "raw_action_chunk": raw.tolist(),
            "postprocessed_action_chunk": post.tolist(),
            "environment_action_chunk": environment.tolist(),
            "raw_action_hash": _array_hash(raw),
            "postprocessed_action_hash": _array_hash(post),
            "environment_action_hash": _array_hash(environment),
            "environment_action_normalization_applied": False,
        }

    provider = HttpPolicyProvider.from_external_service_config(
        {
            "base_url": "http://service.invalid",
            "expected_identity": identity,
            "inference_path": "/actions",
        },
        service_transport=transport,
    )
    raw, post, action, metadata = provider.get_frozen_action(
        observation_bytes=b"real-observation",
        instruction="pick object",
        deterministic_seed=0,
        request_id="request-0",
    )
    assert raw.shape == (50, 7)
    assert np.all(post == 0.25)
    assert np.all(action.values[:, :6] == 0.25)
    assert np.all(action.values[:, 6] == 1.0)
    assert metadata["postprocessed_action_is_environment_action"] is False
    assert metadata["environment_action_is_executable"] is True
    assert metadata["normalization_applied_by_client"] is False
    assert metadata["postprocessed_action_hash"] != metadata["environment_action_hash"]


def test_http_provider_rejects_out_of_range_explicit_environment_action():
    identity = {
        "action_space": "eef_delta",
        "chunk_size": 50,
        "normalization_id": "normalization",
        "policy_checkpoint_hash": "a" * 64,
        "policy_checkpoint_revision": "checkpoint-revision",
        "policy_protocol_version": "c3g_frozen_policy_v2",
        "response_schema_version": "c3g_frozen_policy_response_v2",
        "environment_action_transform_id": "libero_panda_gripper_sign_v1",
        "environment_action_transform_hash": "f" * 64,
        "postprocessor_hash": "b" * 64,
        "preprocessor_hash": "c" * 64,
        "server_code_commit": "d" * 40,
        "server_config_hash": "e" * 64,
    }
    from c3g.policy.service_preflight import _array_hash

    def transport(method, path, payload):
        if path == "/identity":
            return identity
        raw = np.zeros((50, 7))
        post = raw.copy()
        environment = raw.copy()
        environment[0, 6] = 1.1
        return {
            **identity,
            "schema_version": "c3g_frozen_policy_response_v2",
            "request_id": payload["request_id"],
            "observation_hash": payload["observation_hash"],
            "raw_action_chunk": raw.tolist(),
            "postprocessed_action_chunk": post.tolist(),
            "environment_action_chunk": environment.tolist(),
            "raw_action_hash": _array_hash(raw),
            "postprocessed_action_hash": _array_hash(post),
            "environment_action_hash": _array_hash(environment),
            "environment_action_normalization_applied": False,
        }

    provider = HttpPolicyProvider.from_external_service_config(
        {"base_url": "http://service.invalid", "expected_identity": identity},
        service_transport=transport,
    )
    with pytest.raises(PolicyProviderError, match="gripper command exceeds"):
        provider.get_frozen_action(
            observation_bytes=b"observation",
            instruction="instruction",
            deterministic_seed=0,
            request_id="request",
        )
