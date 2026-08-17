#!/usr/bin/env python3
"""Freeze the explicitly authorized World recovery attempt-2."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
FAILURE_SHA = "be8f793242e67c5e045763154cf8dc491a262dc378544b7a048d4f4aca96cf80"
SERVICE_SHA = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024): digest.update(chunk)
    return digest.hexdigest()


def h(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> None:
    final, temporary = OUT / "F6_R2_C2_WORLD_RECOVERY_ATTEMPT_2_LOCK.json", OUT / ".F6_R2_C2_WORLD_RECOVERY_ATTEMPT_2_LOCK.json.tmp"
    if final.exists() or temporary.exists(): raise RuntimeError("World recovery attempt-2 lock path must be fresh")
    failure = json.loads((OUT / "F6_R2_C2_WORLD_ATTEMPT_1_FAILURE_LOCK.json").read_text())
    failed_tmp = OUT / "branches/world/row-31/candidate-01/.repeat-0.tmp.failed"
    summaries = sorted((OUT / "branches/world").rglob("branch_summary.json"))
    if f(OUT / "F6_R2_C2_WORLD_ATTEMPT_1_FAILURE_LOCK.json") != FAILURE_SHA or failure["status"] != "F6_R2_C2_WORLD_ATTEMPT_1_ENGINEERING_FAIL_RECOVERY_NOT_AUTHORIZED": raise RuntimeError("attempt-1 failure lock drift")
    if len(summaries) != 3 or not failed_tmp.is_dir() or any(failed_tmp.iterdir()): raise RuntimeError("World prefix/failure tmp is not exact")
    expected = failure["preserved_prefix_sha256"]
    for repeat in range(3):
        directory = OUT / f"branches/world/row-31/candidate-00/repeat-{repeat}"
        if f(directory / "branch_manifest.json") != expected[f"repeat_{repeat}_manifest"] or f(directory / "branch_summary.json") != expected[f"repeat_{repeat}_summary"]: raise RuntimeError("preserved prefix hash drift")
    if (OUT / "c2_world_branch_rows.jsonl").exists() or (OUT / "branches/residual").exists(): raise RuntimeError("later outputs must remain absent")
    runtime = {key: os.environ.get(key) for key in ("CUDA_VISIBLE_DEVICES", "C3G_DEVICE", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "MUJOCO_GL", "PYOPENGL_PLATFORM", "LIBGL_ALWAYS_SOFTWARE", "MESA_LOADER_DRIVER_OVERRIDE")}
    expected_runtime = {"CUDA_VISIBLE_DEVICES": "", "C3G_DEVICE": "cpu", "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4", "MUJOCO_GL": "glx", "PYOPENGL_PLATFORM": "glx", "LIBGL_ALWAYS_SOFTWARE": "1", "MESA_LOADER_DRIVER_OVERRIDE": "llvmpipe"}
    if runtime != expected_runtime: raise RuntimeError("software-GLX recovery runtime is not exact")
    registration = json.loads((ROOT / "configs/external_policy_identity.json").read_text())
    with urllib.request.urlopen(registration["base_url"] + registration["health_path"], timeout=10) as response: health = json.loads(response.read())
    with urllib.request.urlopen(registration["base_url"] + registration["identity_path"], timeout=10) as response: identity = json.loads(response.read())
    if health.get("status") != "healthy" or h(identity) != SERVICE_SHA: raise RuntimeError("service preflight drift")
    sources = ("c3g/experiments/f6_r2_execution.py", "scripts/run_f6_r2_phase.py", "scripts/launch_f6_r2_c2_versioned.py", "scripts/validate_f6_r2_c2_discovery.py")
    lock = {
        "schema_version": "c3g_f6_r2_c2_world_recovery_attempt_2_lock_v1", "status": "F6_R2_C2_WORLD_RECOVERY_ATTEMPT_2_AUTHORIZED_NOT_RUN",
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "explicit_authorization": "F6_R2_C2_WORLD_RECOVERY_ATTEMPT_2_PRESERVE_PREFIX_3_SOFTWARE_GLX",
        "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(), "source_sha256": {name: f(ROOT / name) for name in sources},
        "attempt_1_failure_lock_sha256": FAILURE_SHA, "preserved_prefix_branches": 3, "preserved_prefix_rerun": 0,
        "resume_coordinate": {"family": "WORLD_FRAME_GEOMETRY_K8", "parent": 31, "candidate": 1, "repeat": 0},
        "runtime": runtime, "service_identity_sha256": SERVICE_SHA,
        "execution_boundaries_before_recovery": {"world_formal_reuse_materialized": 3, "world_new_outcomes": 0, "environment_steps": 0, "provider_requests": 0, "old_residual_branches": 0, "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training": 0, "selector_training": 0},
        "automatic_retry": False,
    }
    lock["lock_sha256"] = h(lock)
    temporary.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8"); temporary.replace(final)
    print(lock["status"], lock["lock_sha256"])


if __name__ == "__main__": main()
