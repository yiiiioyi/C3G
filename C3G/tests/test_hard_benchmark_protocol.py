from copy import deepcopy

import pytest

from c3g.benchmarks.hard_benchmark import build_protocol, render_protocol_markdown, validate_protocol


def test_frozen_protocol_has_exact_preregistered_gates():
    value = build_protocol(frozen_at="2026-07-15T00:00:00+00:00")
    validate_protocol(value)
    assert value["primary_benchmark"]["name"] == "LIBERO-PRO"
    assert value["primary_benchmark"]["perturbation"] == "Position"
    assert value["secondary_held_out_benchmark"]["perturbations"] == [
        "Layout",
        "Robot Initial State",
    ]
    assert value["base_qualification"]["success_rate_min"] == 0.20
    assert value["base_qualification"]["success_rate_max"] == 0.70
    assert value["base_qualification"]["minimum_failures_per_pilot_task"] == 4
    assert value["opportunity_gate"] == {
        "candidate_budget_k": 8,
        "opportunity_at_8_min": 0.20,
        "oracle_at_8_minus_base_min_pp": 8.0,
        "mean_effective_k_min": 5.0,
    }
    assert value["base_qualification"]["candidate_outcome_task_selection_forbidden"]


def test_protocol_rejects_post_outcome_threshold_change():
    value = build_protocol(frozen_at="2026-07-15T00:00:00+00:00")
    drift = deepcopy(value)
    drift["opportunity_gate"]["opportunity_at_8_min"] = 0.19
    with pytest.raises(ValueError, match="SHA256 mismatch"):
        validate_protocol(drift)


def test_protocol_markdown_states_no_training_authorization():
    value = build_protocol(frozen_at="2026-07-15T00:00:00+00:00")
    text = render_protocol_markdown(value)
    assert "Base-policy outcomes only" in text
    assert "does not authorize selector or Critic training" in text
