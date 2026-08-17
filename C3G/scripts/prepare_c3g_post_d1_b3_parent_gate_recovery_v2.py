#!/usr/bin/env python3
"""Prepare, but never launch, the B3 parent-gate display recovery."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1"
RECOVERY = CONTROL / "parent_gate_recovery_v2"
PREPARATION = CONTROL / "B3_PARENT_GATE_RECOVERY_V2_PREPARATION.json"
RUNNER = ROOT / "scripts/materialize_c3g_post_d1_b3_parents.py"
FAILURE = CONTROL / "B3_PARENT_GATE_INFRASTRUCTURE_FAILURE.json"
PROTOCOL = CONTROL / "B3_PROTOCOL.json"
PARENTS = CONTROL / "B3_PLANNED_PARENT_INVENTORY.jsonl"
ORDER = CONTROL / "B3_EXECUTION_ORDER.jsonl"
PREREG_VALIDATION = CONTROL / "B3_PREREGISTRATION_INDEPENDENT_VALIDATION.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if PREPARATION.exists() or RECOVERY.exists():
        raise SystemExit("B3_PARENT_RECOVERY_PREPARATION_NOT_FRESH")
    failure = json.loads(FAILURE.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    validation = json.loads(PREREG_VALIDATION.read_text())
    planned = [json.loads(line) for line in PARENTS.read_text().splitlines() if line]
    order = [json.loads(line) for line in ORDER.read_text().splitlines() if line]
    display = 100
    socket_path = Path(f"/tmp/.X11-unix/X{display}")
    lock_path = Path(f"/tmp/.X{display}-lock")
    runner_text = RUNNER.read_text()
    checks = {
        "attempt1_failure_exact": (
            failure.get("status") == "B3_PARENT_GATE_INFRASTRUCTURE_FAILURE_HARD_STOP"
            and failure.get("completed_parents") == 0
            and failure.get("candidate_execution") == 0
            and failure.get("provider_request") == 0
            and failure.get("outcome_read") == 0
            and failure.get("automatic_retry") is False
        ),
        "protocol_exact": protocol.get("status") == "B3_NARROWED_PRIMARY_PROTOCOL_FROZEN_PARENT_GATE_AUTHORIZED",
        "preregistration_validation_pass": validation.get("status") == "B3_PREREGISTRATION_INDEPENDENT_VALIDATION_PASS",
        "inventory_54_order_1296": len(planned) == 54 and len(order) == 1296,
        "runner_versioned_output_only": 'C3G_POST_D1_B3_PARENT_ROOT' in runner_text and "PROTOCOL = CONTROL" in runner_text and "PLANNED = CONTROL" in runner_text,
        "display_100_socket_absent": not socket_path.exists(),
        "display_100_lock_absent": not lock_path.exists(),
        "recovery_output_fresh": not RECOVERY.exists(),
    }
    value = {
        "schema_version": "c3g_post_d1_b3_parent_gate_recovery_v2_preparation_v1",
        "status": "B3_PARENT_GATE_RECOVERY_V2_READY_AWAITING_EXPLICIT_AUTHORIZATION" if all(checks.values()) else "B3_PARENT_GATE_RECOVERY_V2_PREPARATION_BLOCKED",
        "checks": checks,
        "attempt1_failure_sha256": sha256(FAILURE),
        "frozen_protocol_sha256": sha256(PROTOCOL),
        "planned_parent_inventory_sha256": sha256(PARENTS),
        "execution_order_sha256": sha256(ORDER),
        "preregistration_validation_sha256": sha256(PREREG_VALIDATION),
        "recovery_runner_sha256": sha256(RUNNER),
        "recovery_output": str(RECOVERY.relative_to(ROOT)),
        "launcher_only_delta": {
            "xvfb_server_number": display,
            "MUJOCO_GL": "glx",
            "PYOPENGL_PLATFORM": "glx",
            "LIBGL_ALWAYS_SOFTWARE": "1",
            "C3G_POST_D1_B3_PARENT_ROOT": str(RECOVERY),
        },
        "scientific_protocol_modified": False,
        "parent_inventory_modified": False,
        "execution_order_modified": False,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "execution_authorized": False,
    }
    atomic(PREPARATION, value)
    print(json.dumps({"status": value["status"], "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
