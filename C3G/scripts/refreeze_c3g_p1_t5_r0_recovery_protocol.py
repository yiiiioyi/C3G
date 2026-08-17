#!/usr/bin/env python3
"""Refreeze the repaired P1-T5 V3 protocol without authorizing formal K8."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PROTOCOL = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
STATUS = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"
OLD_PROTOCOL = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL_V2_PRE_RECOVERY.json"
OLD_STATUS = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS_V2_PRE_RECOVERY.json"
T0 = P1 / "P1_T5_R0_RECOVERY_EXECUTION_T0.json"
RUNNER = ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"
LOADER = ROOT / "c3g/experiments/c3g_p1_t5_exact_vector.py"
CONTRACT = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
RECON_VALIDATION = P1 / "P1_T5_R0_RECONSTRUCTION_INDEPENDENT_VALIDATION.json"
ORDER = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
RECOVERY_OUTPUT = P1 / "p1_t5_v3_k8_recovery_execution"
RECOVERY_AUTH = P1 / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OLD_PROTOCOL.exists() or OLD_STATUS.exists() or T0.exists():
        raise SystemExit("P1_T5_R0_REFREEZE_OUTPUT_NOT_FRESH")
    if RECOVERY_OUTPUT.exists() or RECOVERY_AUTH.exists():
        raise SystemExit("P1_T5_R0_RECOVERY_ALREADY_STARTED_OR_AUTHORIZED")
    previous_protocol_hash = sha256_file(PROTOCOL)
    previous_status_hash = sha256_file(STATUS)
    shutil.copy2(PROTOCOL, OLD_PROTOCOL)
    shutil.copy2(STATUS, OLD_STATUS)
    old_protocol = json.loads(PROTOCOL.read_text())
    old_status = json.loads(STATUS.read_text())
    reconstruction_validation = json.loads(RECON_VALIDATION.read_text())
    if reconstruction_validation["status"] != "PASS":
        raise SystemExit("P1_T5_R0_RECONSTRUCTION_NOT_INDEPENDENTLY_VALIDATED")

    protocol = dict(old_protocol)
    protocol["schema_version"] = "c3g_p1_t5_v3_k8_formal_protocol_v3_recovery"
    protocol["status"] = "P1_T5_V3_K8_RECOVERY_PROTOCOL_FROZEN_NOT_AUTHORIZED"
    protocol["authorization"] = {
        "formal_k8_execution": "NOT_AUTHORIZED",
        "required_future_artifact": (
            "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"
        ),
        "prior_one_time_authorization_consumed": True,
    }
    protocol["recovery_revision"] = {
        "revision_id": "P1_T5_R0_EXACT_RECONSTRUCTION_R1",
        "root_cause": "PERTURBATION_VECTOR_RECONSTRUCTION_CONTRACT_MISMATCH",
        "authority_route": "ROUTE_A_EXACT_D4_VECTOR_RECOVERABLE",
        "scientific_protocol_changed": False,
        "candidate_contract_changed": False,
        "formal_workload_changed": False,
        "execution_order_changed": False,
        "perturbation_magnitudes_changed": False,
        "prior_protocol_file_sha256": previous_protocol_hash,
        "fresh_formal_output_path": str(RECOVERY_OUTPUT),
    }
    protocol["source_sha256"]["guarded_runner"] = sha256_file(RUNNER)
    protocol["source_sha256"]["exact_vector_contract"] = sha256_file(CONTRACT)
    protocol["source_sha256"]["canonical_vector_loader"] = sha256_file(LOADER)
    protocol["source_sha256"]["reconstruction_validation"] = sha256_file(
        RECON_VALIDATION
    )
    protocol["protocol_sha256"] = sha256_json(
        {key: value for key, value in protocol.items() if key != "protocol_sha256"}
    )
    atomic_json(PROTOCOL, protocol)

    status = dict(old_status)
    status["schema_version"] = "c3g_p1_t5_v3_protocol_status_v3_recovery"
    status[
        "status"
    ] = "P1_T5_V3_K8_RECOVERY_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION"
    status["latest_authoritative_goal"] = "P1_T5_V3_EXACT_RECONSTRUCTION_RECOVERY_READY"
    status["formal_k8_execution"] = "NOT_AUTHORIZED"
    status["formal_k8_branches_executed"] = 0
    status["k8_outcomes_read"] = 0
    status["provider_requests"] = 0
    status["simulator_resets"] = 0
    status["env_steps"] = 0
    status["recovery_revision"] = {
        "revision_id": "P1_T5_R0_EXACT_RECONSTRUCTION_R1",
        "prior_status_file_sha256": previous_status_hash,
        "old_incomplete_branch_permanently_excluded": True,
        "formal_recovery_output_fresh": True,
    }
    status["source_sha256"]["formal_protocol"] = sha256_file(PROTOCOL)
    status["source_sha256"]["guarded_runner"] = sha256_file(RUNNER)
    status["source_sha256"]["exact_vector_contract"] = sha256_file(CONTRACT)
    status["source_sha256"]["canonical_vector_loader"] = sha256_file(LOADER)
    status["source_sha256"]["reconstruction_validation"] = sha256_file(
        RECON_VALIDATION
    )
    status["status_sha256"] = sha256_json(
        {key: value for key, value in status.items() if key != "status_sha256"}
    )
    atomic_json(STATUS, status)

    t0_checks = {
        "protocol_recovery_frozen": protocol["status"]
        == "P1_T5_V3_K8_RECOVERY_PROTOCOL_FROZEN_NOT_AUTHORIZED",
        "status_recovery_ready": status["status"]
        == "P1_T5_V3_K8_RECOVERY_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION",
        "order_unchanged": sha256_file(ORDER)
        == "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96",
        "workload_unchanged": protocol["formal_workload"]["branches"] == 432
        and protocol["formal_workload"]["new_simulator_branches"] == 432
        and protocol["formal_workload"]["exact_reuse_branches"] == 0,
        "reconstruction_18_pass": reconstruction_validation[
            "parents_independently_recomputed"
        ]
        == 18,
        "fresh_recovery_output": not RECOVERY_OUTPUT.exists(),
        "recovery_authorization_absent": not RECOVERY_AUTH.exists(),
        "old_incomplete_preserved": (
            P1
            / "p1_t5_v3_k8_execution/branches/oc/row-28/candidate-05/"
            ".repeat-0.c3g-p1-t5-v3.tmp.failed"
        ).is_dir(),
    }
    t0 = {
        "schema_version": "c3g_p1_t5_r0_recovery_execution_t0_v1",
        "status": "P1_T5_V3_K8_RECOVERY_T0_READY_NOT_AUTHORIZED"
        if all(t0_checks.values())
        else "P1_T5_V3_K8_RECOVERY_T0_BLOCKED",
        "checks": t0_checks,
        "checks_passed": sum(t0_checks.values()),
        "checks_total": len(t0_checks),
        "expected_frozen_service_identity_sha256": (
            "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
        ),
        "live_service_check_deferred_until_future_explicit_authorization": True,
        "fresh_formal_output_path": str(RECOVERY_OUTPUT),
        "formal_k8_execution": "NOT_AUTHORIZED",
        "automatic_retry": False,
        "counters": {
            "formal_k8_branches": 0,
            "candidate_execution": 0,
            "provider_inference_requests": 0,
            "outcomes_read": 0,
            "selector_critic_opportunity_training": 0,
            "generator_mutation": 0,
            "calibration_locked": 0,
            "automatic_retries": 0,
        },
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "status": sha256_file(STATUS),
            "order": sha256_file(ORDER),
            "runner": sha256_file(RUNNER),
            "loader": sha256_file(LOADER),
            "contract": sha256_file(CONTRACT),
            "reconstruction_validation": sha256_file(RECON_VALIDATION),
        },
    }
    t0["t0_sha256"] = sha256_json(t0)
    atomic_json(T0, t0)
    if not all(t0_checks.values()):
        raise SystemExit("P1_T5_R0_RECOVERY_T0_BLOCKED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
