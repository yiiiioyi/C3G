#!/usr/bin/env python3
"""Independent field/payload validation for the R4 closure inventory."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S = P1 / "p1_s3_s6_execution_v1"
R4 = P1 / "p1_s3_s6_r4_exact_closure_diagnosis_v1"
ROWS = R4 / "P1_S3_S6_R4_FIELD_ROWS.jsonl"
INVENTORY = R4 / "P1_S3_S6_R4_FIELD_INVENTORY.json"
LOCK = R4 / "P1_S3_S6_R4_SINGLE_RUN_LOCK.json"
MANIFEST = R4 / "P1_S3_S6_R4_MANIFEST.json"
OUT = R4 / "P1_S3_S6_R5_INVENTORY_INDEPENDENT_VALIDATION.json"


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def bit_pattern(value: np.ndarray, flat_index: int) -> str:
    array = np.asarray(value).reshape(-1)
    raw = np.ascontiguousarray(array[flat_index]).tobytes()
    return f"0x{int.from_bytes(raw, sys.byteorder):0{array.dtype.itemsize * 2}x}"


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("P1_S3_S6_R5_INVENTORY_VALIDATION_NOT_FRESH")
    inventory = load(INVENTORY)
    lock = load(LOCK)
    manifest = load(MANIFEST)
    rows = jsonl(ROWS)
    parent = next(
        row
        for row in jsonl(S / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl")
        if row["formal_parent_id"] == "P1S3P-046"
    )
    authority_path = ROOT / parent["parent_closure_file"]
    authority = payload(authority_path)
    stages = {
        stage: payload(ROOT / summary["payload_file"])
        for stage, summary in inventory["stage_summaries"].items()
    }
    expected_sequence = [
        (stage, key)
        for stage in inventory["stage_order"]
        for key in sorted(set(authority) | set(stages[stage]))
    ]
    observed_sequence = [(row["stage"], row["field_path"]) for row in rows]
    row_hashes_exact = True
    payload_evidence_exact = True
    mismatch_evidence_exact = True
    counts = Counter()
    category_counts = defaultdict(Counter)
    for row in rows:
        core = {key: value for key, value in row.items() if key != "row_sha256"}
        row_hashes_exact &= row["row_sha256"] == sha_json(core)
        expected = authority.get(row["field_path"])
        actual = stages[row["stage"]].get(row["field_path"])
        payload_evidence_exact &= row["expected_present"] == (
            expected is not None
        ) and row["actual_present"] == (actual is not None)
        if expected is not None:
            payload_evidence_exact &= (
                row["expected_dtype"] == expected.dtype.str
                and row["expected_shape"] == list(expected.shape)
                and row["expected_element_count"] == int(expected.size)
                and row["expected_byte_order"] == byte_order(expected)
                and row["expected_bytes_sha256"] == bytes_sha(expected)
            )
        if actual is not None:
            payload_evidence_exact &= (
                row["actual_dtype"] == actual.dtype.str
                and row["actual_shape"] == list(actual.shape)
                and row["actual_element_count"] == int(actual.size)
                and row["actual_byte_order"] == byte_order(actual)
                and row["actual_bytes_sha256"] == bytes_sha(actual)
            )
        mismatch = row["first_mismatch"]
        if mismatch is not None and expected is not None and actual is not None:
            flat_index = int(mismatch["flat_element_index"])
            mismatch_evidence_exact &= (
                mismatch["multi_index"]
                == list(np.unravel_index(flat_index, expected.shape))
                and mismatch["expected_uint_bit_pattern"]
                == bit_pattern(expected, flat_index)
                and mismatch["actual_uint_bit_pattern"]
                == bit_pattern(actual, flat_index)
            )
        exact = bool(row["bytes_exact"])
        flags = {
            "exact_fields": exact,
            "mismatching_fields": not exact,
            "missing_fields": row["expected_present"]
            and not row["actual_present"],
            "unexpected_fields": row["actual_present"]
            and not row["expected_present"],
            "dtype_mismatches": row["expected_present"]
            and row["actual_present"]
            and not row["dtype_exact"],
            "shape_mismatches": row["expected_present"]
            and row["actual_present"]
            and not row["shape_exact"],
            "byte_mismatches": row["expected_present"]
            and row["actual_present"]
            and not row["bytes_exact"],
        }
        counts["total_fields"] += 1
        category_counts[row["category"]]["total_fields"] += 1
        for key, flag in flags.items():
            counts[key] += int(flag)
            category_counts[row["category"]][key] += int(flag)
    original_unchanged = (
        sha_file(authority_path) == parent["parent_closure_file_sha256"]
        and all(
            key in stages["s3_authoritative_snapshot"]
            and expected.dtype
            == stages["s3_authoritative_snapshot"][key].dtype
            and expected.shape
            == stages["s3_authoritative_snapshot"][key].shape
            and bytes_sha(expected)
            == bytes_sha(stages["s3_authoritative_snapshot"][key])
            for key, expected in authority.items()
        )
    )
    formal_files = [
        path for path in (S / "s4_formal_execution").rglob("*") if path.is_file()
    ]
    checks = {
        "execution_count_exactly_one": lock["execution_count"] == 1
        and manifest["execution_count"] == 1,
        "field_sequence_complete": observed_sequence == expected_sequence,
        "row_canonical_hashes_exact": row_hashes_exact,
        "payload_field_hashes_exact": payload_evidence_exact,
        "first_mismatch_indices_and_bits_exact": mismatch_evidence_exact,
        "counts_exact": dict(counts) == inventory["counts"],
        "category_counts_exact": {
            key: dict(value) for key, value in sorted(category_counts.items())
        }
        == inventory["category_counts"],
        "rows_canonical_hash_exact": sha_file(ROWS)
        == inventory["field_inventory_sha256"],
        "original_closure_bytes_unchanged": original_unchanged,
        "manifest_files_exact": all(
            (ROOT / item["path"]).is_file()
            and sha_file(ROOT / item["path"]) == item["sha256"]
            for item in manifest["files"]
        ),
        "formal_s4_zero": len(formal_files) == 0,
        "provider_candidate_outcome_zero": inventory["provider_inferences"] == 0
        and inventory["candidate_executions"] == 0
        and inventory["candidate_outcome_reads"] == 0,
        "r4_has_no_root_cause": inventory["root_cause_classification"]
        == "NOT_GENERATED_IN_R4",
    }
    report = {
        "schema_version": "c3g_p1_s3_s6_r5_inventory_validation_v1",
        "status": (
            "P1_S3_S6_R5_INVENTORY_VALIDATION_PASS"
            if all(checks.values())
            else "P1_S3_S6_R5_INVENTORY_VALIDATION_FAILED"
        ),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "inventory_rows": len(rows),
        "category_counts": {
            key: dict(value) for key, value in sorted(category_counts.items())
        },
        "formal_s4_branches": 0,
        "provider_inferences": 0,
        "candidate_executions": 0,
        "outcome_reads": 0,
        "imports_diagnostic_or_inventory_builder": False,
        "source_sha256": {
            "inventory": sha_file(INVENTORY),
            "rows": sha_file(ROWS),
            "manifest": sha_file(MANIFEST),
            "validator": sha_file(Path(__file__)),
        },
    }
    report["validation_sha256"] = sha_json(report)
    atomic_json(OUT, report)
    print(report["status"])
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
