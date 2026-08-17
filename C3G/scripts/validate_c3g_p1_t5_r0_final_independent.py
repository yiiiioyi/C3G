#!/usr/bin/env python3
"""Independently validate the R0 refreeze and authorization guard."""

from __future__ import annotations

import ast
import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
T0_VALIDATION = P1 / "P1_T5_R0_RECOVERY_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
FINAL = P1 / "P1_T5_R0_FINAL_INDEPENDENT_VALIDATION.json"


def canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()


def json_sha(value: object) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if T0_VALIDATION.exists() or FINAL.exists():
        raise SystemExit("P1_T5_R0_FINAL_VALIDATION_NOT_FRESH")
    protocol_path = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
    status_path = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"
    t0_path = P1 / "P1_T5_R0_RECOVERY_EXECUTION_T0.json"
    order_path = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
    runner_path = ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"
    loader_path = ROOT / "c3g/experiments/c3g_p1_t5_exact_vector.py"
    contract_path = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
    reconstruction_path = P1 / "P1_T5_R0_RECONSTRUCTION_INDEPENDENT_VALIDATION.json"
    protocol = json.loads(protocol_path.read_text())
    status = json.loads(status_path.read_text())
    t0 = json.loads(t0_path.read_text())
    old_protocol = json.loads(
        (P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL_V2_PRE_RECOVERY.json").read_text()
    )
    runner_source = runner_path.read_text()
    ast.parse(runner_source)
    scientific_fields = [
        "branch_contract",
        "candidate_contract",
        "execution_order",
        "formal_workload",
        "inventory",
        "range_version",
    ]
    t0_checks = {
        "t0_self_hash": t0["t0_sha256"]
        == json_sha({key: value for key, value in t0.items() if key != "t0_sha256"}),
        "t0_all_checks_pass": t0["checks_passed"] == t0["checks_total"] == 8
        and all(t0["checks"].values()),
        "source_hashes_exact": t0["source_sha256"]["protocol"]
        == file_sha(protocol_path)
        and t0["source_sha256"]["status"] == file_sha(status_path)
        and t0["source_sha256"]["runner"] == file_sha(runner_path)
        and t0["source_sha256"]["loader"] == file_sha(loader_path)
        and t0["source_sha256"]["contract"] == file_sha(contract_path),
        "formal_output_fresh": not (
            P1 / "p1_t5_v3_k8_recovery_execution"
        ).exists(),
        "authorization_absent": not (
            P1 / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"
        ).exists(),
        "zero_execution": all(value == 0 for value in t0["counters"].values()),
    }
    t0_validation = {
        "schema_version": "c3g_p1_t5_r0_recovery_t0_validation_v1",
        "status": "PASS" if all(t0_checks.values()) else "FAIL",
        "checks": t0_checks,
        "checks_passed": sum(t0_checks.values()),
        "checks_total": len(t0_checks),
        "source_sha256": {
            "t0": file_sha(t0_path),
            "protocol": file_sha(protocol_path),
            "status": file_sha(status_path),
            "runner": file_sha(runner_path),
            "loader": file_sha(loader_path),
            "contract": file_sha(contract_path),
        },
        "formal_k8_branches": 0,
        "provider_inference_requests": 0,
        "outcomes_read": 0,
    }
    t0_validation["validation_sha256"] = json_sha(t0_validation)
    atomic_json(T0_VALIDATION, t0_validation)

    final_checks = {
        "protocol_self_hash": protocol["protocol_sha256"]
        == json_sha(
            {key: value for key, value in protocol.items() if key != "protocol_sha256"}
        ),
        "status_self_hash": status["status_sha256"]
        == json_sha(
            {key: value for key, value in status.items() if key != "status_sha256"}
        ),
        "scientific_contract_unchanged": all(
            protocol[field] == old_protocol[field] for field in scientific_fields
        ),
        "execution_order_file_unchanged": file_sha(order_path)
        == "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96",
        "runner_canonical_loader_only": "load_frozen_exact_perturbation_vector"
        in runner_source
        and "validate_runtime_vector" in runner_source
        and "PerturbationSpec.from_mapping(item)" not in runner_source
        and 'item["translation_xyz_m"]' not in runner_source,
        "reconstruction_validation_pass": json.loads(
            reconstruction_path.read_text()
        )["status"]
        == "PASS",
        "recovery_ready_not_authorized": protocol["status"]
        == "P1_T5_V3_K8_RECOVERY_PROTOCOL_FROZEN_NOT_AUTHORIZED"
        and status["status"]
        == "P1_T5_V3_K8_RECOVERY_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION"
        and t0["formal_k8_execution"] == "NOT_AUTHORIZED",
        "new_authorization_guard": (
            "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"
            in runner_source
            and "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZED_ONCE"
            in runner_source
        ),
        "t0_validation_pass": t0_validation["status"] == "PASS",
        "old_failure_preserved": (
            P1
            / "p1_t5_v3_k8_execution/branches/oc/row-28/candidate-05/"
            ".repeat-0.c3g-p1-t5-v3.tmp.failed"
        ).is_dir(),
        "formal_boundaries_zero": status["formal_k8_branches_executed"] == 0
        and status["provider_requests"] == 0
        and status["k8_outcomes_read"] == 0
        and status["selector_critic_opportunity_training"] == 0
        and status["generator_mutation"] == 0
        and status["calibration_locked"] == 0,
        "formal_recovery_output_fresh": not (
            P1 / "p1_t5_v3_k8_recovery_execution"
        ).exists(),
    }
    final = {
        "schema_version": "c3g_p1_t5_r0_final_validation_v1",
        "status": "PASS" if all(final_checks.values()) else "FAIL",
        "published_status": status["status"],
        "checks": final_checks,
        "checks_passed": sum(final_checks.values()),
        "checks_total": len(final_checks),
        "formal_k8_branches": 0,
        "candidate_executions": 0,
        "provider_inference_requests": 0,
        "outcomes_read": 0,
        "selector_critic_opportunity_training": 0,
        "generator_mutation": 0,
        "calibration_locked": 0,
        "automatic_retry": 0,
        "source_sha256": {
            "protocol": file_sha(protocol_path),
            "status": file_sha(status_path),
            "t0": file_sha(t0_path),
            "t0_validation": file_sha(T0_VALIDATION),
            "runner": file_sha(runner_path),
            "loader": file_sha(loader_path),
            "contract": file_sha(contract_path),
            "reconstruction_validation": file_sha(reconstruction_path),
            "order": file_sha(order_path),
        },
    }
    final["validation_sha256"] = json_sha(final)
    atomic_json(FINAL, final)
    if final["status"] != "PASS":
        raise SystemExit("P1_T5_R0_FINAL_INDEPENDENT_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
