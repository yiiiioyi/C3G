#!/usr/bin/env python3
"""One-time sequencing guard for the explicitly authorized B2 then C0 recoveries."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs" / "c3g_post_d1_staged_research_v1"
B2 = POST / "b2_eqcrg_pilot_v1" / "recovery_v2"
C0_CONTROL = POST / "c0_recovery_v2_control"
C0_OUTPUT = POST / "c0_signal_access_recovery_v2"
STATUS = POST / "POST_D1_DUAL_RECOVERY_V2_SEQUENCE_STATUS.json"
MONITOR = POST / "POST_D1_DUAL_RECOVERY_V2_SEQUENCE.monitor.jsonl"


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def append(value: dict) -> None:
    with MONITOR.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def run_step(name: str, script: str, *args: str) -> dict:
    command = [sys.executable, str(ROOT / "scripts" / script), *args]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT)
    completed = subprocess.run(command, cwd=ROOT, env=environment, text=True, capture_output=True, check=False)
    row = {
        "name": name,
        "command": command,
        "exit_code": int(completed.returncode),
        "stdout": completed.stdout[-4000:],
        "stderr": completed.stderr[-4000:],
    }
    append({"observed_at_utc": datetime.now(timezone.utc).isoformat(), **row, "automatic_retry": False})
    return row


def stop(status: str, steps: list[dict], **extra: object) -> int:
    atomic_json(STATUS, {
        "schema_version": "c3g_post_d1_dual_recovery_v2_sequence_v1",
        "status": status,
        "steps": steps,
        "automatic_retry": False,
        **extra,
    })
    return 2


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--b2-supervisor-pid", type=int, required=True)
    args = parser.parse_args()
    if STATUS.exists() or MONITOR.exists():
        raise SystemExit("DUAL_RECOVERY_SEQUENCE_PATH_NOT_FRESH")
    if not (B2 / "B2_RECOVERY_V2_AUTHORIZATION.json").is_file() or not (C0_CONTROL / "C0_RECOVERY_V2_AUTHORIZATION.json").is_file():
        raise SystemExit("DUAL_RECOVERY_AUTHORIZATION_MISSING")

    steps: list[dict] = []
    started = time.monotonic()
    while not (B2 / "B2_FORMAL_COMPLETION.json").is_file():
        if (B2 / "B2_FORMAL_INFRASTRUCTURE_FAILURE.json").exists() or (B2 / "B2_RECOVERY_V2_SUPERVISOR_FAILURE.json").exists():
            return stop("B2_INFRASTRUCTURE_HARD_STOP_C0_NOT_STARTED", steps)
        if not alive(args.b2_supervisor_pid):
            return stop("B2_SUPERVISOR_EXITED_WITHOUT_COMPLETION_C0_NOT_STARTED", steps)
        complete = len(list((B2 / "formal_144" / "branches").rglob("branch_manifest.json"))) if (B2 / "formal_144").exists() else 0
        append({
            "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            "stage": "WAIT_B2",
            "complete_manifests": complete,
            "b2_supervisor_pid": args.b2_supervisor_pid,
            "scientific_outcome_read": 0,
            "automatic_retry": False,
        })
        if time.monotonic() - started > 12 * 60 * 60:
            return stop("DUAL_SEQUENCE_WAIT_TIMEOUT_C0_NOT_STARTED", steps)
        time.sleep(30)

    while alive(args.b2_supervisor_pid) and time.monotonic() - started <= 12 * 60 * 60:
        time.sleep(2)

    pipeline = [
        ("b2_completion_validation", "validate_c3g_post_d1_b2_formal_completion.py", "--run-root", str(B2)),
        ("b2_frozen_aggregation", "aggregate_c3g_post_d1_b2_metrics.py", "--run-root", str(B2)),
        ("b2_metrics_route_validation", "validate_c3g_post_d1_b2_metrics.py", "--run-root", str(B2)),
        ("c0_recovery", "supervise_c3g_post_d1_c0_recovery_v2.py"),
        ("c0_independent_validation", "validate_c3g_post_d1_c0_signal_access.py", "--input", str(C0_OUTPUT)),
    ]
    for entry in pipeline:
        row = run_step(entry[0], entry[1], *entry[2:])
        steps.append(row)
        if row["exit_code"] != 0:
            return stop(f"{entry[0].upper()}_HARD_STOP", steps)

    atomic_json(STATUS, {
        "schema_version": "c3g_post_d1_dual_recovery_v2_sequence_v1",
        "status": "POST_D1_B2_AND_C0_RECOVERY_V2_SEQUENCE_COMPLETE",
        "steps": steps,
        "b2_completed": 144,
        "c0_output": str(C0_OUTPUT),
        "automatic_retry": False,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
