#!/usr/bin/env python3
"""Independent recovery validation for X1-X10 without importing either runner."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_r6r2_s4_s6_offline_x1_x10_v1"
PORTFOLIO = P1 / "p1_r6r2_s4_s6_selector_portfolio_v1"
CHECKPOINT = PORTFOLIO / "P1_R6R2_SELECTOR_PORTFOLIO_CHECKPOINT.json"
ORIGINAL_X3 = OUT / "P1_R6R2_X3_SELECTOR_INVARIANCE_AND_LEAKAGE_TEST.json"
FAILED_VALIDATION = OUT / "P1_R6R2_OFFLINE_X1_X10_INDEPENDENT_VALIDATION.json"
DIAGNOSIS = OUT / "P1_R6R2_X3_LEAKAGE_PREDICATE_DIAGNOSIS.json"
RECOVERED_X3 = (
    OUT / "P1_R6R2_X3_SELECTOR_INVARIANCE_AND_LEAKAGE_TEST_RECOVERY_V2.json"
)
OUTPUT = (
    OUT / "P1_R6R2_OFFLINE_X1_X10_INDEPENDENT_VALIDATION_RECOVERY_V2.json"
)
FINAL_STATUS = OUT / "P1_R6R2_OFFLINE_X1_X10_FINAL_STATUS.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def self_exact(value: dict, field: str) -> bool:
    return value[field] == sha256_json(
        {key: item for key, item in value.items() if key != field}
    )


def atomic_json(path: Path, value: dict) -> None:
    if path.exists():
        raise SystemExit(f"VALIDATION_OUTPUT_NOT_FRESH:{path}")
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    original = load(ORIGINAL_X3)
    failed = load(FAILED_VALIDATION)
    diagnosis = load(DIAGNOSIS)
    recovered = load(RECOVERED_X3)
    checkpoint = load(CHECKPOINT)
    names = checkpoint["parent_feature_names"]
    exact_identity_names = {
        "parent_id",
        "parent_key",
        "row_id",
        "canonical_row",
        "geometry_fingerprint",
        "parent_hash",
        "artifact_hash",
    }
    independently_found_forbidden = [
        name
        for name in names
        if name.lower() in exact_identity_names
        or name.lower().endswith(
            ("_parent_id", "_row_id", "_parent_key", "_fingerprint", "_hash")
        )
    ]
    unchanged_fields = (
        "frozen_prediction_reproduction",
        "counterfactual_sign_flip_changed_parents",
        "structured_sign_invariance",
        "candidate_id_feature_absent",
        "listwise_permutation_invariance",
        "interpretation",
    )
    checks = {
        "first_failed_validation_preserved_and_exact": failed["status"]
        == "P1_R6R2_OFFLINE_X1_X10_INDEPENDENT_VALIDATION_FAIL"
        and failed["checks_passed"] == 15
        and failed["checks_total"] == 16
        and failed["checks"]["x3_reproduction_and_leakage_checks"] is False,
        "original_x3_preserved_and_self_exact": self_exact(original, "artifact_sha256")
        and original["parent_id_feature_absent"] is False,
        "diagnosis_self_exact": self_exact(diagnosis, "artifact_sha256"),
        "diagnosis_locks_first_failure": diagnosis["first_validation_sha256"]
        == sha256_file(FAILED_VALIDATION)
        and diagnosis["original_x3_sha256"] == sha256_file(ORIGINAL_X3),
        "false_positive_exactly_mid_geometry": diagnosis["substring_hits"]
        == ["parent_geometry_MID_GEOMETRY"]
        and "parent_geometry_MID_GEOMETRY" in names,
        "no_actual_identity_features_independent": independently_found_forbidden == [],
        "recovered_x3_self_exact": self_exact(recovered, "artifact_sha256"),
        "scientific_x3_fields_unchanged": all(
            recovered[field] == original[field] for field in unchanged_fields
        ),
        "recovered_prediction_reproduction_54_of_54": all(
            value == 54
            for value in recovered["frozen_prediction_reproduction"].values()
        ),
        "recovered_leakage_and_invariance_pass": recovered[
            "parent_id_feature_absent"
        ]
        is True
        and recovered["candidate_id_feature_absent"] is True
        and recovered["structured_sign_invariance"] is True
        and recovered["listwise_permutation_invariance"] is True,
        "no_scientific_recomputation": diagnosis["scientific_artifacts_recomputed"]
        is False
        and diagnosis["models_rerun_or_refit"] is False,
        "zero_execution_boundary": all(
            value == 0 for value in recovered["execution_boundary"].values()
        )
        and all(value == 0 for value in diagnosis["execution_boundary"].values()),
    }
    value = {
        "schema_version": (
            "c3g_p1_r6r2_offline_x1_x10_independent_validation_recovery_v2"
        ),
        "status": (
            "P1_R6R2_OFFLINE_X1_X10_INDEPENDENT_VALIDATION_RECOVERY_PASS"
            if all(checks.values())
            else "P1_R6R2_OFFLINE_X1_X10_INDEPENDENT_VALIDATION_RECOVERY_FAIL"
        ),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "first_failed_validation_preserved": True,
        "source_sha256": {
            "checkpoint": sha256_file(CHECKPOINT),
            "original_x3": sha256_file(ORIGINAL_X3),
            "first_failed_validation": sha256_file(FAILED_VALIDATION),
            "diagnosis": sha256_file(DIAGNOSIS),
            "recovered_x3": sha256_file(RECOVERED_X3),
            "validator": sha256_file(Path(__file__)),
        },
        "simulator_reset": 0,
        "env_step": 0,
        "provider_action_request": 0,
        "candidate_execution": 0,
        "s4_scientific_outcome_read": 0,
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(OUTPUT, value)
    if not all(checks.values()):
        print(value["status"])
        return 1

    final = {
        "schema_version": "c3g_p1_r6r2_offline_x1_x10_final_status_v1",
        "status": "P1_R6R2_OFFLINE_X1_X10_COMPLETE_INDEPENDENT_VALIDATION_PASS",
        "x1_x10_primary_artifacts_rerun": False,
        "x3_recovery_scope": "identity-feature audit predicate only",
        "first_failed_validation_preserved": True,
        "source_sha256": {
            "original_status": sha256_file(
                OUT / "P1_R6R2_OFFLINE_X1_X10_STATUS.json"
            ),
            "first_failed_validation": sha256_file(FAILED_VALIDATION),
            "recovery_validation": sha256_file(OUTPUT),
        },
        "simulator_reset": 0,
        "env_step": 0,
        "provider_action_request": 0,
        "candidate_execution": 0,
        "s4_scientific_outcome_read": 0,
    }
    final["status_sha256"] = sha256_json(final)
    atomic_json(FINAL_STATUS, final)
    print(value["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
