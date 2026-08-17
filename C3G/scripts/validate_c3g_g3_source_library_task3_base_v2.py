#!/usr/bin/env python3
"""Independently validate the V2 task3 import-path recovery."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration"
AUTHORIZATION = PREREG / "G3_SOURCE_LIBRARY_TASK3_BASE_V2_AUTHORIZATION.json"
OUT = PREREG / "G3_SOURCE_LIBRARY_TASK3_BASE_V2_INDEPENDENT_VALIDATION.json"
V1_RUNNER = ROOT / "scripts/run_c3g_g3_source_library_task3_base.py"
V2_RUNNER = ROOT / "scripts/run_c3g_g3_source_library_task3_base_v2.py"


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


def import_v1_after_root_insertion() -> bool:
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("c3g_g3_source_task3_v1_import_probe", V1_RUNNER)
    if spec is None or spec.loader is None:
        return False
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return hasattr(module, "main") and module.OUT.name == "task3_base_collection_v1"


def main() -> int:
    authorization = json.loads(AUTHORIZATION.read_text())
    source = V2_RUNNER.read_text()
    checks = {
        "authorization_compatibility_status": authorization["status"] == "G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_AUTHORIZED_ONCE",
        "authorization_recovery_status_once": authorization["recovery_status"] == "G3_SOURCE_LIBRARY_TASK3_BASE_V2_IMPORT_RECOVERY_AUTHORIZED_ONCE",
        "authorization_self_hash_exact": authorization["authorization_sha256"] == sha256_json({key: value for key, value in authorization.items() if key != "authorization_sha256"}),
        "authorization_checks_pass": all(authorization["checks"].values()),
        "v1_runner_hash_exact": sha256_file(V1_RUNNER) == authorization["runner_sha256"] == "7bf7e4b982b923c7820fce14b1cc17a7d0202b1a6c32ca0f581ccb745b8f4b0b",
        "v2_runner_hash_exact": sha256_file(V2_RUNNER) == authorization["recovery_runner_sha256"],
        "v2_validator_hash_exact": sha256_file(Path(__file__)) == authorization["recovery_validator_sha256"],
        "exact_import_path_fix_present": source.count("sys.path.insert(0, str(ROOT))") == 1,
        "fresh_v2_root_binding_present": 'task3_base_collection_v2' in source and 'task3_base_collection_v1' not in source,
        "v1_module_imports_after_root_insertion": import_v1_after_root_insertion(),
        "protocol_hash_unchanged": sha256_file(ROOT / authorization["protocol"]) == authorization["protocol_sha256"] == "f4cca33b8fdeebae8746945f23a3022026018ad1ef849594f4a5c543386d3b6f",
        "v1_failure_preserved": sha256_file(ROOT / authorization["v1_failure"]) == authorization["v1_failure_sha256"] == "851a50e40e8fa2623e3ba098bf361b9a512e7764e68240e446a4fae46a5a8c61",
        "v2_root_fresh": not (ROOT / authorization["output_root"]).exists(),
        "scientific_boundaries_closed": authorization["candidate_execution_authorized"] is False and authorization["candidate_outcome_read_authorized"] is False and authorization["target_outcome_read_authorized"] is False,
        "automatic_retry_false": authorization["automatic_retry"] is False,
        "frozen_counts_unchanged": authorization["task3_max_rows"] == 30 and authorization["task3_repeats_per_parent"] == 2 and authorization["stop_after_stable_successes"] == 2,
    }
    status = "PASS_TASK3_BASE_V2_READY" if all(checks.values()) else "FAIL_CLOSED"
    result = {
        "schema_version": "c3g_g3_source_library_task3_base_v2_independent_validation_v1",
        "status": status,
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "authorization": str(AUTHORIZATION.relative_to(ROOT)),
        "authorization_file_sha256": sha256_file(AUTHORIZATION),
        "checks": checks,
        "passed_check_count": sum(checks.values()),
        "check_count": len(checks),
        "execution_boundary": {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
    }
    atomic_json(OUT, result)
    print(json.dumps({"status": status, "artifact": str(OUT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
