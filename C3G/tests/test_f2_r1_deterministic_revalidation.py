import json
from pathlib import Path

import pytest

from c3g.experiments.termination_revalidation import (
    BLOCKED,
    PASS,
    TerminationRevalidationError,
    compare_repeats,
    validate_config,
)


def _config():
    return json.loads(
        Path("configs/f2_r1_deterministic_revalidation.json").read_text()
    )


def _row(**changes):
    row = {
        "terminal_success": False,
        "termination_reason": "TIME_LIMIT",
        "step_count": 390,
        "decision_count": 39,
        "provider_request_count": 39,
        "action_sequence_hash": "action",
        "final_state_closure_hash": "closure",
        "final_observation_hash": "observation",
        "post_terminal_step_attempts": 0,
        "provider_calls_after_terminal": 0,
    }
    row.update(changes)
    return row


def test_revalidation_config_freezes_two_cases_and_three_repeats():
    config = _config()
    validate_config(config)
    assert len(config["cases"]) == 2
    assert config["repeats"] == 3
    assert config["cases"][1]["expected_terminal_reason"] == "TIME_LIMIT"


def test_revalidation_config_rejects_scientific_drift():
    config = _config()
    config["execution_prefix"] = 9
    with pytest.raises(TerminationRevalidationError, match="config mismatch"):
        validate_config(config)


def test_repeat_comparison_requires_all_exact_fields_and_zero_post_terminal():
    assert compare_repeats([_row(), _row(), _row()])["all_exact"] is True
    changed = [_row(), _row(), _row(action_sequence_hash="different")]
    result = compare_repeats(changed)
    assert result["all_exact"] is False
    assert result["field_exact"]["action_sequence_hash"] is False


def test_repeat_comparison_rejects_wrong_repeat_count():
    with pytest.raises(TerminationRevalidationError, match="three repeats"):
        compare_repeats([_row(), _row()])


def test_revalidation_statuses_are_exact():
    assert PASS == "F2_R1_DETERMINISTIC_EPISODE_REVALIDATION_PASS"
    assert BLOCKED == "PIPELINE_BLOCKED_TERMINATION_NONDETERMINISM"
