#!/usr/bin/env python3
"""Phase 2.3 numeric dry run for the reversible-microprobe candidate."""

import hashlib
import itertools
import json
import math
import random


FS = 20.0


def hann_symmetric(n):
    return [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (n - 1)) for i in range(n)]


def hann_periodic(n):
    return [0.5 - 0.5 * math.cos(2.0 * math.pi * i / n) for i in range(n)]


def energy_at(trace, window, frequency):
    coefficient = sum(
        window[i]
        * trace[i]
        * complex(
            math.cos(-2.0 * math.pi * frequency * i / FS),
            math.sin(-2.0 * math.pi * frequency * i / FS),
        )
        for i in range(len(trace))
    )
    return abs(coefficient) ** 2


def ratio(trace, window):
    energies = {
        f: energy_at(trace, window, f)
        for f in (1.25, 2.5, 3.75, 5.0, 7.5)
    }
    value = sum(energies[f] for f in (2.5, 5.0, 7.5)) / (
        1e-8 + energies[1.25] + energies[3.75]
    )
    return value, energies


def null_distribution(n_rescue, n_harm):
    n_total = n_rescue + n_harm
    u_values = []
    for rescue_indices in itertools.combinations(range(n_total), n_rescue):
        rescue = set(rescue_indices)
        u_values.append(
            sum(
                rescue_rank > harm_rank
                for rescue_rank in rescue
                for harm_rank in range(n_total)
                if harm_rank not in rescue
            )
        )
    tails = {
        u: sum(candidate >= u for candidate in u_values) / len(u_values)
        for u in set(u_values)
    }
    return u_values, tails


def exact_gate(n_rescue, n_harm):
    u_values, tails = null_distribution(n_rescue, n_harm)
    passing = [
        u
        for u in set(u_values)
        if u / (n_rescue * n_harm) >= 0.90 and tails[u] <= 0.05
    ]
    critical_u = min(passing) if passing else None
    one_sided = tails[critical_u] if critical_u is not None else None
    return {
        "assignments": len(u_values),
        "critical_u": critical_u,
        "critical_auc": (
            critical_u / (n_rescue * n_harm) if critical_u is not None else None
        ),
        "one_sided_p": one_sided,
        "doubled_tail_p": min(1.0, 2.0 * one_sided) if one_sided is not None else None,
    }


def monte_carlo_power(n_rescue, n_harm, repetitions=100_000):
    # Equal-variance binormal shift chosen so population P(R_rescue > R_harm)=0.90.
    normal_90 = 1.2815515655446004
    shift = math.sqrt(2.0) * normal_90
    _, tails = null_distribution(n_rescue, n_harm)
    rng = random.Random(20260803 + 100 * n_rescue + n_harm)
    rejected = 0
    auc_sum = 0.0
    for _ in range(repetitions):
        rescue = [rng.gauss(shift, 1.0) for _ in range(n_rescue)]
        harm = [rng.gauss(0.0, 1.0) for _ in range(n_harm)]
        u = sum(r > h for r in rescue for h in harm)
        auc_sum += u / (n_rescue * n_harm)
        rejected += tails[u] <= 0.05
    return {
        "model": "equal-variance binormal with population AUC=0.90",
        "repetitions": repetitions,
        "mean_empirical_auc": auc_sum / repetitions,
        "one_sided_alpha_0.05_power": rejected / repetitions,
    }


def main():
    n = 40
    times = [i / FS for i in range(n)]
    command = [
        math.sin(2.0 * math.pi * 1.25 * t)
        + math.sin(2.0 * math.pi * 3.75 * t)
        for t in times
    ]
    window = hann_symmetric(n)
    linear_r, linear_energies = ratio(command, window)
    periodic_r, periodic_energies = ratio(command, hann_periodic(n))
    endpoint_times = [i / FS for i in range(41)]
    endpoint_command = [
        math.sin(2.0 * math.pi * 1.25 * t)
        + math.sin(2.0 * math.pi * 3.75 * t)
        for t in endpoint_times
    ]
    endpoint_r, endpoint_energies = ratio(endpoint_command, hann_symmetric(41))

    # Two parents can have the same local nonlinear target contact response while a
    # translated, unprobed goal-support geometry flips comparative recovery outcome.
    same_local_nonlinear_trace = [
        command[i] + 0.1 * math.sin(2.0 * math.pi * 2.5 * times[i])
        for i in range(n)
    ]
    parent_a_r, _ = ratio(same_local_nonlinear_trace, window)
    parent_b_r, _ = ratio(same_local_nonlinear_trace, window)

    registered_before = json.dumps({"qpos": [0.0], "controller": "frozen"}, sort_keys=True).encode()
    registered_after = json.dumps({"qpos": [0.0], "controller": "frozen"}, sort_keys=True).encode()
    hash_before = hashlib.sha256(registered_before).hexdigest()
    hash_after = hashlib.sha256(registered_after).hexdigest()
    hidden_before = 0.0
    hidden_after = 1.0
    next_state_before = 0.0 + hidden_before
    next_state_after = 0.0 + hidden_after

    report = {
        "sampling": {
            "samples": n,
            "duration_seconds": 2.0,
            "dft_bin_spacing_hz": FS / n,
            "injected_frequencies_hz": [1.25, 3.75],
            "injected_frequencies_are_dft_bins": [False, False],
        },
        "linear_hann_null": {
            "N40_symmetric": {
                "energies": {str(f): linear_energies[f] for f in linear_energies},
                "reserved_energy": sum(linear_energies[f] for f in (2.5, 5.0, 7.5)),
                "injected_energy": linear_energies[1.25] + linear_energies[3.75],
                "R": linear_r,
                "is_zero": linear_r == 0.0,
            },
            "N40_periodic": {
                "reserved_energy": sum(periodic_energies[f] for f in (2.5, 5.0, 7.5)),
                "R": periodic_r,
                "is_zero": periodic_r == 0.0,
            },
            "N41_endpoint_included_symmetric": {
                "reserved_energy": sum(endpoint_energies[f] for f in (2.5, 5.0, 7.5)),
                "R": endpoint_r,
                "is_zero": endpoint_r == 0.0,
            },
        },
        "rare_event_exact_gate": {
            "3_rescue_3_harm": exact_gate(3, 3),
            "3_rescue_7_harm": exact_gate(3, 7),
            "power_3_rescue_3_harm": monte_carlo_power(3, 3),
            "power_3_rescue_7_harm": monte_carlo_power(3, 7),
            "balanced_24_24_label_assignments": math.comb(48, 24),
        },
        "physical_branch_accounting": {
            "all_success": 48 * 3,
            "four_no_valid_ray_but_outcomes_run": 44 * 3 + 4 * 2,
            "one_restore_failure_after_probe_skips_two_outcomes": 47 * 3 + 1,
        },
        "registered_restore_counterexample": {
            "registered_bytes_equal": registered_before == registered_after,
            "registered_sha256_equal": hash_before == hash_after,
            "hidden_transition_state_before": hidden_before,
            "hidden_transition_state_after": hidden_after,
            "next_transition_before": next_state_before,
            "next_transition_after": next_state_after,
            "next_transitions_equal": next_state_before == next_state_after,
        },
        "parent_dependence_counterexample": {
            "parent_A": {"goal_support_translation": 0.0, "R": parent_a_r, "peak_force": max(same_local_nonlinear_trace), "delta": 1},
            "parent_B": {"goal_support_translation": 0.1, "R": parent_b_r, "peak_force": max(same_local_nonlinear_trace), "delta": -1},
            "R_difference": parent_a_r - parent_b_r,
            "peak_force_difference": 0.0,
            "interpretation": "The written producer probes the same target-local contact trace and contains no step coupling the translated support to that trace.",
        },
    }
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
