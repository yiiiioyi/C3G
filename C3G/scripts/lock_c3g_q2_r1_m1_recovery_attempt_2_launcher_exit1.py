#!/usr/bin/env python3
"""Record the post-completion xvfb cleanup exit without accepting science itself."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

RECOVERY = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8/recovery_attempt_2"
EX = RECOVERY / "execution"
TARGET = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_LAUNCHER_EXIT1_SCENE.json"


def load(path: Path):
    return json.loads(path.read_text())


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("launcher scene already exists")
    completion_path = EX / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION.json"
    completion = load(completion_path)
    if completion["status"] != "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETE_PENDING_INDEPENDENT_VALIDATION":
        raise RuntimeError("Python completion is absent")
    if completion["attempt_2_new"] != 28 or completion["unified_new"] != 216 or completion["formal"] != 288:
        raise RuntimeError("Python completion counts mismatch")
    if completion["infrastructure_failures"] or completion["automatic_retry"] or completion["attempt_1_reruns"]:
        raise RuntimeError("Python completion is not clean")
    if (EX / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_FAILURE_LOCK.json").exists():
        raise RuntimeError("runner failure lock exists")
    scene = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_launcher_exit1_scene_v1",
        "status": "PYTHON_ATOMIC_COMPLETION_PRESENT_XVFB_CLEANUP_EXIT1_LOCKED_NO_RERUN",
        "outer_launcher_exit_code": 1,
        "python_runner_completed": True,
        "python_completion_status": completion["status"],
        "xvfb_cleanup_message": "/usr/bin/xvfb-run: line 186: kill: (2606307) - No such process",
        "classification": "POST_COMPLETION_XVFB_CLEANUP_NONZERO",
        "scientific_acceptance_by_this_artifact": False,
        "scientific_acceptance_requires": "pre-frozen independent completion validator PASS",
        "rerun_permitted": False,
        "completion_file_sha256": sha256_file(completion_path),
        "completion_payload_sha256": completion["completion_sha256"],
        "formal_rows_sha256": sha256_file(EX / "C3G_Q2_R1_M1_FORMAL_ROWS.jsonl"),
        "unified_new_rows_sha256": sha256_file(EX / "C3G_Q2_R1_M1_NEW_BRANCH_ROWS.jsonl"),
        "recovery_rows_sha256": sha256_file(EX / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_NEW_ROWS.jsonl"),
        "execution_counts": {"attempt_2_new": 28, "unified_new": 216, "formal": 288, "attempt_1_reruns": 0},
    }
    scene["scene_sha256"] = sha256_json(scene)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(scene, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": scene["status"], "rerun": False}, sort_keys=True))


if __name__ == "__main__":
    main()
