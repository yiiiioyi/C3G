#!/usr/bin/env python3
"""Independent validation of the S3 authorization and execution T0."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s3_s6_execution_v1"
AUTH = OUT / "P1_S3_S6_CONTINUOUS_EXECUTION_AUTHORIZATION.json"
T0 = OUT / "P1_S3_EXECUTION_T0.json"
OUTPUT = OUT / "P1_S3_EXECUTION_T0_INDEPENDENT_VALIDATION.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_S3_T0_VALIDATION_NOT_FRESH")
    auth = load(AUTH)
    t0 = load(T0)
    source_paths = {
        "s3_runner": ROOT / "scripts/run_c3g_p1_s3_parent_materialization.py",
        "s3_validator": ROOT / "scripts/validate_c3g_p1_s3_parents_independent.py",
        "parent_adapter": ROOT / "c3g/experiments/c3g_p1_s3_parent.py",
    }
    checks = {
        "continuous_authorization_exact": auth["status"]
        == "P1_S3_S6_CONTINUOUS_EXECUTION_AUTHORIZED"
        and auth["authorized_stages"] == ["S3", "S4", "S5", "S6"]
        and auth["authorization_sha256"]
        == sha256_json(
            {
                key: value
                for key, value in auth.items()
                if key != "authorization_sha256"
            }
        ),
        "s2_status_and_validation_locked": "s2_status" in auth["source_sha256"]
        and "s2_validation" in auth["source_sha256"],
        "workload_54_x_8_x_3": auth["formal_workload"]
        == {"parents": 54, "formal_k": 8, "repeats": 3, "branches": 1296},
        "s3_t0_self_hash_exact": t0["status"]
        == "P1_S3_PARENT_MATERIALIZATION_READY"
        and t0["t0_sha256"]
        == sha256_json({key: value for key, value in t0.items() if key != "t0_sha256"}),
        "runner_validator_adapter_hashes_exact": all(
            auth["source_sha256"][name] == sha256_file(path)
            and t0["source_sha256"][name] == sha256_file(path)
            for name, path in source_paths.items()
        ),
        "new_unique_identity_contract_exact": t0["identity_contract"][
            "new_seeded_init_required"
        ]
        and t0["identity_contract"]["geometry_unique_vs_r6"]
        and t0["identity_contract"]["geometry_unique_within_s3"]
        and not t0["identity_contract"]["calibration_or_locked_rows_allowed"],
        "replacement_outcome_blind_exact": t0["replacement_contract"][
            "same_cell_fixed_reserve_order_only"
        ]
        and t0["replacement_contract"]["physical_or_identity_invalidity_only"]
        and not t0["replacement_contract"]["outcome_based_replacement"],
        "passive_contract_3_x_60_exact": t0["passive_action"]
        == [0, 0, 0, 0, 0, 0, -1]
        and t0["passive_steps"] == 60
        and t0["repeats"] == 3,
        "physical_gates_complete": len(t0["physical_gates"]) == 9
        and t0["physical_gates"]["restore_hashes_exact"] is True
        and t0["physical_gates"]["three_repeat_sequence_hashes_exact"] is True,
        "all_preexecution_counters_zero": all(
            value == 0 for value in auth["counters_before_s3"].values()
        )
        and t0["candidate_execution"] == 0
        and t0["provider_requests"] == 0
        and t0["candidate_outcome_reads"] == 0,
        "automatic_retry_false": auth["automatic_retry"] is False
        and t0["automatic_retry"] is False,
        "s3_paths_fresh": not (OUT / "s3_parent_materialization").exists()
        and not (OUT / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl").exists()
        and not (OUT / "P1_S3_PARENT_MATERIALIZATION_REPORT.json").exists(),
    }
    value = {
        "schema_version": "c3g_p1_s3_t0_independent_validation_v1",
        "status": "P1_S3_EXECUTION_T0_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S3_EXECUTION_T0_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "source_sha256": {
            "authorization": sha256_file(AUTH),
            "t0": sha256_file(T0),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
