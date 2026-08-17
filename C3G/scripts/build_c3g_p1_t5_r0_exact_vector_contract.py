#!/usr/bin/env python3
"""Recover and freeze the exact D4-T4 applied perturbation vectors."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
T4 = P1 / "p1_t4_d4_t4_final_validation_v1"
VECTOR_DIR = P1 / "p1_t5_r0_exact_vectors_v1"
CONTRACT = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
ROOT_CAUSE = P1 / "P1_T5_R0_ROOT_CAUSE_AND_AUTHORITY_ROUTE.json"
PROTOCOL_VERSION = "P1_T5_V3_EXACT_VECTOR_CONTRACT_V1"


def atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def raw_sha(vector: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(vector).tobytes(order="C")).hexdigest()


def main() -> int:
    if CONTRACT.exists() or ROOT_CAUSE.exists() or VECTOR_DIR.exists():
        raise SystemExit("P1_T5_R0_EXACT_VECTOR_OUTPUT_NOT_FRESH")
    report_path = T4 / "P1_T4_D4_T4_FINAL_REPORT.json"
    validation_path = T4 / "P1_T4_D4_T4_INDEPENDENT_VALIDATION.json"
    helper_path = ROOT / "scripts/run_c3g_p1_t4_d4_bounded_bisection.py"
    report = json.loads(report_path.read_text())
    validation = json.loads(validation_path.read_text())
    if (
        report["status"] != "P1_PERTURBATION_RANGE_FROZEN"
        or validation["status"] != "PASS"
        or report["source_sha256"]["passive_execution_helper"]
        != sha256_file(helper_path)
        or report["source_sha256"]["inventory"] != sha256_file(INVENTORY)
    ):
        raise SystemExit("P1_T5_R0_D4_AUTHORITY_DRIFT")

    inventory = [
        json.loads(line) for line in INVENTORY.read_text().splitlines() if line.strip()
    ]
    VECTOR_DIR.mkdir(parents=True)
    records = []
    comparisons = []
    for item in inventory:
        parent_id = item["pilot_parent_id"]
        serialized = np.asarray(item["translation_xyz_m"], dtype=np.float64)
        direction = serialized / float(np.linalg.norm(serialized))
        applied = np.ascontiguousarray(
            direction * float(item["magnitude_m"]), dtype=np.float64
        )
        vector_path = VECTOR_DIR / f"{parent_id}.npy"
        np.save(vector_path, applied, allow_pickle=False)
        proof_path = T4 / "parents" / parent_id / "probe_summary.json"
        proof = json.loads(proof_path.read_text())
        repeats = proof["repeat_summaries"]
        closures = {row["parent_state_closure_sha256"] for row in repeats}
        observations = {row["parent_observation_sha256"] for row in repeats}
        if (
            len(repeats) != 3
            or len(closures) != 1
            or len(observations) != 1
            or not all(row["restore_exact"] for row in repeats)
        ):
            raise SystemExit(f"P1_T5_R0_D4_PARENT_AUTHORITY_FAIL:{parent_id}")
        record = {
            "parent_id": parent_id,
            "range_version": item["range_version"],
            "parent_spec_sha256": item["parent_spec_sha256"],
            "canonical_row": int(item["canonical_row"]),
            "perturbation_type": item["perturbation_type"],
            "semantic_direction": direction.tolist(),
            "semantic_magnitude_m": float(item["magnitude_m"]),
            "dtype": "float64",
            "numpy_dtype_str": applied.dtype.str,
            "shape": [3],
            "memory_order": "C",
            "vector_file": str(vector_path.relative_to(P1)),
            "vector_file_sha256": sha256_file(vector_path),
            "vector_sha256": raw_sha(applied),
            "uint64_bit_patterns": [
                int(value) for value in applied.view(np.uint64)
            ],
            "expected_parent_closure_sha256": next(iter(closures)),
            "expected_parent_observation_sha256": next(iter(observations)),
            "d4_t4_source_artifact": str(proof_path.relative_to(P1)),
            "d4_t4_source_artifact_sha256": sha256_file(proof_path),
            "d4_t4_helper_sha256": sha256_file(helper_path),
        }
        records.append(record)
        comparisons.append(
            {
                "parent_id": parent_id,
                "inventory_direction": direction.tolist(),
                "inventory_magnitude_m": float(item["magnitude_m"]),
                "d4_t4_exact_applied_vector_uint64": record[
                    "uint64_bit_patterns"
                ],
                "d4_t4_exact_applied_vector_sha256": record["vector_sha256"],
                "formal_serialized_vector_uint64": [
                    int(value) for value in serialized.view(np.uint64)
                ],
                "formal_serialized_vector_sha256": raw_sha(serialized),
                "dtype": applied.dtype.str,
                "shape": list(applied.shape),
                "memory_order": "C",
                "bit_exact_equal": bool(np.array_equal(applied, serialized)),
                "maximum_component_delta_m": float(
                    np.max(np.abs(applied - serialized))
                ),
                "expected_closure_source": str(proof_path.relative_to(P1)),
                "expected_parent_closure_sha256": next(iter(closures)),
            }
        )
    records.sort(key=lambda row: row["parent_id"])
    comparisons.sort(key=lambda row: row["parent_id"])
    route_a = (
        len(records) == 18
        and all(record["numpy_dtype_str"] == "<f8" for record in records)
        and all(record["shape"] == [3] for record in records)
        and all(record["d4_t4_helper_sha256"] == sha256_file(helper_path) for record in records)
    )
    root_cause = {
        "schema_version": "c3g_p1_t5_r0_root_cause_authority_v1",
        "status": "PERTURBATION_VECTOR_RECONSTRUCTION_CONTRACT_MISMATCH",
        "authority_route": "ROUTE_A_EXACT_D4_VECTOR_RECOVERABLE"
        if route_a
        else "P1_T5_V3_RECONSTRUCTION_AUTHORITY_INSUFFICIENT_NEW_PARENT_VERSION_REQUIRED",
        "unique_root_cause": (
            "D4-T4 normalized each float64 inventory vector and multiplied it by "
            "the semantic magnitude before application, while the formal runner "
            "passed the serialized inventory vector directly."
        ),
        "comparisons": comparisons,
        "parents_compared": len(comparisons),
        "serialized_vectors_bit_exact_to_d4_applied": sum(
            row["bit_exact_equal"] for row in comparisons
        ),
        "source_sha256": {
            "t0_lock": sha256_file(P1 / "P1_T5_R0_T0_FAILURE_EVIDENCE_LOCK.json"),
            "inventory": sha256_file(INVENTORY),
            "d4_t4_report": sha256_file(report_path),
            "d4_t4_validation": sha256_file(validation_path),
            "d4_t4_helper": sha256_file(helper_path),
        },
    }
    root_cause["audit_sha256"] = sha256_json(root_cause)
    atomic_json(ROOT_CAUSE, root_cause)
    if not route_a:
        raise SystemExit("P1_T5_R0_ROUTE_B_AUTHORITY_INSUFFICIENT")

    contract = {
        "schema_version": "c3g_p1_t5_r0_exact_vector_contract_v1",
        "status": "P1_T5_V3_EXACT_VECTOR_CONTRACT_FROZEN",
        "protocol_version": PROTOCOL_VERSION,
        "execution_authority": "binary_npy_sidecar_only",
        "parents": records,
        "rules": {
            "exact_applied_vector_is_unique_execution_authority": True,
            "direction_and_magnitude_are_descriptive_only": True,
            "runtime_normalization_forbidden": True,
            "runtime_direction_times_magnitude_reconstruction_forbidden": True,
            "json_decimal_execution_input_forbidden": True,
            "float32_conversion_forbidden": True,
            "clipping_rounding_tolerance_repair_forbidden": True,
        },
        "formal_k8_branches": 0,
        "candidate_execution": 0,
        "provider_inference_requests": 0,
        "outcomes_read": 0,
        "automatic_retry": 0,
        "source_sha256": {
            "root_cause_audit": sha256_file(ROOT_CAUSE),
            "inventory": sha256_file(INVENTORY),
            "d4_t4_report": sha256_file(report_path),
            "d4_t4_validation": sha256_file(validation_path),
            "d4_t4_helper": sha256_file(helper_path),
        },
    }
    contract["contract_sha256"] = sha256_json(contract)
    atomic_json(CONTRACT, contract)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
