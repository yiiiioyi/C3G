#!/usr/bin/env python3
"""Independent offline validator for the F7 Generator V1 / label preflight.

Deliberately does not import the F7 builder.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "outputs/f7_generator_v1_label_preflight_v1"
VALIDATION_DIR = PACKAGE / "independent_validation_v1"
ROUTE_PATH = PACKAGE / "F7_B_HARM_COLLECTION_ROUTE.json"
FINAL = "F7_B_HARM_COLLECTION_AUTHORIZED_NOT_RUN"
FAMILIES = (
    "OBJECT_CENTRIC_GEOMETRY_K8",
    "WORLD_FRAME_GEOMETRY_K8",
    "MAGNITUDE_MATCHED_BLIND_K8",
    "OLD_TEMPORAL_RESIDUAL_K8",
)
FAMILY_FILES = {
    "OBJECT_CENTRIC_GEOMETRY_K8": "c1_oc_branch_rows.jsonl",
    "WORLD_FRAME_GEOMETRY_K8": "c2_world_branch_rows.jsonl",
    "MAGNITUDE_MATCHED_BLIND_K8": "c1_blind_branch_rows.jsonl",
    "OLD_TEMPORAL_RESIDUAL_K8": "c2_residual_branch_rows.jsonl",
}
FEATURES = ("source_target_xy_distance_m", "initial_eef_to_bowl_distance_m", "minimum_workspace_margin_m")
BIN_RANK = {"FAR_GEOMETRY": 0, "MID_GEOMETRY": 1, "NEAR_GEOMETRY": 2}


def payload(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest_value(value: Any) -> str:
    return hashlib.sha256(payload(value)).hexdigest()


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load(path: Path) -> Any:
    return json.loads(path.read_text())


def load_lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def check_document(path: Path) -> dict[str, Any]:
    doc = load(path)
    expected = doc.pop("document_sha256")
    if digest_value(doc) != expected:
        raise RuntimeError(f"document self-hash mismatch: {path.name}")
    doc["document_sha256"] = expected
    return doc


def independent_success_rows() -> list[int]:
    f6r1 = ROOT / "outputs/f6_r1_task5_geometry_expansion"
    geometry_rows = load_lines(f6r1 / "geometry_fingerprint_rows.jsonl")
    geometry = {row["canonical_row"]: row for row in geometry_rows}
    success = load(f6r1 / "stable_success_geometry_inventory.json")
    eligible = {row["canonical_row"]: row for row in success["rows"] if row["split"] == "discovery" and row["status"] == "STABLE_SUCCESS_3_OF_3"}
    failure = load(ROOT / "outputs/f6_r2_task5_geometry_generalization/selected_parent_inventory.json")
    failure = [row for row in failure["rows"] if row["split"] == "discovery"]
    if [row["canonical_row"] for row in failure] != [31, 26, 9, 19, 18, 28] or len(eligible) != 13:
        raise RuntimeError("independent parent inventory mismatch")
    minima = {key: min(row[key] for row in geometry_rows) for key in FEATURES}
    maxima = {key: max(row[key] for row in geometry_rows) for key in FEATURES}
    chosen: list[int] = []
    for source_inventory in failure:
        source = geometry[source_inventory["canonical_row"]]

        def key(row_id: int) -> tuple[Any, ...]:
            candidate = geometry[row_id]
            squared = sum(((source[name] - candidate[name]) / (maxima[name] - minima[name])) ** 2 for name in FEATURES)
            return (
                abs(BIN_RANK[source_inventory["geometry_bin"]] - BIN_RANK[eligible[row_id]["geometry_bin"]]),
                round(squared, 15),
                eligible[row_id]["geometry_fingerprint"],
                row_id,
            )

        selected = min(eligible, key=key)
        chosen.append(selected)
        del eligible[selected]
    return chosen


def independent_label_counts() -> tuple[dict[str, int], dict[str, dict[str, int]]]:
    f6r2 = ROOT / "outputs/f6_r2_task5_geometry_generalization"
    grouped: dict[tuple[int, str, int], list[bool]] = defaultdict(list)
    for family, filename in FAMILY_FILES.items():
        rows = load_lines(f6r2 / filename)
        if len(rows) != 144:
            raise RuntimeError(f"independent row count mismatch: {family}")
        for row in rows:
            if row["family_id"] != family or row["split"] != "discovery" or row["repeat"] not in (0, 1, 2):
                raise RuntimeError(f"independent coordinate mismatch: {family}")
            if row["post_terminal_env_step_count"] or row["post_terminal_provider_request_count"] or row["service_identity_drift"] or row["automatic_retry"]:
                raise RuntimeError(f"forbidden branch condition: {family}")
            grouped[(row["canonical_row"], family, row["candidate_index"])].append(bool(row["terminal_success"]))
    if len(grouped) != 192 or any(len(v) != 3 or len(set(v)) != 1 for v in grouped.values()):
        raise RuntimeError("independent pair stability mismatch")
    counts: Counter[str] = Counter()
    families: dict[str, Counter[str]] = {family: Counter() for family in FAMILIES}
    for (row_id, family, candidate), outcomes in grouped.items():
        base = grouped[(row_id, family, 0)][0]
        result = outcomes[0]
        label = "SAME_SUCCESS" if base and result else "HARM" if base else "RESCUE" if result else "SAME_FAILURE"
        counts[label] += 1
        families[family][label] += 1
    names = ("RESCUE", "HARM", "SAME_SUCCESS", "SAME_FAILURE", "UNSTABLE")
    return ({name: counts[name] for name in names}, {family: {name: families[family][name] for name in names} for family in FAMILIES})


def main() -> None:
    if VALIDATION_DIR.exists() or ROUTE_PATH.exists():
        raise RuntimeError("versioned validation or route already exists")
    freeze = check_document(PACKAGE / "F7_A_GENERATOR_V1_FREEZE.json")
    labels = check_document(PACKAGE / "F7_B_COUNTERFACTUAL_LABEL_PROTOCOL.json")
    workload = check_document(PACKAGE / "F7_B_HARM_WORKLOAD.json")
    manifest = load(PACKAGE / "F7_PREFLIGHT_MANIFEST.json")
    manifest_hash = manifest.pop("manifest_sha256")
    manifest_ok = digest_value(manifest) == manifest_hash
    manifest["manifest_sha256"] = manifest_hash

    checks: dict[str, bool] = {}
    checks["manifest_self_hash"] = manifest_ok
    manifest_files = {row["name"]: row for row in manifest["files"]}
    checks["package_file_hashes"] = all(
        name in manifest_files and digest_file(PACKAGE / name) == manifest_files[name]["sha256"]
        for name in ("F7_A_GENERATOR_V1_FREEZE.json", "F7_B_COUNTERFACTUAL_LABEL_PROTOCOL.json", "F7_B_HARM_WORKLOAD.json")
    )
    route = load(ROOT / "outputs/f6_r2_task5_geometry_generalization/F6_R2_C2_DISCOVERY_ROUTE.json")
    route_hash = route.pop("route_sha256")
    checks["f6_route_frozen"] = digest_value(route) == route_hash and route["status"] == "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"
    checks["claim_boundary_exact"] = freeze["claim_boundary"] == route["claim_boundary"]
    checks["calibration_locked_zero"] = freeze["stage_boundaries"]["calibration"] == "AUTHORIZED_BUT_INTENTIONALLY_NOT_RUN_IN_F7_PREFLIGHT" and freeze["stage_boundaries"]["locked_geometry"] == "NOT_RUN_NOT_AUTHORIZED"
    checks["forbidden_counts_zero"] = all(value == 0 for value in manifest["forbidden_execution_counts"].values()) and all(freeze["stage_boundaries"][key] == 0 for key in ("simulator_rollouts", "provider_requests", "anchor_bank_mutations"))

    evidence_locks = freeze["discovery_raw_evidence"]["files"]
    checks["raw_evidence_576"] = freeze["discovery_raw_evidence"]["formal_branch_count"] == 576 and sum(freeze["discovery_raw_evidence"]["family_branch_counts"].values()) == 576
    checks["raw_evidence_hashes"] = all(digest_file(ROOT / row["path"]) == row["sha256"] for row in evidence_locks)
    mapping_lock = freeze["generator_v1"]["candidate_mapping"]
    mapping_rows = load_lines(ROOT / mapping_lock["path"])
    checks["mapping_288_unique"] = digest_file(ROOT / mapping_lock["path"]) == mapping_lock["sha256"] and len(mapping_rows) == 288 and len({row["coordinate_id"] for row in mapping_rows}) == 288
    checks["families_exact"] = tuple(freeze["generator_v1"]["families"]) == FAMILIES

    bank = freeze["generator_v1"]["anchor_bank_snapshot"]
    current_files = []
    bank_dir = ROOT / bank["path"]
    for path in sorted(p for p in bank_dir.rglob("*") if p.is_file()):
        current_files.append({"path": path.resolve().relative_to(ROOT.resolve()).as_posix(), "bytes": path.stat().st_size, "sha256": digest_file(path)})
    checks["anchor_bank_tree_frozen"] = len(current_files) == bank["file_count"] and digest_value(current_files) == bank["tree_sha256"]

    expected_success = independent_success_rows()
    published_success = [row["canonical_row"] for row in freeze["base_success_parents"]]
    checks["success_geometry_match_independent"] = expected_success == published_success == [20, 13, 6, 24, 49, 35]
    checks["selection_outcome_blind"] = freeze["base_success_selection_rule"]["candidate_outcome_fields_read"] == 0 and all(row["candidate_outcome_fields_read"] == 0 for row in freeze["base_success_parents"])
    checks["success_boundaries_frozen"] = all(row["parent_snapshot"]["decision_index"] == 0 and row["parent_snapshot"]["environment_timestep"] == 10 and row["parent_snapshot"]["remaining_horizon"] == 390 for row in freeze["base_success_parents"])
    checks["k4_outcome_blind_exact"] = freeze["k4_freeze"]["selected_candidate_indices"] == [0, 1, 2, 7] and freeze["k4_freeze"]["candidate_outcome_fields_read"] == 0

    independent_counts, independent_families = independent_label_counts()
    audit = labels["existing_base_failure_audit"]
    checks["existing_labels_independent"] = audit["label_counts"] == independent_counts == {"RESCUE": 59, "HARM": 0, "SAME_SUCCESS": 0, "SAME_FAILURE": 133, "UNSTABLE": 0}
    checks["family_labels_independent"] = audit["family_label_counts"] == independent_families
    checks["label_protocol_complete"] = [row["label"] for row in labels["truth_table"]] == ["RESCUE", "HARM", "SAME_SUCCESS", "SAME_FAILURE", "UNSTABLE", "UNSTABLE"]

    checks["workload_arithmetic"] = workload["formal_branch_count"] == 6 * 4 * 4 * 3 == 288 and workload["reuse_branch_registrations"] == 6 * 4 * 1 * 3 == 72 and workload["new_simulator_branches"] == 6 * 4 * 3 * 3 == 216
    checks["future_output_absent"] = not (ROOT / workload["planned_paths"]["root"]).exists()
    checks["current_execution_zero"] = all(value == 0 for value in workload["current_execution"].values())
    checks["t0_complete"] = len(workload["t0_conditions"]) == 7 and "does not import" in workload["t0_conditions"][5]
    checks["final_status_exact"] = workload["status"] == FINAL
    if not all(checks.values()):
        failed = [name for name, passed in checks.items() if not passed]
        raise RuntimeError(f"independent validation failed closed: {failed}")

    validation = {
        "schema_version": "c3g_f7_generator_v1_label_preflight_independent_validation_v1",
        "status": "PASS",
        "checks_passed": len(checks),
        "checks_total": len(checks),
        "checks": checks,
        "independent_success_parent_rows": expected_success,
        "independent_existing_label_counts": independent_counts,
        "workload": {"formal": 288, "reuse": 72, "new": 216},
        "execution_boundary": {"simulator_rollouts": 0, "provider_requests": 0, "calibration": 0, "locked": 0},
    }
    validation["validation_sha256"] = digest_value(validation)
    VALIDATION_DIR.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".independent_validation_v1.", dir=VALIDATION_DIR.parent))
    validation_path = staging / "F7_PREFLIGHT_INDEPENDENT_VALIDATION.json"
    validation_path.write_bytes(payload(validation) + b"\n")
    validation_manifest = {
        "schema_version": "c3g_f7_preflight_validation_manifest_v1",
        "status": "PASS",
        "files": [{"name": validation_path.name, "bytes": validation_path.stat().st_size, "sha256": digest_file(validation_path)}],
    }
    validation_manifest["manifest_sha256"] = digest_value(validation_manifest)
    (staging / "F7_PREFLIGHT_VALIDATION_MANIFEST.json").write_bytes(payload(validation_manifest) + b"\n")
    os.replace(staging, VALIDATION_DIR)

    final_route = {
        "schema_version": "c3g_f7_b_harm_collection_route_v1",
        "status": FINAL,
        "f7_a_generator_v1": "PERMANENTLY_FROZEN",
        "base_failure_label_audit": "PASS_192_OF_192_PAIRS_576_OF_576_RAW_BRANCHES",
        "base_success_parent_selection": "PASS_6_OF_6_OUTCOME_BLIND_GEOMETRY_MATCH",
        "k4": "FROZEN_INDICES_0_1_2_7",
        "harm_workload": "288_FORMAL_72_REUSE_216_NEW",
        "independent_validation": "PASS",
        "validation_artifact": (VALIDATION_DIR / validation_path.name).resolve().relative_to(ROOT.resolve()).as_posix(),
        "validation_artifact_sha256": digest_file(VALIDATION_DIR / validation_path.name),
        "calibration": "AUTHORIZED_BUT_INTENTIONALLY_NOT_RUN",
        "locked_geometry": "NOT_RUN",
        "claim_boundary": labels["claim_boundary"],
        "simulator_rollouts": 0,
        "provider_requests": 0,
        "automatic_retry": False,
    }
    final_route["route_sha256"] = digest_value(final_route)
    temporary_route = PACKAGE / ".F7_B_HARM_COLLECTION_ROUTE.json.tmp"
    temporary_route.write_bytes(payload(final_route) + b"\n")
    os.replace(temporary_route, ROUTE_PATH)
    print(json.dumps({"status": FINAL, "checks": f"{len(checks)}/{len(checks)}", "route": str(ROUTE_PATH)}, sort_keys=True))


if __name__ == "__main__":
    main()
