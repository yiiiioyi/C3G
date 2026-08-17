#!/usr/bin/env python3
"""Aggregate the preregistered P1-T5 metrics after validated R1 completion."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = P1 / "p1_t5_v3_k8_recovery_execution"
OUTPUT = P1 / "P1_T5_R1_FROZEN_METRICS.json"
RANDOM_SEED = "C3G-P1-T5-RANDOM-NONBASE-20260724"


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


def rate(count: int | float, denominator: int) -> float:
    return 100.0 * float(count) / denominator if denominator else 0.0


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_R1_FROZEN_METRICS_NOT_FRESH")
    completion_path = P1 / "P1_T5_R1_COMPLETION_INDEPENDENT_VALIDATION.json"
    realized_path = P1 / "P1_T5_R1_REALIZED_EQUIVALENCE_AND_KEFF_AUDIT.json"
    routes_path = P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json"
    completion = json.loads(completion_path.read_text())
    realized = json.loads(realized_path.read_text())
    preregistered = json.loads(routes_path.read_text())
    if (
        completion["status"] != "P1_T5_V3_K8_COMPLETION_VALIDATION_PASS"
        or realized["status"] != "P1_T5_R1_REALIZED_EQUIVALENCE_AUDIT_PASS"
        or preregistered["status"]
        != "P1_T5_V3_METRICS_AND_ROUTES_PREREGISTERED"
    ):
        raise SystemExit("P1_T5_R1_METRIC_AUTHORITY_FAIL")
    inventory = [
        json.loads(line)
        for line in (
            P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
        ).read_text().splitlines()
        if line.strip()
    ]
    parent_meta = {row["pilot_parent_id"]: row for row in inventory}
    summaries = [
        json.loads(path.read_text())
        for path in sorted((EXEC / "branches").rglob("branch_summary.json"))
    ]
    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for summary in summaries:
        grouped[
            (summary["v3_parent_id"], int(summary["candidate_index"]))
        ].append(summary)
    success = {
        key: bool(values[0]["terminal_success"]) for key, values in grouped.items()
    }
    parent_ids = sorted(parent_meta)
    n = len(parent_ids)
    base = {parent_id: success[(parent_id, 0)] for parent_id in parent_ids}
    oracle = {
        parent_id: any(success[(parent_id, candidate)] for candidate in range(8))
        for parent_id in parent_ids
    }
    all_fail = {
        parent_id: not oracle[parent_id] for parent_id in parent_ids
    }
    candidate_dependent = {
        parent_id: len(
            {success[(parent_id, candidate)] for candidate in range(8)}
        )
        > 1
        for parent_id in parent_ids
    }
    per_candidate = {}
    for candidate in range(8):
        rescue = sum(
            not base[parent_id] and success[(parent_id, candidate)]
            for parent_id in parent_ids
        )
        harm = sum(
            base[parent_id] and not success[(parent_id, candidate)]
            for parent_id in parent_ids
        )
        same_success = sum(
            base[parent_id] and success[(parent_id, candidate)]
            for parent_id in parent_ids
        )
        same_failure = sum(
            not base[parent_id] and not success[(parent_id, candidate)]
            for parent_id in parent_ids
        )
        successes = sum(success[(parent_id, candidate)] for parent_id in parent_ids)
        per_candidate[str(candidate)] = {
            "success_parents": successes,
            "success_rate_percent": rate(successes, n),
            "rescue_parents": rescue,
            "harm_parents": harm,
            "same_success_parents": same_success,
            "same_failure_parents": same_failure,
            "net_rescue_parents": rescue - harm,
        }
    strongest_fixed = min(
        range(1, 8),
        key=lambda candidate: (
            -per_candidate[str(candidate)]["success_parents"],
            per_candidate[str(candidate)]["harm_parents"],
            candidate,
        ),
    )
    safe_candidates = [
        candidate
        for candidate in range(1, 8)
        if per_candidate[str(candidate)]["harm_parents"] == 0
    ]
    strongest_safe = (
        min(
            safe_candidates,
            key=lambda candidate: (
                -per_candidate[str(candidate)]["success_parents"],
                candidate,
            ),
        )
        if safe_candidates
        else None
    )
    k2 = {
        parent_id: success[(parent_id, 1)] or success[(parent_id, 5)]
        for parent_id in parent_ids
    }
    random_choices = {
        parent_id: 1
        + (
            int(
                hashlib.sha256(
                    f"{RANDOM_SEED}|{parent_id}".encode()
                ).hexdigest(),
                16,
            )
            % 7
        )
        for parent_id in parent_ids
    }
    random_success = {
        parent_id: success[(parent_id, random_choices[parent_id])]
        for parent_id in parent_ids
    }
    oracle_successes = sum(oracle.values())
    base_successes = sum(base.values())
    k2_successes = sum(k2.values())
    strongest_successes = per_candidate[str(strongest_fixed)]["success_parents"]
    safe_successes = (
        per_candidate[str(strongest_safe)]["success_parents"]
        if strongest_safe is not None
        else 0
    )
    safe_gap = (
        rate(oracle_successes - safe_successes, n)
        if strongest_safe is not None
        else 100.0
    )
    k2_gap = rate(oracle_successes - k2_successes, n)
    selected_baseline = (
        "strongest_safe_fixed" if safe_gap <= k2_gap else "k2_[1,5]"
    )
    selected_harm = (
        per_candidate[str(strongest_safe)]["harm_parents"]
        if selected_baseline == "strongest_safe_fixed"
        and strongest_safe is not None
        else sum(base[parent_id] and not k2[parent_id] for parent_id in parent_ids)
    )
    global_ranking = sorted(
        range(1, 8),
        key=lambda candidate: (
            -per_candidate[str(candidate)]["success_parents"],
            per_candidate[str(candidate)]["harm_parents"],
            candidate,
        ),
    )
    rank_index = {candidate: index for index, candidate in enumerate(global_ranking)}
    ranking_reversal = {}
    for parent_id in parent_ids:
        successes = [
            candidate
            for candidate in range(1, 8)
            if success[(parent_id, candidate)]
        ]
        failures = [
            candidate
            for candidate in range(1, 8)
            if not success[(parent_id, candidate)]
        ]
        ranking_reversal[parent_id] = any(
            rank_index[failed] < rank_index[succeeded]
            for failed in failures
            for succeeded in successes
        )

    def subset_report(ids: list[str]) -> dict:
        denominator = len(ids)
        subset_base = sum(base[parent_id] for parent_id in ids)
        subset_oracle = sum(oracle[parent_id] for parent_id in ids)
        base_failures = [parent_id for parent_id in ids if not base[parent_id]]
        opportunity = sum(oracle[parent_id] for parent_id in base_failures)
        return {
            "parents": denominator,
            "base_success_rate_percent": rate(subset_base, denominator),
            "oracle_at_8_rate_percent": rate(subset_oracle, denominator),
            "oracle_minus_base_pp": rate(
                subset_oracle - subset_base, denominator
            ),
            "conditional_opportunity_at_8_percent": rate(
                opportunity, len(base_failures)
            ),
            "stable_all_fail_parents": sum(all_fail[parent_id] for parent_id in ids),
            "candidate_dependent_parents": sum(
                candidate_dependent[parent_id] for parent_id in ids
            ),
            "per_candidate_success_rate_percent": {
                str(candidate): rate(
                    sum(success[(parent_id, candidate)] for parent_id in ids),
                    denominator,
                )
                for candidate in range(8)
            },
        }

    group_reports = {
        "perturbation_type": {
            value: subset_report(
                [
                    parent_id
                    for parent_id in parent_ids
                    if parent_meta[parent_id]["perturbation_type"] == value
                ]
            )
            for value in [
                "object_translation",
                "source_support_translation",
                "goal_support_translation",
            ]
        },
        "severity": {
            value: subset_report(
                [
                    parent_id
                    for parent_id in parent_ids
                    if parent_meta[parent_id]["severity"] == value
                ]
            )
            for value in ["mild", "medium", "severe"]
        },
        "direction_sign": {
            str(value): subset_report(
                [
                    parent_id
                    for parent_id in parent_ids
                    if int(parent_meta[parent_id]["direction_sign"]) == value
                ]
            )
            for value in [-1, 1]
        },
    }
    base_fail_ids = [parent_id for parent_id in parent_ids if not base[parent_id]]
    route_metrics = {
        "oracle_minus_base_pp": rate(oracle_successes - base_successes, n),
        "stable_all_fail_parents": sum(all_fail.values()),
        "stable_all_fail_perturbation_groups": len(
            {
                parent_meta[parent_id]["perturbation_type"]
                for parent_id in parent_ids
                if all_fail[parent_id]
            }
        ),
        "oracle_minus_strongest_fixed_pp": rate(
            oracle_successes - strongest_successes, n
        ),
        "stable_candidate_dependent_parents": sum(candidate_dependent.values()),
        "candidate_dependent_perturbation_groups": len(
            {
                parent_meta[parent_id]["perturbation_type"]
                for parent_id in parent_ids
                if candidate_dependent[parent_id]
            }
        ),
        "oracle_minus_k2_pp": k2_gap,
        "oracle_minus_strongest_safe_fixed_pp": safe_gap,
        "selected_baseline_stable_harm_parents": selected_harm,
    }
    payload = {
        "schema_version": "c3g_p1_t5_r1_frozen_metrics_v1",
        "status": "P1_T5_R1_FROZEN_METRICS_COMPLETE",
        "parents": n,
        "formal_k": 8,
        "realized_k_eff": {
            "min": realized["realized_k_eff_min"],
            "max": realized["realized_k_eff_max"],
            "mean": realized["realized_k_eff_mean"],
        },
        "duplicate_ratio": realized["overall_duplicate_ratio"],
        "base_success": {
            "parents": base_successes,
            "rate_percent": rate(base_successes, n),
        },
        "oracle_at_8": {
            "parents": oracle_successes,
            "rate_percent": rate(oracle_successes, n),
        },
        "oracle_minus_base_pp": route_metrics["oracle_minus_base_pp"],
        "conditional_opportunity_at_8": {
            "eligible_base_failure_parents": len(base_fail_ids),
            "rescued_parents": sum(oracle[parent_id] for parent_id in base_fail_ids),
            "rate_percent": rate(
                sum(oracle[parent_id] for parent_id in base_fail_ids),
                len(base_fail_ids),
            ),
        },
        "per_candidate": per_candidate,
        "stable_all_fail_parent_ids": [
            parent_id for parent_id in parent_ids if all_fail[parent_id]
        ],
        "candidate_dependent_parent_ids": [
            parent_id for parent_id in parent_ids if candidate_dependent[parent_id]
        ],
        "ranking_reversal_definition": (
            "A globally higher-ranked non-Base candidate fails while a lower-ranked "
            "non-Base candidate succeeds for the same stable parent."
        ),
        "ranking_reversal_parent_ids": [
            parent_id for parent_id in parent_ids if ranking_reversal[parent_id]
        ],
        "group_reports": group_reports,
        "baselines": {
            "base_only": {
                "candidate": 0,
                "success_rate_percent": rate(base_successes, n),
            },
            "candidate_1": per_candidate["1"],
            "candidate_5": per_candidate["5"],
            "strongest_fixed": {
                "candidate": strongest_fixed,
                "success_rate_percent": rate(strongest_successes, n),
                "harm_parents": per_candidate[str(strongest_fixed)]["harm_parents"],
            },
            "strongest_safe_fixed": {
                "candidate": strongest_safe,
                "success_rate_percent": rate(safe_successes, n),
                "harm_parents": 0 if strongest_safe is not None else None,
            },
            "frozen_k2_[1,5]": {
                "candidates": [1, 5],
                "success_parents": k2_successes,
                "success_rate_percent": rate(k2_successes, n),
                "harm_parents": sum(
                    base[parent_id] and not k2[parent_id]
                    for parent_id in parent_ids
                ),
            },
            "uniform_always_intervene": {
                "candidates": list(range(1, 8)),
                "mean_arm_success_rate_percent": sum(
                    per_candidate[str(candidate)]["success_rate_percent"]
                    for candidate in range(1, 8)
                )
                / 7,
            },
            "random_non_base": {
                "seed": RANDOM_SEED,
                "choices": random_choices,
                "success_rate_percent": rate(sum(random_success.values()), n),
            },
            "oracle_at_8": {
                "candidates": list(range(8)),
                "success_rate_percent": rate(oracle_successes, n),
            },
        },
        "selected_fixed_or_k2_baseline": selected_baseline,
        "route_metrics": route_metrics,
        "frozen_thresholds": preregistered["route_thresholds"],
        "frozen_precedence": preregistered["route_precedence"],
        "historical_reuse": 0,
        "automatic_retry": 0,
        "training_mutation_calibration_locked": 0,
        "source_sha256": {
            "completion_validation": file_sha(completion_path),
            "realized_audit": file_sha(realized_path),
            "metrics_routes_protocol": file_sha(routes_path),
            "inventory": file_sha(
                P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
            ),
        },
    }
    payload["metrics_sha256"] = json_sha(payload)
    atomic_json(OUTPUT, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
