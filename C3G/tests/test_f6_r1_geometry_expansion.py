import copy

import numpy as np

from c3g.experiments.f6_r1_geometry_expansion import (
    _split_groups,
    geometry_close,
    group_geometry,
)


def _row(index: int, shift: float = 0.0):
    pose = np.eye(4)
    pose[0, 3] = shift
    result = {
        "canonical_row": index,
        "state_geometry_fingerprint": f"{index:064x}",
    }
    for key in ("T_world_bowl", "T_world_ramekin", "T_world_plate", "T_world_eef"):
        result[key] = pose.tolist()
    return result


def test_frozen_geometry_tolerance_and_grouping():
    first = _row(6)
    near = _row(7, 0.00005)
    far = _row(8, 0.0002)
    assert geometry_close(first, near)
    assert not geometry_close(first, far)
    rows, groups = group_geometry([copy.deepcopy(first), copy.deepcopy(near), copy.deepcopy(far)])
    assert [group["member_rows"] for group in groups] == [[6, 7], [8]]
    assert rows[0]["geometry_fingerprint"] == rows[1]["geometry_fingerprint"]


def test_split_is_hash_sorted_and_26_9_9_for_authoritative_population():
    values = [f"{index:064x}" for index in reversed(range(44))]
    split = _split_groups(values)
    assert {key: len(value) for key, value in split.items()} == {
        "discovery": 26,
        "calibration": 9,
        "locked_geometry_test": 9,
    }
    flattened = split["discovery"] + split["calibration"] + split["locked_geometry_test"]
    assert flattened == sorted(values)
    assert len(flattened) == len(set(flattened))
