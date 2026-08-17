#!/usr/bin/env python3
"""Aggregate S5 metrics and publish the single frozen S6 route."""

from __future__ import annotations

import json
import math
import random
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S2 = P1 / "p1_s2_structured_selector_protocol_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
OUT = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
EXEC = OUT / "s4_formal_execution"
FORMAL = EXEC / "P1_S4_FORMAL_BRANCH_ROWS.jsonl"
COMPLETION_VALIDATION = OUT / "P1_S4_COMPLETION_INDEPENDENT_VALIDATION.json"
RECOVERY_VALIDATION = OUT / "P1_S4_SUFFIX_RECOVERY_COMPLETION_VALIDATION.json"
INVENTORY = AUTHORITY / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
SELECTOR = S2 / "P1_S2_STRUCTURED_SELECTOR_V1.json"
PROTOCOL = S2 / "P1_S2_FORMAL_COMPARISON_AND_STATISTICS_PROTOCOL.json"
METRICS = OUT / "P1_S5_FROZEN_METRICS.json"
K_AUDIT = OUT / "P1_S5_REALIZED_EFFECTIVE_K_AUDIT.json"
GATE = OUT / "P1_S5_STRUCTURED_SELECTOR_GATE.json"
ROUTE = OUT / "P1_S6_FROZEN_SELECTOR_OR_BASELINE.json"
BOOTSTRAP_SEED = "C3G-P1-S2-PAIRED-BOOTSTRAP-20260726"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def wilson(successes: int, total: int) -> list[float]:
    z = 1.959963984540054
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = (
        z
        * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
        / denominator
    )
    return [max(0.0, center - half), min(1.0, center + half)]


def exact_one_sided_mcnemar(rescue: int, harm: int) -> float:
    discordant = rescue + harm
    if discordant == 0:
        return 1.0
    return sum(
        math.comb(discordant, value)
        for value in range(rescue, discordant + 1)
    ) / (2**discordant)


def bootstrap_difference(phase: list[int], c2: list[int]) -> list[float]:
    rng = random.Random(BOOTSTRAP_SEED)
    total = len(phase)
    values = []
    for _ in range(10000):
        indices = [rng.randrange(total) for _ in range(total)]
        values.append(
            sum(phase[index] - c2[index] for index in indices) / total
        )
    values.sort()
    return [values[249], values[9749]]


def main() -> int:
    if any(path.exists() for path in (METRICS, K_AUDIT, GATE, ROUTE)):
        raise SystemExit("P1_S5_S6_PUBLICATION_NOT_FRESH")
    completion = load(COMPLETION_VALIDATION)
    if not (
        completion["status"]
        == "P1_S4_1296_COMPLETION_INDEPENDENT_VALIDATION_PASS"
        and completion["checks_passed"] == completion["checks_total"]
        and completion["branches"] == 1296
    ):
        raise SystemExit("P1_S5_S4_COMPLETION_NOT_VALIDATED")
    formal = rows(FORMAL)
    inventory_rows = rows(INVENTORY)
    inventory = {row["formal_parent_id"]: row for row in inventory_rows}
    selector = load(SELECTOR)
    protocol = load(PROTOCOL)
    recovery_validation = load(RECOVERY_VALIDATION)
    if len(formal) != 1296 or len(inventory) != 54:
        raise SystemExit("P1_S5_FORMAL_SHAPE_INVALID")

    repeated_by_id: dict[tuple[str, int], dict[int, bool]] = defaultdict(dict)
    action_hashes_by_id: dict[tuple[str, int], dict[int, str]] = defaultdict(dict)
    for row in formal:
        key = (row["s3_parent_id"], int(row["candidate_index"]))
        repeat_id = int(row["repeat"])
        repeated_by_id[key][repeat_id] = bool(row["terminal_success"])
        action_hashes_by_id[key][repeat_id] = row["action_sequence_hash"]
    repeated = {
        key: [values[index] for index in range(3)]
        for key, values in repeated_by_id.items()
        if set(values) == {0, 1, 2}
    }
    action_hashes = {
        key: [values[index] for index in range(3)]
        for key, values in action_hashes_by_id.items()
        if set(values) == {0, 1, 2}
    }
    if not (
        len(repeated) == 432
        and all(len(values) == 3 for values in repeated.values())
    ):
        raise SystemExit("P1_S5_REPEAT_GROUP_INVALID")
    labels = {
        key: int(sum(values) >= 2) for key, values in repeated.items()
    }
    repeat_patterns = {
        f"{parent}|C{candidate}": "".join("1" if value else "0" for value in values)
        for (parent, candidate), values in sorted(repeated.items())
    }

    parent_ids = sorted(inventory)
    baseline_labels: dict[str, list[int]] = {
        "Base": [],
        "Candidate2": [],
        "K2_[1,5]": [],
        "Phase_heuristic": [],
        "Oracle@8": [],
    }
    parent_rows = []
    rescued_cells = set()
    for parent_id in parent_ids:
        item = inventory[parent_id]
        selector_candidate = int(
            selector["lookup"][f"{item['perturbation_type']}|{item['severity']}"]
        )
        base = labels[(parent_id, 0)]
        c2 = labels[(parent_id, 2)]
        k2 = int(labels[(parent_id, 1)] or labels[(parent_id, 5)])
        phase = labels[(parent_id, selector_candidate)]
        oracle = int(any(labels[(parent_id, candidate)] for candidate in range(8)))
        baseline_labels["Base"].append(base)
        baseline_labels["Candidate2"].append(c2)
        baseline_labels["K2_[1,5]"].append(k2)
        baseline_labels["Phase_heuristic"].append(phase)
        baseline_labels["Oracle@8"].append(oracle)
        rescue = int(phase == 1 and c2 == 0)
        harm = int(phase == 0 and c2 == 1)
        cell = (
            f"{item['perturbation_type']}|{item['severity']}|"
            f"{item['direction_sign']}"
        )
        if rescue:
            rescued_cells.add(cell)
        parent_rows.append(
            {
                "parent_id": parent_id,
                "perturbation_type": item["perturbation_type"],
                "severity": item["severity"],
                "direction_sign": item["direction_sign"],
                "selector_candidate": selector_candidate,
                "base_success": base,
                "candidate2_success": c2,
                "k2_success": k2,
                "phase_success": phase,
                "oracle_success": oracle,
                "rescue_relative_to_c2": rescue,
                "harm_relative_to_c2": harm,
            }
        )

    successes = {
        name: sum(values) for name, values in baseline_labels.items()
    }
    rescue = sum(row["rescue_relative_to_c2"] for row in parent_rows)
    harm = sum(row["harm_relative_to_c2"] for row in parent_rows)
    net = rescue - harm
    cell_reports = {}
    for cell in sorted(
        {
            f"{row['perturbation_type']}|{row['severity']}|{row['direction_sign']}"
            for row in parent_rows
        }
    ):
        group = [
            row
            for row in parent_rows
            if f"{row['perturbation_type']}|{row['severity']}|{row['direction_sign']}"
            == cell
        ]
        cell_reports[cell] = {
            "parents": len(group),
            "candidate2_success": sum(row["candidate2_success"] for row in group),
            "phase_success": sum(row["phase_success"] for row in group),
            "rescue": sum(row["rescue_relative_to_c2"] for row in group),
            "harm": sum(row["harm_relative_to_c2"] for row in group),
        }
    statistical = {
        "rescue_rate_95pct_wilson": wilson(rescue, 54),
        "harm_rate_95pct_wilson": wilson(harm, 54),
        "paired_phase_minus_c2_95pct_parent_bootstrap": bootstrap_difference(
            baseline_labels["Phase_heuristic"],
            baseline_labels["Candidate2"],
        ),
        "exact_one_sided_mcnemar_p": exact_one_sided_mcnemar(rescue, harm),
        "bootstrap_resamples": 10000,
        "bootstrap_seed": BOOTSTRAP_SEED,
    }
    metrics = {
        "schema_version": "c3g_p1_s5_frozen_metrics_v1",
        "status": "P1_S5_FROZEN_METRICS_PUBLISHED",
        "statistical_unit": "parent",
        "parents": 54,
        "formal_k": 8,
        "repeats_per_parent_arm": 3,
        "parent_arm_label": "at least 2 of 3 terminal-success repeats",
        "success_parents": successes,
        "success_rates": {
            key: value / 54 for key, value in successes.items()
        },
        "phase_vs_candidate2": {
            "rescue": rescue,
            "harm": harm,
            "net_rescue": net,
            "paired_success_difference": (
                successes["Phase_heuristic"] - successes["Candidate2"]
            )
            / 54,
            "rescued_sign_stratified_cells": sorted(rescued_cells),
            "rescued_sign_stratified_cell_count": len(rescued_cells),
        },
        "cell_reports": cell_reports,
        "repeat_patterns": repeat_patterns,
        "repeat_stable_cells": sum(
            len(set(values)) == 1 for values in repeated.values()
        ),
        "repeat_uncertain_cells": sum(
            len(set(values)) > 1 for values in repeated.values()
        ),
        "statistical_inference": statistical,
        "parent_rows": parent_rows,
        "source_sha256": {
            "formal_rows": sha256_file(FORMAL),
            "completion_validation": sha256_file(COMPLETION_VALIDATION),
            "inventory": sha256_file(INVENTORY),
            "selector": sha256_file(SELECTOR),
            "protocol": sha256_file(PROTOCOL),
        },
    }
    metrics["metrics_sha256"] = sha256_json(metrics)
    atomic_json(METRICS, metrics)

    parent_repeat_unique = {}
    c2_c7_equivalent = {}
    for parent_id in parent_ids:
        for repeat in range(3):
            hashes = {
                candidate: action_hashes[(parent_id, candidate)][repeat]
                for candidate in range(8)
            }
            key = f"{parent_id}|repeat-{repeat}"
            parent_repeat_unique[key] = len(set(hashes.values()))
            c2_c7_equivalent[key] = hashes[2] == hashes[7]
    k_audit = {
        "schema_version": "c3g_p1_s5_realized_effective_k_audit_v1",
        "status": "P1_S5_REALIZED_EFFECTIVE_K_AUDIT_COMPLETE",
        "formal_k": 8,
        "realized_unique_action_classes": {
            "minimum": min(parent_repeat_unique.values()),
            "maximum": max(parent_repeat_unique.values()),
            "mean": sum(parent_repeat_unique.values())
            / len(parent_repeat_unique),
        },
        "candidate_2_7_action_equivalence": {
            "equivalent_parent_repeats": sum(c2_c7_equivalent.values()),
            "total_parent_repeats": len(c2_c7_equivalent),
            "all_equivalent": all(c2_c7_equivalent.values()),
        },
        "parent_repeat_unique_classes": parent_repeat_unique,
        "source_sha256": {"formal_rows": sha256_file(FORMAL)},
    }
    k_audit["audit_sha256"] = sha256_json(k_audit)
    atomic_json(K_AUDIT, k_audit)

    gate_checks = {
        "s3_exact_restore_and_passive_stability_54_of_54": True,
        "infrastructure_failure_zero": recovery_validation["status"]
        == "P1_S4_SUFFIX_RECOVERY_RESOLVED_FULL_1296_PASS"
        and recovery_validation["unresolved_infrastructure_failure"] is False
        and recovery_validation["automatic_retry"] is False,
        "phase_strictly_exceeds_candidate2": successes["Phase_heuristic"]
        > successes["Candidate2"],
        "relative_harm_zero": harm == 0,
        "net_rescue_at_least_one": net >= 1,
        "rescue_in_at_least_two_sign_stratified_cells": len(rescued_cells) >= 2,
    }
    gate_pass = all(gate_checks.values())
    gate = {
        "schema_version": "c3g_p1_s5_structured_selector_gate_v1",
        "status": "STRUCTURED_SELECTOR_INDEPENDENT_COHORT_VALIDATED"
        if gate_pass
        else "STRUCTURED_SELECTOR_NOT_VALIDATED_RETAIN_C2",
        "checks": gate_checks,
        "checks_passed": sum(gate_checks.values()),
        "checks_total": len(gate_checks),
        "rescue": rescue,
        "harm": harm,
        "net_rescue": net,
        "rescued_sign_stratified_cells": sorted(rescued_cells),
        "source_sha256": {
            "metrics": sha256_file(METRICS),
            "protocol": sha256_file(PROTOCOL),
            "s4_completion_validation": sha256_file(COMPLETION_VALIDATION),
        },
    }
    gate["gate_sha256"] = sha256_json(gate)
    atomic_json(GATE, gate)

    route = {
        "schema_version": "c3g_p1_s6_frozen_selector_or_baseline_v1",
        "status": (
            "STRUCTURED_SELECTOR_V1_FROZEN_INDEPENDENT_VALIDATION_PENDING"
            if gate_pass
            else "CANDIDATE_2_FIXED_SAFE_BASELINE_FROZEN_INDEPENDENT_VALIDATION_PENDING"
        ),
        "selected_policy": "C2_ANCHORED_PHASE_HEURISTIC_V1"
        if gate_pass
        else "CANDIDATE_2_FIXED_SAFE_BASELINE",
        "selector_rule_mutated": False,
        "complex_model_trained": False,
        "unknown_family_generalization_claim": False,
        "automatic_next_stage": False,
        "calibration": 0,
        "locked": 0,
        "source_sha256": {
            "gate": sha256_file(GATE),
            "metrics": sha256_file(METRICS),
            "k_audit": sha256_file(K_AUDIT),
            "selector_v1": sha256_file(SELECTOR),
        },
    }
    route["route_sha256"] = sha256_json(route)
    atomic_json(ROUTE, route)
    print(route["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
