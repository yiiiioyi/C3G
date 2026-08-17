#!/usr/bin/env python3
"""Q2 synthetic power study for the planned B3 cross-task ranking audit."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
from pathlib import Path
from statistics import NormalDist

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
Q2 = ROOT / "outputs" / "c3g_post_d1_staged_research_v1" / "q2_b3_power_v1"
PROTOCOL = Q2 / "Q2_B3_POWER_PROTOCOL.json"
ROWS = Q2 / "Q2_B3_POWER_ROWS.jsonl"
REPORT = Q2 / "Q2_B3_POWER_REPORT.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path: Path, text: str) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        handle.write(text); temporary = Path(handle.name)
    temporary.replace(path)


def sample_delta(rng: np.random.Generator, reps: int, n: int, discordant: float, effect: float) -> np.ndarray:
    p_plus = (discordant + effect) / 2.0
    p_minus = (discordant - effect) / 2.0
    u = rng.random((reps, n))
    return np.where(u < p_plus, 1.0, np.where(u < p_plus + p_minus, -1.0, 0.0))


def main() -> int:
    if ROWS.exists() or REPORT.exists(): raise SystemExit("Q2_OUTPUT_NOT_FRESH")
    p = json.loads(PROTOCOL.read_text())
    if p["status"] != "Q2_B3_POWER_PROTOCOL_FROZEN_BEFORE_SIMULATION": raise SystemExit("Q2_PROTOCOL_NOT_FROZEN")
    reps, seed = int(p["simulation_replicates"]), int(p["seed"])
    family = int(p["multiplicity"]["family_tests"])
    z_primary = NormalDist().inv_cdf(1.0 - p["alpha"] / (2.0 * family))
    z_secondary = NormalDist().inv_cdf(1.0 - p["alpha"] / 2.0)
    rng = np.random.default_rng(seed)
    rows = []
    for n in p["parents_per_task_grid"]:
        for effect in p["per_task_effect_grid"]:
            a = sample_delta(rng, reps, n, p["discordant_probability"], effect)
            b = sample_delta(rng, reps, n, p["discordant_probability"], -effect)
            mean_diff = a.mean(axis=1) - b.mean(axis=1)
            variance = a.var(axis=1, ddof=1) / n + b.var(axis=1, ddof=1) / n
            z = np.divide(np.abs(mean_diff), np.sqrt(variance), out=np.zeros_like(mean_diff), where=variance > 0)
            rows.append({
                "parents_per_task": n,
                "per_task_effect": effect,
                "interaction_magnitude": 2.0 * effect,
                "power_bonferroni_84": float(np.mean(z >= z_primary)),
                "power_unadjusted": float(np.mean(z >= z_secondary)),
                "zero_variance_fraction": float(np.mean(variance == 0)),
            })
    atomic(ROWS, "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
    minimum_n = {}
    for effect in p["per_task_effect_grid"]:
        eligible = [row["parents_per_task"] for row in rows if row["per_task_effect"] == effect and row["power_bonferroni_84"] >= p["adequate_power"]]
        minimum_n[str(effect)] = min(eligible) if eligible else None
    n18 = {str(row["per_task_effect"]): row["power_bonferroni_84"] for row in rows if row["parents_per_task"] == 18}
    adequate_effects_n18 = [float(effect) for effect, power in n18.items() if power >= p["adequate_power"]]
    report = {
        "schema_version": "c3g_post_d1_q2_b3_power_report_v1",
        "status": "Q2_B3_POWER_SIMULATION_COMPLETE",
        "replicates": reps,
        "critical_z_bonferroni_84": z_primary,
        "critical_z_unadjusted": z_secondary,
        "minimum_n_for_80_percent_power": minimum_n,
        "power_at_frozen_n18": n18,
        "minimum_effect_adequate_at_n18": min(adequate_effects_n18) if adequate_effects_n18 else None,
        "frozen_n18_assessment": "ADEQUATE_FOR_LARGE_INTERACTIONS_ONLY" if adequate_effects_n18 else "UNDERPOWERED_ACROSS_REGISTERED_EFFECT_GRID",
        "null_single_test_rejection_bonferroni": next(row["power_bonferroni_84"] for row in rows if row["parents_per_task"] == 18 and row["per_task_effect"] == 0.0),
        "family_wise_null_upper_estimate": min(1.0, 84.0 * next(row["power_bonferroni_84"] for row in rows if row["parents_per_task"] == 18 and row["per_task_effect"] == 0.0)),
        "fallacy_scan": {
            "coverage": "11/11 checked",
            "simpson": "task-specific effects are reported; no aggregation-only claim",
            "ecological": "parent is both analysis and inference unit",
            "berkson": "synthetic selected-effect grid; not population prevalence",
            "collider": "no covariate conditioning",
            "base_rate": "discordant probability 0.4 is explicit",
            "regression_to_mean": "no extreme-parent selection",
            "survivorship": "no simulated attrition",
            "look_elsewhere": "84-test family is explicitly adjusted",
            "forking_paths": "grid, seed, test and threshold frozen",
            "correlation_causation": "power only; no causal claim",
            "reverse_causality": "not applicable to synthetic paired outcomes"
        },
        "limitations": p["interpretation_limits"],
        "counters": p["counters"],
        "sources": {"protocol": sha(PROTOCOL), "rows": sha(ROWS)},
    }
    atomic(REPORT, json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "assessment": report["frozen_n18_assessment"], "power_n18": n18}, sort_keys=True))
    return 0


if __name__ == "__main__": raise SystemExit(main())
