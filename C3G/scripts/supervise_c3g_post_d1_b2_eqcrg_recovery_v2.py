#!/usr/bin/env python3
"""Prepared one-time B2 recovery supervisor; refuses to run without authorization."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.c3g_p1_t5_r5_runtime import CANONICAL_PYTHON, inherited_runtime_environment, reject_naked_python
from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
AUTHORITY = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"
RUN_ROOT = AUTHORITY / "recovery_v2"
AUTHORIZATION = RUN_ROOT / "B2_RECOVERY_V2_AUTHORIZATION.json"
ATTEMPT1 = AUTHORITY / "B2_ATTEMPT1_IDENTITY_FAILURE_LOCK.json"
RUNNER = ROOT / "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py"
STDOUT = RUN_ROOT / "B2_RECOVERY_V2.stdout.log"
STDERR = RUN_ROOT / "B2_RECOVERY_V2.stderr.log"
MONITOR = RUN_ROOT / "B2_RECOVERY_V2.monitor.jsonl"
OUTPUT = RUN_ROOT / "formal_144"
SUPERVISOR_FAILURE = RUN_ROOT / "B2_RECOVERY_V2_SUPERVISOR_FAILURE.json"


def append(value: dict) -> None:
    with MONITOR.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def main() -> int:
    if not AUTHORIZATION.is_file():
        raise SystemExit("B2_RECOVERY_V2_EXPLICIT_AUTHORIZATION_MISSING")
    authorization = json.loads(AUTHORIZATION.read_text())
    if authorization.get("status") != "B2_RECOVERY_V2_EXPLICITLY_AUTHORIZED" or authorization.get("attempt1_lock_sha256") != sha256_file(ATTEMPT1) or authorization.get("runner_sha256") != sha256_file(RUNNER):
        raise SystemExit("B2_RECOVERY_V2_AUTHORIZATION_INVALID")
    if any(path.exists() for path in (STDOUT, STDERR, MONITOR, OUTPUT)):
        raise SystemExit("B2_RECOVERY_V2_PATH_NOT_FRESH")
    child = [str(CANONICAL_PYTHON), str(RUNNER)]
    reject_naked_python(child)
    env = inherited_runtime_environment()
    env["C3G_POST_D1_B2_RUN_ROOT"] = str(RUN_ROOT)
    command = ["xvfb-run", "-a", *child]
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with STDOUT.open("w") as stdout, STDERR.open("w") as stderr:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=stdout, stderr=stderr, text=True)
        while process.poll() is None:
            complete = len(list((OUTPUT / "branches").rglob("branch_manifest.json"))) if OUTPUT.exists() else 0
            append({"observed_at_utc": datetime.now(timezone.utc).isoformat(), "pid": process.pid, "liveness": True, "complete_manifests": complete, "disk_free_bytes": shutil.disk_usage(ROOT).free, "scientific_outcome_read": 0, "automatic_retry": False})
            if time.monotonic() - started > 12 * 60 * 60:
                process.terminate()
                process.wait(timeout=30)
                append({"hard_timeout": True, "automatic_retry": False})
                return 124
            time.sleep(60)
        code = int(process.returncode)
    complete = len(list((OUTPUT / "branches").rglob("branch_manifest.json"))) if OUTPUT.exists() else 0
    append({"observed_at_utc": datetime.now(timezone.utc).isoformat(), "pid": process.pid, "liveness": False, "exit_code": code, "complete_manifests": complete, "scientific_outcome_read": 0, "automatic_retry": False})
    completion = RUN_ROOT / "B2_FORMAL_COMPLETION.json"
    if code != 0 and not completion.exists():
        value = {
            "schema_version": "c3g_post_d1_b2_recovery_v2_supervisor_failure_v1",
            "status": "B2_RECOVERY_V2_SUPERVISOR_HARD_STOP",
            "exit_code": code,
            "complete_manifests": complete,
            "formal_completion_published": False,
            "stdout_sha256": sha256_file(STDOUT),
            "stderr_sha256": sha256_file(STDERR),
            "monitor_sha256": sha256_file(MONITOR),
            "scientific_outcome_read": 0,
            "metrics_published": False,
            "automatic_retry": False,
        }
        temporary = SUPERVISOR_FAILURE.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
        temporary.replace(SUPERVISOR_FAILURE)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
