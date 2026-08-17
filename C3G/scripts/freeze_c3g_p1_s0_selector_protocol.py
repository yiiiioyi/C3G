#!/usr/bin/env python3
"""Freeze the R6 evidence lock and S0/S1 selector diagnostic protocol."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s0_s1_selector_diagnostic_v1"
LOCK = OUT / "P1_S0_R6_SELECTOR_EVIDENCE_LOCK.json"
PROTOCOL = OUT / "P1_S0_S1_SELECTOR_DIAGNOSTIC_PROTOCOL.json"

R6_FILES = {
    "completion": P1 / "p1_t5_r6_full_432_execution_v1/P1_T5_V3_COMPLETION.json",
    "completion_validation": P1 / "P1_T5_R6_COMPLETION_INDEPENDENT_VALIDATION.json",
    "frozen_metrics": P1 / "P1_T5_R6_FROZEN_METRICS.json",
    "scientific_route": P1 / "P1_T5_R6_FROZEN_SCIENTIFIC_ROUTE.json",
    "route_validation": P1 / "P1_T5_R6_ROUTE_INDEPENDENT_VALIDATION.json",
    "post_publication_audit": P1 / "P1_T5_R6_POST_PUBLICATION_AUDIT.json",
    "formal_rows": P1
    / "p1_t5_r6_full_432_execution_v1/P1_T5_V3_FORMAL_BRANCH_ROWS.jsonl",
    "inventory": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
    "candidate_identity_rows": P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl",
    "realized_k": P1 / "P1_T5_R6_REALIZED_EFFECTIVE_K_AUDIT.json",
}


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("P1_S0_S1_OUTPUT_NOT_FRESH")
    OUT.mkdir()
    missing = [name for name, path in R6_FILES.items() if not path.is_file()]
    if missing:
        raise SystemExit(f"P1_S0_R6_EVIDENCE_MISSING:{','.join(missing)}")

    completion_validation = load(R6_FILES["completion_validation"])
    metrics = load(R6_FILES["frozen_metrics"])
    route = load(R6_FILES["scientific_route"])
    route_validation = load(R6_FILES["route_validation"])
    post_audit = load(R6_FILES["post_publication_audit"])
    realized = load(R6_FILES["realized_k"])
    formal_rows = [
        json.loads(line)
        for line in R6_FILES["formal_rows"].read_text().splitlines()
        if line
    ]
    checks = {
        "formal_rows_432": len(formal_rows) == 432,
        "coordinates_18x8x3": len(
            {
                (r["v3_parent_id"], r["candidate_index"], r["repeat"])
                for r in formal_rows
            }
        )
        == 432,
        "completion_validation_pass": completion_validation["status"]
        == "P1_T5_R6_COMPLETION_VALIDATION_PASS",
        "frozen_metrics_complete": metrics["status"]
        == "P1_T5_R6_FROZEN_METRICS_COMPLETE",
        "selector_route_frozen": route["route"]
        == "P1_PARENT_CONDITIONED_SELECTOR_JUSTIFIED",
        "route_validation_pass": route_validation["status"] == "PASS"
        and route_validation["published_route"] == route_validation["recomputed_route"],
        "post_publication_audit_pass": post_audit["status"]
        == "P1_T5_R6_POST_PUBLICATION_AUDIT_PASS"
        and post_audit["checks_passed"] == post_audit["checks_total"],
        "formal_k_8_realized_k_eff_7": realized["formal_k"] == 8
        and realized["offline_contract_k_eff"] == 7
        and realized["realized_k_eff"]["min"] == 7
        and realized["realized_k_eff"]["max"] == 7,
        "candidate_2_7_equivalent_18": realized[
            "candidate_2_7_equivalent_parents"
        ]
        == 18,
        "no_automatic_next_stage": route["next_stage_automatically_started"]
        is False,
    }
    evidence_lock = {
        "schema_version": "c3g_p1_s0_r6_selector_evidence_lock_v1",
        "status": "P1_S0_R6_SELECTOR_EVIDENCE_LOCK_PASS"
        if all(checks.values())
        else "P1_S0_R6_SELECTOR_EVIDENCE_LOCK_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "formal_branches": 432,
        "parents": 18,
        "formal_k": 8,
        "repeats": 3,
        "realized_k_eff": 7,
        "training_classes": [[0], [1], [2, 7], [3], [4], [5], [6]],
        "formal_evaluation_retains_k8": True,
        "source_sha256": {
            name: sha256_file(path) for name, path in sorted(R6_FILES.items())
        },
        "counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "calibration": 0,
            "locked": 0,
        },
    }
    evidence_lock["lock_sha256"] = sha256_json(evidence_lock)
    atomic_json(LOCK, evidence_lock)
    if not all(checks.values()):
        raise SystemExit(evidence_lock["status"])

    protocol = {
        "schema_version": "c3g_p1_s0_s1_selector_diagnostic_protocol_v1",
        "status": "P1_S0_S1_SELECTOR_DIAGNOSTIC_PROTOCOL_FROZEN",
        "material_passport": {
            "experiment_id": "C3G-P1-S0-S1",
            "mode": "offline-diagnostic",
            "verification_status": "FROZEN_BEFORE_MODEL_EXECUTION",
        },
        "scope": {
            "source": "R6 formal 432/432 only",
            "new_simulator_branches": 0,
            "cpu_only": True,
            "large_visual_models": False,
            "calibration_or_locked": False,
        },
        "statistical_unit": "parent",
        "formal_k": 8,
        "training_classes": {
            "BASE": [0],
            "C1": [1],
            "C2_7": [2, 7],
            "C3": [3],
            "C4": [4],
            "C5": [5],
            "C6": [6],
        },
        "formal_evaluation_retains_original_k8": True,
        "dataset_tables": {
            "parent_rows": 18,
            "candidate_class_rows": 7,
            "parent_candidate_rows": 126,
            "pairwise_rows": 378,
            "listwise_groups": 18,
        },
        "labels": {
            "success": "mean terminal_success across the frozen 3 repeats",
            "base_relative_utility": "success(candidate)-success(Base)",
            "c2_relative_residual_utility": "success(candidate)-success(C2_7)",
            "confidence": "repeat agreement and absolute distance from 0.5",
            "candidate_2_7_merge": "requires repeat-wise outcome and realized equivalence",
        },
        "feature_policy": {
            "parent_allowed": [
                "perturbation_type_one_hot",
                "severity_one_hot",
                "direction_sign",
                "magnitude_m",
                "magnitude_within_family_normalized",
                "translation_xyz_m",
                "translation_unit_xy",
                "geometry_bin_one_hot",
                "workspace_margin_value_and_missingness",
            ],
            "candidate_allowed": [
                "training_class_one_hot",
                "base_indicator",
                "row0_or_row4_family",
                "contact_then_close",
                "preclose",
                "deeper_contact",
                "positive_wrist",
                "negative_wrist",
                "robust_hold_lift",
                "formal_fraction",
            ],
            "interactions": "full parent-feature x candidate-feature outer product",
            "metadata_not_features": [
                "v3_parent_id",
                "source_parent_id",
                "canonical_row",
                "geometry_fingerprint",
                "hashes",
            ],
            "forbidden": [
                "terminal_success",
                "failure_type",
                "maximum_reached_stage",
                "termination_reason",
                "continuation_duration",
                "final_environment_timestep",
                "provider_request_count",
                "simulator_step_count",
                "stage_after_action",
                "terminal_fields",
                "privileged_future_fields",
            ],
        },
        "splits": {
            "primary_gate": "LOPO",
            "LOPO": "18 outer folds; all candidate rows for one parent held out",
            "leave_perturbation_family_out": "3 outer folds",
            "leave_sign_out": "2 outer folds",
            "branch_level_random_split": False,
            "preprocessing": "fit mean/std using training parents only",
        },
        "baselines": {
            "Base": 0,
            "Candidate_2": "C2_7",
            "Candidate_5": "C5",
            "K2_[1,5]": "success if C1 or C5 succeeds; diagnostic oracle portfolio only",
            "phase_heuristic": (
                "within training parents, group by perturbation_type x severity; "
                "default C2_7; switch to lowest-index class only when it has "
                "positive C2-relative rescue count and zero C2-relative harm"
            ),
            "Oracle": "best of formal K8; upper bound only",
        },
        "diagnostic_models": {
            "ridge_pairwise": {"l2": 1.0},
            "logistic_pairwise": {
                "l2": 1.0,
                "learning_rate": 0.1,
                "epochs": 800,
            },
            "shared_mlp": {
                "hidden_units": 8,
                "l2": 0.01,
                "learning_rate": 0.03,
                "epochs": 800,
                "seed": 20260726,
            },
            "linear_listwise": {
                "l2": 0.1,
                "learning_rate": 0.1,
                "epochs": 800,
            },
        },
        "selection_rule": {
            "default": "C2_7",
            "model_prediction": (
                "select highest predicted class; deterministic training-class order tie break"
            ),
            "diagnostic_feasibility": (
                "at least one preregistered diagnostic model or phase heuristic "
                "must satisfy the full primary LOPO gate"
            ),
        },
        "gate": {
            "primary_split": "LOPO",
            "feasible_if_all": {
                "success_parents_at_least": 17,
                "harm_relative_to_c2": 0,
                "rescued_c2_miss_parents_at_least": 1,
                "strictly_exceeds_candidate_2": True,
            },
            "otherwise": "SELECTOR_NOT_LEARNABLE_BEYOND_C2_STOP",
            "pass": "SELECTOR_DIAGNOSTIC_FEASIBLE_NEW_COHORT_AUTHORIZED_NOT_RUN",
            "new_cohort_execution_automatically_started": False,
        },
        "source_sha256": {"evidence_lock": sha256_file(LOCK)},
        "counters_before_execution": evidence_lock["counters"],
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    atomic_json(PROTOCOL, protocol)
    print(protocol["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
