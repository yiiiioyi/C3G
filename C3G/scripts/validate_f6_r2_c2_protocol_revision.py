#!/usr/bin/env python3
"""Independent validator for the outcome-blind F6-R2 C2 protocol revision.

This script deliberately does not import the revision builder or any C2 runner,
aggregation, report, or route implementation.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
REVISION = OUT / "c2_outcome_blind_protocol_revision_v1"
ATTEMPT_NAME = "c2_protocol_revision_independent_validation_attempt_1"
OC = "OBJECT_CENTRIC_GEOMETRY_K8"
WORLD = "WORLD_FRAME_GEOMETRY_K8"
BLIND = "MAGNITUDE_MATCHED_BLIND_K8"
RESIDUAL = "OLD_TEMPORAL_RESIDUAL_K8"
FAMILIES = (OC, WORLD, BLIND, RESIDUAL)


def h(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def j(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"JSON object required: {path}")
    return value


def independent_route(metrics: Mapping[str, Mapping[str, float | int]], integrity: bool) -> str:
    if not integrity:
        return "F6_R2_C2_PIPELINE_VALIDATION_FAIL"
    oc, world, blind, residual = (metrics[name] for name in FAMILIES)
    if residual["stable_rescue_geometries"] >= oc["stable_rescue_geometries"] and residual["stable_successful_pairs"] >= oc["stable_successful_pairs"]:
        return "F6_R2_C2_GENERATOR_REVISION_REQUIRED_RESIDUAL_PARITY_OR_STRONGER"
    if blind["stable_rescue_geometries"] == oc["stable_rescue_geometries"] and abs(blind["stable_successful_pairs"] - oc["stable_successful_pairs"]) <= 2:
        return "F6_R2_C2_GENERIC_PERTURBATION_EXPLANATION"
    if oc["opportunity_at_8"] < 0.25 or oc["stable_rescue_geometries"] < 2:
        return "F6_R2_C2_LOW_OPPORTUNITY_STOP"
    if (
        oc["opportunity_at_8"] >= 0.25 and oc["stable_rescue_geometries"] >= 3
        and oc["stable_rescue_geometries"] - blind["stable_rescue_geometries"] >= 1
        and oc["stable_successful_pairs"] - blind["stable_successful_pairs"] >= 3
        and (oc["stable_rescue_geometries"] - world["stable_rescue_geometries"] >= 1 or oc["stable_successful_pairs"] - world["stable_successful_pairs"] >= 2)
    ):
        return "F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS"
    if max(oc["opportunity_at_8"], world["opportunity_at_8"]) >= 0.25 and max(oc["stable_rescue_geometries"], world["stable_rescue_geometries"]) >= 2:
        return "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"
    return "F6_R2_C2_SCIENTIFIC_GATE_FAIL"


def main() -> None:
    final = OUT / ATTEMPT_NAME
    temporary = OUT / f".{ATTEMPT_NAME}.tmp"
    if final.exists() or temporary.exists():
        raise RuntimeError("validation attempt path must be fresh")
    protocol_path = REVISION / "F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION.json"
    manifest_path = REVISION / "F6_R2_C2_PROTOCOL_REVISION_MANIFEST.json"
    protocol, manifest = j(protocol_path), j(manifest_path)
    original = j(OUT / "F6_R2_PROTOCOL.json")
    thresholds = original["final_routes"]
    checks: dict[str, bool] = {}
    checks["revision_manifest_self_hash"] = manifest["manifest_sha256"] == h({key: value for key, value in manifest.items() if key != "manifest_sha256"})
    checks["revision_manifest_files_exact"] = all(f(REVISION / name) == expected for name, expected in manifest["files_sha256"].items())
    checks["revision_self_hash"] = protocol["revision_sha256"] == h({key: value for key, value in protocol.items() if key != "revision_sha256"})
    checks["source_hashes_exact"] = all(f(ROOT / name) == expected for name, expected in protocol["source_sha256"].items())
    checks["original_protocol_identity_exact"] = protocol["amends_protocol_file_sha256"] == f(OUT / "F6_R2_PROTOCOL.json") == "a8972b14005f0c982fd38e7bfc0c0f6b52f58642287c13f2c669afd9443d118e" and protocol["amends_protocol_embedded_sha256"] == original["protocol_sha256"]
    checks["outcome_blind_and_zero_outcome_files"] = protocol["outcome_blind"] is True and protocol["c2_outcome_files_read"] == 0 and not any((OUT / name).exists() for name in ("c2_world_branch_rows.jsonl", "c2_residual_branch_rows.jsonl", "discovery_aggregate.json", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json"))
    checks["parent_boundaries_exact"] = protocol["parents"] == {"discovery": [31, 26, 9, 19, 18, 28], "calibration": [27, 15, 38], "locked": [7, 12, 16, 23, 25, 30, 33, 37, 41]}
    expected_inventory = {"parents": [31, 26, 9, 19, 18, 28], "coordinates": 48, "formal_branches": 144, "reused_branches": 18, "new_simulator_branches": 126}
    checks["c2_inventory_and_order_exact"] = protocol["families_in_execution_order"] == [WORLD, RESIDUAL] and protocol["inventories"] == {WORLD: expected_inventory, RESIDUAL: expected_inventory}
    checks["comparison_metrics_complete"] = set(protocol["comparison_metrics"]["per_family"]) == {"terminal_successes", "branch_success_rate", "stable_candidate_pairs", "stable_successful_pairs", "stable_rescue_geometries", "opportunity_at_8", "successful_candidates_by_parent", "failure_mechanism_counts", "effective_k_by_parent", "infrastructure_failures", "policy_rejections", "post_terminal_violations"} and set(protocol["comparison_metrics"]["pairwise"]) == {"oc_vs_blind", "oc_vs_world", "oc_vs_residual", "world_vs_residual"} and len(protocol["comparison_metrics"]["four_family"]) == 5
    checks["stable_definition_unchanged"] = protocol["comparison_metrics"]["stable_definition"] == {"repeats": 3, "required_repeat_ids": [0, 1, 2], "all_frozen_stable_fields_exact": True, "all_three_terminal_success_for_success": True}
    checks["thresholds_reused_without_numeric_change"] = protocol["threshold_authority"] == thresholds and protocol["discovery_gate"]["generic_perturbation"] == thresholds["generic_perturbation"] and protocol["discovery_gate"]["low_opportunity"] == thresholds["low_opportunity"] and protocol["calibration_gate"]["object_centric_confirmation"]["minimum_calibration_oc_only_pairs"] == thresholds["object_centric"]["minimum_calibration_oc_only_pairs"]
    expected_precedence = ["F6_R2_C2_PIPELINE_VALIDATION_FAIL", "F6_R2_C2_GENERATOR_REVISION_REQUIRED_RESIDUAL_PARITY_OR_STRONGER", "F6_R2_C2_GENERIC_PERTURBATION_EXPLANATION", "F6_R2_C2_LOW_OPPORTUNITY_STOP", "F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS", "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE", "F6_R2_C2_SCIENTIFIC_GATE_FAIL"]
    checks["discovery_route_precedence_total_unique"] = protocol["discovery_gate"]["route_algorithm"] == "FIRST_MATCH_WINS" and protocol["discovery_gate"]["route_precedence"] == expected_precedence and len(set(expected_precedence)) == 7
    truth = protocol["discovery_gate"]["truth_table"]
    checks["independent_truth_table_recompute"] = len(truth) == 7 and all(independent_route(row["metrics"], row["integrity_pass"]) == row["expected_route"] for row in truth) and {row["expected_route"] for row in truth} == set(expected_precedence)
    checks["calibration_authorization_is_explicit"] = protocol["discovery_gate"]["calibration_authorized_routes"] == ["F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS", "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"] and protocol["calibration_gate"]["execution_requires_discovery_route_in"] == protocol["discovery_gate"]["calibration_authorized_routes"]
    checks["calibration_inventory_and_gate_frozen"] = protocol["calibration_gate"]["inventory"] == {"parents": 3, "families": 4, "coordinates": 96, "formal_branches": 288, "reused_branches": 36, "new_simulator_branches": 252} and protocol["calibration_gate"]["locked_test_authorized"] is False and len(protocol["calibration_gate"]["route_precedence"]) == 5
    claim = protocol["claim_boundary"]
    checks["claim_boundary_complete"] = set(claim) == {"c2_discovery_only", "object_centric_unique_claim_requires", "structured_geometry_route", "generator_revision_route", "calibration_pass"} and "future separately preregistered locked-geometry evidence" in claim["object_centric_unique_claim_requires"]
    checks["revision_zero_execution"] = all(value == 0 for value in protocol["execution_boundaries_for_revision"].values())
    checks["automatic_retry_false"] = protocol["automatic_retry"] is False and manifest["automatic_retry"] is False
    checks["c1_authority_still_pass"] = j(OUT / "F6_R2_C1_ROUTE.json")["status"] == "F6_R2_C2_WORLD_RESIDUAL_AUTHORIZED_NOT_RUN" and j(OUT / "c1_independent_validation_recovery_attempt_2/F6_R2_C1_INDEPENDENT_VALIDATION.json")["status"] == "F6_R2_C1_INDEPENDENT_VALIDATION_PASS"
    checks["t0_hard_stop_evidence_preserved"] = j(OUT / "F6_R2_C2_PROTOCOL_INCOMPLETE.json")["status"] == "F6_R2_C2_PROTOCOL_INCOMPLETE"
    passed = all(checks.values())
    result = {
        "schema_version": "c3g_f6_r2_c2_protocol_revision_independent_validation_v1",
        "status": "F6_R2_C2_PROTOCOL_REVISION_INDEPENDENT_VALIDATION_PASS" if passed else "F6_R2_C2_PROTOCOL_REVISION_INDEPENDENT_VALIDATION_FAIL",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "validator_imports_revision_builder_runner_aggregation_or_route": False,
        "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks),
        "validated_revision_sha256": protocol["revision_sha256"],
        "execution_boundaries": {"simulator_resets": 0, "environment_steps": 0, "provider_requests": 0, "world_branches": 0, "old_residual_branches": 0, "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training": 0, "selector_training": 0},
    }
    result["validation_sha256"] = h(result)
    temporary.mkdir(parents=True)
    try:
        (temporary / "F6_R2_C2_PROTOCOL_REVISION_INDEPENDENT_VALIDATION.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (temporary / "F6_R2_C2_PROTOCOL_REVISION_INDEPENDENT_VALIDATION.md").write_text(f"# F6-R2 C2 protocol-revision independent validation\n\nStatus: `{result['status']}`. Checks: {result['passed_check_count']}/{result['total_check_count']}. No simulator or provider execution occurred.\n", encoding="utf-8")
        files = {path.name: f(path) for path in sorted(temporary.iterdir())}
        bundle = {"schema_version": "c3g_f6_r2_c2_protocol_revision_validation_manifest_v1", "status": result["status"], "files_sha256": files, "automatic_retry": False}
        bundle["manifest_sha256"] = h(bundle)
        (temporary / "F6_R2_C2_PROTOCOL_REVISION_VALIDATION_MANIFEST.json").write_text(json.dumps(bundle, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(final)
    except Exception:
        failed = OUT / f".{ATTEMPT_NAME}.failed"
        if temporary.exists() and not failed.exists():
            temporary.replace(failed)
        raise
    if not passed:
        raise SystemExit(1)
    route = {
        "schema_version": "c3g_f6_r2_c2_t0_reauthorization_route_v1",
        "status": "F6_R2_C2_T0_REAUTHORIZED_NOT_RUN",
        "protocol_revision": "outputs/f6_r2_task5_geometry_generalization/c2_outcome_blind_protocol_revision_v1/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION.json",
        "protocol_revision_sha256": f(protocol_path),
        "independent_validation": "outputs/f6_r2_task5_geometry_generalization/c2_protocol_revision_independent_validation_attempt_1/F6_R2_C2_PROTOCOL_REVISION_INDEPENDENT_VALIDATION.json",
        "independent_validation_sha256": f(final / "F6_R2_C2_PROTOCOL_REVISION_INDEPENDENT_VALIDATION.json"),
        "next_authorized_action": "RUN_F6_R2_C2_T0_ONLY_IN_A_SEPARATE_TASK",
        "c2_world_residual": "AUTHORIZED_NOT_RUN",
        "calibration": "NOT_AUTHORIZED_PENDING_DISCOVERY_GATE",
        "locked_geometry": "NOT_AUTHORIZED",
        "execution_boundaries": result["execution_boundaries"],
    }
    route["route_sha256"] = h(route)
    route_path = OUT / "F6_R2_C2_T0_REAUTHORIZATION_ROUTE.json"
    route_tmp = OUT / ".F6_R2_C2_T0_REAUTHORIZATION_ROUTE.json.tmp"
    if route_path.exists() or route_tmp.exists():
        raise RuntimeError("reauthorization route path must be fresh")
    route_tmp.write_text(json.dumps(route, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    route_tmp.replace(route_path)
    print(result["status"], result["passed_check_count"], result["total_check_count"], route["status"])


if __name__ == "__main__":
    main()
