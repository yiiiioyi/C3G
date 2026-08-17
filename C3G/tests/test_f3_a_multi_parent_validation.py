import ast
from pathlib import Path

import numpy as np

from c3g.experiments.f3_a_multi_parent_validation import (
    _compare_action_archives,
    _normalized_repeat_value,
)


def test_repeat_normalization_removes_only_repeat_identity_fields() -> None:
    first = {
        "parent_id": "repeat-0",
        "bundle_id": "bundle-0",
        "repeat_index": 0,
        "evidence": {"repeat_index": 0, "stage": "S1", "distance": 0.25},
    }
    second = {
        "parent_id": "repeat-1",
        "bundle_id": "bundle-1",
        "repeat_index": 1,
        "evidence": {"repeat_index": 1, "stage": "S1", "distance": 0.25},
    }
    assert _normalized_repeat_value(first) == _normalized_repeat_value(second)
    second["evidence"]["distance"] = 0.5
    assert _normalized_repeat_value(first) != _normalized_repeat_value(second)


def test_action_archive_comparison_is_content_exact(tmp_path: Path) -> None:
    first = tmp_path / "first.npz"
    second = tmp_path / "second.npz"
    values = {
        "raw": np.arange(14, dtype=np.float32).reshape(2, 7),
        "postprocessed": np.ones((2, 7), dtype=np.float32),
        "environment": np.zeros((2, 7), dtype=np.float32),
    }
    np.savez_compressed(first, **values)
    np.savez_compressed(second, **values)
    assert _compare_action_archives(first, second)
    values["environment"][0, 0] = 1.0
    np.savez_compressed(second, **values)
    assert not _compare_action_archives(first, second)


def test_attempt_2_validator_does_not_import_f3_collector() -> None:
    root = Path(__file__).resolve().parents[1]
    source = root / "c3g/experiments/f3_a_multi_parent_validation.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    imported = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert "c3g.experiments.f3_a_multi_parent_replay" not in imported
