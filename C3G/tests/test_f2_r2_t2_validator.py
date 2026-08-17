from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from scripts.validate_f2_r2_instrumented_base_replay import (
    CANONICAL_ZERO_LENGTH_SNAPSHOT_FIELDS,
    collector_request_schema_evidence,
    inspect_snapshot_npz,
    validate_npz,
)


def test_snapshot_validation_accepts_boolean_and_zero_length_state(tmp_path):
    path = tmp_path / "snapshot.npz"
    np.savez(
        path,
        numeric=np.asarray([1.0, 2.0], dtype=np.float64),
        flag=np.asarray(True, dtype=np.bool_),
        zero_dimension_state=np.empty((0, 3), dtype=np.float64),
    )

    shapes = validate_npz(
        path,
        {"numeric", "flag", "zero_dimension_state"},
        allow_bool=True,
        allow_empty=True,
    )

    assert shapes == {
        "flag": [],
        "numeric": [2],
        "zero_dimension_state": [0, 3],
    }


def test_action_validation_still_rejects_boolean_and_empty_arrays(tmp_path):
    boolean_path = tmp_path / "boolean.npz"
    np.savez(boolean_path, action=np.asarray(True, dtype=np.bool_))
    with pytest.raises(RuntimeError, match="unsupported NPZ dtype"):
        validate_npz(boolean_path, {"action"})

    empty_path = tmp_path / "empty.npz"
    np.savez(empty_path, action=np.empty((0, 7), dtype=np.float64))
    with pytest.raises(RuntimeError, match="empty NPZ array"):
        validate_npz(empty_path, {"action"})


def test_snapshot_validation_rejects_unsupported_or_nonfinite_arrays(tmp_path):
    text_path = tmp_path / "text.npz"
    np.savez(text_path, value=np.asarray(["unsupported"]))
    with pytest.raises(RuntimeError, match="unsupported NPZ dtype"):
        validate_npz(text_path, {"value"}, allow_bool=True, allow_empty=True)

    nonfinite_path = tmp_path / "nonfinite.npz"
    np.savez(nonfinite_path, value=np.asarray([np.nan]))
    with pytest.raises(RuntimeError, match="non-finite NPZ"):
        validate_npz(nonfinite_path, {"value"}, allow_bool=True, allow_empty=True)


def test_all_published_snapshots_have_canonical_203_field_schema():
    root = Path(__file__).resolve().parents[1]
    episode_root = root / (
        "outputs/f2_r2_observability_candidate_truth_v1/"
        "instrumented_base_replay_attempt_2/episodes"
    )
    paths = sorted(episode_root.glob("*/candidate_parent_snapshot.npz"))
    assert len(paths) == 8
    canonical_keys = None
    for path in paths:
        details, keys = inspect_snapshot_npz(path, expected_keys=canonical_keys)
        canonical_keys = keys if canonical_keys is None else canonical_keys
        assert details["field_count"] == 203
        assert details["numeric_field_count"] == 166
        assert details["bool_field_count"] == 37
        assert details["zero_length_fields"] == CANONICAL_ZERO_LENGTH_SNAPSHOT_FIELDS
        assert details["unsupported_dtype_count"] == 0
        assert details["nonfinite_value_count"] == 0
        assert details["canonical_key_set_exact"] is True


def test_recorded_collector_request_and_critic_schemas_exclude_privileged_fields():
    root = Path(__file__).resolve().parents[1]
    report = json.loads(
        (root / "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.json").read_text()
    )
    schema = json.loads((root / "F2_R2_OBSERVABILITY_SCHEMA.json").read_text())
    evidence = collector_request_schema_evidence(
        root=root,
        commit=report["collector_git_commit"],
        schema=schema,
    )
    assert evidence["provider_privileged_overlap"] == []
    assert evidence["critic_privileged_overlap"] == []
