#!/usr/bin/env python3
"""Lock the pre-main C0 Attempt-1 launcher failure with disclosed evidence limits."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/c0_launcher_attempt1_failure"
RUNNER = ROOT / "scripts/run_c3g_post_d1_c0_signal_access.py"


def main() -> int:
    target = OUT / "C0_ATTEMPT1_LAUNCHER_FAILURE_LOCK.json"
    if OUT.exists():
        raise SystemExit("C0_ATTEMPT1_LOCK_OUTPUT_NOT_FRESH")
    if (ROOT / "outputs/c3g_post_d1_staged_research_v1/c0_signal_access_v1").exists():
        raise SystemExit("C0_ATTEMPT1_UNEXPECTED_OUTPUT_EXISTS")
    value = {
        "schema_version": "c3g_post_d1_c0_attempt1_launcher_failure_lock_v1",
        "status": "C0_ATTEMPT1_PRE_MAIN_PYTHONPATH_FAILURE_LOCKED",
        "failure_stage": "module_import_before_main_before_output_creation",
        "error_type": "ModuleNotFoundError",
        "error": "No module named 'c3g'",
        "attempt1_runner_sha256": sha256_file(RUNNER),
        "attempt1_runner_expected_sha256": "62a31c8d74266e5affb42c43965f19ef6e71c80e2559dc7fa3ca16442c15e98b",
        "durable_raw_launcher_log_available": False,
        "evidence_limitation": "The interactive launcher traceback was not redirected to an artifact. The lock relies on the observed traceback, the pre-main import order, and absence of the requested output path; it does not claim a durable raw log.",
        "output_created": False,
        "health_request": 0,
        "identity_request": 0,
        "action_inference": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "scientific_result": False,
    }
    if value["attempt1_runner_sha256"] != value["attempt1_runner_expected_sha256"]:
        raise SystemExit("C0_ATTEMPT1_RUNNER_HASH_DRIFT")
    value["lock_sha256"] = sha256_json(value)
    OUT.mkdir(parents=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
