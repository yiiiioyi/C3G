#!/usr/bin/env python3
"""Independent, input-injected validator for the frozen S5/S6 route.

This module has no production-output default and imports no C3G aggregator.
It is safe to exercise only with caller-supplied synthetic bundles while S4 runs.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path


BOOTSTRAP_SEED = "C3G-P1-S2-PAIRED-BOOTSTRAP-20260726"


def exact_one_sided_mcnemar(rescue: int, harm: int) -> float:
    discordant = rescue + harm
    if discordant == 0:
        return 1.0
    return sum(math.comb(discordant, k) for k in range(rescue, discordant + 1)) / (
        2**discordant
    )


def wilson(successes: int, total: int) -> list[float]:
    if isinstance(successes, bool) or isinstance(total, bool) or total <= 0:
        raise ValueError("invalid Wilson inputs")
    z = 1.959963984540054
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total**2)) / denominator
    return [max(0.0, center - half), min(1.0, center + half)]


def bootstrap_difference(phase: list[int], c2: list[int], repeats: int = 10000) -> list[float]:
    if len(phase) != len(c2) or not phase:
        raise ValueError("paired parent vectors required")
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(phase)
    values = []
    for _ in range(repeats):
        indices = [rng.randrange(n) for _ in range(n)]
        values.append(sum(phase[i] - c2[i] for i in indices) / n)
    values.sort()
    return [values[int(0.025 * repeats)], values[int(0.975 * repeats) - 1]]


def validate_bundle(bundle: dict) -> dict:
    required = {"parents", "rows", "selector_lookup", "completion_exact", "infrastructure_failure"}
    if set(bundle) != required:
        raise ValueError("bundle schema must be exact")
    parents = bundle["parents"]
    rows = bundle["rows"]
    parent_ids = [p["parent_id"] for p in parents]
    if len(parent_ids) != len(set(parent_ids)):
        raise ValueError("duplicate parent")
    expected = {(p, c, r) for p in parent_ids for c in range(8) for r in range(3)}
    coordinates = [(x["parent_id"], x["candidate"], x["repeat"]) for x in rows]
    if set(coordinates) != expected or any(v != 1 for v in Counter(coordinates).values()):
        raise ValueError("formal coordinate set is not exact Nx8x3")

    repeat_values: dict[tuple[str, int], dict[int, bool]] = defaultdict(dict)
    action_hashes: dict[tuple[str, int, int], str] = {}
    for row in rows:
        if type(row["terminal_success"]) is not bool:
            raise ValueError("terminal_success must be bool")
        repeat_values[(row["parent_id"], row["candidate"])][row["repeat"]] = row[
            "terminal_success"
        ]
        action_hashes[(row["parent_id"], row["candidate"], row["repeat"])] = row[
            "action_hash"
        ]
    labels = {key: int(sum(values.values()) >= 2) for key, values in repeat_values.items()}
    parent_by_id = {p["parent_id"]: p for p in parents}
    phase_vector, c2_vector = [], []
    parent_report, rescue_cells = [], set()
    for parent_id in sorted(parent_ids):
        parent = parent_by_id[parent_id]
        key = f"{parent['perturbation_type']}|{parent['severity']}"
        selected = bundle["selector_lookup"].get(key)
        if selected not in range(8):
            raise ValueError("unsupported selector cell")
        phase, c2 = labels[(parent_id, selected)], labels[(parent_id, 2)]
        rescue, harm = int(phase == 1 and c2 == 0), int(phase == 0 and c2 == 1)
        cell = f"{key}|{parent['sign']}"
        if rescue:
            rescue_cells.add(cell)
        phase_vector.append(phase)
        c2_vector.append(c2)
        parent_report.append({"parent_id": parent_id, "phase": phase, "c2": c2, "rescue": rescue, "harm": harm, "cell": cell})

    rescue = sum(x["rescue"] for x in parent_report)
    harm = sum(x["harm"] for x in parent_report)
    scientific_checks = {
        "phase_strictly_exceeds_candidate2": sum(phase_vector) > sum(c2_vector),
        "relative_harm_zero": harm == 0,
        "net_rescue_at_least_one": rescue - harm >= 1,
        "rescue_in_at_least_two_sign_stratified_cells": len(rescue_cells) >= 2,
    }
    if not bundle["completion_exact"] or bundle["infrastructure_failure"]:
        route = "NO_SCIENTIFIC_ROUTE_INFRASTRUCTURE_OR_COMPLETION_BLOCK"
    elif all(scientific_checks.values()):
        route = "STRUCTURED_SELECTOR_V1_FROZEN_INDEPENDENT_VALIDATION_PENDING"
    else:
        route = "CANDIDATE_2_FIXED_SAFE_BASELINE_FROZEN_INDEPENDENT_VALIDATION_PENDING"

    unique_classes = []
    c2_c7_equal = []
    for parent_id in sorted(parent_ids):
        for repeat in range(3):
            hashes = [action_hashes[(parent_id, c, repeat)] for c in range(8)]
            unique_classes.append(len(set(hashes)))
            c2_c7_equal.append(hashes[2] == hashes[7])
    return {
        "parents": len(parents),
        "branches": len(rows),
        "statistical_unit": "parent",
        "phase_success": sum(phase_vector),
        "candidate2_success": sum(c2_vector),
        "rescue": rescue,
        "harm": harm,
        "net_rescue": rescue - harm,
        "rescue_cells": sorted(rescue_cells),
        "scientific_checks": scientific_checks,
        "exact_one_sided_mcnemar_p": exact_one_sided_mcnemar(rescue, harm),
        "rescue_wilson_95": wilson(rescue, len(parents)),
        "harm_wilson_95": wilson(harm, len(parents)),
        "paired_bootstrap_95": bootstrap_difference(phase_vector, c2_vector),
        "formal_k": 8,
        "realized_k_eff_min": min(unique_classes),
        "realized_k_eff_max": max(unique_classes),
        "c2_c7_equal_parent_repeats": sum(c2_c7_equal),
        "route": route,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    result = validate_bundle(json.loads(args.input.read_text()))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
