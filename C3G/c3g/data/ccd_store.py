"""Atomic, independently readable storage for C3G counterfactual branch records."""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from c3g.types import BranchOutcome, CandidateSet, ParentStateRecord
from c3g.utils.hashing import sha256_file, sha256_json


CCD_SCHEMA_VERSION = "c3g_ccd_v1"


class CCDStoreError(RuntimeError):
    pass


def _semantic_payload(
    parent: ParentStateRecord,
    candidates: CandidateSet,
    outcomes: Sequence[BranchOutcome],
    lineage_id: str,
    debug_labels: Sequence[str],
) -> dict[str, Any]:
    return {
        "schema_version": CCD_SCHEMA_VERSION,
        "lineage_id": str(lineage_id),
        "parent": {
            "parent_state_id": parent.parent_state_id,
            "task_id": parent.task_id,
            "episode_seed": parent.episode_seed,
            "decision_step": parent.decision_step,
            "instruction": parent.instruction,
            "sim_state_hash": parent.sim_state_hash,
            "observations": [
                {
                    "sensor": ref.sensor,
                    "path": str(ref.path),
                    "sha256": ref.sha256,
                    "shape": list(ref.shape),
                    "dtype": ref.dtype,
                }
                for ref in parent.observation_refs
            ],
        },
        "candidates": [
            {
                "candidate_id": candidate.candidate_id,
                "family": candidate.family,
                "valid": candidate.valid,
                "invalid_reason": candidate.invalid_reason,
                "parameters": candidate.parameters,
                "before_values": candidate.before_safety.values.tolist(),
                "after_values": (
                    candidate.after_safety.values.tolist()
                    if candidate.after_safety is not None
                    else None
                ),
                "action_space": candidate.before_safety.action_space,
                "normalization_id": candidate.before_safety.normalization_id,
            }
            for candidate in candidates.candidates
        ],
        "outcomes": [asdict(outcome) for outcome in outcomes],
        "debug_labels": list(debug_labels),
    }


class CCDStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        (self.root / "parents").mkdir(parents=True, exist_ok=True)

    def write_parent(
        self,
        *,
        parent: ParentStateRecord,
        candidates: CandidateSet,
        outcomes: Sequence[BranchOutcome],
        lineage_id: str,
        debug_labels: Sequence[str] = (),
    ) -> dict[str, Any]:
        if candidates.parent_state_id != parent.parent_state_id:
            raise CCDStoreError("candidate parent mismatch")
        candidate_ids = {candidate.candidate_id for candidate in candidates.candidates}
        if any(
            outcome.parent_state_id != parent.parent_state_id
            or outcome.candidate_id not in candidate_ids
            for outcome in outcomes
        ):
            raise CCDStoreError("outcome parent/candidate mismatch")
        semantic = _semantic_payload(parent, candidates, outcomes, lineage_id, debug_labels)
        fingerprint = sha256_json(semantic)
        final = self.root / "parents" / parent.parent_state_id
        if final.exists():
            existing = self.validate_parent(final)
            if existing["record_fingerprint"] != fingerprint:
                raise CCDStoreError("duplicate parent state has conflicting content")
            return existing

        temporary = self.root / "parents" / f".tmp-{parent.parent_state_id}"
        if temporary.exists():
            shutil.rmtree(temporary)
        temporary.mkdir(parents=True)
        arrays: dict[str, np.ndarray] = {}
        metadata_candidates = []
        for index, candidate in enumerate(candidates.candidates):
            before_key = f"candidate_{index}_before"
            after_key = f"candidate_{index}_after" if candidate.after_safety is not None else ""
            arrays[before_key] = np.asarray(candidate.before_safety.values)
            if after_key:
                arrays[after_key] = np.asarray(candidate.after_safety.values)
            metadata_candidates.append(
                {
                    "candidate_id": candidate.candidate_id,
                    "family": candidate.family,
                    "valid": candidate.valid,
                    "invalid_reason": candidate.invalid_reason,
                    "parameters": candidate.parameters,
                    "before_array_key": before_key,
                    "after_array_key": after_key,
                    "action_space": candidate.before_safety.action_space,
                    "normalization_id": candidate.before_safety.normalization_id,
                    "shape": list(candidate.before_safety.shape),
                }
            )
        np.savez(temporary / "candidate_arrays.npz", **arrays)
        metadata = {
            "schema_version": CCD_SCHEMA_VERSION,
            "lineage_id": str(lineage_id),
            "record_fingerprint": fingerprint,
            "parent": semantic["parent"],
            "candidates": metadata_candidates,
            "outcomes": semantic["outcomes"],
            "debug_labels": list(debug_labels),
        }
        (temporary / "metadata.json").write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        integrity = {
            "metadata_sha256": sha256_file(temporary / "metadata.json"),
            "candidate_arrays_sha256": sha256_file(temporary / "candidate_arrays.npz"),
        }
        integrity["record_sha256"] = sha256_json(integrity)
        (temporary / "integrity.json").write_text(
            json.dumps(integrity, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        temporary.replace(final)
        return self.validate_parent(final)

    def validate_parent(self, directory: Path | str) -> dict[str, Any]:
        path = Path(directory)
        metadata_path = path / "metadata.json"
        arrays_path = path / "candidate_arrays.npz"
        integrity_path = path / "integrity.json"
        if not all(item.is_file() for item in (metadata_path, arrays_path, integrity_path)):
            raise CCDStoreError("incomplete parent record")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        integrity = json.loads(integrity_path.read_text(encoding="utf-8"))
        if metadata.get("schema_version") != CCD_SCHEMA_VERSION:
            raise CCDStoreError("CCD schema mismatch")
        actual = {
            "metadata_sha256": sha256_file(metadata_path),
            "candidate_arrays_sha256": sha256_file(arrays_path),
        }
        if any(integrity.get(key) != value for key, value in actual.items()):
            raise CCDStoreError("CCD integrity hash mismatch")
        if integrity.get("record_sha256") != sha256_json(actual):
            raise CCDStoreError("CCD record hash mismatch")
        with np.load(arrays_path, allow_pickle=False) as arrays:
            for candidate in metadata["candidates"]:
                before = candidate["before_array_key"]
                after = candidate["after_array_key"]
                if before not in arrays or list(arrays[before].shape) != candidate["shape"]:
                    raise CCDStoreError("candidate before array missing or shape mismatch")
                if after and (after not in arrays or arrays[after].shape != arrays[before].shape):
                    raise CCDStoreError("candidate after array missing or shape mismatch")
        return metadata

    def load_parent(self, parent_state_id: str) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
        directory = self.root / "parents" / str(parent_state_id)
        metadata = self.validate_parent(directory)
        with np.load(directory / "candidate_arrays.npz", allow_pickle=False) as data:
            arrays = {key: np.array(data[key], copy=True) for key in data.files}
        return metadata, arrays
