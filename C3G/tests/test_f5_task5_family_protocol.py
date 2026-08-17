from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from c3g.experiments.f5_task5_family_protocol import (
    FAMILIES,
    PARENTS,
    coordinate_mapping,
    deterministic_blind_actions,
)
from c3g.utils.hashing import sha256_json


ROOT = Path(__file__).resolve().parents[1]


def test_mapping_covers_all_coordinates_without_outcome_fields() -> None:
    rows = coordinate_mapping(ROOT)
    assert len(rows) == 32
    assert {(row["parent_id"], row["candidate_id"]) for row in rows} == {(p, c) for p in PARENTS for c in range(8)}
    assert all(row["mapping_outcome_fields_read"] == 0 for row in rows)
    assert all(row["mapping_fingerprint"] == sha256_json({key: value for key, value in row.items() if key != "mapping_fingerprint"}) for row in rows)


def test_base_is_common_zero_intervention_coordinate() -> None:
    base = [row for row in coordinate_mapping(ROOT) if row["candidate_id"] == 0]
    assert len(base) == 4
    assert all(row["duration"] == 0 for row in base)
    assert all(row["oc_geometry_only_descriptor"]["base_no_intervention"] for row in base)
    assert all(row["world_frame_descriptor"]["base_no_intervention"] for row in base)
    assert all(row["blind_descriptor"]["base_no_intervention"] for row in base)


def test_blind_actions_are_deterministic_and_magnitude_matched() -> None:
    reference = np.asarray([[0.2, -0.1, 0.05, 0.01, 0.02, -0.03, -1.0], [0.0, 0.3, 0.0, 0.04, 0.0, 0.0, 1.0]])
    seed_a, first = deterministic_blind_actions(1, 2, reference)
    seed_b, second = deterministic_blind_actions(1, 2, reference)
    assert seed_a == seed_b
    np.testing.assert_array_equal(first, second)
    np.testing.assert_allclose(np.linalg.norm(first[:, :3], axis=1), np.linalg.norm(reference[:, :3], axis=1), atol=1e-15)
    np.testing.assert_allclose(np.linalg.norm(first[:, 3:6], axis=1), np.linalg.norm(reference[:, 3:6], axis=1), atol=1e-15)
    np.testing.assert_array_equal(first[:, 6], reference[:, 6])


def test_family_ids_are_frozen() -> None:
    assert FAMILIES == (
        "FULL_GRAPH_K8", "OBJECT_CENTRIC_GEOMETRY_ONLY_K8",
        "WORLD_FRAME_GEOMETRY_ONLY_K8", "MAGNITUDE_MATCHED_BLIND_K8",
        "TIME_MATCHED_HOLD",
    )
