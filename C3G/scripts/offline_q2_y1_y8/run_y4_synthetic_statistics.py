#!/usr/bin/env python3
"""Synthetic parent-level sensitivity study for the QCRC Q2 gate."""

from __future__ import annotations

import hashlib
import json
import math
import random
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs/c3g_q2_offline_y1_y8_v1"
REPORT = OUT / "Y4_SYNTHETIC_STATISTICAL_GATE.json"
SEED = "C3G-Q2-Y4-SYNTHETIC-20260731"
ALPHA = 0.05
Q2_HARM_UCB_LIMIT = 0.06


def canonical_hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def exact_mcnemar(rescue: int, harm: int, *, two_sided: bool) -> float:
    discordant = rescue + harm
    if discordant == 0:
        return 1.0
    upper = sum(
        math.comb(discordant, k)
        for k in range(max(rescue, harm), discordant + 1)
    ) / (2**discordant)
    return min(1.0, 2 * upper) if two_sided else upper


def wilson(success: int, total: int) -> tuple[float, float]:
    z = 1.959963984540054
    p = success / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(
        p * (1 - p) / total + z * z / (4 * total * total)
    ) / denominator
    return max(0.0, center - half), min(1.0, center + half)


def newcombe_difference(rescue: int, harm: int, total: int) -> tuple[float, float]:
    rescue_interval = wilson(rescue, total)
    harm_interval = wilson(harm, total)
    return (
        rescue_interval[0] - harm_interval[1],
        rescue_interval[1] - harm_interval[0],
    )


def bootstrap_net(
    rescue: int, harm: int, total: int, *, iterations: int = 5000
) -> tuple[float, float]:
    values = [1] * rescue + [-1] * harm + [0] * (total - rescue - harm)
    rng = random.Random(f"{SEED}:{rescue}:{harm}:{total}")
    estimates = []
    for _ in range(iterations):
        estimates.append(
            sum(values[rng.randrange(total)] for _ in range(total)) / total
        )
    estimates.sort()
    return estimates[124], estimates[4874]


def zero_harm_exact_upper(total: int) -> float:
    return 1 - ALPHA ** (1 / total)


def scenario_result(spec: dict[str, Any]) -> dict[str, Any]:
    total = int(spec["parents"])
    rescue = int(spec["rescue"])
    harm = int(spec["harm"])
    if rescue + harm > total:
        raise ValueError("discordant count exceeds parent count")
    p_two = exact_mcnemar(rescue, harm, two_sided=True)
    p_one = exact_mcnemar(rescue, harm, two_sided=False)
    newcombe = newcombe_difference(rescue, harm, total)
    bootstrap = bootstrap_net(rescue, harm, total)
    harm_wilson = wilson(harm, total)
    harm_upper = zero_harm_exact_upper(total) if harm == 0 else harm_wilson[1]
    task_support = sum(value > 0 for value in spec["rescue_by_task"])
    family_support = sum(value > 0 for value in spec["rescue_by_family"])
    checks = {
        "strict_net_rescue_positive": rescue > harm,
        "two_sided_exact_p_below_0_05": p_two < ALPHA,
        "newcombe_lower_above_zero": newcombe[0] > 0,
        "bootstrap_lower_above_zero": bootstrap[0] > 0,
        "rescue_in_at_least_two_tasks": task_support >= 2,
        "rescue_in_at_least_two_families": family_support >= 2,
        "observed_harm_zero": harm == 0,
        "harm_upper_within_q2_limit": harm_upper <= Q2_HARM_UCB_LIMIT,
    }
    return {
        **spec,
        "net_rescue": rescue - harm,
        "net_rescue_rate": (rescue - harm) / total,
        "discordant_parents": rescue + harm,
        "exact_mcnemar_one_sided_p": p_one,
        "exact_mcnemar_two_sided_p": p_two,
        "newcombe_net_rescue_95pct": list(newcombe),
        "bootstrap_net_rescue_95pct": list(bootstrap),
        "bootstrap_iterations": 5000,
        "harm_rate_wilson_95pct": list(harm_wilson),
        "zero_harm_exact_one_sided_95pct_upper": (
            zero_harm_exact_upper(total) if harm == 0 else None
        ),
        "harm_upper_used_for_gate": harm_upper,
        "task_support_count": task_support,
        "family_support_count": family_support,
        "checks": checks,
        "q2_full_gate": all(checks.values()),
    }


def main() -> int:
    if REPORT.exists():
        raise SystemExit("Y4_REPORT_NOT_FRESH")
    scenarios = [
        {
            "name": "N54_R5_H0_below_exact_threshold",
            "parents": 54,
            "rescue": 5,
            "harm": 0,
            "rescue_by_task": [3, 2, 0],
            "rescue_by_family": [3, 2, 0],
        },
        {
            "name": "N54_R6_H0_exact_significance_threshold",
            "parents": 54,
            "rescue": 6,
            "harm": 0,
            "rescue_by_task": [3, 3, 0],
            "rescue_by_family": [3, 3, 0],
        },
        {
            "name": "N54_R8_H1_benefit_with_new_harm",
            "parents": 54,
            "rescue": 8,
            "harm": 1,
            "rescue_by_task": [3, 3, 2],
            "rescue_by_family": [3, 3, 2],
        },
        {
            "name": "N54_R12_H4_high_switch_harm",
            "parents": 54,
            "rescue": 12,
            "harm": 4,
            "rescue_by_task": [4, 4, 4],
            "rescue_by_family": [4, 4, 4],
        },
        {
            "name": "N54_R8_H0_single_task_only",
            "parents": 54,
            "rescue": 8,
            "harm": 0,
            "rescue_by_task": [8, 0, 0],
            "rescue_by_family": [3, 3, 2],
        },
        {
            "name": "N54_R8_H0_single_family_only",
            "parents": 54,
            "rescue": 8,
            "harm": 0,
            "rescue_by_task": [3, 3, 2],
            "rescue_by_family": [8, 0, 0],
        },
        {
            "name": "N108_R12_H0_locked_target",
            "parents": 108,
            "rescue": 12,
            "harm": 0,
            "rescue_by_task": [4, 4, 4],
            "rescue_by_family": [4, 4, 4],
        },
        {
            "name": "N150_R12_H0_q1_risk_bound",
            "parents": 150,
            "rescue": 12,
            "harm": 0,
            "rescue_by_task": [4, 4, 4],
            "rescue_by_family": [4, 4, 4],
        },
    ]
    results = [scenario_result(spec) for spec in scenarios]
    minimum_zero_harm_n_for_2pct_upper = math.ceil(
        math.log(ALPHA) / math.log(0.98)
    )
    conclusions = {
        "minimum_rescues_for_two_sided_mcnemar_p_below_0_05_when_harm_zero": 6,
        "n54_zero_harm_upper": zero_harm_exact_upper(54),
        "n108_zero_harm_upper": zero_harm_exact_upper(108),
        "n150_zero_harm_upper": zero_harm_exact_upper(150),
        "minimum_zero_harm_parents_for_upper_below_0_02": minimum_zero_harm_n_for_2pct_upper,
        "benefit_does_not_override_harm_gate": True,
        "cross_task_and_family_support_are_independent_of_significance": True,
        "recommended_q2_locked_target": "108 parents, at least 12 Rescue, 0 observed Harm, distributed across all three tasks and at least two families",
    }
    report = {
        "schema_version": "c3g_q2_y4_synthetic_statistical_gate_v1",
        "status": "Y4_SYNTHETIC_STATISTICAL_GATE_COMPLETE",
        "alpha": ALPHA,
        "q2_harm_upper_limit": Q2_HARM_UCB_LIMIT,
        "seed": SEED,
        "scenarios": results,
        "conclusions": conclusions,
        "execution_boundary": {
            "synthetic_only": True,
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "s4_artifact_read": 0,
            "production_code_mutation": 0,
        },
    }
    report["report_sha256"] = canonical_hash(report)
    with tempfile.NamedTemporaryFile("w", dir=OUT, delete=False) as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(REPORT)
    print(report["status"])
    for row in results:
        print(
            row["name"],
            f"p2={row['exact_mcnemar_two_sided_p']:.6f}",
            f"net_ci={row['newcombe_net_rescue_95pct']}",
            f"harm_upper={row['harm_upper_used_for_gate']:.6f}",
            f"gate={row['q2_full_gate']}",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
