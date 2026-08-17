#!/usr/bin/env python3
"""Single service gate for the authorized M4 suffix execution."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
ATTEMPT = M4 / "suffix_recovery_execution"
sys.path.insert(0, str(ROOT))

from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
    run_service_preflight,
)
from c3g.utils.hashing import sha256_json


def load(path):
    return json.loads(Path(path).read_text())


def atomic_json(path, value):
    path = Path(path)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(value, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def main():
    t0 = load(ATTEMPT / "M4_SUFFIX_RECOVERY_T0.json")
    if (
        t0["status"] != "M4_SUFFIX_RECOVERY_AUTHORIZED_SERVICE_GATE_PENDING"
        or sha256_json({k: v for k, v in t0.items() if k != "lock_sha256"})
        != t0["lock_sha256"]
    ):
        raise SystemExit("suffix T0 invalid")
    target = ATTEMPT / "M4_SUFFIX_RECOVERY_SERVICE_GATE.json"
    if target.exists():
        raise SystemExit("service gate already attempted; retry forbidden")
    config = load(ROOT / "configs/external_policy_identity.json")
    authority = load(ROOT / "FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json")
    standard = load(ROOT / "outputs/f0_r2_v3_migration/r2_t3_action_gate/standard_observation_validation.json")
    observation = (ROOT / standard["observation_file"]).read_bytes()
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    try:
        result = run_service_preflight(
            client,
            observation_bytes=observation,
            instruction=standard["instruction"],
            deterministic_seed=int(standard["deterministic_seed"]),
            repeats=3,
        )
        checks = {
            "registered_endpoint": config["base_url"] == "http://127.0.0.1:8765",
            "health": result["health"]["status"] in {"ok", "healthy"},
            "identity": result["identity"] == authority["contract_identity"],
            "identity_sha": result["identity_sha256"] == config["identity_response_sha256"],
            "three_repeats": result["repeat_count"] == 3,
            "raw_exact": result["raw_action_hash_exact"],
            "post_exact": result["postprocessed_action_hash_exact"],
            "environment_exact": result["environment_action_hash_exact"],
            "observation_exact": result["observation_hash_exact"],
            "collection_gate": result["collection_authorized"],
            "local_policy_false": result["local_policy_loaded"] is False,
            "service_started_false": result["service_started_by_client"] is False,
            "standard_observation": hashlib.sha256(observation).hexdigest() == standard["observation_sha256"],
        }
        gate = {
            "schema_version": "c3g_q2_r1_m4_suffix_service_gate_v1",
            "status": (
                "M4_SUFFIX_RECOVERY_SERVICE_GATE_PASS"
                if all(checks.values()) else "M4_SUFFIX_RECOVERY_SERVICE_GATE_FAILED"
            ),
            "checks": checks,
            "passed": sum(checks.values()),
            "total": len(checks),
            "preflight": result,
            "counters": {
                "provider_inference": 3,
                "simulator_reset": 0,
                "env_step": 0,
                "suffix_complete": 0,
                "service_mutation": 0,
                "local_policy_load": 0,
                "automatic_retry": 0,
            },
        }
    except Exception as exc:
        gate = {
            "schema_version": "c3g_q2_r1_m4_suffix_service_gate_v1",
            "status": "M4_SUFFIX_RECOVERY_SERVICE_GATE_FAILED",
            "failure_type": type(exc).__name__,
            "failure": str(exc),
            "registered_endpoint": config["base_url"],
            "counters": {
                "provider_inference": 0,
                "simulator_reset": 0,
                "env_step": 0,
                "suffix_complete": 0,
                "service_mutation": 0,
                "local_policy_load": 0,
                "automatic_retry": 0,
            },
        }
    gate["gate_sha256"] = sha256_json(gate)
    atomic_json(target, gate)
    print(json.dumps({
        "status": gate["status"],
        "provider_inference": gate["counters"]["provider_inference"],
        "simulator_reset": 0,
        "env_step": 0,
    }, sort_keys=True))
    if gate["status"] != "M4_SUFFIX_RECOVERY_SERVICE_GATE_PASS":
        raise SystemExit("M4_SUFFIX_RECOVERY_SERVICE_GATE_FAILED")


if __name__ == "__main__":
    main()
