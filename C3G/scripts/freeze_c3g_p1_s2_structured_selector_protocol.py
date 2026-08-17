#!/usr/bin/env python3
"""Freeze Selector V1 and register an outcome-blind independent S2 cohort."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S1 = P1 / "p1_s0_s1_selector_diagnostic_v1"
OUT = P1 / "p1_s2_structured_selector_protocol_v1"

S1_LOCK = OUT / "P1_S2_S1_EVIDENCE_LOCK.json"
SELECTOR = OUT / "P1_S2_STRUCTURED_SELECTOR_V1.json"
PARENTS = OUT / "P1_S2_OUTCOME_BLIND_PARENT_REGISTRATION.jsonl"
RESERVES = OUT / "P1_S2_OUTCOME_BLIND_RESERVE_REGISTRATION.jsonl"
COHORT = OUT / "P1_S2_INDEPENDENT_COHORT_PROTOCOL.json"
FORMAL = OUT / "P1_S2_FORMAL_COMPARISON_AND_STATISTICS_PROTOCOL.json"
STATUS = OUT / "P1_S2_PROTOCOL_STATUS.json"

S1_FILES = {
    "protocol": S1 / "P1_S0_S1_SELECTOR_DIAGNOSTIC_PROTOCOL.json",
    "dataset_manifest": S1 / "P1_S1_SELECTOR_DATASET_MANIFEST.json",
    "dataset_validation": S1
    / "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION.json",
    "diagnostic_report": S1 / "P1_S1_DIAGNOSTIC_FEASIBILITY_REPORT.json",
    "diagnostic_validation": S1
    / "P1_S1_DIAGNOSTIC_INDEPENDENT_VALIDATION.json",
    "diagnostic_status": S1 / "P1_S1_SELECTOR_DIAGNOSTIC_STATUS.json",
}
R6_INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
GEOMETRY_SPLIT = (
    ROOT / "outputs/f6_r1_task5_geometry_expansion/preregistered_split.json"
)
GEOMETRY_BINS = (
    ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_bin_assignments.jsonl"
)

FAMILIES = [
    "object_translation",
    "source_support_translation",
    "goal_support_translation",
]
SEVERITIES = ["mild", "medium", "severe"]
SIGNS = [-1, 1]
MAGNITUDES = {
    "object_translation": {
        "mild": 0.0024609375,
        "medium": 0.00328125,
        "severe": 0.00625,
    },
    "source_support_translation": {
        "mild": 0.01,
        "medium": 0.02,
        "severe": 0.03,
    },
    "goal_support_translation": {
        "mild": 0.01,
        "medium": 0.02,
        "severe": 0.03,
    },
}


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


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def seed_for(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big") & 0x7FFFFFFF


def main() -> int:
    if OUT.exists():
        raise SystemExit("P1_S2_OUTPUT_NOT_FRESH")
    OUT.mkdir()
    if any(not path.is_file() for path in (*S1_FILES.values(), R6_INVENTORY, GEOMETRY_SPLIT, GEOMETRY_BINS)):
        raise SystemExit("P1_S2_AUTHORITY_MISSING")

    report = load(S1_FILES["diagnostic_report"])
    validation = load(S1_FILES["diagnostic_validation"])
    status = load(S1_FILES["diagnostic_status"])
    lopo = report["grouped_oof"]["LOPO"]
    checks = {
        "s1_final_status_exact": status["status"]
        == "SELECTOR_DIAGNOSTIC_FEASIBLE_NEW_COHORT_AUTHORIZED_NOT_RUN",
        "s1_parents_18": load(S1_FILES["dataset_manifest"])["counts"]["parents"]
        == 18,
        "candidate_2_16_of_18": report["baselines"]["Candidate_2"][
            "success_parents"
        ]
        == 16,
        "phase_heuristic_18_of_18_harm_zero": lopo["phase_heuristic"][
            "success_parents"
        ]
        == 18
        and lopo["phase_heuristic"]["harm_relative_to_c2"] == 0,
        "four_parametric_models_fail_gate": all(
            not report["gate_by_model"][name]["pass"]
            for name in (
                "ridge_pairwise",
                "logistic_pairwise",
                "shared_mlp",
                "linear_listwise",
            )
        ),
        "leave_sign_out_18_of_18_harm_zero": report["grouped_oof"][
            "leave_sign_out"
        ]["phase_heuristic"]["success_parents"]
        == 18
        and report["grouped_oof"]["leave_sign_out"]["phase_heuristic"][
            "harm_relative_to_c2"
        ]
        == 0,
        "leave_family_out_16_of_18": report["grouped_oof"][
            "leave_perturbation_family_out"
        ]["phase_heuristic"]["success_parents"]
        == 16,
        "independent_validation_pass": validation["status"]
        == "P1_S1_DIAGNOSTIC_INDEPENDENT_VALIDATION_PASS"
        and validation["checks_passed"] == validation["checks_total"],
        "new_cohort_not_run": status["new_selector_cohort_run"] is False,
    }
    s1_lock = {
        "schema_version": "c3g_p1_s2_s1_evidence_lock_v1",
        "status": "P1_S2_S1_EVIDENCE_LOCK_PASS"
        if all(checks.values())
        else "P1_S2_S1_EVIDENCE_LOCK_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "locked_findings": {
            "parents": 18,
            "candidate_2_success": "16/18",
            "phase_heuristic_LOPO": "18/18",
            "phase_heuristic_LOPO_harm": 0,
            "parametric_model_gate_passes": 0,
            "leave_sign_out": "18/18",
            "leave_family_out": "16/18",
        },
        "source_sha256": {
            name: sha256_file(path) for name, path in sorted(S1_FILES.items())
        },
    }
    s1_lock["lock_sha256"] = sha256_json(s1_lock)
    atomic_json(S1_LOCK, s1_lock)
    if not all(checks.values()):
        raise SystemExit(s1_lock["status"])

    selector = {
        "schema_version": "c3g_p1_s2_structured_selector_v1",
        "status": "P1_S2_STRUCTURED_SELECTOR_V1_FROZEN",
        "selector_name": "C2_ANCHORED_PHASE_HEURISTIC_V1",
        "default_candidate": 2,
        "candidate_2_7_training_equivalence": [2, 7],
        "formal_action_for_C2_7_class": 2,
        "conditioning_keys": ["perturbation_type", "severity"],
        "direction_sign_is_lookup_key": False,
        "lookup": {
            "object_translation|mild": 2,
            "object_translation|medium": 1,
            "object_translation|severe": 2,
            "source_support_translation|mild": 2,
            "source_support_translation|medium": 2,
            "source_support_translation|severe": 2,
            "goal_support_translation|mild": 2,
            "goal_support_translation|medium": 2,
            "goal_support_translation|severe": 2,
        },
        "switch_rule": (
            "A supported training cell switches away from Candidate 2 only if "
            "S1 contains positive C2-relative residual and zero C2-relative Harm; "
            "ties use the frozen lowest Candidate-ID rule."
        ),
        "only_switched_cell": "object_translation|medium",
        "only_switched_candidate": 1,
        "supported_family_unknown_severity": {
            "action": "RETURN_C2",
            "generalization_claim": False,
        },
        "unknown_family": {
            "action": "ABSTAIN",
            "generalization_claim": False,
        },
        "outcome_after_freeze_modification_allowed": False,
        "complex_model_training_allowed": False,
        "source_sha256": {
            "s1_evidence_lock": sha256_file(S1_LOCK),
            "s1_protocol": sha256_file(S1_FILES["protocol"]),
            "s1_report": sha256_file(S1_FILES["diagnostic_report"]),
            "s1_validation": sha256_file(S1_FILES["diagnostic_validation"]),
        },
    }
    selector["selector_sha256"] = sha256_json(selector)
    atomic_json(SELECTOR, selector)

    # Register 3 new init slots per family x severity x sign cell (54 total).
    # Seeds are frozen without touching the simulator or reading any R6 outcome.
    parent_rows = []
    reserve_rows = []
    parent_index = 0
    for family in FAMILIES:
        for severity in SEVERITIES:
            for sign in SIGNS:
                cell = f"{family}|{severity}|{sign:+d}"
                for replicate in range(3):
                    token = f"C3G-P1-S2-V1|PRIMARY|{cell}|{replicate}"
                    parent_rows.append(
                        {
                            "schema_version": "c3g_p1_s2_parent_registration_v1",
                            "registered_parent_id": f"P1S2P-{parent_index:03d}",
                            "cohort_cell": cell,
                            "perturbation_type": family,
                            "severity": severity,
                            "direction_sign": sign,
                            "cell_replicate": replicate,
                            "reset_seed": seed_for(token),
                            "reset_seed_derivation_sha256": hashlib.sha256(
                                token.encode()
                            ).hexdigest(),
                            "magnitude_m": MAGNITUDES[family][severity],
                            "direction_rule": (
                                "signed lateral unit vector to source_to_goal XY axis"
                            ),
                            "registration_state": (
                                "REGISTERED_PENDING_EXACT_RESTORE_AND_PASSIVE_STABILITY"
                            ),
                            "must_be_new_vs_r6_geometry": True,
                            "must_be_unique_within_s2": True,
                            "exact_restore_gate": "PENDING_NOT_RUN",
                            "passive_stability_gate": "PENDING_NOT_RUN",
                            "candidate_outcome_fields_read_for_registration": 0,
                            "r6_outcome_fields_read_for_registration": 0,
                            "calibration_or_locked_source_allowed": False,
                        }
                    )
                    parent_index += 1
                for reserve_index in range(2):
                    token = f"C3G-P1-S2-V1|RESERVE|{cell}|{reserve_index}"
                    reserve_rows.append(
                        {
                            "schema_version": "c3g_p1_s2_reserve_registration_v1",
                            "cohort_cell": cell,
                            "reserve_rank": reserve_index,
                            "reset_seed": seed_for(token),
                            "reset_seed_derivation_sha256": hashlib.sha256(
                                token.encode()
                            ).hexdigest(),
                            "replacement_authority": (
                                "only invalid restore, duplicate geometry, workspace "
                                "precheck, or passive physical instability; never outcome"
                            ),
                            "candidate_outcome_fields_read_for_replacement": 0,
                        }
                    )
    if len({row["reset_seed"] for row in parent_rows + reserve_rows}) != 90:
        raise SystemExit("P1_S2_SEED_COLLISION")
    atomic_jsonl(PARENTS, parent_rows)
    atomic_jsonl(RESERVES, reserve_rows)

    existing_geometry = rows(GEOMETRY_BINS)
    r6_rows = rows(R6_INVENTORY)
    used_r6_rows = {row["canonical_row"] for row in r6_rows}
    unused_discovery = [
        row
        for row in existing_geometry
        if row["split"] == "discovery"
        and row["canonical_row"] not in used_r6_rows
    ]
    cohort = {
        "schema_version": "c3g_p1_s2_independent_cohort_protocol_v1",
        "status": "P1_S2_OUTCOME_BLIND_COHORT_REGISTERED_PENDING_PHYSICAL_GATES",
        "target_design": {
            "families": FAMILIES,
            "severities": SEVERITIES,
            "signs": SIGNS,
            "primary_parents_per_sign_cell": 3,
            "cells": 18,
            "target_parents": 54,
            "reserve_seeds_per_cell": 2,
            "reserve_seeds": 36,
        },
        "registration": {
            "primary_file": PARENTS.name,
            "reserve_file": RESERVES.name,
            "algorithm": (
                "SHA256-derived unique reset seeds in frozen family, severity, "
                "sign, replicate order; no outcome-adaptive ordering"
            ),
            "new_init_required": True,
            "new_geometry_fingerprint_vs_r6_required": True,
            "within_cohort_geometry_fingerprint_unique_required": True,
            "r6_parent_ids_reused": 0,
            "r6_geometry_fingerprints_reused_allowed": False,
            "calibration_or_locked_rows_allowed": False,
            "existing_unused_discovery_geometry_rows": len(unused_discovery),
            "why_seed_registration_is_required": (
                "Only eight unused preregistered Discovery geometries remain; "
                "reusing them cannot support 54 independent parent units."
            ),
        },
        "materialization_gate_not_run": {
            "required_order": [
                "reset registered seed",
                "capture complete initial state and observation",
                "compute state and geometry fingerprints",
                "reject R6 overlap or within-cohort duplicate",
                "verify exact restore three times",
                "apply frozen perturbation vector",
                "run 3 repeats x 60 passive steps with action [0,0,0,0,0,0,-1]",
                "independently validate stability and repeat equality",
                "freeze exact parent sidecar and hashes",
            ],
            "replacement": (
                "consume same-cell reserve seeds in ascending reserve_rank only "
                "for physical/identity invalidity"
            ),
            "outcome_fields_allowed": 0,
            "candidate_execution_allowed": False,
            "formal_route_publication_allowed": False,
            "explicit_future_authorization_required": True,
        },
        "parent_independence": (
            "A registered slot becomes a formal parent only after its initial "
            "state/geometry fingerprint is unique; repeats are not independent units."
        ),
        "source_sha256": {
            "selector_v1": sha256_file(SELECTOR),
            "r6_inventory_metadata_only": sha256_file(R6_INVENTORY),
            "preregistered_geometry_split": sha256_file(GEOMETRY_SPLIT),
            "geometry_bins_metadata_only": sha256_file(GEOMETRY_BINS),
            "primary_registration": sha256_file(PARENTS),
            "reserve_registration": sha256_file(RESERVES),
        },
        "counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "candidate_outcome_read_for_parent_selection": 0,
            "r6_outcome_read_for_parent_selection": 0,
            "calibration": 0,
            "locked": 0,
            "complex_mlp_training": 0,
        },
    }
    cohort["protocol_sha256"] = sha256_json(cohort)
    atomic_json(COHORT, cohort)

    formal = {
        "schema_version": "c3g_p1_s2_formal_comparison_statistics_v1",
        "status": "P1_S2_FORMAL_COMPARISON_AND_GATE_FROZEN_NOT_RUN",
        "formal_k": 8,
        "fraction": 0.5,
        "parents": 54,
        "repeats_per_parent_arm": 3,
        "formal_branches_if_authorized": 54 * 8 * 3,
        "comparison_arms": {
            "Base": [0],
            "Candidate2": [2],
            "K2_[1,5]": [1, 5],
            "Phase_heuristic": (
                "Candidate1 only for object_translation|medium; Candidate2 "
                "for every other registered supported cell"
            ),
            "Oracle@8": list(range(8)),
        },
        "evaluation_reuses_same_formal_k8_evidence": True,
        "statistical_unit": "parent",
        "repeat_policy": {
            "repeats_are_independent_samples": False,
            "parent_arm_success": "at least 2 of 3 terminal-success repeats",
            "report_repeat_pattern_and_stability": True,
            "discordant_repeats_trigger_label_uncertainty_not_sample_inflation": True,
        },
        "paired_comparison_against": "Candidate2",
        "metrics": [
            "parent success count and rate",
            "Rescue relative to Candidate2",
            "Harm relative to Candidate2",
            "Net Rescue = Rescue - Harm",
            "paired success-rate difference",
            "cell-stratified rescue and harm",
        ],
        "uncertainty": {
            "rescue_and_harm_rate": "95% Wilson score interval over parents",
            "paired_net_difference": (
                "parent-clustered percentile bootstrap, 10000 resamples, "
                "seed=C3G-P1-S2-PAIRED-BOOTSTRAP-20260726"
            ),
            "paired_test": "exact one-sided McNemar test on Rescue versus Harm",
            "multiple_testing": (
                "gate uses Phase heuristic versus C2 only; other comparisons descriptive"
            ),
        },
        "gate": {
            "all_required": {
                "phase_success_parents_strictly_greater_than_c2": True,
                "relative_harm_count_max": 0,
                "rescue_in_distinct_sign_stratified_cells_min": 2,
                "net_rescue_min": 1,
                "exact_restore_and_passive_stability": "54/54",
                "infrastructure_failure": 0,
            },
            "unknown_family_generalization_claim_allowed": False,
            "pass_route": "STRUCTURED_SELECTOR_INDEPENDENT_COHORT_VALIDATED",
            "fail_route": "STRUCTURED_SELECTOR_NOT_VALIDATED_RETAIN_C2",
            "calibration_or_locked_automatic_start": False,
        },
        "protocol_mutation_after_outcome": False,
        "explicit_future_execution_authorization_required": True,
        "source_sha256": {
            "selector_v1": sha256_file(SELECTOR),
            "cohort_protocol": sha256_file(COHORT),
        },
        "counters": cohort["counters"],
    }
    formal["protocol_sha256"] = sha256_json(formal)
    atomic_json(FORMAL, formal)

    final_status = "STRUCTURED_SELECTOR_NEW_COHORT_PROTOCOL_READY_NOT_RUN"
    status_value = {
        "schema_version": "c3g_p1_s2_protocol_status_v1",
        "status": final_status,
        "selector_v1_frozen": True,
        "primary_parent_slots_registered": 54,
        "primary_parent_physical_gates_passed": 0,
        "cohort_formal_execution_authorized": False,
        "cohort_formal_execution_run": False,
        "new_simulator_branches": 0,
        "calibration_run": False,
        "locked_run": False,
        "complex_mlp_training": False,
        "source_sha256": {
            "s1_lock": sha256_file(S1_LOCK),
            "selector_v1": sha256_file(SELECTOR),
            "parent_registration": sha256_file(PARENTS),
            "reserve_registration": sha256_file(RESERVES),
            "cohort_protocol": sha256_file(COHORT),
            "formal_protocol": sha256_file(FORMAL),
        },
    }
    status_value["status_sha256"] = sha256_json(status_value)
    atomic_json(STATUS, status_value)
    print(final_status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
