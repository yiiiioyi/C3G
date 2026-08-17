"""Read-only canonicalization of legacy action caches and paired snapshots."""

from __future__ import annotations

import csv
import json
import shlex
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json
from c3g.utils.logging import atomic_write_json


STATUSES = {"VALID", "QUARANTINED", "INVALID", "UNKNOWN"}
BLOCKED_PATH_TOKENS = (
    "formal_heldout",
    "heldout",
    "held_out",
    "held-out",
    "combined_integrity",
)
MANIFEST_FIELDS = (
    "source_path",
    "source_repo",
    "task_id",
    "episode_seed",
    "decision_step",
    "parent_state_id",
    "candidate_index",
    "checkpoint_id",
    "normalization_id",
    "action_space",
    "action_stage",
    "action_shape",
    "dtype",
    "finite",
    "min_value",
    "max_value",
    "execution_prefix",
    "snapshot_path",
    "observation_hash",
    "file_hash",
    "provenance_status",
    "provenance_reasons",
)


def _atomic_write_csv(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in MANIFEST_FIELDS})
    temporary.replace(path)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _extract_option(command_line: str, option: str) -> str:
    try:
        tokens = shlex.split(command_line)
    except ValueError:
        return ""
    try:
        index = tokens.index(option)
    except ValueError:
        return ""
    return tokens[index + 1] if index + 1 < len(tokens) else ""


def _processor_identity(checkpoint_path: str) -> tuple[str, str]:
    if not checkpoint_path:
        return "unknown", "unknown"
    root = Path(checkpoint_path)
    config_path = root / "config.json"
    post_path = root / "policy_postprocessor.json"
    if not config_path.is_file():
        checkpoint_id = "unknown"
    else:
        checkpoint_id = "legacy_checkpoint:" + sha256_json(
            {"path": str(root), "config_sha256": sha256_file(config_path)}
        )
    if not post_path.is_file():
        return checkpoint_id, "unknown"
    try:
        post = json.loads(post_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return checkpoint_id, "unknown"
    state_hashes = {}
    for step in post.get("steps", []):
        state_file = step.get("state_file") if isinstance(step, dict) else None
        if state_file:
            state_path = root / str(state_file)
            if not state_path.is_file():
                return checkpoint_id, "unknown"
            state_hashes[str(state_file)] = sha256_file(state_path)
    normalization_id = "legacy_postprocessor:" + sha256_json(
        {"config_sha256": sha256_file(post_path), "state_sha256": state_hashes}
    )
    return checkpoint_id, normalization_id


def _checksum_from_report(report_path: str, target_path: str) -> str:
    if not report_path:
        return ""
    try:
        rows = json.loads(Path(report_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    target_resolved = str(Path(target_path).resolve()) if target_path else ""
    for row in rows if isinstance(rows, list) else []:
        if str(Path(str(row.get("path", ""))).resolve()) == target_resolved:
            return str(row.get("sha256", ""))
    return ""


def _episode_metadata(path: Path) -> dict[str, dict[str, Any]]:
    metadata: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            try:
                episode = json.loads(line)
            except json.JSONDecodeError:
                continue
            command_line = str(episode.get("command_line", ""))
            checkpoint_path = _extract_option(command_line, "--policy-path")
            checkpoint_id, normalization_id = _processor_identity(checkpoint_path)
            execution_prefix = episode.get("method_config", {}).get("execution_horizon", "")
            for decision in episode.get("decisions", []):
                raw_path = str(decision.get("raw_candidate_chunks_path") or "")
                if not raw_path:
                    continue
                observation_path = str(decision.get("observation_image_path") or "")
                report_path = str(decision.get("decision_artifact_checksums_path") or "")
                observation_hash = _checksum_from_report(report_path, observation_path)
                if not observation_hash and observation_path and Path(observation_path).is_file():
                    observation_hash = sha256_file(observation_path)
                snapshot_path = str(
                    decision.get("replay_snapshot_path")
                    or decision.get("full_simulator_snapshot_path")
                    or decision.get("snapshot_path")
                    or ""
                )
                metadata[str(Path(raw_path).resolve())] = {
                    "checkpoint_id": checkpoint_id,
                    "normalization_id": normalization_id,
                    "execution_prefix": execution_prefix,
                    "snapshot_path": snapshot_path,
                    "observation_hash": observation_hash or "unknown",
                }
    return metadata


def _status(
    *,
    raw_path: str,
    structural_error: Optional[str],
    checkpoint_id: str,
    normalization_id: str,
    execution_prefix: Any,
    snapshot_path: str,
    observation_hash: str,
    min_value: Optional[float],
    max_value: Optional[float],
) -> tuple[str, list[str]]:
    reasons: list[str] = []
    lowered = raw_path.lower()
    blocked = next((token for token in BLOCKED_PATH_TOKENS if token in lowered), "")
    if blocked:
        return "INVALID", [f"blocked_path_token:{blocked}"]
    if structural_error:
        return "INVALID", [structural_error]
    if "failed" in lowered:
        reasons.append("source_marked_failed")
    if checkpoint_id == "unknown":
        reasons.append("checkpoint_id_unknown")
    if normalization_id == "unknown":
        reasons.append("normalization_id_unknown")
    try:
        prefix = int(execution_prefix)
    except (TypeError, ValueError):
        prefix = 0
    if prefix <= 0 or prefix > 50:
        reasons.append("execution_prefix_unverified")
    if not snapshot_path or not Path(snapshot_path).is_file():
        reasons.append("same_parent_snapshot_missing")
    if observation_hash == "unknown":
        reasons.append("observation_hash_unknown")
    if min_value is not None and max_value is not None:
        if min_value < -1.0 or max_value > 1.0:
            reasons.append("outside_nominal_env_range")
    return ("VALID", []) if not reasons else ("QUARANTINED", reasons)


def _audit_candidate(
    *,
    raw_path: str,
    candidate_index: int,
    source_repo: str,
    task_id: Any,
    episode_seed: Any,
    decision_step: Any,
    parent_state_id: str,
    metadata: Mapping[str, Any],
) -> dict[str, Any]:
    path = Path(raw_path)
    structural_error: Optional[str] = None
    shape = ""
    dtype = ""
    finite = False
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    file_hash = ""
    try:
        if not path.is_file():
            raise ValueError("action_file_missing")
        file_hash = sha256_file(path)
        array = np.load(path, allow_pickle=False, mmap_mode="r")
        if array.ndim != 3 or array.shape[1:] != (50, 7):
            raise ValueError(f"invalid_action_array_shape:{array.shape}")
        if candidate_index < 0 or candidate_index >= array.shape[0]:
            raise ValueError("candidate_index_out_of_range")
        candidate = np.asarray(array[candidate_index])
        shape = json.dumps(list(candidate.shape), separators=(",", ":"))
        dtype = str(candidate.dtype)
        finite = bool(np.isfinite(candidate).all())
        if not finite:
            raise ValueError("nonfinite_action")
        min_value = float(candidate.min())
        max_value = float(candidate.max())
    except (OSError, ValueError) as exc:
        structural_error = str(exc)

    status, reasons = _status(
        raw_path=raw_path,
        structural_error=structural_error,
        checkpoint_id=str(metadata.get("checkpoint_id", "unknown")),
        normalization_id=str(metadata.get("normalization_id", "unknown")),
        execution_prefix=metadata.get("execution_prefix", ""),
        snapshot_path=str(metadata.get("snapshot_path", "")),
        observation_hash=str(metadata.get("observation_hash", "unknown")),
        min_value=min_value,
        max_value=max_value,
    )
    return {
        "source_path": raw_path,
        "source_repo": source_repo,
        "task_id": task_id,
        "episode_seed": episode_seed,
        "decision_step": decision_step,
        "parent_state_id": parent_state_id,
        "candidate_index": candidate_index,
        "checkpoint_id": metadata.get("checkpoint_id", "unknown"),
        "normalization_id": metadata.get("normalization_id", "unknown"),
        "action_space": "eef_delta_relative_osc_7d",
        "action_stage": "policy_postprocessed_environment_action",
        "action_shape": shape,
        "dtype": dtype,
        "finite": finite,
        "min_value": "" if min_value is None else min_value,
        "max_value": "" if max_value is None else max_value,
        "execution_prefix": metadata.get("execution_prefix", ""),
        "snapshot_path": metadata.get("snapshot_path", ""),
        "observation_hash": metadata.get("observation_hash", "unknown"),
        "file_hash": file_hash,
        "provenance_status": status,
        "provenance_reasons": ";".join(reasons),
    }


def _candidate_table_rows(candidate_csv: Path) -> list[dict[str, Any]]:
    input_rows = _read_csv(candidate_csv)
    episode_cache: dict[Path, dict[str, dict[str, Any]]] = {}
    output: list[dict[str, Any]] = []
    for row in input_rows:
        raw_path = str(row.get("raw_candidate_chunks_path", ""))
        source_episodes = Path(str(row.get("source_episodes", "")))
        if source_episodes not in episode_cache:
            episode_cache[source_episodes] = (
                _episode_metadata(source_episodes) if source_episodes.is_file() else {}
            )
        metadata = episode_cache[source_episodes].get(
            str(Path(raw_path).resolve()),
            {
                "checkpoint_id": "unknown",
                "normalization_id": "unknown",
                "execution_prefix": "",
                "snapshot_path": "",
                "observation_hash": "unknown",
            },
        )
        parent_state_id = str(row.get("pool_id") or "")
        if not parent_state_id:
            parent_state_id = sha256_json(
                {
                    "source": str(source_episodes),
                    "task": row.get("task_id"),
                    "seed": row.get("seed"),
                    "decision": row.get("decision_index"),
                    "observation": metadata.get("observation_hash"),
                }
            )[:24]
        output.append(
            _audit_candidate(
                raw_path=raw_path,
                candidate_index=int(row.get("candidate_index", -1)),
                source_repo="ghost_gripper_experiments",
                task_id=row.get("task_id", ""),
                episode_seed=row.get("seed", ""),
                decision_step=row.get("decision_index", ""),
                parent_state_id=parent_state_id,
                metadata=metadata,
            )
        )
    return output


def _snapshot_rows(
    selection_csv: Path, repaired_snapshot_index: Path
) -> list[dict[str, Any]]:
    repaired = {row["pool_id"]: row for row in _read_csv(repaired_snapshot_index)}
    output: list[dict[str, Any]] = []
    for row in _read_csv(selection_csv):
        pool_id = row["pool_id"]
        snapshot = repaired.get(pool_id, {})
        observation_path = str(row.get("agentview_rgb_path", ""))
        observation_hash = (
            sha256_file(observation_path)
            if observation_path and Path(observation_path).is_file()
            else "unknown"
        )
        metadata = {
            "checkpoint_id": "unknown",
            "normalization_id": "unknown",
            "execution_prefix": "",
            "snapshot_path": snapshot.get("snapshot_path", ""),
            "observation_hash": observation_hash,
        }
        raw_path = str(row.get("raw_chunks_path", ""))
        for candidate_index in range(4):
            output.append(
                _audit_candidate(
                    raw_path=raw_path,
                    candidate_index=candidate_index,
                    source_repo="ghost_gripper_experiments:protocol_v2_9",
                    task_id=row.get("task_id", ""),
                    episode_seed=row.get("seed", ""),
                    decision_step=row.get("decision_index", ""),
                    parent_state_id=pool_id,
                    metadata=metadata,
                )
            )
    return output


def build_canonical_cache_manifest(
    *,
    candidate_csv: Path | str,
    output_dir: Path | str,
    snapshot_selection_csv: Optional[Path | str] = None,
    repaired_snapshot_index: Optional[Path | str] = None,
) -> dict[str, Any]:
    output_path = Path(output_dir)
    rows = _candidate_table_rows(Path(candidate_csv))
    if snapshot_selection_csv is not None or repaired_snapshot_index is not None:
        if snapshot_selection_csv is None or repaired_snapshot_index is None:
            raise ValueError("snapshot selection and repaired index must be provided together")
        rows.extend(
            _snapshot_rows(Path(snapshot_selection_csv), Path(repaired_snapshot_index))
        )
    keys = [
        (row["parent_state_id"], row["source_path"], row["candidate_index"])
        for row in rows
    ]
    duplicate_key_count = len(keys) - len(set(keys))
    if duplicate_key_count:
        raise RuntimeError(f"duplicate canonical candidate keys: {duplicate_key_count}")
    if any(row["provenance_status"] not in STATUSES for row in rows):
        raise RuntimeError("invalid provenance status generated")

    manifest_path = output_path / "canonical_candidate_cache_manifest.csv"
    _atomic_write_csv(manifest_path, rows)
    counts = Counter(row["provenance_status"] for row in rows)
    reason_counts: Counter[str] = Counter()
    for row in rows:
        reason_counts.update(filter(None, str(row["provenance_reasons"]).split(";")))
    summary = {
        "schema_version": "c3g_legacy_cache_audit_v1",
        "development_only": True,
        "source_repo_modified": False,
        "legacy_cache_copied": False,
        "candidate_rows": len(rows),
        "unique_parent_states": len({row["parent_state_id"] for row in rows}),
        "duplicate_key_count": 0,
        "status_counts": {status: counts.get(status, 0) for status in sorted(STATUSES)},
        "reason_counts": dict(sorted(reason_counts.items())),
        "valid_for_formal_c3g_ccd": counts.get("VALID", 0),
        "manifest_sha256": sha256_file(manifest_path),
    }
    atomic_write_json(output_path / "cache_audit_summary.json", summary)
    return summary
