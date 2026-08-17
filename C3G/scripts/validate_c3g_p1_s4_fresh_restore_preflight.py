#!/usr/bin/env python3
"""Independent offline validation of the 54-parent fresh-restore preflight."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s3_s6_execution_v1"
INVENTORY = OUT / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
ROWS = OUT / "P1_S4_FRESH_RESTORE_PREFLIGHT_ROWS.jsonl"
REPORT = OUT / "P1_S4_FRESH_RESTORE_PREFLIGHT.json"
FAILURE = OUT / "P1_S4_FRESH_RESTORE_PREFLIGHT_FAILURE_LOCK.json"
OUTPUT = OUT / "P1_S4_FRESH_RESTORE_PREFLIGHT_INDEPENDENT_VALIDATION.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_S4_FRESH_RESTORE_VALIDATION_NOT_FRESH")
    inventory = jsonl(INVENTORY)
    inventory_by = {row["formal_parent_id"]: row for row in inventory}
    rows = jsonl(ROWS)
    report = load(REPORT)
    expected_ids = [f"P1S3P-{index:03d}" for index in range(54)]
    checks = {
        "report_self_hash_and_status": report["status"]
        == "P1_S4_FRESH_RESTORE_54_OF_54_PASS"
        and report["report_sha256"]
        == sha256_json(
            {
                key: value
                for key, value in report.items()
                if key != "report_sha256"
            }
        ),
        "rows_hash_and_count_exact": len(rows) == 54
        and report["source_sha256"]["rows"] == sha256_file(ROWS),
        "parent_ids_exact": [row["formal_parent_id"] for row in rows]
        == expected_ids,
        "row_self_hashes_exact": all(
            row["row_sha256"]
            == sha256_json(
                {key: value for key, value in row.items() if key != "row_sha256"}
            )
            for row in rows
        ),
        "closure_identity_exact": all(
            row["restored_closure_sha256"]
            == inventory_by[row["formal_parent_id"]]["parent_state_closure_sha256"]
            and row["checks"]["closure_exact"]
            for row in rows
        ),
        "observation_identity_exact": all(
            row["restored_observation_sha256"]
            == inventory_by[row["formal_parent_id"]]["parent_observation_sha256"]
            and row["checks"]["observation_exact"]
            for row in rows
        ),
        "contact_identity_exact": all(
            row["restored_contact_classes"]
            == inventory_by[row["formal_parent_id"]]["baseline_contact_classes"]
            and row["checks"]["contacts_exact"]
            for row in rows
        ),
        "timestep_and_terminal_exact": all(
            row["checks"]["environment_timestep_exact"]
            and row["checks"]["not_terminal"]
            for row in rows
        ),
        "execution_boundary_exact": report["simulator_resets"] == 54
        and report["env_steps"] == 0
        and report["provider_requests"] == 0
        and report["candidate_executions"] == 0
        and report["candidate_outcome_reads"] == 0
        and all(
            row["simulator_reset"] == 1
            and row["env_step"] == 0
            and row["provider_request"] == 0
            and row["candidate_execution"] == 0
            and row["candidate_outcome_read"] == 0
            for row in rows
        ),
        "automatic_retry_false": report["automatic_retry"] is False,
        "no_preflight_failure_lock": not FAILURE.exists(),
    }
    value = {
        "schema_version": "c3g_p1_s4_fresh_restore_independent_validation_v1",
        "status": "P1_S4_FRESH_RESTORE_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_S4_FRESH_RESTORE_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "parents": 54,
        "source_sha256": {
            "inventory": sha256_file(INVENTORY),
            "rows": sha256_file(ROWS),
            "report": sha256_file(REPORT),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    with tempfile.NamedTemporaryFile("w", dir=OUT, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(OUTPUT)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
