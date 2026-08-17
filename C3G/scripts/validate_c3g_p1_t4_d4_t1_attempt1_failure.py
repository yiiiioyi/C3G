#!/usr/bin/env python3
"""Independently validate the D4 T1 Attempt 1 failure lock."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
LOCK = P1 / "P1_T4_D4_T1_ATTEMPT1_FAILURE_LOCK.json"
OUTPUT = P1 / "P1_T4_D4_T1_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T1_ATTEMPT1_FAILURE_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    original = P1 / lock["root_cause"]["selected_inventory"]
    repaired = P1 / lock["root_cause"]["required_inventory"]
    original_p3 = {row["pilot_parent_id"]: row for row in rows(original)}["P1P-03"]
    repaired_p3 = {row["pilot_parent_id"]: row for row in rows(repaired)}["P1P-03"]
    log = P1 / "P1_T4_D4_T1_LAUNCH.log"
    log_text = log.read_text()
    failed_temp = (
        P1 / "p1_t4_d4_range_map_v1" / "parents" / ".P1P-03.d4-t1.tmp"
    )
    checks = {
        "self_hash": sha256_json(
            {key: value for key, value in lock.items() if key != "lock_sha256"}
        )
        == lock["lock_sha256"],
        "inventory_mismatch": original.name != repaired.name
        and original_p3["magnitude_m"] == 0.02
        and repaired_p3["magnitude_m"] == 0.0075,
        "guard_failure_recorded": (
            "D4 T1 reconstructed parent identity drift: P1P-03" in log_text
        ),
        "no_passive_rows": not list(failed_temp.rglob("step_rows.jsonl")),
        "failed_material_preserved": failed_temp.is_dir() and log.is_file(),
        "zero_external_execution": lock["counters"]["env_steps"] == 0
        and lock["counters"]["provider_requests"] == 0
        and lock["counters"]["candidate_execution"] == 0
        and lock["counters"]["formal_k8_execution"] == 0,
        "no_automatic_retry": lock["counters"]["automatic_retries"] == 0
        and not lock["disposition"]["automatic_retry_allowed"],
        "fail_closed": not lock["disposition"]["t1_evidence_available"]
        and not lock["disposition"]["formal_k8_route_allowed"],
        "implementation_not_implicated": not lock["root_cause"][
            "perturbation_implementation_drift"
        ],
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_d4_t1_attempt1_failure_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T1-A1-F-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_execution": 0,
    }
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
