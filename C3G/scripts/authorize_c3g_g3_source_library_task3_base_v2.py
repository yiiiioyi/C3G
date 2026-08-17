#!/usr/bin/env python3
"""Publish the one-time V2 import-path recovery authorization."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration"
PROTOCOL = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"
V1_AUTHORIZATION = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_AUTHORIZATION.json"
V1_VALIDATION = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_INDEPENDENT_VALIDATION.json"
V1_RUNNER = ROOT / "scripts/run_c3g_g3_source_library_task3_base.py"
V2_RUNNER = ROOT / "scripts/run_c3g_g3_source_library_task3_base_v2.py"
V2_VALIDATOR = ROOT / "scripts/validate_c3g_g3_source_library_task3_base_v2.py"
V1_FAILURE = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v1/G3_TASK3_BASE_COLLECTION_FAILURE.json"
V2_ROOT = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v2"
OUT = PREREG / "G3_SOURCE_LIBRARY_TASK3_BASE_V2_AUTHORIZATION.json"

EXPECTED = {
    "protocol": "f4cca33b8fdeebae8746945f23a3022026018ad1ef849594f4a5c543386d3b6f",
    "v1_authorization": "7142f80a6455130fc98062850119704a37db32fc5eba3316ccbbc8631c91a117",
    "v1_validation": "625bfbb6552aeeea1f68acfb857a076dd3d4a0825487911457f4ee72d086a838",
    "v1_runner": "7bf7e4b982b923c7820fce14b1cc17a7d0202b1a6c32ca0f581ccb745b8f4b0b",
    "v1_failure": "851a50e40e8fa2623e3ba098bf361b9a512e7764e68240e446a4fae46a5a8c61",
}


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


def main() -> int:
    protocol = json.loads(PROTOCOL.read_text())
    v1_authorization = json.loads(V1_AUTHORIZATION.read_text())
    v1_validation = json.loads(V1_VALIDATION.read_text())
    v1_failure = json.loads(V1_FAILURE.read_text())
    checks = {
        "protocol_unchanged": sha256_file(PROTOCOL) == EXPECTED["protocol"],
        "v1_authorization_unchanged": sha256_file(V1_AUTHORIZATION) == EXPECTED["v1_authorization"],
        "v1_validation_unchanged": sha256_file(V1_VALIDATION) == EXPECTED["v1_validation"],
        "v1_runner_unchanged": sha256_file(V1_RUNNER) == EXPECTED["v1_runner"],
        "v1_failure_preserved": sha256_file(V1_FAILURE) == EXPECTED["v1_failure"],
        "v1_failure_before_protocol_or_runtime": v1_failure.get("failure_boundary") == "python_import_before_protocol_read_provider_health_simulator_start_or_rollouts",
        "protocol_status_pass": protocol.get("status") == "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL_PASS_TASK3_BASE_COLLECTION_READY",
        "v1_validation_pass": v1_validation.get("status") == "PASS_TASK3_BASE_COLLECTION_READY",
        "v2_root_fresh": not V2_ROOT.exists(),
        "candidate_forbidden": v1_authorization.get("candidate_execution_authorized") is False and v1_authorization.get("candidate_outcome_read_authorized") is False,
        "target_outcomes_forbidden": v1_authorization.get("target_outcome_read_authorized") is False,
        "automatic_retry_false": v1_authorization.get("automatic_retry") is False,
    }
    result = {
        "schema_version": "c3g_g3_source_library_task3_base_v2_authorization_v1",
        "status": "G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_AUTHORIZED_ONCE" if all(checks.values()) else "G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_NOT_AUTHORIZED",
        "recovery_status": "G3_SOURCE_LIBRARY_TASK3_BASE_V2_IMPORT_RECOVERY_AUTHORIZED_ONCE" if all(checks.values()) else "G3_SOURCE_LIBRARY_TASK3_BASE_V2_NOT_AUTHORIZED",
        "authorized_at_utc": datetime.now(timezone.utc).isoformat(),
        "recovery_scope": "insert repository root into sys.path before loading the byte-exact V1 runner; rebind outputs to fresh V2 root only",
        "protocol": str(PROTOCOL.relative_to(ROOT)),
        "protocol_sha256": sha256_file(PROTOCOL),
        "runner": str(V1_RUNNER.relative_to(ROOT)),
        "runner_sha256": sha256_file(V1_RUNNER),
        "recovery_runner": str(V2_RUNNER.relative_to(ROOT)),
        "recovery_runner_sha256": sha256_file(V2_RUNNER),
        "validator": str((ROOT / v1_authorization["validator"]).relative_to(ROOT)),
        "validator_sha256": v1_authorization["validator_sha256"],
        "recovery_validator": str(V2_VALIDATOR.relative_to(ROOT)),
        "recovery_validator_sha256": sha256_file(V2_VALIDATOR),
        "output_root": str(V2_ROOT.relative_to(ROOT)),
        "v1_failure": str(V1_FAILURE.relative_to(ROOT)),
        "v1_failure_sha256": sha256_file(V1_FAILURE),
        "candidate_execution_authorized": False,
        "candidate_outcome_read_authorized": False,
        "target_outcome_read_authorized": False,
        "automatic_retry": False,
        "task3_max_rows": v1_authorization["task3_max_rows"],
        "task3_repeats_per_parent": v1_authorization["task3_repeats_per_parent"],
        "stop_after_stable_successes": v1_authorization["stop_after_stable_successes"],
        "checks": checks,
    }
    result["authorization_sha256"] = sha256_json(result)
    atomic_json(OUT, result)
    print(json.dumps({"status": result["recovery_status"], "artifact": str(OUT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
