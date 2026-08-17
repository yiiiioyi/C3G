#!/usr/bin/env python3
"""R4 formal T0: independently gate the authorized full-432 launch."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.utils.hashing import sha256_json


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTH = P1 / "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZATION.json"
OUTPUT = P1 / "P1_T5_R4_FULL_432_EXECUTION_T0.json"
FORMAL_OUTPUT = P1 / "p1_t5_r3_full_432_restart_execution"
WORK = P1 / "p1_t5_r4_full_432_work"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()


def rows(path: Path) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text().splitlines() if line.strip()
    ]


def main() -> None:
    if OUTPUT.exists() or FORMAL_OUTPUT.exists() or WORK.exists():
        raise SystemExit("R4_T0_OR_FORMAL_PATH_NOT_FRESH")
    status_path = P1 / "P1_T5_R3_PROTOCOL_STATUS.json"
    access_path = P1 / "p1_t5_r3_blind_view_v1/access_log.json"
    protocol_path = P1 / "P1_T5_R3_FULL_432_RESTART_PROTOCOL.json"
    order_path = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
    contract_path = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
    reconstruction_path = P1 / "P1_T5_R0_FINAL_INDEPENDENT_VALIDATION.json"
    candidates_path = P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
    metrics_path = P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json"
    config_path = REPO / "configs/external_policy_identity.json"
    runner_path = REPO / "scripts/run_c3g_p1_t5_r4_full_432_guarded.py"
    status = json.loads(status_path.read_text())
    access = json.loads(access_path.read_text())
    protocol = json.loads(protocol_path.read_text())
    authorization = json.loads(AUTH.read_text())
    order = rows(order_path)
    contract = json.loads(contract_path.read_text())
    reconstruction = json.loads(reconstruction_path.read_text())
    candidates = rows(candidates_path)
    metrics = json.loads(metrics_path.read_text())
    config_raw = json.loads(config_path.read_text())
    client = ExternalPolicyServiceClient(
        ExternalPolicyServiceConfig.from_mapping(config_raw)
    )
    health = dict(client.health())
    identity = client.identity().to_dict()
    identity_sha = sha256_json(identity)

    auth_hash = canonical(
        {key: value for key, value in authorization.items() if key != "authorization_sha256"}
    )
    sidecars = authorization["exact_vector_sidecars"]
    candidate_coords = {
        (row["parent_id"], int(row["candidate_id"])) for row in candidates
    }
    checks = {
        "r3_authoritative_status_exact": status["status"]
        == "P1_T5_R3_BLIND_FIREWALL_PASS_FULL_432_RESTART_READY_AWAITING_EXPLICIT_AUTHORIZATION",
        "blind_forbidden_access_zero": access["forbidden_access_count"] == 0,
        "old_branch_directory_access_zero": access[
            "r1_branch_result_directory_access_count"
        ]
        == 0,
        "execution_order_exact": len(order) == 432
        and sha(order_path)
        == "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96"
        and all(row["execution_index"] == index for index, row in enumerate(order)),
        "formal_workload_432": protocol["formal_workload"]["branches"] == 432,
        "historical_reuse_zero": protocol["formal_workload"]["historical_reuse"]
        == 0,
        "r1_prefix_reuse_zero": protocol["formal_workload"][
            "r1_complete_prefix_reuse"
        ]
        == 0,
        "incomplete_reuse_zero": protocol["formal_workload"][
            "r1_incomplete_branch_reuse"
        ]
        == 0,
        "exact_vectors_18": len(contract["parents"]) == 18
        and len(sidecars) == 18
        and all(
            (REPO / row["path"]).is_file()
            and sha(REPO / row["path"]) == row["sha256"]
            for row in sidecars
        ),
        "parent_reconstruction_authority_exact": reconstruction["status"]
        == "PASS"
        and reconstruction["checks"]["reconstruction_validation_pass"],
        "candidate_mapping_exact": len(candidates) == 144
        and len(candidate_coords) == 144
        and candidate_coords
        == {
            (f"P1D4R-{parent:02d}", candidate)
            for parent in range(18)
            for candidate in range(8)
        },
        "fraction_exact": all(row["formal_fraction"] == 0.5 for row in candidates),
        "repeats_exact": {int(row["repeat_id"]) for row in order} == {0, 1, 2},
        "k2_exact": metrics["simple_baselines"]["preregistered_k2_portfolio"]
        == [1, 5],
        "service_health_pass": health.get("status") == "healthy"
        and health.get("policy_loaded") is True,
        "service_identity_exact": identity_sha
        == config_raw["identity_response_sha256"]
        == authorization["frozen_service_identity_sha256"],
        "timeout_120": config_raw["timeout_seconds"] == 120.0,
        "fresh_output_and_work": not FORMAL_OUTPUT.exists() and not WORK.exists(),
        "cpu_guard_pass": os.environ.get("C3G_DEVICE") == "cpu"
        and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "forbidden_operations_zero": all(
            value == 0 for value in protocol["formal_counters"].values()
        ),
        "authorization_self_hash_exact": authorization["authorization_sha256"]
        == auth_hash
        and authorization["guarded_runner_sha256"] == sha(runner_path)
        and authorization["protocol_sha256"] == sha(protocol_path)
        and authorization["status_sha256"] == sha(status_path),
    }
    report = {
        "schema_version": "c3g_p1_t5_r4_execution_t0_v1",
        "status": "P1_T5_R4_FULL_432_EXECUTION_READY"
        if all(checks.values())
        else "P1_T5_R4_FULL_432_EXECUTION_PREFLIGHT_BLOCKED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "formal_workload": 432,
        "starting_coordinate": order[0],
        "live_service": {
            "health": health,
            "identity_sha256": identity_sha,
            "control_requests": 2,
            "formal_provider_inferences": 0,
        },
        "counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "formal_provider_inferences": 0,
            "formal_candidate_executions": 0,
            "old_result_reads": 0,
        },
        "automatic_retry": False,
        "source_sha256": {
            "authorization": sha(AUTH),
            "status": sha(status_path),
            "access_log": sha(access_path),
            "protocol": sha(protocol_path),
            "order": sha(order_path),
            "contract": sha(contract_path),
            "reconstruction": sha(reconstruction_path),
            "candidates": sha(candidates_path),
            "metrics_routes": sha(metrics_path),
            "config": sha(config_path),
            "runner": sha(runner_path),
        },
    }
    report["t0_sha256"] = canonical(report)
    OUTPUT.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if not all(checks.values()):
        raise SystemExit("P1_T5_R4_FULL_432_EXECUTION_PREFLIGHT_BLOCKED")


if __name__ == "__main__":
    main()
