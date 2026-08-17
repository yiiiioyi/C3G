from pathlib import Path

import pytest

from c3g.experiments.f4_a1b_r1_protocol import acyclic, classify_mode, contracts, pregrasp_search_end


ROOT = Path(__file__).resolve().parents[1]


def test_three_skill_modes_are_mutually_exclusive():
    assert classify_mode(20, 10) == "OPEN_CONTACT_THEN_CLOSE"
    assert classify_mode(10, 20) == "PRECLOSE_THEN_CONTACT"
    assert classify_mode(10, 10) == "SIMULTANEOUS_CLOSE_CONTACT"


def test_event_driven_search_end_and_preclosed_edge():
    assert pregrasp_search_end(36, 46) == 35
    assert pregrasp_search_end(46, 46) == 45
    assert pregrasp_search_end(None, 46, preclosed_at_start=True) == 45
    with pytest.raises(ValueError, match="UNREGISTERED_SKILL_MODE"):
        pregrasp_search_end(None, 46)


def test_pregrasp_drops_open_and_fixed_lookback_requirements():
    c = contracts()["event_driven_pregrasp_contract"]
    assert c["fixed_N_step_lookback_authoritative"] is False
    assert c["removed_required_conditions"] == ["gripper command = open"]
    assert c["gripper_state_role"] == "LABEL_ONLY_NOT_ELIGIBILITY"
    assert "must never relocate" in c["workspace_rule"]["non_feedback"]


def test_channels_modes_mapping_and_shared_fields_are_complete():
    c = contracts()
    assert [x["stage"].split("_", 1)[0] for x in c["geometry_stage_contract"]["stages"]] == [f"G{i}" for i in range(6)]
    assert [x["phase"].split("_", 1)[0] for x in c["gripper_phase_contract"]["phases"]] == [f"H{i}" for i in range(5)]
    assert len(c["skill_mode_registry"]["modes"]) == 3
    assert len(c["old_to_new_stage_mapping"]["mapping"]) == 7
    assert len(c["shared_vs_mode_specific_contract"]["shared_exact"]) == 9


def test_dependency_graph_is_acyclic_and_has_no_feedback_edges():
    dag = contracts()["dependency_graph"]
    assert dag["acyclic"] and acyclic(dag["nodes"], dag["edges"])
    assert all(edge not in dag["edges"] for edge in dag["forbidden_edges"])
    assert ["geometric_stage_boundaries", "gripper_phase_boundaries"] in dag["edges"]
    assert dag["skill_budget_contract"]["source_event_factorized_duration"] == "handoff_boundary-pregrasp_anchor"
    assert dag["skill_budget_contract"]["required_remaining_horizon"] == "corrective_skill_steps+20+100"


def test_builder_has_no_trajectory_numerical_reader():
    source = (ROOT / "c3g/experiments/f4_a1b_r1_protocol.py").read_text()
    assert ".jsonl" not in source
    assert "step_object" not in source
    assert "numpy" not in source
