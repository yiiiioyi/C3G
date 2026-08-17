#!/usr/bin/env python3
"""Independent, offline-first validation of the F2-R2 T2 attempt-2 output."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

PASS = "F2_R2_T2_INDEPENDENT_VALIDATION_PASS"
REPORT_NAME = (
    "F2_R2_INSTRUMENTED_BASE_REPLAY_INDEPENDENT_VALIDATION_ATTEMPT_2.json"
)
MARKDOWN_NAME = (
    "F2_R2_INSTRUMENTED_BASE_REPLAY_INDEPENDENT_VALIDATION_ATTEMPT_2.md"
)
MANIFEST_NAME = (
    "F2_R2_INSTRUMENTED_BASE_REPLAY_INDEPENDENT_VALIDATION_ATTEMPT_2_MANIFEST.json"
)
RAW_LOG_NAME = (
    "F2_R2_INSTRUMENTED_BASE_REPLAY_INDEPENDENT_VALIDATION_ATTEMPT_2.log"
)
EXPECTED_PRESERVED_SHA256 = {
    "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.json": (
        "eb44ae5fb9f8c9d1fb887fa07ffd58f8d395e56278f8ebcf4f0b84b74ad91173"
    ),
    "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.md": (
        "ee54f36a870a5e68fcdeb229b644985fcd6df5fc2471fd8d0ec02973bcbb8913"
    ),
    "F2_R2_INSTRUMENTED_BASE_REPLAY_ATTEMPT_2.log": (
        "47bc81d84eb2268020001c2e888643587e85c815e36c882899cd374a51120e39"
    ),
    "F2_R2_INSTRUMENTED_BASE_REPLAY_VALIDATION_ATTEMPT_1.log": (
        "e80050d4a9ab81f09cb9faa15de6dcba927615436a32b39022dc41c03097d2a5"
    ),
    (
        "outputs/f2_r2_observability_candidate_truth_v1/"
        "instrumented_base_replay_attempt_2/"
        "F2_R2_INSTRUMENTED_BASE_REPLAY_MANIFEST.json"
    ): "df7d5214e15e28d6fea7534031d9636386dc47e6df89990ab5c9a01f5d47d87c",
    (
        "outputs/f2_r2_observability_candidate_truth_v1/"
        "t2_independent_validation_attempt_1_failed/"
        "F2_R2_INSTRUMENTED_BASE_REPLAY_VALIDATION_ATTEMPT_1_FAILURE.json"
    ): "e5a79d3b5059a7f9f27ccc6d4706bddeb45ffc21f505786ecf23838e4aa7ca90",
}
EXPECTED_FORMAL_MANIFEST_CANONICAL_SHA256 = (
    "7b75cf4a924970e2c3354ad2d1a51d60d76c0a3b5be8d95624c32599a4cf3add"
)
CANONICAL_ZERO_LENGTH_SNAPSHOT_FIELDS = {
    "sim/data/act": [0],
    "sim/data/mocap_pos": [0, 3],
    "sim/data/mocap_quat": [0, 4],
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def finite_tree(value: Any) -> bool:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return True
    if isinstance(value, (int, float)):
        return bool(np.isfinite(value))
    if isinstance(value, list):
        return all(finite_tree(item) for item in value)
    if isinstance(value, dict):
        return all(finite_tree(item) for item in value.values())
    return False


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def validate_npz(
    path: Path,
    required_keys: set[str],
    *,
    allow_bool: bool = False,
    allow_empty: bool = False,
) -> dict[str, list[int]]:
    with np.load(path, allow_pickle=False) as archive:
        require(set(archive.files) == required_keys, f"NPZ key drift: {path}")
        shapes: dict[str, list[int]] = {}
        for key in sorted(archive.files):
            value = np.asarray(archive[key])
            require(allow_empty or value.size > 0, f"empty NPZ array: {path}:{key}")
            dtype_valid = np.issubdtype(value.dtype, np.number) or (
                allow_bool and np.issubdtype(value.dtype, np.bool_)
            )
            require(dtype_valid, f"unsupported NPZ dtype: {path}:{key}")
            require(np.isfinite(value).all(), f"non-finite NPZ: {path}:{key}")
            shapes[key] = list(value.shape)
        return shapes


def npz_keys(path: Path) -> set[str]:
    with np.load(path, allow_pickle=False) as archive:
        return set(archive.files)


def inspect_snapshot_npz(
    path: Path, *, expected_keys: set[str] | None = None
) -> tuple[dict[str, Any], set[str]]:
    with np.load(path, allow_pickle=False) as archive:
        keys = set(archive.files)
        unsupported: list[dict[str, str]] = []
        nonfinite: list[str] = []
        zero_length: dict[str, list[int]] = {}
        numeric_count = 0
        bool_count = 0
        for key in sorted(archive.files):
            value = np.asarray(archive[key])
            if np.issubdtype(value.dtype, np.bool_):
                bool_count += 1
            elif np.issubdtype(value.dtype, np.number):
                numeric_count += 1
            else:
                unsupported.append({"field": key, "dtype": str(value.dtype)})
                continue
            if value.size == 0:
                zero_length[key] = list(value.shape)
            elif not np.isfinite(value).all():
                nonfinite.append(key)
        details = {
            "field_count": len(keys),
            "numeric_field_count": numeric_count,
            "bool_field_count": bool_count,
            "zero_length_fields": zero_length,
            "unsupported_dtype_count": len(unsupported),
            "unsupported_dtypes": unsupported,
            "nonfinite_value_count": len(nonfinite),
            "nonfinite_fields": nonfinite,
            "canonical_key_set_exact": expected_keys is None or keys == expected_keys,
        }
        require(details["field_count"] == 203, f"snapshot field-count drift: {path}")
        require(numeric_count == 166, f"snapshot numeric-field drift: {path}")
        require(bool_count == 37, f"snapshot bool-field drift: {path}")
        require(
            zero_length == CANONICAL_ZERO_LENGTH_SNAPSHOT_FIELDS,
            f"snapshot zero-length closure drift: {path}",
        )
        require(not unsupported, f"unsupported snapshot dtype: {path}:{unsupported}")
        require(not nonfinite, f"non-finite snapshot values: {path}:{nonfinite}")
        require(details["canonical_key_set_exact"], f"snapshot key-set drift: {path}")
        return details, keys


def collector_request_schema_evidence(
    *, root: Path, commit: str, schema: dict[str, Any]
) -> dict[str, Any]:
    source_path = "c3g/experiments/f2_r2_instrumented_replay.py"
    completed = subprocess.run(
        ["git", "show", f"{commit}:{source_path}"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    require(completed.returncode == 0, "cannot load collector source at recorded commit")
    source = completed.stdout.decode("utf-8")
    tree = ast.parse(source, filename=f"{commit}:{source_path}")
    context_calls: list[set[str]] = []
    inference_calls: list[set[str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = ""
        if isinstance(node.func, ast.Name):
            name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            name = node.func.attr
        keyword_names = {kw.arg for kw in node.keywords if kw.arg is not None}
        if name == "build_provider_request_context":
            context_calls.append(keyword_names)
        elif name == "infer":
            inference_calls.append(keyword_names)
    expected_context = {
        "suite",
        "task_id",
        "init_row",
        "repeat_index",
        "decision_index",
        "environment_step",
        "schema",
    }
    expected_inference = {
        "observation_bytes",
        "instruction",
        "deterministic_seed",
        "request_id",
        "request_context",
    }
    forbidden = set(schema["privileged_fields_forbidden_from_policy_or_critic"])
    provider_fields = set(schema["policy_provider_request_fields"])
    critic_fields = set(schema["future_critic_feature_fields"])
    require(context_calls == [expected_context], "collector request-context call drift")
    require(inference_calls == [expected_inference], "collector inference call drift")
    require(not forbidden & provider_fields, "privileged field in provider schema")
    require(not forbidden & critic_fields, "privileged field in future Critic schema")
    require(not forbidden & expected_context, "privileged field in collector request context")
    require(not forbidden & expected_inference, "privileged field in collector infer call")
    return {
        "collector_commit": commit,
        "collector_source_path": source_path,
        "collector_source_sha256": hashlib.sha256(completed.stdout).hexdigest(),
        "provider_schema_fields": sorted(provider_fields),
        "future_critic_feature_fields": sorted(critic_fields),
        "privileged_fields": sorted(forbidden),
        "provider_privileged_overlap": sorted(forbidden & provider_fields),
        "critic_privileged_overlap": sorted(forbidden & critic_fields),
        "collector_context_keyword_fields": sorted(expected_context),
        "collector_infer_keyword_fields": sorted(expected_inference),
        "proof_basis": "collector source loaded from the exact recorded git commit",
    }


def main() -> int:
    root = Path.cwd().resolve()
    output = root / "outputs/f2_r2_observability_candidate_truth_v1/instrumented_base_replay_attempt_2"
    validation_dir = root / (
        "outputs/f2_r2_observability_candidate_truth_v1/"
        "t2_independent_validation_attempt_2"
    )
    require(not validation_dir.exists(), "T2 validation attempt-2 output is not fresh")
    for name in (REPORT_NAME, MARKDOWN_NAME, MANIFEST_NAME, RAW_LOG_NAME):
        require(not (root / name).exists(), f"T2 validation root output is not fresh: {name}")
    status_check = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    require(
        status_check.returncode == 0 and not status_check.stdout,
        "tracked worktree must be clean before validation attempt-2",
    )
    validator_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    validator_path = Path(__file__).resolve()
    validator_relative = str(validator_path.relative_to(root))
    committed_validator = subprocess.run(
        ["git", "show", f"{validator_commit}:{validator_relative}"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    require(
        committed_validator.returncode == 0
        and hashlib.sha256(committed_validator.stdout).hexdigest()
        == sha256_file(validator_path),
        "validator source is not exact at recorded commit",
    )
    protocol_path = root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
    schema_path = root / "F2_R2_OBSERVABILITY_SCHEMA.json"
    recovery_path = root / "F2_R2_T2_RECOVERY_PROTOCOL.json"
    root_report_path = root / "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.json"
    output_report_path = output / "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.json"
    manifest_path = output / "F2_R2_INSTRUMENTED_BASE_REPLAY_MANIFEST.json"
    raw_log_path = root / "F2_R2_INSTRUMENTED_BASE_REPLAY_ATTEMPT_2.log"
    markdown_path = root / "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.md"
    for path in (
        protocol_path,
        schema_path,
        recovery_path,
        root_report_path,
        output_report_path,
        manifest_path,
        raw_log_path,
        markdown_path,
    ):
        require(path.is_file(), f"required T2 artifact missing: {path}")

    preserved_sha256 = {
        relative: sha256_file(root / relative)
        for relative in EXPECTED_PRESERVED_SHA256
    }
    require(
        preserved_sha256 == EXPECTED_PRESERVED_SHA256,
        "pre-existing T2 or validation-attempt-1 evidence hash drift",
    )

    protocol = load_json(protocol_path)
    schema = load_json(schema_path)
    report = load_json(root_report_path)
    output_report = load_json(output_report_path)
    manifest = load_json(manifest_path)
    checks: dict[str, bool] = {}

    checks["validator_source_committed_and_tracked_worktree_clean"] = True
    checks["preserved_existing_artifact_hashes_exact"] = (
        preserved_sha256 == EXPECTED_PRESERVED_SHA256
    )

    checks["root_output_report_bytes_exact"] = (
        sha256_file(root_report_path) == sha256_file(output_report_path)
        and report == output_report
    )
    checks["report_status_attempt_scope_exact"] = (
        report.get("status") == "F2_R2_INSTRUMENTED_BASE_REPLAY_PASS"
        and report.get("attempt_index") == 2
        and report.get("output_subdir") == "instrumented_base_replay_attempt_2"
        and report.get("rollout_count") == 8
        and report.get("failure_init_rows") == [1, 2, 3, 5]
        and report.get("repeats_per_row") == 2
    )
    checks["protocol_schema_recovery_hashes_exact"] = (
        report.get("protocol_sha256") == sha256_file(protocol_path)
        and report.get("schema_sha256") == sha256_file(schema_path)
        and report.get("recovery_protocol_sha256") == sha256_file(recovery_path)
    )
    checks["execution_counts_exact"] = (
        report.get("provider_request_count") == 312
        and report.get("post_terminal_step_attempts") == 0
        and report.get("provider_calls_after_terminal") == 0
        and report.get("infrastructure_failure_count") == 0
        and report.get("candidate_generation_used") is False
        and report.get("critic_trained") is False
    )
    checks["service_report_exact"] = (
        report.get("service_identity_drift") is False
        and report.get("service_identity_sha256")
        == protocol["authority"]["required_service_identity_sha256"]
        and report.get("service_health_before", {}).get("pid")
        == protocol["authority"]["required_service_pid"]
        and report.get("service_health_after", {}).get("pid")
        == protocol["authority"]["required_service_pid"]
        and report.get("service_health_before", {}).get("status") == "healthy"
        and report.get("service_health_after", {}).get("status") == "healthy"
    )
    preflight = report.get("locked_init_preflight", {})
    checks["locked_init_preflight_exact"] = (
        preflight.get("status") == "F2_R2_LOCKED_FAILURE_INIT_IDENTITIES_PASS"
        and preflight.get("failure_init_identity_sha256")
        == protocol["authority"]["failure_init_identity_sha256"]
        and preflight.get("simulation_executed") is False
        and preflight.get("environment_resets") == 0
        and preflight.get("policy_inference_requests") == 0
    )
    commit = str(report.get("collector_git_commit", ""))
    commit_check = subprocess.run(
        ["git", "cat-file", "-e", f"{commit}^{{commit}}"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    checks["collector_commit_exists"] = commit_check.returncode == 0

    manifest_canonical = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    checks["aggregate_manifest_canonical_exact"] = (
        manifest.get("status") == "F2_R2_INSTRUMENTED_BASE_REPLAY_PASS"
        and manifest.get("manifest_sha256") == sha256_json(manifest_canonical)
        and manifest.get("manifest_sha256")
        == EXPECTED_FORMAL_MANIFEST_CANONICAL_SHA256
    )
    manifest_files = manifest.get("files_sha256", {})
    actual_files = {
        str(path.relative_to(output))
        for path in output.rglob("*")
        if path.is_file() and path != manifest_path
    }
    checks["aggregate_manifest_file_set_exact"] = actual_files == set(manifest_files)
    checks["aggregate_manifest_all_file_hashes_exact"] = all(
        (output / relative).is_file()
        and sha256_file(output / relative) == expected
        for relative, expected in manifest_files.items()
    )
    checks["no_temporary_files"] = not any(
        path.name.endswith(".tmp") or path.name.startswith(".")
        for path in output.rglob("*")
        if path.is_file()
    )

    expected_bundle_ids = {
        f"task-05-init-{row:02d}-repeat-{repeat_index}"
        for row in (1, 2, 3, 5)
        for repeat_index in (0, 1)
    }
    episode_root = output / "episodes"
    actual_bundle_ids = {path.name for path in episode_root.iterdir() if path.is_dir()}
    checks["episode_bundle_set_exact"] = actual_bundle_ids == expected_bundle_ids
    required_bundle_files = set(schema["atomic_bundle_files"])
    required_decision_fields = set(schema["decision_boundary_required_fields"])
    exact_repeat_fields = protocol["instrumented_base_replay"]["exact_repeat_fields"]
    summaries_by_row: dict[int, dict[int, dict[str, Any]]] = {}
    all_events: list[dict[str, Any]] = []
    all_transitions: list[dict[str, Any]] = []
    bundle_details: list[dict[str, Any]] = []
    episode_all_valid = True
    canonical_snapshot_keys: set[str] | None = None
    snapshot_totals = {
        "bundle_count": 0,
        "field_count_per_bundle": 203,
        "numeric_field_count_per_bundle": 166,
        "bool_field_count_per_bundle": 37,
        "zero_length_field_count_per_bundle": 3,
        "unsupported_dtype_count": 0,
        "nonfinite_value_count": 0,
    }
    for bundle_id in sorted(expected_bundle_ids):
        bundle = episode_root / bundle_id
        files = {path.name for path in bundle.iterdir() if path.is_file()}
        if files != required_bundle_files:
            episode_all_valid = False
            continue
        episode_manifest = load_json(bundle / "EPISODE_MANIFEST.json")
        canonical = {
            key: value
            for key, value in episode_manifest.items()
            if key != "manifest_sha256"
        }
        if (
            episode_manifest.get("manifest_sha256") != sha256_json(canonical)
            or episode_manifest.get("bundle_complete") is not True
            or episode_manifest.get("bundle_id") != bundle_id
            or set(episode_manifest.get("files_sha256", {}))
            != required_bundle_files - {"EPISODE_MANIFEST.json"}
        ):
            episode_all_valid = False
        for relative, expected in episode_manifest.get("files_sha256", {}).items():
            if not (bundle / relative).is_file() or sha256_file(bundle / relative) != expected:
                episode_all_valid = False
        summary = load_json(bundle / "episode_summary.json")
        decisions = load_jsonl(bundle / "decision_boundary_rows.jsonl")
        events = load_jsonl(bundle / "object_event_rows.jsonl")
        transitions = load_jsonl(bundle / "stage_transition_rows.jsonl")
        row = int(summary["init_row"])
        repeat_index = int(summary["repeat_index"])
        summaries_by_row.setdefault(row, {})[repeat_index] = summary
        all_events.extend(events)
        all_transitions.extend(transitions)
        if (
            summary.get("termination_reason") != "TIME_LIMIT"
            or summary.get("terminal_success") is not False
            or summary.get("step_count") != 390
            or summary.get("decision_count") != 39
            or summary.get("provider_request_count") != 39
            or summary.get("post_terminal_step_attempts") != 0
            or summary.get("provider_calls_after_terminal") != 0
            or summary.get("infrastructure_failure_count") != 0
            or summary.get("evidence_complete") is not True
            or len(decisions) != 39
        ):
            episode_all_valid = False
        for decision_index, decision in enumerate(decisions):
            if (
                not required_decision_fields.issubset(decision)
                or decision.get("decision_index") != decision_index
                or decision.get("init_row") != row
                or decision.get("repeat_index") != repeat_index
                or not finite_tree(decision)
            ):
                episode_all_valid = False
        action_shapes = validate_npz(
            bundle / "action_sequence.npz",
            {"raw", "postprocessed", "environment", "executed_prefix"},
        )
        parent_action_shapes = validate_npz(
            bundle / "candidate_parent_base_actions.npz",
            {"raw", "postprocessed", "environment"},
        )
        snapshot_details, snapshot_keys = inspect_snapshot_npz(
            bundle / "candidate_parent_snapshot.npz",
            expected_keys=canonical_snapshot_keys,
        )
        if canonical_snapshot_keys is None:
            canonical_snapshot_keys = snapshot_keys
        snapshot_totals["bundle_count"] += 1
        snapshot_totals["unsupported_dtype_count"] += snapshot_details[
            "unsupported_dtype_count"
        ]
        snapshot_totals["nonfinite_value_count"] += snapshot_details[
            "nonfinite_value_count"
        ]
        expected_outcome = {
            1: ("S0_APPROACH_BLACK_BOWL", "NO_CONTACT"),
            2: ("S1_CONTACT_BLACK_BOWL", "FAILED_GRASP"),
            3: ("S0_APPROACH_BLACK_BOWL", "NO_CONTACT"),
            5: ("S0_APPROACH_BLACK_BOWL", "NO_CONTACT"),
        }[row]
        if (
            action_shapes.get("raw") != [39, 50, 7]
            or action_shapes.get("postprocessed") != [39, 50, 7]
            or action_shapes.get("environment") != [39, 50, 7]
            or action_shapes.get("executed_prefix") != [39, 10, 7]
            or parent_action_shapes.get("raw") != [50, 7]
            or parent_action_shapes.get("postprocessed") != [50, 7]
            or parent_action_shapes.get("environment") != [50, 7]
            or summary.get("maximum_reached_stage") != expected_outcome[0]
            or summary.get("primary_failure_type") != expected_outcome[1]
            or sha256_file(bundle / "candidate_parent_observation.bin")
            != summary.get("candidate_parent_observation_hash")
        ):
            episode_all_valid = False
        bundle_details.append(
            {
                "bundle_id": bundle_id,
                "init_row": row,
                "repeat_index": repeat_index,
                "decision_count": len(decisions),
                "object_event_count": len(events),
                "stage_transition_count": len(transitions),
                "maximum_reached_stage": summary.get("maximum_reached_stage"),
                "primary_failure_type": summary.get("primary_failure_type"),
                "termination_reason": summary.get("termination_reason"),
                "snapshot": snapshot_details,
            }
        )
    checks["episode_bundles_content_and_hashes_exact"] = episode_all_valid
    checks["snapshot_203_field_canonical_schema_exact"] = (
        snapshot_totals["bundle_count"] == 8
        and len(canonical_snapshot_keys or set()) == 203
        and snapshot_totals["unsupported_dtype_count"] == 0
        and snapshot_totals["nonfinite_value_count"] == 0
    )
    checks["locked_outcome_labels_exact"] = all(
        detail["termination_reason"] == "TIME_LIMIT"
        and (
            (
                detail["init_row"] in (1, 3, 5)
                and detail["maximum_reached_stage"] == "S0_APPROACH_BLACK_BOWL"
                and detail["primary_failure_type"] == "NO_CONTACT"
            )
            or (
                detail["init_row"] == 2
                and detail["maximum_reached_stage"] == "S1_CONTACT_BLACK_BOWL"
                and detail["primary_failure_type"] == "FAILED_GRASP"
            )
        )
        for detail in bundle_details
    )

    repeat_exact = True
    for row in (1, 2, 3, 5):
        pair = summaries_by_row.get(row, {})
        if set(pair) != {0, 1}:
            repeat_exact = False
            continue
        if not all(pair[0].get(field) == pair[1].get(field) for field in exact_repeat_fields):
            repeat_exact = False
        reported = report.get("repeat_checks", {}).get(str(row), {})
        if reported.get("all_exact") is not True or not all(reported.get("fields", {}).values()):
            repeat_exact = False
    checks["all_locked_repeat_fields_exact"] = (
        repeat_exact
        and len(exact_repeat_fields) == 10
        and set(report.get("repeat_checks", {})) == {"1", "2", "3", "5"}
    )
    checks["aggregate_episode_rows_exact"] = (
        load_json(output / "instrumented_episode_rows.json")
        == report.get("episode_summaries")
    )
    checks["aggregate_object_events_exact"] = (
        load_jsonl(output / "object_event_rows.jsonl") == all_events
    )
    checks["aggregate_stage_transitions_exact"] = (
        load_jsonl(output / "stage_transition_rows.jsonl") == all_transitions
    )
    raw_log = raw_log_path.read_text(encoding="utf-8")
    checks["raw_log_preserves_pass_and_xvfb_cleanup_warning"] = (
        '"status": "F2_R2_INSTRUMENTED_BASE_REPLAY_PASS"' in raw_log
        and "/usr/bin/xvfb-run" in raw_log
        and "No such process" in raw_log
    )
    checks["markdown_status_exact"] = (
        "F2_R2_INSTRUMENTED_BASE_REPLAY_PASS"
        in markdown_path.read_text(encoding="utf-8")
    )
    request_schema_evidence = collector_request_schema_evidence(
        root=root, commit=commit, schema=schema
    )
    checks["privileged_fields_absent_from_provider_requests"] = (
        request_schema_evidence["provider_privileged_overlap"] == []
        and not set(request_schema_evidence["privileged_fields"])
        & set(request_schema_evidence["collector_context_keyword_fields"])
        and not set(request_schema_evidence["privileged_fields"])
        & set(request_schema_evidence["collector_infer_keyword_fields"])
    )
    checks["privileged_fields_absent_from_future_critic_schema"] = (
        request_schema_evidence["critic_privileged_overlap"] == []
    )
    require(all(checks.values()), f"T2 independent validation failed: {checks}")

    origin_date = datetime.now(timezone.utc).isoformat()
    requirement_checks = [
        {"id": 1, "requirement": "8/8 episode bundles and exact manifests", "passed": checks["episode_bundle_set_exact"] and checks["episode_bundles_content_and_hashes_exact"]},
        {"id": 2, "requirement": "203 snapshot fields per bundle", "passed": checks["snapshot_203_field_canonical_schema_exact"]},
        {"id": 3, "requirement": "numeric, bool, and canonical zero-length closure validation", "passed": checks["snapshot_203_field_canonical_schema_exact"]},
        {"id": 4, "requirement": "unsupported dtype count equals zero", "passed": snapshot_totals["unsupported_dtype_count"] == 0},
        {"id": 5, "requirement": "non-finite value count equals zero", "passed": snapshot_totals["nonfinite_value_count"] == 0},
        {"id": 6, "requirement": "rows 1,2,3,5 each have repeats 0 and 1", "passed": set(summaries_by_row) == {1, 2, 3, 5} and all(set(pair) == {0, 1} for pair in summaries_by_row.values())},
        {"id": 7, "requirement": "all ten preregistered repeat fields exact", "passed": checks["all_locked_repeat_fields_exact"]},
        {"id": 8, "requirement": "all terminal reasons are TIME_LIMIT", "passed": all(detail["termination_reason"] == "TIME_LIMIT" for detail in bundle_details)},
        {"id": 9, "requirement": "rows 1,3,5 are S0/NO_CONTACT", "passed": all(detail["maximum_reached_stage"] == "S0_APPROACH_BLACK_BOWL" and detail["primary_failure_type"] == "NO_CONTACT" for detail in bundle_details if detail["init_row"] in (1, 3, 5))},
        {"id": 10, "requirement": "row 2 is S1/FAILED_GRASP", "passed": all(detail["maximum_reached_stage"] == "S1_CONTACT_BLACK_BOWL" and detail["primary_failure_type"] == "FAILED_GRASP" for detail in bundle_details if detail["init_row"] == 2)},
        {"id": 11, "requirement": "provider requests equal 312", "passed": report.get("provider_request_count") == 312},
        {"id": 12, "requirement": "post-terminal environment steps equal zero", "passed": report.get("post_terminal_step_attempts") == 0},
        {"id": 13, "requirement": "post-terminal provider requests equal zero", "passed": report.get("provider_calls_after_terminal") == 0},
        {"id": 14, "requirement": "infrastructure failures equal zero", "passed": report.get("infrastructure_failure_count") == 0},
        {"id": 15, "requirement": "candidate generation is false", "passed": report.get("candidate_generation_used") is False},
        {"id": 16, "requirement": "critic is false", "passed": report.get("critic_trained") is False},
        {"id": 17, "requirement": "privileged fields absent from provider requests", "passed": checks["privileged_fields_absent_from_provider_requests"]},
        {"id": 18, "requirement": "privileged fields absent from future Critic feature schema", "passed": checks["privileged_fields_absent_from_future_critic_schema"]},
    ]
    require(len(requirement_checks) == 18, "requirement coverage drift")
    require(all(item["passed"] for item in requirement_checks), "required V2 gate failed")
    validation_execution = {
        "simulator_rollouts": 0,
        "environment_resets": 0,
        "policy_inference_requests": 0,
        "candidate_generations": 0,
        "opportunity_runs": 0,
        "selector_runs": 0,
        "critic_training_runs": 0,
    }
    raw_validation_log = json.dumps(
        {
            "event": "F2_R2_T2_CORRECTED_INDEPENDENT_VALIDATION_ATTEMPT_2",
            "origin_date": origin_date,
            "status": PASS,
            "source_report_sha256": sha256_file(root_report_path),
            "source_manifest_file_sha256": sha256_file(manifest_path),
            "checks": checks,
            "requirement_pass_count": sum(
                int(item["passed"]) for item in requirement_checks
            ),
            "validation_execution": validation_execution,
            "validator_git_commit": validator_commit,
            "validator_sha256": sha256_file(validator_path),
        },
        indent=2,
        sort_keys=True,
    ) + "\n"
    result = {
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent",
            "origin_mode": "validate",
            "origin_date": origin_date,
            "verification_status": "VERIFIED",
            "version_label": "f2_r2_t2_independent_validation_attempt_2_v1",
        },
        "schema_version": "c3g_f2_r2_t2_independent_validation_attempt_2_v1",
        "status": PASS,
        "validation_attempt_index": 2,
        "validator_git_commit": validator_commit,
        "validator_sha256": sha256_file(validator_path),
        "source_report_sha256": sha256_file(root_report_path),
        "source_manifest_file_sha256": sha256_file(manifest_path),
        "source_manifest_canonical_sha256": manifest["manifest_sha256"],
        "raw_log_sha256": sha256_file(raw_log_path),
        "validation_raw_log_sha256": hashlib.sha256(
            raw_validation_log.encode("utf-8")
        ).hexdigest(),
        "preserved_existing_artifact_sha256": preserved_sha256,
        "checks": checks,
        "check_count": len(checks),
        "requirement_checks": requirement_checks,
        "requirement_pass_count": sum(
            int(item["passed"]) for item in requirement_checks
        ),
        "rollout_count": 8,
        "provider_request_count": 312,
        "bundle_details": bundle_details,
        "snapshot_totals": snapshot_totals,
        "canonical_snapshot_key_count": len(canonical_snapshot_keys or set()),
        "request_schema_separation_evidence": request_schema_evidence,
        "infrastructure_failure_count": 0,
        "service_identity_drift": False,
        "candidate_generation_used": False,
        "critic_trained": False,
        "validation_execution": validation_execution,
        "outer_wrapper_exit_code": 1,
        "outer_wrapper_exit_interpretation": (
            "xvfb-run cleanup warning after Python report and manifest publication; "
            "not a simulator or policy infrastructure failure"
        ),
        "next_task_state": "F2-R2-T3_AUTHORIZED_NOT_RUN",
    }
    markdown_lines = [
        "## Material Passport",
        "",
        "- Origin Skill: academic-research-suite/experiment-agent",
        "- Origin Mode: validate",
        f"- Origin Date: {origin_date}",
        "- Verification Status: VERIFIED",
        "- Version Label: f2_r2_t2_independent_validation_attempt_2_v1",
        "",
        "## Validation Report",
        "",
        f"- **Status**: `{PASS}`",
        "- **Source**: `instrumented_base_replay_attempt_2`",
        "- **Verdict**: E012 accepted PASS",
        "- **Validation execution**: 0 simulator rollouts, 0 environment resets, "
        "0 policy inference requests, 0 candidate/Opportunity/Selector/Critic runs",
        "",
        "### Required Gate Coverage",
        "",
        "| # | Requirement | Result |",
        "|---:|---|---|",
    ]
    markdown_lines.extend(
        f"| {item['id']} | {item['requirement']} | {'PASS' if item['passed'] else 'FAIL'} |"
        for item in requirement_checks
    )
    markdown_lines.extend(
        [
            "",
            "### Snapshot Closure Summary",
            "",
            "Each of the 8 candidate-parent snapshots contains exactly 203 fields: "
            "166 numeric and 37 boolean fields. The only zero-length closure fields "
            "are `sim/data/act`, `sim/data/mocap_pos`, and `sim/data/mocap_quat`. "
            "Unsupported dtypes and non-finite values are both zero.",
            "",
            "### Route",
            "",
            "E012 is accepted PASS. F2-R2-T3 is `AUTHORIZED_NOT_RUN`; this validator "
            "does not start T3.",
            "",
        ]
    )
    markdown_text = "\n".join(markdown_lines)
    validation_dir.mkdir(parents=True)
    atomic_json(validation_dir / REPORT_NAME, result)
    atomic_json(root / REPORT_NAME, result)
    atomic_text(validation_dir / MARKDOWN_NAME, markdown_text)
    atomic_text(root / MARKDOWN_NAME, markdown_text)
    atomic_text(validation_dir / RAW_LOG_NAME, raw_validation_log)
    atomic_text(root / RAW_LOG_NAME, raw_validation_log)
    validation_manifest = {
        "schema_version": "c3g_f2_r2_t2_independent_validation_attempt_2_manifest_v1",
        "status": PASS,
        "files_sha256": {
            REPORT_NAME: sha256_file(validation_dir / REPORT_NAME),
            MARKDOWN_NAME: sha256_file(validation_dir / MARKDOWN_NAME),
            RAW_LOG_NAME: sha256_file(validation_dir / RAW_LOG_NAME),
        },
    }
    validation_manifest["manifest_sha256"] = sha256_json(validation_manifest)
    atomic_json(validation_dir / MANIFEST_NAME, validation_manifest)
    atomic_json(root / MANIFEST_NAME, validation_manifest)
    print(
        json.dumps(
            {
                "status": PASS,
                "requirement_pass_count": 18,
                "output_directory": str(validation_dir.relative_to(root)),
                "manifest_sha256": validation_manifest["manifest_sha256"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
