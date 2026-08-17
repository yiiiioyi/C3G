#!/usr/bin/env python3
"""Independently validate the Attempt 2 baseline-contact repair protocol."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PROTOCOL = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json"
OUTPUT = P1 / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_VALIDATION_NOT_FRESH")
    value = json.loads(PROTOCOL.read_text())
    source_paths = {
        "attempt1_failure_lock": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_LOCK.json",
        "attempt1_failure_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json",
        "original_dynamic_protocol": P1
        / "p1_t4_execution"
        / "p1_t4_all_fail_mechanism_diagnosis_v1"
        / "P1_T4_DYNAMIC_STABILITY_REPAIR_PROTOCOL.json",
    }
    repair = value["baseline_contact_repair"]
    unchanged = value["unchanged_contract"]
    checks = {
        "self_hash": sha256_json(
            {key: item for key, item in value.items() if key != "protocol_sha256"}
        )
        == value["protocol_sha256"],
        "sources_exact": value["source_sha256"]
        == {name: sha256_file(path) for name, path in source_paths.items()},
        "attempt_separation": value["attempt_identity"]["attempt"] == 2
        and value["attempt_identity"]["attempt1_preserved"]
        and value["attempt_identity"]["attempt1_formal_result_void"]
        and value["attempt_identity"]["attempt2_output"]
        == "p1_t4_dynamic_stability_preflight_attempt_2"
        and not value["attempt_identity"]["automatic_retry"],
        "workload_unchanged": unchanged["parent_count"] == 18
        and unchanged["branches_per_parent"] == 3
        and unchanged["passive_hold_steps"] == 60
        and unchanged["environment_action"]
        == [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0],
        "baseline_before_action": "before any 60-step" in repair["capture_time"],
        "semantic_set_difference": repair["allowed_classes"].startswith("exact set")
        and "minus allowed_classes" in repair["per_step_new_classes"],
        "support_gate_preserved": "must remain present every step"
        in repair["bowl_ramekin_support_gate_unchanged"],
        "outcome_firewall": value["outcome_firewall"]
        == {
            "baseline_uses_base_outcome": False,
            "baseline_uses_candidate_outcome": False,
            "baseline_uses_generator_outcome": False,
            "baseline_uses_only_parent_state_contacts": True,
            "range_or_parent_change": False,
            "K_or_fraction_change": False,
        },
        "fixtures_complete": all(value["required_unit_fixtures"].values()),
        "execution_not_authorized": value["authorization"][
            "repair_and_t0_authorized"
        ]
        and not value["authorization"]["attempt2_simulator_execution_authorized"],
        "attempt2_output_absent": not (
            P1 / value["attempt_identity"]["attempt2_output"]
        ).exists(),
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_dynamic_stability_gate_repair_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2-P-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_execution": 0,
    }
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
