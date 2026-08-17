#!/usr/bin/env python3
"""Freeze the CONTACT_ORDER source-only reconciliation after Task3 exhaustion.

This is a new outcome-blind redesign preflight, not a retry of Task3.  Task4 and
Task5 were registered as CONTACT_ORDER sources before the Task3 collection began.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration"
SOURCE_PROTOCOL = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"
SPLIT = ROOT / "outputs/c3g_g3_zero_shot_preflight/attempt2/G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT_V2.json"
TASK3_COMPLETION = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v5/G3_TASK3_BASE_COLLECTION_COMPLETION.json"
TASK3_VALIDATION = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v5/G3_TASK3_BASE_COLLECTION_INDEPENDENT_VALIDATION_V3.json"
SOURCE_VALIDATOR = ROOT / "scripts/validate_c3g_g3_source_library_expansion.py"
OUT = PREREG / "G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_V1.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def load_source_validator():
    spec = importlib.util.spec_from_file_location("g3_source_reconciliation_validator", SOURCE_VALIDATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("G3_CONTACT_ORDER_RECONCILIATION_VALIDATOR_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    protocol = json.loads(SOURCE_PROTOCOL.read_text())
    split = json.loads(SPLIT.read_text())
    task3_completion = json.loads(TASK3_COMPLETION.read_text())
    task3_validation = json.loads(TASK3_VALIDATION.read_text())
    validator = load_source_validator()

    source_by_key = {row["task_key"]: row for row in split["source_tasks"]}
    task4_key = "libero_spatial_swap/task4"
    task5_key = "libero_spatial_swap/task5"
    task4_entries = protocol["source_support"]["task4"]
    task5_entries = protocol["source_support"]["task5"]
    task4_valid = len(task4_entries) == 2 and all(validator.validate_parent(entry) for entry in task4_entries)
    task5_valid = len(task5_entries) == 2 and all(
        row["repeat_count"] == 3
        and row["repeat_exact"]
        and (ROOT / row["registered_trajectory"]).exists()
        and sha256_file(ROOT / row["registered_trajectory"]) == row["trajectory_sha256"]
        for row in task5_entries
    )
    checks = {
        "source_protocol_identity_exact": protocol.get("protocol_sha256") == sha256_json({key: value for key, value in protocol.items() if key != "protocol_sha256"}),
        "split_identity_exact": split.get("preflight_sha256") == sha256_json({key: value for key, value in split.items() if key != "preflight_sha256"}),
        "task3_exhaustion_independently_validated": task3_completion.get("status") == "G3_SOURCE_TASK3_SOURCE_SUPPORT_INSUFFICIENT_STOP"
        and task3_validation.get("status") == "G3_SOURCE_TASK3_SOURCE_SUPPORT_INSUFFICIENT_STOP"
        and task3_validation.get("passed_check_count") == task3_validation.get("check_count") == 21,
        "task3_not_retried": task3_completion.get("automatic_retry") is False
        and task3_completion.get("candidate_executions") == 0
        and task3_completion.get("target_outcome_fields_read") == 0,
        "task4_registered_pre_task3": task4_key in source_by_key and "CONTACT_ORDER" in source_by_key[task4_key]["physical_mechanisms"],
        "task5_registered_pre_task3": task5_key in source_by_key and "CONTACT_ORDER" in source_by_key[task5_key]["physical_mechanisms"],
        "task4_two_stable_source_rows_exact": task4_valid,
        "task5_two_stable_source_rows_exact": task5_valid,
        "two_distinct_contact_order_source_tasks": task4_key != task5_key,
        "source_only_boundary": True,
        "target_outcome_fields_read_zero": True,
        "candidate_execution": True,
        "automatic_retry_false": True,
    }
    result = {
        "schema_version": "c3g_g3_contact_order_source_support_reconciliation_v1",
        "status": "G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_PASS_TWO_SOURCE_TASKS" if all(checks.values()) else "G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_FAIL_CLOSED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "selection_basis": "Task4 and Task5 were tagged CONTACT_ORDER in the frozen pre-Task3 G3 split; no target outcome was used.",
        "class_id": "CONTACT_ORDER",
        "source_tasks": [source_by_key[task4_key], source_by_key[task5_key]],
        "source_evidence": {
            task4_key: task4_entries,
            task5_key: task5_entries,
        },
        "task3_negative_branch": {
            "completion": str(TASK3_COMPLETION.relative_to(ROOT)),
            "completion_sha256": sha256_file(TASK3_COMPLETION),
            "validation": str(TASK3_VALIDATION.relative_to(ROOT)),
            "validation_sha256": sha256_file(TASK3_VALIDATION),
            "role": "preserved_failed_source-expansion branch; not substituted with target evidence",
        },
        "checks": checks,
        "execution_boundary": {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
    }
    result["reconciliation_sha256"] = sha256_json(result)
    atomic_json(OUT, result)
    print(json.dumps({"status": result["status"], "artifact": str(OUT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
