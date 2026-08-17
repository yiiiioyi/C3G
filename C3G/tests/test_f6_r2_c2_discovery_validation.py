import importlib.util
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("f6_r2_c2_discovery_validator", ROOT / "scripts/validate_f6_r2_c2_discovery.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def test_all_recovered_routes_are_independently_reachable() -> None:
    revision = json.loads((ROOT / "outputs/f6_r2_task5_geometry_generalization/c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json").read_text())
    truth = revision["discovery_gate"]["truth_table"]
    assert [MODULE.discovery_route(row["metrics"], row["integrity_pass"]) for row in truth] == revision["discovery_gate"]["route_precedence"]


def test_validator_is_independent_and_frozen_before_outcomes() -> None:
    source = (ROOT / "scripts/validate_f6_r2_c2_discovery.py").read_text()
    assert "c3g.experiments.f6_r2_execution" not in source
    assert "aggregate_phase" not in source
    out = ROOT / "outputs/f6_r2_task5_geometry_generalization"
    lock = json.loads((out / "F6_R2_C2_DISCOVERY_EXECUTION_LOCK.json").read_text())
    assert lock["status"] == "F6_R2_C2_DISCOVERY_EXECUTION_AUTHORIZED_NOT_RUN"
    assert lock["source_sha256"]["scripts/validate_f6_r2_c2_discovery.py"] == hashlib.sha256(source.encode()).hexdigest()
