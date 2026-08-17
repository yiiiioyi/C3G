import json
from pathlib import Path

import pytest

from c3g.experiments.episode_termination_recovery import (
    ARCHIVE_LABELS,
    TerminationRecoveryError,
    classify_termination_root_cause,
    parse_environment_step_result,
    validate_recovery_config,
    verify_episode_bundle,
)
from c3g.utils.hashing import sha256_file, sha256_json


def _config():
    return json.loads(
        Path("configs/f2_r1_termination_recovery.json").read_text(encoding="utf-8")
    )


def test_recovery_config_freezes_failed_episode_and_scientific_controls():
    config = _config()
    validate_recovery_config(config)
    episode = config["diagnostic_episode"]
    assert episode == {
        "suite": "libero_spatial_swap",
        "suite_index": 0,
        "task_id": 1,
        "episode_index": 0,
        "environment_seed": 20260815,
        "execution_prefix": 10,
        "max_steps": 400,
        "policy_seed": 0,
        "candidate": False,
        "critic": False,
    }
    assert tuple(config["archive_labels"]) == ARCHIVE_LABELS


def test_recovery_config_rejects_threshold_or_episode_drift():
    config = _config()
    config["diagnostic_episode"]["execution_prefix"] = 9
    with pytest.raises(TerminationRecoveryError, match="frozen config mismatch"):
        validate_recovery_config(config)


def test_verify_episode_bundle_checks_file_and_manifest_hashes(tmp_path):
    bundle = tmp_path / "episode"
    bundle.mkdir()
    summary = bundle / "episode_summary.json"
    summary.write_text(
        json.dumps(
            {
                "terminal_success": False,
                "step_count": 400,
                "provider_request_count": 40,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    manifest = {
        "schema_version": "test",
        "suite": "libero_spatial_swap",
        "task_id": 1,
        "episode_index": 0,
        "bundle_complete": True,
        "files_sha256": {"episode_summary.json": sha256_file(summary)},
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    (bundle / "EPISODE_MANIFEST.json").write_text(
        json.dumps(manifest) + "\n", encoding="utf-8"
    )
    row = verify_episode_bundle(bundle)
    assert row["step_count"] == 400
    summary.write_text("{}\n", encoding="utf-8")
    with pytest.raises(TerminationRecoveryError, match="file hash drift"):
        verify_episode_bundle(bundle)


def test_parse_legacy_four_tuple_keeps_done_and_timelimit_separate():
    parsed = parse_environment_step_result(({"obs": 1}, 0.0, True, {}))
    assert parsed["api_arity"] == 4
    assert parsed["returned_done"] is True
    assert parsed["returned_terminated"] is True
    assert parsed["returned_truncated"] is False
    truncated = parse_environment_step_result(
        ({"obs": 1}, 0.0, True, {"TimeLimit.truncated": True})
    )
    assert truncated["returned_done"] is True
    assert truncated["returned_terminated"] is False
    assert truncated["returned_truncated"] is True


def test_parse_gymnasium_five_tuple_preserves_both_flags():
    parsed = parse_environment_step_result(({"obs": 1}, 0.0, True, True, {"x": 1}))
    assert parsed["api_arity"] == 5
    assert parsed["returned_done"] is True
    assert parsed["returned_terminated"] is True
    assert parsed["returned_truncated"] is True
    assert parsed["info"] == {"x": 1}


def test_parse_environment_step_rejects_unknown_arity():
    with pytest.raises(TerminationRecoveryError, match="return arity"):
        parse_environment_step_result(({}, 0.0, False))


def test_root_cause_classifier_requires_complete_time_limit_signature():
    replay = json.loads(
        Path("F2_R1_EXACT_TERMINATION_REPLAY.json").read_text(encoding="utf-8")
    )
    assert classify_termination_root_cause(replay) == "TIME_LIMIT_TERMINATION_NOT_HANDLED"
    replay["task_success_at_termination"] = True
    assert classify_termination_root_cause(replay) == "UNRESOLVED"
