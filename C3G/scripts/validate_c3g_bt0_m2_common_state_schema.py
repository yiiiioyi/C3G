#!/usr/bin/env python3
"""Independent validator for the BT0-S5 common-state-schema audit."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt0_evidence_lock"
AUDIT = OUT / "BT0_M2_HANDOFF_TRAJECTORY_DIVERGENCE.json"
TARGET = OUT / "BT0_M2_HANDOFF_TRAJECTORY_DIVERGENCE_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if TARGET.exists():
        raise RuntimeError(f"refusing to overwrite existing artifact: {TARGET}")
    data = json.loads(AUDIT.read_text(encoding="utf-8"))
    f4 = data["inputs"]["f4_a1a"]
    f5 = data["inputs"]["f5"]
    b2 = data["inputs"]["b2"]
    checks = {
        "audit_status_fail_closed": data["status"] == "M2_INSUFFICIENT_COMMON_STATE_SCHEMA_FAIL_CLOSED",
        "f4_has_named_pose_arrays": f4["per_step_numeric_state_available"] and f4["registered_array_count"] == 6,
        "f5_has_no_numeric_trajectory": not f5["per_step_numeric_state_available"] and f5["numeric_trajectory_files"] == [],
        "b2_has_flattened_states_without_map": b2["flattened_states_present"] and not b2["trajectory_state_index_map_present"],
        "common_schema_false": data["common_named_per_step_state_schema"] is False,
        "distance_not_performed": data["distance_analysis_performed"] is False and data["distance_analysis_eligible"] is False,
        "missing_fields_nonempty": len(data["missing_fields"]) >= 3,
        "outcome_fields_zero": data["outcome_fields_read"] == 0,
        "simulator_provider_zero": data["simulator_started"] == 0 and data["provider_requests"] == 0,
        "no_retry_or_protocol_change": data["automatic_retry"] is False and data["protocol_modified"] is False,
        "candidate_zero": data["candidate_executions"] == 0,
    }
    result = {
        "schema_version": "c3g_bt0_m2_common_state_schema_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "audit_sha256": sha256_file(AUDIT),
        "validation_execution": {"simulator_started": 0, "provider_requests": 0, "outcome_fields_read": 0},
    }
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": result["status"], "checks": f"{result['checks_passed']}/{result['checks_total']}"}, sort_keys=True))
    if result["status"] != "PASS":
        raise RuntimeError("BT0-S5 independent validation failed")


if __name__ == "__main__":
    main()
