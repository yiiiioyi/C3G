#!/usr/bin/env python3
"""Run the already-authorized S3-validation through S6 chain exactly once."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s3_s6_execution_v1"
PYTHON = Path("/home/yixiuhong/.conda/envs/pi0lerobot/bin/python")
LOG = OUT / "P1_S3_S6_CONTINUOUS_ORCHESTRATOR.jsonl"
STATUS = OUT / "P1_S3_S6_CONTINUOUS_ORCHESTRATOR_STATUS.json"


STAGES = [
    (
        "S3_INDEPENDENT_VALIDATION",
        ["xvfb-run", "-a", str(PYTHON), "scripts/validate_c3g_p1_s3_parents_independent.py"],
    ),
    (
        "S4_PROTOCOL_FREEZE",
        [str(PYTHON), "scripts/prepare_c3g_p1_s4_formal.py"],
    ),
    (
        "S4_T0_INDEPENDENT_VALIDATION",
        [str(PYTHON), "scripts/validate_c3g_p1_s4_t0_independent.py"],
    ),
    (
        "S4_FORMAL_1296",
        [str(PYTHON), "scripts/supervise_c3g_p1_s4_formal_1296.py"],
    ),
    (
        "S4_COMPLETION_INDEPENDENT_VALIDATION",
        [str(PYTHON), "scripts/validate_c3g_p1_s4_completion_independent.py"],
    ),
    (
        "S5_METRICS_S6_ROUTE_PUBLICATION",
        [str(PYTHON), "scripts/finalize_c3g_p1_s5_s6.py"],
    ),
    (
        "S6_INDEPENDENT_RECOMPUTATION_AND_AUDIT",
        [str(PYTHON), "scripts/validate_c3g_p1_s5_s6_independent.py"],
    ),
]


def append(value: dict) -> None:
    value = {
        **value,
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "automatic_retry": False,
    }
    value["row_sha256"] = sha256_json(value)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True) + "\n")


def publish(value: dict) -> None:
    value["status_sha256"] = sha256_json(value)
    temporary = STATUS.with_name(f".{STATUS.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(STATUS)


def main() -> int:
    if LOG.exists() or STATUS.exists():
        raise SystemExit("P1_S3_S6_ORCHESTRATOR_NOT_FRESH")
    report = OUT / "P1_S3_PARENT_MATERIALIZATION_REPORT.json"
    failure = OUT / "P1_S3_PARENT_REGISTRATION_FAILURE_LOCK.json"
    if failure.exists() or not report.is_file():
        raise SystemExit("P1_S3_MATERIALIZATION_NOT_SUCCESSFULLY_COMPLETE")
    env = dict(os.environ)
    env.update(
        {
            "C3G_DEVICE": "cpu",
            "CUDA_VISIBLE_DEVICES": "",
            "OMP_NUM_THREADS": "4",
            "MKL_NUM_THREADS": "4",
            "MUJOCO_GL": "glx",
            "PYOPENGL_PLATFORM": "glx",
            "LIBGL_ALWAYS_SOFTWARE": "1",
            "MESA_LOADER_DRIVER_OVERRIDE": "llvmpipe",
            "CONDA_PREFIX": "/home/yixiuhong/.conda/envs/pi0lerobot",
            "PYTHONPATH": ".",
        }
    )
    completed = []
    for stage, command in STAGES:
        append({"stage": stage, "event": "START", "command": command})
        result = subprocess.run(command, cwd=ROOT, env=env, check=False)
        append({"stage": stage, "event": "EXIT", "exit_code": result.returncode})
        if result.returncode != 0:
            publish(
                {
                    "schema_version": "c3g_p1_s3_s6_orchestrator_status_v1",
                    "status": "P1_S3_S6_CONTINUOUS_EXECUTION_HARD_STOP",
                    "failed_stage": stage,
                    "exit_code": result.returncode,
                    "completed_stages": completed,
                    "automatic_retry": False,
                }
            )
            return int(result.returncode)
        completed.append(stage)
    scientific = json.loads(
        (OUT / "P1_S6_POST_PUBLICATION_AUDIT.json").read_text()
    )["scientific_final_status"]
    publish(
        {
            "schema_version": "c3g_p1_s3_s6_orchestrator_status_v1",
            "status": "P1_S3_S6_CONTINUOUS_EXECUTION_COMPLETE",
            "scientific_final_status": scientific,
            "completed_stages": completed,
            "automatic_retry": False,
        }
    )
    print("P1_S3_S6_CONTINUOUS_EXECUTION_COMPLETE", scientific)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
