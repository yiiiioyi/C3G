#!/usr/bin/env python3
"""Recover the X3 identity-feature audit from an over-broad substring predicate."""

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


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    if path.exists():
        raise SystemExit(f"RECOVERY_OUTPUT_NOT_FRESH:{path}")
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def normalized_tokens(name: str) -> tuple[str, ...]:
    return tuple(part for part in name.lower().split("_") if part)


def is_forbidden_parent_identity_feature(name: str) -> bool:
    lowered = name.lower()
    tokens = normalized_tokens(name)
    explicit_names = {
        "parent_id",
        "parent_key",
        "row_id",
        "canonical_row",
        "geometry_fingerprint",
        "parent_hash",
        "artifact_hash",
    }
    explicit_suffixes = ("_parent_id", "_row_id", "_parent_key", "_fingerprint", "_hash")
    return (
        lowered in explicit_names
        or lowered.endswith(explicit_suffixes)
        or (
            "parent" in tokens
            and any(token in {"id", "key", "fingerprint", "hash"} for token in tokens)
        )
    )


def main() -> int:
    checkpoint = load(CHECKPOINT)
    original = load(ORIGINAL_X3)
    failed = load(FAILED_VALIDATION)
    names = checkpoint["parent_feature_names"]
    substring_hits = [
        name for name in names if "id" in name.lower() or "key" in name.lower()
    ]
    forbidden_hits = [name for name in names if is_forbidden_parent_identity_feature(name)]
    if substring_hits != ["parent_geometry_MID_GEOMETRY"]:
        raise SystemExit(f"UNEXPECTED_SUBSTRING_HITS:{substring_hits}")
    if forbidden_hits:
        raise SystemExit(f"ACTUAL_IDENTITY_FEATURES_PRESENT:{forbidden_hits}")
    if failed["status"] != "P1_R6R2_OFFLINE_X1_X10_INDEPENDENT_VALIDATION_FAIL":
        raise SystemExit("FIRST_FAILED_VALIDATION_NOT_LOCKED")
    if failed["checks"]["x3_reproduction_and_leakage_checks"] is not False:
        raise SystemExit("FIRST_FAILURE_NOT_X3")

    boundary = {
        "simulator_reset": 0,
        "env_step": 0,
        "provider_action_request": 0,
        "candidate_execution": 0,
        "s4_scientific_outcome_read": 0,
        "selector_refit_or_mutation": 0,
    }
    diagnosis = {
        "schema_version": "c3g_p1_r6r2_x3_leakage_predicate_diagnosis_v1",
        "status": "P1_R6R2_X3_FALSE_POSITIVE_PREDICATE_DIAGNOSED",
        "first_validation_preserved": True,
        "first_validation_sha256": sha256_file(FAILED_VALIDATION),
        "original_x3_sha256": sha256_file(ORIGINAL_X3),
        "overbroad_predicate": (
            "substring 'id' or 'key' at any character position in feature name"
        ),
        "substring_hits": substring_hits,
        "false_positive_reason": (
            "MID is a geometry-category token and is not an identity token or field"
        ),
        "recovery_predicate": (
            "exact normalized identity tokens/names/suffixes: parent_id, parent_key, "
            "row_id, canonical_row, fingerprint, hash"
        ),
        "forbidden_identity_feature_hits": forbidden_hits,
        "scientific_artifacts_recomputed": False,
        "models_rerun_or_refit": False,
        "execution_boundary": boundary,
    }
    diagnosis["artifact_sha256"] = sha256_json(diagnosis)
    atomic_json(DIAGNOSIS, diagnosis)

    recovered = {
        key: value for key, value in original.items() if key != "artifact_sha256"
    }
    recovered.update(
        {
            "schema_version": "c3g_p1_r6r2_offline_x3_recovery_v2",
            "status": "P1_R6R2_X3_SELECTOR_INVARIANCE_AND_LEAKAGE_RECOVERY_PASS",
            "parent_id_feature_absent": True,
            "identity_feature_audit": {
                "predicate_version": "exact_normalized_identity_tokens_v2",
                "parent_feature_names_checked": len(names),
                "forbidden_identity_feature_hits": forbidden_hits,
                "substring_false_positive": "parent_geometry_MID_GEOMETRY",
            },
            "recovery_scope": (
                "audit predicate only; frozen predictions, invariance results, "
                "features, models, and scientific evidence unchanged"
            ),
            "source_sha256": {
                **original["source_sha256"],
                "original_x3": sha256_file(ORIGINAL_X3),
                "failed_independent_validation": sha256_file(FAILED_VALIDATION),
                "diagnosis": sha256_file(DIAGNOSIS),
                "checkpoint": sha256_file(CHECKPOINT),
            },
            "execution_boundary": boundary,
        }
    )
    recovered["artifact_sha256"] = sha256_json(recovered)
    atomic_json(RECOVERED_X3, recovered)
    print(recovered["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
