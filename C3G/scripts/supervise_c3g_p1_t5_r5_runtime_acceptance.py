#!/usr/bin/env python3
"""Repaired supervisor: one exact child path for diagnostics and future formal R6."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from c3g.experiments.c3g_p1_t5_r5_runtime import (
    CANONICAL_PYTHON,
    inherited_runtime_environment,
    reject_naked_python,
)


ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTIC_CHILD = ROOT / "scripts/run_c3g_p1_t5_r5_diagnostic_child.py"
FORMAL_CHILD = ROOT / "scripts/run_c3g_p1_t5_r6_full_432_guarded.py"
R5 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_t5_r5_runtime_recovery_v1"
EXPECTED_REPORT = {
    "import": R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json",
    "smoke": R5 / "P1_T5_R5_ONE_RESET_SMOKE_REPORT.json",
    "reconstruct": R5 / "P1_T5_R5_18_PARENT_RECONSTRUCTION_REPORT.json",
}


def child_command(mode: str) -> list[str]:
    script = FORMAL_CHILD if mode == "formal" else DIAGNOSTIC_CHILD
    command = [str(CANONICAL_PYTHON), str(script)]
    if mode != "formal":
        command.extend(["--mode", mode])
    reject_naked_python(command)
    return ["xvfb-run", "-a", *command]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("import", "smoke", "reconstruct", "formal"), required=True)
    args = parser.parse_args()
    command = child_command(args.mode)
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=inherited_runtime_environment(),
        capture_output=True,
        text=True,
        check=False,
    )
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    # This host's accepted xvfb-run wrapper can report exit 1 when its already
    # exited Xvfb PID is cleaned up after a successful atomic child report.
    # Fail closed unless the expected report exists and stderr is cleanup-only.
    if args.mode != "formal" and result.returncode == 1:
        report = EXPECTED_REPORT[args.mode]
        stderr = result.stderr
        if (
            report.is_file()
            and "kill:" in stderr
            and "No such process" in stderr
            and "Traceback" not in stderr
            and "RuntimeContractError" not in stderr
            and "SystemExit" not in stderr
        ):
            print("P1_T5_R5_KNOWN_XVFB_CLEANUP_AFTER_ATOMIC_CHILD_REPORT")
            return 0
    return int(result.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
