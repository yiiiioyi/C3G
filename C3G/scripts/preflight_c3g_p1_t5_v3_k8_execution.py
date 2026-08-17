#!/usr/bin/env python3
"""Outcome-blind formal execution preflight for P1-T5 V3 K8."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T5_V3_K8_EXECUTION_T0.json"
FORMAL_OUTPUT = P1 / "p1_t5_v3_k8_execution"
EXPECTED_SERVICE = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)
SEED = "C3G-P1-T5-V3-K8-ORDER-20260724"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def order_key(parent_id: str, candidate_id: int, repeat_id: int) -> str:
    return hashlib.sha256(
        f"{SEED}|{parent_id}|{candidate_id}|{repeat_id}".encode()
    ).hexdigest()


def main() -> int:
    if OUTPUT.exists() or FORMAL_OUTPUT.exists():
        raise SystemExit("P1_T5_V3_EXECUTION_T0_OR_FORMAL_OUTPUT_NOT_FRESH")
    freeze_path = P1 / "P1_PERTURBATION_RANGE_FROZEN.json"
    status_path = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"
    protocol_path = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
    auth_path = P1 / "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION.json"
    auth_validation_path = (
        P1 / "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION_INDEPENDENT_VALIDATION.json"
    )
    inventory_path = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
    order_path = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
    candidates_path = P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
    runner_path = ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"
    freeze = load(freeze_path)
    status = load(status_path)
    protocol = load(protocol_path)
    auth = load(auth_path)
    auth_validation = load(auth_validation_path)
    inventory = rows(inventory_path)
    execution_order = rows(order_path)
    candidate_rows = rows(candidates_path)

    parent_ids = [row["pilot_parent_id"] for row in inventory]
    expected = sorted(
        (
            order_key(parent_id, candidate_id, repeat_id),
            parent_id,
            candidate_id,
            repeat_id,
        )
        for parent_id in parent_ids
        for candidate_id in range(8)
        for repeat_id in range(3)
    )
    order_exact = len(execution_order) == 432 and all(
        row["execution_index"] == index
        and row["order_key_sha256"] == expected_row[0]
        and row["parent_id"] == expected_row[1]
        and int(row["candidate_id"]) == expected_row[2]
        and int(row["repeat_id"]) == expected_row[3]
        for index, (row, expected_row) in enumerate(zip(execution_order, expected))
    )
    candidate_coordinates = {
        (row["parent_id"], int(row["candidate_id"])) for row in candidate_rows
    }
    expected_candidate_coordinates = {
        (parent_id, candidate_id)
        for parent_id in parent_ids
        for candidate_id in range(8)
    }
    restore_exact = True
    for parent_id in parent_ids:
        proof = load(
            P1
            / "p1_t4_d4_t4_final_validation_v1"
            / "parents"
            / parent_id
            / "probe_summary.json"
        )
        repeats = proof["repeat_summaries"]
        restore_exact &= len(repeats) == 3 and all(
            row["restore_exact"] is True for row in repeats
        )
        restore_exact &= len(
            {row["parent_state_closure_sha256"] for row in repeats}
        ) == 1 and len({row["parent_observation_sha256"] for row in repeats}) == 1

    config = load(ROOT / "configs/external_policy_identity.json")
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    health = dict(client.health())
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    checks = {
        "range_authority_exact": freeze["status"] == "P1_PERTURBATION_RANGE_FROZEN"
        and freeze["range_version"] == "P1_D4_V3"
        and freeze["inventory_sha256"] == sha256_file(inventory_path),
        "protocol_ready_exact": status["status"]
        == "P1_T5_V3_K8_PROTOCOL_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION"
        and status["source_sha256"]["formal_protocol"] == sha256_file(protocol_path),
        "authorization_exact": auth["status"]
        == "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZED_ONCE"
        and auth["authorization_sha256"]
        == sha256_json(
            {key: value for key, value in auth.items() if key != "authorization_sha256"}
        )
        and auth["protocol_status_sha256"] == sha256_file(status_path)
        and auth["protocol_sha256"] == sha256_file(protocol_path)
        and auth["guarded_runner_sha256"] == sha256_file(runner_path)
        and auth_validation["status"] == "PASS",
        "parent_identities_18_exact": len(parent_ids)
        == len(set(parent_ids))
        == 18
        and set(parent_ids) == {f"P1D4R-{index:02d}" for index in range(18)}
        and all(row["range_version"] == "P1_D4_V3" for row in inventory),
        "execution_order_432_exact": order_exact
        and sha256_file(order_path) == auth["execution_order_sha256"],
        "candidate_mapping_0_7_exact": candidate_coordinates
        == expected_candidate_coordinates
        and len(candidate_rows) == 144,
        "fraction_exact": all(row["formal_fraction"] == 0.5 for row in candidate_rows),
        "repeats_exact": protocol["formal_workload"]["repeats"] == 3
        and {int(row["repeat_id"]) for row in execution_order} == {0, 1, 2},
        "task_environment_restore_exact": restore_exact
        and (ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json").is_file()
        and (ROOT / "F2_R2_OBSERVABILITY_SCHEMA.json").is_file(),
        "service_health_pass": health.get("status") == "healthy"
        and health.get("policy_loaded") is True,
        "service_identity_exact": identity_sha == EXPECTED_SERVICE
        == config["identity_response_sha256"]
        == auth["expected_frozen_service_identity_sha256"],
        "cpu_guard_pass": os.environ.get("C3G_DEVICE") == "cpu"
        and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "fresh_paths": not FORMAL_OUTPUT.exists(),
        "historical_72_excluded": protocol["formal_workload"][
            "rejected_historical_branches"
        ]
        == 72
        and protocol["formal_workload"]["exact_reuse_branches"] == 0
        and all(row["parent_id"].startswith("P1D4R-") for row in execution_order),
        "temporary_p1p03_excluded": all(
            row["parent_id"] != "P1P-03" for row in execution_order
        ),
        "forbidden_operations_zero": all(
            status[key] == 0
            for key in [
                "selector_critic_opportunity_training",
                "generator_mutation",
                "calibration_locked",
            ]
        ),
    }
    payload = {
        "schema_version": "c3g_p1_t5_v3_execution_t0_v1",
        "status": "P1_T5_V3_K8_EXECUTION_READY"
        if all(checks.values())
        else "P1_T5_V3_K8_EXECUTION_PREFLIGHT_BLOCKED",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "live_service": {
            "health": health,
            "identity_sha256": identity_sha,
            "service_control_requests": 2,
            "provider_inference_requests": 0,
        },
        "formal_workload": {
            "parents": 18,
            "formal_k": 8,
            "repeats": 3,
            "branches": 432,
            "historical_reuse": 0,
            "new_branches": 432,
        },
        "automatic_retry": False,
        "counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_inference_requests": 0,
            "formal_k8_branches_executed": 0,
            "k8_outcomes_read": 0,
        },
        "source_sha256": {
            "freeze": sha256_file(freeze_path),
            "status": sha256_file(status_path),
            "protocol": sha256_file(protocol_path),
            "authorization": sha256_file(auth_path),
            "authorization_validation": sha256_file(auth_validation_path),
            "inventory": sha256_file(inventory_path),
            "order": sha256_file(order_path),
            "candidate_rows": sha256_file(candidates_path),
            "guarded_runner": sha256_file(runner_path),
            "task_protocol": sha256_file(
                ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
            ),
            "observation_schema": sha256_file(
                ROOT / "F2_R2_OBSERVABILITY_SCHEMA.json"
            ),
        },
    }
    payload["t0_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "P1_T5_V3_K8_EXECUTION_READY":
        raise SystemExit("P1_T5_V3_K8_EXECUTION_PREFLIGHT_BLOCKED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
