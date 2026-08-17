#!/usr/bin/env python3
"""Stdlib-only numeric trace for the residual-reversal candidate."""

from __future__ import annotations

import math
import random
import statistics


def median_vector(rows):
    return [statistics.median(row[i] for row in rows) for i in range(len(rows[0]))]


def symmetric_rho(median, residual, lower=-1.0, upper=1.0):
    limits = [1.0]
    for m, d in zip(median, residual):
        if d:
            limits.append((upper - m) / abs(d))
            limits.append((m - lower) / abs(d))
    return max(0.0, min(limits))


def intervention(rows, candidate_index=0):
    median = median_vector(rows)
    residual = [a - m for a, m in zip(rows[candidate_index], median)]
    rho = symmetric_rho(median, residual)
    positive = [m + rho * d for m, d in zip(median, residual)]
    knockout = median
    negative = [m - rho * d for m, d in zip(median, residual)]
    return median, residual, rho, positive, knockout, negative


rows = [
    [-0.9, 0, 0, 0, 0, 0, 1],
    [0.8, 0, 0, 0, 0, 0, -1],
    [0.7, 0, 0, 0, 0, 0, -1],
    [0.7, 0, 0, 0, 0, 0, -1],
    [0.7, 0, 0, 0, 0, 0, 1],
    [0.7, 0, 0, 0, 0, 0, 1],
    [0.7, 0, 0, 0, 0, 0, 1],
    [0.7, 0, 0, 0, 0, 0, -1],
]
m, d, rho, p, z, n = intervention(rows)
print("T2 median", m)
print("T2 residual", d)
print("T2 rho", rho)
print("T2 E/P/Z/N first+gripper", (rows[0][0], rows[0][6]), (p[0], p[6]), (z[0], z[6]), (n[0], n[6]))
print("T2 E_minus_P_first", rows[0][0] - p[0])
print("T2 gripper_sign_contract_P_N", p[6] in (-1, 0, 1), n[6] in (-1, 0, 1))

identical = [[0.2, 0, 0, 0, 0, 0, -1] for _ in range(8)]
_, identical_d, identical_rho, identical_p, identical_z, identical_n = intervention(identical)
print("T3 all_identical", identical_d, identical_rho, identical_p == identical_z == identical_n)

boundary = [[-1, 0, 0, 0, 0, 0, -1]] + [[1, 0, 0, 0, 0, 0, 1] for _ in range(7)]
boundary_m, boundary_d, boundary_rho, boundary_p, boundary_z, boundary_n = intervention(boundary)
print("T3 boundary_collapse", boundary_m[0], boundary_d[0], boundary_rho, boundary_p[0], boundary_z[0], boundary_n[0])

try:
    median_vector([])
except Exception as exc:
    print("T3 empty", type(exc).__name__, str(exc))

tasks, parents, candidates, seeds, arms = 3, 24, 8, 3, 4
rollouts = tasks * parents * candidates * seeds * arms
print("BUDGET rollouts", rollouts)
horizon = 500
pzn = tasks * parents * candidates * seeds * 3
base_proposal_queries = pzn * horizon
reconstruction_queries = base_proposal_queries
ecological_base = tasks * parents * seeds * math.ceil(horizon / 10)
ecological_scripted = tasks * parents * 7 * seeds * math.ceil((horizon - 24) / 10)
print("BUDGET H500 PZN_online_base_queries", base_proposal_queries)
print("BUDGET H500 reconstruction_base_queries", reconstruction_queries)
print("BUDGET H500 E_provider_requests", ecological_base + ecological_scripted)
print("BUDGET H500 total_provider_requests", base_proposal_queries + reconstruction_queries + ecological_base + ecological_scripted)


def approximate_power(n_clusters, repetitions=50000):
    # Sensitivity point only: parent-level paired effects are +1/.0/-1 with
    # probabilities .20/.70/.10, hence true G=.10 and SD about .538.
    rng = random.Random(20260803 + n_clusters)
    positives = 0
    for _ in range(repetitions):
        sample = []
        for _ in range(n_clusters):
            u = rng.random()
            sample.append(1 if u < 0.20 else (-1 if u < 0.30 else 0))
        mean = statistics.fmean(sample)
        sd = statistics.stdev(sample)
        if mean - 1.96 * sd / math.sqrt(n_clusters) > 0:
            positives += 1
    return positives / repetitions


print("POWER illustrative_G0.10_n72", approximate_power(72))
print("POWER illustrative_G0.10_n24", approximate_power(24))
