#!/usr/bin/env python3
"""Freeze all attempt-2 execution and publication sources before outcomes."""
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
TARGET = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_IMPLEMENTATION_LOCK.json"


def load(path: Path):
    return json.loads(path.read_text())


def source_paths():
    return {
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


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("implementation lock already exists")
    protocol = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json")
    validation = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL_INDEPENDENT_VALIDATION.json")
    if protocol["status"] != "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREREGISTERED_AWAITING_EXPLICIT_AUTHORIZATION" or validation["status"] != "PASS":
        raise RuntimeError("protocol authority invalid")
    if (RECOVERY / "execution").exists() or (RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0.json").exists():
        raise RuntimeError("implementation must be frozen before authorization T0 and execution")
    result = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_implementation_lock_v1",
        "status": "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_IMPLEMENTATION_FROZEN_AWAITING_EXPLICIT_AUTHORIZATION",
        "source_hashes": {name: sha256_file(path) for name, path in source_paths().items()},
        "scientific_invariants": protocol["scientific_invariants"],
        "publication_outputs_absent": not any((BASE / name).exists() for name in ["C3G_Q2_R1_M1_OPPORTUNITY_MATRIX.json", "C3G_Q2_R1_M1_GATE.json", "C3G_Q2_R1_M1_ROUTE.json"]),
        "authority": {"explicit_user_authorization_present": False, "execution_permitted": False},
        "lock_execution": {"simulator": 0, "env_step": 0, "provider": 0, "training": 0, "calibration": 0, "locked": 0},
    }
    result["lock_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": result["status"], "sources": len(result["source_hashes"]), "execution": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
