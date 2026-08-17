import pytest

from c3g.metrics.opportunity import OpportunityPoolRecord, compute_opportunity_metrics


def _pool(parent, successes, hashes=None, valid=None):
    size = len(successes)
    return OpportunityPoolRecord(
        parent_state_id=parent,
        successes=tuple(successes),
        families=("base", "noise", "pose", "gripper")[:size],
        candidate_hashes=tuple(hashes or [f"{parent}-{index}" for index in range(size)]),
        valid=tuple(valid or [True] * size),
    )


def test_exact_base_oracle_and_conditional_opportunity():
    metrics = compute_opportunity_metrics(
        (
            _pool("rescue", (False, True, False, False)),
            _pool("base-only", (True, False, False, False)),
            _pool("all-fail", (False, False, False, False)),
            _pool("all-success", (True, True, True, True)),
        )
    )
    assert metrics.base_success == 0.5
    assert metrics.oracle_at_k == 0.75
    assert metrics.opportunity_denominator == 2
    assert metrics.opportunity_at_k == 0.5
    assert metrics.successful_candidates_mean == 1.5


def test_duplicate_family_and_safety_metrics_use_explicit_denominators():
    metrics = compute_opportunity_metrics(
        (
            _pool("p0", (False, True, False, False), hashes=("a", "b", "b", "d")),
            _pool(
                "p1",
                (True, False, False, False),
                hashes=("e", "f", "g", "h"),
                valid=(True, True, False, True),
            ),
        )
    )
    assert metrics.duplicate_ratio == pytest.approx(1 / 7)
    assert metrics.safety_rejection_rate == 1 / 8
    assert metrics.family_wise_counts == {"base": 2, "gripper": 2, "noise": 2, "pose": 1}
    assert metrics.family_wise_success["base"] == 0.5
    assert metrics.family_wise_success["noise"] == 0.5


def test_k_prefix_and_zero_opportunity_denominator():
    pool = _pool("p", (True, False, True, True))
    metrics = compute_opportunity_metrics((pool,), k=2)
    assert metrics.candidate_budget_k == 2
    assert metrics.oracle_at_k == 1.0
    assert metrics.opportunity_at_k is None
    assert metrics.opportunity_denominator == 0


@pytest.mark.parametrize(
    "records, message",
    [
        ((), "at least one"),
        ((_pool("same", (True,)), _pool("same", (False,))), "unique"),
    ],
)
def test_invalid_metric_inputs_fail_closed(records, message):
    with pytest.raises(ValueError, match=message):
        compute_opportunity_metrics(records)


def test_successful_rejected_candidate_is_invalid():
    with pytest.raises(ValueError, match="rejected"):
        _pool("p", (True, True), valid=(True, False))
