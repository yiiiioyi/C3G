#!/usr/bin/env python3
"""Independent validator for task5 M0 and 60 matched-control branches.

This file intentionally does not import the formal control runner or its aggregation.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/f4_task5_mechanism_attribution"
TASK5 = ROOT / "outputs/f4_task5_generator_go_no_go"
CONTROLS = (
    "CONTROL_TIME_MATCHED_HOLD",
    "CONTROL_MAGNITUDE_MATCHED_BLIND",
    "CONTROL_WORLD_FRAME_REPLAY",
    "CONTROL_GEOMETRY_ONLY",
)
STABLE_FIELDS = (
    "initial_closure_hash", "initial_observation_tree_hash", "initial_observation_bytes_hash",
    "treatment_fingerprint", "terminal_success", "termination_reason", "environment_step_count",
    "provider_request_count", "action_sequence_hash", "boundary_closure_hash",
    "boundary_observation_hash", "final_closure_hash", "final_observation_hash",
    "maximum_reached_stage", "failure_type", "intervention_duration",
    "continuation_duration", "contact_at_continuation", "stable_grasp_at_continuation",
    "lift_progress_at_continuation",
)


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def json_hash(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def action_hash(actions: list[list[float]]) -> str:
    value = np.ascontiguousarray(np.asarray(actions, dtype=np.float64).reshape((-1, 7)))
    digest = hashlib.sha256()
    digest.update(str(value.shape).encode("ascii"))
    digest.update(value.tobytes())
    return digest.hexdigest()


def exact_manifest(directory: Path, name: str, expected_files: set[str] | None = None) -> bool:
    manifest = load(directory / name)
    claimed = dict(manifest)
    embedded = claimed.pop("manifest_sha256")
    if json_hash(claimed) != embedded:
        return False
    if expected_files is not None and set(claimed["files_sha256"]) != expected_files:
        return False
    actual = {
        str(path.relative_to(directory)): file_hash(path)
        for path in sorted(directory.rglob("*"))
        if path.is_file() and path.name != name
    }
    return actual == claimed["files_sha256"]


def recompute_m0() -> tuple[list[tuple[int, int]], bool]:
    branch_rows = rows(TASK5 / "F4_TASK5_BRANCH_ROWS.jsonl")
    successful = [row for row in branch_rows if row["terminal_success"]]
    pairs = sorted({(int(row["parent_row"]), int(row["candidate_index"])) for row in successful})
    valid = len(branch_rows) == 96 and len(successful) == 15 and len(pairs) == 5
    for summary in successful:
        branch = TASK5 / "branches" / f"row-{summary['parent_row']:02d}" / f"candidate-{summary['candidate_index']:02d}" / f"repeat-{summary['repeat_index']}"
        stages = load(branch / "stage_rows.json")
        step_rows = rows(branch / "step_rows.jsonl")
        valid &= len(stages) == 1 and stages[0]["stage"] == "pregrasp" and stages[0]["termination"] == "TIMEOUT" and not stages[0]["success"]
        boundary = step_rows[int(stages[0]["end_branch_step"]) - 1]
        evidence = boundary["evidence"]
        valid &= bool(
            not evidence["gripper_to_bowl_contact"]
            and not evidence["bowl_grasp_state"]
            and float(evidence["bowl_vertical_displacement_from_initial"]) < 1e-8
            and boundary["controller_telemetry"]["translation_error_m"] < step_rows[0]["controller_telemetry"]["translation_error_m"]
            and boundary["controller_telemetry"]["rotation_error_rad"] < step_rows[0]["controller_telemetry"]["rotation_error_rad"]
        )
    return pairs, bool(valid)


def recompute_pair_rows(branches: list[dict[str, Any]], matched: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for pair in matched["pairs"]:
        for control in CONTROLS:
            repeats = sorted([row for row in branches if row["pair_id"] == pair["pair_id"] and row["control"] == control], key=lambda row: row["repeat"])
            exact = {field: len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1 for field in STABLE_FIELDS}
            stable = len(repeats) == 3 and [row["repeat"] for row in repeats] == [0, 1, 2] and all(exact.values())
            success = stable and all(row["terminal_success"] for row in repeats)
            result.append({
                "pair_id": pair["pair_id"], "parent_id": pair["parent_id"], "candidate_id": pair["candidate_id"],
                "control": control, "repeat_count": len(repeats), "exact_fields": exact,
                "stable": stable, "stable_success": success,
                "truth": "STABLE_SUCCESS" if success else "STABLE_FAILURE" if stable else "NONDETERMINISTIC",
            })
    return result


def method_metrics(branches: list[dict[str, Any]], pair_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    boundary = rows(OUTPUT / "timeout_boundary_state_rows.jsonl")
    result = {
        "FULL_GRAPH": {
            "stable_successful_candidate_pairs": 5, "stable_rescue_parents": 2,
            "branch_success_count": 15, "branch_count": 15, "branch_success_rate": 1.0,
            "parent_level_opportunity": 0.5,
            "mean_intervention_duration": float(np.mean([row["maximum_intervention_duration"] for row in boundary])),
            "mean_pi05_continuation_duration": float(np.mean([row["terminal_success_timestep"] - row["pi05_continuation_start_timestep"] for row in boundary])),
            "contact_at_continuation_rate": 0.0, "stable_grasp_at_continuation_rate": 0.0,
            "lift_progress_at_continuation_rate": 0.0,
        }
    }
    for control in CONTROLS:
        selected_branches = [row for row in branches if row["control"] == control]
        selected_pairs = [row for row in pair_rows if row["control"] == control]
        parents = {row["parent_id"] for row in selected_pairs if row["stable_success"]}
        result[control] = {
            "stable_successful_candidate_pairs": sum(row["stable_success"] for row in selected_pairs),
            "stable_rescue_parents": len(parents),
            "branch_success_count": sum(row["terminal_success"] for row in selected_branches),
            "branch_count": 15,
            "branch_success_rate": sum(row["terminal_success"] for row in selected_branches) / 15,
            "parent_level_opportunity": len(parents) / 4,
            "mean_intervention_duration": float(np.mean([row["intervention_duration"] for row in selected_branches])),
            "mean_pi05_continuation_duration": float(np.mean([row["continuation_duration"] for row in selected_branches])),
            "contact_at_continuation_rate": sum(row["contact_at_continuation"] for row in selected_branches) / 15,
            "stable_grasp_at_continuation_rate": sum(row["stable_grasp_at_continuation"] for row in selected_branches) / 15,
            "lift_progress_at_continuation_rate": sum(row["lift_progress_at_continuation"] for row in selected_branches) / 15,
        }
    return result


def expected_route(metrics: dict[str, dict[str, Any]], unique_count: int, integrity: bool) -> str:
    if not integrity:
        return "TASK5_MECHANISM_PIPELINE_BLOCKED"
    hold_parents = metrics["CONTROL_TIME_MATCHED_HOLD"]["stable_rescue_parents"]
    blind_pairs = metrics["CONTROL_MAGNITUDE_MATCHED_BLIND"]["stable_successful_candidate_pairs"]
    blind_parents = metrics["CONTROL_MAGNITUDE_MATCHED_BLIND"]["stable_rescue_parents"]
    world_pairs = metrics["CONTROL_WORLD_FRAME_REPLAY"]["stable_successful_candidate_pairs"]
    world_parents = metrics["CONTROL_WORLD_FRAME_REPLAY"]["stable_rescue_parents"]
    if hold_parents == 2:
        return "TASK5_RESCUE_EXPLAINED_BY_DELAY_CONTROL"
    if blind_pairs == 5 and blind_parents == 2:
        return "TASK5_RESCUE_NOT_UNIQUE_TO_GRAPH_CONDITIONING"
    if hold_parents == 0 and blind_pairs == 0 and unique_count >= 1:
        return "TASK5_GRAPH_CONDITIONED_BASIN_STEERING_CONFIRMED"
    if world_pairs == 5 and world_parents == 2:
        return "TASK5_STATE_STEERING_SUPPORTED_OBJECT_CENTRIC_RETARGETING_NOT_SUPPORTED"
    return "TASK5_MECHANISM_ATTRIBUTION_INCONCLUSIVE"


def validate() -> dict[str, Any]:
    execution = load(ROOT / "F4_TASK5_MECHANISM_EXECUTION_PROTOCOL.json")
    matched = load(OUTPUT / "matched_control_protocol.json")
    checks: dict[str, bool] = {}
    checks["execution_locked_inputs_exact"] = all((ROOT / path).is_file() and file_hash(ROOT / path) == digest for path, digest in execution["locked_input_sha256"].items())
    checks["execution_locked_sources_exact"] = all((ROOT / path).is_file() and file_hash(ROOT / path) == digest for path, digest in execution["locked_source_sha256"].items())
    checks["source_lock_ancestor"] = subprocess.run(["git", "merge-base", "--is-ancestor", execution["source_lock_commit"], "HEAD"], cwd=ROOT).returncode == 0
    checks["original_task5_manifest_file_unchanged"] = file_hash(TASK5 / "F4_TASK5_MANIFEST.json") == execution["original_task5_manifest_sha256"]
    checks["original_96_manifest_canonical_and_files_exact"] = exact_manifest(TASK5, "F4_TASK5_MANIFEST.json")
    m0_pairs, m0_valid = recompute_m0()
    stored_m0 = load(OUTPUT / "mechanism_classification.json")
    checks["successful_pair_inventory_exact"] = m0_pairs == [(1, 1), (1, 2), (1, 5), (1, 7), (3, 6)]
    checks["m0_mechanism_classification_recomputed"] = bool(
        m0_valid
        and stored_m0["classification_counts"] == {
            "PHYSICAL_HANDOFF_REACHED_BUT_DETECTOR_FALSE_NEGATIVE": 0,
            "PARTIAL_GRAPH_STATE_STEERING": 5,
            "NO_MEANINGFUL_GRAPH_PROGRESS": 0,
            "UNRESOLVED": 0,
        }
        and all(row["repeat_consistent"] for row in stored_m0["pair_classifications"])
    )
    branches = rows(OUTPUT / "matched_control_branch_rows.jsonl")
    expected_coordinates = [(pair["pair_id"], control, repeat) for pair in matched["pairs"] for control in CONTROLS for repeat in range(3)]
    actual_coordinates = [(row["pair_id"], row["control"], int(row["repeat"])) for row in branches]
    checks["exact_60_coordinate_order"] = actual_coordinates == expected_coordinates and len(set(actual_coordinates)) == 60
    branch_manifests = True
    branch_content = True
    duration_protocol = True
    isolation = True
    service = True
    terminal = True
    pair_by_id = {pair["pair_id"]: pair for pair in matched["pairs"]}
    for summary in branches:
        pair = pair_by_id[summary["pair_id"]]
        slug = summary["control"].removeprefix("CONTROL_").lower()
        directory = OUTPUT / "matched_controls" / f"row-{summary['parent_id']:02d}" / f"candidate-{summary['candidate_id']:02d}" / slug / f"repeat-{summary['repeat']}"
        branch_manifests &= directory.is_dir() and exact_manifest(directory, "branch_manifest.json", {"boundary_state.json", "branch_summary.json", "provider_rows.jsonl", "step_rows.jsonl"})
        stored = load(directory / "branch_summary.json")
        step_rows = rows(directory / "step_rows.jsonl")
        provider_rows = rows(directory / "provider_rows.jsonl")
        duration = int(pair["maximum_intervention_duration"])
        intervention = step_rows[:duration]
        continuation = step_rows[duration:]
        branch_content &= bool(
            stored == summary
            and len(step_rows) == summary["environment_step_count"]
            and len(provider_rows) == summary["provider_request_count"]
            and summary["action_sequence_hash"] == action_hash([row["environment_action"] for row in step_rows])
            and all(summary["restore_checks"].values())
            and load(directory / "boundary_state.json")["closure_hash"] == summary["boundary_closure_hash"]
        )
        duration_protocol &= bool(
            summary["intervention_duration"] == duration
            and len(intervention) == duration
            and all(row["phase"] == "matched_intervention" for row in intervention)
            and all(row["phase"] == "pi05_continuation" for row in continuation)
            and summary["continuation_start_timestep"] == 30 + duration
            and summary["continuation_duration"] == summary["final_environment_timestep"] - summary["continuation_start_timestep"]
        )
        actions = np.asarray([row["environment_action"] for row in intervention], dtype=np.float64)
        totals = summary["control_isolation_totals"]
        if summary["control"] == "CONTROL_TIME_MATCHED_HOLD":
            isolation &= bool(np.all(actions[:, :6] == 0) and np.all(actions[:, 6] == -1) and totals == {"object_pose_reads": 0, "graph_node_reads": 0, "source_world_target_reads": 0})
        elif summary["control"] == "CONTROL_MAGNITUDE_MATCHED_BLIND":
            expected = np.asarray(pair["blind_environment_actions"], dtype=np.float64)
            isolation &= bool(
                np.allclose(np.linalg.norm(actions[:, :3], axis=1), np.linalg.norm(expected[:, :3], axis=1), atol=2e-7)
                and np.allclose(np.linalg.norm(actions[:, 3:6], axis=1), np.linalg.norm(expected[:, 3:6], axis=1), atol=2e-7)
                and np.allclose(actions[:, 6], expected[:, 6])
                and totals == {"object_pose_reads": 0, "graph_node_reads": 0, "source_world_target_reads": 0}
            )
        elif summary["control"] == "CONTROL_WORLD_FRAME_REPLAY":
            isolation &= totals == {"object_pose_reads": 0, "graph_node_reads": 0, "source_world_target_reads": duration}
        elif summary["control"] == "CONTROL_GEOMETRY_ONLY":
            isolation &= totals == {"object_pose_reads": duration, "graph_node_reads": duration, "source_world_target_reads": 0}
        service &= all(row["identity_sha256"] == execution["required_service_identity_sha256"] and row["privileged_fields_in_request"] == [] for row in provider_rows)
        terminal &= bool(
            summary["post_terminal_env_step_count"] == 0
            and summary["post_terminal_provider_request_count"] == 0
            and summary["service_identity_drift"] is False
            and summary["infrastructure_failure"] is False
        )
    checks["control_branch_manifests_exact"] = branch_manifests
    checks["control_branch_content_recomputed"] = branch_content
    checks["matched_duration_and_continuation_protocol"] = duration_protocol
    checks["control_implementation_isolation"] = isolation
    checks["service_identity_and_privilege_isolation"] = service
    checks["terminal_and_no_post_terminal_execution"] = terminal
    pair_rows = recompute_pair_rows(branches, matched)
    stored_summary = load(OUTPUT / "matched_control_pair_summary.json")
    metrics = method_metrics(branches, pair_rows)
    checks["repeat_stability_recomputed"] = pair_rows == stored_summary["pair_controls"] and all(row["stable"] for row in pair_rows)
    checks["method_metrics_recomputed"] = metrics == stored_summary["method_metrics"]
    unique = []
    for pair in matched["pairs"]:
        controls = [row for row in pair_rows if row["pair_id"] == pair["pair_id"]]
        if not any(row["stable_success"] for row in controls):
            unique.append(pair["pair_id"])
    stored_unique = load(OUTPUT / "unique_graph_rescue.json")
    checks["unique_graph_rescue_recomputed"] = stored_unique["count"] == len(unique) and [row["pair_id"] for row in stored_unique["pairs"]] == unique
    world = metrics["CONTROL_WORLD_FRAME_REPLAY"]["stable_successful_candidate_pairs"]
    geometry = metrics["CONTROL_GEOMETRY_ONLY"]["stable_successful_candidate_pairs"]
    object_result = load(OUTPUT / "object_centric_contribution.json")
    event_result = load(OUTPUT / "event_factorization_contribution.json")
    checks["contributions_recomputed"] = bool(
        object_result["stable_pair_count_difference"] == 5 - world
        and object_result["paired_exact_significant_at_0_05"] == (world == 0)
        and event_result["stable_pair_count_difference"] == 5 - geometry
        and event_result["paired_exact_significant_at_0_05"] == (geometry == 0)
    )
    integrity = all(row["stable"] for row in pair_rows) and branch_manifests and branch_content and duration_protocol and isolation and service and terminal
    route = expected_route(metrics, len(unique), integrity)
    formal_report = load(OUTPUT / "F4_TASK5_MECHANISM_REPORT.json")
    checks["mechanism_route_recomputed"] = formal_report["route"] == route and formal_report["status"] == route
    checks["forbidden_runs_zero"] = bool(
        formal_report["formal_full_graph_reruns"] == formal_report["critic_training_runs"] == formal_report["selector_training_runs"]
        == formal_report["generator_parameter_tuning"] == formal_report["new_task_count"] == formal_report["new_candidate_family_creation"] == 0
        and formal_report["automatic_retry"] is False
    )
    checks["pre_validation_manifest_exact"] = exact_manifest(OUTPUT, "F4_TASK5_MECHANISM_MANIFEST.json")
    validation_pass = all(checks.values())
    report = {
        "schema_version": "c3g_f4_task5_mechanism_independent_validation_v1",
        "status": route if validation_pass else "TASK5_MECHANISM_INDEPENDENT_VALIDATION_FAIL",
        "validation_pass": validation_pass, "checks": checks,
        "recomputed": {"method_metrics": metrics, "unique_graph_rescue_count": len(unique), "route": route},
        "original_96_unchanged": checks["original_task5_manifest_file_unchanged"] and checks["original_96_manifest_canonical_and_files_exact"],
        "critic_training_runs": 0, "new_task_count": 0,
    }
    (OUTPUT / "F4_TASK5_MECHANISM_INDEPENDENT_VALIDATION.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    formal_report["material_passport"]["verification_status"] = "INDEPENDENTLY_VERIFIED" if validation_pass else "VALIDATION_FAILED"
    formal_report["independent_validation"] = report["status"]
    formal_report["independent_validation_report"] = "F4_TASK5_MECHANISM_INDEPENDENT_VALIDATION.json"
    (OUTPUT / "F4_TASK5_MECHANISM_REPORT.json").write_text(json.dumps(formal_report, indent=2, sort_keys=True) + "\n")
    files = {str(path.relative_to(OUTPUT)): file_hash(path) for path in sorted(OUTPUT.rglob("*")) if path.is_file() and path.name != "F4_TASK5_MECHANISM_MANIFEST.json"}
    manifest = {"schema_version": "c3g_f4_task5_mechanism_manifest_v1", "status": route, "files_sha256": files}
    manifest["manifest_sha256"] = json_hash(manifest)
    (OUTPUT / "F4_TASK5_MECHANISM_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return report


if __name__ == "__main__":
    result = validate()
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["validation_pass"] else 1)
