#!/usr/bin/env python3
"""One-time B3 Recovery V2 gate-to-formal supervisor; never retries."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1"
PARENT_ROOT = CONTROL / "parent_gate_recovery_v2"
RUN_ROOT = CONTROL / "formal_recovery_v2"
AUTHORIZATION = CONTROL / "B3_PARENT_GATE_RECOVERY_V2_AUTHORIZATION.json"
ATTEMPT1_FAILURE = CONTROL / "B3_PARENT_GATE_INFRASTRUCTURE_FAILURE.json"
STATUS = CONTROL / "B3_RECOVERY_V2_SEQUENCE_STATUS.json"
MONITOR = CONTROL / "B3_RECOVERY_V2_SEQUENCE.monitor.jsonl"
EXPECTED_ATTEMPT1_SHA256 = "11d27ab891c118b8c5d37a7ef2e9862bdfb13369431d91e506e9de12399788b8"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def append_monitor(value: dict) -> None:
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


def run_step(name: str, command: list[str], environment: dict[str, str] | None = None) -> dict:
    completed = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
    row = {
        "name": name,
        "command": command,
        "exit_code": int(completed.returncode),
        "stdout_tail": completed.stdout[-4000:],
        "stderr_tail": completed.stderr[-4000:],
        "automatic_retry": False,
    }
    append_monitor({"observed_at_utc": datetime.now(timezone.utc).isoformat(), **row})
    return row


def stop(status: str, steps: list[dict], **extra: object) -> int:
    atomic_json(STATUS, {
        "schema_version": "c3g_post_d1_b3_recovery_v2_sequence_v1",
        "status": status,
        "steps": steps,
        "automatic_retry": False,
        **extra,
    })
    return 2


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--parent-runner-pid", type=int, required=True)
    args = parser.parse_args()
    if STATUS.exists() or MONITOR.exists() or RUN_ROOT.exists():
        raise SystemExit("B3_RECOVERY_V2_SEQUENCE_PATH_NOT_FRESH")
    authorization = json.loads(AUTHORIZATION.read_text())
    if authorization.get("status") != "B3_PARENT_GATE_RECOVERY_V2_EXPLICITLY_AUTHORIZED_ONCE":
        raise SystemExit("B3_RECOVERY_V2_EXPLICIT_AUTHORIZATION_MISSING")
    if sha256_file(ATTEMPT1_FAILURE) != EXPECTED_ATTEMPT1_SHA256:
        raise SystemExit("B3_ATTEMPT1_FAILURE_NOT_PRESERVED_EXACT")

    steps: list[dict] = []
    while not (PARENT_ROOT / "B3_PARENT_GATE_REPORT.json").is_file():
        if (PARENT_ROOT / "B3_PARENT_GATE_INFRASTRUCTURE_FAILURE.json").exists():
            return stop("B3_PARENT_GATE_INFRASTRUCTURE_HARD_STOP", steps)
        if not alive(args.parent_runner_pid):
            return stop("B3_PARENT_RUNNER_EXITED_WITHOUT_REPORT_HARD_STOP", steps)
        complete = len(list((PARENT_ROOT / "parents").glob("*.json"))) if (PARENT_ROOT / "parents").exists() else 0
        append_monitor({
            "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            "stage": "WAIT_PARENT_GATE",
            "complete_parents": complete,
            "total_parents": 54,
            "scientific_outcome_read": 0,
            "automatic_retry": False,
        })
        time.sleep(30)

    while alive(args.parent_runner_pid):
        time.sleep(2)

    validator = run_step(
        "parent_gate_independent_validation",
        [sys.executable, str(ROOT / "scripts/validate_c3g_post_d1_b3_parents.py"), "--parent-root", str(PARENT_ROOT)],
    )
    steps.append(validator)
    if validator["exit_code"] != 0:
        return stop("B3_PARENT_GATE_INDEPENDENT_VALIDATION_FAIL_FORMAL_BLOCKED", steps)
    validation = json.loads((PARENT_ROOT / "B3_PARENT_GATE_INDEPENDENT_VALIDATION.json").read_text())
    if validation.get("status") != "B3_PARENT_GATE_INDEPENDENT_VALIDATION_PASS_FORMAL_1296_AUTHORIZED":
        return stop("B3_PARENT_GATE_NOT_54_OF_54_FORMAL_BLOCKED", steps)

    environment = dict(os.environ)
    environment.update({
        "PYTHONPATH": str(ROOT),
        "C3G_POST_D1_B3_PARENT_ROOT": str(PARENT_ROOT),
        "C3G_POST_D1_B3_RUN_ROOT": str(RUN_ROOT),
        "C3G_DEVICE": "cpu",
        "CUDA_VISIBLE_DEVICES": "",
        "LIBGL_ALWAYS_SOFTWARE": "1",
        "MUJOCO_GL": "glx",
        "PYOPENGL_PLATFORM": "glx",
    })
    formal = run_step(
        "formal_1296_single_execution",
        ["xvfb-run", "-a", sys.executable, str(ROOT / "scripts/run_c3g_post_d1_b3_formal_1296.py")],
        environment,
    )
    steps.append(formal)
    if formal["exit_code"] != 0 or (RUN_ROOT / "B3_FORMAL_INFRASTRUCTURE_FAILURE.json").exists():
        return stop("B3_FORMAL_INFRASTRUCTURE_HARD_STOP", steps)

    pipeline = [
        ("formal_completion_independent_validation", "validate_c3g_post_d1_b3_formal_completion.py"),
        ("frozen_metrics_aggregation", "aggregate_c3g_post_d1_b3_narrowed_metrics.py"),
        ("metrics_route_independent_validation", "validate_c3g_post_d1_b3_narrowed_metrics.py"),
    ]
    for name, script in pipeline:
        row = run_step(name, [sys.executable, str(ROOT / "scripts" / script), "--run-root", str(RUN_ROOT), "--parent-root", str(PARENT_ROOT)])
        steps.append(row)
        if row["exit_code"] != 0:
            return stop(f"{name.upper()}_HARD_STOP", steps)

    route = json.loads((RUN_ROOT / "B3_SCIENTIFIC_ROUTE.json").read_text())
    atomic_json(STATUS, {
        "schema_version": "c3g_post_d1_b3_recovery_v2_sequence_v1",
        "status": "B3_RECOVERY_V2_AND_FORMAL_PIPELINE_COMPLETE",
        "parent_gate": "54/54",
        "formal_branches": "1296/1296",
        "scientific_route": route["status"],
        "steps": steps,
        "automatic_retry": False,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
