#!/usr/bin/env python3
"""Independently validate the single R1 field-inventory publication."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S = P1 / "p1_s3_s6_execution_v1"
R0 = P1 / "p1_s3_s6_r0_exact_closure_recovery_v1"
R1 = P1 / "p1_s3_s6_r0_r1_serialization_recovery_v1"
OUT = P1 / "p1_s3_s6_r0_r1_t1_reexecution_v1"
T0 = R1 / "P1_S3_S6_R0_R1_T0_EVIDENCE_LOCK.json"
LOCK = OUT / "P1_S3_S6_R0_R1_T1_EXECUTION_LOCK.json"
ROWS = OUT / "P1_S3_S6_R0_R1_CLOSURE_FIELD_INVENTORY.jsonl"
REPORT = OUT / "P1_S3_S6_R0_R1_FIELD_INVENTORY_REPORT.json"
VALIDATION = OUT / "P1_S3_S6_R0_R1_T1_INDEPENDENT_VALIDATION.json"
STATUS = OUT / "P1_S3_S6_R0_R1_STATUS.json"


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def sha_json(value) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        ).encode()
    ).hexdigest()


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def payload(path: Path) -> dict[str, np.ndarray]:
    with np.load(path, allow_pickle=False) as archive:
        return {key: np.asarray(archive[key]).copy() for key in archive.files}


def bytes_sha(value: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()


def byte_order(value: np.ndarray) -> str:
    order = np.asarray(value).dtype.byteorder
    if order == "=":
        return f"native-{sys.byteorder}"
    if order == "|":
        return "not-applicable"
    return "little" if order == "<" else "big"


def expected_bit_pattern(value: np.ndarray, flat_index: int) -> str:
    array = np.asarray(value).reshape(-1)
    raw = np.ascontiguousarray(array[flat_index]).tobytes()
    return f"0x{int.from_bytes(raw, sys.byteorder):0{array.dtype.itemsize * 2}x}"


def main() -> int:
    if VALIDATION.exists() or STATUS.exists():
        raise SystemExit("P1_S3_S6_R0_R1_VALIDATION_NOT_FRESH")
    t0 = load(T0)
    lock = load(LOCK)
    report = load(REPORT)
    rows = jsonl(ROWS)
    inventory = {
        row["formal_parent_id"]: row
        for row in jsonl(S / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl")
    }
    parent = inventory["P1S3P-046"]
    authority = payload(ROOT / parent["parent_closure_file"])
    stages = {
        stage: payload(ROOT / summary["payload_file"])
        for stage, summary in report["stage_summaries"].items()
    }
    stage_order = report["stage_order"]

    row_hashes_exact = True
    row_payload_evidence_exact = True
    required_field_contract = True
    mismatch_details_exact = True
    expected_sequence = []
    for stage in stage_order:
        for key in sorted(set(authority) | set(stages[stage])):
            expected_sequence.append((stage, key))
    observed_sequence = [(row["stage"], row["key_path"]) for row in rows]
    for row in rows:
        core = {key: value for key, value in row.items() if key != "row_sha256"}
        row_hashes_exact &= row["row_sha256"] == sha_json(core)
        required_field_contract &= all(
            key in row
            for key in (
                "key_path",
                "category",
                "expected_dtype",
                "expected_shape",
                "expected_element_count",
                "expected_byte_order",
                "expected_bytes_sha256",
                "actual_present",
                "source_artifact",
                "producing_function",
                "assignment_order",
                "numeric_max_absolute_difference",
                "first_mismatch",
            )
        )
        key = row["key_path"]
        expected = authority.get(key)
        actual = stages[row["stage"]].get(key)
        row_payload_evidence_exact &= row["expected_present"] == (
            expected is not None
        ) and row["actual_present"] == (actual is not None)
        if expected is not None:
            row_payload_evidence_exact &= (
                row["expected_dtype"] == expected.dtype.str
                and row["expected_shape"] == list(expected.shape)
                and row["expected_element_count"] == int(expected.size)
                and row["expected_byte_order"] == byte_order(expected)
                and row["expected_bytes_sha256"] == bytes_sha(expected)
            )
        if actual is not None:
            row_payload_evidence_exact &= (
                row["actual_dtype"] == actual.dtype.str
                and row["actual_shape"] == list(actual.shape)
                and row["actual_element_count"] == int(actual.size)
                and row["actual_byte_order"] == byte_order(actual)
                and row["actual_bytes_sha256"] == bytes_sha(actual)
            )
        mismatch = row["first_mismatch"]
        if mismatch is not None and expected is not None and actual is not None:
            flat_index = int(mismatch["flat_element_index"])
            mismatch_details_exact &= (
                type(flat_index) is int
                and all(type(value) is int for value in mismatch["multi_index"])
                and mismatch["expected_uint_bit_pattern"]
                == expected_bit_pattern(expected, flat_index)
                and mismatch["actual_uint_bit_pattern"]
                == expected_bit_pattern(actual, flat_index)
            )

    original_bytes_unchanged = all(
        key in stages["s3_authoritative_snapshot"]
        and authority[key].dtype
        == stages["s3_authoritative_snapshot"][key].dtype
        and authority[key].shape
        == stages["s3_authoritative_snapshot"][key].shape
        and bytes_sha(authority[key])
        == bytes_sha(stages["s3_authoritative_snapshot"][key])
        for key in authority
    )
    old_failures_exact = all(
        sha_file(R0 / filename) == t0["source_sha256"][key]
        for filename, key in (
            (
                "P1_S3_S6_R0_DIAGNOSIS_ATTEMPT1_CLASS_A_FAILURE.json",
                "attempt_1_failure",
            ),
            (
                "P1_S3_S6_R0_DIAGNOSIS_ATTEMPT2_CLASS_A_FAILURE.json",
                "attempt_2_failure",
            ),
            (
                "P1_S3_S6_R0_DIAGNOSIS_ATTEMPT3_CLASS_A_FAILURE.json",
                "attempt_3_failure",
            ),
        )
    )
    formal_files = [
        item for item in (S / "s4_formal_execution").rglob("*") if item.is_file()
    ]
    old_scene = S / (
        "s4_formal_execution/branches/oc/row-1046/candidate-07/"
        ".repeat-0.p1-s4.tmp.failed"
    )
    checks = {
        "single_execution_lock_exact": lock["authorized_execution_count"] == 1
        and lock["status"]
        == "P1_S3_S6_R0_R1_T1_SINGLE_EXECUTION_STARTED",
        "fresh_versioned_output": OUT.name
        == "p1_s3_s6_r0_r1_t1_reexecution_v1",
        "inventory_atomic_complete": REPORT.is_file()
        and ROWS.is_file()
        and report["field_inventory_sha256"] == sha_file(ROWS)
        and report["field_inventory_rows"] == len(rows),
        "all_json_canonical_parse": bool(rows)
        and all(isinstance(row, dict) for row in rows),
        "numpy_scalar_serialization_error_absent": not any(
            "failure" in item.name.lower() for item in OUT.iterdir()
        ),
        "field_count_matches_payloads": len(rows) == len(expected_sequence)
        and observed_sequence == expected_sequence,
        "row_payload_hashes_recomputed_exact": row_payload_evidence_exact,
        "row_canonical_hashes_exact": row_hashes_exact,
        "required_inventory_fields_present": required_field_contract,
        "mismatch_indices_and_bit_patterns_exact": mismatch_details_exact,
        "original_closure_bytes_unchanged": original_bytes_unchanged,
        "old_three_failures_exact": old_failures_exact,
        "old_p1s3p046_scene_preserved": old_scene.is_dir(),
        "formal_branches_zero": len(formal_files) == 0,
        "provider_candidate_outcome_zero": report["provider_inferences"] == 0
        and report["candidate_executions"] == 0
        and report["candidate_outcome_reads"] == 0,
        "restore_implementation_unchanged": sha_file(
            ROOT / "c3g/sim/libero_state.py"
        )
        == t0["source_sha256"]["restore_implementation"],
        "exact_gate_unchanged": sha_file(ROOT / "c3g/sim/libero.py")
        == t0["source_sha256"]["exact_gate_implementation"],
        "root_cause_classification_not_authorized": report[
            "root_cause_classification"
        ]
        == "NOT_AUTHORIZED",
        "r0_t2_not_executed": report["status"].endswith(
            "ROOT_CAUSE_CLASSIFICATION_NOT_AUTHORIZED"
        ),
        "preflight_54_not_executed": not any(
            "54_PARENT" in item.name.upper() for item in OUT.iterdir()
        ),
        "automatic_retry_false": report["automatic_retry"] is False,
    }
    validation = {
        "schema_version": "c3g_p1_s3_s6_r0_r1_t1_independent_validation_v1",
        "status": (
            "P1_S3_S6_R0_R1_T1_INDEPENDENT_VALIDATION_PASS"
            if all(checks.values())
            else "P1_S3_S6_R0_R1_T1_INDEPENDENT_VALIDATION_FAIL"
        ),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "inventory_rows": len(rows),
        "stage_count": len(stage_order),
        "formal_s4_branches": 0,
        "provider_inferences": 0,
        "candidate_executions": 0,
        "outcome_reads": 0,
        "source_sha256": {
            "t0": sha_file(T0),
            "execution_lock": sha_file(LOCK),
            "report": sha_file(REPORT),
            "inventory": sha_file(ROWS),
            "validator": sha_file(Path(__file__)),
        },
    }
    validation["validation_sha256"] = sha_json(validation)
    atomic_json(VALIDATION, validation)
    if not all(checks.values()):
        print(json.dumps({key: value for key, value in checks.items() if not value}))
        raise SystemExit(2)
    status = {
        "schema_version": "c3g_p1_s3_s6_r0_r1_status_v1",
        "status": (
            "P1_S3_S6_R0_T1_FIELD_INVENTORY_COMPLETE_"
            "ROOT_CAUSE_CLASSIFICATION_NOT_AUTHORIZED"
        ),
        "r0_t1": "COMPLETE_INDEPENDENT_VALIDATION_PASS",
        "r0_t2": "NOT_AUTHORIZED",
        "restore_repair": "NOT_RUN",
        "preflight_54_parent": "NOT_RUN",
        "s4_formal_branches": "0_OF_1296",
        "s5": "NOT_RUN",
        "s6": "NOT_RUN",
        "calibration": "NOT_RUN",
        "locked": "NOT_RUN",
        "automatic_retry": False,
        "source_sha256": {
            "report": sha_file(REPORT),
            "inventory": sha_file(ROWS),
            "independent_validation": sha_file(VALIDATION),
        },
    }
    status["status_sha256"] = sha_json(status)
    atomic_json(STATUS, status)
    print(validation["status"])
    print(status["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
