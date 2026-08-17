#!/usr/bin/env python3
"""R4 authorization-gated full-432 runner with a non-scientific protocol adapter."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PROTOCOL = P1 / "P1_T5_R3_FULL_432_RESTART_PROTOCOL.json"
STATUS = P1 / "P1_T5_R3_PROTOCOL_STATUS.json"
AUTHORIZATION = P1 / "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZATION.json"
ORDER = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
OUTPUT = P1 / "p1_t5_r3_full_432_restart_execution"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def authorization_guard() -> dict:
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get(
        "CUDA_VISIBLE_DEVICES"
    ) != "":
        raise SystemExit("P1_T5_R4_CPU_GUARD_FAIL")
    if not AUTHORIZATION.is_file():
        raise SystemExit("P1_T5_R4_FULL_432_EXECUTION_NOT_AUTHORIZED")
    protocol = load(PROTOCOL)
    status = load(STATUS)
    authorization = load(AUTHORIZATION)
    if (
        status.get("status")
        != "P1_T5_R3_BLIND_FIREWALL_PASS_FULL_432_RESTART_READY_AWAITING_EXPLICIT_AUTHORIZATION"
        or protocol.get("status")
        != "P1_T5_R3_FULL_432_RESTART_PROTOCOL_FROZEN_NOT_AUTHORIZED"
        or protocol.get("formal_workload", {}).get("branches") != 432
        or protocol.get("formal_workload", {}).get("historical_reuse") != 0
        or protocol.get("formal_workload", {}).get("r1_complete_prefix_reuse")
        != 0
        or protocol.get("formal_workload", {}).get("r1_incomplete_branch_reuse")
        != 0
        or protocol.get("automatic_retry") is not False
    ):
        raise SystemExit("P1_T5_R4_PROTOCOL_AUTHORITY_INVALID")
    if (
        authorization.get("status")
        != "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZED_ONCE"
        or authorization.get("protocol_sha256") != sha256_file(PROTOCOL)
        or authorization.get("status_sha256") != sha256_file(STATUS)
        or authorization.get("execution_order_sha256") != sha256_file(ORDER)
        or authorization.get("inventory_sha256") != sha256_file(INVENTORY)
        or authorization.get("guarded_runner_sha256")
        != sha256_file(Path(__file__))
        or authorization.get("formal_workload") != 432
        or authorization.get("historical_reuse") != 0
        or authorization.get("automatic_retry") is not False
    ):
        raise SystemExit("P1_T5_R4_EXPLICIT_AUTHORIZATION_INVALID")
    expected = sha256_json(
        {
            key: value
            for key, value in authorization.items()
            if key != "authorization_sha256"
        }
    )
    if authorization.get("authorization_sha256") != expected:
        raise SystemExit("P1_T5_R4_EXPLICIT_AUTHORIZATION_HASH_INVALID")
    if OUTPUT.exists():
        raise SystemExit("P1_T5_R4_RESTART_OUTPUT_NOT_FRESH")
    return protocol


def execute_authorized(protocol: dict) -> int:
    # The engine's legacy field name is supplied only in memory. The frozen
    # protocol file, order, vectors, candidates, metrics, and route remain intact.
    adapted = copy.deepcopy(protocol)
    workload = adapted["formal_workload"]
    if workload["new_branches"] != workload["branches"] or workload["branches"] != 432:
        raise SystemExit("P1_T5_R4_WORKLOAD_ALIAS_NOT_EXACT")
    workload["new_simulator_branches"] = workload["new_branches"]

    from scripts import run_c3g_p1_t5_v3_k8_guarded as engine

    engine.OUTPUT = OUTPUT
    engine.INVENTORY = INVENTORY
    engine.ORDER = ORDER
    return int(engine.execute_authorized(adapted))


def main() -> int:
    return execute_authorized(authorization_guard())


if __name__ == "__main__":
    raise SystemExit(main())
