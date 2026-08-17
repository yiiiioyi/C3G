import ast
from pathlib import Path

from scripts.run_c3g_p1_t4_dynamic_stability_preflight import repeat_gate
from scripts.run_c3g_p1_t4_dynamic_stability_preflight_attempt2 import (
    new_contact_pairs,
    semantic_contact_class,
    semantic_contact_classes,
)


ROOT = Path(__file__).resolve().parents[1]


def pair(first, second):
    return {
        "object_a": first,
        "object_b": second,
        "geom_a": f"{first}_geom",
        "geom_b": f"{second}_geom",
    }


def pose(x, y, z):
    return {"position_xyz_m": [x, y, z], "quaternion_wxyz": [1, 0, 0, 0]}


def gate_protocol():
    return {
        "execution": {"passive_hold_steps": 1},
        "parent_pass_gates": {
            "maximum_bowl_translation_from_parent_m": 0.005,
            "maximum_bowl_vertical_displacement_from_parent_m": 0.005,
            "maximum_source_support_translation_from_parent_m": 0.003,
            "maximum_goal_support_translation_from_parent_m": 0.003,
        },
    }


def test_baseline_support_allowed_and_new_bowl_table_rejected():
    bowl_support = pair("black_bowl", "ramekin")
    cookies_support = pair("other:cookies_1_g1", "plate")
    baseline = {
        semantic_contact_class(bowl_support),
        semantic_contact_class(cookies_support),
    }
    assert new_contact_pairs([bowl_support, cookies_support], baseline) == []
    bowl_table = pair("black_bowl", "other:table_collision")
    assert new_contact_pairs([bowl_support, cookies_support, bowl_table], baseline) == [
        bowl_table
    ]


def test_disappearing_baseline_contact_is_not_a_new_collision():
    bowl_support = pair("black_bowl", "ramekin")
    cookies_support = pair("other:cookies_1_g1", "plate")
    baseline = {
        semantic_contact_class(bowl_support),
        semantic_contact_class(cookies_support),
    }
    assert new_contact_pairs([bowl_support], baseline) == []
    assert semantic_contact_classes([cookies_support, bowl_support, bowl_support]) == [
        ["black_bowl", "ramekin"],
        ["other:cookies_1_g1", "plate"],
    ]


def test_bowl_support_loss_still_fails_repeat_gate():
    parent = {
        "black_bowl": pose(0, 0, 0.1),
        "ramekin": pose(0, 0, 0.08),
        "plate": pose(0.2, 0, 0.02),
    }
    step = {
        "passive_step": 0,
        "poses": parent,
        "bowl_ramekin_support_contact": False,
        "unexpected_collision_pairs": [],
        "terminal": False,
        "task_success": False,
    }
    result = repeat_gate(
        steps=[step],
        parent_poses=parent,
        protocol=gate_protocol(),
        restore_exact=True,
    )
    assert not result["pass"]
    assert result["first_support_loss_step"] == 0


def test_attempt2_runner_has_no_policy_inference_path():
    path = ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight_attempt2.py"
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
