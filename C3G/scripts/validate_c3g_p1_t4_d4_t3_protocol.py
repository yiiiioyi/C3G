#!/usr/bin/env python3
"""Independent static validation of the D4 T3 bisection protocol."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PROTOCOL = P1 / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL.json"
OUTPUT = P1 / "P1_T4_D4_T3_BOUNDED_BISECTION_PROTOCOL_VALIDATION.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_D4_T3_PROTOCOL_VALIDATION_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    contract = protocol["bisection_contract"]
    checks = {
        "self_hash": sha256_json(
            {
                key: value
                for key, value in protocol.items()
                if key != "protocol_sha256"
            }
        )
        == protocol["protocol_sha256"],
        "passive_evidence_only": protocol["evidence_boundary"]["t2_passive_map_only"]
        and sum(
            value
            for key, value in protocol["evidence_boundary"].items()
            if key != "t2_passive_map_only"
        )
        == 0,
        "targets_exact": contract["targets"]
        == [
            {
                "source_parent_id": "P1P-02",
                "lower_bound_m": 0.0,
                "upper_bound_m": 0.0075,
            },
            {
                "source_parent_id": "P1P-04",
                "lower_bound_m": 0.0,
                "upper_bound_m": 0.01,
            },
        ],
        "bounded_iterations": contract["maximum_iterations_per_target"] == 4,
        "passive_shape": contract["probe_shape"]
        == "3 repeats x 60 passive steps"
        and contract["environment_action"] == [0, 0, 0, 0, 0, 0, -1],
        "ordering_projection_preregistered": contract["ordering_ratio"] == 0.75
        and contract["symmetric_sign_projection"]
        and contract["t4_validation_required_for_both_signs"],
        "new_ids_and_hashes": protocol["new_version_contract"]["new_parent_count"]
        == 18
        and protocol["new_version_contract"]["per_parent_hash_required"]
        and protocol["new_version_contract"]["inventory_hash_required"],
        "prohibitions_zero": sum(protocol["prohibitions"].values()) == 0,
        "runner_hash": protocol["source_sha256"]["t3_runner"]
        == sha256_file(ROOT / "scripts/run_c3g_p1_t4_d4_bounded_bisection.py"),
        "zero_execution": protocol["simulator_resets"] == protocol["env_steps"] == 0,
    }
    passed = sum(checks.values())
    report = {
        "schema_version": "c3g_p1_t4_d4_t3_protocol_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D4-T3-T0-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "provider_requests": 0,
        "candidate_execution": 0,
        "env_steps": 0,
    }
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
