"""Offline F4-A0 zero-opportunity mechanism audit and protocol closure."""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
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
STAGE_RANK = {stage: index for index, stage in enumerate(STAGES)}
PASS = "F4_A0_MECHANISM_AUDIT_PASS"
UNRESOLVED = "F4_A0_FAILURE_MECHANISM_UNRESOLVED"
BLOCKED = "F4_A0_BLOCKED_INPUT_OR_MANIFEST_DRIFT"
NEXT = "F4_A1_SUCCESS_SKILL_COLLECTION_AUTHORIZED_NOT_RUN"
PROTOCOLS = (
    "protocols/F4_OCS_C3G_METHOD_PROTOCOL.json",
    "protocols/F4_A1_SUCCESS_SKILL_COLLECTION_PROTOCOL.json",
    "protocols/F4_A2_PRIVILEGED_OCS_C3G_UPPER_BOUND_PROTOCOL.json",
    "protocols/F4_B_VISUAL_KEYPOINT_GENERATOR_PROTOCOL_DRAFT.json",
)
THRESHOLDS = {
    "eef_behavior_effect_m": 0.002,
    "object_behavior_effect_m": 0.001,
    "distance_improvement_m": 0.002,
    "wrong_direction_margin_m": 0.005,
    "object_reconvergence_m": 0.001,
    "eef_reconvergence_m": 0.002,
    "prefix_steps": 10,
}


class F4A0Error(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def _atomic_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    _atomic_bytes(path, b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows))


def _canonical_manifest(value: Mapping[str, Any]) -> str:
    return sha256_json({key: item for key, item in value.items() if key != "manifest_sha256"})


def _manifest_exact(directory: Path, name: str) -> bool:
    manifest = _json(directory / name)
    return bool(
        _canonical_manifest(manifest) == manifest["manifest_sha256"]
        and all((directory / relative).is_file() and sha256_file(directory / relative) == expected
                for relative, expected in manifest["files_sha256"].items())
    )


def _git_clean(root: Path) -> bool:
    return not subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _git_head(root: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _distance(first: Iterable[float], second: Iterable[float]) -> float:
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(first, second)))


def _max_run(values: Iterable[bool]) -> int:
    maximum = current = 0
    for value in values:
        current = current + 1 if value else 0
        maximum = max(maximum, current)
    return maximum


def _episodes(values: Iterable[bool]) -> int:
    previous = False
    count = 0
    for value in values:
        if value and not previous:
            count += 1
        previous = bool(value)
    return count


def _parent_dir(root: Path, parent: int) -> Path:
    return (
        root / "outputs/f3_a_stage_aware_multi_parent_replay_attempt_2/episodes"
        / f"task-05-init-{parent:02d}-repeat-0/parents/decision-{DECISIONS[parent]:03d}"
    )


def verify_t0(root: Path) -> dict[str, Any]:
    checks: dict[str, bool] = {}
    execution = _json(root / "F4_A0_EXECUTION_PROTOCOL.json")
    checks["execution_source_hashes_exact"] = all(
        (root / relative).is_file() and sha256_file(root / relative) == expected
        for relative, expected in execution["source_sha256"].items()
    )
    checks["execution_input_hashes_exact"] = all(
        (root / relative).is_file() and sha256_file(root / relative) == expected
        for relative, expected in execution["input_file_sha256"].items()
    )
    checks["source_lock_commit_is_ancestor"] = subprocess.run(
        ["git", "merge-base", "--is-ancestor", execution["source_lock_commit"], "HEAD"], cwd=root
    ).returncode == 0
    checks["zero_execution_boundaries_frozen"] = execution["execution_counts"] == {
        "new_simulator_branches": 0, "new_provider_requests": 0,
        "candidate_outcomes_generated": 0, "critic_training_runs": 0,
    }
    checks["classification_thresholds_frozen"] = execution["classification_thresholds"] == THRESHOLDS
    complete = root / "outputs/f3_d_candidate_truth_complete"
    checks["f3_d_complete_manifest_exact"] = _manifest_exact(complete, "F3_D_MANIFEST.json")
    references = _jsonl(complete / "F3_D_BRANCH_ROWS.jsonl")
    expected = [(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)]
    coordinates = [
        (int(row["branch_summary"]["parent_row"]), int(row["branch_summary"]["candidate_index"]),
         int(row["branch_summary"]["repeat_index"])) for row in references
    ]
    checks["coordinates_96_complete_unique_ordered"] = coordinates == expected and len(set(coordinates)) == 96
    branch_exact = len(references) == 96
    for reference in references:
        branch = root / reference["source_branch_path"]
        manifest = _json(branch / "branch_manifest.json")
        branch_exact = branch_exact and bool(
            _canonical_manifest(manifest) == manifest["manifest_sha256"]
            and sha256_file(branch / "branch_manifest.json") == reference["branch_manifest_file_sha256"]
            and all(sha256_file(branch / relative) == expected_hash
                    for relative, expected_hash in manifest["files_sha256"].items())
        )
    checks["branch_manifests_and_files_96_exact"] = branch_exact
    pairs = _jsonl(complete / "F3_D_PAIR_STABILITY_ROWS.jsonl")
    checks["pairs_32_each_3_repeats"] = len(pairs) == 32 and all(int(row["repeat_count"]) == 3 for row in pairs)
    validation = _json(complete / "F3_D_INDEPENDENT_VALIDATION.json")
    checks["f3_d_independent_validation_pass"] = bool(
        validation["status"] == "F3_D_R1_INDEPENDENT_VALIDATION_PASS"
        and all(validation["checks"].values())
    )
    checks["f3_b_parent_identity_exact"] = _manifest_exact(
        root / "outputs/f3_b_multi_parent_recoverability", "F3_B_MANIFEST.json"
    )
    checks["f3_c_candidate_identity_exact"] = _manifest_exact(
        root / "outputs/f3_c_stage_conditioned_k8", "F3_C_MANIFEST.json"
    )
    metrics = _json(complete / "F3_D_METRICS.json")
    checks["infrastructure_failures_zero"] = int(metrics["infrastructure_failure_count"]) == 0
    checks["nondeterministic_pairs_zero"] = int(metrics["nondeterministic_candidate_count"]) == 0
    completion = _json(root / "F3_D_R1_ATTEMPT_4_COMPLETION.json")
    checks["partial_outcomes_used_for_tuning_false"] = completion["partial_outcomes_used_for_tuning"] is False
    checks["git_worktree_clean"] = _git_clean(root)
    checks["output_path_fresh"] = not (root / OUTPUT).exists()
    checks["protocols_present"] = all((root / relative).is_file() for relative in PROTOCOLS)
    checks["all_checks_pass"] = all(checks.values())
    return {
        "schema_version": "c3g_f4_a0_t0_v1",
        "status": "PASS" if checks["all_checks_pass"] else BLOCKED,
        "checks": checks,
        "references": references,
    }


def _extract_branch(
    root: Path, reference: Mapping[str, Any], lift_threshold: float,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary = reference["branch_summary"]
    branch = root / reference["source_branch_path"]
    steps = _jsonl(branch / "step_rows.jsonl")
    evidence = [row["evidence"] for row in steps]
    parent = int(summary["parent_row"])
    metadata = _json(_parent_dir(root, parent) / "parent_metadata.json")
    initial = metadata["pre_action_evidence"]
    distances = [float(row["eef_to_black_bowl_distance"]) for row in evidence]
    minimum_index = min(range(len(distances)), key=distances.__getitem__)
    contacts = [bool(row["gripper_to_bowl_contact"]) for row in evidence]
    grasps = [bool(row["bowl_grasp_state"]) for row in evidence]
    closes = [float(row["environment_action"][-1]) > 0.0 for row in steps]
    lifts = [
        float(row["bowl_vertical_displacement_from_initial"]) >= lift_threshold
        or STAGE_RANK[row["maximum_reached_stage"]] >= STAGE_RANK["S3_LIFT_FROM_RAMEKIN"]
        for row in evidence
    ]
    first = lambda values: next((index for index, value in enumerate(values) if value), None)
    close_index, contact_index, grasp_index, lift_index = map(first, (closes, contacts, grasps, lifts))
    close_displacements = [float(evidence[index]["bowl_displacement_from_initial_pose"]) for index, value in enumerate(closes) if value]
    maximum_stage = str(summary["maximum_reached_stage"])
    row = {
        "schema_version": "c3g_f4_a0_branch_behavior_v1",
        "branch_id": summary["branch_id"],
        "source": reference["source"],
        "source_branch_path": reference["source_branch_path"],
        "branch_manifest_file_sha256": reference["branch_manifest_file_sha256"],
        "parent_row": parent,
        "candidate_index": int(summary["candidate_index"]),
        "repeat_index": int(summary["repeat_index"]),
        "candidate_id": summary["candidate_id"],
        "candidate_family": summary["candidate_family"],
        "candidate_family_group": summary["candidate_family_group"],
        "initial_eef_to_bowl_distance_m": float(initial["eef_to_black_bowl_distance"]),
        "minimum_eef_to_bowl_distance_m": distances[minimum_index],
        "final_eef_to_bowl_distance_m": distances[-1],
        "minimum_distance_branch_step_index": minimum_index,
        "minimum_distance_decision_index": int(steps[minimum_index]["decision_index"]),
        "minimum_distance_environment_timestep": int(steps[minimum_index]["environment_timestep"]),
        "first_bowl_contact_environment_timestep": None if contact_index is None else int(steps[contact_index]["environment_timestep"]),
        "contact_duration_sim_steps": sum(contacts),
        "maximum_contiguous_contact_duration_sim_steps": _max_run(contacts),
        "contact_episode_count": _episodes(contacts),
        "first_gripper_close_environment_timestep": None if close_index is None else int(steps[close_index]["environment_timestep"]),
        "close_to_contact_offset_sim_steps": None if close_index is None or contact_index is None else contact_index - close_index,
        "grasp_evidence_duration_sim_steps": sum(grasps),
        "maximum_grasp_evidence_sim_steps": _max_run(grasps),
        "bowl_displacement_range_during_close_m": None if not close_displacements else max(close_displacements) - min(close_displacements),
        "maximum_bowl_height_relative_to_ramekin_m": max(float(item["bowl_height_relative_to_ramekin"]) for item in evidence),
        "maximum_bowl_displacement_m": max(float(item["bowl_displacement_from_initial_pose"]) for item in evidence),
        "first_lift_environment_timestep": None if lift_index is None else int(steps[lift_index]["environment_timestep"]),
        "grasp_to_lift_delay_sim_steps": None if grasp_index is None or lift_index is None else lift_index - grasp_index,
        "maximum_reached_stage": maximum_stage,
        "maximum_reached_stage_rank": STAGE_RANK[maximum_stage],
        "stage_transition_count": int(summary["stage_transition_count"]),
        "time_in_maximum_stage_sim_steps": sum(item["maximum_reached_stage"] == maximum_stage for item in evidence),
        "minimum_bowl_to_plate_distance_m": min(float(item["bowl_to_plate_distance"]) for item in evidence),
        "final_failure_type": summary["failure_type"],
        "terminal_success": bool(summary["terminal_success"]),
        "prefix_end_closure_hash": steps[9]["post_step_closure_hash"],
        "prefix_end_observation_hash": steps[9]["post_step_observation_hash"],
        "prefix_end_evidence": evidence[9],
        "final_evidence": evidence[-1],
        "prefix_minimum_eef_to_bowl_distance_m": min(distances[:10]),
        "prefix_contact_duration_sim_steps": sum(contacts[:10]),
        "prefix_grasp_duration_sim_steps": sum(grasps[:10]),
        "prefix_lift_duration_sim_steps": sum(lifts[:10]),
        "prefix_maximum_stage_rank": max(STAGE_RANK[item["maximum_reached_stage"]] for item in evidence[:10]),
        "post_prefix_grasp_lost": bool(any(grasps) and not grasps[-1]),
        "post_prefix_lift_lost": bool(any(lifts) and not lifts[-1]),
        "post_terminal_env_step_count": int(summary["post_terminal_env_step_count"]),
        "post_terminal_provider_request_count": int(summary["post_terminal_provider_request_count"]),
        "service_identity_drift": bool(summary["service_identity_drift"]),
        "infrastructure_failure": bool(summary["infrastructure_failure"]),
    }
    return row, steps


def _object_divergence(candidate: Mapping[str, Any], base: Mapping[str, Any]) -> dict[str, float]:
    values = {
        label: _distance(candidate[key]["position_xyz_m"], base[key]["position_xyz_m"])
        for label, key in (("bowl", "black_bowl_pose"), ("plate", "plate_pose"), ("ramekin", "ramekin_pose"))
    }
    values["maximum"] = max(values.values())
    return values


def _secondary_mechanism(row: Mapping[str, Any]) -> str:
    if int(row["candidate_index"]) == 0:
        return "BASE_REFERENCE"
    if bool(row["temporary_progress_lost_after_handoff"]):
        return "TEMPORARY_IMPROVEMENT_THEN_POLICY_REVERSION"
    if int(row["contact_duration_sim_steps"]) > 0 and int(row["grasp_evidence_duration_sim_steps"]) == 0:
        return "CONTACT_WITHOUT_STABLE_GRASP"
    if int(row["grasp_evidence_duration_sim_steps"]) > 0 and row["first_lift_environment_timestep"] is None:
        return "GRASP_WITHOUT_LIFT"
    if float(row["minimum_distance_improvement_vs_base_m"]) <= -THRESHOLDS["wrong_direction_margin_m"]:
        return "WRONG_GEOMETRIC_DIRECTION"
    if bool(row["behaviorally_distinct_from_base"]):
        return "LOCAL_RESIDUAL_SKILL_CLASS_INVALID"
    return "NO_BEHAVIORAL_EFFECT"


def _compare_to_base(
    branch_rows: list[dict[str, Any]], steps_by_id: Mapping[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    lookup = {(row["parent_row"], row["candidate_index"], row["repeat_index"]): row for row in branch_rows}
    comparisons: list[dict[str, Any]] = []
    for row in branch_rows:
        parent, candidate, repeat = int(row["parent_row"]), int(row["candidate_index"]), int(row["repeat_index"])
        base = lookup[(parent, 0, repeat)]
        candidate_steps, base_steps = steps_by_id[row["branch_id"]], steps_by_id[base["branch_id"]]
        prefix_candidate, prefix_base = row["prefix_end_evidence"], base["prefix_end_evidence"]
        object_divergence = _object_divergence(prefix_candidate, prefix_base)
        eef_divergence = _distance(prefix_candidate["eef_pose"]["position_xyz_m"], prefix_base["eef_pose"]["position_xyz_m"])
        exact_reconvergence = None
        object_reconvergence = None
        maximum_eef_divergence = eef_divergence
        maximum_object_divergence = object_divergence["maximum"]
        for index in range(10, min(len(candidate_steps), len(base_steps))):
            if exact_reconvergence is None and (
                candidate_steps[index]["post_step_closure_hash"] == base_steps[index]["post_step_closure_hash"]
                and candidate_steps[index]["post_step_observation_hash"] == base_steps[index]["post_step_observation_hash"]
            ):
                exact_reconvergence = index - 9
            candidate_evidence, base_evidence = candidate_steps[index]["evidence"], base_steps[index]["evidence"]
            current_object = _object_divergence(candidate_evidence, base_evidence)["maximum"]
            current_eef = _distance(candidate_evidence["eef_pose"]["position_xyz_m"], base_evidence["eef_pose"]["position_xyz_m"])
            maximum_object_divergence = max(maximum_object_divergence, current_object)
            maximum_eef_divergence = max(maximum_eef_divergence, current_eef)
            if (
                object_reconvergence is None
                and current_object <= THRESHOLDS["object_reconvergence_m"]
                and current_eef <= THRESHOLDS["eef_reconvergence_m"]
            ):
                object_reconvergence = index - 9
        prefix_distance_advantage = float(base["prefix_minimum_eef_to_bowl_distance_m"]) - float(row["prefix_minimum_eef_to_bowl_distance_m"])
        prefix_stage_advantage = int(row["prefix_maximum_stage_rank"]) > int(base["prefix_maximum_stage_rank"])
        local_improvement = bool(
            prefix_distance_advantage >= THRESHOLDS["distance_improvement_m"]
            or int(row["prefix_contact_duration_sim_steps"]) > int(base["prefix_contact_duration_sim_steps"])
            or int(row["prefix_grasp_duration_sim_steps"]) > int(base["prefix_grasp_duration_sim_steps"])
            or int(row["prefix_lift_duration_sim_steps"]) > int(base["prefix_lift_duration_sim_steps"])
            or prefix_stage_advantage
        )
        progress_ever = bool(
            int(row["maximum_reached_stage_rank"]) > int(base["maximum_reached_stage_rank"])
            or int(row["grasp_evidence_duration_sim_steps"]) > int(base["grasp_evidence_duration_sim_steps"])
            or row["first_lift_environment_timestep"] is not None
        )
        progress_lost = bool(
            progress_ever and not bool(row["final_evidence"]["bowl_grasp_state"])
            and float(row["final_evidence"]["bowl_vertical_displacement_from_initial"]) < 0.03
            and not bool(row["terminal_success"])
        )
        comparison = {
            "schema_version": "c3g_f4_a0_candidate_vs_base_v1",
            "branch_id": row["branch_id"], "base_branch_id": base["branch_id"],
            "parent_row": parent, "candidate_index": candidate, "repeat_index": repeat,
            "candidate_id": row["candidate_id"], "candidate_family": row["candidate_family"],
            "candidate_family_group": row["candidate_family_group"],
            "minimum_distance_improvement_vs_base_m": float(base["minimum_eef_to_bowl_distance_m"]) - float(row["minimum_eef_to_bowl_distance_m"]),
            "prefix_minimum_distance_improvement_vs_base_m": prefix_distance_advantage,
            "final_distance_improvement_vs_base_m": float(base["final_eef_to_bowl_distance_m"]) - float(row["final_eef_to_bowl_distance_m"]),
            "state_diverged_from_base_at_prefix_end": row["prefix_end_closure_hash"] != base["prefix_end_closure_hash"],
            "observation_diverged_from_base_at_prefix_end": row["prefix_end_observation_hash"] != base["prefix_end_observation_hash"],
            "eef_position_divergence_at_prefix_end_m": eef_divergence,
            "object_state_divergence_at_prefix_end_m": object_divergence,
            "maximum_aligned_eef_position_divergence_m": maximum_eef_divergence,
            "maximum_aligned_object_state_divergence_m": maximum_object_divergence,
            "behaviorally_distinct_from_base": bool(
                maximum_eef_divergence >= THRESHOLDS["eef_behavior_effect_m"]
                or maximum_object_divergence >= THRESHOLDS["object_behavior_effect_m"]
                or int(row["contact_duration_sim_steps"]) != int(base["contact_duration_sim_steps"])
                or int(row["maximum_reached_stage_rank"]) != int(base["maximum_reached_stage_rank"])
            ),
            "exact_trajectory_reconvergence_steps_after_prefix": exact_reconvergence,
            "object_eef_reconvergence_steps_after_prefix": object_reconvergence,
            "local_improvement_during_prefix": local_improvement,
            "temporary_progress_lost_after_handoff": progress_lost,
            "contact_duration_sim_steps": row["contact_duration_sim_steps"],
            "grasp_evidence_duration_sim_steps": row["grasp_evidence_duration_sim_steps"],
            "first_lift_environment_timestep": row["first_lift_environment_timestep"],
            "maximum_reached_stage": row["maximum_reached_stage"],
            "terminal_success": row["terminal_success"],
        }
        comparison["secondary_mechanism"] = _secondary_mechanism(comparison)
        comparisons.append(comparison)
    return comparisons


def _parent_mechanisms(comparisons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for parent in PARENTS:
        rows = [row for row in comparisons if row["parent_row"] == parent and row["candidate_index"] != 0]
        per_candidate = []
        for candidate in range(1, 8):
            repeats = sorted(
                [row for row in rows if row["candidate_index"] == candidate],
                key=lambda row: row["repeat_index"],
            )
            repeat_mechanisms = [row["secondary_mechanism"] for row in repeats]
            stable = len(set(repeat_mechanisms)) == 1
            per_candidate.append({
                "candidate_index": candidate,
                "candidate_id": repeats[0]["candidate_id"],
                "candidate_family": repeats[0]["candidate_family"],
                "repeat_mechanisms": repeat_mechanisms,
                "secondary_mechanism_repeat_exact": stable,
                "secondary_mechanism": repeat_mechanisms[0] if stable else "UNRESOLVED",
            })
        counts = Counter(row["secondary_mechanism"] for row in per_candidate)
        if counts["TEMPORARY_IMPROVEMENT_THEN_POLICY_REVERSION"]:
            primary = "TEMPORARY_IMPROVEMENT_THEN_POLICY_REVERSION"
        elif counts["GRASP_WITHOUT_LIFT"]:
            primary = "GRASP_WITHOUT_LIFT"
        elif counts["CONTACT_WITHOUT_STABLE_GRASP"]:
            primary = "CONTACT_WITHOUT_STABLE_GRASP"
        elif any(row["behaviorally_distinct_from_base"] for row in rows):
            primary = "LOCAL_RESIDUAL_SKILL_CLASS_INVALID"
        elif counts["WRONG_GEOMETRIC_DIRECTION"] == len(rows):
            primary = "WRONG_GEOMETRIC_DIRECTION"
        elif all(row["secondary_mechanism"] == "NO_BEHAVIORAL_EFFECT" for row in rows):
            primary = "NO_BEHAVIORAL_EFFECT"
        else:
            primary = "UNRESOLVED"
        results.append({
            "schema_version": "c3g_f4_a0_parent_failure_mechanism_v1",
            "parent_row": parent,
            "primary_mechanism": primary,
            "primary_mechanism_unique": True,
            "candidate_secondary_mechanism_counts": dict(sorted(counts.items())),
            "candidate_secondary_mechanisms": per_candidate,
            "behaviorally_distinct_nonbase_branch_count": sum(bool(row["behaviorally_distinct_from_base"]) for row in rows),
            "temporary_progress_lost_branch_count": sum(bool(row["temporary_progress_lost_after_handoff"]) for row in rows),
            "contact_without_grasp_branch_count": sum(
                row["secondary_mechanism"] == "CONTACT_WITHOUT_STABLE_GRASP" for row in rows
            ),
            "evidence_basis": "96-branch offline privileged object evidence; no new outcomes",
        })
    return results


def _family_summary(comparisons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results = []
    for family in sorted({row["candidate_family_group"] for row in comparisons}):
        rows = [row for row in comparisons if row["candidate_family_group"] == family]
        results.append({
            "family_group": family,
            "branch_count": len(rows),
            "candidate_pair_count": len({(row["parent_row"], row["candidate_index"]) for row in rows}),
            "mean_minimum_distance_improvement_vs_base_m": sum(row["minimum_distance_improvement_vs_base_m"] for row in rows) / len(rows),
            "behaviorally_distinct_branch_count": sum(bool(row["behaviorally_distinct_from_base"]) for row in rows),
            "contact_branch_count": sum(int(row["contact_duration_sim_steps"]) > 0 for row in rows),
            "grasp_branch_count": sum(int(row["grasp_evidence_duration_sim_steps"]) > 0 for row in rows),
            "lift_branch_count": sum(row["first_lift_environment_timestep"] is not None for row in rows),
            "temporary_progress_lost_branch_count": sum(bool(row["temporary_progress_lost_after_handoff"]) for row in rows),
            "secondary_mechanism_counts": dict(sorted(Counter(row["secondary_mechanism"] for row in rows).items())),
        })
    return results


def _reconvergence_summary(comparisons: list[dict[str, Any]]) -> dict[str, Any]:
    nonbase = [row for row in comparisons if row["candidate_index"] != 0]
    exact = [row["exact_trajectory_reconvergence_steps_after_prefix"] for row in nonbase if row["exact_trajectory_reconvergence_steps_after_prefix"] is not None]
    object_rows = [row["object_eef_reconvergence_steps_after_prefix"] for row in nonbase if row["object_eef_reconvergence_steps_after_prefix"] is not None]
    return {
        "schema_version": "c3g_f4_a0_trajectory_reconvergence_summary_v1",
        "nonbase_branch_count": len(nonbase),
        "exact_reconverged_branch_count": len(exact),
        "object_eef_reconverged_branch_count": len(object_rows),
        "mean_exact_reconvergence_steps_after_prefix": None if not exact else sum(exact) / len(exact),
        "mean_object_eef_reconvergence_steps_after_prefix": None if not object_rows else sum(object_rows) / len(object_rows),
        "local_improvement_branch_count": sum(bool(row["local_improvement_during_prefix"]) for row in nonbase),
        "temporary_progress_lost_after_handoff_branch_count": sum(bool(row["temporary_progress_lost_after_handoff"]) for row in nonbase),
        "exact_reconvergence_definition": "same aligned post-prefix closure and observation hashes",
        "object_eef_reconvergence_definition": THRESHOLDS,
    }


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# F4-A0 Zero-Opportunity Mechanism Audit", "", f"Status: `{report['status']}`", "",
        "This audit is fully offline and preserves the F3-D Oracle@8=0 negative result.", "",
        "## Parent mechanisms", "",
    ]
    for row in report["parent_failure_mechanisms"]:
        lines.append(f"- Parent {row['parent_row']}: `{row['primary_mechanism']}`")
    lines.extend(("", "## Boundaries", "", "- New simulator branches: `0`", "- New provider requests: `0`",
                  "- Candidate outcomes generated: `0`", "- Critic training runs: `0`", "- F4-A1: `AUTHORIZED_NOT_RUN`", ""))
    return "\n".join(lines)


def _write_manifest(root: Path, output: Path, status: str) -> None:
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*")) if path.is_file() and path.name != "F4_A0_MANIFEST.json"
    }
    manifest = {
        "schema_version": "c3g_f4_a0_manifest_v1", "status": status,
        "files_sha256": files,
        "protocol_files_sha256": {relative: sha256_file(root / relative) for relative in PROTOCOLS},
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / "F4_A0_MANIFEST.json", manifest)


def run_audit(*, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    preflight = verify_t0(root)
    if preflight["status"] != "PASS":
        raise F4A0Error(f"{BLOCKED}: {preflight['checks']}")
    output = root / OUTPUT
    output.mkdir(parents=True)
    started = datetime.now(timezone.utc).isoformat()
    log = [f"started_at_utc={started}", f"git_commit={_git_head(root)}", "mode=offline_read_only_inputs", "new_simulator_branches=0", "new_provider_requests=0"]
    base_protocol = _json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    lift_threshold = float(base_protocol["stage_thresholds"]["lift_delta_from_initial_m"])
    branch_rows: list[dict[str, Any]] = []
    steps_by_id: dict[str, list[dict[str, Any]]] = {}
    for reference in preflight["references"]:
        row, steps = _extract_branch(root, reference, lift_threshold)
        branch_rows.append(row)
        steps_by_id[row["branch_id"]] = steps
    comparisons = _compare_to_base(branch_rows, steps_by_id)
    mechanisms = _parent_mechanisms(comparisons)
    families = _family_summary(comparisons)
    reconvergence = _reconvergence_summary(comparisons)
    route = UNRESOLVED if any(row["primary_mechanism"] == "UNRESOLVED" for row in mechanisms) else PASS
    route_record = {
        "schema_version": "c3g_f4_a0_route_v1", "status": route,
        "next_status": NEXT if route == PASS else None,
        "f4_a1_authorized_not_run": route == PASS,
        "f4_a2_not_run": True, "f4_b_not_run": True, "critic": "NOT_AUTHORIZED",
    }
    report = {
        "schema_version": "c3g_f4_a0_report_v1",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate",
            "origin_date": datetime.now(timezone.utc).isoformat(), "verification_status": "PENDING_INDEPENDENT_VALIDATION",
            "version_label": "f4_a0_zero_opportunity_audit_v1",
        },
        "status": route,
        "input_f3_d_route": "STOP_CANDIDATE_ROUTE_LOW_OPPORTUNITY",
        "input_negative_result_preserved": {"oracle_at_8": 0.0, "conditional_opportunity_at_8": 0.0},
        "branch_count": len(branch_rows), "candidate_vs_base_row_count": len(comparisons),
        "parent_failure_mechanisms": mechanisms,
        "family_behavior_summary": families,
        "trajectory_reconvergence_summary": reconvergence,
        "classification_thresholds": THRESHOLDS,
        "execution_counts": {"new_simulator_branches": 0, "new_provider_requests": 0,
                             "candidate_outcomes_generated": 0, "critic_training_runs": 0},
        "route": route_record,
        "protocol_files_sha256": {relative: sha256_file(root / relative) for relative in PROTOCOLS},
        "partial_outcomes_used_for_tuning": False,
    }
    _atomic_jsonl(output / "branch_behavior_rows.jsonl", branch_rows)
    _atomic_jsonl(output / "candidate_vs_base_rows.jsonl", comparisons)
    _atomic_json(output / "parent_failure_mechanisms.json", mechanisms)
    _atomic_json(output / "family_behavior_summary.json", families)
    _atomic_json(output / "trajectory_reconvergence_summary.json", reconvergence)
    _atomic_json(output / "F4_A0_REPORT.json", report)
    _atomic_bytes(output / "F4_A0_REPORT.md", _report_markdown(report).encode())
    _atomic_json(output / "F4_A0_ROUTE.json", route_record)
    log.extend((f"completed_at_utc={datetime.now(timezone.utc).isoformat()}", "branches_recomputed=96", f"route={route}"))
    _atomic_bytes(output / "F4_A0_EXECUTION.log", ("\n".join(log) + "\n").encode())
    _write_manifest(root, output, route)
    return report
