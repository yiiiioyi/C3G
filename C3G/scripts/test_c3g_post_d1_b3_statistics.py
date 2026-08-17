#!/usr/bin/env python3
"""Deterministic pre-outcome regression tests for frozen B3 statistics."""

from __future__ import annotations

import json

import numpy as np


def calculate(a: np.ndarray, b: np.ndarray) -> dict:
    observed = float(a.mean() - b.mean())
    pooled = np.concatenate([a, b])
    rng = np.random.default_rng(20260803)
    extreme = 0
    for _ in range(100000):
        shuffled = rng.permutation(pooled)
        extreme += int(float(shuffled[:18].mean() - shuffled[18:].mean()) <= observed + 1e-15)
    p_value = (extreme + 1) / 100001
    rng = np.random.default_rng(20260804)
    samples = np.empty(100000, dtype=np.float64)
    for index in range(100000):
        samples[index] = rng.choice(a, size=18, replace=True).mean() - rng.choice(b, size=18, replace=True).mean()
    return {
        "Delta": observed,
        "p": p_value,
        "interval": [float(value) for value in np.quantile(samples, [0.025, 0.975])],
    }


def main() -> int:
    strong_a = np.asarray([-1] * 18, dtype=np.float64)
    strong_b = np.asarray([1] * 18, dtype=np.float64)
    null_a = np.asarray(([1, 0, -1] * 6), dtype=np.float64)
    null_b = null_a.copy()
    strong = calculate(strong_a, strong_b)
    null = calculate(null_a, null_b)
    checks = {
        "strong_direction_delta_negative": strong["Delta"] == -2.0,
        "strong_direction_p_significant": strong["p"] < 0.05,
        "strong_direction_interval_below_zero": strong["interval"][1] < 0,
        "null_delta_zero": null["Delta"] == 0.0,
        "null_not_significant": null["p"] >= 0.05,
        "null_interval_contains_zero": null["interval"][0] <= 0 <= null["interval"][1],
    }
    value = {
        "status": "B3_STATISTICAL_REGRESSION_PASS" if all(checks.values()) else "B3_STATISTICAL_REGRESSION_FAIL",
        "checks": checks,
        "strong_case": strong,
        "null_case": null,
        "outcome_data_read": 0,
        "simulator_reset": 0,
        "env_step": 0,
    }
    print(json.dumps(value, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
