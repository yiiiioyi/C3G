#!/usr/bin/env python3
"""Audited launcher reserved for a separately authorized F6-R2 C2 task.

This file is preflighted by T0 but is deliberately not invoked by T0.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
PYTHON = "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"
OPERATIONS = {
    "c2_world": ["scripts/run_f6_r2_phase.py", "c2_world"],
    "c2_world_recovery": ["scripts/run_f6_r2_phase.py", "c2_world_recovery"],
    "c2_residual": ["scripts/run_f6_r2_phase.py", "c2_residual"],
    "validate_discovery": ["scripts/validate_f6_r2_c2_discovery.py"],
}


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def inventory() -> dict[str, list[str]]:
    return {
        "temporary_paths": sorted(path.relative_to(OUT).as_posix() for path in OUT.rglob("*.tmp")),
        "failed_paths": sorted(path.relative_to(OUT).as_posix() for path in OUT.rglob("*.failed")),
        "world_final_paths": sorted(path.relative_to(OUT).as_posix() for path in (OUT / "branches/world").rglob("repeat-*") if path.is_dir()) if (OUT / "branches/world").exists() else [],
        "residual_final_paths": sorted(path.relative_to(OUT).as_posix() for path in (OUT / "branches/residual").rglob("repeat-*") if path.is_dir()) if (OUT / "branches/residual").exists() else [],
    }


def line_count(path: Path) -> int:
    return sum(bool(line.strip()) for line in path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=tuple(OPERATIONS))
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    if args.operation == "c2_residual" and line_count(OUT / "c2_world_branch_rows.jsonl") != 144:
        raise SystemExit("World formal report must be exactly 144/144 before Old Residual")

    final = OUT / "c2_versioned_launcher_runs" / args.run_id
    temporary = final.with_name(f".{final.name}.tmp")
    if final.exists() or temporary.exists():
        raise SystemExit("launcher run path must be fresh; automatic retry is forbidden")
    temporary.mkdir(parents=True)
    command = ["xvfb-run", "-a", PYTHON, *OPERATIONS[args.operation]]
    environment = os.environ.copy()
    environment.update({
        "CUDA_VISIBLE_DEVICES": "", "C3G_DEVICE": "cpu", "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4",
        "MUJOCO_GL": "glx", "PYOPENGL_PLATFORM": "glx", "LIBGL_ALWAYS_SOFTWARE": "1", "MESA_LOADER_DRIVER_OVERRIDE": "llvmpipe",
    })
    started = utc()
    before = inventory()
    stdout_path, stderr_path = temporary / "stdout.log", temporary / "stderr.log"
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        process = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=stdout, stderr=stderr)
        pid = process.pid
        exit_code = process.wait()
    report_phase = "c2_world" if args.operation == "c2_world_recovery" else args.operation
    report_path = OUT / f"{report_phase}_branch_rows.jsonl"
    completed_branch_count = line_count(report_path) if report_phase in ("c2_world", "c2_residual") else 0
    metadata = {
        "schema_version": "c3g_f6_r2_c2_versioned_launcher_v1",
        "operation": args.operation,
        "exact_command": command,
        "process_pid": pid,
        "started_at_utc": started,
        "ended_at_utc": utc(),
        "exit_code": exit_code,
        "stdout": "stdout.log",
        "stderr": "stderr.log",
        "xvfb_wrapper_status": "PASS" if exit_code == 0 else "FAIL",
        "python_runner_status": "PASS" if exit_code == 0 else "FAIL",
        "command_role": "independent_validator" if args.operation == "validate_discovery" else "formal_family_phase",
        "completed_branch_count": completed_branch_count,
        "path_inventory_before": before,
        "path_inventory_after": inventory(),
        "automatic_retry": False,
    }
    (temporary / "launcher.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    complete = completed_branch_count == 144 if report_phase in ("c2_world", "c2_residual") else True
    if exit_code == 0 and complete:
        temporary.replace(final)
    else:
        temporary.replace(final.with_name(f".{final.name}.failed"))
        raise SystemExit(exit_code or 1)


if __name__ == "__main__":
    main()
