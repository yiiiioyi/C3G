import json
from pathlib import Path

from c3g.experiments.f4_a1b_attempt_2 import primitive_landmarks, resolve_pregrasp


ROOT = Path(__file__).resolve().parents[1]


def canonical_rows(source: int):
    path = ROOT / f"outputs/f4_a1a_raw_success_collection/rollouts/row-{source:02d}/repeat-0/step_object_rows.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_frozen_pregrasp_resolves_row0_at_timestep_36():
    result = resolve_pregrasp(0, canonical_rows(0), "fixture")
    assert result["candidate_count"] == 10
    assert result["lookback_timestep_interval_closed"] == [27, 36]
    assert result["selected_anchor"]["environment_timestep"] == 36
    assert result["selected_anchor"]["round_trip_reconstruction_max_abs_error"] <= 1e-10


def test_frozen_pregrasp_blocks_row4_without_expanding_window():
    result = resolve_pregrasp(4, canonical_rows(4), "fixture")
    assert result["candidate_count"] == 0
    assert result["lookback_timestep_interval_closed"] == [36, 45]
    assert result["nearest_excluded_open_no_contact_timestep"] == 35
    assert result["nearest_excluded_index_distance_to_contact"] == 11
    assert result["selected_anchor"] is None


def test_primitive_raw_landmarks_do_not_consume_unexecuted_chunk_tail():
    row0 = primitive_landmarks(0, canonical_rows(0))
    row4 = primitive_landmarks(4, canonical_rows(4))
    by0 = {x["landmark"]: x for x in row0}
    by4 = {x["landmark"]: x for x in row4}
    assert by0["first_executed_close_onset"]["environment_timestep"] == 38
    assert by4["first_executed_close_onset"]["environment_timestep"] == 36
    assert by0["first_eef_bowl_contact"]["environment_timestep"] == 37
    assert by4["first_eef_bowl_contact"]["environment_timestep"] == 46
    assert by0["release_onset"]["environment_timestep"] == 135
    assert by4["release_onset"]["environment_timestep"] == 115


def test_only_two_canonical_numeric_paths_are_named_by_builder():
    source = (ROOT / "c3g/experiments/f4_a1b_attempt_2.py").read_text()
    assert "repeat-1/step_object_rows" not in source
    assert "repeat-2/step_object_rows" not in source
    assert "F4_A1A_STEP_OBJECT_ROWS.jsonl" not in source
    assert "failure_parent" not in source.lower() or "failure_parent_numerical_rows_read" in source
