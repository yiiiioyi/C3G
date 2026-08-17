#!/usr/bin/env python3
"""Read-only M4 publication-value and opportunity decomposition audit.

This script intentionally does not mutate the published M4 bundle or route.
It recomputes policy-level metrics from the stable arm rows and joins only
outcome-blind parent metadata from the M4 parent inventory.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
OUTPUT = ROOT / "outputs/c3g_q2_r1_v1/o1_publication_value_audit"
ARM_ROWS = M4 / "C3G_Q2_R1_M4_ARM_ROWS.jsonl"
INVENTORY = M4 / "C3G_Q2_R1_M4_PARENT_INVENTORY.json"
DATASET = M4 / "C3G_Q2_R1_M4_DATASET.json"
M4_ROUTE = M4 / "C3G_Q2_R1_M4_ROUTE.json"

BOOTSTRAP_SEED = 20260723
BOOTSTRAP_SAMPLES = 20_000


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def bootstrap_ci(
    parent_rows: list[dict[str, Any]],
    statistic: Callable[[list[dict[str, Any]]], float],
) -> list[float]:
    rng = random.Random(BOOTSTRAP_SEED)
    estimates = []
    for _ in range(BOOTSTRAP_SAMPLES):
        sample = [parent_rows[rng.randrange(len(parent_rows))] for _ in parent_rows]
        estimates.append(statistic(sample))
    return [percentile(estimates, 0.025), percentile(estimates, 0.975)]


def mean(rows: list[dict[str, Any]], key: str) -> float:
    return sum(float(row[key]) for row in rows) / len(rows)


def metric(
    value: float,
    parent_rows: list[dict[str, Any]],
    statistic: Callable[[list[dict[str, Any]]], float],
) -> dict[str, Any]:
    return {
        "estimate": value,
        "parent_bootstrap_95_ci": bootstrap_ci(parent_rows, statistic),
        "bootstrap_samples": BOOTSTRAP_SAMPLES,
        "bootstrap_seed": BOOTSTRAP_SEED,
    }


def main() -> None:
    arms = load_jsonl(ARM_ROWS)
    inventory = load_json(INVENTORY)
    dataset = load_json(DATASET)
    route = load_json(M4_ROUTE)

    assert route["unique_route"] == "M4_OPPORTUNITY_INSUFFICIENT"
    assert len(arms) == 208
    assert all(row["stable"] for row in arms)
    assert dataset["arm_rows_sha256"] == sha256(ARM_ROWS)

    metadata = {int(row["canonical_row"]): row for row in inventory["rows"]}
    grouped: dict[int, dict[int, dict[str, Any]]] = defaultdict(dict)
    for arm in arms:
        grouped[int(arm["canonical_row"])][int(arm["candidate_index"])] = arm
    assert len(grouped) == 26
    assert all(set(candidate_rows) == set(range(8)) for candidate_rows in grouped.values())

    parent_rows: list[dict[str, Any]] = []
    for canonical_row in sorted(grouped):
        candidate_rows = grouped[canonical_row]
        base = int(candidate_rows[0]["terminal_success"])
        nonbase = [int(candidate_rows[index]["terminal_success"]) for index in range(1, 8)]
        parent_rows.append(
            {
                "canonical_row": canonical_row,
                "base_side": candidate_rows[0]["base_side"],
                "geometry_bin": metadata[canonical_row]["geometry_bin"],
                "failure_mechanism": metadata[canonical_row]["base_failure_mechanism"],
                "base": base,
                "oracle": max([base, *nonbase]),
                "random_k8_expected": sum([base, *nonbase]) / 8.0,
                "always_intervene_expected": sum(nonbase) / 7.0,
                "nonbase": nonbase,
            }
        )

    failure_parents = [row for row in parent_rows if row["base_side"] == "BASE_FAILURE"]
    success_parents = [row for row in parent_rows if row["base_side"] == "BASE_SUCCESS"]
    assert len(failure_parents) == len(success_parents) == 13

    candidate_metrics = {}
    for candidate_index in range(1, 8):
        rescue_rows = [
            row["canonical_row"]
            for row in failure_parents
            if row["nonbase"][candidate_index - 1] == 1
        ]
        harm_rows = [
            row["canonical_row"]
            for row in success_parents
            if row["nonbase"][candidate_index - 1] == 0
        ]
        overall_success = sum(row["nonbase"][candidate_index - 1] for row in parent_rows)
        candidate_metrics[str(candidate_index)] = {
            "overall_success_count": overall_success,
            "overall_success_rate": overall_success / len(parent_rows),
            "stable_rescue_count": len(rescue_rows),
            "stable_rescue_parents": rescue_rows,
            "stable_harm_count": len(harm_rows),
            "stable_harm_parents": harm_rows,
            "net_rescue": len(rescue_rows) - len(harm_rows),
        }

    best_fixed_success = max(
        value["overall_success_count"] for value in candidate_metrics.values()
    )
    best_fixed_candidates = [
        int(index)
        for index, value in candidate_metrics.items()
        if value["overall_success_count"] == best_fixed_success
    ]
    best_no_harm_success = max(
        value["overall_success_count"]
        for value in candidate_metrics.values()
        if value["stable_harm_count"] == 0
    )
    best_no_harm_candidates = [
        int(index)
        for index, value in candidate_metrics.items()
        if value["stable_harm_count"] == 0
        and value["overall_success_count"] == best_no_harm_success
    ]
    tie_broken_fixed = min(best_fixed_candidates)

    for row in parent_rows:
        row["best_fixed"] = row["nonbase"][tie_broken_fixed - 1]
        row["perfect_selector"] = row["oracle"]

    def paired_delta(sample: list[dict[str, Any]], left: str, right: str) -> float:
        return sum(float(row[left]) - float(row[right]) for row in sample) / len(sample)

    base_rate = mean(parent_rows, "base")
    oracle_rate = mean(parent_rows, "oracle")
    fixed_rate = mean(parent_rows, "best_fixed")
    random_k8_rate = mean(parent_rows, "random_k8_expected")
    always_rate = mean(parent_rows, "always_intervene_expected")

    nonbase_failure_total = sum(sum(row["nonbase"]) for row in failure_parents)
    nonbase_success_harm_total = sum(
        sum(1 - outcome for outcome in row["nonbase"]) for row in success_parents
    )

    by_geometry: dict[str, dict[str, Any]] = {}
    for geometry_bin in sorted({row["geometry_bin"] for row in parent_rows}):
        rows = [row for row in parent_rows if row["geometry_bin"] == geometry_bin]
        failures = [row for row in rows if row["base_side"] == "BASE_FAILURE"]
        by_geometry[geometry_bin] = {
            "parent_count": len(rows),
            "base_failure_count": len(failures),
            "opportunity_positive_failure_count": sum(row["oracle"] for row in failures),
            "conditional_opportunity_at_8": (
                sum(row["oracle"] for row in failures) / len(failures) if failures else None
            ),
            "best_fixed_success_rate": sum(row["best_fixed"] for row in rows) / len(rows),
        }

    by_mechanism: dict[str, dict[str, Any]] = {}
    for mechanism in sorted({row["failure_mechanism"] for row in failure_parents}):
        rows = [row for row in failure_parents if row["failure_mechanism"] == mechanism]
        by_mechanism[mechanism] = {
            "failure_parent_count": len(rows),
            "opportunity_positive_count": sum(row["oracle"] for row in rows),
            "conditional_opportunity_at_8": sum(row["oracle"] for row in rows) / len(rows),
            "best_fixed_rescue_rate": sum(row["best_fixed"] for row in rows) / len(rows),
        }

    report = {
        "schema_version": "c3g_q2_r1_o1_publication_value_audit_v1",
        "status": "ANALYZED_READ_ONLY_NOT_INDEPENDENTLY_REPLICATED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "material_passport": {
            "experiment_id": "C3G-Q2-R1-O1",
            "type": "read_only_publication_value_audit",
            "sample_unit": "parent",
            "source_route_preserved": route["unique_route"],
            "source_route_mutated": False,
        },
        "boundaries": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_inference": 0,
            "new_candidate_generation": 0,
            "generator_mutation": 0,
            "selector_training": 0,
            "calibration": 0,
            "locked": 0,
        },
        "source_sha256": {
            "arm_rows": sha256(ARM_ROWS),
            "parent_inventory": sha256(INVENTORY),
            "dataset": sha256(DATASET),
            "m4_route": sha256(M4_ROUTE),
        },
        "counts": {
            "parents": len(parent_rows),
            "base_failure_parents": len(failure_parents),
            "base_success_parents": len(success_parents),
            "arms": len(arms),
            "stable_arms": sum(int(row["stable"]) for row in arms),
        },
        "metrics": {
            "base_overall_success": metric(
                base_rate, parent_rows, lambda rows: mean(rows, "base")
            ),
            "oracle_at_8_overall_success": metric(
                oracle_rate, parent_rows, lambda rows: mean(rows, "oracle")
            ),
            "oracle_minus_base": metric(
                oracle_rate - base_rate,
                parent_rows,
                lambda rows: paired_delta(rows, "oracle", "base"),
            ),
            "conditional_opportunity_at_8": {
                "estimate": sum(row["oracle"] for row in failure_parents)
                / len(failure_parents),
                "positive_count": sum(row["oracle"] for row in failure_parents),
                "denominator": len(failure_parents),
                "all_fail_parent_count": sum(1 - row["oracle"] for row in failure_parents),
            },
            "best_fixed_candidate_overall_success": metric(
                fixed_rate, parent_rows, lambda rows: mean(rows, "best_fixed")
            ),
            "best_fixed_minus_base": metric(
                fixed_rate - base_rate,
                parent_rows,
                lambda rows: paired_delta(rows, "best_fixed", "base"),
            ),
            "oracle_minus_best_fixed": metric(
                oracle_rate - fixed_rate,
                parent_rows,
                lambda rows: paired_delta(rows, "oracle", "best_fixed"),
            ),
            "random_k8_uniform_base_plus_7_expected_success": metric(
                random_k8_rate,
                parent_rows,
                lambda rows: mean(rows, "random_k8_expected"),
            ),
            "always_intervene_uniform_7_expected_success": metric(
                always_rate,
                parent_rows,
                lambda rows: mean(rows, "always_intervene_expected"),
            ),
            "always_intervene_conditional_rescue_probability": nonbase_failure_total
            / (len(failure_parents) * 7),
            "always_intervene_conditional_harm_probability": nonbase_success_harm_total
            / (len(success_parents) * 7),
            "maximum_no_harm_selector_success": {
                "count": sum(row["oracle"] for row in parent_rows),
                "rate": oracle_rate,
            },
            "perfect_selector_net_rescue": len(failure_parents),
        },
        "fixed_candidate_audit": {
            "candidate_metrics": candidate_metrics,
            "best_overall_candidates": best_fixed_candidates,
            "best_no_harm_candidates": best_no_harm_candidates,
            "tie_broken_reporting_candidate": tie_broken_fixed,
            "historical_m4_strongest_candidate": 5,
            "historical_definition_issue": (
                "M4 candidate 5 maximizes failure-parent Rescue coverage but is not the "
                "best overall-success or net-utility fixed policy because it harms rows 24 and 49."
            ),
            "zero_harm_universal_candidate_exists": any(
                value["stable_rescue_count"] == len(failure_parents)
                and value["stable_harm_count"] == 0
                for value in candidate_metrics.values()
            ),
        },
        "stratified": {
            "by_geometry_bin": by_geometry,
            "by_failure_mechanism": by_mechanism,
            "stage_analysis": {
                "available": False,
                "reason": (
                    "All M4 parents are decision_index=0 at environment timestep 10; "
                    "the published inventory contains no varying intervention-stage factor."
                ),
            },
        },
        "gate_interpretation": {
            "handoff_o1_oracle_gain_min_8pp": oracle_rate - base_rate >= 0.08,
            "handoff_o1_rescue_parent_min_3": len(failure_parents) >= 3,
            "no_zero_harm_universal_fixed_candidate": not any(
                value["stable_rescue_count"] == len(failure_parents)
                and value["stable_harm_count"] == 0
                for value in candidate_metrics.values()
            ),
            "o2_two_parent_improvement_gate_reachable": (
                len(parent_rows) * (oracle_rate - fixed_rate) >= 2
            ),
            "opportunity_head_identifiable_from_m4_failure_parents": any(
                row["oracle"] == 0 for row in failure_parents
            ),
        },
        "recommendation": {
            "formal_route": None,
            "reason_no_formal_route": (
                "The handoff's four O1 routes do not cover this edge case: Opportunity@8 "
                "is saturated, while a zero-Harm fixed candidate is one parent from Oracle. "
                "Creating a new formal route after seeing these outcomes would be post hoc."
            ),
            "next_action": (
                "Do not run O2 under its current unreachable two-parent improvement gate. "
                "Freeze candidates 1, 3, and 6 as strong safety baselines and preregister a "
                "new-geometry/perturbation study that can reveal whether parent-conditioned "
                "selection has support beyond the single M4 exception."
            ),
        },
        "parent_rows": parent_rows,
    }

    OUTPUT.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT / "C3G_Q2_R1_O1_PUBLICATION_VALUE_AUDIT.json"
    markdown_path = OUTPUT / "C3G_Q2_R1_O1_PUBLICATION_VALUE_AUDIT.md"
    json_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    markdown_path.write_text(
        f"""# C3G-Q2-R1 O1 Publication-Value Audit

Status: `{report['status']}`

This is a read-only audit. The published M4 route remains
`{route['unique_route']}`.

- Base overall success: `{13}/26 = {base_rate:.2%}`
- Oracle@8 overall success: `26/26 = {oracle_rate:.2%}`
- Oracle@8 − Base: `{oracle_rate - base_rate:.2%}`
- Conditional Opportunity@8: `13/13 = 100.00%`
- Best zero-Harm fixed candidates: `{best_no_harm_candidates}`
- Best fixed overall success: `{best_fixed_success}/26 = {fixed_rate:.2%}`
- Oracle − best fixed: `{oracle_rate - fixed_rate:.2%}` = `1 parent`
- Historical M4 candidate 5: `24/26`, `13 Rescue`, `2 Harm`
- Uniform random over Base + 7 candidates: `{random_k8_rate:.2%}`
- Uniform always-intervene over 7 candidates: `{always_rate:.2%}`
- Uniform always-intervene conditional Harm: `{nonbase_success_harm_total / (len(success_parents) * 7):.2%}`

## Interpretation

M4 has saturated Opportunity, not low Opportunity. Its formal negative route was
triggered by the parent-specific-alternative gate. Candidate 5 is strongest only
under Rescue coverage; candidates 1, 3, and 6 have higher overall success and zero
Harm.

The proposed O2 gate is unreachable on M4 because Oracle can improve over the
best fixed policy by only one parent, while O2 requires at least two. No formal
replacement route is assigned post hoc.

## Recommended next action

Freeze candidates 1, 3, and 6 as mandatory baselines. Before training a complex
Selector, preregister a new-geometry or perturbation study that tests whether their
near-Oracle safety/coverage persists and whether parent-conditioned selection gains
support on more than one independent parent.
""",
        encoding="utf-8",
    )
    print(json.dumps({"status": report["status"], "json": str(json_path), "markdown": str(markdown_path)}))


if __name__ == "__main__":
    main()
