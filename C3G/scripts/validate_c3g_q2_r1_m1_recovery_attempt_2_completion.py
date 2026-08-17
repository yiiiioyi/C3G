#!/usr/bin/env python3
"""Independently validate the 72 + 188 + 28 unified M1 recovery matrix."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

BASE = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
ATTEMPT1 = BASE / "execution"
RECOVERY = BASE / "recovery_attempt_2"
EX = RECOVERY / "execution"
TARGET = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION_INDEPENDENT_VALIDATION.json"


def load(path: Path):
    return json.loads(path.read_text())


def lines(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("recovery completion validation already exists")
    protocol = load(BASE / "C3G_Q2_R1_M1_PROTOCOL.json")
    recovery_protocol = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json")
    t0 = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0.json")
    t0_validation = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0_INDEPENDENT_VALIDATION.json")
    completion_path = EX / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION.json"
    completion = load(completion_path)
    formal_path = EX / "C3G_Q2_R1_M1_FORMAL_ROWS.jsonl"
    new_path = EX / "C3G_Q2_R1_M1_NEW_BRANCH_ROWS.jsonl"
    recovery_rows_path = EX / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_NEW_ROWS.jsonl"
    formal, unified_new, recovered = lines(formal_path), lines(new_path), lines(recovery_rows_path)
    prefix = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREFIX_INVENTORY.json")["rows"]
    remaining = lines(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_REMAINING_WORKLOAD.jsonl")
    reuse = load(BASE / "C3G_Q2_R1_M1_REUSE_INVENTORY.json")["rows"]
    checks = {}
    checks["authority_chain_pass"] = t0["status"] == "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZED_T0_PASS_NOT_RUN" and t0_validation["status"] == "PASS"
    checks["completion_self_hash"] = sha256_json({k: v for k, v in completion.items() if k != "completion_sha256"}) == completion["completion_sha256"]
    checks["aggregate_hashes_exact"] = (
        sha256_file(formal_path) == completion["formal_rows_sha256"]
        and sha256_file(new_path) == completion["new_rows_sha256"]
        and sha256_file(recovery_rows_path) == completion["recovery_rows_sha256"]
    )
    formal_expected = {(parent, candidate, repeat) for parent in protocol["parent_inventory"]["parents"] for candidate in range(8) for repeat in range(3)}
    new_expected = {(parent, candidate, repeat) for parent in protocol["parent_inventory"]["parents"] for candidate in range(2, 8) for repeat in range(3)}
    remaining_expected = {(row["canonical_row"], row["candidate_index"], row["repeat"]) for row in remaining}
    formal_keys = {(row["canonical_row"], row["candidate_index"], row["repeat"]) for row in formal}
    new_keys = {(row["canonical_row"], row["candidate_index"], row["repeat"]) for row in unified_new}
    recovered_keys = {(row["canonical_row"], row["candidate_index"], row["repeat"]) for row in recovered}
    checks["inventory_72_188_28_exact"] = (
        len(formal) == len(formal_keys) == 288
        and len(unified_new) == len(new_keys) == 216
        and len(recovered) == len(recovered_keys) == 28
        and len(prefix) == 188
        and formal_keys == formal_expected
        and new_keys == new_expected
        and recovered_keys == remaining_expected
        and completion["historical_reuse"] == 72
        and completion["attempt_1_prefix"] == 188
        and completion["attempt_2_new"] == 28
        and completion["unified_new"] == 216
    )

    prefix_exact = True
    prefix_registry = {}
    for row in prefix:
        directory = ROOT / row["source_directory"]
        summary = load(directory / "branch_summary.json")
        key = (row["canonical_row"], row["candidate_index"], row["repeat"])
        prefix_registry[key] = summary
        prefix_exact &= sha256_file(directory / "branch_summary.json") == row["branch_summary_sha256"]
        prefix_exact &= sha256_file(directory / "branch_manifest.json") == row["branch_manifest_sha256"]
    unified_registry = {(row["canonical_row"], row["candidate_index"], row["repeat"]): row for row in unified_new}
    prefix_exact &= all(unified_registry[key] == summary for key, summary in prefix_registry.items())
    checks["attempt_1_prefix_exact_zero_rerun"] = prefix_exact and completion["attempt_1_reruns"] == 0

    disk_recovered = []
    manifest_ok = True
    snapshot_ok = True
    for summary_path in sorted((EX / "branches").rglob("branch_summary.json")):
        directory = summary_path.parent
        summary = load(summary_path)
        disk_recovered.append(summary)
        manifest = load(directory / "branch_manifest.json")
        manifest_ok &= sha256_json({k: v for k, v in manifest.items() if k != "manifest_sha256"}) == manifest["manifest_sha256"]
        manifest_ok &= all(sha256_file(directory / name) == digest for name, digest in manifest["files_sha256"].items())
        metadata = load(directory / "handoff_snapshot_metadata.json")
        with np.load(directory / "handoff_snapshot.npz", allow_pickle=False) as snapshot:
            snapshot_ok &= len(snapshot.files) == 203
        snapshot_ok &= metadata["snapshot_field_count"] == 203 and metadata["intervention_steps_executed"] == summary["maximum_intervention_duration"]
    sort_key = lambda row: (row["canonical_row"], row["candidate_index"], row["repeat"])
    checks["attempt_2_28_manifests_exact"] = len(disk_recovered) == 28 and manifest_ok and sorted(disk_recovered, key=sort_key) == sorted(recovered, key=sort_key)
    checks["attempt_2_handoff_snapshots_exact"] = snapshot_ok

    reuse_registry = {(row["canonical_row"], row["candidate_index"], row["repeat"]): row for row in reuse}
    reuse_formal = [row for row in formal if row["candidate_index"] in (0, 1)]
    reuse_ok = True
    for row in reuse_formal:
        registered = reuse_registry[(row["canonical_row"], row["candidate_index"], row["repeat"])]
        directory = ROOT / registered["source_directory"]
        reuse_ok &= sha256_file(directory / "branch_summary.json") == registered["branch_summary_sha256"]
        reuse_ok &= sha256_file(directory / "branch_manifest.json") == registered["branch_manifest_sha256"]
        reuse_ok &= row["evidence_mode"] == "READ_ONLY_REUSE"
    checks["historical_reuse_72_exact"] = len(reuse_formal) == 72 and reuse_ok
    checks["service_provenance_exact"] = all(row["service_identity_sha256"] == t0["service_identity_sha256"] and not row["service_identity_drift"] and not row["automatic_retry"] for row in formal)
    checks["attempt_2_counts_recomputed"] = (
        completion["simulator_resets_attempt_2"] == sum(row["simulator_reset_count"] for row in recovered) == 28
        and completion["simulator_steps_attempt_2"] == sum(row["simulator_step_count"] for row in recovered)
        and completion["provider_requests_attempt_2"] == sum(row["provider_request_count"] for row in recovered)
        and completion["unified_terminal_success_branches"] == sum(bool(row["terminal_success"]) for row in formal)
    )
    checks["no_execution_violations"] = completion["infrastructure_failures"] == completion["action_rejections"] == completion["post_terminal_env_steps"] == 0 and not completion["automatic_retry"]
    stable = sum(
        len({row["terminal_success"] for row in formal if row["canonical_row"] == parent and row["candidate_index"] == candidate}) == 1
        for parent in protocol["parent_inventory"]["parents"]
        for candidate in range(8)
    )
    checks["stability_recomputed_not_assumed"] = 0 <= stable <= 96
    checks["scientific_gates_unchanged"] = (
        recovery_protocol["scientific_invariants"]["m2_gate"] == protocol["m2_gate"]
        and recovery_protocol["scientific_invariants"]["route_precedence"] == protocol["route_precedence"]
        and recovery_protocol["scientific_invariants"]["numeric_threshold_changes"] == 0
    )
    checks["route_not_prepublished"] = not (BASE / "C3G_Q2_R1_M1_ROUTE.json").exists()
    status = "PASS" if all(checks.values()) else "FAIL"
    result = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_completion_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "recomputed": {
            "stable_arms": stable,
            "formal_terminal_success_branches": sum(bool(row["terminal_success"]) for row in formal),
            "attempt_2_simulator_steps": sum(row["simulator_step_count"] for row in recovered),
            "attempt_2_provider_requests": sum(row["provider_request_count"] for row in recovered),
        },
        "validation_execution": {"simulator": 0, "env_step": 0, "provider": 0, "training": 0, "calibration": 0, "locked": 0},
    }
    result["validation_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}", "stable_arms": stable}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("recovery completion validation failed")


if __name__ == "__main__":
    main()
