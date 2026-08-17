#!/usr/bin/env python3
"""Outcome-blind T0 evidence lock for C3G-Q2-R1 M4 recovery attempt-2."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
EXPECTED_SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"

from c3g.utils.hashing import sha256_file, sha256_json


def load(path: Path):
    return json.loads(path.read_text())


def rows(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def atomic_text(path: Path, value: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(value)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def self_hash(value, field):
    return sha256_json({k: v for k, v in value.items() if k != field}) == value[field]


def coord(value):
    return (
        int(value["canonical_row"]),
        int(value["candidate_index"]),
        int(value["repeat"]),
    )


def main():
    scene_path = OUT / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json"
    scene_validation_path = OUT / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json"
    protocol_path = OUT / "C3G_Q2_R1_M4_PROTOCOL.json"
    protocol_validation_path = OUT / "C3G_Q2_R1_M4_PROTOCOL_INDEPENDENT_VALIDATION.json"
    reuse_path = OUT / "C3G_Q2_R1_M4_REUSE_AUDIT.json"
    mapping_path = OUT / "C3G_Q2_R1_M4_MAPPING.jsonl"
    workload_path = OUT / "C3G_Q2_R1_M4_NEW_WORKLOAD.jsonl"
    inventory_path = OUT / "C3G_Q2_R1_M4_PARENT_INVENTORY.json"

    scene = load(scene_path)
    scene_validation = load(scene_validation_path)
    protocol = load(protocol_path)
    protocol_validation = load(protocol_validation_path)
    reuse = load(reuse_path)
    mapping = rows(mapping_path)
    workload = rows(workload_path)
    inventory = load(inventory_path)

    checks = {}
    checks["attempt1_scene_self_hash"] = self_hash(scene, "scene_sha256")
    checks["attempt1_validation_8_of_8"] = (
        scene_validation["status"] == "PASS"
        and scene_validation["passed"] == scene_validation["total"] == 8
        and self_hash(scene_validation, "validation_sha256")
    )
    checks["attempt1_counts"] = (
        scene["formal_reuse_preserved"] == 330
        and scene["complete_new_prefix"] == 19
        and scene["complete_formal_prefix"] == 349
        and scene["remaining_new_including_failed_coordinate"] == 275
    )
    checks["failure_coordinate_exact"] = scene["failed_coordinate"] == {
        "canonical_row": 8,
        "candidate_index": 7,
        "repeat": 1,
        "phase": "pi05_continuation",
    }
    prefix = {coord(x) for x in scene["prefix_rows"]}
    checks["prefix_19_unique"] = len(scene["prefix_rows"]) == len(prefix) == 19
    checks["prefix_files_exact"] = all(
        sha256_file(ROOT / item["directory"] / name) == expected
        for item in scene["prefix_rows"]
        for name, expected in item["files_sha256"].items()
    )
    failed = scene["failed_partial"]
    checks["failed_partial_preserved"] = (
        failed["excluded_from_formal"] is True
        and all(
            sha256_file(ROOT / failed["directory"] / name) == expected
            for name, expected in failed["files_sha256"].items()
        )
    )
    checks["original_protocol_canonical"] = (
        self_hash(protocol, "protocol_sha256")
        and protocol_validation["status"] == "PASS"
        and self_hash(protocol_validation, "validation_sha256")
    )
    checks["original_implementation_exact"] = all(
        sha256_file(ROOT / name) == expected
        for name, expected in protocol["implementation_sha256"].items()
    )
    checks["reuse_audit_self_hash"] = self_hash(reuse, "reuse_audit_sha256")
    checks["reuse_330_unique"] = (
        reuse["accepted_reuse_branches"] == 330
        and len(reuse["accepted_rows"]) == 330
        and len({coord(x) for x in reuse["accepted_rows"]}) == 330
    )
    checks["reuse_source_hashes_exact"] = all(
        sha256_file(ROOT / item["source_directory"] / "branch_summary.json")
        == item["branch_summary_sha256"]
        and sha256_file(ROOT / item["source_directory"] / "branch_manifest.json")
        == item["branch_manifest_sha256"]
        for item in reuse["accepted_rows"]
    )
    workload_coordinates = [coord(x) for x in workload]
    suffix = [x for x in workload if coord(x) not in prefix]
    suffix_coordinates = [coord(x) for x in suffix]
    checks["workload_294_unique"] = (
        len(workload_coordinates) == len(set(workload_coordinates)) == 294
    )
    checks["prefix_is_exact_workload_prefix"] = set(workload_coordinates[:19]) == prefix
    checks["suffix_275_unique"] = (
        len(suffix_coordinates) == len(set(suffix_coordinates)) == 275
        and not (set(suffix_coordinates) & prefix)
    )
    checks["suffix_starts_at_failed_coordinate"] = suffix_coordinates[0] == (8, 7, 1)
    target = {
        (int(x["canonical_row"]), int(x["candidate_index"]), q)
        for x in mapping
        for q in range(3)
    }
    checks["target_624_complete"] = (
        len(mapping) == 208
        and len(target) == 624
        and ({coord(x) for x in reuse["accepted_rows"]} | prefix | set(suffix_coordinates))
        == target
    )
    checks["inventory_26_balanced"] = (
        inventory["parent_count"] == 26
        and inventory["base_failure_count"] == 13
        and inventory["base_success_count"] == 13
        and len(inventory["rows"]) == 26
    )

    route_files = {
        "m1": OUT.parent / "m1_fixed_duration_k8/C3G_Q2_R1_M1_ROUTE.json",
        "m2": OUT.parent / "m2_base_anchored_selector_feasibility/C3G_Q2_R1_M2_ROUTE.json",
        "m3": OUT.parent / "m3_generator_v2_pilot/C3G_Q2_R1_M3_ROUTE.json",
        "p0": ROOT / "outputs/c3g_carq_p0_offline_selector_architecture_pilot/C3G_CARQ_P0_ROUTE.json",
    }
    route_values = {name: load(path) for name, path in route_files.items()}
    checks["routes_exact"] = (
        route_values["m1"]["status"] == "M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN"
        and route_values["m2"]["status"] == "M2_SELECTOR_FEASIBILITY_NEGATIVE_M3_AUTHORIZED_NOT_RUN"
        and route_values["m3"]["status"] == "M3_V2_NONINFERIOR_NO_GAIN_V1_RETAINED_M4_AUTHORIZED_NOT_RUN"
        and route_values["m3"]["winner_for_m4"] == "V1"
        and route_values["p0"]["unique_route"] == "CARQ_P0_PROMISING_M4_RECOVERY_RECOMMENDED"
    )
    p0_validation_path = ROOT / "outputs/c3g_carq_p0_offline_selector_architecture_pilot/C3G_CARQ_P0_INDEPENDENT_VALIDATION.json"
    p0_results_path = ROOT / "outputs/c3g_carq_p0_offline_selector_architecture_pilot/C3G_CARQ_P0_RESULTS.json"
    p0_validation = load(p0_validation_path)
    p0_results = load(p0_results_path)
    p0_metric = p0_results["metrics"]["base_relative_listwise_critic"]
    checks["p0_key_facts_exact"] = (
        p0_validation["status"] == "PASS"
        and p0_results["best_nonteacher_carq"] == "base_relative_listwise_critic"
        and p0_metric["top1_rescue_parents"] == 6
        and p0_metric["top1_harm_parents"] == 0
        and p0_metric["keep_base_accuracy"] == 0
        and p0_metric["oracle_gap_utilization"] == 1.0
        and p0_metric["permutation_consistency"] == 1.0
        and p0_metric["id_mask_retention"] == 1.0
    )
    freeze_path = ROOT / "outputs/f7_generator_v1_label_preflight_v1/F7_A_GENERATOR_V1_FREEZE.json"
    freeze = load(freeze_path)
    checks["generator_v1_anchor_bank_exact"] = (
        sha256_file(freeze_path) == protocol["generator_freeze"]["freeze_sha256"]
        and freeze["generator_v1"]["anchor_bank_snapshot"]["tree_sha256"]
        == protocol["generator_freeze"]["anchor_bank_tree_sha256"]
        and protocol["generator_freeze"]["winner"] == "GENERATOR_V1"
        and protocol["generator_freeze"]["k"] == 8
        and protocol["generator_freeze"]["fraction"] == 0.5
        and protocol["generator_freeze"]["repeats"] == 3
    )
    checks["zero_forbidden_counts"] = (
        all(value == 0 for value in protocol["forbidden"].values())
        and not (OUT / "C3G_Q2_R1_M4_ROUTE.json").exists()
        and not (OUT / "execution/C3G_Q2_R1_M4_COMPLETION.json").exists()
    )
    checks["service_identity_authority_frozen"] = (
        load(ROOT / "configs/external_policy_identity.json")["identity_response_sha256"]
        == EXPECTED_SERVICE
    )

    passed = all(checks.values())
    if not passed:
        drift = {
            "schema_version": "c3g_q2_r1_m4_r2_input_drift_v1",
            "status": "M4_R2_INPUT_DRIFT",
            "checks": checks,
            "passed": sum(checks.values()),
            "total": len(checks),
            "service_requests": 0,
            "simulator_resets": 0,
            "env_steps": 0,
            "automatic_retry": False,
        }
        drift["drift_sha256"] = sha256_json(drift)
        atomic_json(OUT / "M4_R2_INPUT_DRIFT.json", drift)
        raise SystemExit("M4_R2_INPUT_DRIFT")

    route_gates = {
        "precedence": [
            "M4_DATASET_UNSTABLE_OR_INCOMPLETE",
            "M4_UNIVERSAL_FIXED_RULE_DOMINATES",
            "M4_DISCOVERY_DATASET_READY_M5_SELECTOR_AUTHORIZED",
            "M4_OPPORTUNITY_INSUFFICIENT",
        ],
        "dataset_ready": {
            "complete_branches": 624,
            "stable_arms": 208,
            "minimum_rescueable_failure_parents": 8,
            "minimum_parent_specific_alternative_parents": 3,
            "minimum_candidate_dependent_failure_parents": 5,
            "universal_fixed_rule_gate_must_be_false": True,
            "minimum_success_parents_with_harm_or_base_retention_value": 1,
            "parent_grouped_training_ready": True,
        },
        "universal_fixed_rule": (
            "one non-Base candidate stably rescues all 13 Base-failure parents "
            "and has zero Harm across all 13 Base-success parents"
        ),
        "opportunity_insufficient": (
            "complete stable matrix but dataset-ready opportunity/support gates fail "
            "and no universal fixed rule dominates"
        ),
        "unstable_or_incomplete": (
            "any missing coordinate, unstable arm, identity drift, provenance drift, "
            "independent validation failure, or forbidden access"
        ),
    }
    source_files = {
        "attempt1_scene": scene_path,
        "attempt1_validation": scene_validation_path,
        "protocol": protocol_path,
        "protocol_validation": protocol_validation_path,
        "reuse_audit": reuse_path,
        "mapping": mapping_path,
        "workload": workload_path,
        "inventory": inventory_path,
        "m1_route": route_files["m1"],
        "m2_route": route_files["m2"],
        "m3_route": route_files["m3"],
        "p0_route": route_files["p0"],
        "p0_validation": p0_validation_path,
        "p0_results": p0_results_path,
        "generator_v1_freeze": freeze_path,
        "service_config": ROOT / "configs/external_policy_identity.json",
    }
    lock = {
        "schema_version": "c3g_q2_r1_m4_r2_t0_evidence_lock_v1",
        "status": "M4_R2_T0_EVIDENCE_LOCK_PASS",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "frozen_counts": {
            "target": 624,
            "reuse": 330,
            "attempt1_complete_prefix": 19,
            "formal_prefix": 349,
            "remaining_suffix": 275,
            "parents": 26,
            "arms": 208,
            "repeats": 3,
        },
        "failure_coordinate": scene["failed_coordinate"],
        "service_identity_sha256": EXPECTED_SERVICE,
        "generator": {
            "winner": "GENERATOR_V1",
            "v2_disposition": "M3_V2_NONINFERIOR_NO_GAIN_V1_RETAINED",
            "k": 8,
            "fraction": 0.5,
            "repeats": 3,
            "anchor_bank_tree_sha256": protocol["generator_freeze"]["anchor_bank_tree_sha256"],
        },
        "p0": {
            "route": route_values["p0"]["unique_route"],
            "best_nonteacher": p0_results["best_nonteacher_carq"],
            "claim_boundary": "architecture feasibility only; not a formal 26-parent Selector result",
        },
        "route_gates": route_gates,
        "source_sha256": {name: sha256_file(path) for name, path in source_files.items()},
        "execution_order_policy": "original M4 workload order with the exact 19-coordinate prefix removed",
        "hard_boundaries": {
            "prefix_reruns": 0,
            "reuse_reruns": 0,
            "automatic_retry": 0,
            "calibration": 0,
            "locked": 0,
            "formal_critic_selector_carq": 0,
            "generator_mutation": 0,
            "local_pi05_load": 0,
            "service_management_by_c3g": 0,
        },
        "pre_t0_counters": {
            "service_requests": 0,
            "simulator_resets": 0,
            "env_steps": 0,
        },
    }
    lock["evidence_lock_sha256"] = sha256_json(lock)
    lock_path = OUT / "M4_R2_T0_EVIDENCE_LOCK.json"
    atomic_json(lock_path, lock)

    md = f"""# M4-R2 T0 Evidence Lock

- Status: `{lock['status']}`
- Checks: {lock['passed']}/{lock['total']} PASS
- Formal matrix: 624 = 330 reuse + 19 attempt-1 prefix + 275 frozen suffix
- Failure coordinate: row 8 / candidate 7 / repeat 1 / pi0.5 continuation
- Parents/arms/repeats: 26 / 208 / 3
- Generator: frozen V1, K=8, fraction=0.50
- P0 route: `{lock['p0']['route']}` (architecture feasibility only)
- Service/simulator/env-step before lock: 0 / 0 / 0
- Automatic retry: 0
- Calibration / Locked / formal Critic-Selector-CARQ: 0 / 0 / 0

The original attempt-1 failure scene, 330 reuse branches, 19 complete prefix
branches, failed partial directory, candidate mapping, Anchor Bank, split, and
all frozen identities are hash-locked. No service endpoint was accessed while
producing this lock.
"""
    md_path = OUT / "M4_R2_T0_EVIDENCE_LOCK.md"
    atomic_text(md_path, md)
    manifest = {
        "schema_version": "c3g_q2_r1_m4_r2_t0_manifest_v1",
        "status": "M4_R2_T0_MANIFEST_PASS",
        "files_sha256": {
            lock_path.name: sha256_file(lock_path),
            md_path.name: sha256_file(md_path),
        },
        "source_sha256": lock["source_sha256"],
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(OUT / "M4_R2_T0_MANIFEST.json", manifest)
    print(json.dumps({
        "status": lock["status"],
        "checks": f"{lock['passed']}/{lock['total']}",
        "reuse": 330,
        "prefix": 19,
        "suffix": 275,
        "service_requests": 0,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
