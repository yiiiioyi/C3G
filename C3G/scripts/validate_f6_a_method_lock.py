"""Independent validator for the F6-A C3G-OCBS method and claim lock."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from c3g.utils.hashing import sha256_file


MAIN_FAMILY = "OBJECT_CENTRIC_GEOMETRY_K8"
FAMILIES = [
    "BASE_PI05",
    "OLD_TEMPORAL_RESIDUAL_K8",
    "WORLD_FRAME_GEOMETRY_K8",
    "MAGNITUDE_MATCHED_BLIND_K8",
    "OBJECT_CENTRIC_GEOMETRY_K8",
]
LANDMARKS = ["pregrasp", "alignment", "contact_region_pose", "grasp_region_pose", "initial_lift_direction_pose"]
REMOVED = ["EVENT_FACTORIZED_FULL_GRAPH", "source-specific gripper timing", "skill_completed claim", "handoff completion claim"]
CLAIM = "短时对象中心几何干预能够改变失败状态，并将部分状态引导回 frozen pi0.5 的可恢复区域。"


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def validate(root: Path) -> dict[str, Any]:
    method = load(root / "C3G_OCBS_METHOD_LOCK.json")
    claim = load(root / "C3G_OCBS_CLAIM_BOUNDARY.json")
    markdown = (root / "C3G_OCBS_METHOD_LOCK.md").read_text()
    completion = load(root / "F5_TASK5_FAMILY_COMPLETION.json")
    report = load(root / "outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_REPORT.json")
    independent = load(root / "outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_INDEPENDENT_VALIDATION.json")
    checks = {
        "f5_route_independently_validated": completion["status"] == report["status"] == independent["status"] == "TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED" and independent["validation_pass"] is True,
        "frozen_evidence_hashes_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in method["frozen_evidence_sha256"].items()),
        "method_name_and_main_family_exact": method["method_name"] == "C3G-OCBS" and method["method_expansion"] == "Counterfactual Object-Centric Basin Steering for Frozen VLA Recovery" and method["main_generator_family"] == MAIN_FAMILY,
        "sparse_landmarks_exact": method["main_generator"]["sparse_geometry_landmarks"] == LANDMARKS and method["main_generator"]["dense_action_storage"] is False,
        "object_centric_equation_and_privilege_exact": method["main_generator"]["object_centric_target_equation"] == "T_world_eef_target = T_world_object_current @ T_object_eef_landmark" and method["main_generator"]["object_pose_recomputed_each_environment_step"] is True and method["main_generator"]["privileged_pose_scope"] == "development-only simulator object pose",
        "bounded_connector_and_continuation_exact": method["main_generator"]["connector"]["direct_pose_jump_forbidden"] is True and method["main_generator"]["connector"]["maximum_translation_step_m"] == 0.013227248256911872 and method["main_generator"]["connector"]["maximum_rotation_step_rad"] == 0.0196310496040226 and method["main_generator"]["continuation"]["policy"] == "frozen pi0.5" and method["main_generator"]["continuation"]["maximum_environment_timestep"] == 400,
        "baseline_families_exact": method["baseline_families"] == FAMILIES,
        "event_graph_and_source_timing_removed": method["removed_from_main_method"] == REMOVED and method["main_generator"]["event_factorized_gripper_graph"] is False and method["main_generator"]["source_specific_gripper_timing"] is False,
        "full_graph_read_only_no_new_runs": method["full_graph_policy"] == {"task5_completed_ablation_read_only": True, "new_task_full_graph_runs": 0, "formal_full_graph_reruns": 0},
        "equal_budget_contract_exact": method["equal_budget_contract"]["parents_per_task"] == 4 and method["equal_budget_contract"]["candidates_per_family"] == 8 and method["equal_budget_contract"]["repeats_per_parent_candidate"] == 3 and all(method["equal_budget_contract"][key] is True for key in ("same_parent_snapshot", "same_maximum_intervention_duration", "same_controller_limits", "same_terminal_success_definition", "same_frozen_pi05_continuation")) and method["equal_budget_contract"]["outcome_guided_tuning"] is False,
        "forbidden_counts_zero": set(method["forbidden_counts"].values()) == {0} and method["main_generator"]["automatic_retry"] is False,
        "claim_text_exact": claim["supported_claim_zh"] == CLAIM and CLAIM in markdown,
        "whole_task_and_training_claims_forbidden": "the OC skill independently completes the full task" in claim["explicitly_not_claimed"] and "Critic, Selector, visual student or world model effectiveness" in claim["explicitly_not_claimed"] and claim["critic_or_training_authority"] is False,
        "task5_boundary_metrics_exact": claim["task5_evidence_boundary"] == {
            "status": "TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED",
            "object_centric_stable_rescue_parents": 2,
            "object_centric_stable_successful_pairs": 5,
            "world_frame_stable_rescue_parents": 2,
            "world_frame_stable_successful_pairs": 4,
            "blind_stable_rescue_parents": 1,
            "blind_stable_successful_pairs": 3,
            "hold_stable_rescue_parents": 0,
            "event_factorization_supported": False,
            "oc_world_parent_level_advantage": False,
            "scope": "task5, four frozen failure parents, development-only privileged pose",
        },
        "multitask_claim_hard_gated": "F6-B, F6-C and F6-D" in claim["multitask_claim_gate"] and "unproven" in markdown,
    }
    checks["all_checks_pass"] = all(checks.values())
    result = {
        "schema_version": "c3g_f6_a_independent_validation_v1",
        "status": "F6_A_METHOD_LOCK_PASS" if checks["all_checks_pass"] else "F6_A_METHOD_LOCK_VALIDATION_FAILED",
        "validation_pass": checks["all_checks_pass"],
        "checks": checks,
        "artifact_sha256": {
            "C3G_OCBS_METHOD_LOCK.json": sha256_file(root / "C3G_OCBS_METHOD_LOCK.json"),
            "C3G_OCBS_METHOD_LOCK.md": sha256_file(root / "C3G_OCBS_METHOD_LOCK.md"),
            "C3G_OCBS_CLAIM_BOUNDARY.json": sha256_file(root / "C3G_OCBS_CLAIM_BOUNDARY.json"),
        },
        "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate", "verification_status": "VERIFIED" if checks["all_checks_pass"] else "RED_FLAG"},
    }
    path = root / "F6_A_INDEPENDENT_VALIDATION.json"
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)
    return result


if __name__ == "__main__":
    result = validate(Path(__file__).resolve().parents[1])
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["validation_pass"] else 1)
