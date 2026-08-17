#!/usr/bin/env python3
"""Preserve the zero-reset P1-T4 attempt-1 EGL environment failure."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
FAILURE = OUT / "p1_t4_physics_preflight/P1_T4_ATTEMPT_1_FAILURE_LOCK.json"


def main() -> int:
    directory = FAILURE.parent
    if FAILURE.exists() or not directory.is_dir() or any(directory.iterdir()):
        raise SystemExit("P1_T4_ATTEMPT_1_FAILURE_SCENE_DRIFT")
    value = {
        "schema_version": "c3g_p1_t4_attempt_1_failure_lock_v1",
        "status": "P1_T4_ATTEMPT_1_INFRASTRUCTURE_FAILURE",
        "failure_type": "EGL_DEVICE_SELECTION_WITH_EMPTY_CUDA_VISIBLE_DEVICES",
        "failure": "EGL selected_device.split(',') attempted int('') before OffScreenRenderEnv construction completed",
        "failed_coordinate": "P1P-00 before adapter.reset completion",
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_outcome_fields_read": 0,
        "completed_parents": 0,
        "formal_execution_started": False,
        "automatic_retry": False,
        "failed_output_preserved": True,
        "recovery": {
            "attempt": 2,
            "fresh_output": "p1_t4_physics_preflight_attempt_2",
            "rendering": {
                "launcher": "xvfb-run -a",
                "MUJOCO_GL": "glx",
                "PYOPENGL_PLATFORM": "glx",
                "LIBGL_ALWAYS_SOFTWARE": "1",
                "MESA_LOADER_DRIVER_OVERRIDE": "llvmpipe",
            },
            "scientific_protocol_changed": False,
        },
        "source_sha256": {
            "t0": sha256_file(OUT / "P1_T3_T0_EVIDENCE_LOCK.json"),
            "inventory": sha256_file(OUT / "P1_T0_PARENT_INVENTORY.jsonl"),
            "implementation": sha256_file(ROOT / "c3g/experiments/c3g_p1_perturbation.py"),
        },
    }
    value["failure_sha256"] = sha256_json(value)
    FAILURE.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": value["status"], "resets": 0, "recovery_attempt": 2}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
