#!/usr/bin/env python3
"""Independent T5 validator; imports no builder, reuse auditor, or route code."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
from typing import Any

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T5_V3_K8_INDEPENDENT_VALIDATION.json"


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def order_key(parent_id: str, candidate_id: int, repeat_id: int) -> str:
    seed = "C3G-P1-T5-V3-K8-ORDER-20260724"
    return hashlib.sha256(
        f"{seed}|{parent_id}|{candidate_id}|{repeat_id}".encode()
    ).hexdigest()


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_V3_INDEPENDENT_VALIDATION_NOT_FRESH")
    paths = {
        "t0": P1 / "P1_T5_V3_K8_EVIDENCE_LOCK.json",
        "reuse_audit": P1 / "P1_T5_V3_K8_REUSE_AUDIT.json",
        "reuse_rows": P1 / "P1_T5_V3_K8_REUSE_ROWS.jsonl",
        "candidate_audit": P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_AUDIT.json",
        "candidate_rows": P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl",
        "order": P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl",
        "protocol": P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json",
        "routes": P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json",
        "status": P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json",
        "freeze": P1 / "P1_PERTURBATION_RANGE_FROZEN.json",
        "inventory": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
        "t4_validation": P1
        / "p1_t4_d4_t4_final_validation_v1"
        / "P1_T4_D4_T4_INDEPENDENT_VALIDATION.json",
        "d4_audit": P1 / "P1_T4_D4_FINAL_COMPLETION_AUDIT.json",
        "candidate_freeze": P1 / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json",
        "m4_arms": ROOT
        / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
        / "C3G_Q2_R1_M4_ARM_ROWS.jsonl",
        "m4_mapping": ROOT
        / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
        / "C3G_Q2_R1_M4_MAPPING.jsonl",
        "guarded_runner": ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py",
        "attempt1_failure": P1 / "P1_T5_V3_BUILD_ATTEMPT1_FAILURE_LOCK.json",
    }
    t0 = load(paths["t0"])
    reuse_audit = load(paths["reuse_audit"])
    reuse = rows(paths["reuse_rows"])
    candidate_audit = load(paths["candidate_audit"])
    candidate_rows = rows(paths["candidate_rows"])
    execution_order = rows(paths["order"])
    protocol = load(paths["protocol"])
    routes = load(paths["routes"])
    status = load(paths["status"])
    freeze = load(paths["freeze"])
    inventory = rows(paths["inventory"])
    t4 = load(paths["t4_validation"])
    d4 = load(paths["d4_audit"])
    candidate_freeze = load(paths["candidate_freeze"])["candidate_naming_table"]
    arms = rows(paths["m4_arms"])
    mapping = rows(paths["m4_mapping"])
    attempt1 = load(paths["attempt1_failure"])

    manifest_paths = sorted(
        (P1 / "p1_t4_execution" / "branches").rglob("branch_manifest.json")
    )
    historical_ids = {
        load(path.parent / "branch_summary.json")["branch_id"] for path in manifest_paths
    }
    reuse_ids = {row["historical_branch_id"] for row in reuse}
    reuse_decisions_exact = (
        len(reuse) == len(reuse_ids) == 72
        and reuse_ids == historical_ids
        and all(row["decision"] == "REJECTED" for row in reuse)
        and all(row["terminal_outcome_fields_read"] == 0 for row in reuse)
        and all(
            len(row["unique_reason"]) > 0 and isinstance(row["checks"], dict)
            for row in reuse
        )
    )
    reason_counts: dict[str, int] = {}
    for row in reuse:
        reason_counts[row["unique_reason"]] = reason_counts.get(
            row["unique_reason"], 0
        ) + 1
    rejection_reasons_exact = reason_counts == {
        "OLD_P1P02_DYNAMICALLY_UNSTABLE_EXCLUDED": 24,
        "PARENT_ID_MISMATCH_V2_TO_V3": 48,
    }
    manifests_untampered = all(
        all(
            (path.parent / name).is_file()
            and sha256_file(path.parent / name) == digest
            for name, digest in load(path)["files_sha256"].items()
        )
        for path in manifest_paths
    )

    candidate_by_parent: dict[str, list[dict[str, Any]]] = {}
    for row in candidate_rows:
        candidate_by_parent.setdefault(row["parent_id"], []).append(row)
    arms_by = {
        (int(row["canonical_row"]), int(row["candidate_index"])): row for row in arms
    }
    mapping_by = {
        (int(row["canonical_row"]), int(row["candidate_index"])): row
        for row in mapping
    }
    candidate_table = {int(row["candidate_index"]): row for row in candidate_freeze}
    action_contracts_exact = True
    equivalence_exact = True
    for parent in inventory:
        parent_rows = sorted(
            candidate_by_parent[parent["pilot_parent_id"]],
            key=lambda row: int(row["candidate_id"]),
        )
        action_contracts_exact &= len(parent_rows) == 8
        classes: dict[tuple[str, str], list[int]] = {}
        for row in parent_rows:
            candidate_id = int(row["candidate_id"])
            source_action = arms_by[(int(parent["canonical_row"]), candidate_id)][
                "branch_action_sequence_hashes"
            ][0]
            expected_full = sha256_json(
                {
                    "range_version": parent["range_version"],
                    "parent_spec_sha256": parent["parent_spec_sha256"],
                    "realized_action_class": candidate_table[candidate_id][
                        "realized_action_class"
                    ],
                    "source_action_sha256": source_action,
                    "fraction": 0.5,
                }
            )
            expected_prefix = sha256_json(
                {
                    "full_action_contract_sha256": expected_full,
                    "executed_fraction": 0.5,
                    "prefix_rule": "ceil(maximum_intervention_duration*0.50)",
                }
            )
            action_contracts_exact &= (
                row["full_action_contract_sha256"] == expected_full
                and row["executed_prefix_contract_sha256"] == expected_prefix
                and row["source_mapping_sha256"]
                == mapping_by[(int(parent["canonical_row"]), candidate_id)][
                    "m4_coordinate_sha256"
                ]
                and row["formal_fraction"] == 0.5
            )
            classes.setdefault((expected_full, expected_prefix), []).append(candidate_id)
        groups = sorted(
            (sorted(value) for value in classes.values()), key=lambda value: value[0]
        )
        equivalence_exact &= (
            len(groups) == 7
            and [2, 7] in groups
            and sum(len(group) > 1 for group in groups) == 1
            and all(row["k_eff"] == 7 for row in parent_rows)
        )

    expected_order = sorted(
        (
            order_key(parent_id, candidate_id, repeat_id),
            parent_id,
            candidate_id,
            repeat_id,
        )
        for parent_id in [row["pilot_parent_id"] for row in inventory]
        for candidate_id in range(8)
        for repeat_id in range(3)
    )
    order_exact = len(execution_order) == 432 and all(
        row["execution_index"] == index
        and row["order_key_sha256"] == expected[0]
        and row["parent_id"] == expected[1]
        and row["candidate_id"] == expected[2]
        and row["repeat_id"] == expected[3]
        for index, (row, expected) in enumerate(zip(execution_order, expected_order))
    )
    runner_tree = ast.parse(paths["guarded_runner"].read_text())
    top_imports = {
        node.module or ""
        for node in runner_tree.body
        if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in runner_tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    heavy_imports_below_guard = not any(
        name.startswith("c3g.experiments.f6_r2_execution")
        or name.startswith("c3g.policy.service_preflight")
        for name in top_imports
    )

    route_names = [row["route"] for row in routes["route_precedence"]]
    metric_contract_exact = (
        routes["outcome_fields_read"] == 0
        and routes["formal_k"] == 8
        and routes["expected_parent_k_eff"] == 7
        and routes["simple_baselines"]["preregistered_k2_portfolio"] == [1, 5]
        and route_names
        == [
            "P1_OPPORTUNITY_INSUFFICIENT",
            "P1_GENERATOR_EXPANSION_JUSTIFIED",
            "P1_PARENT_CONDITIONED_SELECTOR_JUSTIFIED",
            "P1_FIXED_OR_MINIMAL_PORTFOLIO_SUFFICIENT",
            "P1_ROUTE_CRITERIA_NOT_MET_FAIL_CLOSED",
        ]
        and len(routes["base_metrics"]) == 16
    )
    checks = {
        "all_required_artifacts_present": all(path.is_file() for path in paths.values()),
        "d4_authority_exact": freeze["range_version"] == "P1_D4_V3"
        and freeze["status"] == "P1_PERTURBATION_RANGE_FROZEN"
        and len(inventory) == 18
        and t4["checks_passed"] == t4["checks_total"] == 11
        and t4["stable_parents"] == 18
        and d4["checks_passed"] == d4["checks_total"] == 14,
        "t0_self_hash": sha256_json(
            {key: value for key, value in t0.items() if key != "lock_sha256"}
        )
        == t0["lock_sha256"],
        "latest_state_not_authorized": t0["latest_authoritative_goal"]
        == "P1_REPAIRED_V3_K8_PROTOCOL_FREEZE"
        and t0["authoritative_state"]["formal_k8_execution"] == "NOT_AUTHORIZED"
        and not t0["authoritative_state"]["old_blocked_goal_record_deleted"],
        "historical_72_manifests_untampered": len(manifest_paths) == 72
        and manifests_untampered,
        "reuse_72_outcome_blind": reuse_decisions_exact,
        "reuse_reasons_and_exclusions": rejection_reasons_exact
        and reuse_audit["p1p03_temporary"]["decision"] == "REJECTED"
        and reuse_audit["old_p1p02_branches_rejected"] == 24,
        "candidate_18x8_contract_hashes": len(candidate_rows) == 144
        and action_contracts_exact,
        "effective_k_and_duplicate_pair": equivalence_exact
        and candidate_audit["all_parent_k_eff"] == [7]
        and candidate_audit["duplicate_candidate_pairs_all_parents"] == [[2, 7]]
        and candidate_audit["duplicate_ratio"] == 0.125,
        "outcome_blind_order_432": order_exact
        and protocol["execution_order"]["outcome_fields_read_for_order"] == 0,
        "workload_and_reuse_accounting": protocol["formal_workload"]
        == {
            "parents": 18,
            "formal_k": 8,
            "repeats": 3,
            "branches": 432,
            "exact_reuse_branches": 0,
            "new_simulator_branches": 432,
            "rejected_historical_branches": 72,
        },
        "guarded_runner_no_authorization": not (
            P1 / "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION.json"
        ).exists()
        and not (P1 / "p1_t5_v3_k8_execution").exists()
        and heavy_imports_below_guard,
        "metrics_routes_preregistered": metric_contract_exact,
        "attempt1_failure_preserved": attempt1["status"]
        == "P1_T5_V3_OFFLINE_BUILD_ATTEMPT1_FAILED_PRE_REUSE_AUDIT"
        and attempt1["counters"]["env_steps"] == 0,
        "zero_execution_and_outcome_use": all(
            value == 0
            for value in (
                status["simulator_resets"],
                status["env_steps"],
                status["provider_requests"],
                status["k8_outcomes_read"],
                status["formal_k8_branches_executed"],
                status["selector_critic_opportunity_training"],
                status["generator_mutation"],
                status["calibration_locked"],
            )
        ),
        "only_allowed_final_status": status["status"]
        == "P1_T5_V3_K8_PROTOCOL_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION",
    }
    passed = sum(checks.values())
    validation = {
        "schema_version": "c3g_p1_t5_v3_k8_independent_validation_v2",
        "material_passport": {
            "experiment_id": "C3G-P1-T5-T5-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "published_status": (
            status["status"] if passed == len(checks) else None
        ),
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "exact_reuse_branches": 0,
        "new_simulator_branches": 432,
        "rejected_historical_branches": 72,
        "formal_k": 8,
        "parent_k_eff": 7,
        "duplicate_pair": [2, 7],
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "k8_outcomes_read": 0,
        "formal_k8_branches_executed": 0,
        "source_sha256": {name: sha256_file(path) for name, path in paths.items()},
    }
    validation["validation_sha256"] = sha256_json(validation)
    OUTPUT.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": validation["status"],
                "checks": f"{passed}/{len(checks)}",
                "published_status": validation["published_status"],
            }
        )
    )
    return 0 if validation["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
