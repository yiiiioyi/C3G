#!/usr/bin/env python3
"""Outcome-blind, non-retrying supervisor for the B2 144-branch pilot."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.c3g_p1_t5_r5_runtime import CANONICAL_PYTHON, inherited_runtime_environment, reject_naked_python


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
RUNNER = ROOT / "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py"
STDOUT = CONTROL / "B2_FORMAL_SUPERVISOR.stdout.log"
STDERR = CONTROL / "B2_FORMAL_SUPERVISOR.stderr.log"
MONITOR = CONTROL / "B2_FORMAL_SUPERVISOR.monitor.jsonl"
OUTPUT = CONTROL / "formal_144"
MAX_SECONDS = 12 * 60 * 60


def append(value: dict) -> None:
    with MONITOR.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def complete_count() -> int:
    return len(list((OUTPUT / "branches").rglob("branch_manifest.json"))) if OUTPUT.exists() else 0


def main() -> int:
    if any(path.exists() for path in (STDOUT, STDERR, MONITOR, OUTPUT)):
        raise SystemExit("B2_SUPERVISOR_OR_FORMAL_OUTPUT_NOT_FRESH")
    child = [str(CANONICAL_PYTHON), str(RUNNER)]
    reject_naked_python(child)
    command = ["xvfb-run", "-a", *child]
    started = time.monotonic()
    with STDOUT.open("w") as stdout, STDERR.open("w") as stderr:
        process = subprocess.Popen(command, cwd=ROOT, env=inherited_runtime_environment(), stdout=stdout, stderr=stderr, text=True)
        while process.poll() is None:
            append({
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                "pid": process.pid,
                "liveness": True,
                "complete_manifests": complete_count(),
                "disk_free_bytes": shutil.disk_usage(ROOT).free,
                "scientific_outcome_read": 0,
                "automatic_retry": False,
            })
            if time.monotonic() - started > MAX_SECONDS:
                process.terminate()
                process.wait(timeout=30)
                append({"observed_at_utc": datetime.now(timezone.utc).isoformat(), "hard_timeout": True, "automatic_retry": False})
                return 124
            time.sleep(60)
        code = int(process.returncode)
    append({
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "pid": process.pid,
        "liveness": False,
        "exit_code": code,
        "complete_manifests": complete_count(),
        "scientific_outcome_read": 0,
        "automatic_retry": False,
    })
    return code


if __name__ == "__main__":
    raise SystemExit(main())
