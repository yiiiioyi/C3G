#!/usr/bin/env python3
"""Independent zero-execution validation of the recovery authorization T0."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

BASE = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
RECOVERY = BASE / "recovery_attempt_2"
TARGET = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0_INDEPENDENT_VALIDATION.json"


def load(path: Path):
    return json.loads(path.read_text())


def main() -> None:
    if TARGET.exists() or (RECOVERY / "execution").exists():
        raise RuntimeError("T0 validation target or execution path is not fresh")
    t0_path = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0.json"
    t0 = load(t0_path)
    checks = {
        "t0_self_hash": sha256_json({k: v for k, v in t0.items() if k != "t0_sha256"}) == t0["t0_sha256"],
        "explicit_authorization_recorded": t0["explicit_user_authorization_recorded"] and t0["status"] == "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZED_T0_PASS_NOT_RUN",
        "source_hashes_exact": all(
            sha256_file(path) == t0["source_hashes"][name]
            for name, path in {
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
            }.items()
        ),
        "inventory_exact": t0["inventory"] == {"attempt_1_prefix": 188, "attempt_2_new": 28, "unified_new": 216, "formal": 288, "attempt_1_reruns": 0},
        "service_identity_frozen": t0["service_identity_sha256"] == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64" and t0["service_health_status"] == "healthy",
        "zero_execution": all(value == 0 for value in t0["execution_counters"].values()) and not t0["automatic_retry"],
        "execution_path_fresh": not (RECOVERY / "execution").exists(),
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    result = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_authorization_t0_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "validation_execution": {"simulator": 0, "env_step": 0, "provider": 0, "training": 0, "calibration": 0, "locked": 0},
    }
    result["validation_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}"}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("authorization T0 validation failed")


if __name__ == "__main__":
    main()
