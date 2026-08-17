#!/usr/bin/env python3
"""Independently validate the G3 source-library expansion pre-registration."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"
AUTHORIZATION = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_SOURCE_LIBRARY_EXPANSION_AUTHORIZATION.json"
OUT = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_SOURCE_LIBRARY_EXPANSION_INDEPENDENT_VALIDATION.json"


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
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def record_for(parent_id: str) -> tuple[dict, Path]:
    for root in (ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_preflight_compatibility_v3", ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v8"):
        directory = root / "screened_parents" / parent_id
        if directory.exists():
            return json.loads((directory / "parent_screen_record.json").read_text()), directory
    raise FileNotFoundError(parent_id)


def validate_parent(entry: dict) -> bool:
    record, directory = record_for(entry["parent_id"])
    files = {
        path.name: sha256_file(path)
        for path in directory.iterdir()
        if path.is_file()
    }
    repeats = record.get("base_repeats", [])
    return (
        sha256_file(directory / "parent_screen_record.json") == entry["record_sha256"]
        and files == entry["files_sha256"]
        and record.get("base_classification") == "STABLE_SUCCESS"
        and record.get("candidate_execution") == 0
        and record.get("candidate_outcome_read") == 0
        and len(repeats) == 2
        and all(repeat.get("terminal_success") is True for repeat in repeats)
        and repeats[0].get("action_sequence_sha256") == repeats[1].get("action_sequence_sha256")
        and repeats[0].get("state_trajectory_sha256") == repeats[1].get("state_trajectory_sha256")
        and repeats[0].get("trajectory_file_sha256") == repeats[1].get("trajectory_file_sha256")
    )


def main() -> int:
    protocol = json.loads(PROTOCOL.read_text())
    authorization = json.loads(AUTHORIZATION.read_text())
    expected_protocol_hash = protocol["protocol_sha256"]
    recomputed_protocol_hash = sha256_json({key: value for key, value in protocol.items() if key != "protocol_sha256"})
    checks = {
        "protocol_status_pass": protocol["status"] == "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL_PASS_TASK3_BASE_COLLECTION_READY",
        "protocol_self_hash_exact": expected_protocol_hash == recomputed_protocol_hash,
        "authorization_status_once": authorization["status"] == "G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_AUTHORIZED_ONCE",
        "authorization_protocol_hash_exact": authorization["protocol_sha256"] == sha256_file(PROTOCOL),
        "authorization_self_hash_exact": authorization["authorization_sha256"] == sha256_json({key: value for key, value in authorization.items() if key != "authorization_sha256"}),
        "runner_hash_exact": sha256_file(ROOT / protocol["runner"]["path"]) == protocol["runner"]["sha256"] == authorization["runner_sha256"],
        "validator_hash_exact": sha256_file(ROOT / protocol["validator"]["path"]) == protocol["validator"]["sha256"] == authorization["validator_sha256"],
        "all_protocol_checks_pass": all(protocol["protocol_checks"].values()),
        "task2_entries_validate": len(protocol["source_support"]["task2"]) == 2 and all(validate_parent(entry) for entry in protocol["source_support"]["task2"]),
        "task4_entries_validate": len(protocol["source_support"]["task4"]) == 2 and all(validate_parent(entry) for entry in protocol["source_support"]["task4"]),
        "task5_rows_three_repeats": len(protocol["source_support"]["task5"]) == 2 and all(
            row["repeat_count"] == 3
            and row["repeat_exact"]
            and Path(ROOT / row["registered_trajectory"]).exists()
            and sha256_file(ROOT / row["registered_trajectory"]) == row["trajectory_sha256"]
            for row in protocol["source_support"]["task5"]
        ),
        "task3_order_exact": [row["screen_order_index"] for row in protocol["source_support"]["task3"]["fixed_order"]] == list(range(30)),
        "candidate_and_target_boundaries_closed": authorization["candidate_execution_authorized"] is False and authorization["candidate_outcome_read_authorized"] is False and authorization["target_outcome_read_authorized"] is False,
        "execution_root_fresh": not (ROOT / authorization["output_root"]).exists(),
    }
    status = "PASS_TASK3_BASE_COLLECTION_READY" if all(checks.values()) else "FAIL_CLOSED"
    result = {
        "schema_version": "c3g_g3_source_library_expansion_independent_validation_v1",
        "status": status,
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol": str(PROTOCOL.relative_to(ROOT)),
        "protocol_sha256": sha256_file(PROTOCOL),
        "authorization": str(AUTHORIZATION.relative_to(ROOT)),
        "authorization_sha256": sha256_file(AUTHORIZATION),
        "checks": checks,
        "passed_check_count": sum(checks.values()),
        "check_count": len(checks),
        "execution_boundary": {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
    }
    atomic_json(OUT, result)
    print(json.dumps({"status": status, "artifact": str(OUT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
