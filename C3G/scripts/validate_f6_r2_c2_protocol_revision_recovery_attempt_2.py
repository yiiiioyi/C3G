#!/usr/bin/env python3
"""Independent validation of the single F6-R2 C2 protocol recovery attempt 2."""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
SOURCE = OUT / "c2_outcome_blind_protocol_revision_v1/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION.json"
RECOVERY_DIR = OUT / "c2_outcome_blind_protocol_revision_recovery_attempt_2"
RECOVERY = RECOVERY_DIR / "F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json"
ATTEMPT_NAME = "c2_protocol_revision_independent_validation_attempt_2"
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
    if world["opportunity_at_8"] >= 0.25 and world["stable_rescue_geometries"] >= 2:
        return "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"
    return "F6_R2_C2_SCIENTIFIC_GATE_FAIL"


def scientific_content(value: dict[str, Any]) -> dict[str, Any]:
    normalized = copy.deepcopy(value)
    for key in ("schema_version", "task_id", "status", "created_at_utc", "source_sha256", "revision_sha256", "recovery"):
        normalized.pop(key, None)
    return normalized


def main() -> None:
    final = OUT / ATTEMPT_NAME
    temporary = OUT / f".{ATTEMPT_NAME}.tmp"
    route_path = OUT / "F6_R2_C2_T0_REAUTHORIZATION_ROUTE.json"
    route_tmp = OUT / ".F6_R2_C2_T0_REAUTHORIZATION_ROUTE.json.tmp"
    if final.exists() or temporary.exists() or route_path.exists() or route_tmp.exists():
        raise RuntimeError("attempt-2 validation/route paths must be fresh")
    source, recovered = j(SOURCE), j(RECOVERY)
    manifest = j(RECOVERY_DIR / "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_MANIFEST.json")
    failure = j(OUT / "F6_R2_C2_PROTOCOL_REVISION_VALIDATION_FAILURE.json")
    attempt1 = j(OUT / "c2_protocol_revision_independent_validation_attempt_1/F6_R2_C2_PROTOCOL_REVISION_INDEPENDENT_VALIDATION.json")
    checks: dict[str, bool] = {}
    checks["attempt_1_failure_preserved_exact"] = f(SOURCE) == "ffbc965aafd07674cd9af7bfa079bc4463c516d910794b1e2838c4afe35937f4" and f(OUT / "F6_R2_C2_PROTOCOL_REVISION_VALIDATION_FAILURE.json") == "d556af5a69de3520730cdcfd8d64f41a9fb287e704373a888db987846dd96544" and attempt1["status"] == "F6_R2_C2_PROTOCOL_REVISION_INDEPENDENT_VALIDATION_FAIL" and attempt1["passed_check_count"] == 19 and attempt1["total_check_count"] == 20
    checks["recovery_authorization_exact"] = recovered["recovery"]["attempt_index"] == 2 and recovered["recovery"]["authorized_once"] is True and recovered["recovery"]["automatic_retry"] is False and failure["next_required_authorization"].startswith("One validator-recovery protocol amendment")
    checks["recovery_manifest_self_hash"] = manifest["manifest_sha256"] == h({key: value for key, value in manifest.items() if key != "manifest_sha256"})
    checks["recovery_manifest_files_exact"] = all(f(RECOVERY_DIR / name) == expected for name, expected in manifest["files_sha256"].items())
    checks["recovery_revision_self_hash"] = recovered["revision_sha256"] == h({key: value for key, value in recovered.items() if key != "revision_sha256"})
    checks["source_hashes_exact"] = all(f(ROOT / name) == expected for name, expected in recovered["source_sha256"].items())
    source_science = scientific_content(source)
    recovered_science = scientific_content(recovered)
    recovered_structured = recovered_science["discovery_gate"]["structured_geometry_not_oc_unique"]
    checks["only_allowed_logic_delta_present"] = recovered_structured["eligible_families"] == [WORLD] and recovered_structured["trigger_semantics"] == "WORLD_FRAME_GEOMETRY_K8 must independently meet both unchanged structured minimums"
    recovered_structured["eligible_families"] = [OC, WORLD]
    recovered_structured.pop("trigger_semantics")
    checks["all_other_scientific_protocol_content_exact"] = recovered_science == source_science
    checks["numeric_threshold_changes_zero"] = recovered["recovery"]["numeric_threshold_changes"] == 0 and recovered["threshold_authority"] == source["threshold_authority"] and recovered["discovery_gate"]["generic_perturbation"] == source["discovery_gate"]["generic_perturbation"] and recovered["discovery_gate"]["low_opportunity"] == source["discovery_gate"]["low_opportunity"] and recovered["discovery_gate"]["object_centric"] == source["discovery_gate"]["object_centric"] and {key: value for key, value in recovered["discovery_gate"]["structured_geometry_not_oc_unique"].items() if key not in {"eligible_families", "trigger_semantics"}} == {key: value for key, value in source["discovery_gate"]["structured_geometry_not_oc_unique"].items() if key != "eligible_families"} and recovered["calibration_gate"] == source["calibration_gate"]
    truth = recovered["discovery_gate"]["truth_table"]
    routes = recovered["discovery_gate"]["route_precedence"]
    actual = [independent_route(row["metrics"], row["integrity_pass"]) for row in truth]
    checks["truth_table_all_cases_recomputed"] = len(truth) == 7 and all(route == row["expected_route"] for route, row in zip(actual, truth))
    checks["all_routes_reachable_once"] = set(actual) == set(routes) and len(actual) == len(set(actual)) == 7
    checks["scientific_fail_now_reachable"] = actual[-1] == truth[-1]["expected_route"] == "F6_R2_C2_SCIENTIFIC_GATE_FAIL"
    checks["structured_route_still_reachable"] = actual[-2] == truth[-2]["expected_route"] == "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"
    checks["calibration_and_claim_boundaries_unchanged"] = recovered["calibration_gate"] == source["calibration_gate"] and recovered["claim_boundary"] == source["claim_boundary"]
    checks["outcome_blind_zero_c2_files"] = recovered["outcome_blind"] is True and recovered["c2_outcome_files_read"] == 0 and not any((OUT / name).exists() for name in ("c2_world_branch_rows.jsonl", "c2_residual_branch_rows.jsonl", "discovery_aggregate.json", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json"))
    checks["zero_execution_boundaries"] = all(value == 0 for value in recovered["execution_boundaries_for_revision"].values())
    checks["automatic_retry_false"] = recovered["automatic_retry"] is False and manifest["automatic_retry"] is False
    passed = all(checks.values())
    result = {
        "schema_version": "c3g_f6_r2_c2_protocol_revision_recovery_independent_validation_v2",
        "status": "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION_PASS" if passed else "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION_FAIL",
        "attempt_index": 2, "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "validator_imports_recovery_builder_c2_runner_aggregation_or_route": False,
        "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks),
        "validated_revision_sha256": recovered["revision_sha256"],
        "independent_truth_table_routes": actual,
        "execution_boundaries": {"simulator_resets": 0, "environment_steps": 0, "provider_requests": 0, "world_branches": 0, "old_residual_branches": 0, "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training": 0, "selector_training": 0},
        "automatic_retry": False,
    }
    result["validation_sha256"] = h(result)
    temporary.mkdir(parents=True)
    try:
        result_name = "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION.json"
        (temporary / result_name).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (temporary / "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION.md").write_text(f"# F6-R2 C2 protocol-revision recovery validation\n\nStatus: `{result['status']}`. Checks: {result['passed_check_count']}/{result['total_check_count']}. All seven routes are independently reachable; numeric thresholds changed: 0.\n", encoding="utf-8")
        files = {path.name: f(path) for path in sorted(temporary.iterdir())}
        validation_manifest = {"schema_version": "c3g_f6_r2_c2_protocol_revision_recovery_validation_manifest_v1", "status": result["status"], "files_sha256": files, "automatic_retry": False}
        validation_manifest["manifest_sha256"] = h(validation_manifest)
        (temporary / "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_VALIDATION_MANIFEST.json").write_text(json.dumps(validation_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(final)
    except Exception:
        failed = OUT / f".{ATTEMPT_NAME}.failed"
        if temporary.exists() and not failed.exists():
            temporary.replace(failed)
        raise
    if not passed:
        print(result["status"], result["passed_check_count"], result["total_check_count"])
        raise SystemExit(1)
    route = {
        "schema_version": "c3g_f6_r2_c2_t0_reauthorization_route_v2",
        "status": "F6_R2_C2_T0_REAUTHORIZED_NOT_RUN",
        "recovery_attempt": 2,
        "protocol_revision": RECOVERY.relative_to(ROOT).as_posix(),
        "protocol_revision_sha256": f(RECOVERY),
        "independent_validation": (final / "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION.json").relative_to(ROOT).as_posix(),
        "independent_validation_sha256": f(final / "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION.json"),
        "next_authorized_action": "RUN_F6_R2_C2_T0_ONLY_IN_A_SEPARATE_TASK",
        "c2_world_residual": "AUTHORIZED_NOT_RUN",
        "calibration": "NOT_AUTHORIZED_PENDING_DISCOVERY_GATE",
        "locked_geometry": "NOT_AUTHORIZED",
        "execution_boundaries": result["execution_boundaries"],
        "automatic_retry": False,
    }
    route["route_sha256"] = h(route)
    route_tmp.write_text(json.dumps(route, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    route_tmp.replace(route_path)
    print(result["status"], result["passed_check_count"], result["total_check_count"], route["status"])


if __name__ == "__main__":
    main()
