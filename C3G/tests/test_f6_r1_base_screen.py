from c3g.experiments.f6_r1_base_screen import candidate_parent_window, classify_failure, summarize_states


def _raw(**values):
    result = {
        "terminal_success": False,
        "termination_reason": "TIME_LIMIT",
        "had_contact": False,
        "had_stable_grasp": False,
        "stable_grasp_lost_after_acquisition": False,
        "had_lift": False,
    }
    result.update(values)
    return result


def test_five_way_failure_taxonomy():
    assert classify_failure(_raw()) == "NO_CONTACT"
    assert classify_failure(_raw(had_contact=True)) == "FAILED_GRASP"
    assert classify_failure(_raw(had_contact=True, had_stable_grasp=True, stable_grasp_lost_after_acquisition=True)) == "POLICY_REVERSION"
    assert classify_failure(_raw(had_contact=True, had_stable_grasp=True)) == "TIME_LIMIT_AFTER_PARTIAL_PROGRESS"
    assert classify_failure(_raw(had_contact=True, had_stable_grasp=True, termination_reason="OTHER")) == "OTHER"


def test_candidate_window_never_selects_parent():
    boundaries = [
        {"decision_index": 0, "environment_timestep": 10, "remaining_horizon": 390, "eef_to_bowl_distance_m": 0.3},
        {"decision_index": 1, "environment_timestep": 20, "remaining_horizon": 380, "eef_to_bowl_distance_m": 0.2},
    ]
    result = candidate_parent_window(mechanism="NO_CONTACT", decision_boundaries=boundaries, first_close=None, first_contact=None, stable_grasp=None, had_lift=False)
    assert result["recoverable_approach_contact_grasp_failure"]
    assert result["candidate_parent_selection_performed"] is False
    assert result["window"]["end_decision_index"] == 1


def test_state_summary_enforces_two_plus_confirmation():
    branches = []
    for repeat in range(3):
        branches.append({
            "canonical_row": 6, "repeat_index": repeat, "terminal_success": False,
            "failure_mechanism": "NO_CONTACT", "geometry_fingerprint": "a", "geometry_bin": "NEAR_GEOMETRY",
            "split": "discovery", "recoverable_failure_readiness": {"recoverable_approach_contact_grasp_failure": True},
        })
    summary = summarize_states(branches, [6])
    assert summary["states"][0]["status"] == "STABLE_FAILURE_3_OF_3"
    assert summary["counts"]["stable_recoverable_failure"] == 1
