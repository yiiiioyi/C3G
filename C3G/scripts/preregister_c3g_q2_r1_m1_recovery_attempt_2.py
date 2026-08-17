#!/usr/bin/env python3
"""Freeze an exact-prefix M1 recovery protocol without authorizing execution."""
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
PROTOCOL = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json"
PREFIX = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREFIX_INVENTORY.json"
REMAINING = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_REMAINING_WORKLOAD.jsonl"
VALIDATION = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL_INDEPENDENT_VALIDATION.json"


def load(path: Path):
    return json.loads(path.read_text())


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
    os.replace(tmp, path)


def main() -> None:
    if RECOVERY.exists():
        raise RuntimeError("recovery attempt-2 path is not fresh")

    original_protocol_path = BASE / "C3G_Q2_R1_M1_PROTOCOL.json"
    original_workload_path = BASE / "C3G_Q2_R1_M1_WORKLOAD.jsonl"
    reuse_path = BASE / "C3G_Q2_R1_M1_REUSE_INVENTORY.json"
    scene_path = ATTEMPT1 / "C3G_Q2_R1_M1_ATTEMPT_1_FAILURE_SCENE.json"
    scene_validation_path = ATTEMPT1 / "C3G_Q2_R1_M1_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json"
    prefix_files_path = ATTEMPT1 / "C3G_Q2_R1_M1_ATTEMPT_1_PREFIX_FILE_MANIFEST.json"
    failure_lock_path = ATTEMPT1 / "C3G_Q2_R1_M1_FAILURE_LOCK.json"

    original_protocol = load(original_protocol_path)
    scene = load(scene_path)
    scene_validation = load(scene_validation_path)
    failure = load(failure_lock_path)
    if scene_validation["status"] != "PASS" or not all(scene_validation["checks"].values()):
        raise RuntimeError("attempt-1 failure scene is not independently valid")
    if scene["status"] != "C3G_Q2_R1_M1_ATTEMPT_1_INFRASTRUCTURE_BLOCKED_RECOVERY_NOT_AUTHORIZED":
        raise RuntimeError("attempt-1 scene status mismatch")
    if failure["completed_new_rows"] != 188 or failure["completed_formal_rows"] != 254:
        raise RuntimeError("attempt-1 prefix count mismatch")

    workload = load_jsonl(original_workload_path)
    coordinate_rows = {(int(row["canonical_row"]), int(row["candidate_index"])): row for row in workload}
    expected = []
    for row in workload:
        if int(row["candidate_index"]) not in [2, 3, 4, 5, 6, 7]:
            continue
        for repeat in range(3):
            expected.append((int(row["canonical_row"]), int(row["candidate_index"]), repeat))
    if len(expected) != 216:
        raise RuntimeError("original new-branch workload is not 216")

    summary_paths = sorted((ATTEMPT1 / "branches").rglob("branch_summary.json"))
    observed = []
    prefix_rows = []
    for summary_path in summary_paths:
        summary = load(summary_path)
        key = (int(summary["canonical_row"]), int(summary["candidate_index"]), int(summary["repeat"]))
        observed.append(key)
        branch_dir = summary_path.parent
        manifest_path = branch_dir / "branch_manifest.json"
        prefix_rows.append(
            {
                "canonical_row": key[0],
                "candidate_index": key[1],
                "repeat": key[2],
                "source_directory": branch_dir.relative_to(ROOT).as_posix(),
                "branch_summary_sha256": sha256_file(summary_path),
                "branch_manifest_sha256": sha256_file(manifest_path),
                "service_identity_sha256": summary["service_identity_sha256"],
                "m1_mapping_coordinate_sha256": summary["m1_mapping_coordinate_sha256"],
                "terminal_outcome_used_for_recovery_selection": False,
            }
        )
    if observed != expected[:188]:
        raise RuntimeError("attempt-1 branches are not the exact first 188 coordinates")

    remaining_rows = []
    for sequence_index, key in enumerate(expected[188:], start=188):
        parent, candidate, repeat = key
        coordinate = coordinate_rows[(parent, candidate)]
        row = {
            "schema_version": "c3g_q2_r1_m1_recovery_branch_coordinate_v1",
            "sequence_index": sequence_index,
            "canonical_row": parent,
            "candidate_index": candidate,
            "repeat": repeat,
            "formal_fraction": 0.5,
            "original_m1_coordinate_sha256": coordinate["m1_coordinate_sha256"],
            "original_coordinate": coordinate,
            "selection_rule": "strict suffix after exact completed prefix; no outcome fields read",
            "candidate_outcome_fields_read": 0,
        }
        row["recovery_coordinate_sha256"] = sha256_json(row)
        remaining_rows.append(row)
    if len(remaining_rows) != 28 or (remaining_rows[0]["canonical_row"], remaining_rows[0]["candidate_index"], remaining_rows[0]["repeat"]) != (35, 4, 2):
        raise RuntimeError("remaining suffix boundary mismatch")

    RECOVERY.mkdir(parents=True)
    prefix = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_prefix_inventory_v1",
        "status": "READ_ONLY_PREFIX_FROZEN",
        "selection": "exact first 188 entries of the original outcome-blind 216-branch sequence",
        "candidate_outcome_fields_read_for_selection": 0,
        "rows": prefix_rows,
        "rows_count": len(prefix_rows),
        "attempt_1_prefix_file_manifest_sha256": sha256_file(prefix_files_path),
        "attempt_1_failure_scene_sha256": sha256_file(scene_path),
        "attempt_1_failure_scene_validation_sha256": sha256_file(scene_validation_path),
    }
    prefix["prefix_sha256"] = sha256_json(prefix)
    atomic_json(PREFIX, prefix)
    atomic_jsonl(REMAINING, remaining_rows)

    protocol = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_protocol_v1",
        "status": "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREREGISTERED_AWAITING_EXPLICIT_AUTHORIZATION",
        "authority": {
            "explicit_user_authorization_present": False,
            "simulation_authorized": False,
            "provider_inference_authorized": False,
            "permitted_current_action": "protocol freeze and independent validation only",
        },
        "recovery_identity": {
            "attempt": 2,
            "fresh_output": "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8/recovery_attempt_2/execution",
            "fresh_request_namespace": "c3g-q2-r1-m1-recovery-attempt-2-fixed050",
            "automatic_retry": False,
            "attempt_1_reruns": 0,
        },
        "inventory": {
            "formal_branches": 288,
            "historical_reuse_branches": 72,
            "attempt_1_read_only_prefix_branches": 188,
            "attempt_2_new_branches": 28,
            "unified_new_branches": 216,
            "failed_partial_branch_reused": 0,
            "remaining_first_coordinate": {"canonical_row": 35, "candidate_index": 4, "repeat": 2},
            "remaining_last_coordinate": {"canonical_row": 49, "candidate_index": 7, "repeat": 2},
        },
        "scientific_invariants": {
            "family": original_protocol["k8_semantics"]["family_id"],
            "formal_fraction": original_protocol["execution"]["formal_fraction"],
            "repeats": original_protocol["execution"]["repeats"],
            "k8_semantics": original_protocol["k8_semantics"],
            "stability": original_protocol["stability"],
            "m2_gate": original_protocol["m2_gate"],
            "route_precedence": original_protocol["route_precedence"],
            "route_rules": original_protocol["route_rules"],
            "numeric_threshold_changes": 0,
            "candidate_mapping_changes": 0,
            "parent_inventory_changes": 0,
            "outcome_based_selection": False,
        },
        "failed_partial_boundary": {
            "directory": "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8/execution/branches/oc/row-35/candidate-04/.repeat-2.c3g-q2-r1-m1.tmp.failed",
            "preserved_read_only": True,
            "formal_evidence": False,
            "recovery_input": False,
        },
        "failure_policy": {
            "any_integrity_drift": "FAIL_CLOSED",
            "any_service_identity_drift": "FAIL_CLOSED",
            "any_provider_or_simulator_failure": "FAIL_CLOSED_NO_AUTOMATIC_RETRY",
            "publication_before_288_of_288": "FORBIDDEN",
            "m2_before_validated_route": "FORBIDDEN",
        },
        "forbidden": original_protocol["forbidden"],
        "sources_sha256": {
            "original_protocol": sha256_file(original_protocol_path),
            "original_workload": sha256_file(original_workload_path),
            "historical_reuse_inventory": sha256_file(reuse_path),
            "attempt_1_failure_lock": sha256_file(failure_lock_path),
            "attempt_1_failure_scene": sha256_file(scene_path),
            "attempt_1_failure_scene_validation": sha256_file(scene_validation_path),
            "attempt_1_prefix_file_manifest": sha256_file(prefix_files_path),
            "recovery_prefix_inventory": sha256_file(PREFIX),
            "recovery_remaining_workload": sha256_file(REMAINING),
        },
        "preregistration_execution": {"simulator": 0, "env_step": 0, "provider": 0, "training": 0, "calibration": 0, "locked": 0},
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    atomic_json(PROTOCOL, protocol)
    print(json.dumps({"status": protocol["status"], "prefix": 188, "remaining": 28, "simulation": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
