import json
from pathlib import Path

import pytest

from c3g.experiments.r5_locked_input_recovery import (
    ARCHIVE_LABELS,
    R5LockedInputError,
    resolve_repository_path,
    tree_sha256,
    validate_authority_file,
    validate_evidence_config,
    validate_fresh_output,
    validate_recovery_config,
)
from c3g.utils.hashing import sha256_file


def _config():
    return json.loads(
        Path("configs/f2_r1_r5_failure_evidence_lock.json").read_text()
    )


def test_r5_evidence_config_freezes_failure_commits_and_labels():
    config = _config()
    validate_evidence_config(config)
    assert tuple(config["archive_labels"]) == ARCHIVE_LABELS
    assert config["failure_commit"].startswith("790426b")
    assert config["termination_patch_commit"].startswith("d5778ba")
    assert config["required_initial_head"].startswith("790426b")


def test_r5_evidence_config_rejects_commit_drift():
    config = _config()
    config["failure_commit"] = "0" * 40
    with pytest.raises(R5LockedInputError, match="frozen config mismatch"):
        validate_evidence_config(config)


def test_tree_hash_is_path_and_content_sensitive(tmp_path):
    (tmp_path / "a").write_text("one")
    first, rows = tree_sha256(tmp_path)
    assert len(rows) == 1
    (tmp_path / "a").write_text("two")
    second, _ = tree_sha256(tmp_path)
    assert first != second


def _recovery_config():
    return json.loads(
        Path("configs/f2_r1_t5_deterministic_revalidation_recovery_v1.json").read_text()
    )


def _audit(path: Path, *, status="POSITION_TASK_TRANSPLANT_COMPATIBLE"):
    path.write_text(
        json.dumps(
            {"status": status, "audited_task_count": 20, "task_rows": [{}] * 20}
        )
        + "\n"
    )


def test_authoritative_transplant_audit_exists_and_is_exact():
    config = _recovery_config()
    validate_recovery_config(config)
    value = validate_authority_file(
        Path.cwd(),
        relative=config["task_transplant_report"],
        expected_sha256=config["task_transplant_report_sha256"],
    )
    assert value["status"] == "POSITION_TASK_TRANSPLANT_COMPATIBLE"
    assert value["audited_task_count"] == 20


def test_nonexistent_authority_rejected_before_episode(tmp_path):
    with pytest.raises(R5LockedInputError, match="does not exist"):
        validate_authority_file(
            tmp_path,
            relative="POSITION_TASK_TRANSPLANT_AUDIT.json",
            expected_sha256="0" * 64,
        )


def test_authority_sha_mismatch_rejected(tmp_path):
    path = tmp_path / "POSITION_TASK_TRANSPLANT_AUDIT.json"
    _audit(path)
    with pytest.raises(R5LockedInputError, match="SHA256 drift"):
        validate_authority_file(
            tmp_path, relative=path.name, expected_sha256="0" * 64
        )


def test_authority_nonpass_status_rejected(tmp_path):
    path = tmp_path / "POSITION_TASK_TRANSPLANT_AUDIT.json"
    _audit(path, status="BLOCKED")
    with pytest.raises(R5LockedInputError, match="status drift"):
        validate_authority_file(
            tmp_path, relative=path.name, expected_sha256=sha256_file(path)
        )


def test_recovery_config_forbids_old_wrong_filename():
    config = _recovery_config()
    config["task_transplant_report"] = "POSITION_TASK_TRANSPLANT_REPORT.json"
    with pytest.raises(R5LockedInputError, match="recovery config mismatch"):
        validate_recovery_config(config)


def test_failed_archive_cannot_be_selected_as_new_output(tmp_path):
    config = _recovery_config()
    config["output_dir"] = config["failed_archive_dir"]
    with pytest.raises(R5LockedInputError, match="archive cannot be selected"):
        validate_fresh_output(tmp_path, config)


def test_new_recovery_output_must_not_exist(tmp_path):
    config = _recovery_config()
    output = tmp_path / config["output_dir"]
    output.mkdir(parents=True)
    with pytest.raises(R5LockedInputError, match="fresh directory"):
        validate_fresh_output(tmp_path, config)


def test_resolved_path_must_remain_inside_repository(tmp_path):
    assert resolve_repository_path(tmp_path, "inside.json") == tmp_path / "inside.json"
    with pytest.raises(R5LockedInputError, match="escapes repository"):
        resolve_repository_path(tmp_path, "../outside.json")
