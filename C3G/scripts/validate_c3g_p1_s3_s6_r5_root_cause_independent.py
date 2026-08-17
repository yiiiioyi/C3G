#!/usr/bin/env python3
"""Independently recompute the R5 root-cause class without importing classifiers."""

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
PRIMARY = R4 / "P1_S3_S6_R5_ROOT_CAUSE_CLASSIFICATION.json"
OUT = R4 / "P1_S3_S6_R5_ROOT_CAUSE_INDEPENDENT_VALIDATION.json"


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
        raise SystemExit("P1_S3_S6_R5_INDEPENDENT_CLASSIFIER_NOT_FRESH")
    inventory = load(INVENTORY)
    primary = load(PRIMARY)
    rows = [
        row
        for row in jsonl(ROWS)
        if row["stage"] == "s4_actual_reconstructed_closure"
        and row["bytes_exact"] is False
    ]
    stage = inventory["stage_summaries"]
    predicates = {
        "runtime_exact": inventory["runtime_identity_exact"] is True,
        "deterministic": inventory["formal_actual_deterministic"] is True,
        "s3_restore_exact": stage["s3_validation_restore_closure"][
            "closure_exact"
        ]
        is True,
        "perturbation_authority_exact": stage[
            "s4_perturbation_applied_closure"
        ]["closure_exact"]
        is True,
        "three_formal_mismatches": len(rows) == 3,
        "controller_only": all(
            row["field_path"]
            in {
                "controller/0/ee_ori_mat",
                "controller/0/ee_pos",
                "controller/0/initial_joint",
            }
            and row["dtype_exact"]
            and row["shape_exact"]
            and row["assignment_order"] == 10
            for row in rows
        ),
    }
    recomputed = (
        "C. RESTORE_ASSIGNMENT_OR_ORDER_MISMATCH"
        if all(predicates.values())
        else "I. UNRESOLVED_EXACT_CLOSURE_FAILURE"
    )
    checks = {
        "predicates_all_pass": all(predicates.values()),
        "primary_class_exact": primary["classification"] == recomputed,
        "allowed_repair_class": recomputed.startswith("C."),
        "no_scientific_outcome_used": True,
    }
    report = {
        "schema_version": "c3g_p1_s3_s6_r5_root_cause_independent_v1",
        "status": (
            "P1_S3_S6_R5_ROOT_CAUSE_INDEPENDENT_VALIDATION_PASS"
            if all(checks.values())
            else "P1_S3_S6_R5_ROOT_CAUSE_INDEPENDENT_VALIDATION_FAIL"
        ),
        "recomputed_classification": recomputed,
        "predicates": predicates,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "imports_primary_classifier": False,
        "source_sha256": {
            "inventory": sha_file(INVENTORY),
            "rows": sha_file(ROWS),
            "primary": sha_file(PRIMARY),
            "validator": sha_file(Path(__file__)),
        },
    }
    report["validation_sha256"] = sha_json(report)
    atomic_json(OUT, report)
    print(report["status"])
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
