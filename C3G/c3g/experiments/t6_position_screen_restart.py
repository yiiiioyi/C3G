"""Preflight and independent validation for the F2-R1-T6 screen restart."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from c3g.experiments.position_base_screen import (
    PositionBaseScreenError,
    summarize_position_tasks,
    validate_config as validate_screen_config,
    validate_output as validate_screen_output,
)
from c3g.utils.hashing import sha256_file, sha256_json


PREFLIGHT_PASS = "F2_R1_T6_RESTART_EVIDENCE_LOCK_PASS"
SCREEN_PASS = "F2_T4_BASE_SCREEN_PASS"
PRIMARY_SELECTED = "PRIMARY_TASK_SELECTED"
F2_T5_AUTHORIZED = "F2_T5_AUTHORIZED"
TOO_EASY = "DATASET_TOO_EASY"
NOT_RESCUABLE = "DATASET_NOT_ACTION_RESCUABLE_PENDING_AUDIT"
BLOCKED = "PIPELINE_BLOCKED"
ARCHIVE_LABELS = (
    "FAILED_RUN_ARCHIVE",
    "SCREEN_INCOMPLETE",
    "NOT_FOR_TASK_SELECTION",
    "NOT_FOR_PAPER_RESULT",
)
TERMINAL_REASONS = (
    "SUCCESS",
    "TIME_LIMIT",
    "ENV_TERMINATED_FAILURE",
    "ENV_TRUNCATED_FAILURE",
    "OTHER_TERMINAL_FAILURE",
)


class T6ScreenRestartError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise T6ScreenRestartError(f"required JSON missing: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise T6ScreenRestartError(f"JSON object required: {path}")
    return value


def _atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def resolve_repository_path(root: Path, relative: str) -> Path:
    if Path(relative).is_absolute():
        raise T6ScreenRestartError("T6 path must be repository-relative")
    resolved_root = root.resolve()
    resolved = (resolved_root / relative).resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise T6ScreenRestartError("T6 path escapes repository root")
    return resolved


def _http_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5.0) as response:
        if response.status != 200:
            raise T6ScreenRestartError(f"service HTTP {response.status}: {url}")
        return response.read()


def _locked_json(
    root: Path,
    config: Mapping[str, Any],
    path_key: str,
    hash_key: str,
    expected_status: str,
) -> dict[str, Any]:
    path = resolve_repository_path(root, str(config[path_key]))
    if sha256_file(path) != config[hash_key]:
        raise T6ScreenRestartError(f"locked input SHA256 drift: {path_key}")
    value = _json(path)
    if value.get("status") != expected_status:
        raise T6ScreenRestartError(f"locked input status drift: {path_key}")
    return value


def validate_t6_config(config: Mapping[str, Any]) -> None:
    try:
        validate_screen_config(config)
    except PositionBaseScreenError as exc:
        raise T6ScreenRestartError(str(exc)) from exc
    expected = {
        "experiment_name": "f2_r1_t6_position_base_only_screen_restart_v1",
        "output_dir": "outputs/f2_r1_t6_position_base_screen_restart_v1",
        "preflight_output_dir": "outputs/f2_r1_t6_position_base_screen_restart_preflight_v1",
        "restart_reason": "R1_T5_DETERMINISTIC_REVALIDATION_PASS",
        "termination_patch_commit": "d5778ba5e36fa70318dcfed2f58862907cdd4e77",
        "required_service_pid": 656874,
        "resume_previous_screen": False,
        "reuse_partial_episodes": False,
    }
    mismatches = {
        key: {"expected": expected_value, "actual": config.get(key)}
        for key, expected_value in expected.items()
        if config.get(key) != expected_value
    }
    if mismatches:
        raise T6ScreenRestartError(f"T6 frozen config mismatch: {mismatches}")
    output = str(config["output_dir"])
    if output == str(config["failed_archive_dir"]) or "restart_v1" not in output:
        raise T6ScreenRestartError("T6 output must be the new restart directory")


def validate_t6_preconditions(
    root: Path, config: Mapping[str, Any]
) -> dict[str, Any]:
    validate_t6_config(config)
    authority = _locked_json(
        root,
        config,
        "task_transplant_report",
        "task_transplant_report_sha256",
        "POSITION_TASK_TRANSPLANT_COMPATIBLE",
    )
    if authority.get("audited_task_count") != 20 or len(authority.get("task_rows", [])) != 20:
        raise T6ScreenRestartError("transplant audit is not 20/20")
    _locked_json(
        root,
        config,
        "canonical_restore_report",
        "canonical_restore_report_sha256",
        "POSITION_TASK_CANONICAL_RESTORE_PASS",
    )
    _locked_json(
        root,
        config,
        "policy_contract_report",
        "policy_contract_report_sha256",
        "POSITION_TASK_POLICY_CONTRACT_PASS",
    )
    hard_protocol = _locked_json(
        root,
        config,
        "hard_benchmark_protocol",
        "hard_benchmark_protocol_sha256",
        "F1_BENCHMARK_PROTOCOL_FROZEN",
    )
    if hard_protocol.get("base_qualification", {}).get("selection_evidence") != "base_policy_only":
        raise T6ScreenRestartError("hard benchmark selection evidence drift")
    r1_t5 = _locked_json(
        root,
        config,
        "r1_t5_pass_report",
        "r1_t5_pass_report_sha256",
        "F2_R1_T5_DETERMINISTIC_REVALIDATION_PASS",
    )
    if r1_t5.get("repeat_bundles_completed") != 6 or r1_t5.get("episodes_completed") != 6:
        raise T6ScreenRestartError("R1-T5 completion count drift")
    r1_t5_manifest = _locked_json(
        root,
        config,
        "r1_t5_pass_manifest",
        "r1_t5_pass_manifest_sha256",
        "F2_R1_T5_DETERMINISTIC_REVALIDATION_PASS",
    )
    canonical_manifest = {
        key: value for key, value in r1_t5_manifest.items() if key != "manifest_sha256"
    }
    if sha256_json(canonical_manifest) != r1_t5_manifest.get("manifest_sha256"):
        raise T6ScreenRestartError("R1-T5 manifest canonical hash drift")
    route = _locked_json(
        root,
        config,
        "r1_t5_route",
        "r1_t5_route_sha256",
        "R1_T6_FULL_SCREEN_RESTART_AUTHORIZED",
    )
    if route.get("r1_t6_started") is not False or route.get("full_screen_episode_count") != 0:
        raise T6ScreenRestartError("R1-T5 route state drift")
    for commit_key in ("termination_patch_commit", "termination_acceptance_commit"):
        if subprocess.run(
            ["git", "cat-file", "-e", f"{config[commit_key]}^{{commit}}"],
            cwd=root,
            check=False,
            stdout=subprocess.DEVNULL,
        ).returncode != 0:
            raise T6ScreenRestartError(f"required commit missing: {commit_key}")
    for path_key, hash_key in (
        ("failed_root_report", "failed_root_report_sha256"),
        ("failed_execution_log", "failed_execution_log_sha256"),
    ):
        if sha256_file(resolve_repository_path(root, str(config[path_key]))) != config[hash_key]:
            raise T6ScreenRestartError(f"old failed screen evidence drift: {path_key}")
    archive = resolve_repository_path(root, str(config["failed_archive_dir"]))
    marker = _json(archive / str(config["failed_archive_marker"]))
    if marker.get("status") != "FAILED_RUN_ARCHIVE" or tuple(marker.get("labels", [])) != ARCHIVE_LABELS:
        raise T6ScreenRestartError("old failed screen archive marker drift")
    if marker.get("original_episode_contents_modified") is not False:
        raise T6ScreenRestartError("old failed screen archive modification flag drift")
    output = resolve_repository_path(root, str(config["output_dir"]))
    work = output.with_name(f".{output.name}.work")
    if output == archive or output.exists() or work.exists():
        raise T6ScreenRestartError("T6 output must be entirely fresh")
    preflight_output = resolve_repository_path(root, str(config["preflight_output_dir"]))
    if preflight_output.exists():
        raise T6ScreenRestartError("T6 preflight output already exists")
    service = _json(resolve_repository_path(root, str(config["service_config"])))
    health_raw = _http_bytes(service["base_url"].rstrip("/") + service["health_path"])
    identity_raw = _http_bytes(service["base_url"].rstrip("/") + service["identity_path"])
    health = json.loads(health_raw)
    identity_hash = hashlib.sha256(identity_raw).hexdigest()
    if (
        health.get("status") != "healthy"
        or health.get("policy_loaded") is not True
        or int(health.get("pid", -1)) != int(config["required_service_pid"])
        or identity_hash != config["required_service_identity_sha256"]
    ):
        raise T6ScreenRestartError("frozen v3 service health/identity drift")
    return {
        "schema_version": "c3g_f2_r1_t6_restart_evidence_v1",
        "status": PREFLIGHT_PASS,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "authority_status": authority["status"],
        "authority_sha256": config["task_transplant_report_sha256"],
        "audited_task_count": authority["audited_task_count"],
        "canonical_restore_status": "POSITION_TASK_CANONICAL_RESTORE_PASS",
        "policy_contract_status": "POSITION_TASK_POLICY_CONTRACT_PASS",
        "hard_benchmark_protocol_status": hard_protocol["status"],
        "r1_t5_status": r1_t5["status"],
        "r1_t5_manifest_sha256": config["r1_t5_pass_manifest_sha256"],
        "r1_t6_authorization": route["status"],
        "termination_patch_commit": config["termination_patch_commit"],
        "termination_acceptance_commit": config["termination_acceptance_commit"],
        "old_archive_labels": list(ARCHIVE_LABELS),
        "old_partial_episode_count": 6,
        "old_partial_episodes_reused": False,
        "new_output_dir": config["output_dir"],
        "new_output_fresh": True,
        "registered_episode_count": 72,
        "service_health": health,
        "service_identity_sha256": identity_hash,
        "service_started_or_restarted_by_collector": False,
        "candidate_generation_used": False,
        "opportunity_run": False,
        "selector_or_critic_trained": False,
    }


def write_preflight_output(path: Path, report: Mapping[str, Any]) -> None:
    if path.exists():
        raise T6ScreenRestartError("T6 preflight output already exists")
    path.mkdir(parents=True)
    _atomic_json(path / "F2_R1_T6_T0_RESTART_EVIDENCE.json", dict(report))
    manifest = {
        "schema_version": "c3g_f2_r1_t6_restart_evidence_v1",
        "status": report["status"],
        "files_sha256": {
            "F2_R1_T6_T0_RESTART_EVIDENCE.json": sha256_file(
                path / "F2_R1_T6_T0_RESTART_EVIDENCE.json"
            )
        },
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(path / "F2_R1_T6_T0_MANIFEST.json", manifest)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line:
            value = json.loads(line)
            if not isinstance(value, dict):
                raise T6ScreenRestartError(f"JSONL object required: {path}")
            rows.append(value)
    return rows


def decide_route(
    report: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], config: Mapping[str, Any]
) -> dict[str, Any]:
    summaries, selected, _ = summarize_position_tasks(rows, config)
    if summaries != report.get("task_summaries") or selected != report.get("selected_primary_task"):
        raise T6ScreenRestartError("independent task summary/selection mismatch")
    if selected is not None:
        selected_rows = [
            row
            for row in rows
            if row["suite"] == selected["suite"]
            and int(row["task_id"]) == int(selected["task_id"])
        ]
        reasons = {
            reason: sum(row["termination_reason"] == reason for row in selected_rows)
            for reason in TERMINAL_REASONS
        }
        return {
            "schema_version": "c3g_f2_r1_t6_route_v1",
            "status": SCREEN_PASS,
            "primary_task_status": PRIMARY_SELECTED,
            "f2_t5_authorization": F2_T5_AUTHORIZED,
            "selected_suite": selected["suite"],
            "selected_task": selected["task_id"],
            "base_success_rate": selected["success_rate"],
            "success_count": selected["success_count"],
            "failure_count": selected["failure_count"],
            "terminal_reason_distribution": reasons,
            "selection_tie_break_evidence": list(config["selection_tie_break"]),
            "candidate_outcome_used": False,
            "f2_t5_started": False,
        }
    rates = [float(row["success_rate"]) for row in summaries]
    all_failure_counts_below_four = all(
        int(row["failure_count"]) < int(config["minimum_base_failures"])
        for row in summaries
    )
    majority_above_seventy = sum(rate > 0.70 for rate in rates) > len(rates) / 2
    majority_below_twenty = sum(rate < 0.20 for rate in rates) > len(rates) / 2
    if all_failure_counts_below_four and majority_above_seventy:
        status = TOO_EASY
        basis = "NO_TASK_WITH_FOUR_FAILURES_AND_MAJORITY_ABOVE_70_PERCENT"
    else:
        status = NOT_RESCUABLE
        basis = (
            "MAJORITY_BELOW_20_PERCENT"
            if majority_below_twenty
            else "NO_ELIGIBLE_TASK_REQUIRES_SEPARATE_FAILURE_AUDIT"
        )
    return {
        "schema_version": "c3g_f2_r1_t6_route_v1",
        "status": status,
        "basis": basis,
        "primary_task_status": None,
        "f2_t5_authorization": None,
        "candidate_outcome_used": False,
        "failure_audit_required": status == NOT_RESCUABLE,
        "f2_t5_started": False,
    }


def independently_validate_screen(
    root: Path, config: Mapping[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    output = resolve_repository_path(root, str(config["output_dir"]))
    try:
        report = validate_screen_output(output)
    except Exception as exc:
        raise T6ScreenRestartError(f"core screen validation failed: {exc}") from exc
    rows = _read_jsonl(output / "base_rollouts.jsonl")
    if len(rows) != 72:
        raise T6ScreenRestartError("per-episode row count is not 72")
    expected_keys = {
        "suite",
        "task_id",
        "episode_index",
        "environment_seed",
        "task_definition_identity_sha256",
        "position_init_state_identity_sha256",
        "task_instruction",
        "initial_state_closure_hash",
        "initial_observation_hash",
        "terminal_success",
        "termination_reason",
        "step_count",
        "decision_count",
        "provider_request_count",
        "action_sequence_hash",
        "final_state_closure_hash",
        "final_observation_hash",
        "pose_clipped_component_count",
        "policy_action_rejection_count",
        "infrastructure_failure_count",
        "post_terminal_step_attempts",
        "provider_calls_after_terminal",
        "failure_signals",
    }
    seen = set()
    for row in rows:
        if not expected_keys.issubset(row):
            raise T6ScreenRestartError("per-episode registered fields incomplete")
        key = (row["suite"], int(row["task_id"]), int(row["episode_index"]))
        if key in seen:
            raise T6ScreenRestartError("duplicate episode identity")
        seen.add(key)
        if row["termination_reason"] not in TERMINAL_REASONS:
            raise T6ScreenRestartError("unregistered terminal reason")
        if row["termination_reason"] == "TIME_LIMIT" and row["terminal_success"] is not False:
            raise T6ScreenRestartError("TIME_LIMIT recorded as success")
        if any(
            int(row[field]) != 0
            for field in (
                "policy_action_rejection_count",
                "infrastructure_failure_count",
                "post_terminal_step_attempts",
                "provider_calls_after_terminal",
            )
        ):
            raise T6ScreenRestartError("episode terminal/infrastructure invariant failed")
    expected_identities = {
        (suite, task_id, episode_index)
        for suite in config["suite_order"]
        for task_id in config["task_ids"]
        for episode_index in config["episode_indices"]
    }
    if seen != expected_identities:
        raise T6ScreenRestartError("registered 72-episode identity set drift")
    service = _json(resolve_repository_path(root, str(config["service_config"])))
    health_raw = _http_bytes(service["base_url"].rstrip("/") + service["health_path"])
    identity_raw = _http_bytes(service["base_url"].rstrip("/") + service["identity_path"])
    health = json.loads(health_raw)
    identity_hash = hashlib.sha256(identity_raw).hexdigest()
    if (
        health.get("status") != "healthy"
        or int(health.get("pid", -1)) != int(config["required_service_pid"])
        or identity_hash != config["required_service_identity_sha256"]
    ):
        raise T6ScreenRestartError("post-screen service identity drift")
    enriched_rows = [dict(row, service_identity_sha256=identity_hash) for row in rows]
    suite_summaries = []
    for suite in config["suite_order"]:
        suite_rows = [row for row in rows if row["suite"] == suite]
        suite_summaries.append(
            {
                "suite": suite,
                "episode_count": len(suite_rows),
                "success_count": sum(bool(row["terminal_success"]) for row in suite_rows),
                "failure_count": sum(not bool(row["terminal_success"]) for row in suite_rows),
                "mean_steps": float(np.mean([int(row["step_count"]) for row in suite_rows])),
                "mean_decisions": float(np.mean([int(row["decision_count"]) for row in suite_rows])),
                "provider_request_count": sum(int(row["provider_request_count"]) for row in suite_rows),
            }
        )
    route = decide_route(report, rows, config)
    formal = dict(report)
    formal.update(
        {
            "schema_version": "c3g_f2_r1_t6_position_base_screen_v1",
            "status": route["status"],
            "source_core_status": report["status"],
            "episode_bundle_count": 72,
            "all_bundle_hashes_valid": True,
            "suite_summaries": suite_summaries,
            "mean_steps": float(np.mean([int(row["step_count"]) for row in rows])),
            "mean_decisions": float(np.mean([int(row["decision_count"]) for row in rows])),
            "complete_per_episode_table": "F2_R1_T6_PER_EPISODE_ROWS.jsonl",
            "service_identity_drift": False,
            "service_health": health,
            "service_identity_sha256": identity_hash,
            "candidate_generation_used": False,
            "opportunity_run": False,
            "selector_or_critic_trained": False,
            "f2_t5_started": False,
        }
    )
    return formal, enriched_rows, route


def write_validation_artifacts(
    root: Path,
    config: Mapping[str, Any],
    formal: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    route: Mapping[str, Any],
) -> dict[str, Any]:
    output = resolve_repository_path(root, str(config["output_dir"]))
    output_report = output / str(config["formal_report_json"])
    output_rows = output / "F2_R1_T6_PER_EPISODE_ROWS.jsonl"
    output_manifest = output / str(config["formal_manifest"])
    root_report = resolve_repository_path(root, str(config["formal_report_json"]))
    root_md = resolve_repository_path(root, str(config["formal_report_md"]))
    independent_json = resolve_repository_path(root, str(config["independent_report_json"]))
    independent_md = resolve_repository_path(root, str(config["independent_report_md"]))
    route_path = resolve_repository_path(root, str(config["route_report"]))
    for path in (
        output_report,
        output_rows,
        output_manifest,
        root_report,
        root_md,
        independent_json,
        independent_md,
        route_path,
    ):
        if path.exists():
            raise T6ScreenRestartError(f"T6 validation output exists: {path}")
    _atomic_json(output_report, dict(formal))
    _atomic_text(
        output_rows,
        "".join(json.dumps(dict(row), sort_keys=True) + "\n" for row in rows),
    )
    inventory = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "schema_version": "c3g_f2_r1_t6_position_base_screen_manifest_v1",
        "status": formal["status"],
        "episode_bundle_count": 72,
        "all_bundle_hashes_valid": True,
        "files_sha256": inventory,
        "f2_t5_authorized": route.get("f2_t5_authorization") == F2_T5_AUTHORIZED,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output_manifest, manifest)
    validation = {
        "schema_version": "c3g_f2_r1_t6_independent_validation_v1",
        "status": "F2_R1_T6_INDEPENDENT_VALIDATION_PASS",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "formal_status": formal["status"],
        "episode_bundles_valid": 72,
        "episodes_valid": 72,
        "registered_identity_set_exact": True,
        "manifest_sha256": manifest["manifest_sha256"],
        "service_identity_drift": False,
        "post_terminal_step_attempts": 0,
        "provider_requests_after_terminal": 0,
        "infrastructure_failure_count": 0,
        "policy_action_rejection_count": 0,
        "candidate_generation_used": False,
        "opportunity_run": False,
        "selector_or_critic_trained": False,
        "route_status": route["status"],
        "f2_t5_started": False,
    }
    markdown = f"""# F2-R1-T6 Full Position Base-only Screen

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: run / validate
- Origin Date: 2026-07-15
- Verification Status: VERIFIED
- Version Label: f2_r1_t6_position_base_screen_restart_v1

Status: `{formal['status']}`

- Episode bundles: 72/72
- Success / TIME_LIMIT: {formal['success_count']} / {formal['time_limit_failure_count']}
- Infrastructure failures / policy action rejections: 0 / 0
- Post-terminal steps / provider requests: 0 / 0
- Route: `{route['status']}`
- F2-T5 started: false
"""
    validation_md = f"""# F2-R1-T6 Independent Validation

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: validate
- Origin Date: 2026-07-15
- Verification Status: VERIFIED
- Version Label: f2_r1_t6_independent_validation_v1

Status: `F2_R1_T6_INDEPENDENT_VALIDATION_PASS`

- 72/72 atomic episode bundles and registered identities verified.
- All core and formal manifest hashes verified.
- Frozen service identity did not drift.
- Route: `{route['status']}`
"""
    _atomic_json(root_report, dict(formal))
    _atomic_text(root_md, markdown)
    _atomic_json(independent_json, validation)
    _atomic_text(independent_md, validation_md)
    _atomic_json(route_path, dict(route))
    return manifest
