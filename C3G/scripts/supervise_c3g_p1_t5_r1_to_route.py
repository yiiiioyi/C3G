#!/usr/bin/env python3
"""Monitor the one-time R1 runner, then execute authorized post-processing once."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_v3_k8_recovery_execution"
LOG = P1 / "P1_T5_R1_SUPERVISOR.log"
SCRIPTS = [
    "scripts/validate_c3g_p1_t5_r1_completion_independent.py",
    "scripts/audit_c3g_p1_t5_r1_realized_equivalence.py",
    "scripts/aggregate_c3g_p1_t5_r1_frozen_metrics.py",
    "scripts/publish_c3g_p1_t5_r1_frozen_route.py",
    "scripts/validate_c3g_p1_t5_r1_route_independent.py",
    "scripts/audit_c3g_p1_t5_r1_post_publication.py",
]


def append(event: dict) -> None:
    event = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), **event}
    with LOG.open("a") as handle:
        handle.write(json.dumps(event, sort_keys=True) + "\n")
        handle.flush()


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runner-pid", type=int, required=True)
    args = parser.parse_args()
    if LOG.exists():
        raise SystemExit("P1_T5_R1_SUPERVISOR_LOG_NOT_FRESH")
    append(
        {
            "event": "supervisor_started",
            "runner_pid": args.runner_pid,
            "automatic_retry": False,
        }
    )
    while True:
        completion = (EXEC / "P1_T5_V3_COMPLETION.json").is_file()
        failure = (EXEC / "P1_T5_V3_FAILURE_LOCK.json").is_file()
        count = len(list((EXEC / "branches").rglob("branch_manifest.json")))
        append(
            {
                "event": "progress",
                "complete_branches": count,
                "runner_alive": alive(args.runner_pid),
                "completion_present": completion,
                "failure_present": failure,
            }
        )
        if failure:
            append(
                {
                    "event": "hard_stop",
                    "status": "P1_T5_V3_K8_INFRASTRUCTURE_BLOCKED",
                    "automatic_retry": False,
                    "post_processing_started": False,
                }
            )
            return 2
        if completion:
            break
        if not alive(args.runner_pid):
            append(
                {
                    "event": "hard_stop",
                    "status": "P1_T5_R1_RUNNER_EXITED_WITHOUT_TERMINAL_ARTIFACT",
                    "automatic_retry": False,
                    "post_processing_started": False,
                }
            )
            return 3
        time.sleep(60)
    for script in SCRIPTS:
        append({"event": "post_step_started", "script": script})
        result = subprocess.run(
            ["/home/yixiuhong/.conda/envs/pi0lerobot/bin/python", script],
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": "."},
            text=True,
            capture_output=True,
            check=False,
        )
        append(
            {
                "event": "post_step_finished",
                "script": script,
                "exit_code": result.returncode,
                "stdout_tail": result.stdout[-2000:],
                "stderr_tail": result.stderr[-2000:],
            }
        )
        if result.returncode != 0:
            return result.returncode
    append(
        {
            "event": "supervisor_complete",
            "status": "P1_T5_R1_POST_PUBLICATION_AUDIT_PASS",
            "automatic_retry": False,
            "next_stage_started": False,
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
