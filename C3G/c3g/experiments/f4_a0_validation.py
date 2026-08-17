"""Independent, collector-free validation of the F4-A0 offline audit."""

from __future__ import annotations

import hashlib
import json
import math
import os
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping

from c3g.utils.hashing import sha256_file, sha256_json


OUTPUT = Path("outputs/f4_a0_zero_opportunity_audit")
PARENTS = (1, 2, 3, 5)
DECISIONS = {1: 2, 2: 3, 3: 2, 5: 29}
STAGES = (
    "S0_APPROACH_BLACK_BOWL", "S1_CONTACT_BLACK_BOWL", "S2_GRASP_BLACK_BOWL",
    "S3_LIFT_FROM_RAMEKIN", "S4_TRANSPORT_TO_PLATE", "S5_PLACE_ON_PLATE",
    "S6_RELEASE_STABLE", "S7_TASK_SUCCESS",
)
RANK = {value: index for index, value in enumerate(STAGES)}
PASS = "F4_A0_MECHANISM_AUDIT_PASS"
VALIDATION_PASS = "F4_A0_INDEPENDENT_VALIDATION_PASS"
BLOCKED = "F4_A0_BLOCKED_INPUT_OR_MANIFEST_DRIFT"
THRESHOLDS = {
    "eef_behavior_effect_m": 0.002, "object_behavior_effect_m": 0.001,
    "distance_improvement_m": 0.002, "wrong_direction_margin_m": 0.005,
    "object_reconvergence_m": 0.001, "eef_reconvergence_m": 0.002, "prefix_steps": 10,
}
PROTOCOLS = (
    "protocols/F4_OCS_C3G_METHOD_PROTOCOL.json",
    "protocols/F4_A1_SUCCESS_SKILL_COLLECTION_PROTOCOL.json",
    "protocols/F4_A2_PRIVILEGED_OCS_C3G_UPPER_BOUND_PROTOCOL.json",
    "protocols/F4_B_VISUAL_KEYPOINT_GENERATOR_PROTOCOL_DRAFT.json",
)


class F4A0ValidationError(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    with temporary.open("wb") as handle:
        handle.write(data); handle.flush(); os.fsync(handle.fileno())
    temporary.replace(path)


def _canonical(value: Mapping[str, Any]) -> str:
    return sha256_json({key: item for key, item in value.items() if key != "manifest_sha256"})


def _distance(first: Iterable[float], second: Iterable[float]) -> float:
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(first, second)))


def _max_run(values: Iterable[bool]) -> int:
    current = maximum = 0
    for value in values:
        current = current + 1 if value else 0; maximum = max(maximum, current)
    return maximum


def _episodes(values: Iterable[bool]) -> int:
    count = 0; previous = False
    for value in values:
        count += int(bool(value) and not previous); previous = bool(value)
    return count


def _object_delta(first: Mapping[str, Any], second: Mapping[str, Any]) -> dict[str, float]:
    result = {
        name: _distance(first[key]["position_xyz_m"], second[key]["position_xyz_m"])
        for name, key in (("bowl", "black_bowl_pose"), ("plate", "plate_pose"), ("ramekin", "ramekin_pose"))
    }
    result["maximum"] = max(result.values())
    return result


def _parent_metadata(root: Path, parent: int) -> dict[str, Any]:
    path = (
        root / "outputs/f3_a_stage_aware_multi_parent_replay_attempt_2/episodes"
        / f"task-05-init-{parent:02d}-repeat-0/parents/decision-{DECISIONS[parent]:03d}/parent_metadata.json"
    )
    return _json(path)


def _recompute_branch(root: Path, row: Mapping[str, Any], lift_threshold: float) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    branch = root / row["source_branch_path"]
    steps = _jsonl(branch / "step_rows.jsonl")
    summary = _json(branch / "branch_summary.json")
    evidence = [item["evidence"] for item in steps]
    distances = [float(item["eef_to_black_bowl_distance"]) for item in evidence]
    minimum = min(range(len(steps)), key=distances.__getitem__)
    contacts = [bool(item["gripper_to_bowl_contact"]) for item in evidence]
    grasps = [bool(item["bowl_grasp_state"]) for item in evidence]
    closes = [float(item["environment_action"][-1]) > 0.0 for item in steps]
    lifts = [float(item["bowl_vertical_displacement_from_initial"]) >= lift_threshold or RANK[item["maximum_reached_stage"]] >= 3 for item in evidence]
    first = lambda values: next((index for index, value in enumerate(values) if value), None)
    ci, oi, gi, li = map(first, (closes, contacts, grasps, lifts))
    close_displacement = [float(evidence[index]["bowl_displacement_from_initial_pose"]) for index, value in enumerate(closes) if value]
    initial = _parent_metadata(root, int(row["parent_row"]))["pre_action_evidence"]
    expected = {
        "initial_eef_to_bowl_distance_m": float(initial["eef_to_black_bowl_distance"]),
        "minimum_eef_to_bowl_distance_m": distances[minimum], "final_eef_to_bowl_distance_m": distances[-1],
        "minimum_distance_branch_step_index": minimum, "minimum_distance_decision_index": int(steps[minimum]["decision_index"]),
        "minimum_distance_environment_timestep": int(steps[minimum]["environment_timestep"]),
        "first_bowl_contact_environment_timestep": None if oi is None else int(steps[oi]["environment_timestep"]),
        "contact_duration_sim_steps": sum(contacts), "maximum_contiguous_contact_duration_sim_steps": _max_run(contacts),
        "contact_episode_count": _episodes(contacts),
        "first_gripper_close_environment_timestep": None if ci is None else int(steps[ci]["environment_timestep"]),
        "close_to_contact_offset_sim_steps": None if ci is None or oi is None else oi - ci,
        "grasp_evidence_duration_sim_steps": sum(grasps), "maximum_grasp_evidence_sim_steps": _max_run(grasps),
        "bowl_displacement_range_during_close_m": None if not close_displacement else max(close_displacement) - min(close_displacement),
        "maximum_bowl_height_relative_to_ramekin_m": max(float(item["bowl_height_relative_to_ramekin"]) for item in evidence),
        "maximum_bowl_displacement_m": max(float(item["bowl_displacement_from_initial_pose"]) for item in evidence),
        "first_lift_environment_timestep": None if li is None else int(steps[li]["environment_timestep"]),
        "grasp_to_lift_delay_sim_steps": None if gi is None or li is None else li - gi,
        "maximum_reached_stage_rank": RANK[row["maximum_reached_stage"]],
        "maximum_reached_stage": summary["maximum_reached_stage"],
        "stage_transition_count": len(_jsonl(branch / "stage_transition_rows.jsonl")),
        "time_in_maximum_stage_sim_steps": sum(item["maximum_reached_stage"] == row["maximum_reached_stage"] for item in evidence),
        "minimum_bowl_to_plate_distance_m": min(float(item["bowl_to_plate_distance"]) for item in evidence),
        "final_failure_type": summary["failure_type"], "terminal_success": bool(summary["terminal_success"]),
        "prefix_end_closure_hash": steps[9]["post_step_closure_hash"], "prefix_end_observation_hash": steps[9]["post_step_observation_hash"],
        "prefix_end_evidence": evidence[9], "final_evidence": evidence[-1],
        "prefix_minimum_eef_to_bowl_distance_m": min(distances[:10]),
        "prefix_contact_duration_sim_steps": sum(contacts[:10]), "prefix_grasp_duration_sim_steps": sum(grasps[:10]),
        "prefix_lift_duration_sim_steps": sum(lifts[:10]),
        "prefix_maximum_stage_rank": max(RANK[item["maximum_reached_stage"]] for item in evidence[:10]),
        "post_prefix_grasp_lost": bool(any(grasps) and not grasps[-1]), "post_prefix_lift_lost": bool(any(lifts) and not lifts[-1]),
        "post_terminal_env_step_count": int(summary["post_terminal_env_step_count"]),
        "post_terminal_provider_request_count": int(summary["post_terminal_provider_request_count"]),
        "service_identity_drift": bool(summary["service_identity_drift"]),
        "infrastructure_failure": bool(summary["infrastructure_failure"]),
        "branch_manifest_file_sha256": sha256_file(branch / "branch_manifest.json"),
    }
    return expected, steps


def _mechanism(row: Mapping[str, Any]) -> str:
    if int(row["candidate_index"]) == 0: return "BASE_REFERENCE"
    if row["temporary_progress_lost_after_handoff"]: return "TEMPORARY_IMPROVEMENT_THEN_POLICY_REVERSION"
    if int(row["contact_duration_sim_steps"]) > 0 and int(row["grasp_evidence_duration_sim_steps"]) == 0: return "CONTACT_WITHOUT_STABLE_GRASP"
    if int(row["grasp_evidence_duration_sim_steps"]) > 0 and row["first_lift_environment_timestep"] is None: return "GRASP_WITHOUT_LIFT"
    if float(row["minimum_distance_improvement_vs_base_m"]) <= -THRESHOLDS["wrong_direction_margin_m"]: return "WRONG_GEOMETRIC_DIRECTION"
    return "LOCAL_RESIDUAL_SKILL_CLASS_INVALID" if row["behaviorally_distinct_from_base"] else "NO_BEHAVIORAL_EFFECT"


def _recompute_comparison(row: Mapping[str, Any], base: Mapping[str, Any], steps: list[dict[str, Any]], base_steps: list[dict[str, Any]]) -> dict[str, Any]:
    prefix, prefix_base = row["prefix_end_evidence"], base["prefix_end_evidence"]
    object_prefix = _object_delta(prefix, prefix_base)
    eef_prefix = _distance(prefix["eef_pose"]["position_xyz_m"], prefix_base["eef_pose"]["position_xyz_m"])
    maximum_eef, maximum_object = eef_prefix, object_prefix["maximum"]
    exact = object_reconvergence = None
    for index in range(10, min(len(steps), len(base_steps))):
        if exact is None and steps[index]["post_step_closure_hash"] == base_steps[index]["post_step_closure_hash"] and steps[index]["post_step_observation_hash"] == base_steps[index]["post_step_observation_hash"]:
            exact = index - 9
        current, current_base = steps[index]["evidence"], base_steps[index]["evidence"]
        object_value = _object_delta(current, current_base)["maximum"]
        eef_value = _distance(current["eef_pose"]["position_xyz_m"], current_base["eef_pose"]["position_xyz_m"])
        maximum_eef, maximum_object = max(maximum_eef, eef_value), max(maximum_object, object_value)
        if object_reconvergence is None and object_value <= THRESHOLDS["object_reconvergence_m"] and eef_value <= THRESHOLDS["eef_reconvergence_m"]:
            object_reconvergence = index - 9
    prefix_advantage = base["prefix_minimum_eef_to_bowl_distance_m"] - row["prefix_minimum_eef_to_bowl_distance_m"]
    local = bool(prefix_advantage >= 0.002 or row["prefix_contact_duration_sim_steps"] > base["prefix_contact_duration_sim_steps"] or row["prefix_grasp_duration_sim_steps"] > base["prefix_grasp_duration_sim_steps"] or row["prefix_lift_duration_sim_steps"] > base["prefix_lift_duration_sim_steps"] or row["prefix_maximum_stage_rank"] > base["prefix_maximum_stage_rank"])
    progress = bool(row["maximum_reached_stage_rank"] > base["maximum_reached_stage_rank"] or row["grasp_evidence_duration_sim_steps"] > base["grasp_evidence_duration_sim_steps"] or row["first_lift_environment_timestep"] is not None)
    lost = bool(progress and not row["final_evidence"]["bowl_grasp_state"] and float(row["final_evidence"]["bowl_vertical_displacement_from_initial"]) < 0.03 and not row["terminal_success"])
    result = {
        "minimum_distance_improvement_vs_base_m": base["minimum_eef_to_bowl_distance_m"] - row["minimum_eef_to_bowl_distance_m"],
        "prefix_minimum_distance_improvement_vs_base_m": prefix_advantage,
        "final_distance_improvement_vs_base_m": base["final_eef_to_bowl_distance_m"] - row["final_eef_to_bowl_distance_m"],
        "state_diverged_from_base_at_prefix_end": row["prefix_end_closure_hash"] != base["prefix_end_closure_hash"],
        "observation_diverged_from_base_at_prefix_end": row["prefix_end_observation_hash"] != base["prefix_end_observation_hash"],
        "eef_position_divergence_at_prefix_end_m": eef_prefix, "object_state_divergence_at_prefix_end_m": object_prefix,
        "maximum_aligned_eef_position_divergence_m": maximum_eef, "maximum_aligned_object_state_divergence_m": maximum_object,
        "behaviorally_distinct_from_base": bool(maximum_eef >= 0.002 or maximum_object >= 0.001 or row["contact_duration_sim_steps"] != base["contact_duration_sim_steps"] or row["maximum_reached_stage_rank"] != base["maximum_reached_stage_rank"]),
        "exact_trajectory_reconvergence_steps_after_prefix": exact, "object_eef_reconvergence_steps_after_prefix": object_reconvergence,
        "local_improvement_during_prefix": local, "temporary_progress_lost_after_handoff": lost,
    }
    result.update({key: row[key] for key in ("candidate_index", "contact_duration_sim_steps", "grasp_evidence_duration_sim_steps", "first_lift_environment_timestep")})
    result["secondary_mechanism"] = _mechanism(result)
    return result


def _primary(rows: list[dict[str, Any]]) -> str:
    mechanisms = Counter(row["secondary_mechanism"] for row in rows)
    if mechanisms["TEMPORARY_IMPROVEMENT_THEN_POLICY_REVERSION"]: return "TEMPORARY_IMPROVEMENT_THEN_POLICY_REVERSION"
    if mechanisms["GRASP_WITHOUT_LIFT"]: return "GRASP_WITHOUT_LIFT"
    if mechanisms["CONTACT_WITHOUT_STABLE_GRASP"]: return "CONTACT_WITHOUT_STABLE_GRASP"
    if any(row["behaviorally_distinct_from_base"] for row in rows): return "LOCAL_RESIDUAL_SKILL_CLASS_INVALID"
    if mechanisms["WRONG_GEOMETRIC_DIRECTION"] == len(rows): return "WRONG_GEOMETRIC_DIRECTION"
    if mechanisms["NO_BEHAVIORAL_EFFECT"] == len(rows): return "NO_BEHAVIORAL_EFFECT"
    return "UNRESOLVED"


def _family(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for family in sorted({row["candidate_family_group"] for row in rows}):
        values = [row for row in rows if row["candidate_family_group"] == family]
        result.append({
            "family_group": family, "branch_count": len(values),
            "candidate_pair_count": len({(row["parent_row"], row["candidate_index"]) for row in values}),
            "mean_minimum_distance_improvement_vs_base_m": sum(row["minimum_distance_improvement_vs_base_m"] for row in values) / len(values),
            "behaviorally_distinct_branch_count": sum(bool(row["behaviorally_distinct_from_base"]) for row in values),
            "contact_branch_count": sum(int(row["contact_duration_sim_steps"]) > 0 for row in values),
            "grasp_branch_count": sum(int(row["grasp_evidence_duration_sim_steps"]) > 0 for row in values),
            "lift_branch_count": sum(row["first_lift_environment_timestep"] is not None for row in values),
            "temporary_progress_lost_branch_count": sum(bool(row["temporary_progress_lost_after_handoff"]) for row in values),
            "secondary_mechanism_counts": dict(sorted(Counter(row["secondary_mechanism"] for row in values).items())),
        })
    return result


def _reconvergence(rows: list[dict[str, Any]]) -> dict[str, Any]:
    values = [row for row in rows if row["candidate_index"] != 0]
    exact = [row["exact_trajectory_reconvergence_steps_after_prefix"] for row in values if row["exact_trajectory_reconvergence_steps_after_prefix"] is not None]
    object_rows = [row["object_eef_reconvergence_steps_after_prefix"] for row in values if row["object_eef_reconvergence_steps_after_prefix"] is not None]
    return {
        "schema_version": "c3g_f4_a0_trajectory_reconvergence_summary_v1",
        "nonbase_branch_count": len(values), "exact_reconverged_branch_count": len(exact),
        "object_eef_reconverged_branch_count": len(object_rows),
        "mean_exact_reconvergence_steps_after_prefix": None if not exact else sum(exact) / len(exact),
        "mean_object_eef_reconvergence_steps_after_prefix": None if not object_rows else sum(object_rows) / len(object_rows),
        "local_improvement_branch_count": sum(bool(row["local_improvement_during_prefix"]) for row in values),
        "temporary_progress_lost_after_handoff_branch_count": sum(bool(row["temporary_progress_lost_after_handoff"]) for row in values),
        "exact_reconvergence_definition": "same aligned post-prefix closure and observation hashes",
        "object_eef_reconvergence_definition": THRESHOLDS,
    }


def validate(*, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve(); output = root / OUTPUT
    checks: dict[str, bool] = {}
    initial_manifest = _json(output / "F4_A0_MANIFEST.json")
    checks["collector_manifest_exact"] = bool(
        _canonical(initial_manifest) == initial_manifest["manifest_sha256"]
        and all(sha256_file(output / relative) == expected for relative, expected in initial_manifest["files_sha256"].items())
        and all(sha256_file(root / relative) == expected for relative, expected in initial_manifest["protocol_files_sha256"].items())
    )
    branch_rows = _jsonl(output / "branch_behavior_rows.jsonl")
    comparisons = _jsonl(output / "candidate_vs_base_rows.jsonl")
    checks["row_counts_96"] = len(branch_rows) == len(comparisons) == 96
    expected_coordinates = [(p, c, r) for p in PARENTS for c in range(8) for r in range(3)]
    checks["coordinates_exact"] = [(r["parent_row"], r["candidate_index"], r["repeat_index"]) for r in branch_rows] == expected_coordinates
    lift = float(_json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")["stage_thresholds"]["lift_delta_from_initial_m"])
    branch_core_exact = True; steps_by_id = {}
    for row in branch_rows:
        expected, steps = _recompute_branch(root, row, lift); steps_by_id[row["branch_id"]] = steps
        branch_core_exact = branch_core_exact and all(row[key] == value for key, value in expected.items())
    checks["branch_behavior_independently_exact"] = branch_core_exact
    lookup = {(r["parent_row"], r["candidate_index"], r["repeat_index"]): r for r in branch_rows}
    comparison_exact = True; independent_comparisons = []
    for row, actual in zip(branch_rows, comparisons):
        base = lookup[(row["parent_row"], 0, row["repeat_index"])]
        independent = _recompute_comparison(row, base, steps_by_id[row["branch_id"]], steps_by_id[base["branch_id"]])
        independent_comparisons.append({**actual, **independent})
        comparison_exact = comparison_exact and all(actual[key] == value for key, value in independent.items())
    checks["candidate_vs_base_independently_exact"] = comparison_exact
    mechanisms = _json(output / "parent_failure_mechanisms.json")
    expected_primary = {parent: _primary([row for row in independent_comparisons if row["parent_row"] == parent and row["candidate_index"] != 0]) for parent in PARENTS}
    expected_secondary = {}
    for parent in PARENTS:
        expected_secondary[parent] = []
        for candidate in range(1, 8):
            values = sorted(
                [row for row in independent_comparisons if row["parent_row"] == parent and row["candidate_index"] == candidate],
                key=lambda row: row["repeat_index"],
            )
            repeat_mechanisms = [row["secondary_mechanism"] for row in values]
            stable = len(set(repeat_mechanisms)) == 1
            expected_secondary[parent].append({
                "candidate_index": candidate, "candidate_id": values[0]["candidate_id"],
                "candidate_family": values[0]["candidate_family"], "repeat_mechanisms": repeat_mechanisms,
                "secondary_mechanism_repeat_exact": stable,
                "secondary_mechanism": repeat_mechanisms[0] if stable else "UNRESOLVED",
            })
    checks["parent_primary_unique_and_exact"] = bool(
        len(mechanisms) == 4 and len({row["parent_row"] for row in mechanisms}) == 4
        and all(
            row["primary_mechanism_unique"] is True
            and row["primary_mechanism"] == expected_primary[row["parent_row"]]
            and row["candidate_secondary_mechanisms"] == expected_secondary[row["parent_row"]]
            for row in mechanisms
        )
    )
    checks["family_summary_independently_exact"] = _json(output / "family_behavior_summary.json") == _family(independent_comparisons)
    checks["reconvergence_summary_independently_exact"] = _json(output / "trajectory_reconvergence_summary.json") == _reconvergence(independent_comparisons)
    report = _json(output / "F4_A0_REPORT.json"); route = _json(output / "F4_A0_ROUTE.json")
    checks["route_exact"] = bool(
        all(value != "UNRESOLVED" for value in expected_primary.values())
        and report["status"] == route["status"] == PASS
        and route["next_status"] == "F4_A1_SUCCESS_SKILL_COLLECTION_AUTHORIZED_NOT_RUN"
    )
    checks["zero_execution_boundaries"] = report["execution_counts"] == {
        "new_simulator_branches": 0, "new_provider_requests": 0,
        "candidate_outcomes_generated": 0, "critic_training_runs": 0,
    }
    method = _json(root / PROTOCOLS[0]); a1 = _json(root / PROTOCOLS[1]); a2 = _json(root / PROTOCOLS[2]); f4b = _json(root / PROTOCOLS[3])
    checks["ocs_method_contract_exact"] = bool(
        method["method_name"] == "Object-Centric Closed-loop Skill C3G"
        and method["skill_segmentation"] == ["MOVE_TO_PREGRASP", "ALIGN_WITH_BOWL", "DESCEND_TO_CONTACT", "CLOSE_AND_HOLD", "VERIFY_GRASP", "INITIAL_LIFT", "HANDOFF_TO_PI05"]
        and method["closed_loop_execution"]["recompute_error_every_actions"] == 5
        and method["closed_loop_execution"]["fixed_10_step_handoff_forbidden"] is True
        and method["joint_pose_gripper_generation"]["gripper_timing_only_candidate_forbidden"] is True
        and len(method["k8_semantics"]) == 8
    )
    checks["future_protocol_boundaries_exact"] = bool(
        a1["executed"] is False and a1["source_init_rows"] == [0, 4]
        and a2["status"] == "FROZEN_NOT_AUTHORIZED_NOT_RUN" and a2["maximum_branches"] == 96
        and a2["decision_gate"]["zero_of_four"] == "STOP_LOCAL_CORRECTION_FRAMEWORK_REPLAN_REQUIRED"
        and a2["decision_gate"]["at_least_one_of_four"] == "F4_B_VISUAL_KEYPOINT_GENERATOR_AUTHORIZED_NOT_RUN"
        and f4b["status"] == "DRAFT_NOT_AUTHORIZED_NOT_RUN"
        and all(protocol["critic_training_authorized"] is False for protocol in (method, a1, a2, f4b))
    )
    checks["negative_result_preserved"] = report["input_negative_result_preserved"] == {"oracle_at_8": 0.0, "conditional_opportunity_at_8": 0.0}
    checks["all_checks_pass"] = all(checks.values())
    validation = {
        "schema_version": "c3g_f4_a0_independent_validation_v1",
        "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate", "verification_status": "VERIFIED" if checks["all_checks_pass"] else "FAILED", "version_label": "f4_a0_zero_opportunity_audit_v1"},
        "status": VALIDATION_PASS if checks["all_checks_pass"] else BLOCKED,
        "check_count": len(checks) - 1, "checks": checks,
        "independently_recomputed_parent_primary_mechanisms": expected_primary,
        "collector_implementation_imported": False,
        "new_simulator_branches": 0, "new_provider_requests": 0,
    }
    _atomic_json(output / "F4_A0_INDEPENDENT_VALIDATION.json", validation)
    if checks["all_checks_pass"]:
        report["material_passport"]["verification_status"] = VALIDATION_PASS
        _atomic_json(output / "F4_A0_REPORT.json", report)
    files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name != "F4_A0_MANIFEST.json"}
    final_manifest = {"schema_version": "c3g_f4_a0_manifest_v1", "status": PASS if checks["all_checks_pass"] else BLOCKED, "files_sha256": files, "protocol_files_sha256": {relative: sha256_file(root / relative) for relative in PROTOCOLS}}
    final_manifest["manifest_sha256"] = sha256_json(final_manifest)
    _atomic_json(output / "F4_A0_MANIFEST.json", final_manifest)
    if not checks["all_checks_pass"]:
        raise F4A0ValidationError(f"{BLOCKED}: {checks}")
    return validation
