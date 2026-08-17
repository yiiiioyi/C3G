#!/usr/bin/env python3
"""Independent validation of the pre-outcome attempt-2 implementation lock."""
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
TARGET = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_IMPLEMENTATION_INDEPENDENT_VALIDATION.json"


def load(path: Path):
    return json.loads(path.read_text())


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("implementation validation already exists")
    lock_path = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_IMPLEMENTATION_LOCK.json"
    lock = load(lock_path)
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
        "implementation_locker": ROOT / "scripts/lock_c3g_q2_r1_m1_recovery_attempt_2_implementation.py",
        "implementation_validator": ROOT / "scripts/validate_c3g_q2_r1_m1_recovery_attempt_2_implementation.py",
        "recovery_tests": ROOT / "tests/test_c3g_q2_r1_m1_recovery_attempt_2.py",
    }
    protocol = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json")
    checks = {
        "lock_self_hash": sha256_json({k: v for k, v in lock.items() if k != "lock_sha256"}) == lock["lock_sha256"],
        "all_source_hashes_exact": set(lock["source_hashes"]) == set(paths) and all(sha256_file(path) == lock["source_hashes"][name] for name, path in paths.items()),
        "scientific_invariants_exact": lock["scientific_invariants"] == protocol["scientific_invariants"],
        "authorization_absent": not lock["authority"]["explicit_user_authorization_present"] and not lock["authority"]["execution_permitted"] and not (RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0.json").exists(),
        "execution_absent": not (RECOVERY / "execution").exists(),
        "publication_absent": lock["publication_outputs_absent"] and not any((BASE / name).exists() for name in ["C3G_Q2_R1_M1_OPPORTUNITY_MATRIX.json", "C3G_Q2_R1_M1_GATE.json", "C3G_Q2_R1_M1_ROUTE.json"]),
        "zero_execution": all(value == 0 for value in lock["lock_execution"].values()),
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    result = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_implementation_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "validated_lock_sha256": sha256_file(lock_path),
        "validation_execution": {"simulator": 0, "env_step": 0, "provider": 0, "training": 0, "calibration": 0, "locked": 0},
    }
    result["validation_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}"}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("implementation lock validation failed")


if __name__ == "__main__":
    main()
