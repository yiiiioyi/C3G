#!/usr/bin/env python3
"""Publish the R5 root-cause class directly from the validated R4 inventory."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R4 = P1 / "p1_s3_s6_r4_exact_closure_diagnosis_v1"
INVENTORY = R4 / "P1_S3_S6_R4_FIELD_INVENTORY.json"
ROWS = R4 / "P1_S3_S6_R4_FIELD_ROWS.jsonl"
VALIDATION = R4 / "P1_S3_S6_R5_INVENTORY_INDEPENDENT_VALIDATION.json"
OUT = R4 / "P1_S3_S6_R5_ROOT_CAUSE_CLASSIFICATION.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha_json(value) -> str:
    return hashlib.sha256(
        json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("P1_S3_S6_R5_ROOT_CAUSE_NOT_FRESH")
    inventory = load(INVENTORY)
    validation = load(VALIDATION)
    if validation["status"] != "P1_S3_S6_R5_INVENTORY_VALIDATION_PASS":
        raise SystemExit("P1_S3_S6_R5_INVENTORY_VALIDATION_FAILED")
    actual_rows = [
        row
        for row in jsonl(ROWS)
        if row["stage"] == "s4_actual_reconstructed_closure"
        and not row["bytes_exact"]
    ]
    stage = inventory["stage_summaries"]
    if not inventory["runtime_identity_exact"]:
        classification = "F. FORMAL_RUNTIME_IDENTITY_DRIFT"
    elif not stage["s4_perturbation_applied_closure"]["closure_exact"]:
        classification = "H. S3_PARENT_AUTHORITY_INCONSISTENT"
    elif not inventory["formal_actual_deterministic"]:
        classification = "G. NONDETERMINISTIC_CLOSURE_FIELD"
    elif (
        stage["s3_validation_restore_closure"]["closure_exact"]
        and actual_rows
        and all(
            row["category"] == "controller"
            and row["dtype_exact"]
            and row["shape_exact"]
            and row["producing_function"]
            == "restore_libero_state:controller reapply after refresh"
            for row in actual_rows
        )
    ):
        classification = "C. RESTORE_ASSIGNMENT_OR_ORDER_MISMATCH"
    else:
        classification = "I. UNRESOLVED_EXACT_CLOSURE_FAILURE"
    report = {
        "schema_version": "c3g_p1_s3_s6_r5_root_cause_v1",
        "status": "P1_S3_S6_R5_ROOT_CAUSE_CLASSIFIED",
        "classification": classification,
        "parent_id": "P1S3P-046",
        "formal_actual_mismatch_fields": [
            row["field_path"] for row in actual_rows
        ],
        "evidence": {
            "runtime_identity_exact": inventory["runtime_identity_exact"],
            "formal_actual_deterministic": inventory[
                "formal_actual_deterministic"
            ],
            "s3_validation_restore_exact": stage[
                "s3_validation_restore_closure"
            ]["closure_exact"],
            "perturbation_applied_exact": stage[
                "s4_perturbation_applied_closure"
            ]["closure_exact"],
            "formal_observation_exact": stage[
                "s4_actual_reconstructed_closure"
            ]["observation_sha256"]
            == inventory["authority_observation_sha256"],
            "mismatches_are_controller_reapply_fields": all(
                row["category"] == "controller"
                and row["assignment_order"] == 10
                for row in actual_rows
            ),
        },
        "repair_authorized_class": classification.startswith(
            ("A.", "B.", "C.", "D.", "E.")
        ),
        "source_sha256": {
            "inventory": sha_file(INVENTORY),
            "rows": sha_file(ROWS),
            "validation": sha_file(VALIDATION),
            "classifier": sha_file(Path(__file__)),
        },
    }
    report["classification_sha256"] = sha_json(report)
    atomic_json(OUT, report)
    print(classification)
    return 0 if not classification.startswith("I.") else 3


if __name__ == "__main__":
    raise SystemExit(main())
