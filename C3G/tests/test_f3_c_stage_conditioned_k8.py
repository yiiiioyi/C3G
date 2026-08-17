import json
from pathlib import Path

import numpy as np

from c3g.candidates.stage_conditioned_k8 import (
    FAILED_GRASP_FAMILIES,
    NO_CONTACT_FAMILIES,
    generate_stage_conditioned_k8,
)
from c3g.data.real_fresh_lineage import action_array_hash


ROOT = Path(__file__).resolve().parents[1]


def _protocol():
    return json.loads((ROOT / "F3_C_STAGE_CONDITIONED_K8_PROTOCOL.json").read_text())


def _base(parent, protocol):
    path = (
        ROOT
        / protocol["input_dir"]
        / "episodes"
        / parent["bundle_id"]
        / "parents"
        / f"decision-{parent['parent_decision']:03d}"
        / "base_actions.npz"
    )
    with np.load(path, allow_pickle=False) as archive:
        return np.asarray(archive["environment"], dtype=np.float64)


def test_frozen_family_and_slot_contracts():
    protocol = _protocol()
    assert tuple(slot["family"] for slot in protocol["candidate_slots"]["NO_CONTACT"]) == NO_CONTACT_FAMILIES
    assert tuple(slot["family"] for slot in protocol["candidate_slots"]["FAILED_GRASP"]) == FAILED_GRASP_FAMILIES
    assert [slot["index"] for slot in protocol["candidate_slots"]["NO_CONTACT"]] == list(range(8))
    assert [slot["index"] for slot in protocol["candidate_slots"]["FAILED_GRASP"]] == list(range(8))


def test_actual_canonical_parents_generate_safe_unique_k8():
    protocol = _protocol()
    for parent in protocol["canonical_parents"]:
        base = _base(parent, protocol)
        candidates = generate_stage_conditioned_k8(
            base,
            failure_type=parent["failure_type"],
            slots=protocol["candidate_slots"][parent["failure_type"]],
            contract=protocol["action_contract"],
        )
        hashes = [action_array_hash(candidate.before_safety) for candidate in candidates]
        assert len(candidates) == 8
        assert all(candidate.valid and candidate.after_safety is not None for candidate in candidates)
        assert len(set(hashes)) == 8
        assert all(value != hashes[0] for value in hashes[1:])
        assert np.array_equal(candidates[0].before_safety, base)
        assert np.array_equal(candidates[0].after_safety, base)
        for candidate in candidates:
            assert candidate.before_safety.dtype == np.float64
            assert candidate.before_safety.shape == (50, 7)
            assert np.isfinite(candidate.before_safety).all()
            assert np.max(np.abs(candidate.before_safety)) <= 1.0


def test_no_contact_preserves_gripper_and_smooth_residual_endpoints():
    protocol = _protocol()
    parent = protocol["canonical_parents"][0]
    base = _base(parent, protocol)
    candidates = generate_stage_conditioned_k8(
        base,
        failure_type="NO_CONTACT",
        slots=protocol["candidate_slots"]["NO_CONTACT"],
        contract=protocol["action_contract"],
    )
    assert all(np.array_equal(candidate.before_safety[:, 6], base[:, 6]) for candidate in candidates)
    for index in (1, 2, 3, 4, 5, 7):
        residual = candidates[index].before_safety - base
        np.testing.assert_array_equal(residual[0], np.zeros(7))
        np.testing.assert_array_equal(residual[-1], np.zeros(7))
    retreat = candidates[7].before_safety[:, :3] - base[:, :3]
    assert np.max(np.abs(retreat)) <= 0.00025 / protocol["action_contract"]["translation_scale_m"]


def test_failed_grasp_dimension_and_polarity_constraints():
    protocol = _protocol()
    parent = protocol["canonical_parents"][1]
    base = _base(parent, protocol)
    candidates = generate_stage_conditioned_k8(
        base,
        failure_type="FAILED_GRASP",
        slots=protocol["candidate_slots"]["FAILED_GRASP"],
        contract=protocol["action_contract"],
    )
    for index in (3, 4, 5):
        np.testing.assert_array_equal(candidates[index].before_safety[:, :6], base[:, :6])
        assert set(np.unique(candidates[index].before_safety[:, 6])).issubset(set(np.unique(base[:, 6])))
    for index in (1, 2, 6, 7):
        np.testing.assert_array_equal(candidates[index].before_safety[:, 6], base[:, 6])


def test_protocols_freeze_zero_execution_and_future_equal_budgets():
    protocol = _protocol()
    assert all(value in (0, False) for value in protocol["execution_boundaries"].values())
    f3d = json.loads((ROOT / "protocols/F3_D_MIXED_K8_CANDIDATE_TRUTH_PROTOCOL.json").read_text())
    assert f3d["workload"] == {
        "candidate_budget_per_parent": 8,
        "canonical_parent_count": 4,
        "maximum_branches": 96,
        "repeats_per_candidate": 3,
    }
    assert f3d["branch_execution"]["base_candidate_must_run_fresh_branch"] is True
    assert set(f3d["metrics"]) == {
        "Base continuation success",
        "Oracle@8",
        "conditional Opportunity@8",
        "Oracle@8 - Base",
        "successful candidate count",
        "mean effective K",
        "duplicate ratio",
        "safety rejection rate",
        "family-wise success",
        "structured unique rescue",
        "blind unique rescue",
        "harm",
        "infrastructure failures",
    }
    temporal = json.loads((ROOT / "protocols/F3_EQUAL_BUDGET_TEMPORAL_RESIDUAL_K8.json").read_text())
    policy = json.loads((ROOT / "protocols/F3_EQUAL_BUDGET_POLICY_SEED_K8.json").read_text())
    assert len(temporal["slots"]) == len(policy["slots"]) == 8
    assert [slot["policy_seed"] for slot in policy["slots"]] == list(range(8))


def test_independent_validator_does_not_import_generator_or_audit():
    source = (ROOT / "c3g/experiments/f3_c_validation.py").read_text()
    assert "from c3g.candidates.stage_conditioned_k8" not in source
    assert "from c3g.experiments.f3_c_candidate_audit" not in source
    for required_output in (
        "F3_C_INDEPENDENT_VALIDATION.json",
        "F3_C_INDEPENDENT_VALIDATION.md",
        "F3_C_INDEPENDENT_VALIDATION_ATTEMPT_2.log",
        "F3_C_MANIFEST.json",
    ):
        assert required_output in source
    generator = (ROOT / "c3g/candidates/stage_conditioned_k8.py").read_text()
    for privileged in (
        "black_bowl_pose",
        "eef_to_black_bowl_distance",
        "contact_truth",
        "terminal_outcome",
    ):
        assert privileged not in generator
