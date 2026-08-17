#!/usr/bin/env python3
"""Wait for the one-shot suffix runner, then close M4 exactly once."""
from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
ATTEMPT = M4 / "suffix_execution_after_service_recovery_v1"
RUNNER_PID = 3488482
STATE = ATTEMPT / "M4_SUFFIX_EXECUTION_SUPERVISOR.json"
COMMANDS = [
    [
        "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python",
        "scripts/aggregate_c3g_q2_r1_m4_suffix_discovery.py",
    ],
    [
        "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python",
        "scripts/validate_c3g_q2_r1_m4_formal_discovery_independent.py",
    ],
    [
        "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python",
        "scripts/publish_c3g_q2_r1_m4_formal_route.py",
    ],
]


def atomic(value):
    temporary = STATE.with_name("." + STATE.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, STATE)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def main():
    if STATE.exists():
        raise RuntimeError("M4 suffix supervisor state is not fresh")
    state = {
        "schema_version": "c3g_q2_r1_m4_suffix_supervisor_v1",
        "status": "WAITING_FOR_SUFFIX_275",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "runner_pid": RUNNER_PID,
        "runner_restarts": 0,
        "automatic_retry": 0,
        "stages": [],
        "m5": 0,
        "critic": 0,
        "selector": 0,
        "carq_training": 0,
        "calibration": 0,
        "locked": 0,
    }
    atomic(state)
    completion_path = ATTEMPT / "M4_SUFFIX_EXECUTION_COMPLETION.json"
    failure_path = ATTEMPT / "M4_SUFFIX_EXECUTION_FAILURE_SCENE.json"
    while alive(RUNNER_PID):
        if failure_path.exists():
            state["status"] = "STOPPED_SUFFIX_FAILURE"
            state["failure_scene"] = str(failure_path)
            state["stopped_at_utc"] = datetime.now(timezone.utc).isoformat()
            atomic(state)
            return 2
        time.sleep(30)
    if failure_path.exists() or not completion_path.exists():
        state["status"] = "STOPPED_SUFFIX_INCOMPLETE"
        state["failure_scene_present"] = failure_path.exists()
        state["completion_present"] = completion_path.exists()
        state["stopped_at_utc"] = datetime.now(timezone.utc).isoformat()
        atomic(state)
        return 2
    completion = json.loads(completion_path.read_text())
    if (
        completion["status"]
        != "M4_SUFFIX_EXECUTION_275_COMPLETE_PENDING_AGGREGATION"
        or completion["completed_suffix"] != 275
        or completion["infrastructure_failures"] != 0
        or completion["action_rejections"] != 0
        or completion["post_terminal_env_steps"] != 0
        or completion["post_terminal_provider_requests"] != 0
        or completion["automatic_retry"] is not False
    ):
        state["status"] = "STOPPED_SUFFIX_COMPLETION_GATE_FAIL"
        state["stopped_at_utc"] = datetime.now(timezone.utc).isoformat()
        atomic(state)
        return 2

    for index, command in enumerate(COMMANDS):
        stage = {
            "index": index,
            "command": command,
            "started_at_utc": datetime.now(timezone.utc).isoformat(),
            "attempt": 1,
        }
        state["status"] = [
            "AGGREGATING_624",
            "INDEPENDENT_VALIDATION",
            "ROUTE_PUBLICATION",
        ][index]
        state["stages"].append(stage)
        atomic(state)
        result = subprocess.run(
            command,
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        stage.update(
            {
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        )
        atomic(state)
        if result.returncode != 0:
            state["status"] = "STOPPED_STAGE_FAILURE"
            state["failed_stage_index"] = index
            state["automatic_retry"] = 0
            state["stopped_at_utc"] = datetime.now(timezone.utc).isoformat()
            atomic(state)
            return result.returncode or 2

    route = json.loads((M4 / "C3G_Q2_R1_M4_ROUTE.json").read_text())
    audit = json.loads(
        (M4 / "C3G_Q2_R1_M4_POST_PUBLICATION_AUDIT.json").read_text()
    )
    state["status"] = "M4_FORMAL_ROUTE_PUBLISHED_HARD_STOP"
    state["unique_route"] = route["unique_route"]
    state["post_publication_audit"] = audit["status"]
    state["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    state["automatic_retry"] = 0
    atomic(state)
    print(
        json.dumps(
            {
                "status": state["status"],
                "route": state["unique_route"],
                "audit": state["post_publication_audit"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
