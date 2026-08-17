import json

from c3g.data.rollout_readiness import (
    assess_closed_loop_readiness,
    write_closed_loop_readiness_report,
)


def _summary(valid: int) -> dict:
    return {"status_counts": {"VALID": valid, "QUARANTINED": 0, "INVALID": 0}}


def test_missing_provider_is_short_horizon_only():
    result = assess_closed_loop_readiness(
        cache_summary=_summary(4),
        external_policy_service_available=False,
        arbitrary_branch_continuation_available=False,
    )
    assert result["rollout_mode"] == "short_horizon_only"
    assert result["closed_loop_terminal_status"] == "BLOCKED"
    assert result["short_horizon_factual_status"] == "READY"
    assert result["original_trajectory_cache_used_as_branch_policy"] is False


def test_zero_valid_cache_blocks_short_horizon_and_terminal():
    result = assess_closed_loop_readiness(
        cache_summary=_summary(0),
        external_policy_service_available=True,
        arbitrary_branch_continuation_available=True,
    )
    assert result["rollout_mode"] == "short_horizon_only"
    assert result["short_horizon_factual_status"] == "BLOCKED_NO_VALID_CACHE"
    assert result["terminal_oracle_authorized"] is False


def test_terminal_requires_all_three_conditions():
    result = assess_closed_loop_readiness(
        cache_summary=_summary(8),
        external_policy_service_available=True,
        arbitrary_branch_continuation_available=True,
    )
    assert result["rollout_mode"] == "closed_loop_terminal"
    assert result["terminal_oracle_authorized"] is True


def test_report_records_input_hash_and_writes_both_formats(tmp_path):
    summary_path = tmp_path / "cache_summary.json"
    summary_path.write_text(json.dumps(_summary(0)), encoding="utf-8")
    result = write_closed_loop_readiness_report(
        cache_summary_path=summary_path,
        output_dir=tmp_path / "report",
    )
    assert len(result["cache_summary_sha256"]) == 64
    assert (tmp_path / "report" / "closed_loop_readiness.json").is_file()
    assert (tmp_path / "report" / "CLOSED_LOOP_READINESS.md").is_file()
