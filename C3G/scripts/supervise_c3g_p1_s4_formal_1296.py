#!/usr/bin/env python3
"""Outcome-blind, non-retrying supervisor for S4 formal 1296 execution."""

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
AUTHORITY_OUT = P1 / "p1_s3_s6_execution_v1"
ROOT_OUT = Path(
    os.environ.get("C3G_P1_S4_CONTROL_OUT", str(AUTHORITY_OUT))
).resolve()
OUTPUT = ROOT_OUT / "s4_formal_execution"
RUNNER = ROOT / "scripts/run_c3g_p1_s4_formal_1296.py"
MONITOR = ROOT_OUT / "P1_S4_SUPERVISOR_MONITOR.jsonl"
STDOUT = ROOT_OUT / "P1_S4_SUPERVISOR.stdout.log"
STDERR = ROOT_OUT / "P1_S4_SUPERVISOR.stderr.log"
MAX_SECONDS = 72 * 60 * 60


def manifests() -> tuple[int, str | None]:
    paths = (
        list((OUTPUT / "branches").rglob("branch_manifest.json"))
        if OUTPUT.exists()
        else []
    )
    latest = max((path.stat().st_mtime for path in paths), default=None)
    return len(paths), (
        datetime.fromtimestamp(latest, timezone.utc).isoformat()
        if latest is not None
        else None
    )


def rss(pid: int) -> int | None:
    try:
        line = next(
            value
            for value in Path(f"/proc/{pid}/status").read_text().splitlines()
            if value.startswith("VmRSS:")
        )
        return int(line.split()[1]) * 1024
    except (FileNotFoundError, StopIteration, ValueError):
        return None


def append(value: dict) -> None:
    with MONITOR.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True) + "\n")


def main() -> int:
    if any(path.exists() for path in (MONITOR, STDOUT, STDERR, OUTPUT)):
        raise SystemExit("P1_S4_SUPERVISOR_OR_OUTPUT_NOT_FRESH")
    child = [str(CANONICAL_PYTHON), str(RUNNER)]
    reject_naked_python(child)
    command = ["xvfb-run", "-a", *child]
    started = time.monotonic()
    with STDOUT.open("w") as stdout, STDERR.open("w") as stderr:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=inherited_runtime_environment(),
            stdout=stdout,
            stderr=stderr,
            text=True,
        )
        while process.poll() is None:
            count, latest = manifests()
            append(
                {
                    "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                    "pid": process.pid,
                    "liveness": True,
                    "rss_bytes": rss(process.pid),
                    "disk_free_bytes": shutil.disk_usage(ROOT).free,
                    "complete_manifest_count": count,
                    "latest_manifest_mtime_utc": latest,
                    "scientific_outcome_fields_read": 0,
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
                append(
                    {
                        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                        "pid": process.pid,
                        "liveness": False,
                        "hard_timeout": True,
                        "automatic_retry": False,
                    }
                )
                return 124
            time.sleep(60)
        code = int(process.returncode)
    count, latest = manifests()
    append(
        {
            "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            "pid": process.pid,
            "liveness": False,
            "exit_code": code,
            "complete_manifest_count": count,
            "latest_manifest_mtime_utc": latest,
            "scientific_outcome_fields_read": 0,
            "automatic_retry": False,
        }
    )
    if code == 1:
        text = STDERR.read_text()
        if (
            (OUTPUT / "P1_S4_FORMAL_COMPLETION.json").is_file()
            and count == 1296
            and not (ROOT_OUT / "P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json").exists()
            and "kill:" in text
            and "No such process" in text
            and "Traceback" not in text
        ):
            append(
                {
                    "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                    "classification": "KNOWN_XVFB_CLEANUP_AFTER_COMPLETE_1296",
                    "automatic_retry": False,
                }
            )
            return 0
    return code


if __name__ == "__main__":
    raise SystemExit(main())
