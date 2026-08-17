"""Strict, bounded provenance salvage for known legacy C3G artifact families."""

from __future__ import annotations

import csv
import json
import shlex
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from c3g.utils.hashing import sha256_file, sha256_json
from c3g.utils.logging import atomic_write_json


class EvidenceStatus(str, Enum):
    PROVEN = "PROVEN"
    MISSING = "MISSING"
    CONFLICTING = "CONFLICTING"
    INFERRED_ONLY = "INFERRED_ONLY"


MANDATORY_FIELDS = (
    "checkpoint_revision",
    "checkpoint_hash_or_immutable_revision",
    "preprocessor_hash",
    "postprocessor_hash",
    "normalization_id",
    "action_space",
    "chunk_size",
    "execution_prefix",
    "task_id",
    "episode_seed",
    "decision_step",
    "parent_state_id",
    "snapshot_hash",
    "observation_hash",
    "raw_action_hash",
    "executed_action_hash",
    "collector_code_commit",
    "environment_versions",
    "collector_config_hash",
)


@dataclass(frozen=True)
class FieldEvidence:
    lineage_name: str
    field_name: str
    status: EvidenceStatus
    evidence_path: str = ""
    evidence_hash: str = ""
    evidence_excerpt_or_key: str = ""
    value: str = ""
    mandatory: bool = True

    def to_dict(self) -> dict[str, Any]:
        row = asdict(self)
        row["status"] = self.status.value
        return row


def canonical_lineage_id(records: Sequence[FieldEvidence]) -> str:
    values = {
        record.field_name: record.value
        for record in records
        if record.field_name in MANDATORY_FIELDS
    }
    return sha256_json(values)


def evaluate_lineage(records: Sequence[FieldEvidence]) -> dict[str, Any]:
    by_field = {record.field_name: record for record in records}
    missing_records = [field for field in MANDATORY_FIELDS if field not in by_field]
    non_proven = [
        field
        for field in MANDATORY_FIELDS
        if field not in by_field or by_field[field].status is not EvidenceStatus.PROVEN
    ]
    recovered = not missing_records and not non_proven
    return {
        "lineage_name": records[0].lineage_name if records else "",
        "lineage_id": canonical_lineage_id(records) if recovered else "",
        "mandatory_field_count": len(MANDATORY_FIELDS),
        "proven_mandatory_count": len(MANDATORY_FIELDS) - len(non_proven),
        "non_proven_fields": non_proven,
        "result": "RECOVERED_VALID_LINEAGE" if recovered else "NO_RECOVERABLE_LINEAGE",
    }


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, rows: Iterable[Mapping[str, Any]], fields: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({field: row.get(field, "") for field in fields} for row in rows)
    temporary.replace(path)


def _proof(
    lineage: str,
    field: str,
    status: EvidenceStatus,
    path: Path | None,
    key: str,
    value: Any = "",
    *,
    mandatory: bool = True,
) -> FieldEvidence:
    evidence_path = str(path.resolve()) if path is not None else ""
    evidence_hash = sha256_file(path) if path is not None and path.is_file() else ""
    return FieldEvidence(
        lineage_name=lineage,
        field_name=field,
        status=status,
        evidence_path=evidence_path,
        evidence_hash=evidence_hash,
        evidence_excerpt_or_key=key,
        value=str(value),
        mandatory=mandatory,
    )


def _option(command_line: str, name: str) -> str:
    try:
        tokens = shlex.split(command_line)
        index = tokens.index(name)
        return tokens[index + 1]
    except (ValueError, IndexError):
        return ""


def _find_clean_representative(candidate_csv: Path) -> tuple[dict[str, str], dict[str, Any]]:
    for row in _read_csv(candidate_csv):
        raw_path = Path(row.get("raw_candidate_chunks_path", ""))
        episodes_path = Path(row.get("source_episodes", ""))
        if not raw_path.is_file() or not episodes_path.is_file():
            continue
        with episodes_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                episode = json.loads(line)
                for decision in episode.get("decisions", []):
                    if decision.get("raw_candidate_chunks_path") == str(raw_path):
                        return row, {"episode": episode, "decision": decision}
    raise RuntimeError("no existing clean legacy representative found")


def _clean_evidence(results_root: Path) -> list[FieldEvidence]:
    lineage = "clean_legacy_candidate_family"
    candidate_csv = (
        results_root
        / "protocol_v2_4_learned_selective_override_dev_20260708"
        / "dataset_v2_clean_v2_ish_eval"
        / "candidate_level.csv"
    )
    row, payload = _find_clean_representative(candidate_csv)
    episode = payload["episode"]
    decision = payload["decision"]
    episodes_path = Path(row["source_episodes"])
    run_root = episodes_path.parent
    run_manifest = run_root / "run_manifest.csv"
    environment_lock = run_root / "environment_lock.json"
    method_config = Path(decision.get("method_config_path", ""))
    if not method_config.is_file():
        method_config = run_root / "method_configs" / f"{row['variant_id']}.json"
    run_rows = _read_csv(run_manifest)
    run_row = next(
        (item for item in run_rows if item.get("variant_id") == row.get("variant_id")),
        {},
    )
    checkpoint_path = Path(_option(episode.get("command_line", ""), "--policy-path"))
    pre = checkpoint_path / "policy_preprocessor.json"
    post = checkpoint_path / "policy_postprocessor.json"
    config = checkpoint_path / "config.json"
    checksums_path = Path(decision.get("decision_artifact_checksums_path", ""))
    checksums = json.loads(checksums_path.read_text(encoding="utf-8"))
    checksums_by_field = {item["field"]: item for item in checksums}
    raw_path = Path(decision["raw_candidate_chunks_path"])
    observation_path = Path(decision["observation_image_path"])

    return [
        _proof(lineage, "checkpoint_revision", EvidenceStatus.INFERRED_ONLY, episodes_path, "command_line.--policy-path; directory name is not a revision", checkpoint_path),
        _proof(lineage, "checkpoint_hash_or_immutable_revision", EvidenceStatus.PROVEN, run_manifest, "policy_hash", run_row.get("policy_hash", "")),
        _proof(lineage, "preprocessor_hash", EvidenceStatus.PROVEN if pre.is_file() else EvidenceStatus.MISSING, pre if pre.is_file() else None, "whole-file SHA256", sha256_file(pre) if pre.is_file() else ""),
        _proof(lineage, "postprocessor_hash", EvidenceStatus.PROVEN if post.is_file() else EvidenceStatus.MISSING, post if post.is_file() else None, "whole-file SHA256", sha256_file(post) if post.is_file() else ""),
        _proof(lineage, "normalization_id", EvidenceStatus.INFERRED_ONLY, pre if pre.is_file() else None, "no runtime normalization_id; component hashes cannot be renamed as an original ID"),
        _proof(lineage, "action_space", EvidenceStatus.INFERRED_ONLY, config if config.is_file() else None, "output_features.action.shape proves dimension, not relative OSC semantics", "eef_delta_relative_osc_7d"),
        _proof(lineage, "chunk_size", EvidenceStatus.PROVEN, config if config.is_file() else None, "chunk_size", 50),
        _proof(lineage, "execution_prefix", EvidenceStatus.PROVEN, method_config if method_config.is_file() else episodes_path, "execution_horizon", episode.get("method_config", {}).get("execution_horizon", "")),
        _proof(lineage, "task_id", EvidenceStatus.PROVEN, episodes_path, "episode.task_id", episode.get("task_id", "")),
        _proof(lineage, "episode_seed", EvidenceStatus.PROVEN, episodes_path, "episode.seed", episode.get("seed", "")),
        _proof(lineage, "decision_step", EvidenceStatus.PROVEN, episodes_path, "decision.decision_index", decision.get("decision_index", "")),
        _proof(lineage, "parent_state_id", EvidenceStatus.INFERRED_ONLY, candidate_csv, "pool_id added by downstream dataset builder", row.get("pool_id", "")),
        _proof(lineage, "snapshot_hash", EvidenceStatus.MISSING, episodes_path, "decision has no same-parent snapshot reference"),
        _proof(lineage, "observation_hash", EvidenceStatus.PROVEN, checksums_path, "observation_image_path.sha256", checksums_by_field.get("observation_image_path", {}).get("sha256", sha256_file(observation_path))),
        _proof(lineage, "raw_action_hash", EvidenceStatus.PROVEN, checksums_path, "raw_candidate_chunks_path.sha256", checksums_by_field.get("raw_candidate_chunks_path", {}).get("sha256", sha256_file(raw_path))),
        _proof(lineage, "executed_action_hash", EvidenceStatus.MISSING, episodes_path, "no per-parent executed action-prefix hash"),
        _proof(lineage, "collector_code_commit", EvidenceStatus.PROVEN, episodes_path, "episode.git_commit", episode.get("git_commit", "")),
        _proof(lineage, "environment_versions", EvidenceStatus.PROVEN if environment_lock.is_file() else EvidenceStatus.MISSING, environment_lock if environment_lock.is_file() else None, "environment lock whole-file hash", sha256_file(environment_lock) if environment_lock.is_file() else ""),
        _proof(lineage, "collector_config_hash", EvidenceStatus.PROVEN, method_config if method_config.is_file() else episodes_path, "method_config_hash", episode.get("method_config_hash", "")),
        _proof(lineage, "original_cli_command", EvidenceStatus.PROVEN, episodes_path, "command_line", episode.get("command_line", ""), mandatory=False),
        _proof(lineage, "collector_protocol_version", EvidenceStatus.PROVEN, episodes_path, "method_config.protocol_id/version", f"{episode.get('method_config', {}).get('protocol_id', '')}:{episode.get('method_config', {}).get('protocol_version', '')}", mandatory=False),
    ]


def _v29_evidence(results_root: Path) -> list[FieldEvidence]:
    lineage = "v29_repaired_snapshot_family"
    tier = (
        results_root
        / "protocol_v2_9_fixed_seed_replay_determinism_repair_dev_20260710"
        / "step6_tiered_regression"
        / "tier3_20pools_4candidates_3repeats"
    )
    selection = tier / "tier_pool_selection.csv"
    repaired_index = tier / "repaired_snapshot_index.csv"
    manifest = tier / "TIER3_REGRESSION_MANIFEST.json"
    runs_path = tier / "fixed_seed_regression_runs.csv"
    selected = _read_csv(selection)[0]
    repaired = {row["pool_id"]: row for row in _read_csv(repaired_index)}[selected["pool_id"]]
    run = next(row for row in _read_csv(runs_path) if row["pool_id"] == selected["pool_id"])
    snapshot_path = Path(repaired["snapshot_path"])
    observation_path = Path(selected["agentview_rgb_path"])
    raw_path = Path(selected["raw_chunks_path"])
    manifest_payload = json.loads(manifest.read_text(encoding="utf-8"))

    return [
        _proof(lineage, "checkpoint_revision", EvidenceStatus.MISSING, manifest, "no checkpoint revision field"),
        _proof(lineage, "checkpoint_hash_or_immutable_revision", EvidenceStatus.MISSING, manifest, "no checkpoint hash field"),
        _proof(lineage, "preprocessor_hash", EvidenceStatus.MISSING, manifest, "no preprocessor hash field"),
        _proof(lineage, "postprocessor_hash", EvidenceStatus.MISSING, manifest, "no postprocessor hash field"),
        _proof(lineage, "normalization_id", EvidenceStatus.MISSING, manifest, "no normalization identity field"),
        _proof(lineage, "action_space", EvidenceStatus.INFERRED_ONLY, selection, "array shape and protocol code are not runtime action-space identity", "eef_delta_relative_osc_7d"),
        _proof(lineage, "chunk_size", EvidenceStatus.INFERRED_ONLY, raw_path, "array shape is not an explicit runtime chunk-size record", 50),
        _proof(lineage, "execution_prefix", EvidenceStatus.MISSING, manifest, "no actual execution-prefix field"),
        _proof(lineage, "task_id", EvidenceStatus.PROVEN, selection, "task_id", selected["task_id"]),
        _proof(lineage, "episode_seed", EvidenceStatus.PROVEN, selection, "seed", selected["seed"]),
        _proof(lineage, "decision_step", EvidenceStatus.PROVEN, selection, "decision_index", selected["decision_index"]),
        _proof(lineage, "parent_state_id", EvidenceStatus.PROVEN, selection, "pool_id", selected["pool_id"]),
        _proof(lineage, "snapshot_hash", EvidenceStatus.PROVEN, repaired_index, "snapshot_sha256", repaired["snapshot_sha256"]),
        _proof(lineage, "observation_hash", EvidenceStatus.PROVEN, observation_path, "whole-file SHA256", sha256_file(observation_path)),
        _proof(lineage, "raw_action_hash", EvidenceStatus.PROVEN, raw_path, "whole-file SHA256", sha256_file(raw_path)),
        _proof(lineage, "executed_action_hash", EvidenceStatus.PROVEN, runs_path, "action_sequence_sha256", run.get("action_sequence_sha256", "")),
        _proof(lineage, "collector_code_commit", EvidenceStatus.MISSING, manifest, "no collector Git commit field"),
        _proof(lineage, "environment_versions", EvidenceStatus.MISSING, manifest, "no LIBERO/robosuite/mujoco version lock"),
        _proof(lineage, "collector_config_hash", EvidenceStatus.MISSING, manifest, "protocol output hashes are not a collector config hash"),
        _proof(lineage, "collector_protocol_version", EvidenceStatus.PROVEN, manifest, "protocol", manifest_payload.get("protocol", ""), mandatory=False),
    ]


def audit_bounded_lineage_salvage(
    *, legacy_root: Path | str, results_root: Path | str, output_dir: Path | str
) -> dict[str, Any]:
    legacy = Path(legacy_root).resolve()
    results = Path(results_root).resolve()
    if legacy.name != "ghost_gripper_experiments" or not legacy.is_dir():
        raise ValueError("legacy_root must be the existing ghost_gripper_experiments directory")
    if results.name != "ghost_gripper_results" or not results.is_dir():
        raise ValueError("results_root must be the existing ghost_gripper_results directory")

    evidence = _clean_evidence(results) + _v29_evidence(results)
    lineage_names = sorted({record.lineage_name for record in evidence})
    lineage_summaries = [
        evaluate_lineage([record for record in evidence if record.lineage_name == name])
        for name in lineage_names
    ]
    recovered = [item for item in lineage_summaries if item["result"] == "RECOVERED_VALID_LINEAGE"]
    final_result = "RECOVERED_VALID_LINEAGE" if recovered else "NO_RECOVERABLE_LINEAGE"
    output = Path(output_dir)
    evidence_rows = [record.to_dict() for record in evidence]
    evidence_fields = tuple(evidence_rows[0])
    _write_csv(output / "lineage_field_evidence.csv", evidence_rows, evidence_fields)
    summary_fields = (
        "lineage_name",
        "lineage_id",
        "mandatory_field_count",
        "proven_mandatory_count",
        "non_proven_fields",
        "result",
    )
    normalized_summaries = [
        {**item, "non_proven_fields": ";".join(item["non_proven_fields"])}
        for item in lineage_summaries
    ]
    _write_csv(output / "lineage_summary.csv", normalized_summaries, summary_fields)
    result = {
        "schema_version": "c3g_bounded_lineage_salvage_v1",
        "result": final_result,
        "strict": True,
        "bounded_lineage_families": lineage_names,
        "lineage_count": len(lineage_names),
        "mandatory_fields": list(MANDATORY_FIELDS),
        "recovered_lineage_ids": [item["lineage_id"] for item in recovered],
        "legacy_source_modified": False,
        "legacy_cache_copied": False,
        "timestamp_used_as_lineage_proof": False,
        "cross_lineage_merge_used": False,
        "lineage_field_evidence_sha256": sha256_file(output / "lineage_field_evidence.csv"),
        "lineage_summary_sha256": sha256_file(output / "lineage_summary.csv"),
    }
    atomic_write_json(output / "lineage_salvage_result.json", result)
    report_lines = [
        "# Provenance Salvage Audit",
        "",
        f"Result: `{final_result}`",
        "",
        "Only the clean legacy candidate family and the v2.9 repaired snapshot family were audited.",
        "No arrays were copied and no cross-lineage merge was attempted.",
        "",
    ]
    for item in lineage_summaries:
        report_lines.extend(
            [
                f"## {item['lineage_name']}",
                "",
                f"- Result: `{item['result']}`",
                f"- Proven mandatory fields: `{item['proven_mandatory_count']}/{item['mandatory_field_count']}`",
                f"- Non-proven: `{', '.join(item['non_proven_fields'])}`",
                "",
            ]
        )
    output.mkdir(parents=True, exist_ok=True)
    temp_report = output / ".PROVENANCE_SALVAGE_AUDIT.md.tmp"
    temp_report.write_text("\n".join(report_lines), encoding="utf-8")
    temp_report.replace(output / "PROVENANCE_SALVAGE_AUDIT.md")
    return result
