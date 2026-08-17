#!/usr/bin/env python3
"""Outcome-blind, non-retrying supervisor for the one-time R6 execution."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.c3g_p1_t5_r5_runtime import (
    CANONICAL_PYTHON,
    inherited_runtime_environment,
    reject_naked_python,
)


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "p1_t5_r6_full_432_execution_v1"
RUNNER = ROOT / "scripts/run_c3g_p1_t5_r6_full_432_activated.py"
MONITOR = P1 / "P1_T5_R6_SUPERVISOR_MONITOR.jsonl"
STDOUT = P1 / "P1_T5_R6_SUPERVISOR.stdout.log"
STDERR = P1 / "P1_T5_R6_SUPERVISOR.stderr.log"
MAX_SECONDS = 12 * 60 * 60


def manifest_metadata() -> tuple[int, str | None]:
    paths = list((OUTPUT / "branches").rglob("branch_manifest.json")) if OUTPUT.exists() else []
    latest = max((path.stat().st_mtime for path in paths), default=None)
    return len(paths), (
        datetime.fromtimestamp(latest, timezone.utc).isoformat()
        if latest is not None
        else None
    )


def rss_bytes(pid: int) -> int | None:
    try:
        fields = Path(f"/proc/{pid}/status").read_text().splitlines()
        value = next(line for line in fields if line.startswith("VmRSS:"))
        return int(value.split()[1]) * 1024
    except (FileNotFoundError, StopIteration, ValueError):
        return None


def append_monitor(value: dict) -> None:
    with MONITOR.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True) + "\n")


def main() -> int:
    if MONITOR.exists() or STDOUT.exists() or STDERR.exists() or OUTPUT.exists():
        raise SystemExit("P1_T5_R6_SUPERVISOR_OR_OUTPUT_NOT_FRESH")
    child = [str(CANONICAL_PYTHON), str(RUNNER)]
    reject_naked_python(child)
    command = ["xvfb-run", "-a", *child]
    started = time.monotonic()
    with STDOUT.open("w", encoding="utf-8") as stdout, STDERR.open(
        "w", encoding="utf-8"
    ) as stderr:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=inherited_runtime_environment(),
            stdout=stdout,
            stderr=stderr,
            text=True,
        )
        while process.poll() is None:
            manifests, latest = manifest_metadata()
            disk = shutil.disk_usage(ROOT)
            append_monitor(
                {
                    "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                    "pid": process.pid,
                    "liveness": True,
                    "rss_bytes": rss_bytes(process.pid),
                    "disk_free_bytes": disk.free,
                    "complete_manifest_count": manifests,
                    "latest_manifest_mtime_utc": latest,
                    "forbidden_outcome_fields_read": 0,
                    "automatic_retry": False,
                }
            )
            if time.monotonic() - started > MAX_SECONDS:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                append_monitor(
                    {
                        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                        "pid": process.pid,
                        "liveness": False,
                        "hard_timeout": True,
                        "automatic_retry": False,
                    }
                )
                return 124
            time.sleep(30)
        return_code = int(process.returncode)
    manifests, latest = manifest_metadata()
    append_monitor(
        {
            "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            "pid": process.pid,
            "liveness": False,
            "exit_code": return_code,
            "complete_manifest_count": manifests,
            "latest_manifest_mtime_utc": latest,
            "forbidden_outcome_fields_read": 0,
            "automatic_retry": False,
        }
    )
    if return_code == 1:
        stderr_text = STDERR.read_text(encoding="utf-8")
        completion = OUTPUT / "P1_T5_V3_COMPLETION.json"
        failure = OUTPUT / "P1_T5_V3_FAILURE_LOCK.json"
        if (
            completion.is_file()
            and manifests == 432
            and not failure.exists()
            and "kill:" in stderr_text
            and "No such process" in stderr_text
            and "Traceback" not in stderr_text
        ):
            append_monitor(
                {
                    "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                    "classification": "KNOWN_XVFB_CLEANUP_AFTER_COMPLETE_432",
                    "automatic_retry": False,
                }
            )
            return 0
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
