from __future__ import annotations

from c3g.experiments.f2_r2_recoverability import (
    GATE_PASS,
    INSUFFICIENT_EVIDENCE,
    LOW_RECOVERABILITY,
    classify_parent_window,
    compute_gate,
    first_persistent_distance_increase,
)


def _decision_rows(distances):
    return [
        {"decision_index": index, "eef_to_black_bowl_distance": distance}
        for index, distance in enumerate(distances)
    ]


def _gate_row(*, complete=True, assessed=True, recoverable=False):
    return {
        "evidence_complete": complete,
        "recoverability_assessed": assessed,
        "action_recoverable": recoverable,
    }


def test_persistent_distance_increase_starts_after_minimum():
    rows = _decision_rows([0.30, 0.20, 0.15, 0.16, 0.18, 0.22, 0.21])
    assert first_persistent_distance_increase(rows) == 3


def test_no_contact_parent_must_not_be_after_minimum_distance():
    accepted, reason = classify_parent_window(
        primary_failure_type="NO_CONTACT",
        parent_decision=4,
        minimum_distance_decision=6,
        first_close_decision=1,
        first_contact_step=None,
        parent_step=50,
    )
    assert accepted is True
    assert reason == "PARENT_AT_OR_BEFORE_MINIMUM_DISTANCE"

    rejected, reason = classify_parent_window(
        primary_failure_type="NO_CONTACT",
        parent_decision=7,
        minimum_distance_decision=6,
        first_close_decision=1,
        first_contact_step=None,
        parent_step=80,
    )
    assert rejected is False
    assert reason == "SAVED_PARENT_AFTER_MINIMUM_DISTANCE_AND_APPROACH_DIVERGENCE"


def test_failed_grasp_parent_must_precede_close_or_contact():
    accepted, _ = classify_parent_window(
        primary_failure_type="FAILED_GRASP",
        parent_decision=0,
        minimum_distance_decision=5,
        first_close_decision=1,
        first_contact_step=87,
        parent_step=10,
    )
    rejected, reason = classify_parent_window(
        primary_failure_type="FAILED_GRASP",
        parent_decision=29,
        minimum_distance_decision=5,
        first_close_decision=1,
        first_contact_step=87,
        parent_step=300,
    )
    assert accepted is True
    assert rejected is False
    assert reason == "SAVED_PARENT_AFTER_CLOSE_AND_FIRST_CONTACT"


def test_gate_routes_are_frozen():
    insufficient = compute_gate(
        [
            _gate_row(complete=True, assessed=True),
            _gate_row(complete=True, assessed=True),
            _gate_row(complete=False, assessed=False),
            _gate_row(complete=False, assessed=False),
        ]
    )
    assert insufficient["status"] == INSUFFICIENT_EVIDENCE

    low = compute_gate(
        [
            _gate_row(recoverable=True),
            _gate_row(),
            _gate_row(),
            _gate_row(),
        ]
    )
    assert low["recoverable_proportion"] == 0.25
    assert low["status"] == LOW_RECOVERABILITY

    passed = compute_gate(
        [
            _gate_row(recoverable=True),
            _gate_row(recoverable=True),
            _gate_row(recoverable=True),
            _gate_row(),
        ]
    )
    assert passed["recoverable_proportion"] == 0.75
    assert passed["status"] == GATE_PASS
