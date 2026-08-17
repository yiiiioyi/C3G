#!/usr/bin/env python3
"""Compile the offline BT0 gate and register the privileged-claim downgrade."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt0_evidence_lock"
TARGET = OUT / "BT0_GATE_CLAIM_DOWNGRADE.json"

ARTIFACTS = {
    "s1_audit": "BT0_PRIVILEGED_DEPENDENCY_AUDIT.json",
    "s1_validation": "BT0_PRIVILEGED_DEPENDENCY_INDEPENDENT_VALIDATION.json",
    "s2_audit": "BT0_PROSPECTIVE_STATISTICS.json",
    "s2_validation": "BT0_PROSPECTIVE_STATISTICS_INDEPENDENT_VALIDATION.json",
    "s3_audit": "BT0_REALIZED_SEMANTICS_AND_KEFF.json",
    "s3_validation": "BT0_REALIZED_SEMANTICS_AND_KEFF_INDEPENDENT_VALIDATION.json",
    "s4_audit": "BT0_SOURCE_SUPPORT_MATRIX.json",
    "s4_validation": "BT0_SOURCE_SUPPORT_MATRIX_INDEPENDENT_VALIDATION.json",
    "s5_audit": "BT0_M2_HANDOFF_TRAJECTORY_DIVERGENCE.json",
    "s5_validation": "BT0_M2_HANDOFF_TRAJECTORY_DIVERGENCE_INDEPENDENT_VALIDATION.json",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load(name: str) -> dict:
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def main() -> None:
    if TARGET.exists():
        raise RuntimeError(f"refusing to overwrite existing artifact: {TARGET}")
    files = {label: {"path": name, "sha256": sha256_file(OUT / name)} for label, name in ARTIFACTS.items()}
    s1 = load(ARTIFACTS["s1_audit"])
    s2 = load(ARTIFACTS["s2_audit"])
    s3 = load(ARTIFACTS["s3_audit"])
    s4 = load(ARTIFACTS["s4_audit"])
    s5 = load(ARTIFACTS["s5_audit"])
    validators = [load(ARTIFACTS[key]) for key in ("s1_validation", "s2_validation", "s3_validation", "s4_validation", "s5_validation")]
    all_validators_pass = all(item.get("status") == "PASS" for item in validators)
    all_main_statuses_valid = (
        s1.get("status") == "PASS_PRIVILEGED_DEPENDENCY_CONFIRMED"
        and s1.get("classification") == "PRIVILEGED_DEVELOPMENT_UPPER_BOUND"
        and s2.get("status") == "PASS_READ_ONLY_RECOMPUTATION"
        and s3.get("status") == "PASS_CORRECTED_TOLERANCE_AWARE_REPORT"
        and s4.get("status") == "PASS_OUTCOME_BLIND_SUPPORT_MATRIX"
        and s5.get("status") == "M2_INSUFFICIENT_COMMON_STATE_SCHEMA_FAIL_CLOSED"
    )
    gate = {
        "schema_version": "c3g_bt0_gate_claim_downgrade_v1",
        "status": "BT0_COMPLETE_WITH_PRIVILEGED_CLAIM_DOWNGRADE" if all_validators_pass and all_main_statuses_valid else "BT0_GATE_FAIL_CLOSED",
        "artifact_inventory": files,
        "checks": {
            "all_independent_validators_pass": all_validators_pass,
            "all_main_statuses_valid": all_main_statuses_valid,
            "privileged_dependency_confirmed": s1.get("classification") == "PRIVILEGED_DEVELOPMENT_UPPER_BOUND",
            "source_task_count": s4.get("source_task_count"),
            "generalized_class_count": s4.get("generalized_class_count"),
            "m2_distance_not_claimed": s5.get("distance_analysis_performed") is False,
        },
        "claim_downgrade": {
            "s4_recovery_claim": "PRIVILEGED_DEVELOPMENT_UPPER_BOUND_ONLY",
            "observation_only_or_deployable_claim": "UNSUPPORTED",
            "cross_task_zero_shot_generator": "UNSUPPORTED_PENDING_G3_HELD_OUTCOME",
            "source_trajectory_convergence": "UNMEASURABLE_FAIL_CLOSED",
            "oracle_at_k": "OPPORTUNITY_UPPER_BOUND_ONLY",
        },
        "release_scope": {
            "bt1_task3_source_collection": "DEVELOPMENT_ONLY_AFTER_BT1_S1_SMOKE_PREFLIGHT",
            "bt1_candidate_execution": False,
            "bt1_target_outcome_read": False,
            "g3_candidate_execution": False,
            "b3_formal": False,
            "oeta_formal": False,
            "new_selector": False,
            "non_privileged_comparison_required_before_deployable_claim": True,
        },
        "authorization_issued": False,
        "execution_counters": {
            "simulator_started": 0,
            "provider_requests": 0,
            "outcome_fields_read": 0,
            "candidate_executions": 0,
            "automatic_retry": False,
            "protocol_modified": False,
        },
    }
    payload = json.dumps(gate, sort_keys=True, separators=(",", ":"))
    gate["gate_sha256"] = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(gate, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": gate["status"], "validators_pass": all_validators_pass, "authorization_issued": False}, sort_keys=True))
    if gate["status"] != "BT0_COMPLETE_WITH_PRIVILEGED_CLAIM_DOWNGRADE":
        raise RuntimeError("BT0 gate failed closed")


if __name__ == "__main__":
    main()
