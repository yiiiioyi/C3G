#!/usr/bin/env python3
"""Outcome-blind validator for the bounded B2 Recovery-V2 preparation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
RECOVERY = CONTROL / "recovery_v2"
LOCK = CONTROL / "B2_ATTEMPT1_IDENTITY_FAILURE_LOCK.json"
RUNNER = ROOT / "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py"
SUPERVISOR = ROOT / "scripts/supervise_c3g_post_d1_b2_eqcrg_recovery_v2.py"
CONFIG = ROOT / "configs/external_policy_identity.json"
SERVICE_EQUIVALENCE = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_suffix_recovery_v1/P1_S4_SUFFIX_SERVICE_EQUIVALENCE.json"
PARENT_VALIDATION = CONTROL / "B2_PARENT_GATE_INDEPENDENT_VALIDATION.json"
FORMAL_CONTRACT_VALIDATION = CONTROL / "B2_FORMAL_EXECUTION_CONTRACT_INDEPENDENT_VALIDATION.json"


def reconstructed_attempt1_hash() -> str:
    source = RUNNER.read_text()
    source = source.replace(
        'RUN_ROOT = Path(os.environ.get("C3G_POST_D1_B2_RUN_ROOT", str(CONTROL))).resolve()\n'
        'OUTPUT = RUN_ROOT / "formal_144"\n'
        'FAILURE = RUN_ROOT / "B2_FORMAL_INFRASTRUCTURE_FAILURE.json"\n'
        'COMPLETION = RUN_ROOT / "B2_FORMAL_COMPLETION.json"',
        'OUTPUT = CONTROL / "formal_144"\n'
        'FAILURE = CONTROL / "B2_FORMAL_INFRASTRUCTURE_FAILURE.json"\n'
        'COMPLETION = CONTROL / "B2_FORMAL_COMPLETION.json"',
    )
    source = source.replace(
        'CONFIG = ROOT / "configs/external_policy_identity.json"',
        'CONFIG = ROOT / "configs/external_policy_identity_v2.registered.json"',
    )
    source = source.replace(
        'atomic_json(RUN_ROOT / "B2_FORMAL_PREFLIGHT.json", value)',
        'atomic_json(CONTROL / "B2_FORMAL_PREFLIGHT.json", value)',
    )
    return hashlib.sha256(source.encode()).hexdigest()


def main() -> int:
    lock = json.loads(LOCK.read_text())
    config = json.loads(CONFIG.read_text())
    equivalence = json.loads(SERVICE_EQUIVALENCE.read_text())
    parent = json.loads(PARENT_VALIDATION.read_text())
    formal_contract = json.loads(FORMAL_CONTRACT_VALIDATION.read_text())
    supervisor_text = SUPERVISOR.read_text()
    identity = config["expected_identity"]
    expected_actions = {
        "raw_action_hash": "1957db519941949af28b4a55bca92c22b8b73d536a888ea0a55a0cf50eefc03e",
        "postprocessed_action_hash": "f4b3f6b4280f1bd2bb8864411e4482805f8815f02466f3723137b304d154dae9",
        "environment_action_hash": "0010da3cf3bf211956eecaafc8addc8e0390ea335fed2a8981ec2effc2ed1dee",
    }
    checks = {
        "attempt1_zero_branch_lock": lock["status"] == "B2_ATTEMPT1_SERVICE_IDENTITY_CONFIG_MISMATCH_LOCKED_ZERO_BRANCHES" and lock["complete_formal_branches"] == 0 and lock["automatic_retry"] is False,
        "attempt1_runner_reconstructed_exact": reconstructed_attempt1_hash() == lock["source_sha256"]["runner_attempt1"],
        "only_runner_changes_are_v3_config_and_fresh_paths": reconstructed_attempt1_hash() == "a50dd15c02c03e725973790eb52be62c3c66871cb932b3205e7c46fd8e7f89ae",
        "v3_config_authoritative": config["registration_status"] == "S1_D2_V3_IDENTITY_REGISTERED" and identity["policy_protocol_version"] == "c3g_frozen_policy_v3" and identity["response_schema_version"] == "c3g_frozen_policy_response_v3",
        "v3_service_equivalence_historical_pass": equivalence["status"] == "P1_S4_SUFFIX_SERVICE_EQUIVALENCE_PASS" and equivalence["source_sha256"]["config"] == sha256_file(CONFIG) and equivalence["fixed_action_pass_count"] == 3,
        "fixed_action_authority_same": all(all(row[key] == value for key, value in expected_actions.items()) for row in equivalence["fixed_action_rows"]),
        "parent_gate_preserved": parent["status"] == "B2_PARENT_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_144_AUTHORIZED",
        "formal_execution_contract_validated": formal_contract["status"] == "B2_FORMAL_EXECUTION_CONTRACT_INDEPENDENT_VALIDATION_PASS",
        "authorization_gate_fail_closed": "B2_RECOVERY_V2_EXPLICIT_AUTHORIZATION_MISSING" in supervisor_text and "B2_RECOVERY_V2_AUTHORIZATION_INVALID" in supervisor_text,
        "fresh_formal_paths": not (RECOVERY / "formal_144").exists() and not (RECOVERY / "B2_FORMAL_PREFLIGHT.json").exists() and not (RECOVERY / "B2_FORMAL_COMPLETION.json").exists(),
        "no_authorization_yet": not (RECOVERY / "B2_RECOVERY_V2_AUTHORIZATION.json").exists(),
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b2_recovery_v2_preparation_validation_v1",
        "status": "B2_RECOVERY_V2_PREPARATION_PASS_AWAITING_EXPLICIT_AUTHORIZATION" if passed else "B2_RECOVERY_V2_PREPARATION_BLOCKED",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "bounded_change": ["registered service config V2 -> existing authoritative V3", "formal preflight/output/failure/completion -> fresh recovery_v2 root"],
        "scientific_protocol_changed": False,
        "parents_changed": False,
        "arms_changed": False,
        "execution_order_changed": False,
        "metrics_changed": False,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "source_sha256": {
            "attempt1_lock": sha256_file(LOCK),
            "patched_runner": sha256_file(RUNNER),
            "recovery_supervisor": sha256_file(SUPERVISOR),
            "v3_config": sha256_file(CONFIG),
            "service_equivalence": sha256_file(SERVICE_EQUIVALENCE),
            "parent_validation": sha256_file(PARENT_VALIDATION),
            "formal_contract_validation": sha256_file(FORMAL_CONTRACT_VALIDATION),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    RECOVERY.mkdir(parents=True, exist_ok=True)
    target = RECOVERY / "B2_RECOVERY_V2_PREPARATION_VALIDATION.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
