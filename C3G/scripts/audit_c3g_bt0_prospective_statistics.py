#!/usr/bin/env python3
"""Read-only BT0-S2 recomputation from the published S4 parent table."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/P1_S5_FROZEN_METRICS.json"
OUT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_PROSPECTIVE_STATISTICS.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def exact_binomial_tail(discordant: int, observed_rescue: int, *, upper: bool) -> float:
    if discordant == 0:
        return 1.0
    if upper:
        values = range(observed_rescue, discordant + 1)
    else:
        values = range(0, observed_rescue + 1)
    return sum(math.comb(discordant, k) for k in values) / (2.0 ** discordant)


def exact_two_sided(discordant: int, observed_rescue: int) -> float:
    if discordant == 0:
        return 1.0
    threshold = math.comb(discordant, observed_rescue)
    return sum(
        math.comb(discordant, k)
        for k in range(discordant + 1)
        if math.comb(discordant, k) <= threshold
    ) / (2.0 ** discordant)


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> dict[str, float]:
    if total == 0:
        return {"estimate": float("nan"), "lower": float("nan"), "upper": float("nan")}
    p = successes / total
    denominator = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denominator
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total) / denominator
    return {"estimate": p, "lower": max(0.0, center - half), "upper": min(1.0, center + half)}


def paired_bootstrap(base: np.ndarray, c2: np.ndarray, *, seed: int = 20260807, draws: int = 10000) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(base), size=(draws, len(base)))
    differences = c2[indices].mean(axis=1) - base[indices].mean(axis=1)
    return {
        "seed": seed,
        "draws": draws,
        "mean": float(differences.mean()),
        "lower_2_5_percentile": float(np.quantile(differences, 0.025)),
        "upper_97_5_percentile": float(np.quantile(differences, 0.975)),
    }


def main() -> None:
    source = json.loads(SOURCE.read_text())
    rows = source["parent_rows"]
    base = np.asarray([int(row["base_success"]) for row in rows], dtype=np.float64)
    c2 = np.asarray([int(row["candidate2_success"]) for row in rows], dtype=np.float64)
    rescue = int(np.sum((base == 0) & (c2 == 1)))
    harm = int(np.sum((base == 1) & (c2 == 0)))
    discordant = rescue + harm
    result = {
        "schema_version": "c3g_bt0_prospective_statistics_v1",
        "task_id": "C3G-BT0-S2-PROSPECTIVE-STATISTICS-20260807-01",
        "status": "PASS_READ_ONLY_RECOMPUTATION",
        "source_path": str(SOURCE.relative_to(ROOT)),
        "source_sha256": sha256_file(SOURCE),
        "outcome_source_is_historical_published_s4": True,
        "new_outcome_fields_read": 0,
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "automatic_retry": False,
        "n_parents": len(rows),
        "base_success": int(base.sum()),
        "candidate2_success": int(c2.sum()),
        "base_rate": wilson(int(base.sum()), len(rows)),
        "candidate2_rate": wilson(int(c2.sum()), len(rows)),
        "risk_difference_candidate2_minus_base": float(c2.mean() - base.mean()),
        "rescue": rescue,
        "harm": harm,
        "discordant": discordant,
        "exact_mcnemar_one_sided_candidate2_gt_base": exact_binomial_tail(discordant, rescue, upper=True),
        "exact_mcnemar_one_sided_candidate2_lt_base": exact_binomial_tail(discordant, rescue, upper=False),
        "exact_mcnemar_two_sided": exact_two_sided(discordant, rescue),
        "paired_parent_bootstrap_risk_difference": paired_bootstrap(base, c2),
        "primary_label": "C2_PROSPECTIVE_FROZEN_PRIMARY",
        "c1_label": "C1_POST_S4_EXPLORATORY_NOT_PRIMARY",
        "oracle_label": "ORACLE_AT_K_UPPER_BOUND_ONLY",
        "privileged_dependency_gate": "S4_C2_DEVELOPMENT_UPPER_BOUND_PENDING_NON_PRIVILEGED_REPLICATION",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    result["artifact_sha256"] = sha256_file(OUT)
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"path": str(OUT), "sha256": result["artifact_sha256"], "base": result["base_success"], "c2": result["candidate2_success"], "rescue": rescue, "harm": harm, "p_two": result["exact_mcnemar_two_sided"]}, indent=2))


if __name__ == "__main__":
    main()
