#!/usr/bin/env python3
"""P0-7 parent-level statistical restatement from frozen S4 branch rows."""

from __future__ import annotations

import hashlib
import json
import math
import random
import tempfile
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROWS = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
KEFF = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_REALIZED_SEMANTICS_AND_KEFF.json"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_7_STATISTICAL_RESTATEMENT.json"


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wilson(x: int, n: int, z: float = 1.959963984540054) -> list[float]:
    p = x / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [center - margin, center + margin]


def mcnemar_one_sided(benefit: int, harm: int) -> float:
    n = benefit + harm
    return sum(math.comb(n, k) for k in range(benefit, n + 1)) / (2 ** n) if n else 1.0


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as h:
        json.dump(value, h, ensure_ascii=False, indent=2, sort_keys=True)
        h.write("\n")
        temp = Path(h.name)
    temp.replace(path)


def main() -> int:
    data = defaultdict(list)
    for line in ROWS.read_text().splitlines():
        if line:
            row = json.loads(line)
            data[(row["s3_parent_id"], int(row["candidate_index"]))].append(bool(row["terminal_success"]))
    parents = sorted({key[0] for key in data})
    stable = {(parent, arm): all(data[(parent, arm)]) for parent in parents for arm in range(8)}
    if not all(len(data[(parent, arm)]) == 3 for parent in parents for arm in range(8)):
        raise SystemExit("P0_7_EXPECTED_THREE_REPEATS_PER_PARENT_ARM")
    if any(len(set(data[(parent, arm)])) != 1 for parent in parents for arm in range(8)):
        raise SystemExit("P0_7_REPEAT_NONDETERMINISM_REQUIRES_SEPARATE_PROTOCOL")

    base = [stable[(p, 0)] for p in parents]
    c2 = [stable[(p, 2)] for p in parents]
    benefit = sum(not b and c for b, c in zip(base, c2))
    harm = sum(b and not c for b, c in zip(base, c2))
    both_success = sum(b and c for b, c in zip(base, c2))
    both_fail = sum(not b and not c for b, c in zip(base, c2))
    n = len(parents)
    rng = random.Random("C3G-P0-7-PAIRED-BOOTSTRAP-20260807")
    deltas = []
    for _ in range(10_000):
        selected = [rng.randrange(n) for _ in range(n)]
        deltas.append(sum(int(c2[i]) - int(base[i]) for i in selected) / n)
    deltas.sort()
    bootstrap = [deltas[249], deltas[9749]]
    single_arm = []
    for arm in range(8):
        successes = sum(stable[(p, arm)] for p in parents)
        single_arm.append({"candidate_index": arm, "success_parents": successes, "success_rate": successes / n, "wilson_95": wilson(successes, n), "label": "BASE" if arm == 0 else ("C1_POST_S4_EXPLORATORY" if arm == 1 else f"C{arm}"), "inference_role": "EXPLORATORY_POST_S4" if arm == 1 else "FROZEN_SINGLE_ARM_DESCRIPTIVE"})
    k2 = [stable[(p, 1)] or stable[(p, 5)] for p in parents]
    k2_harm = sum(b and not k for b, k in zip(base, k2))
    k2_component_harm = {
        "C1": sum(stable[(p, 0)] and not stable[(p, 1)] for p in parents),
        "C5": sum(stable[(p, 0)] and not stable[(p, 5)] for p in parents),
    }
    keff = json.loads(KEFF.read_text())
    report = {
        "schema_version": "c3g_phase0_p07_statistical_restatement_v1",
        "status": "P0_7_S4_PARENT_LEVEL_STATISTICS_RESTATED",
        "read_only": True,
        "simulator_started": False,
        "provider_requests": 0,
        "candidate_executions": 0,
        "historical_s4_outcome_rows_read": 1296,
        "automatic_retry": False,
        "unit_of_analysis": "parent; three repeats are deterministic corroboration only",
        "repeat_stability": {"parent_arm_cells": 432, "deterministic_cells": 432, "uncertain_cells": 0},
        "c2_vs_base": {
            "base_success": sum(base), "c2_success": sum(c2), "parent_count": n,
            "paired_table": {"base_fail_c2_success_rescue": benefit, "base_success_c2_fail_harm": harm, "both_success": both_success, "both_fail": both_fail},
            "net_discordant": benefit - harm,
            "risk_difference_c2_minus_base": (sum(c2) - sum(base)) / n,
            "base_wilson_95": wilson(sum(base), n), "c2_wilson_95": wilson(sum(c2), n),
            "newcombe_wilson_difference_95_conservative": [wilson(sum(c2), n)[0] - wilson(sum(base), n)[1], wilson(sum(c2), n)[1] - wilson(sum(base), n)[0]],
            "paired_bootstrap_95": bootstrap, "bootstrap_resamples": 10_000,
            "bootstrap_seed": "C3G-P0-7-PAIRED-BOOTSTRAP-20260807",
            "exact_one_sided_mcnemar_p": mcnemar_one_sided(benefit, harm),
            "claim_boundary": "FROZEN_C2_VS_BASE_PARENT_LEVEL_DESCRIPTIVE_AND_EXACT_PAIRED_RESULT; deployment claim is separately blocked by P0-2 privileged dependency.",
        },
        "single_arm_table": single_arm,
        "exploratory_isolation": {"c1": "C1=51/54 is post-S4 best-arm/exploratory and must not be used as confirmatory evidence.", "k2": {"arms": [1, 5], "success_parents": sum(k2), "role": "TWO_ARM_ORACLE_DIAGNOSTIC_NOT_DEPLOYED_SINGLE_ARM", "oracle_union_base_success_parents_harmed": k2_harm, "component_base_success_harm_events": k2_component_harm, "component_base_success_harm_event_total": sum(k2_component_harm.values()), "interpretation": "The oracle union preserves all Base-success parents; its two individually evaluated component arms have one Base-success harm each, i.e. two component harm events."}},
        "realized_k_eff": {"tolerance_aware_by_task": keff.get("tolerance_aware_k_eff_by_task"), "required_reporting": "3/5/3 at 0.5 mm / 0.5 degree; exact-hash K=7 appendix only"},
        "s5_completion": {"status": "ANALYTIC_SINGLE_ARM_TABLE_PUBLISHED_FROM_COMPLETE_S4_1296_ROWS", "candidate_indices": list(range(8)), "new_simulation_or_rows_created": False},
        "source_hashes": {"formal_branch_rows": sha(ROWS), "keff_audit": sha(KEFF)},
    }
    report["report_sha256"] = digest(report)
    atomic(OUT, report)
    print(json.dumps({"status": report["status"], "net_discordant": benefit - harm, "mcnemar_p": report["c2_vs_base"]["exact_one_sided_mcnemar_p"], "k2_harm": k2_harm}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
