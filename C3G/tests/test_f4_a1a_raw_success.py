import json
from pathlib import Path

import numpy as np

from c3g.experiments.f4_a1a_raw_success import (
    _observation_tree_hash,
    _repeat_comparison,
    _transform,
    _validate_transform,
)


def _tolerances():
    return json.loads(Path("protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json").read_text())["se3_convention"]["validation_tolerances"]


def test_se3_wxyz_identity_and_bowl_eef_direction():
    world_bowl = _transform([1, 0, 0], [1, 0, 0, 0], order="wxyz")
    world_eef = _transform([1, 2, 0], [0, 0, 0, 1], order="xyzw")
    bowl_eef = np.linalg.inv(world_bowl) @ world_eef
    assert np.allclose(bowl_eef[:3, 3], [0, 2, 0])
    assert _validate_transform(bowl_eef, _tolerances())


def test_invalid_se3_is_rejected():
    invalid = np.eye(4)
    invalid[0, 0] = 2
    assert not _validate_transform(invalid, _tolerances())
    invalid = np.eye(4)
    invalid[0, 0] = np.nan
    assert not _validate_transform(invalid, _tolerances())


def test_observation_tree_hash_covers_dtype_shape_and_values():
    base = {"x": np.asarray([1, 2], dtype=np.int32)}
    assert _observation_tree_hash(base) == _observation_tree_hash(dict(base))
    assert _observation_tree_hash(base) != _observation_tree_hash({"x": np.asarray([1, 2], dtype=np.int64)})
    assert _observation_tree_hash(base) != _observation_tree_hash({"x": np.asarray([[1, 2]], dtype=np.int32)})


def test_repeat_comparison_has_no_tolerance_and_includes_lift():
    fields = ["terminal_success"]
    rows = []
    for source in (0, 4):
        for repeat in range(3):
            rows.append({"source_row": source, "repeat_index": repeat,
                         "terminal_success": True,
                         "per_step_raw_lift_evidence_array_hash": "same"})
    result = _repeat_comparison(rows, fields)
    assert result["numeric_tolerance"] is None
    assert result["all_exact"] is True
    rows[-1]["per_step_raw_lift_evidence_array_hash"] = "different"
    assert _repeat_comparison(rows, fields)["all_exact"] is False
