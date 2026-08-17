"""Atomic writer for immutable same-lineage parent-state bundles."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.fresh_lineage import FreshLineageIdentity
from c3g.utils.hashing import sha256_file, sha256_json


ARRAY_FILES = {
    "snapshot_hash": "snapshot.npy",
    "observation_hash": "observation.npy",
    "raw_action_chunk_hash": "raw_action_chunks.npy",
    "postprocessed_action_chunk_hash": "postprocessed_action_chunks.npy",
    "executed_action_prefix_hash": "executed_action_prefix.npy",
}

REAL_SAFETY_ARRAY_FILES = {
    "before_safety_action_chunk_hash": "before_safety_action_chunks.npy",
    "after_safety_action_chunk_hash": "after_safety_action_chunks.npy",
}

REAL_BASE_ENVIRONMENT_ACTION_FILE = {
    "base_environment_action_chunk_hash": "base_environment_action_chunk.npy",
}


class AtomicBundleError(RuntimeError):
    pass


class AtomicBundleWriter:
    def __init__(self, collection_root: Path | str) -> None:
        self.root = Path(collection_root)
        (self.root / "bundles").mkdir(parents=True, exist_ok=True)

    def write_parent_bundle(
        self,
        *,
        identity: FreshLineageIdentity,
        task_id: str,
        episode_seed: int,
        decision_step: int,
        parent_state_id: str,
        snapshot: np.ndarray,
        observation: np.ndarray,
        raw_actions: np.ndarray,
        postprocessed_actions: np.ndarray,
        executed_prefix: np.ndarray,
        before_safety_actions: np.ndarray | None = None,
        after_safety_actions: np.ndarray | None = None,
        base_environment_action: np.ndarray | None = None,
        extra_metadata: Mapping[str, Any] | None = None,
        timestamp: str | None = None,
        debug_labels: tuple[str, ...] = ("DEBUG_ONLY", "NOT_FOR_PAPER", "MOCK_POLICY"),
    ) -> dict[str, Any]:
        parent = str(parent_state_id).strip()
        if not parent or parent.upper() == "UNKNOWN":
            raise AtomicBundleError("parent_state_id must be explicit")
        final = self.root / "bundles" / parent
        if final.exists():
            manifest = json.loads((final / "bundle_manifest.json").read_text(encoding="utf-8"))
            if manifest.get("lineage_id") != identity.lineage_id:
                raise AtomicBundleError("resume lineage mismatch")
            return manifest

        temporary = self.root / "bundles" / f".tmp-{parent}"
        if temporary.exists():
            shutil.rmtree(temporary)
        temporary.mkdir(parents=True)
        arrays = {
            "snapshot_hash": np.asarray(snapshot),
            "observation_hash": np.asarray(observation),
            "raw_action_chunk_hash": np.asarray(raw_actions, dtype=np.float64),
            "postprocessed_action_chunk_hash": np.asarray(postprocessed_actions, dtype=np.float64),
            "executed_action_prefix_hash": np.asarray(executed_prefix, dtype=np.float64),
        }
        safety_arrays: dict[str, np.ndarray] = {}
        if (before_safety_actions is None) != (after_safety_actions is None):
            raise AtomicBundleError("before/after safety arrays must be supplied together")
        if before_safety_actions is not None:
            safety_arrays = {
                "before_safety_action_chunk_hash": np.asarray(
                    before_safety_actions, dtype=np.float64
                ),
                "after_safety_action_chunk_hash": np.asarray(
                    after_safety_actions, dtype=np.float64
                ),
            }
        if arrays["raw_action_chunk_hash"].shape != arrays["postprocessed_action_chunk_hash"].shape:
            raise AtomicBundleError("raw/postprocessed action shapes differ")
        if arrays["raw_action_chunk_hash"].ndim != 3:
            raise AtomicBundleError("policy action arrays must be [N, chunk, dim]")
        policy_action_count = int(arrays["raw_action_chunk_hash"].shape[0])
        candidate_count = (
            int(safety_arrays["before_safety_action_chunk_hash"].shape[0])
            if safety_arrays
            else policy_action_count
        )
        expected_prefix_shape = (
            candidate_count,
            identity.execution_prefix,
            arrays["postprocessed_action_chunk_hash"].shape[2],
        )
        if arrays["executed_action_prefix_hash"].shape != expected_prefix_shape:
            raise AtomicBundleError("executed prefix shape mismatch")
        expected_candidate_shape = (
            candidate_count,
            identity.chunk_size,
            arrays["postprocessed_action_chunk_hash"].shape[2],
        )
        if any(value.shape != expected_candidate_shape for value in safety_arrays.values()):
            raise AtomicBundleError("before/after safety action shape mismatch")
        if safety_arrays and not np.array_equal(
            arrays["executed_action_prefix_hash"],
            safety_arrays["after_safety_action_chunk_hash"][:, : identity.execution_prefix],
        ):
            raise AtomicBundleError("executed prefix must match after-safety actions")
        base_environment_array = None
        if base_environment_action is not None:
            base_environment_array = np.asarray(base_environment_action, dtype=np.float64)
            expected_base_shape = (
                identity.chunk_size,
                arrays["postprocessed_action_chunk_hash"].shape[2],
            )
            if base_environment_array.shape != expected_base_shape:
                raise AtomicBundleError("base environment action shape mismatch")
            if safety_arrays and not np.array_equal(
                base_environment_array,
                safety_arrays["before_safety_action_chunk_hash"][0],
            ):
                raise AtomicBundleError("base environment action must equal candidate index 0")
        finite_values = [*arrays.values(), *safety_arrays.values()]
        if base_environment_array is not None:
            finite_values.append(base_environment_array)
        if not all(
            np.isfinite(value).all()
            for value in finite_values
        ):
            raise AtomicBundleError("bundle arrays must be finite")
        for field, filename in ARRAY_FILES.items():
            np.save(temporary / filename, arrays[field], allow_pickle=False)
        for field, filename in REAL_SAFETY_ARRAY_FILES.items():
            if field in safety_arrays:
                np.save(temporary / filename, safety_arrays[field], allow_pickle=False)
        if base_environment_array is not None:
            np.save(
                temporary / REAL_BASE_ENVIRONMENT_ACTION_FILE["base_environment_action_chunk_hash"],
                base_environment_array,
                allow_pickle=False,
            )

        file_hashes = {field: sha256_file(temporary / name) for field, name in ARRAY_FILES.items()}
        file_hashes.update(
            {
                field: sha256_file(temporary / filename)
                for field, filename in REAL_SAFETY_ARRAY_FILES.items()
                if field in safety_arrays
            }
        )
        if base_environment_array is not None:
            file_hashes["base_environment_action_chunk_hash"] = sha256_file(
                temporary / REAL_BASE_ENVIRONMENT_ACTION_FILE["base_environment_action_chunk_hash"]
            )
        manifest: dict[str, Any] = {
            **identity.to_dict(),
            "task_id": str(task_id),
            "episode_seed": int(episode_seed),
            "decision_step": int(decision_step),
            "parent_state_id": parent,
            **file_hashes,
            "timestamp": timestamp or datetime.now(timezone.utc).isoformat(),
            "debug_labels": list(debug_labels),
            "candidate_count": candidate_count,
            "policy_action_count": policy_action_count,
            "action_dim": int(arrays["raw_action_chunk_hash"].shape[2]),
            "file_names": {
                **ARRAY_FILES,
                **{
                    field: filename
                    for field, filename in REAL_SAFETY_ARRAY_FILES.items()
                    if field in safety_arrays
                },
                **(
                    REAL_BASE_ENVIRONMENT_ACTION_FILE
                    if base_environment_array is not None
                    else {}
                ),
            },
            "bundle_complete": True,
        }
        if extra_metadata:
            protected = set(manifest) | {"bundle_sha256"}
            collision = protected.intersection(extra_metadata)
            if collision:
                raise AtomicBundleError(
                    f"extra metadata collides with manifest fields: {sorted(collision)}"
                )
            manifest.update(dict(extra_metadata))
        manifest["bundle_sha256"] = sha256_json(manifest)
        (temporary / "bundle_manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        temporary.replace(final)
        return manifest
