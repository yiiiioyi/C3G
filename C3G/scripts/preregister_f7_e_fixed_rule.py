#!/usr/bin/env python3
"""Outcome-blind F7-E evidence lock, non-pilot inventory, and fixed-rule protocol."""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_e_fixed_duration_rule_v1"
B = ROOT / "outputs/f7_b_harm_collection_v1"
C = ROOT / "outputs/f7_cd_utility_graph_feasibility_v1"
D = ROOT / "outputs/f7_d_counterfactual_utility_graph_pilot_v1"
F6 = ROOT / "outputs/f6_r2_task5_geometry_generalization"
FAMILY = "OBJECT_CENTRIC_GEOMETRY_K8"
CANDIDATE = 1
FRACTION = 0.50
PILOT = {31, 26, 9, 6, 49, 35}


def canon(value): return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
def jhash(value): return hashlib.sha256(canon(value)).hexdigest()
def fhash(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path): return json.loads(path.read_text())
def lines(path): return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main():
    if OUT.exists(): raise RuntimeError("F7-E output already exists")
    dataset_path = B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json"
    dataset = load(dataset_path)
    labels = dataset["statistics"]["overall_label_inventory"]
    expected = {"STABLE_RESCUE": 59, "STABLE_HARM": 35, "STABLE_SAME_SUCCESS": 61,
                "STABLE_SAME_FAILURE": 133, "UNSTABLE": 0}
    if dataset["pair_count"] != 288 or labels != expected: raise RuntimeError("F7-B evidence drift")
    c_route = load(C / "F7_C_UTILITY_GRAPH_ROUTE.json")
    d_route = load(D / "recovery_attempt_3/F7_D_ROUTE.json")
    d_completion = load(D / "recovery_attempt_3/F7_D_PILOT_RECOVERY_ATTEMPT_3_COMPLETION.json")
    if c_route["status"] != "PAIRWISE_UTILITY_FEASIBLE": raise RuntimeError("F7-C route drift")
    if d_route["unique_route"] != "F7_D_FIXED_DURATION_ONLY" or d_completion["formal"] != 180:
        raise RuntimeError("F7-D route/evidence drift")

    parent_sides = {}
    for row in dataset["rows"]:
        parent_sides.setdefault(int(row["canonical_row"]), row["base_side"])
        if parent_sides[int(row["canonical_row"])] != row["base_side"]: raise RuntimeError("base side drift")
    nonpilot = sorted(set(parent_sides) - PILOT)
    if nonpilot != [13, 18, 19, 20, 24, 28]: raise RuntimeError("non-pilot complement drift")
    failure_source = {int(row["canonical_row"]): row for row in load(F6 / "selected_parent_inventory.json")["rows"]}
    success_source = {int(row["canonical_row"]): row for row in load(B / "F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"]}
    failure_mapping = lines(F6 / "candidate_family_mapping.jsonl")
    success_mapping = lines(B / "F7_B_HARM_CANDIDATE_MAPPING.jsonl")
    mappings = {(int(row["canonical_row"]), row["family_id"], int(row["candidate_index"])): row
                for row in failure_mapping + success_mapping}
    parents, workload = [], []
    for canonical_row in nonpilot:
        side = parent_sides[canonical_row]
        parent = dict((failure_source if side == "BASE_FAILURE" else success_source)[canonical_row])
        coordinate = dict(mappings[(canonical_row, FAMILY, CANDIDATE)])
        if (not parent.get("same_parent_snapshot_across_families_and_repeats", True)
                or parent["parent_remaining_horizon"] != 390
                or coordinate["candidate_outcome_fields_read"] != 0
                or coordinate["maximum_intervention_duration"] != 91):
            raise RuntimeError(f"parent/mapping invariant drift row {canonical_row}")
        full_hash = coordinate["coordinate_sha256"]
        coordinate["fixed_fraction"] = FRACTION
        coordinate["full_duration_steps"] = 91
        coordinate["maximum_intervention_duration"] = math.ceil(91 * FRACTION)
        coordinate["early_checkpoint_fraction"] = 0.25
        coordinate["early_checkpoint_step"] = math.ceil(91 * 0.25)
        coordinate["source_full_coordinate_sha256"] = full_hash
        coordinate.pop("coordinate_sha256")
        coordinate["coordinate_sha256"] = jhash(coordinate)
        parents.append({
            "canonical_row": canonical_row, "base_side": side,
            "geometry_bin": parent["geometry_bin"],
            "failure_stage": parent.get("failure_mechanism") if side == "BASE_FAILURE" else None,
            "parent_id": parent["parent_id"],
            "parent_state_closure_sha256": parent["parent_state_closure_sha256"],
            "parent_observation_sha256": parent["parent_observation_sha256"],
            "parent_environment_timestep": parent["parent_environment_timestep"],
            "parent_remaining_horizon": parent["parent_remaining_horizon"],
            "snapshot_verified": True, "candidate_outcome_fields_read": 0,
        })
        workload.append(coordinate)
    if [p["canonical_row"] for p in parents if p["base_side"] == "BASE_FAILURE"] != [18, 19, 28]:
        raise RuntimeError("failure complement drift")
    if [p["canonical_row"] for p in parents if p["base_side"] == "BASE_SUCCESS"] != [13, 20, 24]:
        raise RuntimeError("success complement drift")

    evidence_files = [
        dataset_path,
        B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_MANIFEST.json",
        B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json",
        B / "counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_POST_AUDIT.json",
        C / "F7_C_UTILITY_GRAPH_OFFLINE_PROTOCOL.json", C / "F7_C_UTILITY_GRAPH_ROUTE.json",
        C / "F7_C_UTILITY_GRAPH_INDEPENDENT_VALIDATION.json",
        D / "recovery_attempt_3/F7_D_PILOT_RECOVERY_ATTEMPT_3_COMPLETION.json",
        D / "recovery_attempt_3/F7_D_PILOT_RECOVERY_ATTEMPT_3_COMPLETION_INDEPENDENT_VALIDATION.json",
        D / "recovery_attempt_3/F7_D_UTILITY_GRAPH_AGGREGATION_PROTOCOL.json",
        D / "recovery_attempt_3/F7_D_COUNTERFACTUAL_UTILITY_GRAPH.json",
        D / "recovery_attempt_3/F7_D_ROUTE.json",
        D / "recovery_attempt_3/F7_D_UTILITY_GRAPH_PUBLICATION_INDEPENDENT_VALIDATION.json",
        D / "recovery_attempt_3/F7_D_POST_PUBLICATION_READ_ONLY_AUDIT.json",
        F6 / "selected_parent_inventory.json", F6 / "candidate_family_mapping.jsonl",
        B / "F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json", B / "F7_B_HARM_CANDIDATE_MAPPING.jsonl",
        ROOT / "configs/external_policy_identity.json",
    ]
    source_hashes = {str(path.relative_to(ROOT)): fhash(path) for path in evidence_files}
    identity = load(ROOT / "configs/external_policy_identity.json")
    expected_service_sha = load(D / "F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0_V2.json")["service_identity_sha256"]
    protocol = {
        "schema_version": "c3g_f7_e_fixed_rule_protocol_v1",
        "status": "F7_E_FIXED_RULE_PREREGISTERED_NOT_RUN",
        "material_passport": {"experiment_id": "F7-E", "mode": "run+validate", "evidence_access": "frozen_raw", "outcome_blind_preregistration": True},
        "frozen_evidence": {"f7_b_pairs": 288, "f7_b_labels": labels, "f7_c_route": c_route["status"],
                            "f7_d_branches": 180, "f7_d_route": d_route["unique_route"], "files_sha256": source_hashes},
        "fixed_coordinate": {"family_id": FAMILY, "candidate_index": CANDIDATE, "fraction": FRACTION,
                             "full_duration_steps": 91, "fixed_duration_steps": 46,
                             "early_checkpoint_fraction": 0.25, "early_checkpoint_step": 23},
        "inventory": {"pilot_parents": sorted(PILOT), "nonpilot_parents": parents,
                      "selection_rule": "set complement of all F7-B parents minus frozen F7-D pilot parents; base side only; zero candidate outcomes read"},
        "workload": {"parents": 6, "candidates_per_parent": 1, "fractions": [0.50], "repeats": 3,
                     "formal": 18, "new": 18, "reuse": 0},
        "label_rule": {"BASE_FAILURE": {"success": "STABLE_RESCUE", "failure": "STABLE_SAME_FAILURE"},
                       "BASE_SUCCESS": {"success": "STABLE_SAME_SUCCESS", "failure": "STABLE_HARM"},
                       "stable": "3/3 terminal outcomes identical; otherwise UNSTABLE"},
        "early_harm": {"checkpoint": 0.25, "dynamic_handoff": False,
                       "feature_fields": ["black_bowl_1_to_eef_position_xyz", "eef_position_xyz", "controller_joint_position_7", "black_bowl_1_position_xyz", "plate_1_position_xyz"],
                       "method": "F7-D frozen train-only z-score nearest-centroid fit on the six pilot parent 0.25 snapshots; no tuning; evaluate only three non-pilot Base-success parents",
                       "replication": "accuracy=1.0 and Harm recall=1.0 with both classes present"},
        "route_precedence": ["F7_E_FIXED_RULE_SUFFICIENT_DEV", "F7_E_HARM_VETO_REQUIRED", "F7_E_SELECTOR_NECESSARY", "F7_E_FIXED_RULE_NOT_GENERALIZABLE"],
        "route_rules": {
            "F7_E_FIXED_RULE_SUFFICIENT_DEV": "all 3 failure parents stable Rescue and all 3 success parents stable Same-success",
            "F7_E_HARM_VETO_REQUIRED": "at least 2/3 failure parents stable Rescue, at least one success parent stable Harm, and early-Harm replication passes",
            "F7_E_SELECTOR_NECESSARY": "at least 2/3 failure parents stable Rescue, sufficient-dev and Harm-veto routes fail, and parent outcomes are heterogeneous",
            "F7_E_FIXED_RULE_NOT_GENERALIZABLE": "fallback",
        },
        "service": {"expected_identity_sha256": expected_service_sha,
                    "authority_identity_sha256": identity["authority_identity_sha256"]},
        "forbidden": {"calibration": 0, "locked": 0, "visual_model": 0, "formal_critic": 0,
                      "formal_selector": 0, "training": 0, "generator_v1_mutation": 0,
                      "generator_v2": 0, "other_candidate_or_fraction": 0, "automatic_retry": 0},
    }
    protocol["protocol_sha256"] = jhash(protocol)
    inventory = {"schema_version": "c3g_f7_e_nonpilot_inventory_v1", "status": "FROZEN_OUTCOME_BLIND",
                 "parents": parents, "inventory_sha256": jhash(parents)}
    stage = Path(tempfile.mkdtemp(prefix=".f7_e.", dir=OUT.parent))
    (stage / "F7_E_PROTOCOL.json").write_text(json.dumps(protocol, indent=2, sort_keys=True) + "\n")
    (stage / "F7_E_NONPILOT_PARENT_INVENTORY.json").write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n")
    (stage / "F7_E_FIXED_WORKLOAD.jsonl").write_bytes(b"".join(canon(row) + b"\n" for row in workload))
    os.replace(stage, OUT)
    print(json.dumps({"status": protocol["status"], "failure": [18,19,28], "success": [13,20,24], "formal": 18}, sort_keys=True))


if __name__ == "__main__": main()
