"""Strict validation for fresh same-parent lineage bundles."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.atomic_bundle_writer import ARRAY_FILES, REAL_SAFETY_ARRAY_FILES
from c3g.utils.hashing import sha256_file, sha256_json


REQUIRED_FIELDS = (
    "lineage_id",
    "checkpoint_revision",
    "checkpoint_immutable_hash",
    "preprocessor_hash",
    "postprocessor_hash",
    "normalization_id",
    "policy_provider_type",
    "policy_endpoint_identity",
    "policy_protocol_version",
    "action_space",
    "chunk_size",
    "execution_prefix",
    "task_id",
    "episode_seed",
    "decision_step",
    "parent_state_id",
    "snapshot_hash",
    "observation_hash",
    "raw_action_chunk_hash",
    "postprocessed_action_chunk_hash",
    "executed_action_prefix_hash",
    "environment_versions",
    "collector_code_commit",
    "collector_config_hash",
    "timestamp",
    "bundle_sha256",
)


class FreshLineageValidationError(RuntimeError):
    pass


def _unknown(value: Any) -> bool:
    if isinstance(value, str):
        return not value.strip() or value.strip().upper() == "UNKNOWN"
    return value is None


def validate_parent_bundle(
    bundle_dir: Path | str, *, expected_lineage_id: str | None = None
) -> dict[str, Any]:
    directory = Path(bundle_dir)
    manifest_path = directory / "bundle_manifest.json"
    if not manifest_path.is_file():
        raise FreshLineageValidationError("bundle manifest missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for field in REQUIRED_FIELDS:
        if field not in manifest or _unknown(manifest[field]):
            raise FreshLineageValidationError(f"required field missing or UNKNOWN: {field}")
    if expected_lineage_id is not None and manifest["lineage_id"] != expected_lineage_id:
        raise FreshLineageValidationError("lineage mismatch")
    if manifest.get("bundle_complete") is not True:
        raise FreshLineageValidationError("bundle is not complete")
    for field, filename in ARRAY_FILES.items():
        path = directory / filename
        if not path.is_file() or sha256_file(path) != manifest[field]:
            raise FreshLineageValidationError(f"file hash mismatch: {field}")
    raw = np.load(directory / ARRAY_FILES["raw_action_chunk_hash"], allow_pickle=False)
    post = np.load(directory / ARRAY_FILES["postprocessed_action_chunk_hash"], allow_pickle=False)
    executed = np.load(directory / ARRAY_FILES["executed_action_prefix_hash"], allow_pickle=False)
    policy_action_count = int(manifest.get("policy_action_count", manifest["candidate_count"]))
    policy_shape = (policy_action_count, manifest["chunk_size"], manifest["action_dim"])
    if raw.shape != policy_shape or post.shape != policy_shape:
        raise FreshLineageValidationError("action array shape mismatch")
    prefix_shape = (manifest["candidate_count"], manifest["execution_prefix"], manifest["action_dim"])
    if executed.shape != prefix_shape:
        raise FreshLineageValidationError("executed prefix shape mismatch")
    executable = post
    after_field = "after_safety_action_chunk_hash"
    if after_field in manifest:
        after_path = directory / REAL_SAFETY_ARRAY_FILES[after_field]
        if not after_path.is_file() or sha256_file(after_path) != manifest[after_field]:
            raise FreshLineageValidationError(f"file hash mismatch: {after_field}")
        executable = np.load(after_path, allow_pickle=False)
        expected_candidate_shape = (
            manifest["candidate_count"],
            manifest["chunk_size"],
            manifest["action_dim"],
        )
        if executable.shape != expected_candidate_shape:
            raise FreshLineageValidationError("after-safety action shape mismatch")
    if not np.array_equal(executed, executable[:, : manifest["execution_prefix"]]):
        raise FreshLineageValidationError("executed prefix identity mismatch")
    claimed_bundle_hash = manifest.pop("bundle_sha256")
    if sha256_json(manifest) != claimed_bundle_hash:
        raise FreshLineageValidationError("bundle SHA256 mismatch")
    manifest["bundle_sha256"] = claimed_bundle_hash
    return manifest


def validate_collection(
    collection_root: Path | str, *, strict: bool = True
) -> dict[str, Any]:
    root = Path(collection_root)
    bundle_dirs = sorted(
        path.parent
        for path in (root / "bundles").glob("*/bundle_manifest.json")
        if not path.parent.name.startswith(".tmp-")
    )
    if not bundle_dirs:
        raise FreshLineageValidationError("collection has no complete bundles")
    manifests = [validate_parent_bundle(path) for path in bundle_dirs]
    lineage_ids = {item["lineage_id"] for item in manifests}
    parent_ids = [item["parent_state_id"] for item in manifests]
    if strict and len(lineage_ids) != 1:
        raise FreshLineageValidationError("cross-lineage collection merge detected")
    if len(parent_ids) != len(set(parent_ids)):
        raise FreshLineageValidationError("duplicate parent state detected")
    report = {
        "schema_version": "c3g_fresh_lineage_validation_v1",
        "status": "PASS",
        "strict": bool(strict),
        "bundle_count": len(manifests),
        "candidate_count": sum(int(item["candidate_count"]) for item in manifests),
        "lineage_ids": sorted(lineage_ids),
        "debug_only": all("DEBUG_ONLY" in item.get("debug_labels", []) for item in manifests),
        "not_for_paper": all("NOT_FOR_PAPER" in item.get("debug_labels", []) for item in manifests),
        "mock_policy": all("MOCK_POLICY" in item.get("debug_labels", []) for item in manifests),
    }
    return report
