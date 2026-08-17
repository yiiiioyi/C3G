#!/usr/bin/env python3
"""Independently recompute D0 without importing the producer."""

from __future__ import annotations

import itertools
import json
import tempfile
from collections import defaultdict
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_q2_d0_d1_baseline_separability_v1"
CONTROL = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
FORMAL = CONTROL / "s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
FIXED = OUT / "Q2_D0_FIXED_CANDIDATE_TABLE.jsonl"
PAIRWISE = OUT / "Q2_D0_ORDERED_PAIR_TABLE.jsonl"
PORTFOLIOS = OUT / "Q2_D0_PORTFOLIO_OPPORTUNITY_TABLE.jsonl"
REPORT = OUT / "Q2_D0_FULL_BASELINE_AUDIT.json"
OUTPUT = OUT / "Q2_D0_INDEPENDENT_VALIDATION.json"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("Q2_D0_VALIDATION_NOT_FRESH")
    formal = rows(FORMAL)
    fixed, pairs, portfolios, report = rows(FIXED), rows(PAIRWISE), rows(PORTFOLIOS), load(REPORT)
    grouped: dict[tuple[str, int], list[tuple[int, bool, str]]] = defaultdict(list)
    for row in formal:
        grouped[(row["s3_parent_id"], int(row["candidate_index"]))].append((int(row["repeat"]), bool(row["terminal_success"]), row["action_sequence_hash"]))
    parents = sorted({key[0] for key in grouped})
    labels = {}
    repeat_exact = True
    for key, values in grouped.items():
        values.sort()
        repeat_exact &= [v[0] for v in values] == [0, 1, 2] and len({v[1] for v in values}) == 1
        labels[key] = int(values[0][1])
    recomputed_fixed = {c: sum(labels[(p, c)] for p in parents) for c in range(8)}
    fixed_published = {int(row["candidate_id"]): int(row["success_parents"]) for row in fixed}
    recomputed_pair = {}
    for reference in range(8):
        for challenger in range(8):
            recomputed_pair[(reference, challenger)] = (
                sum(labels[(p, challenger)] > labels[(p, reference)] for p in parents),
                sum(labels[(p, challenger)] < labels[(p, reference)] for p in parents),
            )
    pair_published = {(int(row["reference_candidate"]), int(row["challenger_candidate"])): (int(row["rescue"]), int(row["harm"])) for row in pairs}
    best_pair = 0
    best_sets = []
    for members in itertools.combinations(range(8), 2):
        success = sum(any(labels[(p, c)] for c in members) for p in parents)
        if success > best_pair:
            best_pair, best_sets = success, [list(members)]
        elif success == best_pair:
            best_sets.append(list(members))
    published_best = [row for row in portfolios if int(row["size"]) == 2 and int(row["opportunity_success_parents"]) == best_pair]
    c27_exact = all(grouped[(p, 2)][r][2] == grouped[(p, 7)][r][2] for p in parents for r in range(3))
    checks = {
        "formal_shape_and_repeats_exact": len(formal) == 1296 and len(grouped) == 432 and repeat_exact,
        "fixed_counts_exact": recomputed_fixed == fixed_published,
        "ordered_pair_counts_exact": recomputed_pair == pair_published,
        "portfolio_table_shape_exact": len(portfolios) == 92,
        "strongest_fixed_C1_51_of_54": recomputed_fixed[1] == 51 and max(recomputed_fixed.values()) == 51,
        "best_pair_C1_C6_54_of_54": best_pair == 54 and [1, 6] in best_sets and any(row["members"] == [1, 6] for row in published_best),
        "C1_vs_C2_9_rescue_1_harm": recomputed_pair[(2, 1)] == (9, 1),
        "C6_vs_C1_3_rescue_7_harm": recomputed_pair[(1, 6)] == (3, 7),
        "C2_C7_action_equivalence": c27_exact,
        "report_self_hash": report["report_sha256"] == sha256_json({k: v for k, v in report.items() if k != "report_sha256"}),
        "source_and_table_hashes_current": report["source_sha256"]["formal_rows"] == sha256_file(FORMAL) and report["table_sha256"]["fixed"] == sha256_file(FIXED) and report["table_sha256"]["pairwise"] == sha256_file(PAIRWISE) and report["table_sha256"]["portfolios"] == sha256_file(PORTFOLIOS),
        "no_simulator_provider_candidate": all(value == 0 for value in report["counters"].values()),
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_q2_d0_independent_validation_v1",
        "status": "Q2_D0_INDEPENDENT_VALIDATION_PASS" if passed else "Q2_D0_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "recomputed_fixed_success": recomputed_fixed,
        "recomputed_best_pair_success": best_pair,
        "recomputed_best_pair_sets": best_sets,
        "source_sha256": {"formal_rows": sha256_file(FORMAL), "report": sha256_file(REPORT)},
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    print(value["status"])
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
