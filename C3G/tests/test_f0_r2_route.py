import pytest

from c3g.experiments.f0_r2_route import (
    CONTINUE_F0_T5,
    F0R2RouteError,
    ROUTE_LOW_DENOMINATOR,
    ROUTE_PIPELINE_BLOCKED,
    decide_route,
)


def _report(failures, *, selected=None, infrastructure=0, rejections=0):
    return {
        "policy_protocol_version": "c3g_frozen_policy_v3",
        "parent_count": 48,
        "task_count": 6,
        "infrastructure_failure_count": infrastructure,
        "policy_action_rejection_count": rejections,
        "selected_primary_gate_task": selected,
        "task_summaries": [
            {"task_id": index, "failure_count": value}
            for index, value in enumerate(failures)
        ],
    }


def test_low_denominator_route_is_fail_closed():
    result = decide_route(_report([0, 0, 0, 0, 0, 3]), {"minimum_base_failures": 4})
    assert result["route_decision"] == ROUTE_LOW_DENOMINATOR
    assert result["maximum_base_failure_count"] == 3


def test_route_does_not_override_selected_task_or_infrastructure_failure():
    selected = decide_route(
        _report([0, 0, 0, 0, 0, 4], selected={"task_id": 5}),
        {"minimum_base_failures": 4},
    )
    assert selected["route_decision"] == CONTINUE_F0_T5
    blocked = decide_route(
        _report([0, 0, 0, 0, 0, 3], infrastructure=1),
        {"minimum_base_failures": 4},
    )
    assert blocked["route_decision"] == ROUTE_PIPELINE_BLOCKED


def test_route_rejects_non_v3_or_incomplete_screen():
    report = _report([0, 0, 0, 0, 0, 3])
    report["policy_protocol_version"] = "c3g_frozen_policy_v2"
    with pytest.raises(F0R2RouteError, match="not frozen policy v3"):
        decide_route(report, {"minimum_base_failures": 4})
