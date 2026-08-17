"""Fail-closed reachability and immutable identity registration helpers."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping


CONTRACT_FIELDS_V1 = (
    "action_space",
    "chunk_size",
    "normalization_id",
    "policy_checkpoint_hash",
    "policy_checkpoint_revision",
    "policy_protocol_version",
    "postprocessor_hash",
    "preprocessor_hash",
    "server_code_commit",
    "server_config_hash",
)
CONTRACT_FIELDS_V2 = CONTRACT_FIELDS_V1 + (
    "response_schema_version",
    "environment_action_transform_id",
    "environment_action_transform_hash",
)
CONTRACT_FIELDS_V3 = CONTRACT_FIELDS_V2
# Backward-compatible name for auditing the currently deployed read-only v1
# authority. New v2 registration selects CONTRACT_FIELDS_V2 from the protocol.
CONTRACT_FIELDS = CONTRACT_FIELDS_V1

REGISTRATION_FIELD_MAP = {
    "checkpoint_revision": "policy_checkpoint_revision",
    "checkpoint_immutable_hash": "policy_checkpoint_hash",
    "preprocessor_hash": "preprocessor_hash",
    "postprocessor_hash": "postprocessor_hash",
    "normalization_id": "normalization_id",
    "action_space": "action_space",
    "chunk_size": "chunk_size",
    "service_code_commit": "server_code_commit",
    "service_config_hash": "server_config_hash",
    "policy_protocol_version": "policy_protocol_version",
}

MANDATORY_EVIDENCE_V1 = (
    "action_dimension",
    "action_space",
    "action_chunk_size",
    "checkpoint_id",
    "checkpoint_revision_or_sha256",
    "deterministic_inference_settings",
    "environment_versions",
    "normalization_identity_and_sha256",
    "observation_schema_version",
    "policy_architecture_version",
    "postprocessor_identity_and_sha256",
    "preprocessor_identity_and_sha256",
    "response_schema_version",
    "service_code_commit",
)

MANDATORY_EVIDENCE_V2 = (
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

# The v3 authority freezes the unchanged processor/normalization evidence with
# explicit PROVEN_UNCHANGED labels and the checkpoint with PROVEN_RECOMPUTED.
# These are still positive evidence classifications, but no v2 requirement is
# weakened to accept them retroactively.
MANDATORY_EVIDENCE_V3 = (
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
    "postprocessed_action_stage",
    "postprocessor_identity_and_sha256",
    "preprocessor_identity_and_sha256",
    "raw_action_stage",
    "response_schema_version",
    "service_code_commit",
    "service_config_hash",
)

# Backward-compatible export for existing v1 audit callers.
MANDATORY_EVIDENCE = MANDATORY_EVIDENCE_V1


class RegistrationError(RuntimeError):
    """Raised before any configuration mutation when an audit fails."""


def contract_fields_for_protocol(protocol: Any) -> tuple[str, ...]:
    value = str(protocol)
    if value == "c3g_frozen_policy_v3":
        return CONTRACT_FIELDS_V3
    if value == "c3g_frozen_policy_v2":
        return CONTRACT_FIELDS_V2
    if value == "c3g_frozen_policy_v1" or value == "protocol":
        return CONTRACT_FIELDS_V1
    raise RegistrationError(f"unsupported policy protocol version: {value}")


def mandatory_evidence_for_protocol(protocol: Any) -> tuple[str, ...]:
    value = str(protocol)
    if value == "c3g_frozen_policy_v3":
        return MANDATORY_EVIDENCE_V3
    if value == "c3g_frozen_policy_v2":
        return MANDATORY_EVIDENCE_V2
    if value == "c3g_frozen_policy_v1" or value == "protocol":
        return MANDATORY_EVIDENCE_V1
    raise RegistrationError(f"unsupported policy protocol version: {value}")


def authority_status_for_protocol(protocol: Any) -> str:
    value = str(protocol)
    if value == "c3g_frozen_policy_v3":
        # This exact status is part of the immutable d9940a... authority. The
        # online exact-match gate proves that the prepared identity is now the
        # one served by the independently managed process.
        return "SERVICE_PATCH_READY_RESTART_REQUIRED"
    if value == "c3g_frozen_policy_v2":
        return "IMMUTABLE_POLICY_IDENTITY_V2_PROVEN"
    if value == "c3g_frozen_policy_v1" or value == "protocol":
        return "IMMUTABLE_POLICY_IDENTITY_PROVEN"
    raise RegistrationError(f"unsupported policy protocol version: {value}")


def validate_configured_identity_transition(
    config: Mapping[str, Any], live_identity: Mapping[str, Any]
) -> dict[str, Any]:
    """Allow only exact re-registration or the two explicit protocol upgrades."""
    configured = config.get("expected_identity")
    if configured is None:
        return {"mode": "new_registration", "replaced_protocol": None}
    if not isinstance(configured, Mapping):
        raise RegistrationError("configured expected_identity must be an object")
    configured_dict = dict(configured)
    live_dict = dict(live_identity)
    if configured_dict == live_dict:
        return {
            "mode": "exact_reregistration",
            "replaced_protocol": configured_dict.get("policy_protocol_version"),
        }
    configured_protocol = configured_dict.get("policy_protocol_version")
    live_protocol = live_dict.get("policy_protocol_version")
    registered_v1 = (
        config.get("registration_status") == "S1_D2_IDENTITY_REGISTERED"
        and configured_protocol == "c3g_frozen_policy_v1"
        and set(configured_dict) == set(CONTRACT_FIELDS_V1)
        and bool(config.get("authority_identity_sha256"))
        and bool(config.get("identity_response_sha256"))
    )
    if registered_v1 and live_protocol == "c3g_frozen_policy_v2":
        return {"mode": "registered_v1_to_v2", "replaced_protocol": configured_protocol}
    registered_v2 = (
        config.get("registration_status") == "S1_D2_IDENTITY_REGISTERED"
        and configured_protocol == "c3g_frozen_policy_v2"
        and set(configured_dict) == set(CONTRACT_FIELDS_V2)
        and bool(config.get("authority_identity_sha256"))
        and bool(config.get("identity_response_sha256"))
    )
    if registered_v2 and live_protocol == "c3g_frozen_policy_v3":
        return {"mode": "registered_v2_to_v3", "replaced_protocol": configured_protocol}
    raise RegistrationError("existing configured identity conflicts with live identity")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def load_json_bytes(value: bytes, *, label: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RegistrationError(f"{label} is not valid UTF-8 JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise RegistrationError(f"{label} must be a JSON object")
    return parsed


def validate_reachability_responses(
    health_bytes: bytes,
    identity_bytes: bytes,
) -> tuple[dict[str, Any], dict[str, Any]]:
    health = load_json_bytes(health_bytes, label="health response")
    identity = load_json_bytes(identity_bytes, label="identity response")
    required_health = {
        "pid",
        "policy_loaded",
        "policy_protocol_version",
        "service_started_by_c3g",
        "status",
    }
    missing_health = sorted(required_health - set(health))
    if missing_health:
        raise RegistrationError(f"health response missing fields: {missing_health}")
    if health["status"] not in {"healthy", "ok"}:
        raise RegistrationError("health response is not healthy")
    if health["policy_loaded"] is not True:
        raise RegistrationError("health response does not prove policy_loaded=true")
    if health["service_started_by_c3g"] is not False:
        raise RegistrationError("service must be user-managed, not C3G-started")
    if not isinstance(health["pid"], int) or health["pid"] <= 0:
        raise RegistrationError("health response PID must be a positive integer")
    fields = contract_fields_for_protocol(identity.get("policy_protocol_version"))
    missing_identity = sorted(set(fields) - set(identity))
    if missing_identity:
        raise RegistrationError(f"identity response missing fields: {missing_identity}")
    unknown_identity = sorted(set(identity) - set(fields))
    if unknown_identity:
        raise RegistrationError(f"identity response has unexpected fields: {unknown_identity}")
    if any(value in (None, "", "UNKNOWN") for value in identity.values()):
        raise RegistrationError("identity response contains empty or UNKNOWN values")
    if health["policy_protocol_version"] != identity["policy_protocol_version"]:
        raise RegistrationError("health and identity protocol versions differ")
    return health, identity


def validate_authority(
    authority_bytes: bytes,
    live_identity: Mapping[str, Any],
    *,
    expected_authority_sha256: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    observed_sha = sha256_bytes(authority_bytes)
    if observed_sha != expected_authority_sha256:
        raise RegistrationError(
            "frozen authority SHA256 mismatch: "
            f"expected {expected_authority_sha256}, observed {observed_sha}"
        )
    authority = load_json_bytes(authority_bytes, label="frozen identity authority")
    contract = authority.get("contract_identity")
    if not isinstance(contract, dict):
        raise RegistrationError("authority contract_identity is missing")
    protocol = contract.get("policy_protocol_version")
    expected_status = authority_status_for_protocol(protocol)
    if authority.get("status") != expected_status:
        raise RegistrationError("frozen identity authority status is not proven")
    evidence = authority.get("evidence_classification")
    if not isinstance(evidence, Mapping):
        raise RegistrationError("authority evidence classification is missing")
    mandatory_evidence = mandatory_evidence_for_protocol(protocol)
    if protocol == "c3g_frozen_policy_v3":
        unproven = [
            key
            for key in mandatory_evidence
            if not str(evidence.get(key, "")).startswith("PROVEN")
        ]
    else:
        unproven = [key for key in mandatory_evidence if evidence.get(key) != "PROVEN"]
    if unproven:
        raise RegistrationError(f"mandatory authority evidence is not PROVEN: {unproven}")
    fields = contract_fields_for_protocol(protocol)
    if set(contract) != set(fields):
        raise RegistrationError("authority contract identity schema is not exact")
    if contract != dict(live_identity):
        differing = sorted(
            key for key in fields if contract.get(key) != live_identity.get(key)
        )
        raise RegistrationError(f"POLICY_IDENTITY_MISMATCH: {differing}")
    if authority.get("action_dimension") != 7:
        raise RegistrationError("authority action_dimension must equal 7")
    for key in ("observation_schema_version", "response_schema_version"):
        if not str(authority.get(key, "")).strip():
            raise RegistrationError(f"authority {key} is missing")
    return authority, contract


def atomic_write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    handle = tempfile.NamedTemporaryFile(
        mode="wb", prefix=f".{path.name}.", dir=path.parent, delete=False
    )
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
