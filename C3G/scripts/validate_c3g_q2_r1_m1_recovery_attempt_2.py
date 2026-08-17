#!/usr/bin/env python3
"""Independent, runner-free validation of the M1 attempt-2 recovery preregistration."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

BASE = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
ATTEMPT1 = BASE / "execution"
RECOVERY = BASE / "recovery_attempt_2"
TARGET = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL_INDEPENDENT_VALIDATION.json"


def load(path: Path):
    return json.loads(path.read_text())


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("recovery protocol validation already exists")
    protocol_path = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json"
    prefix_path = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREFIX_INVENTORY.json"
    remaining_path = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_REMAINING_WORKLOAD.jsonl"
    original_protocol_path = BASE / "C3G_Q2_R1_M1_PROTOCOL.json"
    original_workload_path = BASE / "C3G_Q2_R1_M1_WORKLOAD.jsonl"
    scene_validation_path = ATTEMPT1 / "C3G_Q2_R1_M1_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json"

    protocol = load(protocol_path)
    prefix = load(prefix_path)
    remaining = load_jsonl(remaining_path)
    original_protocol = load(original_protocol_path)
    original_workload = load_jsonl(original_workload_path)
    scene_validation = load(scene_validation_path)
    checks = {}
    checks["protocol_self_hash"] = sha256_json({k: v for k, v in protocol.items() if k != "protocol_sha256"}) == protocol["protocol_sha256"]
    checks["prefix_self_hash"] = sha256_json({k: v for k, v in prefix.items() if k != "prefix_sha256"}) == prefix["prefix_sha256"]
    checks["attempt_1_failure_scene_valid"] = scene_validation["status"] == "PASS" and all(scene_validation["checks"].values())
    checks["source_hashes_exact"] = all(
        protocol["sources_sha256"][name] == sha256_file(path)
        for name, path in {
            "original_protocol": original_protocol_path,
            "original_workload": original_workload_path,
            "historical_reuse_inventory": BASE / "C3G_Q2_R1_M1_REUSE_INVENTORY.json",
            "attempt_1_failure_lock": ATTEMPT1 / "C3G_Q2_R1_M1_FAILURE_LOCK.json",
            "attempt_1_failure_scene": ATTEMPT1 / "C3G_Q2_R1_M1_ATTEMPT_1_FAILURE_SCENE.json",
            "attempt_1_failure_scene_validation": scene_validation_path,
            "attempt_1_prefix_file_manifest": ATTEMPT1 / "C3G_Q2_R1_M1_ATTEMPT_1_PREFIX_FILE_MANIFEST.json",
            "recovery_prefix_inventory": prefix_path,
            "recovery_remaining_workload": remaining_path,
        }.items()
    )

    expected = []
    for row in original_workload:
        if row["candidate_index"] in [2, 3, 4, 5, 6, 7]:
            for repeat in range(3):
                expected.append((row["canonical_row"], row["candidate_index"], repeat, row["m1_coordinate_sha256"]))
    prefix_keys = [(row["canonical_row"], row["candidate_index"], row["repeat"], row["m1_mapping_coordinate_sha256"]) for row in prefix["rows"]]
    remaining_keys = [(row["canonical_row"], row["candidate_index"], row["repeat"], row["original_m1_coordinate_sha256"]) for row in remaining]
    checks["exact_188_plus_28_partition"] = len(expected) == 216 and prefix_keys == expected[:188] and remaining_keys == expected[188:] and not (set(prefix_keys) & set(remaining_keys))
    checks["remaining_coordinate_hashes"] = all(sha256_json({k: v for k, v in row.items() if k != "recovery_coordinate_sha256"}) == row["recovery_coordinate_sha256"] for row in remaining)

    prefix_files_exact = True
    for row in prefix["rows"]:
        branch_dir = ROOT / row["source_directory"]
        prefix_files_exact &= (
            branch_dir.is_dir()
            and sha256_file(branch_dir / "branch_summary.json") == row["branch_summary_sha256"]
            and sha256_file(branch_dir / "branch_manifest.json") == row["branch_manifest_sha256"]
        )
    checks["prefix_188_read_only_exact"] = prefix["rows_count"] == 188 and prefix_files_exact
    failed_dir = ROOT / protocol["failed_partial_boundary"]["directory"]
    checks["failed_partial_preserved_excluded"] = failed_dir.is_dir() and not (ATTEMPT1 / "branches/oc/row-35/candidate-04/repeat-2").exists() and protocol["inventory"]["failed_partial_branch_reused"] == 0
    checks["scientific_invariants_unchanged"] = (
        protocol["scientific_invariants"]["formal_fraction"] == original_protocol["execution"]["formal_fraction"] == 0.5
        and protocol["scientific_invariants"]["repeats"] == original_protocol["execution"]["repeats"] == 3
        and protocol["scientific_invariants"]["k8_semantics"] == original_protocol["k8_semantics"]
        and protocol["scientific_invariants"]["stability"] == original_protocol["stability"]
        and protocol["scientific_invariants"]["m2_gate"] == original_protocol["m2_gate"]
        and protocol["scientific_invariants"]["route_precedence"] == original_protocol["route_precedence"]
        and protocol["scientific_invariants"]["route_rules"] == original_protocol["route_rules"]
        and protocol["scientific_invariants"]["numeric_threshold_changes"] == 0
        and protocol["scientific_invariants"]["candidate_mapping_changes"] == 0
    )
    checks["fresh_execution_path"] = not (RECOVERY / "execution").exists()
    checks["authorization_absent_fail_closed"] = (
        protocol["status"] == "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREREGISTERED_AWAITING_EXPLICIT_AUTHORIZATION"
        and not protocol["authority"]["explicit_user_authorization_present"]
        and not protocol["authority"]["simulation_authorized"]
        and not protocol["authority"]["provider_inference_authorized"]
        and not (RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0.json").exists()
    )
    checks["forbidden_zeros"] = all(value == 0 for value in protocol["forbidden"].values())
    checks["no_completion_route_or_m2"] = not any(
        path.exists()
        for path in [
            RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION.json",
            BASE / "C3G_Q2_R1_M1_ROUTE.json",
            BASE.parent / "m2_base_anchored_selector",
        ]
    )

    status = "PASS" if all(checks.values()) else "FAIL"
    result = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_protocol_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "recomputed": {"attempt_1_prefix": len(prefix_keys), "remaining": len(remaining_keys), "unified_new": len(prefix_keys) + len(remaining_keys)},
        "validation_execution": {"simulator": 0, "env_step": 0, "provider": 0, "training": 0, "calibration": 0, "locked": 0},
    }
    result["validation_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}", "prefix": len(prefix_keys), "remaining": len(remaining_keys)}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("recovery protocol validation failed")


if __name__ == "__main__":
    main()
