import json

import pytest

from c3g.policy.registration import (
    RegistrationError,
    validate_authority,
    validate_configured_identity_transition,
    validate_reachability_responses,
)


def _contract():
    return {
        "action_space": "eef_delta",
        "chunk_size": 50,
        "normalization_id": "normalization",
        "policy_checkpoint_hash": "checkpoint",
        "policy_checkpoint_revision": "revision",
        "policy_protocol_version": "protocol",
        "postprocessor_hash": "post",
        "preprocessor_hash": "pre",
        "server_code_commit": "commit",
        "server_config_hash": "config",
    }


def _contract_v2():
    return {
        **_contract(),
        "policy_protocol_version": "c3g_frozen_policy_v2",
        "response_schema_version": "c3g_frozen_policy_response_v2",
        "environment_action_transform_id": "libero_panda_gripper_sign_v1",
        "environment_action_transform_hash": "f" * 64,
    }


def _contract_v3():
    return {
        **_contract_v2(),
        "policy_protocol_version": "c3g_frozen_policy_v3",
        "response_schema_version": "c3g_frozen_policy_response_v3",
        "environment_action_transform_id": "libero_osc_pose_clip_panda_gripper_sign_v2",
        "environment_action_transform_hash": "3" * 64,
    }


def test_reachability_requires_user_managed_loaded_service():
    health = {
        "pid": 123,
        "policy_loaded": True,
        "policy_protocol_version": "protocol",
        "service_started_by_c3g": False,
        "status": "healthy",
    }
    observed_health, observed_identity = validate_reachability_responses(
        json.dumps(health).encode(), json.dumps(_contract()).encode()
    )
    assert observed_health == health
    assert observed_identity == _contract()


def test_reachability_rejects_c3g_started_service():
    health = {
        "pid": 123,
        "policy_loaded": True,
        "policy_protocol_version": "protocol",
        "service_started_by_c3g": True,
        "status": "healthy",
    }
    with pytest.raises(RegistrationError, match="user-managed"):
        validate_reachability_responses(
            json.dumps(health).encode(), json.dumps(_contract()).encode()
        )


def test_v2_reachability_requires_transform_identity_fields():
    health = {
        "pid": 123,
        "policy_loaded": True,
        "policy_protocol_version": "c3g_frozen_policy_v2",
        "service_started_by_c3g": False,
        "status": "healthy",
    }
    _, identity = validate_reachability_responses(
        json.dumps(health).encode(), json.dumps(_contract_v2()).encode()
    )
    assert identity["environment_action_transform_hash"] == "f" * 64
    invalid = _contract_v2()
    invalid.pop("environment_action_transform_hash")
    with pytest.raises(RegistrationError, match="missing fields"):
        validate_reachability_responses(
            json.dumps(health).encode(), json.dumps(invalid).encode()
        )


def test_v3_reachability_requires_exact_v3_contract_fields():
    health = {
        "pid": 456,
        "policy_loaded": True,
        "policy_protocol_version": "c3g_frozen_policy_v3",
        "service_started_by_c3g": False,
        "status": "healthy",
    }
    observed_health, identity = validate_reachability_responses(
        json.dumps(health).encode(), json.dumps(_contract_v3()).encode()
    )
    assert observed_health == health
    assert identity == _contract_v3()


def test_authority_mismatch_fails_closed():
    authority = {
        "action_dimension": 7,
        "contract_identity": _contract(),
        "evidence_classification": {
            "action_dimension": "PROVEN",
            "action_space": "PROVEN",
            "action_chunk_size": "PROVEN",
            "checkpoint_id": "PROVEN",
            "checkpoint_revision_or_sha256": "PROVEN",
            "deterministic_inference_settings": "PROVEN",
            "environment_versions": "PROVEN",
            "normalization_identity_and_sha256": "PROVEN",
            "observation_schema_version": "PROVEN",
            "policy_architecture_version": "PROVEN",
            "postprocessor_identity_and_sha256": "PROVEN",
            "preprocessor_identity_and_sha256": "PROVEN",
            "response_schema_version": "PROVEN",
            "service_code_commit": "PROVEN",
        },
        "observation_schema_version": "observation",
        "response_schema_version": "response",
        "status": "IMMUTABLE_POLICY_IDENTITY_PROVEN",
    }
    raw = json.dumps(authority, sort_keys=True).encode()
    live = _contract()
    live["chunk_size"] = 49
    with pytest.raises(RegistrationError, match="POLICY_IDENTITY_MISMATCH"):
        validate_authority(
            raw,
            live,
            expected_authority_sha256=__import__("hashlib").sha256(raw).hexdigest(),
        )


def _authority_v2():
    evidence = {
        key: "PROVEN"
        for key in (
            "action_contract_version",
            "action_dimension",
            "action_space",
            "action_chunk_size",
            "checkpoint_id",
            "checkpoint_revision_or_sha256",
            "environment_action_stage",
            "environment_action_transform_id",
            "environment_action_transform_sha256",
            "environment_action_valid_range",
            "gripper_semantics",
            "normalization_identity_and_sha256",
            "observation_schema_version",
            "policy_architecture_version",
            "postprocessed_action_stage",
            "postprocessor_identity_and_sha256",
            "preprocessor_identity_and_sha256",
            "raw_action_stage",
            "response_schema_version",
            "service_code_commit",
            "service_config_hash",
        )
    }
    return {
        "action_dimension": 7,
        "contract_identity": _contract_v2(),
        "evidence_classification": evidence,
        "observation_schema_version": "observation",
        "response_schema_version": "c3g_frozen_policy_response_v2",
        "status": "IMMUTABLE_POLICY_IDENTITY_V2_PROVEN",
    }


def _authority_v3():
    evidence = {
        key: "PROVEN"
        for key in (
            "action_contract_version",
            "action_dimension",
            "action_space",
            "action_chunk_size",
            "checkpoint_id",
            "environment_action_stage",
            "environment_action_transform_id",
            "environment_action_transform_sha256",
            "environment_action_valid_range",
            "gripper_semantics",
            "response_schema_version",
            "service_code_commit",
            "service_config_hash",
        )
    }
    evidence.update(
        {
            "checkpoint_revision_or_sha256": "PROVEN_RECOMPUTED",
            "normalization_identity_and_sha256": "PROVEN_UNCHANGED",
            "observation_schema_version": "PROVEN_UNCHANGED",
            "postprocessed_action_stage": "PROVEN_UNCHANGED",
            "postprocessor_identity_and_sha256": "PROVEN_UNCHANGED",
            "preprocessor_identity_and_sha256": "PROVEN_UNCHANGED",
            "raw_action_stage": "PROVEN_UNCHANGED",
        }
    )
    return {
        "action_dimension": 7,
        "contract_identity": _contract_v3(),
        "evidence_classification": evidence,
        "observation_schema_version": "c3g_stable_raw_libero_observation_v1",
        "response_schema_version": "c3g_frozen_policy_response_v3",
        "status": "SERVICE_PATCH_READY_RESTART_REQUIRED",
    }
def test_v2_authority_uses_protocol_specific_status_and_evidence():
    authority = _authority_v2()
    raw = json.dumps(authority, sort_keys=True).encode()
    parsed, contract = validate_authority(
        raw,
        _contract_v2(),
        expected_authority_sha256=__import__("hashlib").sha256(raw).hexdigest(),
    )
    assert parsed == authority
    assert contract == _contract_v2()
    authority["status"] = "IMMUTABLE_POLICY_IDENTITY_PROVEN"
    invalid = json.dumps(authority, sort_keys=True).encode()
    with pytest.raises(RegistrationError, match="status is not proven"):
        validate_authority(
            invalid,
            _contract_v2(),
            expected_authority_sha256=__import__("hashlib").sha256(invalid).hexdigest(),
        )


def test_v3_authority_accepts_only_explicit_positive_evidence_variants():
    authority = _authority_v3()
    raw = json.dumps(authority, sort_keys=True).encode()
    parsed, contract = validate_authority(
        raw,
        _contract_v3(),
        expected_authority_sha256=__import__("hashlib").sha256(raw).hexdigest(),
    )
    assert parsed == authority
    assert contract == _contract_v3()
    authority["evidence_classification"]["normalization_identity_and_sha256"] = "UNKNOWN"
    invalid = json.dumps(authority, sort_keys=True).encode()
    with pytest.raises(RegistrationError, match="mandatory authority evidence"):
        validate_authority(
            invalid,
            _contract_v3(),
            expected_authority_sha256=__import__("hashlib").sha256(invalid).hexdigest(),
        )


def test_registered_v1_can_only_be_explicitly_replaced_by_v2():
    config = {
        "authority_identity_sha256": "a" * 64,
        "expected_identity": {**_contract(), "policy_protocol_version": "c3g_frozen_policy_v1"},
        "identity_response_sha256": "b" * 64,
        "registration_status": "S1_D2_IDENTITY_REGISTERED",
    }
    transition = validate_configured_identity_transition(config, _contract_v2())
    assert transition == {
        "mode": "registered_v1_to_v2",
        "replaced_protocol": "c3g_frozen_policy_v1",
    }
    invalid = dict(config)
    invalid["registration_status"] = "UNREGISTERED"
    with pytest.raises(RegistrationError, match="conflicts"):
        validate_configured_identity_transition(invalid, _contract_v2())


def test_registered_v2_can_only_be_explicitly_replaced_by_v3():
    config = {
        "authority_identity_sha256": "a" * 64,
        "expected_identity": _contract_v2(),
        "identity_response_sha256": "b" * 64,
        "registration_status": "S1_D2_IDENTITY_REGISTERED",
    }
    transition = validate_configured_identity_transition(config, _contract_v3())
    assert transition == {
        "mode": "registered_v2_to_v3",
        "replaced_protocol": "c3g_frozen_policy_v2",
    }
    invalid = dict(config)
    invalid["registration_status"] = "UNREGISTERED"
    with pytest.raises(RegistrationError, match="conflicts"):
        validate_configured_identity_transition(invalid, _contract_v3())
