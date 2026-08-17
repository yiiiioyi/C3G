import json
from pathlib import Path

import pytest

from c3g.experiments.position_base_screen import (
    NOT_RESCUABLE,
    SCHEMA,
    SELECTED,
    TOO_EASY,
    PositionBaseScreenError,
    environment_seed,
    summarize_position_tasks,
    validate_config,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs/f2_t4_position_base_screen.json"


def _config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _rows(successes_by_task=None, *, valid_progress=True):
    successes_by_task = successes_by_task or {}
    rows = []
    for suite_index, suite in enumerate(
        ["libero_spatial_swap", "libero_goal_swap"]
    ):
        for task_id in range(6):
            successes = int(successes_by_task.get((suite, task_id), 6))
            for episode_index in range(6):
                rows.append(
                    {
                        "suite": suite,
                        "suite_index": suite_index,
                        "task_id": task_id,
                        "episode_index": episode_index,
                        "task_instruction": f"instruction-{suite}-{task_id}",
                        "task_definition_identity_sha256": f"identity-{suite}-{task_id}",
                        "terminal_success": episode_index < successes,
                        "infrastructure_failure_count": 0,
                        "policy_action_rejection_count": 0,
                        "provider_request_count": 1,
                        "pose_clipped_component_count": 0,
                        "step_count": 10,
                        "decision_count": 1,
                        "valid_progress_proxy": valid_progress,
                    }
                )
    return rows


def test_f2_t4_config_is_exactly_72_base_only_episodes():
    config = _config()
    validate_config(config)
    assert config["schema_version"] == SCHEMA
    assert len(config["suite_order"]) * len(config["task_ids"]) * len(
        config["episode_indices"]
    ) == 72
    assert environment_seed(config, 0, 0, 0) == 20260715
    assert environment_seed(config, 1, 5, 5) == 20271220
    changed = dict(config, episode_indices=list(range(5)))
    with pytest.raises(PositionBaseScreenError, match="config mismatch"):
        validate_config(changed)


def test_base_only_selection_uses_distance_suite_order_then_task_id():
    config = _config()
    rows = _rows(
        {
            ("libero_spatial_swap", 1): 2,
            ("libero_goal_swap", 0): 2,
        }
    )
    summaries, selected, status = summarize_position_tasks(rows, config)
    assert len(summaries) == 12
    assert status == SELECTED
    assert selected["suite"] == "libero_spatial_swap"
    assert selected["task_id"] == 1
    assert selected["success_rate"] == 2 / 6
    assert selected["failure_count"] == 4
    assert selected["preferred_range"] is True


def test_no_eligible_route_is_registered_from_base_only_evidence():
    config = _config()
    summaries, selected, status = summarize_position_tasks(_rows(), config)
    assert selected is None and status == TOO_EASY
    assert all(row["success_rate"] == 1.0 for row in summaries)

    all_zero = {
        (suite, task): 0
        for suite in ("libero_spatial_swap", "libero_goal_swap")
        for task in range(6)
    }
    _, selected, status = summarize_position_tasks(
        _rows(all_zero, valid_progress=False), config
    )
    assert selected is None and status == NOT_RESCUABLE


def test_registered_f2_t4_statuses_are_exact():
    from scripts.run_f2_t4_position_base_screen import BLOCKED

    assert SELECTED == "POSITION_BASE_TASK_SELECTED"
    assert TOO_EASY == "DATASET_TOO_EASY"
    assert NOT_RESCUABLE == "DATASET_NOT_ACTION_RESCUABLE"
    assert BLOCKED == "PIPELINE_BLOCKED"
