#!/usr/bin/env python3
"""Prepared one-time C0 recovery; refuses to run without explicit authorization."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from c3g.experiments.c3g_p1_t5_r5_runtime import CANONICAL_PYTHON, inherited_runtime_environment, reject_naked_python
from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/c0_recovery_v2_control"
OUTPUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/c0_signal_access_recovery_v2"
AUTHORIZATION = CONTROL / "C0_RECOVERY_V2_AUTHORIZATION.json"
ATTEMPT1 = ROOT / "outputs/c3g_post_d1_staged_research_v1/c0_launcher_attempt1_failure/C0_ATTEMPT1_LAUNCHER_FAILURE_LOCK.json"
RUNNER = ROOT / "scripts/run_c3g_post_d1_c0_signal_access.py"
STDOUT = CONTROL / "C0_RECOVERY_V2.stdout.log"
STDERR = CONTROL / "C0_RECOVERY_V2.stderr.log"
LAUNCHER = CONTROL / "C0_RECOVERY_V2.launcher.json"


def main() -> int:
    if not AUTHORIZATION.is_file():
        raise SystemExit("C0_RECOVERY_V2_EXPLICIT_AUTHORIZATION_MISSING")
    authorization = json.loads(AUTHORIZATION.read_text())
    if authorization.get("status") != "C0_RECOVERY_V2_EXPLICITLY_AUTHORIZED" or authorization.get("attempt1_lock_sha256") != sha256_file(ATTEMPT1) or authorization.get("runner_sha256") != sha256_file(RUNNER):
        raise SystemExit("C0_RECOVERY_V2_AUTHORIZATION_INVALID")
    if OUTPUT.exists() or any(path.exists() for path in (STDOUT, STDERR, LAUNCHER)):
        raise SystemExit("C0_RECOVERY_V2_PATH_NOT_FRESH")
    child = [str(CANONICAL_PYTHON), str(RUNNER), "--output", str(OUTPUT)]
    reject_naked_python(child)
    CONTROL.mkdir(parents=True, exist_ok=True)
    with STDOUT.open("w") as stdout, STDERR.open("w") as stderr:
        process = subprocess.run(child, cwd=ROOT, env=inherited_runtime_environment(), stdout=stdout, stderr=stderr, text=True, check=False)
    value = {
        "schema_version": "c3g_post_d1_c0_recovery_v2_launcher_v1",
        "status": "C0_RECOVERY_V2_PROCESS_EXITED",
        "exit_code": int(process.returncode),
        "output_exists": OUTPUT.exists(),
        "automatic_retry": False,
        "command": [str(CANONICAL_PYTHON), str(RUNNER), "--output", str(OUTPUT)],
    }
    temporary = LAUNCHER.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(LAUNCHER)
    return int(process.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
