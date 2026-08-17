import json
from pathlib import Path

from c3g.experiments.f4_task5_mechanism_m0 import MISSING, parent_state


ROOT = Path(__file__).resolve().parents[1]


def test_frozen_task5_success_inventory_is_15_branches_5_pairs():
    rows = [json.loads(line) for line in (ROOT / "outputs/f4_task5_generator_go_no_go/F4_TASK5_BRANCH_ROWS.jsonl").read_text().splitlines()]
    success = [row for row in rows if row["terminal_success"]]
    assert len(success) == 15
    assert len({(row["parent_row"], row["candidate_index"]) for row in success}) == 5


def test_all_successes_timeout_at_pregrasp_without_handoff_evidence():
    out = ROOT / "outputs/f4_task5_generator_go_no_go"
    for summary in [json.loads(x) for x in (out / "F4_TASK5_BRANCH_ROWS.jsonl").read_text().splitlines() if json.loads(x)["terminal_success"]]:
        branch = out / "branches" / f"row-{summary['parent_row']:02d}" / f"candidate-{summary['candidate_index']:02d}" / f"repeat-{summary['repeat_index']}"
        stages = json.loads((branch / "stage_rows.json").read_text())
        steps = [json.loads(x) for x in (branch / "step_rows.jsonl").read_text().splitlines()]
        boundary = steps[stages[0]["end_branch_step"] - 1]
        evidence = boundary["evidence"]
        assert stages == [{**stages[0], "stage": "pregrasp", "success": False, "termination": "TIMEOUT"}]
        assert not evidence["gripper_to_bowl_contact"]
        assert not evidence["bowl_grasp_state"]
        assert evidence["bowl_vertical_displacement_from_initial"] < 1e-8
        assert boundary["controller_telemetry"]["translation_error_m"] < steps[0]["controller_telemetry"]["translation_error_m"]
        assert boundary["controller_telemetry"]["rotation_error_rad"] < steps[0]["controller_telemetry"]["rotation_error_rad"]


def test_parent_observation_is_decoded_without_simulator():
    state = parent_state(ROOT, 1, 2)
    assert len(state["eef_pose"]) == len(state["bowl_pose"]) == len(state["T_bowl_eef"]) == 4
    assert state["eef_to_bowl_distance_m"] > 0
    assert len(state["gripper_qpos"]) == 2
    assert MISSING == "NOT_RECORDED_IN_FROZEN_TASK5_ARTIFACT"
