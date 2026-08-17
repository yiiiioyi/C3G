from c3g.experiments.f6_r1_finalize import PASS, compute_gate


def test_geometry_expansion_gate_requires_every_hard_condition():
    result = compute_gate(
        unique_unused=44,
        stable_success=18,
        stable_recoverable_failure=13,
        bin_outcomes={"NEAR": {"success": 1, "failure": 1}, "MID": {"success": 1, "failure": 1}},
        split_outcomes={"discovery": {"success": 1, "failure": 1}, "calibration": {"success": 1, "failure": 1}},
        locked_unique=9,
        environment_contract_drift=False,
    )
    assert result["status"] == PASS
    assert result["all_hard_gates_pass"]


def test_geometry_expansion_gate_does_not_lower_failure_threshold():
    result = compute_gate(
        unique_unused=44,
        stable_success=18,
        stable_recoverable_failure=7,
        bin_outcomes={"NEAR": {"success": 1, "failure": 1}, "MID": {"success": 1, "failure": 1}},
        split_outcomes={"discovery": {"success": 1, "failure": 1}, "calibration": {"success": 1, "failure": 1}},
        locked_unique=9,
        environment_contract_drift=False,
    )
    assert result["status"] != PASS
    assert result["checks"]["stable_recoverable_failure_geometries_at_least_8"] is False
