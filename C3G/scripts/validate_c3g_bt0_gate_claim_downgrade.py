#!/usr/bin/env python3
"""Independent validator for the offline BT0 claim-downgrade gate."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt0_evidence_lock"
GATE = OUT / "BT0_GATE_CLAIM_DOWNGRADE.json"
TARGET = OUT / "BT0_GATE_CLAIM_DOWNGRADE_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if TARGET.exists():
        raise RuntimeError(f"refusing to overwrite existing artifact: {TARGET}")
    gate = json.loads(GATE.read_text(encoding="utf-8"))
    checks = {
        "gate_status": gate.get("status") == "BT0_COMPLETE_WITH_PRIVILEGED_CLAIM_DOWNGRADE",
        "gate_self_hash": hashlib.sha256(json.dumps({k: v for k, v in gate.items() if k != "gate_sha256"}, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest() == gate.get("gate_sha256"),
        "all_validators_pass": gate.get("checks", {}).get("all_independent_validators_pass") is True,
        "privileged_classification": gate.get("claim_downgrade", {}).get("s4_recovery_claim") == "PRIVILEGED_DEVELOPMENT_UPPER_BOUND_ONLY",
        "observation_claim_blocked": gate.get("claim_downgrade", {}).get("observation_only_or_deployable_claim") == "UNSUPPORTED",
        "zero_shot_blocked": gate.get("claim_downgrade", {}).get("cross_task_zero_shot_generator") == "UNSUPPORTED_PENDING_G3_HELD_OUTCOME",
        "m2_fail_closed": gate.get("claim_downgrade", {}).get("source_trajectory_convergence") == "UNMEASURABLE_FAIL_CLOSED",
        "bt1_development_only": gate.get("release_scope", {}).get("bt1_task3_source_collection") == "DEVELOPMENT_ONLY_AFTER_BT1_S1_SMOKE_PREFLIGHT",
        "downstream_closed": all(gate.get("release_scope", {}).get(key) is False for key in ("bt1_candidate_execution", "bt1_target_outcome_read", "g3_candidate_execution", "b3_formal", "oeta_formal", "new_selector")),
        "nonpriv_required": gate.get("release_scope", {}).get("non_privileged_comparison_required_before_deployable_claim") is True,
        "no_authorization": gate.get("authorization_issued") is False,
        "execution_zero": gate.get("execution_counters") == {"simulator_started": 0, "provider_requests": 0, "outcome_fields_read": 0, "candidate_executions": 0, "automatic_retry": False, "protocol_modified": False},
        "artifact_files_exist": all((OUT / item["path"]).is_file() and sha256_file(OUT / item["path"]) == item["sha256"] for item in gate.get("artifact_inventory", {}).values()),
    }
    result = {
        "schema_version": "c3g_bt0_gate_claim_downgrade_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "gate_sha256": sha256_file(GATE),
        "validation_execution": {"simulator_started": 0, "provider_requests": 0, "outcome_fields_read": 0},
    }
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": result["status"], "checks": f"{result['checks_passed']}/{result['checks_total']}"}, sort_keys=True))
    if result["status"] != "PASS":
        raise RuntimeError("BT0 gate independent validation failed")


if __name__ == "__main__":
    main()
