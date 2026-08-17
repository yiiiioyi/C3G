import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
SPEC = importlib.util.spec_from_file_location("aggregate_publisher", ROOT / "scripts/publish_f6_r2_c2_discovery_aggregate.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def fixture():
    aggregate = json.loads((OUT / "discovery_aggregate.json").read_text())
    lock = json.loads((OUT / "c2_discovery_aggregate_publication_failure_lock_v1/F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_FAILURE_LOCK.json").read_text())
    trees = lock["frozen_inputs"]["family_tree_sha256"]
    return aggregate, trees


def validate(aggregate, actual=None, expected=None):
    _, trees = fixture()
    return MODULE.validate_frozen_aggregate(aggregate, actual_tree_hashes=actual or trees, expected_tree_hashes=expected or trees)


def test_frozen_terminal_success_branches_schema_passes() -> None:
    aggregate, _ = fixture()
    assert validate(aggregate)[MODULE.FAMILIES[1]]["terminal_success_branches"] == 75


def test_legacy_terminal_successes_only_fails() -> None:
    aggregate, _ = fixture(); metrics = aggregate["family_metrics"][MODULE.FAMILIES[0]]
    metrics["terminal_successes"] = metrics.pop("terminal_success_branches")
    with pytest.raises(ValueError): validate(aggregate)


def test_conflicting_both_fields_fail() -> None:
    aggregate, _ = fixture(); aggregate["family_metrics"][MODULE.FAMILIES[0]]["terminal_successes"] = 999
    with pytest.raises(ValueError): validate(aggregate)


def test_wrong_schema_version_fails() -> None:
    aggregate, _ = fixture(); aggregate["schema_version"] = "wrong"
    with pytest.raises(ValueError): validate(aggregate)


def test_family_count_below_four_fails() -> None:
    aggregate, _ = fixture(); aggregate["families"].pop()
    with pytest.raises(ValueError): validate(aggregate)


def test_branch_count_below_576_fails() -> None:
    aggregate, _ = fixture(); aggregate["formal_branch_rows"] = 575
    with pytest.raises(ValueError): validate(aggregate)


def test_world_or_residual_tree_drift_fails() -> None:
    aggregate, trees = fixture(); drift = dict(trees); drift[MODULE.FAMILIES[1]] = "0" * 64
    with pytest.raises(ValueError): validate(aggregate, actual=drift, expected=trees)


def test_valid_576_aggregate_has_exact_current_publication_values() -> None:
    aggregate, _ = fixture(); summaries = validate(aggregate)
    assert [(summaries[f]["stable_successful_pairs"], summaries[f]["stable_rescue_geometries"], summaries[f]["terminal_success_branches"]) for f in MODULE.FAMILIES] == [(24, 6, 72), (25, 6, 75), (10, 4, 30), (0, 0, 0)]


def test_route_thresholds_and_precedence_unchanged() -> None:
    revision = json.loads((OUT / "c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json").read_text())
    assert revision["recovery"]["numeric_threshold_changes"] == 0
    assert len(revision["discovery_gate"]["route_precedence"]) == 7


def test_failure_archive_is_immutable() -> None:
    lock = json.loads((OUT / "c2_discovery_aggregate_publication_failure_lock_v1/F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_FAILURE_LOCK.json").read_text())
    path = OUT / "F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_FAILURE.json"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == lock["failure"]["failure_record_sha256"]
