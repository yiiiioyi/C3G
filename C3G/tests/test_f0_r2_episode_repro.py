import json
from pathlib import Path

import pytest

from c3g.experiments.f0_r2_episode_repro import (
    EpisodeReproducibilityError,
    compare_repeats,
    validate_config,
)


def _repeat_rows():
    row = {
        "initial_state_hash": "a",
        "initial_observation_hash": "b",
        "terminal_success": True,
        "termination_reason": "terminal_success",
        "step_count": 70,
        "decision_count": 7,
        "action_sequence_hash": "c",
        "final_state_hash": "d",
        "final_observation_hash": "e",
        "failure_signals": {"collision": False},
        "pose_clipped_component_count": 2,
        "gripper_sign_component_count": 350,
    }
    return [dict(row, repeat_index=index) for index in range(3)]


def test_registered_r2_t6_config_is_frozen_v3_only():
    root = Path(__file__).resolve().parents[1]
    config = json.loads(
        (root / "configs/f0_r2_episode_0_v3_reproducibility.json").read_text()
    )
    validate_config(config)
    assert config["candidate_generation"] is False
    assert config["critic"] is False
    assert config["required_policy_protocol_version"] == "c3g_frozen_policy_v3"
    assert config["repeats"] == 3

    changed = dict(config, execution_prefix=20)
    with pytest.raises(EpisodeReproducibilityError, match="frozen config mismatch"):
        validate_config(changed)


def test_r2_t6_repeat_comparison_is_fail_closed():
    rows = _repeat_rows()
    assert compare_repeats(rows)["all_exact"] is True
    rows[2]["action_sequence_hash"] = "different"
    result = compare_repeats(rows)
    assert result["all_exact"] is False
    assert result["exact_fields"]["action_sequence_hash"] is False
    with pytest.raises(EpisodeReproducibilityError, match="exactly three"):
        compare_repeats(rows[:2])
