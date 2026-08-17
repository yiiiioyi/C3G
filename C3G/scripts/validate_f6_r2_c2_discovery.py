#!/usr/bin/env python3
"""Independent validator and route publisher for completed F6-R2 C2 discovery.

This module intentionally imports no F6-R2 runner, aggregation code, or route builder.
It is frozen before any World/Old-Residual outcome is produced.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
ATTEMPT = "c2_discovery_independent_validation_v1"
RESULT_NAME = "F6_R2_C2_DISCOVERY_INDEPENDENT_VALIDATION.json"
ROUTE_NAME = "F6_R2_C2_DISCOVERY_ROUTE.json"
OC = "OBJECT_CENTRIC_GEOMETRY_K8"
WORLD = "WORLD_FRAME_GEOMETRY_K8"
BLIND = "MAGNITUDE_MATCHED_BLIND_K8"
RESIDUAL = "OLD_TEMPORAL_RESIDUAL_K8"
FAMILIES = (OC, WORLD, BLIND, RESIDUAL)
SLUGS = {OC: "oc", WORLD: "world", BLIND: "blind", RESIDUAL: "residual"}
PARENTS = [31, 26, 9, 19, 18, 28]
SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
REVISION_FILE_SHA = "c6e1aa6e12c9552d00fc0ba7d1373db86269797fca201e1c1e42ab720c852f5b"
T0_ROUTE_FILE_SHA = "be6427ec09d026cd1472b08f18f2412ac28835824610187763cc4941d9775d59"
STABLE_FIELDS = (
    "terminal_success", "termination_reason", "final_environment_timestep",
    "maximum_reached_stage", "failure_type", "action_sequence_hash",
    "intervention_steps_executed", "continuation_duration",
)


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def json_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"JSON object required: {path}")
    return value


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def branch_dir(family: str, parent: int, candidate: int, repeat: int) -> Path:
    return OUT / "branches" / SLUGS[family] / f"row-{parent:02d}" / f"candidate-{candidate:02d}" / f"repeat-{repeat}"


def discovery_route(metrics: Mapping[str, Mapping[str, float | int]], integrity: bool) -> str:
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


def stable_pair(rows: list[dict[str, Any]]) -> dict[str, Any]:
    rows = sorted(rows, key=lambda row: int(row["repeat"]))
    exact = {field: len({json.dumps(row[field], sort_keys=True) for row in rows}) == 1 for field in STABLE_FIELDS}
    stable = len(rows) == 3 and [int(row["repeat"]) for row in rows] == [0, 1, 2] and all(exact.values())
    success = stable and all(bool(row["terminal_success"]) for row in rows)
    return {
        "family_id": rows[0]["family_id"] if rows else None,
        "canonical_row": rows[0]["canonical_row"] if rows else None,
        "candidate_index": rows[0]["candidate_index"] if rows else None,
        "repeat_count": len(rows), "exact_fields": exact, "stable": stable, "stable_success": success,
        "truth": "STABLE_SUCCESS" if success else "STABLE_FAILURE" if stable else "NONDETERMINISTIC",
    }


def family_metrics(family: str, pairs: list[dict[str, Any]], branches: list[dict[str, Any]]) -> dict[str, Any]:
    fpairs = [row for row in pairs if row["family_id"] == family]
    fbranches = [row for row in branches if row["family_id"] == family]
    success = [row for row in fpairs if row["stable_success"]]
    rescue = sorted({int(row["canonical_row"]) for row in success if int(row["candidate_index"]) != 0})
    successful_by_parent = {str(parent): sorted(int(row["candidate_index"]) for row in success if int(row["canonical_row"]) == parent) for parent in PARENTS}
    effective = {str(parent): sum(row["stable"] for row in fpairs if int(row["canonical_row"]) == parent) for parent in PARENTS}
    return {
        "formal_branch_rows": len(fbranches),
        "new_simulator_branches": sum(not row["base_evidence_reused"] for row in fbranches),
        "reused_branches": sum(row["base_evidence_reused"] for row in fbranches),
        "terminal_successes": sum(row["terminal_success"] for row in fbranches),
        "branch_success_rate": sum(row["terminal_success"] for row in fbranches) / len(fbranches),
        "stable_candidate_pairs": sum(row["stable"] for row in fpairs),
        "stable_successful_pairs": len(success),
        "stable_rescue_geometries": len(rescue), "rescue_geometry_rows": rescue,
        "opportunity_at_8": len(rescue) / len(PARENTS),
        "successful_candidates_by_parent": successful_by_parent,
        "failure_mechanism_counts": dict(sorted(Counter(row["failure_type"] for row in fbranches if not row["terminal_success"]).items(), key=lambda item: str(item[0]))),
        "effective_k_by_parent": effective,
        "infrastructure_failures": sum(row["failure_type"] == "INFRASTRUCTURE_FAILURE" for row in fbranches),
        "policy_rejections": sum(row["failure_type"] == "POLICY_ACTION_REJECTION" for row in fbranches),
        "post_terminal_violations": sum(bool(row["post_terminal_env_step_count"] or row["post_terminal_provider_request_count"]) for row in fbranches),
        "service_identity_drifts": sum(row["service_identity_drift"] is not False for row in fbranches),
    }


def comparison(first: str, second: str, pairs: list[dict[str, Any]]) -> dict[str, Any]:
    a = {(int(row["canonical_row"]), int(row["candidate_index"])): bool(row["stable_success"]) for row in pairs if row["family_id"] == first}
    b = {(int(row["canonical_row"]), int(row["candidate_index"])): bool(row["stable_success"]) for row in pairs if row["family_id"] == second}
    keys = sorted(set(a) & set(b)); wins = [list(key) for key in keys if a[key] and not b[key]]; losses = [list(key) for key in keys if b[key] and not a[key]]
    return {"first_family": first, "second_family": second, "paired_coordinates": len(keys), "first_wins": len(wins), "first_losses": len(losses), "ties": len(keys) - len(wins) - len(losses), "first_only_pairs": wins, "second_only_pairs": losses}


def main() -> None:
    final, temporary = OUT / ATTEMPT, OUT / f".{ATTEMPT}.tmp"
    route_path, route_tmp = OUT / ROUTE_NAME, OUT / f".{ROUTE_NAME}.tmp"
    if final.exists() or temporary.exists() or route_path.exists() or route_tmp.exists():
        raise RuntimeError("discovery validation/route path must be fresh; automatic retry forbidden")
    revision_path = OUT / "c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json"
    revision = json_object(revision_path)
    lock = json_object(OUT / "F6_R2_C2_DISCOVERY_EXECUTION_LOCK.json")
    mapping_rows = jsonl(OUT / "candidate_family_mapping.jsonl")
    mapping = {(row["family_id"], int(row["canonical_row"]), int(row["candidate_index"])): row for row in mapping_rows if row["split"] == "discovery"}
    checks: dict[str, bool] = {
        "outcome_blind_revision_exact": file_hash(revision_path) == REVISION_FILE_SHA and revision["revision_sha256"] == canonical_hash({k: v for k, v in revision.items() if k != "revision_sha256"}),
        "execution_lock_source_exact": lock["source_sha256"]["scripts/validate_f6_r2_c2_discovery.py"] == file_hash(Path(__file__)),
        "t0_route_exact": file_hash(OUT / "F6_R2_C2_EXECUTION_ROUTE.json") == T0_ROUTE_FILE_SHA,
        "mapping_exact": file_hash(OUT / "candidate_family_mapping.jsonl") == revision["frozen_input_sha256"]["candidate_mapping"] and set(mapping) == {(family, parent, candidate) for family in FAMILIES for parent in PARENTS for candidate in range(8)},
    }
    branches: list[dict[str, Any]] = []
    manifest_exact = raw_exact = identity_exact = coordinate_exact = reuse_exact = runtime_exact = isolation_exact = True
    actual: set[tuple[str, int, int, int]] = set()
    for family in FAMILIES:
        for parent in PARENTS:
            for candidate in range(8):
                coordinate = mapping[(family, parent, candidate)]
                for repeat in range(3):
                    directory = branch_dir(family, parent, candidate, repeat)
                    if not directory.is_dir():
                        continue
                    summary = json_object(directory / "branch_summary.json"); manifest = json_object(directory / "branch_manifest.json")
                    steps = jsonl(directory / "step_rows.jsonl"); providers = jsonl(directory / "provider_rows.jsonl")
                    actual.add((family, parent, candidate, repeat)); branches.append(summary)
                    manifest_exact &= manifest.get("manifest_sha256") == canonical_hash({k: v for k, v in manifest.items() if k != "manifest_sha256"})
                    raw_exact &= all(file_hash(directory / name) == value for name, value in manifest.get("files_sha256", {}).items())
                    coordinate_exact &= summary.get("family_id") == family and summary.get("canonical_row") == parent and summary.get("candidate_index") == candidate and summary.get("repeat") == repeat and summary.get("mapping_coordinate_sha256") == coordinate["coordinate_sha256"]
                    identity_exact &= summary.get("service_identity_sha256") == SERVICE and summary.get("service_identity_drift") is False and summary.get("automatic_retry") is False and summary.get("locked_geometry_test") is False and (summary.get("termination_reason") == "SUCCESS") == bool(summary.get("terminal_success"))
                    if candidate == 0:
                        source_path = ROOT / summary["source_branch_summary_path"]; source = json_object(source_path)
                        reuse_exact &= summary.get("base_evidence_reused") is True and summary.get("simulator_reset_count") == summary.get("simulator_step_count") == summary.get("provider_request_count") == 0 and not steps and not providers and file_hash(source_path) == summary.get("source_branch_summary_sha256") and source["terminal_success"] == summary["terminal_success"] and source["service_identity_sha256"] == SERVICE
                    else:
                        runtime_exact &= summary.get("base_evidence_reused") is False and summary.get("simulator_reset_count") == 1 and summary.get("simulator_step_count") == len(steps) and summary.get("provider_request_count") == len(providers) and all(row.get("identity_sha256") == SERVICE for row in providers) and summary.get("post_terminal_env_step_count") == summary.get("post_terminal_provider_request_count") == 0
                        intervention = [row for row in steps if row.get("phase") == "family_intervention"]
                        if family == WORLD:
                            isolation_exact &= summary.get("action_path_object_pose_reads") == summary.get("action_path_graph_target_reads") == 0 and summary.get("action_path_source_world_target_reads") == len(intervention) and all(not row["action_path_isolation"]["object_pose_read"] and not row["action_path_isolation"]["graph_target_read"] and row["action_path_isolation"]["source_world_target_read"] for row in intervention)
                        elif family == RESIDUAL:
                            isolation_exact &= summary.get("action_path_object_pose_reads") == summary.get("action_path_graph_target_reads") == summary.get("action_path_source_world_target_reads") == 0 and all(row["action_path_isolation"].get("old_temporal_residual") is True and not row["action_path_isolation"]["object_pose_read"] and not row["action_path_isolation"]["graph_target_read"] and not row["action_path_isolation"]["source_world_target_read"] for row in intervention)
    expected = {(family, parent, candidate, repeat) for family in FAMILIES for parent in PARENTS for candidate in range(8) for repeat in range(3)}
    checks.update({
        "formal_cartesian_product_576_exact": actual == expected and len(branches) == 576,
        "all_branch_manifests_exact": manifest_exact and raw_exact,
        "mapping_branch_identity_exact": coordinate_exact,
        "service_terminal_identity_exact": identity_exact,
        "base_reuse_exact": reuse_exact,
        "new_runtime_counts_exact": runtime_exact,
        "world_and_residual_action_path_isolation_exact": isolation_exact,
    })
    phase_rows_exact = completion_exact = True
    for phase, family in (("c2_world", WORLD), ("c2_residual", RESIDUAL)):
        rows = jsonl(OUT / f"{phase}_branch_rows.jsonl"); completion = json_object(OUT / f"{phase}_completion.json")
        expected_rows = [row for row in branches if row["family_id"] == family]
        phase_rows_exact &= len(rows) == 144 and {row["branch_id"] for row in rows} == {row["branch_id"] for row in expected_rows}
        completion_exact &= completion["formal_branch_rows"] == 144 and completion["new_simulator_branches"] == 126 and completion["base_reuse_rows"] == 18 and completion["branch_rows_sha256"] == file_hash(OUT / f"{phase}_branch_rows.jsonl") and completion["service_identity_sha256"] == SERVICE and completion["automatic_retry"] is False
    checks["phase_reports_exact"] = phase_rows_exact and completion_exact
    grouped: dict[tuple[str, int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in branches:
        grouped[(row["family_id"], int(row["canonical_row"]), int(row["candidate_index"]))].append(row)
    pairs = [stable_pair(grouped[(family, parent, candidate)]) for family in FAMILIES for parent in PARENTS for candidate in range(8)]
    metrics = {family: family_metrics(family, pairs, branches) for family in FAMILIES}
    comparisons = {f"{first}__vs__{second}": comparison(first, second, pairs) for index, first in enumerate(FAMILIES) for second in FAMILIES[index + 1:]}
    stable_sets = {family: {(int(row["canonical_row"]), int(row["candidate_index"])) for row in pairs if row["family_id"] == family and row["stable_success"]} for family in FAMILIES}
    family_only = {family: [list(key) for key in sorted(values - set().union(*(other for name, other in stable_sets.items() if name != family)))] for family, values in stable_sets.items()}
    checks["stable_repeats_and_effective_k_exact"] = len(pairs) == 192 and all(row["stable"] for row in pairs) and all(all(value == 8 for value in metrics[family]["effective_k_by_parent"].values()) for family in FAMILIES)
    aggregate = json_object(OUT / "discovery_aggregate.json")
    aggregate_metrics_exact = all(all(aggregate["family_metrics"][family][key] == value for key, value in aggregate["family_metrics"][family].items()) for family, value in metrics.items())
    checks["aggregate_independently_recomputed"] = aggregate["formal_branch_rows"] == 576 and aggregate_metrics_exact and aggregate["paired_comparisons"] == comparisons and aggregate["family_only_stable_pairs"] == family_only and aggregate["aggregate_sha256"] == canonical_hash({k: v for k, v in aggregate.items() if k != "aggregate_sha256"})
    integrity = all(metrics[family][key] == 0 for family in FAMILIES for key in ("infrastructure_failures", "policy_rejections", "post_terminal_violations", "service_identity_drifts")) and checks["stable_repeats_and_effective_k_exact"]
    selected_route = discovery_route(metrics, integrity)
    truth_routes = [discovery_route(row["metrics"], row["integrity_pass"]) for row in revision["discovery_gate"]["truth_table"]]
    checks["route_algorithm_and_precedence_exact"] = truth_routes == revision["discovery_gate"]["route_precedence"] and len(set(truth_routes)) == 7
    checks["no_later_stage_execution"] = not any((OUT / name).exists() for name in ("d_calibration_branch_rows.jsonl", "calibration_aggregate.json")) and not (OUT / "branches/locked").exists()
    passed = all(checks.values())
    result = {
        "schema_version": "c3g_f6_r2_c2_discovery_independent_validation_v1", "task_id": "F6-R2-C2-DISCOVERY",
        "status": "F6_R2_C2_DISCOVERY_INDEPENDENT_VALIDATION_PASS" if passed else "F6_R2_C2_DISCOVERY_INDEPENDENT_VALIDATION_FAIL",
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks),
        "validator_imports_c2_runner_aggregation_or_route_builder": False,
        "integrity_pass": integrity, "selected_route": selected_route, "family_metrics": metrics, "paired_comparisons": comparisons, "family_only_stable_pairs": family_only,
        "execution_counts": {"formal_branches": 576, "c1_preexisting_branches": 288, "c2_formal_branches": 288, "c2_new_simulator_branches": 252, "c2_reused_branches": 36, "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training": 0, "selector_training": 0},
        "claim_boundary": revision["claim_boundary"]["c2_discovery_only"], "automatic_retry": False,
    }
    result["validation_sha256"] = canonical_hash(result)
    temporary.mkdir(parents=True)
    try:
        (temporary / RESULT_NAME).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (temporary / "F6_R2_C2_DISCOVERY_INDEPENDENT_VALIDATION.md").write_text(f"# F6-R2 C2 discovery independent validation\n\nStatus: `{result['status']}`. Checks: {result['passed_check_count']}/{result['total_check_count']}. Selected route: `{selected_route}`. Calibration and all later stages remain not run.\n", encoding="utf-8")
        files = {path.name: file_hash(path) for path in sorted(temporary.iterdir())}
        validation_manifest = {"schema_version": "c3g_f6_r2_c2_discovery_validation_manifest_v1", "status": result["status"], "files_sha256": files, "validator_source_sha256": file_hash(Path(__file__)), "execution_lock_sha256": file_hash(OUT / "F6_R2_C2_DISCOVERY_EXECUTION_LOCK.json"), "automatic_retry": False}
        validation_manifest["manifest_sha256"] = canonical_hash(validation_manifest)
        (temporary / "F6_R2_C2_DISCOVERY_VALIDATION_MANIFEST.json").write_text(json.dumps(validation_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(final)
    except Exception:
        failed = OUT / f".{ATTEMPT}.failed"
        if temporary.exists() and not failed.exists(): temporary.replace(failed)
        raise
    if not passed:
        print(result["status"], result["passed_check_count"], result["total_check_count"])
        raise SystemExit(1)
    calibration = "AUTHORIZED_NOT_RUN_REQUIRES_SEPARATE_TASK" if selected_route in revision["discovery_gate"]["calibration_authorized_routes"] else "NOT_AUTHORIZED_BY_DISCOVERY_ROUTE"
    route_doc = {
        "schema_version": "c3g_f6_r2_c2_discovery_route_v1", "status": selected_route,
        "discovery_independent_validation": "PASS", "world": "COMPLETE_144_OF_144", "old_residual": "COMPLETE_144_OF_144",
        "calibration": calibration, "locked_geometry": "NOT_AUTHORIZED", "critic": "NOT_AUTHORIZED", "selector": "NOT_AUTHORIZED",
        "validation_artifact": (final / RESULT_NAME).relative_to(ROOT).as_posix(), "validation_artifact_sha256": file_hash(final / RESULT_NAME),
        "claim_boundary": revision["claim_boundary"]["c2_discovery_only"], "automatic_retry": False,
    }
    route_doc["route_sha256"] = canonical_hash(route_doc)
    route_tmp.write_text(json.dumps(route_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8"); route_tmp.replace(route_path)
    print(result["status"], result["passed_check_count"], result["total_check_count"], selected_route)


if __name__ == "__main__":
    main()
