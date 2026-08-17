#!/usr/bin/env python3
"""Read-only registered-service and determinism gate for M4 recovery attempt-2."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
EXPECTED_SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"

sys.path.insert(0, str(ROOT))
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


def load(path: Path):
    return json.loads(path.read_text())


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def bytes_hash(array):
    value = np.ascontiguousarray(array, dtype=np.float64)
    return hashlib.sha256(value.tobytes()).hexdigest()


def main():
    t0_path = OUT / "M4_R2_T0_EVIDENCE_LOCK.json"
    t0 = load(t0_path)
    if (
        t0["status"] != "M4_R2_T0_EVIDENCE_LOCK_PASS"
        or sha256_json({k: v for k, v in t0.items() if k != "evidence_lock_sha256"})
        != t0["evidence_lock_sha256"]
    ):
        raise SystemExit("T0 authority invalid")

    config_path = ROOT / "configs/external_policy_identity.json"
    authority_path = ROOT / "FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json"
    standard_path = ROOT / "outputs/f0_r2_v3_migration/r2_t3_action_gate/standard_observation_validation.json"
    config = load(config_path)
    authority = load(authority_path)
    standard = load(standard_path)
    observation_path = ROOT / standard["observation_file"]
    observation = observation_path.read_bytes()
    instruction = standard["instruction"]
    seed = int(standard["deterministic_seed"])
    prechecks = {
        "registered_endpoint_exact": config["base_url"] == standard["endpoint"] == "http://127.0.0.1:8765",
        "registered_paths_exact": (
            config["health_path"] == "/health"
            and config["identity_path"] == "/identity"
            and config["inference_path"] == "/actions"
        ),
        "authority_file_hash_exact": sha256_file(authority_path) == config["authority_identity_sha256"],
        "configured_identity_exact_authority": config["expected_identity"] == authority["contract_identity"],
        "configured_identity_sha_exact": config["identity_response_sha256"] == EXPECTED_SERVICE,
        "standard_observation_exact": (
            hashlib.sha256(observation).hexdigest() == standard["observation_sha256"]
            and sha256_file(standard_path) == t0["source_sha256"].get(
                "standard_observation_validation", sha256_file(standard_path)
            )
        ),
        "same_instruction_seed_registered": seed == 0 and bool(instruction),
    }
    if not all(prechecks.values()):
        blocked = {
            "schema_version": "c3g_q2_r1_m4_r2_service_preflight_v1",
            "status": "M4_R2_SERVICE_STILL_BLOCKED",
            "phase": "OFFLINE_REGISTERED_INPUT_CHECK",
            "prechecks": prechecks,
            "registered_endpoint": config["base_url"],
            "service_requests": 0,
            "simulator_resets": 0,
            "env_steps": 0,
            "local_policy_loaded": False,
            "service_started_restarted_modified_by_c3g": False,
            "automatic_retry": False,
        }
        blocked["preflight_sha256"] = sha256_json(blocked)
        atomic_json(OUT / "M4_R2_SERVICE_STILL_BLOCKED.json", blocked)
        raise SystemExit("M4_R2_SERVICE_STILL_BLOCKED")

    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    try:
        health = dict(client.health())
        identity = client.identity()
        identity_dict = identity.to_dict()
        identity_sha = sha256_json(identity_dict)
        requests = []
        for index in range(3):
            raw, post, environment, metadata = client.infer(
                observation_bytes=observation,
                instruction=instruction,
                deterministic_seed=seed,
                request_id=f"c3g-m4-r2-determinism-{index}",
                request_context={
                    "experiment": "C3G-Q2-R1-M4-R2",
                    "purpose": "read-only recovery determinism preflight",
                    "repeat": index,
                },
            )
            requests.append({
                **metadata,
                "raw_action_bytes_sha256": bytes_hash(raw),
                "postprocessed_action_bytes_sha256": bytes_hash(post),
                "environment_action_bytes_sha256": bytes_hash(environment),
            })
        exact_fields = [
            "raw_action_hash",
            "postprocessed_action_hash",
            "environment_action_hash",
            "raw_action_bytes_sha256",
            "postprocessed_action_bytes_sha256",
            "environment_action_bytes_sha256",
            "identity_sha256",
            "observation_hash",
        ]
        exact = {
            field: len({row[field] for row in requests}) == 1
            for field in exact_fields
        }
        checks = {
            **prechecks,
            "health_http_200_healthy": (
                health.get("status") in {"ok", "healthy"}
                and health.get("policy_loaded") is True
            ),
            "identity_http_200_exact": identity_sha == EXPECTED_SERVICE,
            "identity_fields_exact_authority": identity_dict == authority["contract_identity"],
            "checkpoint_exact": (
                identity.policy_checkpoint_hash == authority["checkpoint_immutable_hash"]
                and identity.policy_checkpoint_revision == authority["checkpoint_revision"]
            ),
            "service_commit_exact": identity.server_code_commit == authority["service_code_commit"],
            "normalization_exact": identity.normalization_id == authority["normalization_id"],
            "action_schema_exact": (
                identity.action_space == authority["action_space"]
                and identity.chunk_size == authority["chunk_size"]
                and identity.response_schema_version == authority["response_schema_version"]
            ),
            "environment_transform_exact": (
                identity.environment_action_transform_id == authority["environment_action_transform_id"]
                and identity.environment_action_transform_hash == authority["environment_action_transform_sha256"]
            ),
            "determinism_three_repeats_exact": all(exact.values()),
            "c3g_client_cpu_only": (
                os.environ.get("C3G_DEVICE", "cpu") == "cpu"
                and os.environ.get("CUDA_VISIBLE_DEVICES", "") == ""
            ),
            "local_policy_loaded_false": (
                not any(name == "torch" or name.startswith("torch.") for name in sys.modules)
                and not any(name == "lerobot" or name.startswith("lerobot.") for name in sys.modules)
            ),
            "service_not_managed_by_c3g": health.get("service_started_by_c3g") is False,
        }
        passed = all(checks.values())
        result = {
            "schema_version": "c3g_q2_r1_m4_r2_service_preflight_v1",
            "status": (
                "M4_R2_SERVICE_PREFLIGHT_PASS"
                if passed else "M4_R2_SERVICE_STILL_BLOCKED"
            ),
            "checks": checks,
            "passed": sum(checks.values()),
            "total": len(checks),
            "registered_endpoint": config["base_url"],
            "health": health,
            "identity": identity_dict,
            "identity_sha256": identity_sha,
            "determinism": {
                "repeat_count": 3,
                "observation_sha256": hashlib.sha256(observation).hexdigest(),
                "instruction_sha256": hashlib.sha256(instruction.encode()).hexdigest(),
                "deterministic_seed": seed,
                "exact_across_repeats": exact,
                "requests": requests,
            },
            "counters": {
                "health_requests": 1,
                "identity_requests": 4,
                "inference_requests": 3,
                "simulator_resets": 0,
                "env_steps": 0,
                "local_policy_loads": 0,
                "service_start_stop_restart_modify": 0,
                "automatic_retry": 0,
            },
        }
    except Exception as exc:
        result = {
            "schema_version": "c3g_q2_r1_m4_r2_service_preflight_v1",
            "status": "M4_R2_SERVICE_STILL_BLOCKED",
            "failure_type": type(exc).__name__,
            "failure": str(exc),
            "registered_endpoint": config["base_url"],
            "simulator_resets": 0,
            "env_steps": 0,
            "local_policy_loaded": False,
            "service_started_restarted_modified_by_c3g": False,
            "automatic_retry": False,
        }
        passed = False
    result["preflight_sha256"] = sha256_json(result)
    target = (
        OUT / "M4_R2_SERVICE_PREFLIGHT.json"
        if passed
        else OUT / "M4_R2_SERVICE_STILL_BLOCKED.json"
    )
    atomic_json(target, result)
    print(json.dumps({
        "status": result["status"],
        "registered_endpoint": config["base_url"],
        "determinism_repeats": 3 if passed else 0,
        "simulator_resets": 0,
        "env_steps": 0,
    }, sort_keys=True))
    if not passed:
        raise SystemExit("M4_R2_SERVICE_STILL_BLOCKED")


if __name__ == "__main__":
    main()
