#!/usr/bin/env python3
"""Independent, non-importing validation of the OFG-R1 T0 authority lock."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t0_authority_lock"
LOCK = OUT / "OFG_T0_AUTHORITY_LOCK.json"
REPORT = OUT / "OFG_T0_AUTHORITY_LOCK_INDEPENDENT_VALIDATION.json"
FORBIDDEN = (
    "materialize_c3g_post_d1_b3_parents.py",
    "run_c3g_post_d1_b3_formal_1296.py",
    "supervise_c3g_post_d1_b3",
    "materialize_c3g_post_d1_oeta_twins.py",
    "materialize_c3g_post_d1_oeta_twins_recovery_v2.py",
    "run_c3g_post_d1_oeta_formal_1008.py",
    "run_c3g_post_d1_oeta_formal_1008_recovery_v2.py",
    "run_c3g_ofg",
    "supervise_c3g_ofg",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def no_relevant_process() -> bool:
    result = subprocess.run(
        ["ps", "-eo", "pid=,args="], text=True, capture_output=True, check=True
    )
    current = os.getpid()
    for line in result.stdout.splitlines():
        fields = line.strip().split(None, 1)
        if len(fields) != 2 or int(fields[0]) == current:
            continue
        if any(fragment in fields[1] for fragment in FORBIDDEN):
            return False
    return True


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OFG_T0_VALIDATION_OUTPUT_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    artifacts = lock.get("artifacts", {})
    hashes_exact = True
    for row in artifacts.values():
        path = ROOT / row["path"]
        # Progress is append-only and is deliberately updated after each task.
        if row["path"] == "C3G_PROGRESS.md":
            hashes_exact = hashes_exact and path.is_file()
        else:
            hashes_exact = hashes_exact and path.is_file() and sha256_file(path) == row["sha256"]
    checks = {
        "lock_status_pass": lock.get("status") == "OFG_T0_AUTHORITY_LOCK_PASS_T1_AUTHORIZED",
        "all_lock_checks_pass": bool(lock.get("checks")) and all(lock["checks"].values()),
        "artifact_hashes_exact": hashes_exact,
        "b3_paused_exact": lock.get("state", {}).get("b3") == "PAUSED_SECONDARY_AUDIT_NO_FORMAL_EXECUTION",
        "b3_formal_zero": lock.get("state", {}).get("b3_formal") == "0_OF_1296",
        "oeta_formal_frozen_zero": lock.get("state", {}).get("oeta_formal") == "FROZEN_PENDING_OPPORTUNITY_GATE_0_OF_1008",
        "estimand_case_control_not_population": lock.get("estimand_clarification", {}).get("natural_task_success_rate_estimand") is False,
        "formal_not_authorized": lock.get("b3_formal_authorized") is False and lock.get("oeta_formal_authorized") is False,
        "zero_new_runtime_counters": all(
            lock.get("counter_snapshot", {}).get(key) == 0
            for key in ("simulator_resets", "env_steps", "provider_requests", "candidate_executions", "outcome_reads", "formal_branches")
        ),
        "automatic_retry_false": lock.get("counter_snapshot", {}).get("automatic_retry") is False,
        "no_forbidden_runner_live": no_relevant_process(),
        "t1_authorized": lock.get("t1_authorized") is True,
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_ofg_r1_t0_authority_lock_independent_validation_v1",
        "status": "OFG_T0_AUTHORITY_LOCK_INDEPENDENT_VALIDATION_PASS_T1_AUTHORIZED"
        if passed == len(checks)
        else "OFG_T0_AUTHORITY_LOCK_INDEPENDENT_VALIDATION_FAIL_CLOSED",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_lock_script": False,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "outcome_reads": 0,
        "formal_branches": 0,
    }
    atomic_json(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
