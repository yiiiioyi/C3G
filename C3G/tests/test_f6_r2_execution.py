import numpy as np

from c3g.experiments.f6_r2_execution import FAMILIES, family_metrics, paired_comparison, pair_rows, recovery_prefix_allowed, residual_profile


def test_residual_profile_is_deterministic_bounded_and_endpoint_zero():
    first = residual_profile(duration=91, seed=101, amplitude=0.025)
    second = residual_profile(duration=91, seed=101, amplitude=0.025)
    assert np.array_equal(first, second)
    assert first.shape == (91, 6)
    assert np.array_equal(first[0], np.zeros(6))
    assert np.array_equal(first[-1], np.zeros(6))
    assert np.max(np.linalg.norm(first, axis=1)) <= 0.025 + 1e-12


def test_recovery_prefix_is_limited_to_authorized_exact_three_base_rows():
    assert recovery_prefix_allowed("c1_oc", 3, True)
    assert recovery_prefix_allowed("c2_world", 3, True)
    assert not recovery_prefix_allowed("c2_residual", 3, True)
    assert not recovery_prefix_allowed("c2_world", 2, True)
    assert not recovery_prefix_allowed("c2_world", 3, False)


def _branch(family, parent, candidate, repeat, success):
    return {
        "family_id": family,
        "canonical_row": parent,
        "candidate_index": candidate,
        "repeat": repeat,
        "terminal_success": success,
        "termination_reason": "SUCCESS" if success else "TIME_LIMIT",
        "final_environment_timestep": 100 if success else 400,
        "maximum_reached_stage": "S5" if success else "S0",
        "failure_type": None if success else "NO_CONTACT",
        "action_sequence_hash": f"{family}-{parent}-{candidate}",
        "intervention_steps_executed": candidate,
        "continuation_duration": 100,
        "base_evidence_reused": candidate == 0,
    }


def test_pair_metrics_and_comparison_use_three_exact_repeats():
    parents = [1, 2]
    families = [FAMILIES[0], FAMILIES[2]]
    branches = []
    for family in families:
        for parent in parents:
            for candidate in range(8):
                success = family == FAMILIES[0] and parent == 1 and candidate in (1, 2)
                branches.extend(_branch(family, parent, candidate, repeat, success) for repeat in range(3))
    pairs = pair_rows(branches, parents=parents, families=families)
    oc = family_metrics(FAMILIES[0], pairs, branches, parents)
    blind = family_metrics(FAMILIES[2], pairs, branches, parents)
    comparison = paired_comparison(FAMILIES[0], FAMILIES[2], pairs)
    assert oc["stable_rescue_geometries"] == 1
    assert oc["stable_successful_pairs"] == 2
    assert oc["mean_effective_k"] == 8
    assert blind["stable_rescue_geometries"] == 0
    assert comparison["first_wins"] == 2
    assert comparison["first_losses"] == 0
