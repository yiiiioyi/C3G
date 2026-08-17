#!/usr/bin/env python3
"""Fail-closed supervisor for the authorized World -> Old Residual chain."""

from __future__ import annotations

import hashlib
import argparse
import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
RUN = OUT / "c2_world_then_residual_supervisor_v2"
PYTHON = "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"
WORLD_RUN = OUT / "c2_versioned_launcher_runs/world-recovery-v2-20260720"
WORLD_FAIL = OUT / "c2_versioned_launcher_runs/.world-recovery-v2-20260720.failed"
RESIDUAL_RUN = OUT / "c2_versioned_launcher_runs/residual-v1-20260720"
RESIDUAL_FAIL = OUT / "c2_versioned_launcher_runs/.residual-v1-20260720.failed"
VALIDATION_RUN = OUT / "c2_versioned_launcher_runs/discovery-validation-v1-20260720"
VALIDATION_FAIL = OUT / "c2_versioned_launcher_runs/.discovery-validation-v1-20260720.failed"
WORLD_ACCEPTANCE_ROUTE = OUT / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_ROUTE.json"


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024): digest.update(chunk)
    return digest.hexdigest()


def j(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path: Path) -> int:
    return sum(bool(line.strip()) for line in path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0


def cleanup_exit_is_specific(launcher: dict[str, Any], stdout: str, stderr: str, completion: dict[str, Any]) -> bool:
    """Accept only Python-complete / xvfb-cleanup-only exit-1 signatures."""

    stdout_lines = [line for line in stdout.splitlines() if line.strip()]
    allowed_prefixes = ("[robosuite WARNING]", "Local assets not found.", "Assets already downloaded at ")
    stdout_exact = bool(stdout_lines) and stdout_lines[-1] == "F6_R2_C2_WORLD_COMPLETE" and all(line.startswith(allowed_prefixes) for line in stdout_lines[:-1])
    return (
        launcher.get("exit_code") == 1
        and launcher.get("completed_branch_count") == 144
        and launcher.get("operation") == "c2_world_recovery"
        and stdout_exact
        and re.fullmatch(r"/usr/bin/xvfb-run: line \d+: kill: \(\d+\) - No such process\n?", stderr) is not None
        and not any(token in stdout + stderr for token in ("Traceback", "ValueError", "RuntimeError"))
        and completion.get("status") == "F6_R2_C2_WORLD_COMPLETE"
        and completion.get("formal_branch_rows") == 144
        and completion.get("preserved_prefix_rows") == 3
        and completion.get("rerun_prefix_rows") == 0
    )


def classify_family_completion(
    *, wrapper_exit_code: int, stdout: str, stderr: str, completion: dict[str, Any],
    branch_count: int, manifest_exact: bool, final_output_tmp_contamination: bool,
    service_identity_exact: bool, independent_validator_pass: bool,
    publication_completed_at: float, wrapper_cleanup_observed_at: float,
    wrapper_exited_during_workload: bool = False,
) -> dict[str, Any]:
    """Keep Python, scientific publication, and wrapper cleanup states separate."""

    stdout_lines = [line for line in stdout.splitlines() if line.strip()]
    allowed_prefixes = ("[robosuite WARNING]", "Local assets not found.", "Assets already downloaded at ")
    python_status_exact = bool(stdout_lines) and stdout_lines[-1] == "F6_R2_C2_WORLD_COMPLETE" and all(line.startswith(allowed_prefixes) for line in stdout_lines[:-1])
    python_error = any(token in stdout + stderr for token in ("Traceback", "ValueError", "RuntimeError", "Killed", "Timeout", "GLXBadContext", "failed to create display"))
    python_pass = python_status_exact and not python_error and completion.get("status") == "F6_R2_C2_WORLD_COMPLETE"
    scientific_complete = (
        python_pass and branch_count == 144 and completion.get("formal_branch_rows") == 144
        and manifest_exact and not final_output_tmp_contamination and service_identity_exact
        and independent_validator_pass and completion.get("rerun_prefix_rows") == 0
    )
    cleanup_exact = (
        wrapper_exit_code == 1 and re.fullmatch(r"/usr/bin/xvfb-run: line \d+: kill: \(\d+\) - No such process\n?", stderr) is not None
        and not python_error and publication_completed_at < wrapper_cleanup_observed_at
        and not wrapper_exited_during_workload
    )
    wrapper_pass = wrapper_exit_code == 0 and not stderr.strip()
    accepted = scientific_complete and (wrapper_pass or cleanup_exact)
    return {
        "python_runner_exit": "PASS" if python_pass else "FAIL_OR_UNRESOLVED",
        "scientific_publication_status": "COMPLETE" if scientific_complete else "INCOMPLETE_OR_INVALID",
        "wrapper_cleanup_exit": "PASS" if wrapper_pass else "KNOWN_XVFB_ALREADY_EXITED_PID_WARNING" if cleanup_exact else "UNKNOWN_FAILURE",
        "family_scientific_status": "COMPLETE" if accepted else "FAIL_CLOSED",
        "launcher_status": "CLEANUP_WARNING_PRESERVED" if accepted and cleanup_exact else "PASS" if accepted else "FAIL",
        "pipeline_continuation": "ALLOWED" if accepted else "BLOCKED",
        "accepted": accepted,
    }


def world_cleanup_exit_accepted() -> bool:
    if not (WORLD_FAIL.is_dir() and WORLD_ACCEPTANCE_ROUTE.is_file() and (OUT / "c2_world_completion.json").is_file()):
        return False
    route = j(WORLD_ACCEPTANCE_ROUTE)
    launcher = j(WORLD_FAIL / "launcher.json")
    completion = j(OUT / "c2_world_completion.json")
    return (
        route.get("world") == "WORLD_ACCEPTED_NO_RERUN"
        and route.get("old_residual") == "OLD_RESIDUAL_AUTHORIZED_NOT_RUN"
        and cleanup_exit_is_specific(
            launcher,
            (WORLD_FAIL / "stdout.log").read_text(encoding="utf-8"),
            (WORLD_FAIL / "stderr.log").read_text(encoding="utf-8"),
            completion,
        )
    )


def publish_state(status: str, **extra: Any) -> None:
    state = {"schema_version": "c3g_f6_r2_c2_chain_supervisor_state_v1", "status": status, "updated_at_utc": utc(), **extra}
    temporary = RUN / ".state.json.tmp"; temporary.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8"); temporary.replace(RUN / "state.json")


def run_stage(name: str, command: list[str], environment: dict[str, str]) -> int:
    directory = RUN / name; directory.mkdir()
    started = utc()
    with (directory / "stdout.log").open("wb") as stdout, (directory / "stderr.log").open("wb") as stderr:
        process = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=stdout, stderr=stderr)
        exit_code = process.wait(); pid = process.pid
    metadata = {"name": name, "exact_command": command, "pid": pid, "started_at_utc": started, "ended_at_utc": utc(), "exit_code": exit_code, "stdout_sha256": f(directory / "stdout.log"), "stderr_sha256": f(directory / "stderr.log")}
    (directory / "stage.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return exit_code


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-old-residual", action="store_true")
    args = parser.parse_args()
    if RUN.exists(): raise RuntimeError("supervisor path must be fresh")
    RUN.mkdir(parents=True)
    environment = os.environ.copy()
    environment.update({"CUDA_VISIBLE_DEVICES": "", "C3G_DEVICE": "cpu", "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4", "MUJOCO_GL": "glx", "PYOPENGL_PLATFORM": "glx", "LIBGL_ALWAYS_SOFTWARE": "1", "MESA_LOADER_DRIVER_OVERRIDE": "llvmpipe"})
    publish_state("WAITING_FOR_WORLD_144")
    while not WORLD_RUN.exists():
        if WORLD_FAIL.exists():
            if world_cleanup_exit_accepted():
                break
            publish_state("STOPPED_WORLD_RECOVERY_FAILED", failed_bundle=WORLD_FAIL.relative_to(ROOT).as_posix())
            raise SystemExit(1)
        time.sleep(30)
    world_bundle = WORLD_RUN if WORLD_RUN.is_dir() else WORLD_FAIL
    world_launcher = j(world_bundle / "launcher.json"); world_completion = j(OUT / "c2_world_completion.json")
    launcher_accepted = world_launcher["exit_code"] == 0 or world_cleanup_exit_accepted()
    if not launcher_accepted or world_launcher["completed_branch_count"] != 144 or rows(OUT / "c2_world_branch_rows.jsonl") != 144 or world_completion["formal_branch_rows"] != 144 or world_completion["preserved_prefix_rows"] != 3 or world_completion["rerun_prefix_rows"] != 0:
        publish_state("STOPPED_WORLD_COMPLETION_MISMATCH")
        raise SystemExit(1)
    if not args.allow_old_residual:
        publish_state("WORLD_ACCEPTED_NO_RERUN_OLD_RESIDUAL_AUTHORIZED_NOT_RUN")
        return
    publish_state("WORLD_PASS_STARTING_OLD_RESIDUAL", world_launcher_sha256=f(world_bundle / "launcher.json"))
    residual_command = [PYTHON, "scripts/launch_f6_r2_c2_versioned.py", "c2_residual", "--run-id", "residual-v1-20260720"]
    if run_stage("residual_launcher", residual_command, environment) != 0 or not RESIDUAL_RUN.exists() or RESIDUAL_FAIL.exists():
        publish_state("STOPPED_OLD_RESIDUAL_FAILED")
        raise SystemExit(1)
    residual_launcher = j(RESIDUAL_RUN / "launcher.json"); residual_completion = j(OUT / "c2_residual_completion.json")
    if residual_launcher["completed_branch_count"] != 144 or rows(OUT / "c2_residual_branch_rows.jsonl") != 144 or residual_completion["formal_branch_rows"] != 144:
        publish_state("STOPPED_OLD_RESIDUAL_COMPLETION_MISMATCH")
        raise SystemExit(1)
    publish_state("WORLD_AND_RESIDUAL_PASS_AGGREGATING")
    aggregate_command = [PYTHON, "scripts/run_f6_r2_phase.py", "aggregate_discovery"]
    if run_stage("aggregate_discovery", aggregate_command, environment) != 0:
        publish_state("STOPPED_DISCOVERY_AGGREGATION_FAILED")
        raise SystemExit(1)
    publish_state("AGGREGATE_PASS_VALIDATING")
    validation_command = [PYTHON, "scripts/launch_f6_r2_c2_versioned.py", "validate_discovery", "--run-id", "discovery-validation-v1-20260720"]
    if run_stage("discovery_validation_launcher", validation_command, environment) != 0 or not VALIDATION_RUN.exists() or VALIDATION_FAIL.exists():
        publish_state("STOPPED_DISCOVERY_VALIDATION_FAILED")
        raise SystemExit(1)
    route = j(OUT / "F6_R2_C2_DISCOVERY_ROUTE.json")
    publish_state("F6_R2_C2_DISCOVERY_CHAIN_COMPLETE", discovery_route=route["status"], route_sha256=f(OUT / "F6_R2_C2_DISCOVERY_ROUTE.json"))
    print("F6_R2_C2_DISCOVERY_CHAIN_COMPLETE", route["status"])


if __name__ == "__main__":
    main()
