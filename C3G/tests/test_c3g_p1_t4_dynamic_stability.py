import ast
from pathlib import Path

from scripts.run_c3g_p1_t4_dynamic_stability_preflight import (
    pair_is,
    repeat_gate,
    unexpected_collision_pairs,
)


ROOT = Path(__file__).resolve().parents[1]


def pose(x, y, z):
    return {"position_xyz_m": [x, y, z], "quaternion_wxyz": [1, 0, 0, 0]}


def protocol():
    return {
        "execution": {"passive_hold_steps": 2},
        "parent_pass_gates": {
            "maximum_bowl_translation_from_parent_m": 0.005,
            "maximum_bowl_vertical_displacement_from_parent_m": 0.005,
            "maximum_source_support_translation_from_parent_m": 0.003,
            "maximum_goal_support_translation_from_parent_m": 0.003,
        },
    }


def test_support_and_unexpected_collision_classification():
    support = {
        "object_a": "black_bowl",
        "object_b": "ramekin",
        "geom_a": "b",
        "geom_b": "r",
    }
    table = {
        "object_a": "black_bowl",
        "object_b": "other:table_collision",
        "geom_a": "b",
        "geom_b": "t",
    }
    assert pair_is(support, "ramekin", "black_bowl")
    assert unexpected_collision_pairs([support]) == []
    assert unexpected_collision_pairs([table]) == [table]


def test_repeat_gate_fails_closed_on_dynamic_drift():
    parent = {
        "black_bowl": pose(0, 0, 0.1),
        "ramekin": pose(0, 0, 0.08),
        "plate": pose(0.2, 0, 0.02),
    }
    stable = [
        {
            "passive_step": step,
            "poses": parent,
            "bowl_ramekin_support_contact": True,
            "unexpected_collision_pairs": [],
            "terminal": False,
            "task_success": False,
        }
        for step in range(2)
    ]
    assert repeat_gate(
        steps=stable, parent_poses=parent, protocol=protocol(), restore_exact=True
    )["pass"]
    unstable = [dict(row) for row in stable]
    unstable[1] = {
        **unstable[1],
        "poses": {**parent, "black_bowl": pose(0, 0, 0.09)},
        "bowl_ramekin_support_contact": False,
    }
    result = repeat_gate(
        steps=unstable, parent_poses=parent, protocol=protocol(), restore_exact=True
    )
    assert not result["pass"]
    assert result["first_support_loss_step"] == 1


def test_runner_source_has_no_policy_or_candidate_execution_path():
    path = ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py"
    source = path.read_text()
    tree = ast.parse(source)
    imports = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert not any(module and module.startswith("c3g.policy") for module in imports)
    assert "ExternalPolicyServiceClient" not in source
    assert ".infer(" not in source
