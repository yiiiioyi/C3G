#!/usr/bin/env python3
"""Independent E1-T0 validator; imports no runner or T0 implementation."""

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
T0 = P1 / "P1_T5_V3_K8_EXECUTION_T0.json"
OUTPUT = P1 / "P1_T5_V3_K8_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
EXPECTED_SERVICE = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)
SEED = "C3G-P1-T5-V3-K8-ORDER-20260724"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def order_key(parent_id: str, candidate_id: int, repeat_id: int) -> str:
    return hashlib.sha256(
        f"{SEED}|{parent_id}|{candidate_id}|{repeat_id}".encode()
    ).hexdigest()


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_V3_EXECUTION_T0_VALIDATION_NOT_FRESH")
    t0 = json.loads(T0.read_text())
    inventory_path = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
    order_path = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
    candidates_path = P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
    auth_path = P1 / "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION.json"
    protocol_path = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
    status_path = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"
    runner_path = ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"
    inventory = rows(inventory_path)
    order = rows(order_path)
    candidates = rows(candidates_path)
    auth = json.loads(auth_path.read_text())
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
    order_exact = len(order) == 432 and all(
        row["execution_index"] == index
        and (
            row["order_key_sha256"],
            row["parent_id"],
            int(row["candidate_id"]),
            int(row["repeat_id"]),
        )
        == expected_row
        for index, (row, expected_row) in enumerate(zip(order, expected))
    )
    config = json.loads((ROOT / "configs/external_policy_identity.json").read_text())
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    health = dict(client.health())
    identity_sha = sha256_json(client.identity().to_dict())
    checks = {
        "t0_self_hash": t0["t0_sha256"]
        == sha256_json({key: value for key, value in t0.items() if key != "t0_sha256"}),
        "t0_all_checks_pass": t0["status"] == "P1_T5_V3_K8_EXECUTION_READY"
        and t0["checks_passed"] == t0["checks_total"] == 16
        and all(t0["checks"].values()),
        "authority_files_unchanged": t0["source_sha256"]["protocol"]
        == sha256_file(protocol_path)
        == auth["protocol_sha256"]
        and t0["source_sha256"]["status"] == sha256_file(status_path)
        == auth["protocol_status_sha256"]
        and t0["source_sha256"]["authorization"] == sha256_file(auth_path)
        and t0["source_sha256"]["guarded_runner"] == sha256_file(runner_path)
        == auth["guarded_runner_sha256"],
        "inventory_18_exact": len(parent_ids) == len(set(parent_ids)) == 18
        and set(parent_ids) == {f"P1D4R-{index:02d}" for index in range(18)}
        and sha256_file(inventory_path) == auth["inventory_sha256"],
        "order_432_recomputed_exact": order_exact
        and sha256_file(order_path) == auth["execution_order_sha256"],
        "candidate_grid_exact": len(candidates) == 144
        and {
            (row["parent_id"], int(row["candidate_id"])) for row in candidates
        }
        == {
            (parent_id, candidate_id)
            for parent_id in parent_ids
            for candidate_id in range(8)
        }
        and all(row["formal_fraction"] == 0.5 for row in candidates),
        "live_service_exact": health.get("status") == "healthy"
        and health.get("policy_loaded") is True
        and identity_sha == EXPECTED_SERVICE
        == auth["expected_frozen_service_identity_sha256"],
        "cpu_guard_exact": os.environ.get("C3G_DEVICE") == "cpu"
        and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "fresh_formal_output": not (P1 / "p1_t5_v3_k8_execution").exists(),
        "zero_execution_and_forbidden_ops": all(
            value == 0 for value in t0["counters"].values()
        )
        and t0["automatic_retry"] is False,
        "no_historical_or_temporary_input": all(
            row["parent_id"].startswith("P1D4R-") and row["parent_id"] != "P1P-03"
            for row in order
        )
        and t0["formal_workload"]["historical_reuse"] == 0,
    }
    payload = {
        "schema_version": "c3g_p1_t5_v3_execution_t0_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "live_service_identity_sha256": identity_sha,
        "service_control_requests": 2,
        "provider_inference_requests": 0,
        "simulator_resets": 0,
        "env_steps": 0,
        "formal_k8_branches_executed": 0,
        "k8_outcomes_read": 0,
        "source_sha256": {
            "t0": sha256_file(T0),
            "authorization": sha256_file(auth_path),
            "protocol": sha256_file(protocol_path),
            "status": sha256_file(status_path),
            "inventory": sha256_file(inventory_path),
            "order": sha256_file(order_path),
            "candidate_rows": sha256_file(candidates_path),
            "guarded_runner": sha256_file(runner_path),
        },
    }
    payload["validation_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "PASS":
        raise SystemExit("P1_T5_V3_EXECUTION_T0_INDEPENDENT_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
