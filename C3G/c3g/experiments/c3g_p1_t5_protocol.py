"""Pure offline helpers for C3G P1 T5 repaired-V3 K8 protocol freeze."""

from __future__ import annotations

import hashlib
from typing import Any, Mapping, Sequence

from c3g.utils.hashing import sha256_json


FORMAL_K = 8
REPEATS = 3
FRACTION = 0.50
ORDER_SEED = "C3G-P1-T5-V3-K8-ORDER-20260724"
K2_PORTFOLIO = (1, 5)
OUTCOME_KEYS = frozenset(
    {
        "terminal_success",
        "termination_reason",
        "failure_type",
        "maximum_reached_stage",
        "repeat_outcomes",
        "outcome",
        "success",
    }
)


def deterministic_order_key(
    parent_id: str, candidate_id: int, repeat_id: int, seed: str = ORDER_SEED
) -> str:
    payload = f"{seed}|{parent_id}|{candidate_id}|{repeat_id}".encode()
    return hashlib.sha256(payload).hexdigest()


def build_execution_order(parent_ids: Sequence[str]) -> list[dict[str, Any]]:
    rows = [
        {
            "parent_id": parent_id,
            "candidate_id": candidate_id,
            "repeat_id": repeat_id,
            "order_key_sha256": deterministic_order_key(
                parent_id, candidate_id, repeat_id
            ),
        }
        for parent_id in parent_ids
        for candidate_id in range(FORMAL_K)
        for repeat_id in range(REPEATS)
    ]
    rows.sort(key=lambda row: row["order_key_sha256"])
    for index, row in enumerate(rows):
        row["execution_index"] = index
        row["branch_id"] = (
            f"v3-{row['parent_id']}-candidate-{row['candidate_id']:02d}-"
            f"repeat-{row['repeat_id']}"
        )
    return rows


def action_contract_rows(
    *,
    parent: Mapping[str, Any],
    candidate_table: Sequence[Mapping[str, Any]],
    source_action_hashes: Mapping[int, str],
    source_mapping_hashes: Mapping[int, str],
) -> list[dict[str, Any]]:
    rows = []
    for candidate in candidate_table:
        candidate_id = int(candidate["candidate_index"])
        realized_class = str(candidate["realized_action_class"])
        full_hash = sha256_json(
            {
                "range_version": parent["range_version"],
                "parent_spec_sha256": parent["parent_spec_sha256"],
                "realized_action_class": realized_class,
                "source_action_sha256": source_action_hashes[candidate_id],
                "fraction": FRACTION,
            }
        )
        prefix_hash = sha256_json(
            {
                "full_action_contract_sha256": full_hash,
                "executed_fraction": FRACTION,
                "prefix_rule": "ceil(maximum_intervention_duration*0.50)",
            }
        )
        rows.append(
            {
                "parent_id": parent["pilot_parent_id"],
                "source_parent_id": parent["source_parent_id"],
                "canonical_row": int(parent["canonical_row"]),
                "candidate_id": candidate_id,
                "candidate_semantic_id": candidate["interpretable_name"],
                "descriptor_sha256": candidate["descriptor_sha256"],
                "source_descriptor_fingerprint": candidate[
                    "source_descriptor_fingerprint"
                ],
                "source_mapping_sha256": source_mapping_hashes[candidate_id],
                "source_action_sha256": source_action_hashes[candidate_id],
                "full_action_contract_sha256": full_hash,
                "executed_prefix_contract_sha256": prefix_hash,
                "formal_fraction": FRACTION,
                "realized_action_class": realized_class,
            }
        )
    return rows


def equivalence_summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    classes: dict[tuple[str, str], list[int]] = {}
    for row in rows:
        key = (
            str(row["full_action_contract_sha256"]),
            str(row["executed_prefix_contract_sha256"]),
        )
        classes.setdefault(key, []).append(int(row["candidate_id"]))
    groups = sorted((sorted(value) for value in classes.values()), key=lambda value: value[0])
    duplicates = [value for value in groups if len(value) > 1]
    return {
        "formal_k": FORMAL_K,
        "k_eff": len(groups),
        "unique_action_classes": groups,
        "duplicate_candidate_pairs": [
            [group[left], group[right]]
            for group in duplicates
            for left in range(len(group))
            for right in range(left + 1, len(group))
        ],
        "duplicate_ratio": (FORMAL_K - len(groups)) / FORMAL_K,
    }


def reuse_decision(
    *,
    historical_parent_id: str,
    checks: Mapping[str, bool],
) -> tuple[str, str]:
    if historical_parent_id == "P1P-02":
        return "REJECTED", "OLD_P1P02_DYNAMICALLY_UNSTABLE_EXCLUDED"
    precedence = (
        ("v3_parent_id_exact", "PARENT_ID_MISMATCH_V2_TO_V3"),
        ("parent_snapshot_hash_exact", "PARENT_SNAPSHOT_HASH_MISMATCH"),
        ("parent_observation_hash_exact", "PARENT_OBSERVATION_HASH_MISMATCH"),
        ("perturbation_semantics_exact", "PERTURBATION_SEMANTICS_MISMATCH"),
        ("perturbation_amplitude_exact", "PERTURBATION_AMPLITUDE_MISMATCH"),
        ("candidate_id_action_hash_exact", "CANDIDATE_ACTION_IDENTITY_MISMATCH"),
        ("candidate_mapping_source_exact", "CANDIDATE_MAPPING_SOURCE_MISMATCH"),
        ("fraction_exact", "EXECUTION_FRACTION_MISMATCH"),
        ("repeat_exact", "REPEAT_IDENTITY_MISMATCH"),
        ("service_identity_exact", "FROZEN_SERVICE_IDENTITY_MISMATCH"),
        ("continuation_task_success_exact", "CONTINUATION_OR_TASK_CONTRACT_MISMATCH"),
        ("environment_restore_exact", "ENVIRONMENT_OR_RESTORE_IDENTITY_MISMATCH"),
    )
    for key, reason in precedence:
        if not bool(checks.get(key, False)):
            return "REJECTED", reason
    return "EXACT_REUSE", "ALL_EXACT_IDENTITY_FIELDS_MATCH"


def route_precedence_protocol() -> list[dict[str, Any]]:
    return [
        {
            "precedence": 1,
            "route": "P1_OPPORTUNITY_INSUFFICIENT",
            "condition": "oracle_minus_base_pp < 8",
        },
        {
            "precedence": 2,
            "route": "P1_GENERATOR_EXPANSION_JUSTIFIED",
            "condition": (
                "stable_all_fail_parents >= 2 and "
                "stable_all_fail_perturbation_groups >= 2"
            ),
        },
        {
            "precedence": 3,
            "route": "P1_PARENT_CONDITIONED_SELECTOR_JUSTIFIED",
            "condition": (
                "oracle_minus_strongest_fixed_pp >= 8 and "
                "stable_candidate_dependent_parents >= 6 and "
                "candidate_dependent_perturbation_groups >= 2 and "
                "oracle_minus_k2_pp >= 5"
            ),
        },
        {
            "precedence": 4,
            "route": "P1_FIXED_OR_MINIMAL_PORTFOLIO_SUFFICIENT",
            "condition": (
                "min(oracle_minus_strongest_safe_fixed_pp,oracle_minus_k2_pp) "
                "<= 5 and selected_baseline_stable_harm_parents == 0"
            ),
        },
        {
            "precedence": 5,
            "route": "P1_ROUTE_CRITERIA_NOT_MET_FAIL_CLOSED",
            "condition": "no higher-precedence condition is satisfied",
        },
    ]


def select_route(metrics: Mapping[str, float | int]) -> str:
    if float(metrics["oracle_minus_base_pp"]) < 8:
        return "P1_OPPORTUNITY_INSUFFICIENT"
    if (
        int(metrics["stable_all_fail_parents"]) >= 2
        and int(metrics["stable_all_fail_perturbation_groups"]) >= 2
    ):
        return "P1_GENERATOR_EXPANSION_JUSTIFIED"
    if (
        float(metrics["oracle_minus_strongest_fixed_pp"]) >= 8
        and int(metrics["stable_candidate_dependent_parents"]) >= 6
        and int(metrics["candidate_dependent_perturbation_groups"]) >= 2
        and float(metrics["oracle_minus_k2_pp"]) >= 5
    ):
        return "P1_PARENT_CONDITIONED_SELECTOR_JUSTIFIED"
    if (
        min(
            float(metrics["oracle_minus_strongest_safe_fixed_pp"]),
            float(metrics["oracle_minus_k2_pp"]),
        )
        <= 5
        and int(metrics["selected_baseline_stable_harm_parents"]) == 0
    ):
        return "P1_FIXED_OR_MINIMAL_PORTFOLIO_SUFFICIENT"
    return "P1_ROUTE_CRITERIA_NOT_MET_FAIL_CLOSED"

