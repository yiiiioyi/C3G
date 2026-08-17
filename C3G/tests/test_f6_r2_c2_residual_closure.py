import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_discovery_validator():
    spec = importlib.util.spec_from_file_location("discovery_validator", ROOT / "scripts/validate_f6_r2_c2_discovery.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_discovery_route_precedence_remains_frozen_and_complete() -> None:
    import json
    module = load_discovery_validator()
    revision = json.loads((ROOT / "outputs/f6_r2_task5_geometry_generalization/c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json").read_text())
    truth = revision["discovery_gate"]["truth_table"]
    assert [module.discovery_route(row["metrics"], row["integrity_pass"]) for row in truth] == revision["discovery_gate"]["route_precedence"]


def test_residual_validator_is_independent() -> None:
    source = (ROOT / "scripts/validate_f6_r2_c2_residual.py").read_text()
    assert "c3g.experiments.f6_r2_execution" not in source
    assert "aggregate_phase" not in source
    assert "discovery_route(" not in source


def test_residual_has_no_recovery_mode() -> None:
    from c3g.experiments.f6_r2_execution import recovery_prefix_allowed
    assert not recovery_prefix_allowed("c2_residual", 3, True)


def test_later_stages_are_absent_before_execution() -> None:
    out = ROOT / "outputs/f6_r2_task5_geometry_generalization"
    assert not (out / "d_calibration_branch_rows.jsonl").exists()
    assert not (out / "branches/locked").exists()
