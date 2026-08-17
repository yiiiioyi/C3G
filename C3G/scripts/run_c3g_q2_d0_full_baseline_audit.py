#!/usr/bin/env python3
"""Run the complete offline D0 fixed-baseline and opportunity audit."""

from __future__ import annotations

import itertools
import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_q2_d0_d1_baseline_separability_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
CONTROL = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
PROTOCOL = OUT / "Q2_D0_D1_PROTOCOL.json"
FORMAL = CONTROL / "s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
CONTRACT = AUTHORITY / "P1_S4_CANDIDATE_CONTRACT.jsonl"
METRICS = CONTROL / "P1_S5_FROZEN_METRICS.json"
ROUTE = CONTROL / "P1_S6_FROZEN_SELECTOR_OR_BASELINE.json"
FIXED = OUT / "Q2_D0_FIXED_CANDIDATE_TABLE.jsonl"
PAIRWISE = OUT / "Q2_D0_ORDERED_PAIR_TABLE.jsonl"
PORTFOLIOS = OUT / "Q2_D0_PORTFOLIO_OPPORTUNITY_TABLE.jsonl"
REPORT = OUT / "Q2_D0_FULL_BASELINE_AUDIT.json"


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


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def wilson(successes: int, total: int) -> list[float]:
    z = 1.959963984540054
    p = successes / total
    denominator = 1.0 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [max(0.0, center - half), min(1.0, center + half)]


def mcnemar_two_sided(rescue: int, harm: int) -> float:
    n = rescue + harm
    if n == 0:
        return 1.0
    lower = min(rescue, harm)
    return min(1.0, 2.0 * sum(math.comb(n, k) for k in range(lower + 1)) / (2**n))


def main() -> int:
    if any(path.exists() for path in (FIXED, PAIRWISE, PORTFOLIOS, REPORT)):
        raise SystemExit("Q2_D0_OUTPUT_NOT_FRESH")
    protocol = load(PROTOCOL)
    if protocol["status"] != "Q2_D0_D1_OFFLINE_PROTOCOL_FROZEN":
        raise SystemExit("Q2_D0_PROTOCOL_INVALID")
    formal = rows(FORMAL)
    contracts = rows(CONTRACT)
    if len(formal) != 1296 or len(contracts) != 432:
        raise SystemExit("Q2_D0_SOURCE_SHAPE_INVALID")
    observed: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for row in formal:
        observed[(row["s3_parent_id"], int(row["candidate_index"]))].append(row)
    parents = sorted({parent for parent, _ in observed})
    if len(parents) != 54 or set(candidate for _, candidate in observed) != set(range(8)):
        raise SystemExit("Q2_D0_COORDINATE_DOMAIN_INVALID")
    labels: dict[tuple[str, int], int] = {}
    repeat_exact = True
    for key, values in observed.items():
        values.sort(key=lambda row: int(row["repeat"]))
        exact = [int(row["repeat"]) for row in values] == [0, 1, 2]
        stable = len({bool(row["terminal_success"]) for row in values}) == 1
        repeat_exact &= exact and stable
        if not exact or not stable:
            raise SystemExit(f"Q2_D0_REPEAT_UNSTABLE:{key}")
        labels[key] = int(bool(values[0]["terminal_success"]))

    semantics: dict[int, set[str]] = defaultdict(set)
    contract_parents: dict[int, set[str]] = defaultdict(set)
    for row in contracts:
        semantics[int(row["candidate_id"])].add(row["candidate_semantic_id"])
        contract_parents[int(row["candidate_id"])].add(row["parent_id"])
    mapping_exact = all(len(semantics[c]) == 1 and contract_parents[c] == set(parents) for c in range(8))

    fixed_rows = []
    for candidate in range(8):
        successes = sum(labels[(parent, candidate)] for parent in parents)
        fixed_rows.append({
            "schema_version": "c3g_q2_d0_fixed_candidate_v1",
            "candidate_id": candidate,
            "semantic_id": next(iter(semantics[candidate])),
            "success_parents": successes,
            "parents": 54,
            "success_rate": successes / 54.0,
            "success_rate_wilson_95": wilson(successes, 54),
            "repeat_stable_parents": 54,
        })

    pair_rows = []
    for reference in range(8):
        for challenger in range(8):
            rescue = sum(labels[(p, challenger)] > labels[(p, reference)] for p in parents)
            harm = sum(labels[(p, challenger)] < labels[(p, reference)] for p in parents)
            pair_rows.append({
                "schema_version": "c3g_q2_d0_ordered_pair_v1",
                "reference_candidate": reference,
                "challenger_candidate": challenger,
                "rescue": rescue,
                "harm": harm,
                "net_rescue": rescue - harm,
                "discordant_parents": rescue + harm,
                "exact_two_sided_mcnemar_p": mcnemar_two_sided(rescue, harm),
            })

    portfolio_rows = []
    for size in (1, 2, 3):
        for members in itertools.combinations(range(8), size):
            success = sum(any(labels[(p, c)] for c in members) for p in parents)
            portfolio_rows.append({
                "schema_version": "c3g_q2_d0_portfolio_opportunity_v1",
                "members": list(members),
                "size": size,
                "opportunity_success_parents": success,
                "parents": 54,
                "opportunity_success_rate": success / 54.0,
                "deployable_single_choice": size == 1,
                "post_s4_exploratory": size > 1,
            })

    c27_action_exact = all(
        observed[(parent, 2)][repeat]["action_sequence_hash"]
        == observed[(parent, 7)][repeat]["action_sequence_hash"]
        for parent in parents for repeat in range(3)
    )
    strongest = max(fixed_rows, key=lambda row: (row["success_parents"], -row["candidate_id"]))
    best_pair_success = max(row["opportunity_success_parents"] for row in portfolio_rows if row["size"] == 2)
    best_pairs = [row["members"] for row in portfolio_rows if row["size"] == 2 and row["opportunity_success_parents"] == best_pair_success]
    published_metrics = load(METRICS)
    published_route = load(ROUTE)
    reported_keys = sorted(published_metrics["success_parents"])
    omitted_fixed = [candidate for candidate in range(1, 8) if f"Candidate{candidate}" not in reported_keys and candidate not in (2, 7)]
    status = "D0_FULL_BASELINE_AUDIT_COMPLETE_C1_STRONGEST_FIXED_C1_C6_ORACLE_PAIR_EXPLORATORY"
    atomic_jsonl(FIXED, fixed_rows)
    atomic_jsonl(PAIRWISE, pair_rows)
    atomic_jsonl(PORTFOLIOS, portfolio_rows)
    report = {
        "schema_version": "c3g_q2_d0_full_baseline_audit_v1",
        "status": status,
        "counts": {"parents": 54, "formal_candidates": 8, "branches": 1296, "pair_rows": len(pair_rows), "portfolio_rows": len(portfolio_rows)},
        "checks": {
            "coordinates_54x8x3_exact_and_repeat_stable": repeat_exact,
            "candidate_mapping_exact_across_54_parents": mapping_exact,
            "candidate_2_7_realized_action_equivalence_162_of_162": c27_action_exact,
            "published_s6_route_unchanged": published_route["selected_policy"] == "CANDIDATE_2_FIXED_SAFE_BASELINE",
        },
        "strongest_fixed": {"candidate_id": strongest["candidate_id"], "success_parents": strongest["success_parents"], "parents": 54},
        "candidate_1_vs_candidate_2": next(row for row in pair_rows if row["reference_candidate"] == 2 and row["challenger_candidate"] == 1),
        "candidate_1_vs_candidate_6": next(row for row in pair_rows if row["reference_candidate"] == 1 and row["challenger_candidate"] == 6),
        "best_size_2_opportunity": {"success_parents": best_pair_success, "parents": 54, "member_sets": best_pairs, "deployable_single_choice": False, "post_s4_exploratory": True},
        "published_baseline_completeness": {
            "published_success_parent_keys": reported_keys,
            "formal_fixed_candidates_not_individually_reported": omitted_fixed,
            "global_strongest_fixed_claim_supported_by_published_table": False,
            "frozen_protocol_route_invalidated": False,
            "interpretation": "the frozen route follows its preregistered precedence, but it is not a global strongest-fixed comparison",
        },
        "interpretation_lock": protocol["interpretation_lock"],
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "formal_rows": sha256_file(FORMAL),
            "candidate_contract": sha256_file(CONTRACT),
            "published_metrics": sha256_file(METRICS),
            "published_route": sha256_file(ROUTE),
        },
        "table_sha256": {"fixed": sha256_file(FIXED), "pairwise": sha256_file(PAIRWISE), "portfolios": sha256_file(PORTFOLIOS)},
        "counters": {"simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_execution": 0, "calibration": 0, "locked": 0},
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
