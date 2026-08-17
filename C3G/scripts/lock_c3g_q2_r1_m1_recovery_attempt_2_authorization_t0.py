#!/usr/bin/env python3
"""Lock attempt-2 execution authority after an explicit user authorization."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.experiments.f6_r2_execution import _preflight
from c3g.utils.hashing import sha256_file, sha256_json

BASE = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
RECOVERY = BASE / "recovery_attempt_2"
TARGET = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0.json"
TOKEN = "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_EXPLICITLY_AUTHORIZED"


def load(path: Path):
    return json.loads(path.read_text())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--explicit-authorization-token", required=True)
    args = parser.parse_args()
    if args.explicit_authorization_token != TOKEN:
        raise RuntimeError("explicit authorization token mismatch")
    if TARGET.exists() or (RECOVERY / "execution").exists():
        raise RuntimeError("authorization T0 or execution path is not fresh")
    protocol = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json")
    validation = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL_INDEPENDENT_VALIDATION.json")
    if protocol["status"] != "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREREGISTERED_AWAITING_EXPLICIT_AUTHORIZATION" or validation["status"] != "PASS":
        raise RuntimeError("recovery protocol authority invalid")
    paths = {
        "shared_runner": ROOT / "c3g/experiments/f6_r2_execution.py",
        "recovery_runner": ROOT / "c3g/experiments/c3g_q2_r1_m1_recovery.py",
        "recovery_wrapper": ROOT / "scripts/run_c3g_q2_r1_m1_recovery_attempt_2.py",
        "authorization_locker": ROOT / "scripts/lock_c3g_q2_r1_m1_recovery_attempt_2_authorization_t0.py",
        "authorization_validator": ROOT / "scripts/validate_c3g_q2_r1_m1_recovery_attempt_2_authorization_t0.py",
        "completion_validator": ROOT / "scripts/validate_c3g_q2_r1_m1_recovery_attempt_2_completion.py",
        "publisher": ROOT / "scripts/publish_c3g_q2_r1_m1_recovery_attempt_2.py",
        "publication_validator": ROOT / "scripts/validate_c3g_q2_r1_m1_recovery_attempt_2_publication.py",
        "post_publication_audit": ROOT / "scripts/audit_c3g_q2_r1_m1_recovery_attempt_2_post_publication.py",
        "original_protocol": BASE / "C3G_Q2_R1_M1_PROTOCOL.json",
        "original_workload": BASE / "C3G_Q2_R1_M1_WORKLOAD.jsonl",
        "historical_reuse_inventory": BASE / "C3G_Q2_R1_M1_REUSE_INVENTORY.json",
        "recovery_protocol": RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json",
        "recovery_protocol_validation": RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL_INDEPENDENT_VALIDATION.json",
        "prefix_inventory": RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREFIX_INVENTORY.json",
        "remaining_workload": RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_REMAINING_WORKLOAD.jsonl",
    }
    for row in load(paths["prefix_inventory"])["rows"]:
        directory = ROOT / row["source_directory"]
        if sha256_file(directory / "branch_summary.json") != row["branch_summary_sha256"] or sha256_file(directory / "branch_manifest.json") != row["branch_manifest_sha256"]:
            raise RuntimeError("attempt-1 prefix drift")
    service = _preflight(ROOT, "c1_oc")
    if service["identity_sha"] != "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64":
        raise RuntimeError("service identity differs from M1 attempt-1")
    result = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_authorization_t0_v1",
        "status": "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZED_T0_PASS_NOT_RUN",
        "explicit_user_authorization_recorded": True,
        "authorization_token_sha256": sha256_json(TOKEN),
        "source_hashes": {name: sha256_file(path) for name, path in paths.items()},
        "service_identity_sha256": service["identity_sha"],
        "service_health_status": service["health"].get("status"),
        "service_pid": service["health"].get("pid"),
        "inventory": {"attempt_1_prefix": 188, "attempt_2_new": 28, "unified_new": 216, "formal": 288, "attempt_1_reruns": 0},
        "execution_counters": {"simulator_reset": 0, "env_step": 0, "provider_inference": 0, "training": 0, "generator_mutation": 0, "calibration": 0, "locked": 0},
        "automatic_retry": False,
    }
    result["t0_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": result["status"], "service": result["service_health_status"], "remaining": 28}, sort_keys=True))


if __name__ == "__main__":
    main()
