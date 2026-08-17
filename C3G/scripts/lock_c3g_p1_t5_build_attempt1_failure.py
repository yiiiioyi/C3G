#!/usr/bin/env python3
"""Preserve the T5 offline builder Attempt 1 proof-path failure."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T5_V3_BUILD_ATTEMPT1_FAILURE_LOCK.json"
PARTIAL = {
    "evidence_lock": P1 / "P1_T5_V3_K8_EVIDENCE_LOCK.json",
    "candidate_audit": P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_AUDIT.json",
    "candidate_rows": P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl",
}


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_BUILD_ATTEMPT1_FAILURE_LOCK_NOT_FRESH")
    if not all(path.is_file() for path in PARTIAL.values()):
        raise SystemExit("P1_T5_BUILD_ATTEMPT1_PARTIAL_MISSING")
    lock = {
        "schema_version": "c3g_p1_t5_build_attempt1_failure_v1",
        "status": "P1_T5_V3_OFFLINE_BUILD_ATTEMPT1_FAILED_PRE_REUSE_AUDIT",
        "failure_stage": "V3 parent proof extraction before first reuse row",
        "error_type": "KeyError",
        "error": "parent_state_closure_sha256",
        "root_cause": (
            "T4 run_probe stores parent identity hashes in repeat_summaries[0], "
            "not at probe_summary top level."
        ),
        "partial_outputs": {
            name: {
                "path": path.name,
                "sha256": sha256_file(path),
            }
            for name, path in PARTIAL.items()
        },
        "counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "k8_outcomes_read": 0,
            "formal_k8_branches_executed": 0,
            "automatic_retries": 0,
        },
        "disposition": {
            "partial_prefix_not_authoritative": True,
            "preserve_under_attempt1_namespace": True,
            "corrected_build_is_new_attempt": True,
        },
    }
    lock["lock_sha256"] = sha256_json(lock)
    OUTPUT.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": lock["status"], "partial_outputs": len(PARTIAL)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
