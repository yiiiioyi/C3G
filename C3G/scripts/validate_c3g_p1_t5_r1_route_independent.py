#!/usr/bin/env python3
"""Independently recompute route metrics directly from stable branch outcomes."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_v3_k8_recovery_execution"
OUTPUT = P1 / "P1_T5_R1_ROUTE_INDEPENDENT_VALIDATION.json"


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()


def json_sha(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_R1_ROUTE_VALIDATION_NOT_FRESH")
    route_path = P1 / "P1_T5_R1_FROZEN_SCIENTIFIC_ROUTE.json"
    metrics_path = P1 / "P1_T5_R1_FROZEN_METRICS.json"
    route = json.loads(route_path.read_text())
    metrics = json.loads(metrics_path.read_text())
    inventory = [
        json.loads(line)
        for line in (
            P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
        ).read_text().splitlines()
        if line.strip()
    ]
    meta = {row["pilot_parent_id"]: row for row in inventory}
    grouped: dict[tuple[str, int], list[bool]] = defaultdict(list)
    for path in sorted((EXEC / "branches").rglob("branch_summary.json")):
        summary = json.loads(path.read_text())
        grouped[
            (summary["v3_parent_id"], int(summary["candidate_index"]))
        ].append(bool(summary["terminal_success"]))
    repeat_exact = all(
        len(values) == 3 and len(set(values)) == 1 for values in grouped.values()
    )
    success = {key: values[0] for key, values in grouped.items()}
    parents = sorted(meta)
    base = {parent: success[(parent, 0)] for parent in parents}
    oracle = {
        parent: any(success[(parent, candidate)] for candidate in range(8))
        for parent in parents
    }
    all_fail = {parent: not oracle[parent] for parent in parents}
    dependent = {
        parent: len({success[(parent, candidate)] for candidate in range(8)}) > 1
        for parent in parents
    }
    candidate_stats = {}
    for candidate in range(1, 8):
        candidate_stats[candidate] = {
            "success": sum(success[(parent, candidate)] for parent in parents),
            "harm": sum(
                base[parent] and not success[(parent, candidate)]
                for parent in parents
            ),
        }
    strongest = min(
        range(1, 8),
        key=lambda candidate: (
            -candidate_stats[candidate]["success"],
            candidate_stats[candidate]["harm"],
            candidate,
        ),
    )
    safe = [
        candidate
        for candidate in range(1, 8)
        if candidate_stats[candidate]["harm"] == 0
    ]
    strongest_safe = (
        min(safe, key=lambda candidate: (-candidate_stats[candidate]["success"], candidate))
        if safe
        else None
    )
    k2 = {
        parent: success[(parent, 1)] or success[(parent, 5)]
        for parent in parents
    }
    n = len(parents)
    oracle_count = sum(oracle.values())
    safe_gap = (
        100.0
        * (oracle_count - candidate_stats[strongest_safe]["success"])
        / n
        if strongest_safe is not None
        else 100.0
    )
    k2_gap = 100.0 * (oracle_count - sum(k2.values())) / n
    selected_harm = (
        0
        if safe_gap <= k2_gap and strongest_safe is not None
        else sum(base[parent] and not k2[parent] for parent in parents)
    )
    values = {
        "oracle_minus_base_pp": 100.0
        * (oracle_count - sum(base.values()))
        / n,
        "stable_all_fail_parents": sum(all_fail.values()),
        "stable_all_fail_perturbation_groups": len(
            {
                meta[parent]["perturbation_type"]
                for parent in parents
                if all_fail[parent]
            }
        ),
        "oracle_minus_strongest_fixed_pp": 100.0
        * (oracle_count - candidate_stats[strongest]["success"])
        / n,
        "stable_candidate_dependent_parents": sum(dependent.values()),
        "candidate_dependent_perturbation_groups": len(
            {
                meta[parent]["perturbation_type"]
                for parent in parents
                if dependent[parent]
            }
        ),
        "oracle_minus_k2_pp": k2_gap,
        "oracle_minus_strongest_safe_fixed_pp": safe_gap,
        "selected_baseline_stable_harm_parents": selected_harm,
    }
    if values["oracle_minus_base_pp"] < 8:
        recomputed = "P1_OPPORTUNITY_INSUFFICIENT"
    elif (
        values["stable_all_fail_parents"] >= 2
        and values["stable_all_fail_perturbation_groups"] >= 2
    ):
        recomputed = "P1_GENERATOR_EXPANSION_JUSTIFIED"
    elif (
        values["oracle_minus_strongest_fixed_pp"] >= 8
        and values["stable_candidate_dependent_parents"] >= 6
        and values["candidate_dependent_perturbation_groups"] >= 2
        and values["oracle_minus_k2_pp"] >= 5
    ):
        recomputed = "P1_PARENT_CONDITIONED_SELECTOR_JUSTIFIED"
    elif (
        min(
            values["oracle_minus_strongest_safe_fixed_pp"],
            values["oracle_minus_k2_pp"],
        )
        <= 5
        and values["selected_baseline_stable_harm_parents"] == 0
    ):
        recomputed = "P1_FIXED_OR_MINIMAL_PORTFOLIO_SUFFICIENT"
    else:
        recomputed = "P1_ROUTE_CRITERIA_NOT_MET_FAIL_CLOSED"
    checks = {
        "route_self_hash": route["route_sha256"]
        == json_sha(
            {key: value for key, value in route.items() if key != "route_sha256"}
        ),
        "coordinates_144_cells": len(grouped) == 144,
        "repeat_outcomes_stable": repeat_exact,
        "route_metrics_exact": values == metrics["route_metrics"]
        == route["route_metrics"],
        "route_recomputed_exact": recomputed == route["route"],
        "frozen_precedence_exact": route["frozen_precedence"]
        == json.loads((P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json").read_text())[
            "route_precedence"
        ],
        "no_manual_selection": route["manual_route_selection"] is False,
        "no_next_stage": route["next_stage_automatically_started"] is False,
    }
    payload = {
        "schema_version": "c3g_p1_t5_r1_route_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "published_route": route["route"],
        "recomputed_route": recomputed,
        "recomputed_route_metrics": values,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "source_sha256": {
            "route": file_sha(route_path),
            "metrics": file_sha(metrics_path),
        },
    }
    payload["validation_sha256"] = json_sha(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "PASS":
        raise SystemExit("P1_T5_R1_ROUTE_INDEPENDENT_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
