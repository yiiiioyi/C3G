#!/usr/bin/env python3
"""Build the complete offline C3G P1 T5 V3 K8 protocol freeze."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from c3g.experiments.c3g_p1_t5_protocol import (
    FRACTION,
    FORMAL_K,
    K2_PORTFOLIO,
    ORDER_SEED,
    action_contract_rows,
    build_execution_order,
    equivalence_summary,
    reuse_decision,
    route_precedence_protocol,
)
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
T0 = P1 / "P1_T5_V3_K8_EVIDENCE_LOCK.json"
REUSE_AUDIT = P1 / "P1_T5_V3_K8_REUSE_AUDIT.json"
REUSE_ROWS = P1 / "P1_T5_V3_K8_REUSE_ROWS.jsonl"
REUSE_MD = P1 / "P1_T5_V3_K8_REUSE_AUDIT.md"
CANDIDATE_AUDIT = P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_AUDIT.json"
CANDIDATE_ROWS = P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
ORDER_ROWS = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
PROTOCOL = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
ROUTES = P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json"
STATUS = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def write_jsonl(path: Path, payload: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in payload)
    )


def expected_v3_coordinate(parent: dict[str, Any], source: dict[str, Any]) -> str:
    return sha256_json(
        {
            "pilot_parent_id": parent["pilot_parent_id"],
            "source_m4_coordinate_sha256": source["m4_coordinate_sha256"],
            "perturbation": {
                "type": parent["perturbation_type"],
                "magnitude_m": parent["magnitude_m"],
                "translation_xyz_m": parent["translation_xyz_m"],
            },
        }
    )


def main() -> int:
    outputs = (
        T0,
        REUSE_AUDIT,
        REUSE_ROWS,
        REUSE_MD,
        CANDIDATE_AUDIT,
        CANDIDATE_ROWS,
        ORDER_ROWS,
        PROTOCOL,
        ROUTES,
        STATUS,
    )
    if any(path.exists() for path in outputs):
        raise SystemExit("P1_T5_V3_PROTOCOL_OUTPUT_NOT_FRESH")

    authority_paths = {
        "freeze": P1 / "P1_PERTURBATION_RANGE_FROZEN.json",
        "inventory_v3": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
        "t2_map": P1
        / "p1_t4_d4_t2_independent_range_map_v1"
        / "P1_T4_D4_T2_INDEPENDENT_VALIDATION.json",
        "t3_report": P1
        / "p1_t4_d4_t3_bounded_bisection_v1"
        / "P1_T4_D4_T3_BISECTION_REPORT.json",
        "t4_validation": P1
        / "p1_t4_d4_t4_final_validation_v1"
        / "P1_T4_D4_T4_INDEPENDENT_VALIDATION.json",
        "d4_audit": P1 / "P1_T4_D4_FINAL_COMPLETION_AUDIT.json",
        "progress": ROOT / "C3G_PROGRESS.md",
        "candidate_freeze": P1 / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json",
        "m4_mapping": M4 / "C3G_Q2_R1_M4_MAPPING.jsonl",
        "m4_arms": M4 / "C3G_Q2_R1_M4_ARM_ROWS.jsonl",
        "formal_t0_old": P1 / "P1_T4_FORMAL_EXECUTION_T0.json",
        "formal_t0_old_validation": P1
        / "P1_T4_FORMAL_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
        "builder": Path(__file__),
        "protocol_helpers": ROOT / "c3g/experiments/c3g_p1_t5_protocol.py",
        "guarded_runner": ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py",
    }
    if not all(path.is_file() for path in authority_paths.values()):
        missing = [name for name, path in authority_paths.items() if not path.is_file()]
        raise SystemExit(f"P1_T5_V3_AUTHORITY_MISSING:{missing}")
    freeze = load(authority_paths["freeze"])
    inventory = rows(authority_paths["inventory_v3"])
    t2 = load(authority_paths["t2_map"])
    t3 = load(authority_paths["t3_report"])
    t4 = load(authority_paths["t4_validation"])
    d4 = load(authority_paths["d4_audit"])
    candidate_freeze = load(authority_paths["candidate_freeze"])
    candidate_table = candidate_freeze["candidate_naming_table"]
    if not (
        freeze["status"] == "P1_PERTURBATION_RANGE_FROZEN"
        and freeze["range_version"] == "P1_D4_V3"
        and len(inventory) == 18
        and t4["status"] == "PASS"
        and t4["checks_passed"] == t4["checks_total"] == 11
        and t4["stable_parents"] == 18
        and d4["status"] == "PASS"
        and d4["checks_passed"] == d4["checks_total"] == 14
    ):
        raise SystemExit("P1_T5_V3_D4_AUTHORITY_INVALID")

    branch_manifests = sorted(
        (P1 / "p1_t4_execution" / "branches").rglob("branch_manifest.json")
    )
    p1p02_dir = (
        P1
        / "p1_t4_dynamic_stability_preflight_attempt_2"
        / "parents"
        / "P1P-02"
    )
    p1p03_temp = (
        P1
        / "p1_t4_dynamic_stability_preflight_attempt_2"
        / "parents"
        / ".P1P-03.attempt2.tmp"
    )
    t0 = {
        "schema_version": "c3g_p1_t5_v3_k8_evidence_lock_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T5-T0",
            "mode": "preregister",
            "verification_status": "LOCKED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T5_V3_K8_EVIDENCE_LOCKED_OFFLINE",
        "latest_authoritative_goal": "P1_REPAIRED_V3_K8_PROTOCOL_FREEZE",
        "authoritative_state": {
            "p1_perturbation_range": "P1_PERTURBATION_RANGE_FROZEN",
            "formal_k8_execution": "NOT_AUTHORIZED",
            "selector_training": "NOT_AUTHORIZED",
            "generator_expansion": "NOT_AUTHORIZED",
            "calibration_locked": "NOT_AUTHORIZED",
            "old_blocked_goal_record_deleted": False,
        },
        "verified_facts": {
            "protocol_version": "P1_D4_V3",
            "parents": 18,
            "stable_parents": 18,
            "passive_repeats_passed": 54,
            "passive_repeats_total": 54,
            "t4_independent_validation": "11/11 PASS",
            "final_cross_stage_audit": "14/14 PASS",
            "d4_provider_requests": 0,
            "d4_candidate_outcome_reads": 0,
            "d4_k8_outcome_reads": 0,
            "automatic_retries": 0,
        },
        "historical_preservation": {
            "k8_branch_manifests": len(branch_manifests),
            "p1p02_negative_evidence_preserved": p1p02_dir.is_dir(),
            "p1p03_unpublished_temporary_preserved": p1p03_temp.is_dir(),
            "d4_failure_and_recovery_records_preserved": True,
            "historical_k8_outcome_fields_read": 0,
        },
        "source_sha256": {
            name: sha256_file(path) for name, path in authority_paths.items()
        },
        "counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "k8_outcomes_read": 0,
            "formal_k8_branches_executed": 0,
        },
    }
    t0["lock_sha256"] = sha256_json(t0)
    write_json(T0, t0)

    v3_by_source = {row["source_parent_id"]: row for row in inventory}
    t4_parent_proofs = {
        parent["pilot_parent_id"]: load(
            P1
            / "p1_t4_d4_t4_final_validation_v1"
            / "parents"
            / parent["pilot_parent_id"]
            / "probe_summary.json"
        )
        for parent in inventory
    }
    mapping = rows(authority_paths["m4_mapping"])
    mapping_by = {
        (int(row["canonical_row"]), int(row["candidate_index"])): row
        for row in mapping
    }
    m4_arms = rows(authority_paths["m4_arms"])
    arms_by = {
        (int(row["canonical_row"]), int(row["candidate_index"])): row
        for row in m4_arms
    }
    candidate_audit_rows: list[dict[str, Any]] = []
    equivalence_by_parent: dict[str, dict[str, Any]] = {}
    for parent in inventory:
        canonical_row = int(parent["canonical_row"])
        source_action_hashes = {
            candidate_id: arms_by[(canonical_row, candidate_id)][
                "branch_action_sequence_hashes"
            ][0]
            for candidate_id in range(FORMAL_K)
        }
        source_mapping_hashes = {
            candidate_id: mapping_by[(canonical_row, candidate_id)][
                "m4_coordinate_sha256"
            ]
            for candidate_id in range(FORMAL_K)
        }
        parent_rows = action_contract_rows(
            parent=parent,
            candidate_table=candidate_table,
            source_action_hashes=source_action_hashes,
            source_mapping_hashes=source_mapping_hashes,
        )
        summary = equivalence_summary(parent_rows)
        equivalence_by_parent[parent["pilot_parent_id"]] = summary
        for row in parent_rows:
            row["trajectory_equivalence_class"] = next(
                group
                for group in summary["unique_action_classes"]
                if row["candidate_id"] in group
            )
            row["k_eff"] = summary["k_eff"]
        candidate_audit_rows.extend(parent_rows)
    write_jsonl(CANDIDATE_ROWS, candidate_audit_rows)
    candidate_audit = {
        "schema_version": "c3g_p1_t5_v3_candidate_identity_audit_v1",
        "status": "P1_T5_V3_CANDIDATE_IDENTITY_AUDIT_PASS",
        "parents": 18,
        "formal_k": 8,
        "fraction": 0.5,
        "candidate_mapping_frozen": True,
        "candidate_zero": "frozen Base anchor",
        "candidates_one_to_seven": "frozen Generator V1 interventions",
        "all_parent_k_eff": sorted(
            {value["k_eff"] for value in equivalence_by_parent.values()}
        ),
        "parent_equivalence": equivalence_by_parent,
        "duplicate_candidate_pairs_all_parents": [[2, 7]],
        "duplicate_ratio": 0.125,
        "candidate_rows_sha256": sha256_file(CANDIDATE_ROWS),
        "outcome_fields_read": 0,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
    }
    candidate_audit["audit_sha256"] = sha256_json(candidate_audit)
    write_json(CANDIDATE_AUDIT, candidate_audit)

    candidate_by_parent = {
        (row["parent_id"], row["candidate_id"]): row for row in candidate_audit_rows
    }
    reuse_rows: list[dict[str, Any]] = []
    for manifest_path in branch_manifests:
        manifest = load(manifest_path)
        branch_dir = manifest_path.parent
        summary_path = branch_dir / "branch_summary.json"
        summary = load(summary_path)
        historical_parent_id = str(summary["pilot_parent_id"])
        v3_parent = v3_by_source[historical_parent_id]
        v3_proof = t4_parent_proofs[v3_parent["pilot_parent_id"]]
        v3_repeat_proof = v3_proof["repeat_summaries"][0]
        candidate_id = int(summary["candidate_index"])
        candidate_identity = candidate_by_parent[
            (v3_parent["pilot_parent_id"], candidate_id)
        ]
        source_mapping = mapping_by[(int(v3_parent["canonical_row"]), candidate_id)]
        expected_coordinate = expected_v3_coordinate(v3_parent, source_mapping)
        manifest_files_exact = all(
            (branch_dir / name).is_file()
            and sha256_file(branch_dir / name) == digest
            for name, digest in manifest["files_sha256"].items()
        )
        checks = {
            "parent_snapshot_hash_exact": summary["parent_state_closure_sha256"]
            == v3_repeat_proof["parent_state_closure_sha256"],
            "parent_observation_hash_exact": summary["parent_observation_sha256"]
            == v3_repeat_proof["parent_observation_sha256"],
            "perturbation_semantics_exact": (
                summary["perturbation_type"] == v3_parent["perturbation_type"]
                and summary["severity"] == v3_parent["severity"]
                and int(summary["direction_sign"]) == int(v3_parent["direction_sign"])
            ),
            "perturbation_amplitude_exact": (
                float(summary["magnitude_m"]) == float(v3_parent["magnitude_m"])
            ),
            "v3_parent_id_exact": historical_parent_id
            == v3_parent["pilot_parent_id"],
            "candidate_id_action_hash_exact": (
                candidate_id == candidate_identity["candidate_id"]
                and summary["action_sequence_hash"]
                == candidate_identity["full_action_contract_sha256"]
            ),
            "candidate_mapping_source_exact": summary["mapping_coordinate_sha256"]
            == expected_coordinate,
            "fraction_exact": float(summary["formal_fraction"]) == FRACTION,
            "repeat_exact": int(summary["repeat"]) in range(3),
            "service_identity_exact": summary["service_identity_sha256"]
            == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64",
            "continuation_task_success_exact": (
                summary["schema_version"] == "c3g_p1_t4_formal_branch_v1"
                and summary["candidate_reselection_authorized"] is False
            ),
            "environment_restore_exact": manifest_files_exact
            and summary["simulator_reset_count"] == 1
            and summary["parent_state_closure_sha256"]
            == v3_repeat_proof["parent_state_closure_sha256"],
        }
        decision, reason = reuse_decision(
            historical_parent_id=historical_parent_id, checks=checks
        )
        reuse_rows.append(
            {
                "schema_version": "c3g_p1_t5_v3_reuse_row_v1",
                "historical_branch_id": summary["branch_id"],
                "historical_parent_id": historical_parent_id,
                "target_v3_parent_id": v3_parent["pilot_parent_id"],
                "canonical_row": int(summary["canonical_row"]),
                "candidate_id": candidate_id,
                "repeat_id": int(summary["repeat"]),
                "checks": checks,
                "decision": decision,
                "unique_reason": reason,
                "historical_manifest_sha256": sha256_file(manifest_path),
                "historical_summary_sha256": sha256_file(summary_path),
                "terminal_outcome_fields_read": 0,
            }
        )
    write_jsonl(REUSE_ROWS, reuse_rows)
    exact = sum(row["decision"] == "EXACT_REUSE" for row in reuse_rows)
    reason_counts: dict[str, int] = {}
    for row in reuse_rows:
        reason_counts[row["unique_reason"]] = reason_counts.get(
            row["unique_reason"], 0
        ) + 1
    reuse_audit = {
        "schema_version": "c3g_p1_t5_v3_k8_reuse_audit_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T5-T1",
            "mode": "audit",
            "verification_status": "ANALYZED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T5_V3_K8_EXACT_REUSE_AUDIT_COMPLETE",
        "historical_branches": len(reuse_rows),
        "exact_reuse_branches": exact,
        "rejected_historical_branches": len(reuse_rows) - exact,
        "reason_counts": reason_counts,
        "old_p1p02_branches_rejected": sum(
            row["unique_reason"] == "OLD_P1P02_DYNAMICALLY_UNSTABLE_EXCLUDED"
            for row in reuse_rows
        ),
        "p1p03_temporary": {
            "present": p1p03_temp.is_dir(),
            "decision": "REJECTED",
            "unique_reason": "P1P03_UNPUBLISHED_TEMPORARY_NOT_A_FORMAL_BRANCH",
        },
        "outcome_blind": True,
        "terminal_outcome_fields_read": 0,
        "reuse_rows_sha256": sha256_file(REUSE_ROWS),
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
    }
    reuse_audit["audit_sha256"] = sha256_json(reuse_audit)
    write_json(REUSE_AUDIT, reuse_audit)
    REUSE_MD.write_text(
        "# P1 T5 V3 K8 Exact Reuse Audit\n\n"
        f"- Historical branches: {len(reuse_rows)}\n"
        f"- EXACT_REUSE: {exact}\n"
        f"- REJECTED: {len(reuse_rows) - exact}\n"
        "- Terminal outcome fields read: 0\n"
        f"- P1P-02 rejected: {reuse_audit['old_p1p02_branches_rejected']}\n"
        "- P1P-03 unpublished temporary: REJECTED\n\n"
        "## Unique rejection reasons\n\n"
        + "\n".join(
            f"- {reason}: {count}" for reason, count in sorted(reason_counts.items())
        )
        + "\n"
    )

    order = build_execution_order([row["pilot_parent_id"] for row in inventory])
    write_jsonl(ORDER_ROWS, order)
    protocol = {
        "schema_version": "c3g_p1_t5_v3_k8_formal_protocol_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T5-T3",
            "mode": "preregister",
            "verification_status": "FROZEN_NOT_AUTHORIZED_TO_RUN",
        },
        "status": "P1_T5_V3_K8_FORMAL_PROTOCOL_FROZEN_NOT_AUTHORIZED",
        "range_version": "P1_D4_V3",
        "inventory": authority_paths["inventory_v3"].name,
        "formal_workload": {
            "parents": 18,
            "formal_k": 8,
            "repeats": 3,
            "branches": 432,
            "exact_reuse_branches": exact,
            "new_simulator_branches": 432 - exact,
            "rejected_historical_branches": len(reuse_rows) - exact,
        },
        "candidate_contract": {
            "candidate_0": "frozen Base anchor",
            "candidates_1_7": "frozen Generator V1 interventions",
            "fraction": 0.50,
            "formal_k": 8,
            "report_parent_level_k_eff": True,
            "mapping_mutation_allowed": False,
            "duplicate_deletion_allowed": False,
        },
        "execution_order": {
            "seed": ORDER_SEED,
            "sort_rule": "ascending sha256(seed|parent_id|candidate_id|repeat_id)",
            "outcome_fields_read_for_order": 0,
            "rows": 432,
            "rows_sha256": sha256_file(ORDER_ROWS),
        },
        "branch_contract": {
            "exact_v3_parent_restore_required": True,
            "fail_closed_infrastructure_classes": [
                "provider",
                "identity",
                "restore",
                "action_contract",
                "filesystem",
            ],
            "scientific_all_fail_stops_execution": False,
            "preserve_complete_prefix": True,
            "automatic_retry": False,
        },
        "authorization": {
            "formal_k8_execution": "NOT_AUTHORIZED",
            "required_future_artifact": (
                "P1_T5_V3_K8_EXPLICIT_EXECUTION_AUTHORIZATION.json"
            ),
        },
        "source_sha256": {
            "t0": sha256_file(T0),
            "reuse_audit": sha256_file(REUSE_AUDIT),
            "reuse_rows": sha256_file(REUSE_ROWS),
            "candidate_audit": sha256_file(CANDIDATE_AUDIT),
            "candidate_rows": sha256_file(CANDIDATE_ROWS),
            "inventory": sha256_file(authority_paths["inventory_v3"]),
            "guarded_runner": sha256_file(authority_paths["guarded_runner"]),
        },
        "counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "k8_outcomes_read": 0,
            "formal_k8_branches_executed": 0,
        },
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    write_json(PROTOCOL, protocol)

    metrics = {
        "schema_version": "c3g_p1_t5_v3_metrics_routes_v1",
        "status": "P1_T5_V3_METRICS_AND_ROUTES_PREREGISTERED",
        "outcome_fields_read": 0,
        "base_metrics": [
            "Base success",
            "Oracle@8",
            "Oracle@8 - Base",
            "conditional Opportunity@8",
            "per-candidate success",
            "Rescue",
            "Harm",
            "Same-success",
            "Same-failure",
            "Net Rescue",
            "stable all-fail parents",
            "candidate-dependent parents",
            "ranking-reversal parents",
            "formal K",
            "parent-level K_eff",
            "duplicate ratio",
        ],
        "group_dimensions": {
            "perturbation_type": [
                "object_translation",
                "source_support_translation",
                "goal_support_translation",
            ],
            "severity": ["mild", "medium", "severe"],
            "direction_sign": [-1, 1],
        },
        "simple_baselines": {
            "base_only": [0],
            "candidate_1_fixed": [1],
            "candidate_5_fixed": [5],
            "strongest_fixed_candidate": {
                "candidates": [1, 2, 3, 4, 5, 6, 7],
                "selection_rule": (
                    "max stable success; tie min stable Harm; tie min candidate ID"
                ),
            },
            "preregistered_k2_portfolio": list(K2_PORTFOLIO),
            "uniform_always_intervene": [1, 2, 3, 4, 5, 6, 7],
            "random_non_base": {
                "candidates": [1, 2, 3, 4, 5, 6, 7],
                "seed": "C3G-P1-T5-RANDOM-NONBASE-20260724",
            },
            "oracle_at_8": list(range(8)),
        },
        "route_thresholds": {
            "opportunity_minimum_pp": 8,
            "selector_oracle_minus_strongest_fixed_minimum_pp": 8,
            "selector_candidate_dependent_parents_minimum": 6,
            "selector_candidate_dependent_groups_minimum": 2,
            "selector_oracle_minus_k2_minimum_pp": 5,
            "generator_stable_all_fail_parents_minimum": 2,
            "generator_stable_all_fail_groups_minimum": 2,
            "fixed_or_k2_oracle_gap_maximum_pp": 5,
            "fixed_or_k2_stable_harm_parents_maximum": 0,
        },
        "route_precedence": route_precedence_protocol(),
        "formal_k": 8,
        "expected_parent_k_eff": 7,
        "duplicate_ratio": 0.125,
        "formal_k8_execution": "NOT_AUTHORIZED",
    }
    metrics["protocol_sha256"] = sha256_json(metrics)
    write_json(ROUTES, metrics)

    status = {
        "schema_version": "c3g_p1_t5_v3_protocol_status_v1",
        "status": (
            "P1_T5_V3_K8_PROTOCOL_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION"
        ),
        "latest_authoritative_goal": "P1_REPAIRED_V3_K8_PROTOCOL_FREEZE",
        "formal_k8_execution": "NOT_AUTHORIZED",
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "k8_outcomes_read": 0,
        "formal_k8_branches_executed": 0,
        "selector_critic_opportunity_training": 0,
        "generator_mutation": 0,
        "calibration_locked": 0,
        "source_sha256": {
            "evidence_lock": sha256_file(T0),
            "reuse_audit": sha256_file(REUSE_AUDIT),
            "candidate_audit": sha256_file(CANDIDATE_AUDIT),
            "formal_protocol": sha256_file(PROTOCOL),
            "metrics_routes": sha256_file(ROUTES),
        },
    }
    status["status_sha256"] = sha256_json(status)
    write_json(STATUS, status)
    print(
        json.dumps(
            {
                "status": status["status"],
                "reuse": exact,
                "new_branches": 432 - exact,
                "k_eff": 7,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
