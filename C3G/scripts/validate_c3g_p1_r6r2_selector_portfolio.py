#!/usr/bin/env python3
"""Independent validation of the frozen selector portfolio and S3 predictions."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S2 = P1 / "p1_s2_structured_selector_protocol_v1"
S3 = P1 / "p1_s3_s6_execution_v1"
OUT = P1 / "p1_r6r2_s4_s6_selector_portfolio_v1"

PROTOCOL = OUT / "P1_R6R2_TRACK_C_D_SELECTOR_PORTFOLIO_PROTOCOL.json"
CONTRACT = OUT / "P1_R6R2_TRACK_B_UNIFIED_DATA_CONTRACT.json"
CHECKPOINT = OUT / "P1_R6R2_SELECTOR_PORTFOLIO_CHECKPOINT.json"
OOF = OUT / "P1_R6R2_SELECTOR_PORTFOLIO_GROUPED_OOF.jsonl"
REPORT = OUT / "P1_R6R2_SELECTOR_PORTFOLIO_DEVELOPMENT_REPORT.json"
PREDICTIONS = OUT / "P1_R6R2_S3_FROZEN_SELECTOR_PREDICTIONS.jsonl"
INPUT_LOCK = OUT / "P1_R6R2_S3_PREDICTION_INPUT_LOCK.json"
FREEZE = OUT / "P1_R6R2_SELECTOR_FREEZE_MANIFEST.json"
STRUCTURED = S2 / "P1_S2_STRUCTURED_SELECTOR_V1.json"
INVENTORY = S3 / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
OUTPUT = OUT / "P1_R6R2_SELECTOR_PORTFOLIO_INDEPENDENT_VALIDATION.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def self_hash(value: dict, field: str) -> bool:
    return value[field] == sha256_json(
        {key: item for key, item in value.items() if key != field}
    )


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_R6R2_SELECTOR_VALIDATION_NOT_FRESH")
    protocol = load(PROTOCOL)
    contract = load(CONTRACT)
    checkpoint = load(CHECKPOINT)
    oof = rows(OOF)
    report = load(REPORT)
    predictions = rows(PREDICTIONS)
    input_lock = load(INPUT_LOCK)
    freeze = load(FREEZE)
    structured = load(STRUCTURED)
    inventory = rows(INVENTORY)
    parent_ids = [row["formal_parent_id"] for row in inventory]
    selector_names = {
        "Structured_V1",
        "Residual",
        "Base_relative_Listwise",
        "Hierarchical",
        "Observable_only",
    }
    by_coordinate = {
        (row["formal_parent_id"], row["selector"]): row for row in predictions
    }
    checks = {
        "protocol_frozen_and_exact": protocol["status"]
        == "P1_R6R2_TRACK_C_D_SELECTOR_PORTFOLIO_PROTOCOL_FROZEN_NOT_TRAINED"
        and self_hash(protocol, "protocol_sha256"),
        "data_contract_exact": contract["status"]
        == "P1_R6R2_TRACK_B_UNIFIED_DATA_CONTRACT_FROZEN"
        and self_hash(contract, "contract_sha256"),
        "checkpoint_exact": checkpoint["status"]
        == "P1_R6R2_SELECTOR_PORTFOLIO_CHECKPOINT_FROZEN"
        and self_hash(checkpoint, "checkpoint_sha256"),
        "report_exact": report["status"]
        == "P1_R6R2_SELECTOR_PORTFOLIO_DEVELOPMENT_COMPLETE"
        and self_hash(report, "report_sha256"),
        "freeze_manifest_exact": freeze["status"]
        == "P1_R6R2_SELECTOR_PORTFOLIO_FROZEN_BEFORE_S4"
        and self_hash(freeze, "freeze_sha256"),
        "oof_coordinates_exact": len(oof) == 162
        and len(
            {
                (
                    row["split"],
                    row["fold_id"],
                    row["selector"],
                    row["parent_key"],
                )
                for row in oof
            }
        )
        == 162,
        "s3_prediction_coordinates_exact": len(predictions) == 270
        and len(by_coordinate) == 270
        and set(by_coordinate)
        == {(parent, selector) for parent in parent_ids for selector in selector_names},
        "prediction_self_hashes_exact": all(
            row["prediction_sha256"]
            == sha256_json(
                {
                    key: value
                    for key, value in row.items()
                    if key != "prediction_sha256"
                }
            )
            for row in predictions
        ),
        "structured_predictions_exact": all(
            by_coordinate[(parent["formal_parent_id"], "Structured_V1")][
                "formal_candidate_id"
            ]
            == structured["lookup"][
                f"{parent['perturbation_type']}|{parent['severity']}"
            ]
            for parent in inventory
        ),
        "structured_sign_not_lookup_key": structured[
            "direction_sign_is_lookup_key"
        ]
        is False
        and structured["conditioning_keys"]
        == ["perturbation_type", "severity"],
        "observable_only_fail_closed": all(
            by_coordinate[(parent, "Observable_only")]["formal_candidate_id"]
            is None
            and by_coordinate[(parent, "Observable_only")][
                "selected_training_class"
            ]
            == "ABSTAIN"
            for parent in parent_ids
        ),
        "listwise_no_id_and_permutation_pass": report[
            "listwise_candidate_id_features"
        ]
        is False
        and report["listwise_permutation_consistency"] is True
        and all(
            not name.startswith("candidate_class_")
            for name in checkpoint["candidate_feature_names"]
        ),
        "input_and_output_hash_lock_exact": input_lock["inputs"][
            "s3_frozen_parent_inventory_sha256"
        ]
        == sha256_file(INVENTORY)
        and input_lock["inputs"]["selector_checkpoint_sha256"]
        == sha256_file(CHECKPOINT)
        and input_lock["outputs"]["frozen_predictions_sha256"]
        == sha256_file(PREDICTIONS),
        "no_s3_s4_outcome_access": report["s3_s4_outcome_fields_read"] == 0
        and freeze["s3_s4_outcome_fields_read"] == 0
        and input_lock["freeze_boundary"]["s3_s4_outcome_fields_read"] == 0
        and all(row["s3_s4_outcome_fields_read"] == 0 for row in predictions),
        "no_simulator_provider_candidate": report[
            "simulator_provider_candidate"
        ]
        == 0
        and input_lock["freeze_boundary"]["simulator_provider_candidate"] == 0,
        "no_post_s4_refit": freeze[
            "post_s4_refit_or_threshold_change_allowed"
        ]
        is False
        and input_lock["freeze_boundary"]["post_s4_refit_allowed"] is False,
    }
    value = {
        "schema_version": "c3g_p1_r6r2_selector_portfolio_independent_validation_v1",
        "status": (
            "P1_R6R2_SELECTOR_PORTFOLIO_INDEPENDENT_VALIDATION_PASS"
            if all(checks.values())
            else "P1_R6R2_SELECTOR_PORTFOLIO_INDEPENDENT_VALIDATION_FAIL"
        ),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "s3_parents": 54,
        "prediction_rows": 270,
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "checkpoint": sha256_file(CHECKPOINT),
            "oof": sha256_file(OOF),
            "report": sha256_file(REPORT),
            "predictions": sha256_file(PREDICTIONS),
            "freeze": sha256_file(FREEZE),
            "validator": sha256_file(Path(__file__)),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    with tempfile.NamedTemporaryFile("w", dir=OUT, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(OUTPUT)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
