import json
from dataclasses import asdict

import pytest

from c3g.data.fresh_lineage import (
    FreshHttpPolicyClient,
    FreshLineageIdentity,
    make_mock_service_identity,
    mock_policy_transport,
)
from c3g.data.fresh_lineage_validator import (
    FreshLineageValidationError,
    validate_collection,
    validate_parent_bundle,
)
from c3g.utils.hashing import sha256_json
from scripts.prepare_fresh_lineage_collection import prepare_mock_collection


def test_identity_rejects_unknown():
    with pytest.raises(ValueError, match="UNKNOWN"):
        FreshLineageIdentity(
            checkpoint_revision="UNKNOWN",
            checkpoint_immutable_hash=sha256_json("c"),
            preprocessor_hash=sha256_json("p"),
            postprocessor_hash=sha256_json("q"),
            normalization_id="n",
            policy_provider_type="mock",
            policy_endpoint_identity="e",
            policy_protocol_version="v",
            action_space="eef_delta",
            chunk_size=50,
            execution_prefix=20,
            environment_versions={"LIBERO": "m", "robosuite": "m", "mujoco": "m"},
            collector_code_commit="c",
            collector_config_hash=sha256_json("config"),
        )


def test_v2_optional_fields_do_not_change_historical_v1_lineage_hash():
    identity = FreshLineageIdentity(
        checkpoint_revision="revision",
        checkpoint_immutable_hash=sha256_json("checkpoint"),
        preprocessor_hash=sha256_json("preprocessor"),
        postprocessor_hash=sha256_json("postprocessor"),
        normalization_id="normalization",
        policy_provider_type="mock",
        policy_endpoint_identity="endpoint",
        policy_protocol_version="c3g_frozen_policy_v1",
        action_space="eef_delta",
        chunk_size=50,
        execution_prefix=20,
        environment_versions={"LIBERO": "1", "robosuite": "1", "mujoco": "1"},
        collector_code_commit="commit",
        collector_config_hash=sha256_json("config"),
    )
    historical_payload = {
        key: value for key, value in asdict(identity).items() if value is not None
    }
    assert identity.lineage_id == sha256_json(historical_payload)
    assert "response_schema_version" not in identity.to_dict()
    assert "environment_action_transform_id" not in identity.to_dict()


def test_mock_http_fixture_and_identity_mismatch():
    identity = make_mock_service_identity()
    client = FreshHttpPolicyClient(
        "http://mock.invalid", identity, transport=mock_policy_transport(identity)
    )
    raw, post, environment = client.request_actions(
        request_id="request-1", observation_hash=sha256_json("obs"), deterministic_seed=0
    )
    assert raw.shape == post.shape == environment.shape == (50, 7)

    def bad_transport(request):
        result = dict(mock_policy_transport(identity)(request))
        result["normalization_id"] = "silently-changed"
        return result

    bad = FreshHttpPolicyClient("http://mock.invalid", identity, transport=bad_transport)
    with pytest.raises(ValueError, match="identity mismatch"):
        bad.request_actions(
            request_id="request-1", observation_hash=sha256_json("obs"), deterministic_seed=0
        )


def test_mock_collection_strict_validation_and_resume(tmp_path):
    first = prepare_mock_collection(
        output_dir=tmp_path, max_parent_states=2, candidates_per_state=4, seed=0
    )
    second = prepare_mock_collection(
        output_dir=tmp_path, max_parent_states=2, candidates_per_state=4, seed=0
    )
    report = validate_collection(tmp_path, strict=True)
    assert first["lineage_id"] == second["lineage_id"]
    assert report["bundle_count"] == 2
    assert report["candidate_count"] == 8
    assert report["debug_only"] and report["not_for_paper"] and report["mock_policy"]


def test_corruption_detected(tmp_path):
    prepare_mock_collection(
        output_dir=tmp_path, max_parent_states=1, candidates_per_state=4, seed=0
    )
    bundle = next((tmp_path / "bundles").iterdir())
    with (bundle / "snapshot.npy").open("ab") as handle:
        handle.write(b"corruption")
    with pytest.raises(FreshLineageValidationError, match="hash mismatch"):
        validate_parent_bundle(bundle)


def test_expected_lineage_mismatch_rejected(tmp_path):
    prepare_mock_collection(
        output_dir=tmp_path, max_parent_states=1, candidates_per_state=4, seed=0
    )
    bundle = next((tmp_path / "bundles").iterdir())
    with pytest.raises(FreshLineageValidationError, match="lineage mismatch"):
        validate_parent_bundle(bundle, expected_lineage_id="f" * 64)
