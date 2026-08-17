#!/usr/bin/env python3
"""Independent A7 validator; deliberately does not import the A7 runner."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S3 = P1 / "p1_s3_s6_execution_v1"
OUT = P1 / "p1_r6r2_s4_s6_class11_repair_v1"
INVENTORY = S3 / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
ROWS = OUT / "P1_R6R2_S4_S6_A7_54_PARENT_PREFLIGHT_ROWS.jsonl"
REPORT = OUT / "P1_R6R2_S4_S6_A7_54_PARENT_PREFLIGHT.json"
FAILURE = OUT / "P1_R6R2_S4_S6_A7_54_PARENT_PREFLIGHT_FAILURE_LOCK.json"
OUTPUT = OUT / "P1_R6R2_S4_S6_A7_INDEPENDENT_VALIDATION.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_R6R2_A7_VALIDATION_NOT_FRESH")
    inventory = jsonl(INVENTORY)
    inventory_by = {row["formal_parent_id"]: row for row in inventory}
    rows = jsonl(ROWS)
    report = load(REPORT)
    expected_ids = [f"P1S3P-{index:03d}" for index in range(54)]
    checks = {
        "report_status_and_self_hash_exact": report["status"]
        == "P1_R6R2_S4_S6_A7_54_OF_54_FORMAL_PATH_PASS"
        and report["report_sha256"]
        == sha256_json(
            {key: value for key, value in report.items() if key != "report_sha256"}
        ),
        "rows_hash_and_count_exact": len(rows) == 54
        and report["source_sha256"]["rows"] == sha256_file(ROWS),
        "coordinates_unique_and_complete": len(inventory_by) == 54
        and [row["formal_parent_id"] for row in rows] == expected_ids,
        "row_self_hashes_exact": all(
            row["row_sha256"]
            == sha256_json(
                {key: value for key, value in row.items() if key != "row_sha256"}
            )
            for row in rows
        ),
        "closure_203_identity_exact": all(
            row["checks"]["closure_203_fields_exact"]
            and row["restored_closure_sha256"]
            == inventory_by[row["formal_parent_id"]]["parent_state_closure_sha256"]
            and inventory_by[row["formal_parent_id"]]["closure_field_count"] == 203
            for row in rows
        ),
        "observation_identity_exact": all(
            row["checks"]["observation_exact"]
            and row["restored_observation_sha256"]
            == inventory_by[row["formal_parent_id"]]["parent_observation_sha256"]
            for row in rows
        ),
        "contact_identity_exact": all(
            row["checks"]["contacts_exact"]
            and row["restored_contact_classes"]
            == inventory_by[row["formal_parent_id"]]["baseline_contact_classes"]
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
        and report["outcome_reads"] == 0
        and all(
            row["simulator_reset"] == 1
            and row["env_step"] == 0
            and row["provider_request"] == 0
            and row["candidate_execution"] == 0
            and row["outcome_read"] == 0
            for row in rows
        ),
        "automatic_retry_false": report["automatic_retry"] is False,
        "no_failure_lock": not FAILURE.exists(),
        "source_identity_exact": report["source_sha256"]["inventory"]
        == sha256_file(INVENTORY)
        and report["source_sha256"]["libero_state"]
        == sha256_file(ROOT / "c3g/sim/libero_state.py")
        and report["source_sha256"]["parent_adapter"]
        == sha256_file(ROOT / "c3g/experiments/c3g_p1_s3_parent.py"),
    }
    value = {
        "schema_version": "c3g_p1_r6r2_s4_s6_a7_independent_validation_v1",
        "status": (
            "P1_R6R2_S4_S6_A7_INDEPENDENT_VALIDATION_PASS"
            if all(checks.values())
            else "P1_R6R2_S4_S6_A7_INDEPENDENT_VALIDATION_FAIL"
        ),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "parents": 54,
        "source_sha256": {
            "inventory": sha256_file(INVENTORY),
            "rows": sha256_file(ROWS),
            "report": sha256_file(REPORT),
            "validator": sha256_file(Path(__file__)),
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
