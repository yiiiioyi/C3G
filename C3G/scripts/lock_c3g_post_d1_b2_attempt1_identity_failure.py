#!/usr/bin/env python3
"""Permanently lock the zero-branch B2 Attempt-1 service-identity failure."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
TARGET = CONTROL / "B2_ATTEMPT1_IDENTITY_FAILURE_LOCK.json"
RUNNER = ROOT / "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py"
STDOUT = CONTROL / "B2_FORMAL_SUPERVISOR.stdout.log"
STDERR = CONTROL / "B2_FORMAL_SUPERVISOR.stderr.log"
MONITOR = CONTROL / "B2_FORMAL_SUPERVISOR.monitor.jsonl"


def main() -> int:
    if TARGET.exists():
        raise SystemExit("B2_ATTEMPT1_LOCK_ALREADY_EXISTS")
    text = STDOUT.read_text()
    required = "external policy identity mismatch: ['environment_action_transform_hash', 'environment_action_transform_id', 'policy_protocol_version', 'response_schema_version', 'server_code_commit', 'server_config_hash']"
    if required not in text:
        raise SystemExit("B2_ATTEMPT1_SIGNATURE_MISMATCH")
    output = CONTROL / "formal_144"
    complete = len(list((output / "branches").rglob("branch_manifest.json"))) if output.exists() else 0
    value = {
        "schema_version": "c3g_post_d1_b2_attempt1_failure_lock_v1",
        "status": "B2_ATTEMPT1_SERVICE_IDENTITY_CONFIG_MISMATCH_LOCKED_ZERO_BRANCHES",
        "failure_stage": "preflight_identity_before_fixed_action_probe_and_before_simulator",
        "complete_formal_branches": complete,
        "formal_provider_inference": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "metrics_published": False,
        "automatic_retry": False,
        "configured_identity": "configs/external_policy_identity_v2.registered.json",
        "live_identity": "configs/external_policy_identity.json",
        "classification": "LAUNCHER_PREFLIGHT_CONFIG_VERSION_MISMATCH_NOT_SCIENTIFIC",
        "source_sha256": {
            "runner_attempt1": sha256_file(RUNNER),
            "stdout": sha256_file(STDOUT),
            "stderr": sha256_file(STDERR),
            "monitor": sha256_file(MONITOR),
            "configured_v2": sha256_file(ROOT / "configs/external_policy_identity_v2.registered.json"),
            "registered_live_v3": sha256_file(ROOT / "configs/external_policy_identity.json"),
        },
    }
    value["lock_sha256"] = sha256_json(value)
    temporary = TARGET.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(TARGET)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
