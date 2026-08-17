import hashlib

import io
import json
from email.message import Message
from urllib.error import HTTPError

import numpy as np
import pytest

from c3g.data.fresh_lineage import PolicyServiceIdentity, make_mock_service_identity
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
    ExternalPolicyServiceError,
    PolicyServiceHTTPError,
    run_service_preflight,
    _array_hash,
)


def _config(identity=None):
    return ExternalPolicyServiceConfig(
        "http://service.invalid", "/health", "/identity", "/actions", 1.0, identity
    )


def _transport(identity, *, drift=False, nondeterministic=False):
    counter = {"value": 0}

    def transport(method, path, payload):
        if path == "/health":
            return {"status": "healthy", "policy_protocol_version": identity.policy_protocol_version}
        if path == "/identity":
            result = identity.to_dict()
            if drift:
                result["normalization_id"] = "silently-changed"
            return result
        assert method == "POST" and payload is not None
        counter["value"] += 1
        value = 0.1 + (counter["value"] * 0.01 if nondeterministic else 0.0)
        raw = np.full((identity.chunk_size, 7), value)
        post = raw.copy()
        environment = post.copy()
        if identity.policy_protocol_version == "c3g_frozen_policy_v3":
            environment[:, :6] = np.clip(environment[:, :6], -1.0, 1.0)
        environment[:, 6] = np.sign(environment[:, 6])
        return {
            "schema_version": identity.response_schema_version,
            "request_id": payload["request_id"],
            "observation_hash": payload["observation_hash"],
            **identity.to_dict(),
            "raw_action_chunk": raw.tolist(),
            "postprocessed_action_chunk": post.tolist(),
            "environment_action_chunk": environment.tolist(),
            "raw_action_hash": _array_hash(raw),
            "postprocessed_action_hash": _array_hash(post),
            "environment_action_hash": _array_hash(environment),
            "environment_action_normalization_applied": False,
        }

    return transport


def _v3_identity():
    raw = make_mock_service_identity().to_dict()
    raw.update(
        {
            "policy_protocol_version": "c3g_frozen_policy_v3",
            "response_schema_version": "c3g_frozen_policy_response_v3",
            "environment_action_transform_id": "libero_osc_pose_clip_panda_gripper_sign_v2",
            "environment_action_transform_hash": "3" * 64,
        }
    )
    return PolicyServiceIdentity(**raw)


def test_health_identity_and_three_repeat_determinism_pass():
    identity = make_mock_service_identity()
    client = ExternalPolicyServiceClient(_config(identity), transport=_transport(identity))
    result = run_service_preflight(
        client,
        observation_bytes=b"same-observation",
        instruction="same instruction",
        deterministic_seed=7,
    )
    assert result["status"] == "EXTERNAL_POLICY_SERVICE_PASS"
    assert result["raw_action_hash_exact"]
    assert result["postprocessed_action_hash_exact"]
    assert result["environment_action_hash_exact"]
    assert result["collection_authorized"]
    assert len({row["observation_hash"] for row in result["requests"]}) == 1
    assert result["requests"][0]["observation_hash"] == hashlib.sha256(
        b"same-observation"
    ).hexdigest()


def test_identity_drift_is_rejected_before_inference():
    identity = make_mock_service_identity()
    client = ExternalPolicyServiceClient(
        _config(identity), transport=_transport(identity, drift=True)
    )
    with pytest.raises(ExternalPolicyServiceError, match="identity mismatch"):
        client.identity()


def test_nondeterministic_action_hash_fails_collection_gate():
    identity = make_mock_service_identity()
    client = ExternalPolicyServiceClient(
        _config(identity), transport=_transport(identity, nondeterministic=True)
    )
    result = run_service_preflight(
        client,
        observation_bytes=b"same-observation",
        instruction="same instruction",
        deterministic_seed=7,
    )
    assert result["status"] == "EXTERNAL_POLICY_DETERMINISM_FAIL"
    assert not result["collection_authorized"]


def test_missing_expected_identity_fails_closed():
    client = ExternalPolicyServiceClient(
        _config(None),
        transport=lambda method, path, payload: {
            "status": "healthy",
            "policy_protocol_version": "v1",
        },
    )
    client.health()
    with pytest.raises(ExternalPolicyServiceError, match="not configured"):
        client.identity()


def test_identity_requires_all_explicit_hashes():
    base = make_mock_service_identity().to_dict()
    base["preprocessor_hash"] = "UNKNOWN"
    with pytest.raises(ValueError, match="must be explicit"):
        PolicyServiceIdentity(**base)


def test_v1_contract_is_rejected_for_executable_inference():
    v2 = make_mock_service_identity().to_dict()
    v2.pop("response_schema_version")
    v2.pop("environment_action_transform_id")
    v2.pop("environment_action_transform_hash")
    v2["policy_protocol_version"] = "c3g_frozen_policy_v1"
    identity = PolicyServiceIdentity(**v2)
    client = ExternalPolicyServiceClient(_config(identity), transport=_transport(identity))
    with pytest.raises(ExternalPolicyServiceError, match="no explicit executable"):
        client.infer(
            observation_bytes=b"observation",
            instruction="instruction",
            deterministic_seed=0,
            request_id="request",
        )


def test_v3_request_and_three_stage_environment_transform_pass():
    identity = _v3_identity()
    seen = {}

    def transport(method, path, payload):
        if path != "/actions":
            return _transport(identity)(method, path, payload)
        seen.update(payload)
        raw = np.zeros((identity.chunk_size, 7), dtype=np.float64)
        post = raw.copy()
        post[:, 0] = np.linspace(-1.5, 1.5, identity.chunk_size)
        post[:, 6] = np.linspace(-2.0, 2.0, identity.chunk_size)
        environment = post.copy()
        environment[:, :6] = np.clip(environment[:, :6], -1.0, 1.0)
        environment[:, 6] = np.sign(environment[:, 6])
        return {
            "schema_version": identity.response_schema_version,
            "request_id": payload["request_id"],
            "observation_hash": payload["observation_hash"],
            **identity.to_dict(),
            "raw_action_chunk": raw.tolist(),
            "postprocessed_action_chunk": post.tolist(),
            "environment_action_chunk": environment.tolist(),
            "raw_action_hash": _array_hash(raw),
            "postprocessed_action_hash": _array_hash(post),
            "environment_action_hash": _array_hash(environment),
            "environment_action_normalization_applied": False,
        }

    client = ExternalPolicyServiceClient(_config(identity), transport=transport)
    _, post, environment, metadata = client.infer(
        observation_bytes=b"v3-observation",
        instruction="v3 instruction",
        deterministic_seed=0,
        request_id="v3-request",
    )
    assert seen["schema_version"] == "c3g_frozen_policy_request_v3"
    assert np.array_equal(environment[:, :6], np.clip(post[:, :6], -1.0, 1.0))
    assert np.array_equal(environment[:, 6], np.sign(post[:, 6]))
    assert metadata["request_id_echo_exact"]
    assert metadata["observation_hash_echo_exact"]
    assert metadata["environment_action_in_valid_range"]
    assert metadata["pose_clipped_component_count"] > 0


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (
            lambda response: response["environment_action_chunk"][0].__setitem__(0, 0.0),
            "environment pose transform mismatch",
        ),
        (
            lambda response: response["environment_action_chunk"][0].__setitem__(6, 0.0),
            "environment gripper transform mismatch",
        ),
    ],
)
def test_v3_environment_transform_mismatch_fails_closed(mutation, message):
    identity = _v3_identity()
    good = _transport(identity)

    def bad(method, path, payload):
        response = dict(good(method, path, payload))
        if path == "/actions":
            response["environment_action_chunk"] = [
                list(row) for row in response["environment_action_chunk"]
            ]
            mutation(response)
            changed = np.asarray(response["environment_action_chunk"], dtype=np.float64)
            response["environment_action_hash"] = _array_hash(changed)
        return response

    client = ExternalPolicyServiceClient(_config(identity), transport=bad)
    with pytest.raises(ExternalPolicyServiceError, match=message):
        client.infer(
            observation_bytes=b"observation",
            instruction="instruction",
            deterministic_seed=0,
            request_id="request",
        )


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda response: response.__setitem__("environment_action_transform_hash", "0" * 64), "environment_action_transform_hash"),
        (lambda response: response.__setitem__("environment_action_normalization_applied", True), "double normalization"),
        (lambda response: response.__setitem__("environment_action_hash", "0" * 64), "environment_action_hash"),
    ],
)
def test_v2_response_contract_mismatch_fails_closed(mutation, message):
    identity = make_mock_service_identity()
    good = _transport(identity)

    def bad(method, path, payload):
        response = dict(good(method, path, payload))
        if path == "/actions":
            mutation(response)
        return response

    client = ExternalPolicyServiceClient(_config(identity), transport=bad)
    with pytest.raises(ExternalPolicyServiceError, match=message):
        client.infer(
            observation_bytes=b"observation",
            instruction="instruction",
            deterministic_seed=0,
            request_id="request",
        )


def _raised_http_error(status, body, headers=None):
    message = Message()
    for key, value in (headers or {}).items():
        message[key] = value
    return HTTPError(
        "http://service.invalid/actions",
        status,
        "Unprocessable Entity" if status == 422 else "Failure",
        message,
        io.BytesIO(body),
    )


def _request_payload():
    return {
        "request_id": "task-0-episode-0-decision-12",
        "observation_hash": "a" * 64,
        "instruction": "put the object away",
    }


@pytest.mark.parametrize("status", [400, 409, 422, 500])
def test_http_statuses_preserve_raw_body_and_context(monkeypatch, status):
    body = json.dumps(
        {"error_code": "ACTION_REJECTED", "error_stage": "environment_transform"}
    ).encode()

    def fail(*args, **kwargs):
        raise _raised_http_error(
            status,
            body,
            {"Content-Type": "application/json", "Set-Cookie": "private=value"},
        )

    monkeypatch.setattr("c3g.policy.service_preflight.urlopen", fail)
    identity = make_mock_service_identity()
    client = ExternalPolicyServiceClient(_config(identity))
    with pytest.raises(PolicyServiceHTTPError) as caught:
        client._request(
            "POST",
            "/actions",
            _request_payload(),
            request_context={
                "task_id": 0,
                "episode_index": 0,
                "decision_index": 12,
                "environment_step": 120,
            },
        )
    error = caught.value
    assert error.status_code == status
    assert error.response_body == body
    assert error.response_body_sha256 == hashlib.sha256(body).hexdigest()
    assert error.error_code == "ACTION_REJECTED"
    assert error.error_stage == "environment_transform"
    assert error.request_id == "task-0-episode-0-decision-12"
    assert error.observation_hash == "a" * 64
    assert error.task_id == 0 and error.episode_id == 0
    assert error.decision_index == 12 and error.environment_step == 120
    evidence = error.to_evidence_dict()
    assert evidence["headers"]["Set-Cookie"] == "<redacted>"
    assert "instruction" not in evidence
    assert error.request_hash
    assert error.response_body == body  # still readable after HTTPError.read()


def test_fastapi_422_detail_is_classified_as_request_validation(monkeypatch):
    body = json.dumps(
        {"detail": [{"type": "missing", "loc": ["body", "instruction"]}]}
    ).encode()
    monkeypatch.setattr(
        "c3g.policy.service_preflight.urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(_raised_http_error(422, body)),
    )
    client = ExternalPolicyServiceClient(_config(make_mock_service_identity()))
    with pytest.raises(PolicyServiceHTTPError) as caught:
        client._request("POST", "/actions", _request_payload())
    assert caught.value.error_code == "HTTP_422"
    assert caught.value.error_stage == "request_validation"
    assert caught.value.parsed_detail["detail"][0]["type"] == "missing"


def test_service_explicit_422_json_is_preserved(monkeypatch):
    body = b'{"error":"postprocessed pose exceeds the LIBERO environment range"}'
    monkeypatch.setattr(
        "c3g.policy.service_preflight.urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(_raised_http_error(422, body)),
    )
    client = ExternalPolicyServiceClient(_config(make_mock_service_identity()))
    with pytest.raises(PolicyServiceHTTPError) as caught:
        client._request("POST", "/actions", _request_payload())
    assert caught.value.parsed_detail == {
        "error": "postprocessed pose exceeds the LIBERO environment range"
    }
    assert caught.value.response_body == body


def test_non_json_422_body_is_preserved(monkeypatch):
    body = b"binary-ish error\x00body"
    monkeypatch.setattr(
        "c3g.policy.service_preflight.urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(_raised_http_error(422, body)),
    )
    client = ExternalPolicyServiceClient(_config(make_mock_service_identity()))
    with pytest.raises(PolicyServiceHTTPError) as caught:
        client._request("POST", "/actions", _request_payload())
    assert caught.value.parsed_detail is None
    assert caught.value.response_body == body


def test_http_200_json_path_is_unchanged(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"status":"healthy","policy_protocol_version":"v2"}'

    monkeypatch.setattr("c3g.policy.service_preflight.urlopen", lambda *args, **kwargs: Response())
    client = ExternalPolicyServiceClient(_config(make_mock_service_identity()))
    assert client.health()["status"] == "healthy"
