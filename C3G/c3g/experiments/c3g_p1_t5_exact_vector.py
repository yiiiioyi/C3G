"""Canonical byte-exact perturbation-vector authority for P1-T5 V3 recovery."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


PROTOCOL_VERSION = "P1_T5_V3_EXACT_VECTOR_CONTRACT_V1"


class ExactPerturbationVectorError(RuntimeError):
    pass


@dataclass(frozen=True)
class FrozenExactPerturbation:
    parent_id: str
    vector: np.ndarray
    vector_sha256: str
    vector_file_sha256: str
    uint64_bit_patterns: tuple[int, int, int]
    semantic_magnitude_m: float
    expected_parent_closure_sha256: str
    expected_parent_observation_sha256: str
    contract_sha256: str


def _default_contract() -> Path:
    root = Path(__file__).resolve().parents[2]
    return (
        root
        / "outputs/c3g_p1_task_perturbation_feasibility_v1"
        / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
    )


def _raw_sha256(vector: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(vector).tobytes(order="C")).hexdigest()


def load_frozen_exact_perturbation_vector(
    parent_id: str,
    *,
    contract_path: Path | None = None,
    expected_protocol_version: str = PROTOCOL_VERSION,
    expected_vector_sha256: str | None = None,
    expected_magnitude_m: float | None = None,
    expected_parent_closure_sha256: str | None = None,
) -> FrozenExactPerturbation:
    """Load one frozen vector; reconstruction or tolerance repair is forbidden."""

    path = Path(contract_path) if contract_path is not None else _default_contract()
    contract = json.loads(path.read_text())
    if contract.get("contract_sha256") != sha256_json(
        {key: value for key, value in contract.items() if key != "contract_sha256"}
    ):
        raise ExactPerturbationVectorError("contract self-hash mismatch")
    if contract.get("status") != "P1_T5_V3_EXACT_VECTOR_CONTRACT_FROZEN":
        raise ExactPerturbationVectorError("contract is not frozen")
    if contract.get("protocol_version") != expected_protocol_version:
        raise ExactPerturbationVectorError("protocol version mismatch")
    records = {
        str(record["parent_id"]): record for record in contract.get("parents", [])
    }
    if parent_id not in records:
        raise ExactPerturbationVectorError("parent ID not present in contract")
    record = records[parent_id]
    if record["parent_id"] != parent_id:
        raise ExactPerturbationVectorError("parent ID mismatch")
    vector_path = path.parent / record["vector_file"]
    if sha256_file(vector_path) != record["vector_file_sha256"]:
        raise ExactPerturbationVectorError("vector file hash mismatch")
    vector = np.load(vector_path, allow_pickle=False)
    if vector.dtype.str != "<f8":
        raise ExactPerturbationVectorError("vector dtype/byte-order mismatch")
    if vector.shape != (3,):
        raise ExactPerturbationVectorError("vector shape mismatch")
    if not vector.flags.c_contiguous:
        raise ExactPerturbationVectorError("vector is not C-contiguous")
    if _raw_sha256(vector) != record["vector_sha256"]:
        raise ExactPerturbationVectorError("vector byte hash mismatch")
    bits = tuple(int(value) for value in vector.view(np.uint64))
    if bits != tuple(int(value) for value in record["uint64_bit_patterns"]):
        raise ExactPerturbationVectorError("vector bit-pattern mismatch")
    if expected_vector_sha256 is not None and (
        expected_vector_sha256 != record["vector_sha256"]
    ):
        raise ExactPerturbationVectorError("expected vector hash mismatch")
    if expected_magnitude_m is not None and (
        np.float64(expected_magnitude_m).view(np.uint64)
        != np.float64(record["semantic_magnitude_m"]).view(np.uint64)
    ):
        raise ExactPerturbationVectorError("expected magnitude mismatch")
    if expected_parent_closure_sha256 is not None and (
        expected_parent_closure_sha256
        != record["expected_parent_closure_sha256"]
    ):
        raise ExactPerturbationVectorError("expected closure hash mismatch")
    vector.setflags(write=False)
    return FrozenExactPerturbation(
        parent_id=parent_id,
        vector=vector,
        vector_sha256=record["vector_sha256"],
        vector_file_sha256=record["vector_file_sha256"],
        uint64_bit_patterns=bits,
        semantic_magnitude_m=float(record["semantic_magnitude_m"]),
        expected_parent_closure_sha256=record[
            "expected_parent_closure_sha256"
        ],
        expected_parent_observation_sha256=record[
            "expected_parent_observation_sha256"
        ],
        contract_sha256=contract["contract_sha256"],
    )


def validate_runtime_vector(
    parent_id: str,
    vector: np.ndarray,
    *,
    contract_path: Path | None = None,
) -> None:
    """Reject any runtime normalization, conversion, clipping, or rounding."""

    frozen = load_frozen_exact_perturbation_vector(
        parent_id, contract_path=contract_path
    )
    candidate = np.asarray(vector)
    if (
        candidate.dtype.str != "<f8"
        or candidate.shape != (3,)
        or not candidate.flags.c_contiguous
        or _raw_sha256(candidate) != frozen.vector_sha256
    ):
        raise ExactPerturbationVectorError("runtime vector differs from frozen bytes")
