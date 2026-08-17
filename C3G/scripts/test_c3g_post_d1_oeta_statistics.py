#!/usr/bin/env python3
"""Synthetic regression tests for the frozen OETA estimand and route gate."""

from __future__ import annotations

import numpy as np


SEED = 20260806
RESAMPLES = 100_000


def pair_gap(first: list[int], second: list[int]) -> float:
    observed = max((a + b) / 2.0 for a, b in zip(first, second))
    full = (max(first) + max(second)) / 2.0
    return full - observed


def gate(gaps: list[float], tasks: list[str], controls_exact: bool) -> tuple[bool, list[float]]:
    values = np.asarray(gaps, dtype=np.float64)
    rng = np.random.default_rng(SEED)
    bootstrap = np.asarray(
        [rng.choice(values, size=len(values), replace=True).mean() for _ in range(RESAMPLES)],
        dtype=np.float64,
    )
    interval = [float(value) for value in np.quantile(bootstrap, [0.025, 0.975])]
    positive_indices = [index for index, value in enumerate(gaps) if value > 0]
    supported = (
        interval[0] > 0
        and len(positive_indices) >= 4
        and len({tasks[index] for index in positive_indices}) >= 2
        and controls_exact
    )
    return supported, interval


def main() -> int:
    c1 = [1, 0, 0, 0, 0, 0, 0, 0]
    c2 = [0, 1, 0, 0, 0, 0, 0, 0]
    same = [1, 0, 0, 0, 0, 0, 0, 0]
    assert pair_gap(c1, c2) == 0.5
    assert pair_gap(c1, same) == 0.0

    positive_gaps = [0.5] * 4 + [0.0] * 14
    tasks = ["task_a", "task_a", "task_b", "task_b"] + ["task_c"] * 14
    positive, positive_interval = gate(positive_gaps, tasks, controls_exact=True)
    assert positive and positive_interval[0] > 0

    null, null_interval = gate([0.0] * 18, ["task_a"] * 18, controls_exact=True)
    assert not null and null_interval == [0.0, 0.0]

    bad_control, _ = gate(positive_gaps, tasks, controls_exact=False)
    assert not bad_control
    one_task, _ = gate(positive_gaps, ["task_a"] * 18, controls_exact=True)
    assert not one_task

    print({
        "status": "OETA_SYNTHETIC_STATISTICS_REGRESSION_PASS",
        "positive_interval": positive_interval,
        "null_interval": null_interval,
        "positive_pair_gap": pair_gap(c1, c2),
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
