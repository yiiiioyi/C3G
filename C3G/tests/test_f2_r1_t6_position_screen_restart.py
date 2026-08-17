import json
from pathlib import Path

import pytest

from c3g.experiments.t6_position_screen_restart import (
    F2_T5_AUTHORIZED,
    NOT_RESCUABLE,
    SCREEN_PASS,
    TOO_EASY,
    T6ScreenRestartError,
    decide_route,
    resolve_repository_path,
    validate_t6_config,
)


CONFIG = Path("configs/f2_r1_t6_position_base_screen_restart_v1.json")


def _config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _rows(successes_by_task, *, valid_progress=True):
    rows = []
    for suite_index, suite in enumerate(("libero_spatial_swap", "libero_goal_swap")):
        for task_id in range(6):
            successes = successes_by_task.get((suite, task_id), 6)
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
                        "termination_reason": "SUCCESS" if episode_index < successes else "TIME_LIMIT",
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


def _report(rows, config):
    from c3g.experiments.position_base_screen import summarize_position_tasks

    summaries, selected, status = summarize_position_tasks(rows, config)
    return {"task_summaries": summaries, "selected_primary_task": selected, "status": status}


def test_t6_config_freezes_fresh_72_episode_restart():
    config = _config()
    validate_t6_config(config)
    assert config["total_episodes"] == 72
    assert config["output_dir"].endswith("restart_v1")
    assert config["resume_previous_screen"] is False
    assert config["reuse_partial_episodes"] is False


def test_t6_config_rejects_old_archive_as_output():
    config = _config()
    config["output_dir"] = config["failed_archive_dir"]
    with pytest.raises(T6ScreenRestartError, match="frozen config mismatch"):
        validate_t6_config(config)


def test_t6_path_must_resolve_inside_repository(tmp_path):
    assert resolve_repository_path(tmp_path, "inside") == tmp_path / "inside"
    with pytest.raises(T6ScreenRestartError, match="escapes repository"):
        resolve_repository_path(tmp_path, "../outside")


def test_t6_selected_route_uses_base_only_tie_break():
    config = _config()
    rows = _rows(
        {
            ("libero_spatial_swap", 2): 2,
            ("libero_goal_swap", 1): 2,
        }
    )
    route = decide_route(_report(rows, config), rows, config)
    assert route["status"] == SCREEN_PASS
    assert route["selected_suite"] == "libero_spatial_swap"
    assert route["selected_task"] == 2
    assert route["f2_t5_authorization"] == F2_T5_AUTHORIZED
    assert route["candidate_outcome_used"] is False


def test_t6_too_easy_route_requires_majority_above_seventy():
    config = _config()
    rows = _rows({})
    route = decide_route(_report(rows, config), rows, config)
    assert route["status"] == TOO_EASY
    assert route["f2_t5_authorization"] is None


def test_t6_low_success_route_requires_separate_audit():
    config = _config()
    successes = {
        (suite, task): 0
        for suite in config["suite_order"]
        for task in config["task_ids"]
    }
    rows = _rows(successes, valid_progress=False)
    route = decide_route(_report(rows, config), rows, config)
    assert route["status"] == NOT_RESCUABLE
    assert route["failure_audit_required"] is True
