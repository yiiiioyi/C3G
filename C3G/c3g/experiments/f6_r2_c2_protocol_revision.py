"""Outcome-blind F6-R2 C2 gate and route-precedence protocol revision."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from c3g.utils.hashing import sha256_file, sha256_json


OUT_NAME = "f6_r2_task5_geometry_generalization"
REVISION_NAME = "c2_outcome_blind_protocol_revision_v1"
OC = "OBJECT_CENTRIC_GEOMETRY_K8"
WORLD = "WORLD_FRAME_GEOMETRY_K8"
BLIND = "MAGNITUDE_MATCHED_BLIND_K8"
RESIDUAL = "OLD_TEMPORAL_RESIDUAL_K8"
FAMILIES = (OC, WORLD, BLIND, RESIDUAL)
DISCOVERY_PARENTS = (31, 26, 9, 19, 18, 28)
CALIBRATION_PARENTS = (27, 15, 38)
LOCKED_ROWS = (7, 12, 16, 23, 25, 30, 33, 37, 41)


class C2RevisionError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise C2RevisionError(f"JSON object required: {path}")
    return value


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _atomic_bytes(path: Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    if path.exists() or temporary.exists():
        raise C2RevisionError(f"fresh atomic output required: {path}")
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_bytes(payload)
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def _source_hashes(root: Path) -> dict[str, str]:
    paths = (
        "c3g/experiments/f6_r2_c2_protocol_revision.py",
        "scripts/run_f6_r2_c2_protocol_revision.py",
        "scripts/validate_f6_r2_c2_protocol_revision.py",
        "tests/test_f6_r2_c2_protocol_revision.py",
    )
    return {path: sha256_file(root / path) for path in paths}


def discovery_route(metrics: Mapping[str, Mapping[str, float | int]], integrity_pass: bool) -> str:
    """Apply the frozen first-match discovery route using aggregate metrics only."""
    if not integrity_pass:
        return "F6_R2_C2_PIPELINE_VALIDATION_FAIL"
    oc, world, blind, residual = (metrics[name] for name in FAMILIES)
    if (
        residual["stable_rescue_geometries"] >= oc["stable_rescue_geometries"]
        and residual["stable_successful_pairs"] >= oc["stable_successful_pairs"]
    ):
        return "F6_R2_C2_GENERATOR_REVISION_REQUIRED_RESIDUAL_PARITY_OR_STRONGER"
    if (
        blind["stable_rescue_geometries"] == oc["stable_rescue_geometries"]
        and abs(blind["stable_successful_pairs"] - oc["stable_successful_pairs"]) <= 2
    ):
        return "F6_R2_C2_GENERIC_PERTURBATION_EXPLANATION"
    if oc["opportunity_at_8"] < 0.25 or oc["stable_rescue_geometries"] < 2:
        return "F6_R2_C2_LOW_OPPORTUNITY_STOP"
    oc_pass = (
        oc["opportunity_at_8"] >= 0.25
        and oc["stable_rescue_geometries"] >= 3
        and oc["stable_rescue_geometries"] - blind["stable_rescue_geometries"] >= 1
        and oc["stable_successful_pairs"] - blind["stable_successful_pairs"] >= 3
        and (
            oc["stable_rescue_geometries"] - world["stable_rescue_geometries"] >= 1
            or oc["stable_successful_pairs"] - world["stable_successful_pairs"] >= 2
        )
    )
    if oc_pass:
        return "F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS"
    if (
        max(oc["opportunity_at_8"], world["opportunity_at_8"]) >= 0.25
        and max(oc["stable_rescue_geometries"], world["stable_rescue_geometries"]) >= 2
    ):
        return "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"
    return "F6_R2_C2_SCIENTIFIC_GATE_FAIL"


def calibration_authorized(discovery_status: str) -> bool:
    return discovery_status in {
        "F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS",
        "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE",
    }


def _truth_table() -> list[dict[str, Any]]:
    def m(oc: tuple[int, int, float], world: tuple[int, int, float], blind: tuple[int, int, float], residual: tuple[int, int, float]) -> dict[str, dict[str, float | int]]:
        return {family: {"stable_rescue_geometries": values[0], "stable_successful_pairs": values[1], "opportunity_at_8": values[2]} for family, values in zip(FAMILIES, (oc, world, blind, residual))}
    cases = [
        ("pipeline", False, m((6, 24, 1.0), (3, 12, 0.5), (4, 10, 2/3), (2, 8, 1/3)), "F6_R2_C2_PIPELINE_VALIDATION_FAIL"),
        ("residual_parity", True, m((6, 24, 1.0), (3, 12, 0.5), (4, 10, 2/3), (6, 24, 1.0)), "F6_R2_C2_GENERATOR_REVISION_REQUIRED_RESIDUAL_PARITY_OR_STRONGER"),
        ("generic", True, m((4, 10, 2/3), (3, 8, 0.5), (4, 9, 2/3), (2, 6, 1/3)), "F6_R2_C2_GENERIC_PERTURBATION_EXPLANATION"),
        ("low", True, m((1, 3, 1/6), (1, 2, 1/6), (0, 0, 0.0), (0, 0, 0.0)), "F6_R2_C2_LOW_OPPORTUNITY_STOP"),
        ("oc_pass", True, m((6, 24, 1.0), (4, 18, 2/3), (4, 10, 2/3), (3, 9, 0.5)), "F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS"),
        ("structured_not_unique", True, m((4, 12, 2/3), (4, 12, 2/3), (2, 6, 1/3), (2, 6, 1/3)), "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"),
        ("scientific_fail", True, m((2, 5, 1/3), (1, 3, 1/6), (1, 3, 1/6), (1, 3, 1/6)), "F6_R2_C2_SCIENTIFIC_GATE_FAIL"),
    ]
    return [{"case": name, "integrity_pass": integrity, "metrics": metrics, "expected_route": expected} for name, integrity, metrics, expected in cases]


def build(root: Path) -> dict[str, Any]:
    root = root.resolve()
    output = root / "outputs" / OUT_NAME
    final = output / REVISION_NAME
    temporary = output / f".{REVISION_NAME}.tmp"
    if final.exists() or temporary.exists():
        raise C2RevisionError("revision output path is not fresh")
    original = _json(output / "F6_R2_PROTOCOL.json")
    original_file_sha = sha256_file(output / "F6_R2_PROTOCOL.json")
    if original_file_sha != "a8972b14005f0c982fd38e7bfc0c0f6b52f58642287c13f2c669afd9443d118e":
        raise C2RevisionError("original frozen protocol file drift")
    if original.get("discovery_gate") is not None or original.get("calibration_gate") is not None:
        raise C2RevisionError("original protocol no longer matches the T0 protocol-incomplete evidence")
    if any((output / name).exists() for name in ("c2_world_branch_rows.jsonl", "c2_residual_branch_rows.jsonl", "discovery_aggregate.json", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json")):
        raise C2RevisionError("outcome-blind revision requires zero C2/calibration outcomes")
    mapping = _jsonl(output / "candidate_family_mapping.jsonl")
    inventories = {
        family: {
            "parents": list(DISCOVERY_PARENTS), "coordinates": 48, "formal_branches": 144,
            "reused_branches": 18, "new_simulator_branches": 126,
        }
        for family in (WORLD, RESIDUAL)
    }
    for family in (WORLD, RESIDUAL):
        rows = [row for row in mapping if row["split"] == "discovery" and row["family_id"] == family]
        if len(rows) != 48 or {(row["canonical_row"], row["candidate_index"]) for row in rows} != {(parent, candidate) for parent in DISCOVERY_PARENTS for candidate in range(8)}:
            raise C2RevisionError(f"mapping inventory mismatch: {family}")
    thresholds = original["final_routes"]
    protocol = {
        "schema_version": "c3g_f6_r2_c2_outcome_blind_protocol_revision_v1",
        "task_id": "F6-R2-C2-PR",
        "status": "F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_READY_VALIDATION_PENDING",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "outcome_blind": True,
        "c2_outcome_files_read": 0,
        "amends_protocol_file_sha256": original_file_sha,
        "amends_protocol_embedded_sha256": original["protocol_sha256"],
        "frozen_input_sha256": {
            "candidate_mapping": sha256_file(output / "candidate_family_mapping.jsonl"),
            "parent_inventory": sha256_file(output / "selected_parent_inventory.json"),
            "c1_route": sha256_file(output / "F6_R2_C1_ROUTE.json"),
            "c1_validation": sha256_file(output / "c1_independent_validation_recovery_attempt_2/F6_R2_C1_INDEPENDENT_VALIDATION.json"),
            "c1_post_publication_audit": sha256_file(output / "c1_independent_validation_recovery_attempt_2/F6_R2_C1_POST_PUBLICATION_AUDIT.json"),
        },
        "parents": {"discovery": list(DISCOVERY_PARENTS), "calibration": list(CALIBRATION_PARENTS), "locked": list(LOCKED_ROWS)},
        "families_in_execution_order": [WORLD, RESIDUAL],
        "inventories": inventories,
        "comparison_metrics": {
            "per_family": ["terminal_successes", "branch_success_rate", "stable_candidate_pairs", "stable_successful_pairs", "stable_rescue_geometries", "opportunity_at_8", "successful_candidates_by_parent", "failure_mechanism_counts", "effective_k_by_parent", "infrastructure_failures", "policy_rejections", "post_terminal_violations"],
            "pairwise": ["oc_vs_blind", "oc_vs_world", "oc_vs_residual", "world_vs_residual"],
            "four_family": ["stable_pair_overlap", "family_only_success_pairs", "parent_family_coverage", "pair_level_ties", "pair_level_exclusive_success"],
            "stable_definition": {"repeats": 3, "required_repeat_ids": [0, 1, 2], "all_frozen_stable_fields_exact": True, "all_three_terminal_success_for_success": True},
        },
        "threshold_authority": thresholds,
        "discovery_integrity_gate": {
            "families": list(FAMILIES), "parents": 6, "coordinates_per_family": 48,
            "formal_branches_per_family": 144, "effective_k_per_parent": 8,
            "requirements": {"missing_duplicate_extra_branches": 0, "infrastructure_failures": 0, "policy_rejections": 0, "post_terminal_violations": 0, "service_identity_drift": False, "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training": 0, "selector_training": 0},
        },
        "discovery_gate": {
            "route_algorithm": "FIRST_MATCH_WINS",
            "route_precedence": [
                "F6_R2_C2_PIPELINE_VALIDATION_FAIL",
                "F6_R2_C2_GENERATOR_REVISION_REQUIRED_RESIDUAL_PARITY_OR_STRONGER",
                "F6_R2_C2_GENERIC_PERTURBATION_EXPLANATION",
                "F6_R2_C2_LOW_OPPORTUNITY_STOP",
                "F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS",
                "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE",
                "F6_R2_C2_SCIENTIFIC_GATE_FAIL"
            ],
            "residual_parity_or_stronger": {"rescue_geometries_gte_oc": True, "stable_successful_pairs_gte_oc": True},
            "generic_perturbation": thresholds["generic_perturbation"],
            "low_opportunity": thresholds["low_opportunity"],
            "object_centric": {key: value for key, value in thresholds["object_centric"].items() if key != "minimum_calibration_oc_only_pairs"},
            "structured_geometry_not_oc_unique": {"minimum_opportunity_at_8": thresholds["low_opportunity"]["maximum_opportunity_exclusive"], "minimum_rescue_geometries": thresholds["low_opportunity"]["minimum_rescue_geometries"], "eligible_families": [OC, WORLD]},
            "calibration_authorized_routes": ["F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS", "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"],
            "truth_table": _truth_table(),
        },
        "calibration_gate": {
            "execution_requires_discovery_route_in": ["F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS", "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"],
            "inventory": {"parents": 3, "families": 4, "coordinates": 96, "formal_branches": 288, "reused_branches": 36, "new_simulator_branches": 252},
            "integrity_requirements": {"effective_k_per_parent": 8, "stable_repeats": 3, "infrastructure_failures": 0, "policy_rejections": 0, "post_terminal_violations": 0, "locked_geometry_branches": 0},
            "object_centric_confirmation": {"minimum_calibration_oc_only_pairs": thresholds["object_centric"]["minimum_calibration_oc_only_pairs"]},
            "route_precedence": ["F6_R2_CALIBRATION_PIPELINE_FAIL", "F6_R2_CALIBRATION_RESIDUAL_PARITY_GENERATOR_REVISION_REQUIRED", "F6_R2_CALIBRATION_OBJECT_CENTRIC_CONFIRMATION_PASS", "F6_R2_CALIBRATION_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE", "F6_R2_CALIBRATION_SCIENTIFIC_FAIL"],
            "locked_test_authorized": False,
        },
        "claim_boundary": {
            "c2_discovery_only": "May report discovery-set four-family comparisons and the selected discovery route only; no calibration, locked-geometry, unseen-geometry, or multitask generalization claim.",
            "object_centric_unique_claim_requires": ["F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS", "F6_R2_CALIBRATION_OBJECT_CENTRIC_CONFIRMATION_PASS", "future separately preregistered locked-geometry evidence"],
            "structured_geometry_route": "Supports geometry/basin-steering evidence while explicitly withholding an object-centric-coordinate uniqueness claim.",
            "generator_revision_route": "Stops the object-centric generator claim; Critic/Selector training remains forbidden.",
            "calibration_pass": "Does not authorize locked geometry without a separate protocol and authorization.",
        },
        "execution_boundaries_for_revision": {"simulator_resets": 0, "environment_steps": 0, "provider_requests": 0, "world_branches": 0, "old_residual_branches": 0, "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training": 0, "selector_training": 0},
        "automatic_retry": False,
        "source_sha256": _source_hashes(root),
    }
    protocol["revision_sha256"] = sha256_json(protocol)
    temporary.mkdir(parents=True)
    try:
        (temporary / "F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION.json").write_text(json.dumps(protocol, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (temporary / "F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION.md").write_text("# F6-R2 C2 outcome-blind protocol revision\n\nThis versioned amendment freezes C2 comparison metrics, discovery/calibration gates, first-match route precedence, and claim boundaries before any C2 outcome exists.\n", encoding="utf-8")
        files = {path.name: sha256_file(path) for path in sorted(temporary.iterdir())}
        manifest = {"schema_version": "c3g_f6_r2_c2_protocol_revision_manifest_v1", "status": protocol["status"], "files_sha256": files, "source_sha256": protocol["source_sha256"], "automatic_retry": False}
        manifest["manifest_sha256"] = sha256_json(manifest)
        (temporary / "F6_R2_C2_PROTOCOL_REVISION_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(final)
    except Exception:
        failed = output / f".{REVISION_NAME}.failed"
        if temporary.exists() and not failed.exists():
            temporary.replace(failed)
        raise
    return protocol
