#!/usr/bin/env python3
"""Freeze Track-B evidence and Track-C/D portfolio before model fitting."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S1 = P1 / "p1_s0_s1_selector_diagnostic_v1"
S2 = P1 / "p1_s2_structured_selector_protocol_v1"
S3 = P1 / "p1_s3_s6_execution_v1"
TRACK_A = P1 / "p1_r6r2_s4_s6_class11_repair_v1"
OUT = P1 / "p1_r6r2_s4_s6_selector_portfolio_v1"

EVIDENCE = S1 / "P1_S0_R6_SELECTOR_EVIDENCE_LOCK.json"
DATASET = S1 / "P1_S1_SELECTOR_DATASET_MANIFEST.json"
DATASET_VALIDATION = S1 / "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION.json"
LEAKAGE = S1 / "P1_S1_FEATURE_LEAKAGE_AUDIT.json"
STRUCTURED = S2 / "P1_S2_STRUCTURED_SELECTOR_V1.json"
S3_INVENTORY = S3 / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
A7_VALIDATION = TRACK_A / "P1_R6R2_S4_S6_A7_INDEPENDENT_VALIDATION.json"

B0 = OUT / "P1_R6R2_TRACK_B_COMPATIBILITY_AUDIT.json"
B1 = OUT / "P1_R6R2_TRACK_B_UNIFIED_DATA_CONTRACT.json"
PROTOCOL = OUT / "P1_R6R2_TRACK_C_D_SELECTOR_PORTFOLIO_PROTOCOL.json"
STATUS = OUT / "P1_R6R2_SELECTOR_PORTFOLIO_PROTOCOL_STATUS.json"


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


def main() -> int:
    if OUT.exists():
        raise SystemExit("P1_R6R2_SELECTOR_PROTOCOL_OUTPUT_NOT_FRESH")
    evidence = load(EVIDENCE)
    dataset = load(DATASET)
    validation = load(DATASET_VALIDATION)
    leakage = load(LEAKAGE)
    structured = load(STRUCTURED)
    s3_rows = rows(S3_INVENTORY)
    a7 = load(A7_VALIDATION)
    if not (
        evidence["status"] == "P1_S0_R6_SELECTOR_EVIDENCE_LOCK_PASS"
        and evidence["parents"] == 18
        and evidence["formal_k"] == 8
        and evidence["realized_k_eff"] == 7
        and dataset["status"] == "P1_S1_SELECTOR_DATASET_COMPLETE"
        and validation["status"]
        == "P1_S1_SELECTOR_DATASET_INDEPENDENT_VALIDATION_PASS"
        and leakage["status"] == "P1_S1_FEATURE_LEAKAGE_AUDIT_PASS"
        and structured["status"] == "P1_S2_STRUCTURED_SELECTOR_V1_FROZEN"
        and len(s3_rows) == 54
        and a7["status"] == "P1_R6R2_S4_S6_A7_INDEPENDENT_VALIDATION_PASS"
        and a7["checks_passed"] == a7["checks_total"]
    ):
        raise SystemExit("P1_R6R2_SELECTOR_PROTOCOL_AUTHORITY_BLOCKED")
    OUT.mkdir()

    compatibility = {
        "schema_version": "c3g_p1_r6r2_track_b_compatibility_audit_v1",
        "status": "P1_R6R2_TRACK_B_R6_18_PARENT_DATASET_ONLY",
        "accepted": {
            "dataset": "R6 frozen 18-parent selector dataset",
            "parents": 18,
            "formal_k": 8,
            "training_k_eff": 7,
            "repeats": 3,
            "candidate_2_7_merged_for_training": True,
            "formal_k8_preserved_for_evaluation": True,
            "checks": {
                "same_task_identity": True,
                "generator_v1": True,
                "candidate_mapping_exact": True,
                "fraction_0_50": True,
                "repeats_3": True,
                "frozen_pi05_identity": True,
                "same_success_definition": True,
                "same_parent_exact_restore": True,
                "not_s3_heldout_cohort": True,
                "not_calibration_or_locked": True,
            },
        },
        "excluded": [
            {
                "source_family": "M1",
                "reason": "all compatibility fields cannot be proven from one frozen authority"
            },
            {
                "source_family": "M4",
                "reason": "mapping rows are candidate templates, not an independent compatible parent dataset"
            },
            {
                "source_family": "F7",
                "reason": "fraction/timing protocols differ or compatibility is not field-complete"
            }
        ],
        "duplicate_parent_removal": "not needed within accepted R6 18-parent set",
        "s3_s4_outcome_fields_read": 0,
        "simulator_provider_candidate": 0,
        "source_sha256": {
            "evidence_lock": sha256_file(EVIDENCE),
            "dataset_manifest": sha256_file(DATASET),
            "dataset_validation": sha256_file(DATASET_VALIDATION),
            "leakage_audit": sha256_file(LEAKAGE),
            "s3_inventory": sha256_file(S3_INVENTORY),
            "a7_validation": sha256_file(A7_VALIDATION),
        },
    }
    compatibility["audit_sha256"] = sha256_json(compatibility)
    atomic_json(B0, compatibility)

    contract = {
        "schema_version": "c3g_p1_r6r2_track_b_unified_data_contract_v1",
        "status": "P1_R6R2_TRACK_B_UNIFIED_DATA_CONTRACT_FROZEN",
        "statistical_and_split_unit": "parent",
        "source_tables": dataset["table_sha256"],
        "rows": dataset["counts"],
        "labels": [
            "Base outcome",
            "C2 outcome",
            "Base-relative utility",
            "C2-relative residual utility",
            "Harm relative to C2",
            "opportunity to beat Base",
            "opportunity to beat C2",
        ],
        "allowed_parent_features": leakage["parent_feature_names"],
        "allowed_candidate_features": leakage["candidate_feature_names"],
        "secondary_no_id_candidate_features": [
            name
            for name in leakage["candidate_feature_names"]
            if not name.startswith("candidate_class_")
        ],
        "forbidden_features": [
            "parent ID or row ID",
            "fingerprint or hash",
            "terminal outcome",
            "future stage",
            "candidate outcome",
            "post-execution checkpoint",
            "S3 or S4 outcome information",
        ],
        "splits": [
            "LOPO",
            "leave_perturbation_family_out",
            "leave_sign_out",
            "parent-grouped repeated bootstrap",
        ],
        "branch_random_split": False,
        "s3_prediction_feature_source": "outcome-blind frozen S3 parent inventory only",
        "source_sha256": {
            "compatibility_audit": sha256_file(B0),
            "dataset_manifest": sha256_file(DATASET),
            "feature_leakage_audit": sha256_file(LEAKAGE),
        },
    }
    contract["contract_sha256"] = sha256_json(contract)
    atomic_json(B1, contract)

    protocol = {
        "schema_version": "c3g_p1_r6r2_track_c_d_selector_portfolio_protocol_v1",
        "status": "P1_R6R2_TRACK_C_D_SELECTOR_PORTFOLIO_PROTOCOL_FROZEN_NOT_TRAINED",
        "primary_endpoint": "Structured V1 versus C2",
        "selector_a_structured_v1": {
            "role": "primary confirmatory",
            "source": str(STRUCTURED.relative_to(ROOT)),
            "source_sha256": sha256_file(STRUCTURED),
            "training": "none; immutable reuse",
        },
        "selector_b_c2_residual": {
            "role": "secondary exploratory",
            "model": "per-candidate linear logistic residual and harm heads",
            "candidate_classes": ["BASE", "C1", "C3", "C4", "C5", "C6"],
            "default": "C2_7",
            "l2": 1.0,
            "learning_rate": 0.05,
            "epochs": 1200,
            "residual_probability_threshold": 0.75,
            "harm_probability_ceiling": 0.10,
            "support_max_nearest_z_distance": 6.0,
            "no_hyperparameter_search": True,
        },
        "selector_c_base_relative_listwise": {
            "role": "secondary exploratory",
            "model": "shared linear listwise scorer with Base anchor",
            "candidate_id_features": False,
            "l2": 0.1,
            "learning_rate": 0.05,
            "epochs": 1200,
            "permutation_test_required": True,
            "id_mask_test_required": True,
            "no_hyperparameter_search": True,
        },
        "selector_d_hierarchical": {
            "role": "secondary exploratory",
            "heads": [
                "Base retention",
                "C2-residual opportunity",
                "conditional residual ranker",
            ],
            "l2": 1.0,
            "learning_rate": 0.05,
            "epochs": 1200,
            "positive_threshold": 0.75,
            "harm_probability_ceiling": 0.10,
            "support_max_nearest_z_distance": 6.0,
            "default": "C2_7",
            "no_hyperparameter_search": True,
        },
        "selector_e_observable_only": {
            "role": "secondary exploratory",
            "required_features": [
                "RGB or already-frozen visual features",
                "8D proprioception",
                "observable object/support/goal relative geometry",
            ],
            "fallback_status": "OBSERVABLE_SELECTOR_DATA_INSUFFICIENT",
            "new_large_model_loading": False,
        },
        "evaluation": {
            "development_splits": [
                "LOPO",
                "leave_perturbation_family_out",
                "leave_sign_out",
            ],
            "baselines": [
                "Base",
                "C2",
                "K2_[1,5]",
                "Structured_V1",
                "Residual",
                "Base_relative_Listwise",
                "Hierarchical",
                "Observable_only",
                "Oracle",
            ],
            "s3_predictions_frozen_before_s4": True,
            "secondary_models_exploratory_holm_correction": True,
        },
        "forbidden": {
            "s3_s4_outcome_read": 0,
            "hyperparameter_search": 0,
            "selector_mutation_after_s4": 0,
            "simulator": 0,
            "provider": 0,
            "candidate_execution": 0,
            "calibration": 0,
            "locked": 0,
        },
        "source_sha256": {
            "compatibility_audit": sha256_file(B0),
            "data_contract": sha256_file(B1),
            "structured_v1": sha256_file(STRUCTURED),
        },
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    atomic_json(PROTOCOL, protocol)

    status = {
        "schema_version": "c3g_p1_r6r2_selector_portfolio_protocol_status_v1",
        "status": "P1_R6R2_SELECTOR_PORTFOLIO_PROTOCOL_FROZEN_AWAITING_MODEL_EXECUTION",
        "s3_s4_outcome_fields_read": 0,
        "simulator_provider_candidate": 0,
        "source_sha256": {
            "compatibility_audit": sha256_file(B0),
            "data_contract": sha256_file(B1),
            "portfolio_protocol": sha256_file(PROTOCOL),
        },
    }
    status["status_sha256"] = sha256_json(status)
    atomic_json(STATUS, status)
    print(status["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
