import json
from pathlib import Path

from c3g.experiments.f4_a1b_r0_protocol_completion import GAP_FIELDS, action_quanta, contracts


ROOT = Path(__file__).resolve().parents[1]


def test_action_quanta_are_derived_from_controller_contract():
    osc = json.loads(Path("/home/yixiuhong/.conda/envs/pi0lerobot/lib/python3.10/site-packages/robosuite/controllers/config/osc_pose.json").read_text())
    q = action_quanta(osc)
    assert q["translation_m"] == .05
    assert q["rotation_rad"] == .5


def test_all_16_authority_gaps_are_resolved_one_to_one():
    old = json.loads((ROOT / "F4_A1B_PROTOCOL_INCOMPLETE.json").read_text())["incomplete_definitions"]
    c = contracts({"translation_m": .05, "rotation_rad": .5}, old)
    defs = c["resolved_gap_definitions"]
    assert len(defs) == 16
    assert [d["gap_id"] for d in defs] == [f"F4-A1B-GAP-{i:02d}" for i in range(1, 17)]
    assert all(set(d) == set(GAP_FIELDS) for d in defs)
    assert [d["original_missing_definition"] for d in defs] == old


def test_dependency_graph_is_acyclic_and_forbidden_edges_absent():
    old = json.loads((ROOT / "F4_A1B_PROTOCOL_INCOMPLETE.json").read_text())["incomplete_definitions"]
    c = contracts({"translation_m": .05, "rotation_rad": .5}, old)
    dag = c["skill_budget_dependency_graph"]
    order = {n: i for i, n in enumerate(dag["nodes"])}
    assert all(order[a] < order[b] for a, b in dag["edges"])
    assert all(edge not in dag["edges"] for edge in dag["forbidden_edges"])
    assert c["skill_budget_contract"]["connector_steps"] == "max(translation_connector_steps,rotation_connector_steps)"
    assert c["skill_budget_contract"]["skill_safety_margin_actions"] == 20
    assert c["skill_budget_contract"]["pi05_continuation_reserve_actions"] == 100


def test_endpoint_drop_signal_and_workspace_fallback_are_non_circular():
    old = json.loads((ROOT / "F4_A1B_PROTOCOL_INCOMPLETE.json").read_text())["incomplete_definitions"]
    c = contracts({"translation_m": .05, "rotation_rad": .5}, old)
    stable = c["stable_lift_contract"]
    workspace = c["workspace_connector_contract"]
    assert "drop_slip_raw_signals" in stable["endpoint_candidates"]["E_drop_slip"]
    assert "never feeds back" in stable["anti_cycle_rule"]
    assert workspace["authority_audit"]["authoritative_hard_workspace_present"] is False
    assert workspace["fallback_label"] == "DEVELOPMENT_TEACHER_WORKSPACE_ONLY"
    assert workspace["claim_exclusion"] == "NOT A ROBOT_GLOBAL_WORKSPACE CLAIM"


def test_all_core_formulas_are_frozen_exactly():
    old = json.loads((ROOT / "F4_A1B_PROTOCOL_INCOMPLETE.json").read_text())["incomplete_definitions"]
    c = contracts({"translation_m": .05, "rotation_rad": .5}, old)
    stable = c["stable_lift_contract"]
    budget = c["skill_budget_contract"]
    assert stable["minimum_lift_progress_m"] == "min(source_lift_progress_m)-0.05"
    assert stable["handoff_clearance_m"] == "min(source_handoff_clearance_m)-0.05"
    assert budget["translation_connector_steps"] == "ceil(workspace_diagonal/maximum_connector_translation_increment)"
    assert budget["rotation_connector_steps"] == "ceil(pi/maximum_connector_rotation_increment)"
    assert budget["corrective_skill_steps"] == "connector_steps+sum(maximum_per_stage_duration[S1:S5])"
    assert budget["required_remaining_horizon"] == "corrective_skill_steps+20+100"
