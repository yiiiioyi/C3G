from copy import deepcopy

from c3g.experiments.f3_d_candidate_truth import LOW, PASS, REVISION, aggregate_metrics
from c3g.experiments.f3_d_validation import _independent_aggregate


def _branches(successes: set[tuple[int, int]]) -> list[dict]:
    rows = []
    for parent in (1, 2, 3, 5):
        for candidate in range(8):
            for repeat in range(3):
                success = (parent, candidate) in successes
                family = "base" if candidate == 0 else ("blind_temporal_low" if candidate < 3 else "approach_lateral_positive")
                group = "Base" if candidate == 0 else ("Blind temporal candidates" if candidate < 3 else "Structured approach candidates")
                rows.append({
                    "parent_row": parent,
                    "candidate_index": candidate,
                    "repeat_index": repeat,
                    "candidate_id": f"p{parent}-c{candidate}",
                    "candidate_family": family,
                    "candidate_family_group": group,
                    "initial_closure_hash": f"i-{parent}",
                    "initial_observation_tree_hash": f"ot-{parent}",
                    "initial_observation_bytes_hash": f"ob-{parent}",
                    "candidate_prefix_hash": f"p-{parent}-{candidate}",
                    "terminal_success": success,
                    "termination_reason": "SUCCESS" if success else "TIME_LIMIT",
                    "environment_step_count": 20 if success else 100,
                    "decision_count": 2 if success else 10,
                    "provider_request_count": 1 if success else 9,
                    "action_sequence_hash": f"a-{parent}-{candidate}",
                    "final_closure_hash": f"f-{parent}-{candidate}",
                    "final_observation_hash": f"o-{parent}-{candidate}",
                    "maximum_reached_stage": "S7_SUCCESS" if success else "S0_APPROACH_BLACK_BOWL",
                    "failure_type": None if success else "NO_CONTACT",
                    "infrastructure_failure": False,
                    "post_terminal_env_step_count": 0,
                    "post_terminal_provider_request_count": 0,
                    "service_identity_drift": False,
                })
    return rows


def test_collector_and_independent_aggregation_match() -> None:
    branches = _branches({(1, 3)})
    collected = aggregate_metrics(deepcopy(branches))
    independent = _independent_aggregate(deepcopy(branches))
    assert collected == independent
    assert collected["route"] == PASS
    assert collected["metrics"]["conditional_opportunity_at_8"] == 0.25


def test_blind_only_routes_to_revision_and_no_rescue_stops() -> None:
    assert aggregate_metrics(_branches({(1, 1)}))["route"] == REVISION
    assert aggregate_metrics(_branches(set()))["route"] == LOW

