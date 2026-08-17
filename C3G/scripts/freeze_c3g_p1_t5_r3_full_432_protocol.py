#!/usr/bin/env python3
"""Freeze the R3 full-432 restart protocol without authorization."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PROTOCOL = P1 / "P1_T5_R3_FULL_432_RESTART_PROTOCOL.json"
AUTH = P1 / "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZATION.json"
OUTPUT = P1 / "p1_t5_r3_full_432_restart_execution"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def main() -> None:
    if PROTOCOL.exists() or AUTH.exists() or OUTPUT.exists():
        raise SystemExit("R3_RESTART_PROTOCOL_OR_AUTH_OR_OUTPUT_NOT_FRESH")
    blind = P1 / "p1_t5_r3_blind_view_v1/blind_view.json"
    access = P1 / "p1_t5_r3_blind_view_v1/access_log.json"
    tests = P1 / "P1_T5_R3_BLINDNESS_TEST_REPORT.json"
    service = P1 / "P1_T5_R3_SERVICE_STABILITY_AND_EQUIVALENCE.json"
    order = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
    inventory = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
    candidate = P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
    runner = REPO / "scripts/run_c3g_p1_t5_r3_full_432_guarded.py"
    if json.loads(tests.read_text())["status"] != "PASS":
        raise SystemExit("R3_BLIND_FIREWALL_NOT_READY")
    if (
        json.loads(service.read_text())["status"]
        != "P1_T5_R3_SERVICE_STABILITY_PASS"
    ):
        raise SystemExit("R3_SERVICE_STABILITY_NOT_READY")
    order_rows = [
        json.loads(line) for line in order.read_text().splitlines() if line.strip()
    ]
    if (
        len(order_rows) != 432
        or order_rows[0]["execution_index"] != 0
        or sha(order)
        != "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96"
    ):
        raise SystemExit("R3_EXECUTION_ORDER_DRIFT")
    protocol = {
        "schema_version": "c3g_p1_t5_r3_full_432_restart_protocol_v1",
        "status": "P1_T5_R3_FULL_432_RESTART_PROTOCOL_FROZEN_NOT_AUTHORIZED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "formal_workload": {
            "parents": 18,
            "formal_k": 8,
            "repeats": 3,
            "branches": 432,
            "historical_reuse": 0,
            "r1_complete_prefix_reuse": 0,
            "r1_incomplete_branch_reuse": 0,
            "new_branches": 432,
        },
        "starting_coordinate": order_rows[0],
        "final_coordinate": order_rows[-1],
        "execution_order_sha256": sha(order),
        "automatic_retry": False,
        "fresh_restart_output_required": True,
        "fresh_restart_output": str(OUTPUT.relative_to(REPO)),
        "frozen_contract": {
            "range_version": "P1_D4_V3",
            "candidate_ids": list(range(8)),
            "fraction": 0.5,
            "repeats": 3,
            "portfolio": [1, 5],
            "metric_route_contract_sha256": sha(
                P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json"
            ),
            "task_identity_sha256": sha(
                REPO / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
            ),
            "environment_identity_sha256": sha(
                REPO / "F2_R2_OBSERVABILITY_SCHEMA.json"
            ),
            "service_identity_sha256": json.loads(blind.read_text())[
                "service_contract"
            ]["identity_sha256"],
        },
        "authorization_gate": {
            "artifact_present": False,
            "required_path": str(AUTH.relative_to(REPO)),
            "reject_before_simulator_provider_output_creation": True,
        },
        "old_result_directory_read_path_present": False,
        "formal_counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "candidate_executions": 0,
            "provider_inferences": 0,
            "metrics_publications": 0,
            "route_publications": 0,
        },
        "source_sha256": {
            "blind_view": sha(blind),
            "blind_access_log": sha(access),
            "blind_tests": sha(tests),
            "service_preflight": sha(service),
            "execution_order": sha(order),
            "inventory": sha(inventory),
            "candidate_contract": sha(candidate),
            "guarded_runner": sha(runner),
        },
    }
    protocol["protocol_sha256"] = canonical(protocol)
    PROTOCOL.write_text(
        json.dumps(protocol, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
