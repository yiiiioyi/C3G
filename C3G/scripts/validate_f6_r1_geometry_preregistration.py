#!/usr/bin/env python3
"""Independent F6-R1 preregistration validator.

This script intentionally does not import the F6-R1 builder or any rollout
aggregation implementation.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import torch


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r1_task5_geometry_expansion"
INIT = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA/init_files/libero_spatial_swap/pick_up_the_black_bowl_on_the_ramekin_and_place_it_on_the_plate.pruned_init")
HISTORICAL = set(range(6))
WORKSPACE = (-0.42, 0.21, -0.28, 0.33)
TRANSLATION_TOLERANCE = 1e-4
ROTATION_TOLERANCE = 1e-4


def canonical_hash(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def array_hash(value: Any) -> str:
    array = np.ascontiguousarray(np.asarray(value))
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def read_json(name: str) -> Any:
    return json.loads((OUT / name).read_text())


def read_jsonl(name: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (OUT / name).read_text().splitlines() if line.strip()]


def rounded(value: Any) -> Any:
    result = np.round(np.asarray(value, dtype=np.float64), 6)
    return float(result) if result.ndim == 0 else result.tolist()


def margins(position: np.ndarray) -> dict[str, float]:
    xmin, xmax, ymin, ymax = WORKSPACE
    x, y = float(position[0]), float(position[1])
    result = {
        "to_x_min_m": x - xmin, "to_x_max_m": xmax - x,
        "to_y_min_m": y - ymin, "to_y_max_m": ymax - y,
    }
    result["minimum_signed_margin_m"] = min(result.values())
    return result


def fingerprint(row: dict[str, Any]) -> tuple[str, dict[str, Any], tuple[float, float, float]]:
    bowl = np.asarray(row["T_world_bowl"], dtype=np.float64)
    ramekin = np.asarray(row["T_world_ramekin"], dtype=np.float64)
    plate = np.asarray(row["T_world_plate"], dtype=np.float64)
    eef = np.asarray(row["T_world_eef"], dtype=np.float64)
    source = (bowl[:3, 3] + ramekin[:3, 3]) / 2.0
    target = plate[:3, 3]
    translation = target - source
    source_margin, target_margin, eef_margin = margins(source), margins(target), margins(eef[:3, 3])
    representation = {
        "source_assembly_center_xyz_m": rounded(source),
        "target_center_xyz_m": rounded(target),
        "source_to_target_translation_xyz_m": rounded(translation),
        "source_to_target_xy_distance_m": rounded(np.linalg.norm(translation[:2])),
        "source_to_target_height_relation_m": rounded(translation[2]),
        "T_bowl_ramekin": rounded(np.linalg.inv(bowl) @ ramekin),
        "T_eef_bowl": rounded(np.linalg.inv(eef) @ bowl),
        "T_eef_plate": rounded(np.linalg.inv(eef) @ plate),
        "workspace_margins": {
            "source_assembly": {key: rounded(value) for key, value in source_margin.items()},
            "target": {key: rounded(value) for key, value in target_margin.items()},
            "eef": {key: rounded(value) for key, value in eef_margin.items()},
        },
    }
    metrics = (
        float(np.linalg.norm(translation[:2])),
        float(np.linalg.norm(eef[:3, 3] - bowl[:3, 3])),
        float(min(source_margin["minimum_signed_margin_m"], target_margin["minimum_signed_margin_m"], eef_margin["minimum_signed_margin_m"])),
    )
    return canonical_hash(representation), representation, metrics


def rotation_distance(first: np.ndarray, second: np.ndarray) -> float:
    relative = first[:3, :3].T @ second[:3, :3]
    return math.acos(float(np.clip((np.trace(relative) - 1.0) / 2.0, -1.0, 1.0)))


def close(first: dict[str, Any], second: dict[str, Any]) -> bool:
    for key in ("T_world_bowl", "T_world_ramekin", "T_world_plate", "T_world_eef"):
        a, b = np.asarray(first[key]), np.asarray(second[key])
        if np.linalg.norm(a[:3, 3] - b[:3, 3]) > TRANSLATION_TOLERANCE or rotation_distance(a, b) > ROTATION_TOLERANCE:
            return False
    return True


def validate_transform(value: Any) -> bool:
    transform = np.asarray(value, dtype=np.float64)
    rotation = transform[:3, :3]
    return bool(
        transform.shape == (4, 4) and np.isfinite(transform).all()
        and np.allclose(transform[3], [0, 0, 0, 1], atol=1e-9, rtol=0)
        and np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6, rtol=0)
        and abs(float(np.linalg.det(rotation)) - 1.0) <= 1e-6
    )


def main() -> None:
    inventory = read_jsonl("canonical_init_inventory.jsonl")
    geometries = read_jsonl("geometry_fingerprint_rows.jsonl")
    groups_document = read_json("geometry_duplicate_groups.json")
    assignments = read_jsonl("geometry_bin_assignments.jsonl")
    bins = read_json("geometry_bin_protocol.json")
    split = read_json("preregistered_split.json")
    manifest = read_json("preregistered_split_manifest.json")
    historical = read_json("historical_used_rows.json")
    kwargs = {"map_location": "cpu"}
    if "weights_only" in inspect.signature(torch.load).parameters:
        kwargs["weights_only"] = False
    table = np.asarray(torch.load(INIT, **kwargs))  # nosec B614: pinned authoritative file
    by_row = {int(row["canonical_row"]): row for row in inventory}
    geo_by_row = {int(row["canonical_row"]): row for row in geometries}
    assignment_by_row = {int(row["canonical_row"]): row for row in assignments}

    checks: dict[str, bool] = {}
    checks["canonical_inventory_complete_50x92"] = tuple(table.shape) == (50, 92) and sorted(by_row) == list(range(50))
    checks["authoritative_init_file_exact"] = file_hash(INIT) == "06bcf32eb88b0f3b51faf19d5cd4f0a8149024699f695f81673cb99113b32977"
    checks["all_initial_row_identities_recomputed"] = all(
        by_row[index]["initial_state_array_identity_sha256"] == array_hash(table[index])
        and by_row[index]["initial_state_bytes_sha256"] == array_hash(table[index])
        for index in range(50)
    )
    checks["historical_rows_preserved"] = historical["rows"] == list(range(6)) and all(
        by_row[index]["history_status"] == "HISTORICAL_USED_REFERENCE" for index in HISTORICAL
    ) and all(by_row[index]["history_status"] == "UNUSED_CANONICAL_INIT_STATE" for index in range(6, 50))
    checks["task_and_environment_identity_exact"] = len({row["task_definition_identity_sha256"] for row in inventory}) == 1 and next(iter({row["task_definition_identity_sha256"] for row in inventory})) == "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0" and len({row["environment_contract_identity_sha256"] for row in inventory}) == 1
    checks["all_initial_se3_valid"] = all(
        validate_transform(row[key]) for row in inventory
        for key in ("T_world_bowl", "T_world_ramekin", "T_world_plate", "T_world_eef")
    )

    recomputed: dict[int, tuple[str, tuple[float, float, float]]] = {}
    fingerprint_ok = True
    for index in range(50):
        value, representation, metrics = fingerprint(by_row[index])
        recomputed[index] = (value, metrics)
        fingerprint_ok &= value == geo_by_row[index]["state_geometry_fingerprint"]
        fingerprint_ok &= representation == geo_by_row[index]["canonical_rounded_representation"]
    checks["geometry_fingerprints_independently_recomputed"] = fingerprint_ok

    # Independent connected-components duplicate grouping.
    parent = list(range(50))
    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index
    def union(first: int, second: int) -> None:
        a, b = find(first), find(second)
        if a != b:
            parent[max(a, b)] = min(a, b)
    for first in range(50):
        for second in range(first + 1, 50):
            if close(by_row[first], by_row[second]):
                union(first, second)
    components: dict[int, list[int]] = {}
    for index in range(50):
        components.setdefault(find(index), []).append(index)
    expected_members = sorted(sorted(value) for value in components.values())
    published_members = sorted(group["member_rows"] for group in groups_document["groups"])
    checks["duplicate_groups_independently_recomputed"] = expected_members == published_members and len(expected_members) == 50

    unused = [index for index in range(6, 50)]
    bin_order = sorted(unused, key=lambda index: (recomputed[index][1][0], recomputed[index][1][1], -recomputed[index][1][2], geo_by_row[index]["geometry_fingerprint"]))
    expected_bin = {}
    for rank, index in enumerate(bin_order):
        expected_bin[index] = "NEAR_GEOMETRY" if rank < 15 else "MID_GEOMETRY" if rank < 30 else "FAR_GEOMETRY"
    checks["geometry_bins_independently_recomputed"] = bins["near_end_exclusive"] == 15 and bins["mid_end_exclusive"] == 30 and all(assignment_by_row[index]["geometry_bin"] == expected_bin[index] for index in unused)

    unused_fingerprints = sorted(geo_by_row[index]["geometry_fingerprint"] for index in unused)
    expected_split = {
        "discovery": unused_fingerprints[:26],
        "calibration": unused_fingerprints[26:35],
        "locked_geometry_test": unused_fingerprints[35:],
    }
    checks["split_independently_recomputed_26_9_9"] = split["geometry_fingerprints"] == expected_split and split["counts"] == {"discovery": 26, "calibration": 9, "locked_geometry_test": 9}
    flattened = sum((split["geometry_fingerprints"][name] for name in ("discovery", "calibration", "locked_geometry_test")), [])
    checks["no_geometry_leakage_across_split"] = len(flattened) == len(set(flattened)) == 44
    checks["locked_test_excluded_from_current_base_screen"] = not (OUT / "base_screen_branch_rows.jsonl").exists() and split["locked_geometry_test_excluded_from_r1_base_screen"] is True
    checks["bin_and_split_fixed_before_outcomes"] = manifest["zero_execution_counts"]["base_rollouts"] == 0 and manifest["zero_execution_counts"]["policy_inference_requests"] == 0 and not (OUT / "base_screen_state_summary.json").exists()
    checks["zero_forbidden_execution"] = all(value == 0 for value in manifest["zero_execution_counts"].values())
    checks["preregistration_file_hashes_exact"] = all(file_hash(OUT / name) == value for name, value in manifest["files_sha256"].items())
    checks["preregistration_manifest_canonical"] = canonical_hash({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"]
    source_paths = {
        "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json": ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json",
        "F5_TASK5_FAMILY_MANIFEST.json": ROOT / "outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_MANIFEST.json",
        "C3G_OCBS_METHOD_LOCK.json": ROOT / "C3G_OCBS_METHOD_LOCK.json",
        "F6_MULTITASK_SELECTION_BLOCKED.json": ROOT / "F6_MULTITASK_SELECTION_BLOCKED.json",
    }
    checks["historical_source_hashes_unchanged"] = all(file_hash(path) == manifest["source_sha256"][name] for name, path in source_paths.items())
    checks["all_checks_pass"] = all(checks.values())
    result = {
        "schema_version": "c3g_f6_r1_preregistration_independent_validation_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "F6_R1_PREREGISTRATION_INDEPENDENT_VALIDATION_PASS" if checks["all_checks_pass"] else "F6_R1_PREREGISTRATION_INDEPENDENT_VALIDATION_FAIL",
        "validator_imports_builder_or_runner": False,
        "checks": checks,
        "passed_check_count": sum(checks.values()),
        "total_check_count": len(checks),
    }
    (OUT / "preregistered_split_independent_validation.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(result["status"], result["passed_check_count"], result["total_check_count"])
    if not checks["all_checks_pass"]:
        print([key for key, value in checks.items() if not value])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
