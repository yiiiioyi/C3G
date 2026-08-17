import copy
import json
from pathlib import Path

import numpy as np

from c3g.experiments.f4_task5_generator import (
    BLOCKED,
    PASS,
    STOP,
    _controller_action,
    aggregate,
    candidate_descriptors,
)


ROOT = Path(__file__).resolve().parents[1]


def protocol():
    return json.loads((ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json").read_text())


def branch(parent, candidate, repeat, *, success=False):
    descriptor = candidate_descriptors(protocol())[candidate]
    stable_token = f"{parent}-{candidate}"
    return {
        "parent_row": parent,
        "candidate_index": candidate,
        "repeat_index": repeat,
        "candidate_family": descriptor["family"],
        "candidate_descriptor_fingerprint": descriptor["fingerprint"],
        "candidate_effective": True,
        "initial_closure_hash": f"closure-{parent}",
        "initial_observation_tree_hash": f"tree-{parent}",
        "initial_observation_bytes_hash": f"bytes-{parent}",
        "terminal_success": success,
        "termination_reason": "SUCCESS" if success else "TIME_LIMIT",
        "environment_step_count": 10,
        "provider_request_count": 1,
        "action_sequence_hash": f"action-{stable_token}",
        "final_closure_hash": f"final-{stable_token}",
        "final_observation_hash": f"obs-{stable_token}",
        "maximum_reached_stage": "PLACE" if success else "APPROACH",
        "failure_type": None if success else "NO_CONTACT",
        "skill_completed": candidate != 0,
        "skill_abort_reason": None,
        "infrastructure_failure": False,
        "post_terminal_env_step_count": 0,
        "post_terminal_provider_request_count": 0,
        "service_identity_drift": False,
        "wall_time_seconds": 1.0,
    }


def workload(success_pairs=()):
    return [
        branch(parent, candidate, repeat, success=(parent, candidate) in success_pairs)
        for parent in (1, 2, 3, 5)
        for candidate in range(8)
        for repeat in range(3)
    ]


def test_candidate_matrix_is_frozen_base_first_unique_k8():
    descriptors = candidate_descriptors(protocol())
    assert len(descriptors) == 8
    assert descriptors[0]["family"] == "base"
    assert len({row["fingerprint"] for row in descriptors}) == 8
    assert {row["source_template"] for row in descriptors[1:]} == {
        "source_template_row0", "source_template_row4"
    }


def test_controller_respects_registered_translation_and_rotation_bounds():
    controller = protocol()["closed_loop_controller"]
    current = np.eye(4)
    target = np.eye(4)
    target[:3, 3] = [1.0, -1.0, 1.0]
    target[:3, :3] = np.asarray([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    action, telemetry = _controller_action(current, target, gripper=1.0, controller=controller)
    assert np.linalg.norm(action[:3] * controller["translation_environment_scale_m"]) <= controller["maximum_translation_step_m"] + 1e-12
    assert np.linalg.norm(action[3:6] * controller["rotation_environment_scale_rad"]) <= controller["maximum_rotation_step_rad"] + 1e-12
    assert action[6] == 1.0 and telemetry["translation_error_m"] > 1.0


def test_aggregate_pass_and_zero_rescue_stop_routes():
    passed = aggregate(workload({(1, 1)}))
    assert passed["route"] == PASS
    assert passed["metrics"]["stable_rescue_parent_count"] == 1
    assert passed["metrics"]["opportunity_at_8"] == 0.25
    assert passed["metrics"]["mean_effective_k"] == 8.0
    stopped = aggregate(workload())
    assert stopped["route"] == STOP
    assert stopped["metrics"]["stable_rescue_parent_count"] == 0
    assert stopped["metrics"]["opportunity_at_8"] == 0.0
    assert stopped["metrics"]["critic_trained"] is False


def test_nondeterministic_repeat_blocks_instead_of_scientific_stop():
    rows = workload()
    rows[0] = copy.deepcopy(rows[0])
    rows[0]["final_closure_hash"] = "drift"
    result = aggregate(rows)
    assert result["route"] == BLOCKED
    assert result["metrics"]["nondeterministic_candidate_pair_count"] == 1
