from __future__ import annotations

from c3g.experiments.failure_recoverability_audit import diagnose_episode


REQUIRED = [
    "eef_to_black_bowl_distance",
    "gripper_to_bowl_contact",
    "bowl_grasp_state",
]


def summary(*, success: bool = False) -> dict:
    return {
        "suite": "libero_spatial_swap",
        "task_id": 5,
        "episode_index": 1,
        "terminal_success": success,
        "termination_reason": "SUCCESS" if success else "TIME_LIMIT",
        "position_init_state_identity_sha256": "init",
        "initial_state_closure_hash": "initial-state",
        "initial_observation_hash": "initial-observation",
        "final_state_closure_hash": "final-state",
        "final_observation_hash": "final-observation",
        "action_sequence_hash": "actions",
        "failure_signals": {
            "contact_present": True,
            "robot_collision_present": False,
        },
        "step_count": 390,
        "decision_count": 39,
    }


def test_hash_only_failure_is_not_guessed_recoverable():
    stage, failure = diagnose_episode(summary(), [{"observation_hash": "x"}], REQUIRED)
    assert stage["evidence_complete"] is False
    assert stage["maximum_reached_stage"] is None
    assert failure["primary_failure_type"] is None
    assert failure["action_recoverable"] is None
    assert failure["label_status"] == "INSUFFICIENT_EVIDENCE"


def test_coarse_contact_flag_is_not_object_contact_evidence():
    stage, failure = diagnose_episode(summary(), [], REQUIRED)
    availability = stage["required_evidence_availability"]
    assert availability["gripper_to_bowl_contact"]["available"] is False
    assert failure["collision"] is None
    assert failure["first_meaningful_contact_step"] is None


def test_success_predicate_establishes_only_success_stage():
    stage, _ = diagnose_episode(summary(success=True), [], REQUIRED)
    assert stage["maximum_reached_stage"] == "SUCCESS"
    assert stage["maximum_stage_evidence"] == "environment_terminal_success_predicate"
    assert stage["stage_time_steps"]["GRASP_BLACK_BOWL"] is None


def test_complete_required_keys_are_detected_without_classification():
    step = {
        "eef_to_black_bowl_distance": 0.02,
        "gripper_to_bowl_contact": True,
        "bowl_grasp_state": True,
    }
    stage, failure = diagnose_episode(summary(), [step], REQUIRED)
    assert stage["evidence_complete"] is True
    assert failure["primary_failure_type"] is None
    assert failure["action_recoverable"] is None
