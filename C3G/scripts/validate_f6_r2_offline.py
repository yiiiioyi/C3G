#!/usr/bin/env python3
"""Independent F6-R2 A/B validator; imports no F6-R2 builder or runner."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
R1 = ROOT / "outputs/f6_r1_task5_geometry_expansion"
FAMILIES = (
    "OBJECT_CENTRIC_GEOMETRY_K8",
    "WORLD_FRAME_GEOMETRY_K8",
    "MAGNITUDE_MATCHED_BLIND_K8",
    "OLD_TEMPORAL_RESIDUAL_K8",
)
BIN_ORDER = ("FAR_GEOMETRY", "MID_GEOMETRY", "NEAR_GEOMETRY")


def j(path: Path) -> Any:
    return json.loads(path.read_text())


def jl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def fhash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def chash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def expected_selection(rows: list[dict[str, Any]]) -> list[tuple[int, str, int]]:
    targets = {"discovery": 6, "calibration": 3}
    result: list[tuple[int, str, int]] = []
    for split, target in targets.items():
        bins: dict[str, list[tuple[int, str, int]]] = defaultdict(list)
        for row in rows:
            if row["split"] != split or not row["future_ocbs_parent_source_ready"]:
                continue
            repeat = row["repeat_readiness"]
            if len(repeat) != 3 or len({json.dumps(item["window"], sort_keys=True) for item in repeat}) != 1:
                continue
            if not all(item["recoverable_approach_contact_grasp_failure"] and item["window"] for item in repeat):
                continue
            window = repeat[0]["window"]
            bins[row["geometry_bin"]].append(
                (int(row["canonical_row"]), row["geometry_fingerprint"], 400 - int(window["start_environment_timestep"]))
            )
        for values in bins.values():
            values.sort(key=lambda item: (-item[2], item[1]))
        chosen: list[tuple[int, str, int]] = []
        while len(chosen) < target:
            for geometry_bin in BIN_ORDER:
                if bins[geometry_bin] and len(chosen) < target:
                    chosen.append(bins[geometry_bin].pop(0))
        result.extend(chosen)
    return result


def main() -> None:
    protocol = j(OUT / "F6_R2_PROTOCOL.json")
    parents = j(OUT / "selected_parent_inventory.json")
    mapping = jl(OUT / "candidate_family_mapping.jsonl")
    manifest = j(OUT / "F6_R2_OFFLINE_MANIFEST.json")
    readiness = j(R1 / "recoverable_failure_readiness.json")
    r1_split = j(R1 / "preregistered_split.json")
    matrix = {int(row["candidate_index"]): row for row in j(ROOT / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json")["descriptors"]}
    residual = {int(row["index"]): row for row in j(ROOT / "protocols/F3_EQUAL_BUDGET_TEMPORAL_RESIDUAL_K8.json")["slots"]}
    f5_mapping = jl(ROOT / "outputs/f5_task5_generator_family_evaluation/candidate_family_mapping.jsonl")
    checks: dict[str, bool] = {}
    checks["r1_final_validation_pass"] = (
        j(R1 / "F6_R1_INDEPENDENT_VALIDATION.json")["status"] == "F6_R1_INDEPENDENT_VALIDATION_PASS"
    )
    expected = expected_selection(readiness["rows"])
    actual = [(int(row["canonical_row"]), row["geometry_fingerprint"], int(row["parent_remaining_horizon"])) for row in parents["rows"]]
    checks["parent_selection_recomputed_outcome_blind"] = actual == expected and parents["selection_rule"]["candidate_outcome_fields_used"] == 0
    checks["parent_counts_exact"] = Counter(row["split"] for row in parents["rows"]) == {"discovery": 6, "calibration": 3}
    locked = set(r1_split["rows"]["locked_geometry_test"])
    checks["locked_geometry_test_excluded"] = not locked.intersection(row["canonical_row"] for row in parents["rows"]) and parents["locked_geometry_test_parent_count"] == 0
    identity_exact = True
    for parent in parents["rows"]:
        boundaries = jl(ROOT / parent["r1_boundary_file"])
        boundary = next(row for row in boundaries if int(row["decision_index"]) == int(parent["parent_decision_index"]))
        identity_exact &= (
            fhash(ROOT / parent["r1_boundary_file"]) == parent["r1_boundary_file_sha256"]
            and boundary["state_closure_hash"] == parent["parent_state_closure_sha256"]
            and boundary["observation_hash"] == parent["parent_observation_sha256"]
            and int(boundary["remaining_horizon"]) == int(parent["parent_remaining_horizon"])
            and parent["same_parent_snapshot_across_families_and_repeats"] is True
        )
    checks["parent_boundary_identities_exact"] = identity_exact
    checks["mapping_coordinate_count_exact"] = len(mapping) == 288 and len({row["coordinate_id"] for row in mapping}) == 288
    checks["family_parent_candidate_cartesian_product_exact"] = Counter(row["family_id"] for row in mapping) == {family: 72 for family in FAMILIES} and {
        (row["canonical_row"], row["family_id"], row["candidate_index"]) for row in mapping
    } == {
        (parent["canonical_row"], family, candidate)
        for parent in parents["rows"] for family in FAMILIES for candidate in range(8)
    }
    coordinate_hashes = all(chash({key: value for key, value in row.items() if key != "coordinate_sha256"}) == row["coordinate_sha256"] for row in mapping)
    checks["all_coordinate_hashes_exact"] = coordinate_hashes
    duration_caps = {candidate: max(int(row["duration"]) for row in f5_mapping if int(row["candidate_id"]) == candidate) for candidate in range(8)}
    duration_exact = True
    parent_identity_mapping = True
    descriptor_exact = True
    blind_exact = True
    residual_exact = True
    by_coordinate: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    parent_by_row = {int(row["canonical_row"]): row for row in parents["rows"]}
    for row in mapping:
        key = (int(row["canonical_row"]), int(row["candidate_index"]))
        by_coordinate[key].append(row)
        parent = parent_by_row[key[0]]
        duration_exact &= int(row["maximum_intervention_duration"]) == duration_caps[key[1]]
        parent_identity_mapping &= (
            row["parent_state_closure_sha256"] == parent["parent_state_closure_sha256"]
            and row["parent_observation_sha256"] == parent["parent_observation_sha256"]
            and row["parent_decision_index"] == parent["parent_decision_index"]
            and row["repeats"] == 3
        )
        descriptor = row["descriptor"]
        if row["family_id"] in FAMILIES[:2]:
            descriptor_exact &= descriptor["source_descriptor"] == matrix[key[1]]
        elif row["family_id"] == FAMILIES[2]:
            material = f"F6_R2:v1:{key[0]}:{key[1]}:MAGNITUDE_MATCHED_BLIND_K8"
            seed = int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big")
            rng = np.random.default_rng(seed)
            directions = rng.normal(size=(duration_caps[key[1]], 2, 3))
            if len(directions):
                directions /= np.linalg.norm(directions, axis=2, keepdims=True)
            stored_directions = np.asarray(descriptor["unit_directions_translation_rotation"])
            directions_equal = stored_directions.size == 0 and directions.size == 0 or np.array_equal(stored_directions, directions)
            blind_exact &= (
                descriptor["seed"] == seed
                and directions_equal
                and descriptor["reads_paired_oc_outcome"] is False
                and descriptor["reads_object_pose"] is False
                and descriptor["reads_graph_targets"] is False
            )
        else:
            residual_exact &= descriptor["frozen_protocol_slot"] == residual[key[1]] and descriptor["gripper_preserved"] is True
    checks["same_parent_and_duration_across_families"] = duration_exact and parent_identity_mapping and all(len(rows) == 4 and len({row["maximum_intervention_duration"] for row in rows}) == 1 for rows in by_coordinate.values())
    checks["oc_world_descriptors_reuse_frozen_sources"] = descriptor_exact
    checks["blind_directions_and_isolation_recomputed"] = blind_exact
    checks["old_residual_slots_exact"] = residual_exact
    checks["protocol_equal_budget_and_order_exact"] = (
        protocol["families"] == list(FAMILIES)
        and protocol["k"] == 8 and protocol["repeats"] == 3
        and all(protocol[key] is True for key in (
            "same_parent_snapshot", "same_candidate_index", "same_maximum_intervention_duration",
            "same_controller_limits", "same_pi05_continuation", "same_terminal_definition",
        ))
        and protocol["automatic_retry"] is False
        and protocol["execution_order"] == ["C1_OC", "C1_BLIND", "C1_GATE", "C2_WORLD", "C2_RESIDUAL", "DISCOVERY_GATE", "D_CALIBRATION"]
    )
    checks["offline_zero_execution_boundary_exact"] = all(value == 0 for value in protocol["zero_execution_counts"].values()) and not (OUT / "branches").exists()
    checks["all_frozen_source_hashes_exact"] = all(fhash(ROOT / name) == value for name, value in protocol["source_sha256"].items())
    checks["protocol_and_mapping_file_hashes_exact"] = (
        protocol["parent_inventory_sha256"] == fhash(OUT / "selected_parent_inventory.json")
        and protocol["candidate_mapping_sha256"] == fhash(OUT / "candidate_family_mapping.jsonl")
        and chash({key: value for key, value in protocol.items() if key != "protocol_sha256"}) == protocol["protocol_sha256"]
    )
    checks["offline_manifest_canonical"] = (
        chash({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"]
        and all(fhash(OUT / name) == value for name, value in manifest["files_sha256"].items())
        and all(fhash(ROOT / name) == value for name, value in manifest["source_sha256"].items())
    )
    checks["all_checks_pass"] = all(checks.values())
    result = {
        "schema_version": "c3g_f6_r2_offline_independent_validation_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "F6_R2_OFFLINE_INDEPENDENT_VALIDATION_PASS" if checks["all_checks_pass"] else "F6_R2_OFFLINE_INDEPENDENT_VALIDATION_FAIL",
        "validator_imports_f6_r2_builder_or_runner": False,
        "passed_check_count": sum(checks.values()),
        "total_check_count": len(checks),
        "checks": checks,
    }
    result["validation_sha256"] = chash(result)
    (OUT / "F6_R2_OFFLINE_INDEPENDENT_VALIDATION.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(result["status"], result["passed_check_count"], result["total_check_count"])
    if not checks["all_checks_pass"]:
        print([key for key, value in checks.items() if not value])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
