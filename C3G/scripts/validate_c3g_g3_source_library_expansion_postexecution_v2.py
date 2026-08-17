#!/usr/bin/env python3
"""Read-only post-execution identity validation for the consumed G3 source preflight.

The original preflight validator intentionally requires a fresh execution root.
After G3-A consumes that root, re-running it must fail closed.  This version does
not reinterpret that failure as scientific evidence.  It validates the immutable
pre-execution boundary recorded in V5 T0 and the source-library identities.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration"
PROTOCOL = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"
AUTHORIZATION = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_AUTHORIZATION.json"
ORIGINAL_VALIDATION = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_INDEPENDENT_VALIDATION.json"
OUT = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_POSTEXECUTION_IDENTITY_VALIDATION_V2.json"
V5_T0 = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v5/G3_TASK3_BASE_COLLECTION_T0.json"
V5_COMPLETION = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v5/G3_TASK3_BASE_COLLECTION_COMPLETION.json"
V5_VALIDATION = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v5/G3_TASK3_BASE_COLLECTION_INDEPENDENT_VALIDATION_V3.json"
ORIGINAL_VALIDATOR = ROOT / "scripts/validate_c3g_g3_source_library_expansion.py"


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


def load_original_validator():
    spec = importlib.util.spec_from_file_location("g3_source_preflight_validator", ORIGINAL_VALIDATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("G3_SOURCE_POSTEXEC_V2_VALIDATOR_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    protocol = json.loads(PROTOCOL.read_text())
    authorization = json.loads(AUTHORIZATION.read_text())
    prior = json.loads(ORIGINAL_VALIDATION.read_text())
    t0 = json.loads(V5_T0.read_text())
    completion = json.loads(V5_COMPLETION.read_text())
    v5_validation = json.loads(V5_VALIDATION.read_text())
    original_validator = load_original_validator()

    task2_ok = len(protocol["source_support"]["task2"]) == 2 and all(
        original_validator.validate_parent(entry) for entry in protocol["source_support"]["task2"]
    )
    task4_ok = len(protocol["source_support"]["task4"]) == 2 and all(
        original_validator.validate_parent(entry) for entry in protocol["source_support"]["task4"]
    )
    task5_ok = len(protocol["source_support"]["task5"]) == 2 and all(
        row["repeat_count"] == 3
        and row["repeat_exact"]
        and (ROOT / row["registered_trajectory"]).exists()
        and sha256_file(ROOT / row["registered_trajectory"]) == row["trajectory_sha256"]
        for row in protocol["source_support"]["task5"]
    )
    prior_checks = prior.get("checks", {})
    checks = {
        "protocol_status_pass": protocol.get("status") == "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL_PASS_TASK3_BASE_COLLECTION_READY",
        "protocol_self_hash_exact": protocol.get("protocol_sha256") == sha256_json({key: value for key, value in protocol.items() if key != "protocol_sha256"}),
        "authorization_status_once": authorization.get("status") == "G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_AUTHORIZED_ONCE",
        "authorization_self_hash_exact": authorization.get("authorization_sha256") == sha256_json({key: value for key, value in authorization.items() if key != "authorization_sha256"}),
        "authorization_protocol_hash_exact": authorization.get("protocol_sha256") == sha256_file(PROTOCOL),
        "runner_and_validator_hashes_exact": sha256_file(ROOT / protocol["runner"]["path"]) == protocol["runner"]["sha256"] == authorization.get("runner_sha256")
        and sha256_file(ROOT / protocol["validator"]["path"]) == protocol["validator"]["sha256"] == authorization.get("validator_sha256"),
        "task2_source_identity_exact": task2_ok,
        "task4_source_identity_exact": task4_ok,
        "task5_source_identity_exact": task5_ok,
        "t0_records_preexecution_validation_pass": t0.get("status") == "G3_SOURCE_TASK3_BASE_COLLECTION_READY"
        and t0.get("provider_requests") == 3,
        "t0_records_boundary_closed": t0.get("simulator_resets") == 0
        and t0.get("candidate_executions") == 0
        and t0.get("candidate_outcome_reads") == 0
        and t0.get("target_outcome_fields_read") == 0
        and t0.get("automatic_retry") is False,
        "v5_terminal_identity_validation_pass": v5_validation.get("passed_check_count") == v5_validation.get("check_count") == 21,
        "v5_completion_boundary_closed": completion.get("candidate_executions") == 0
        and completion.get("candidate_outcome_reads") == 0
        and completion.get("target_outcome_fields_read") == 0
        and completion.get("automatic_retry") is False,
        "original_validator_failure_explained": prior.get("status") == "FAIL_CLOSED"
        and prior_checks.get("execution_root_fresh") is False
        and all(value is True for key, value in prior_checks.items() if key != "execution_root_fresh"),
    }
    result = {
        "schema_version": "c3g_g3_source_library_expansion_postexecution_identity_validation_v2",
        "status": "PASS_POSTEXECUTION_IDENTITY_EVIDENCE" if all(checks.values()) else "FAIL_CLOSED",
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "passed_check_count": sum(bool(value) for value in checks.values()),
        "check_count": len(checks),
        "preserved_original_validator": str(ORIGINAL_VALIDATION.relative_to(ROOT)),
        "execution_boundary": {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
    }
    atomic_json(OUT, result)
    print(json.dumps({"status": result["status"], "artifact": str(OUT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
