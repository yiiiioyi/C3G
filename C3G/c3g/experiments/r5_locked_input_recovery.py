"""Restricted locked-input path recovery for F2-R1-R5."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from c3g.utils.hashing import sha256_file, sha256_json
from c3g.experiments.termination_revalidation import (
    validate_config as validate_scientific_config,
    validate_output as validate_scientific_output,
)


EVIDENCE_SCHEMA = "c3g_f2_r1_r5_failure_evidence_lock_v1"
ARCHIVE_LABELS = (
    "FAILED_PRE_EXECUTION_ARCHIVE",
    "NOT_FOR_TASK_SELECTION",
    "NOT_FOR_PAPER_RESULT",
)
RECOVERY_SCHEMA = "c3g_f2_r1_deterministic_revalidation_v1"
FORBIDDEN_AUTHORITY_PATH = "POSITION_TASK_TRANSPLANT_REPORT.json"
REQUIRED_AUTHORITY_PATH = "POSITION_TASK_TRANSPLANT_AUDIT.json"
RECOVERY_PASS = "F2_R1_T5_DETERMINISTIC_REVALIDATION_PASS"
R1_T6_AUTHORIZED = "R1_T6_FULL_SCREEN_RESTART_AUTHORIZED"


class R5LockedInputError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise R5LockedInputError(f"required JSON missing: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise R5LockedInputError(f"JSON object required: {path}")
    return value


def _atomic_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(
        path,
        (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )


def tree_sha256(root: Path) -> tuple[str, list[dict[str, Any]]]:
    digest = hashlib.sha256()
    rows = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        file_hash = sha256_file(path)
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
        rows.append(
            {
                "relative_path": relative,
                "sha256": file_hash,
                "size_bytes": path.stat().st_size,
            }
        )
    return digest.hexdigest(), rows


def validate_evidence_config(config: Mapping[str, Any]) -> None:
    expected = {
        "schema_version": EVIDENCE_SCHEMA,
        "device": "cpu",
        "failure_commit": "790426b3df69f9e58d6b66fb92ace7004bdee943",
        "termination_patch_commit": "d5778ba5e36fa70318dcfed2f58862907cdd4e77",
        "required_initial_head": "790426b3df69f9e58d6b66fb92ace7004bdee943",
        "required_service_pid": 656874,
        "archive_labels": list(ARCHIVE_LABELS),
    }
    mismatches = {
        key: {"expected": value, "actual": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise R5LockedInputError(f"R5-T0 frozen config mismatch: {mismatches}")


def _http_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5.0) as response:
        if response.status != 200:
            raise R5LockedInputError(f"service returned HTTP {response.status}: {url}")
        return response.read()


def lock_failed_run(
    *, repo_root: Path | str, config_path: Path | str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    config = _json(Path(config_path).resolve())
    validate_evidence_config(config)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if subprocess.run(
        [
            "git",
            "merge-base",
            "--is-ancestor",
            config["required_initial_head"],
            head,
        ],
        cwd=root,
        check=False,
    ).returncode != 0:
        raise R5LockedInputError("R5-T0 initial Git HEAD is not an ancestor")
    if subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=root, text=True
    ).strip():
        raise R5LockedInputError("R5-T0 requires a clean worktree")
    for commit_key in ("failure_commit", "termination_patch_commit"):
        subprocess.run(
            ["git", "cat-file", "-e", f"{config[commit_key]}^{{commit}}"],
            cwd=root,
            check=True,
            stdout=subprocess.DEVNULL,
        )
    for path_key, hash_key in (
        ("failure_report", "failure_report_sha256"),
        ("failure_log", "failure_log_sha256"),
    ):
        if sha256_file(root / config[path_key]) != config[hash_key]:
            raise R5LockedInputError(f"R5-T0 {path_key} drift")
    failed_work = root / config["failed_work_dir"]
    marker = failed_work / config["archive_marker_name"]
    output = root / config["output_dir"]
    work = output.with_name(f".{output.name}.work")
    root_report = root / config["root_report"]
    if marker.exists() or output.exists() or work.exists() or root_report.exists():
        raise R5LockedInputError("R5-T0 output already exists")
    failed_tree_hash, failed_tree_rows = tree_sha256(failed_work)
    if failed_tree_hash != config["failed_work_tree_sha256"]:
        raise R5LockedInputError("R5-T0 failed-work tree drift")
    service = _json(root / config["service_config"])
    health_raw = _http_bytes(service["base_url"].rstrip("/") + service["health_path"])
    identity_raw = _http_bytes(service["base_url"].rstrip("/") + service["identity_path"])
    health = json.loads(health_raw)
    identity_hash = hashlib.sha256(identity_raw).hexdigest()
    if int(health.get("pid", -1)) != int(config["required_service_pid"]):
        raise R5LockedInputError("R5-T0 service PID drift")
    if health.get("status") != "healthy" or health.get("policy_loaded") is not True:
        raise R5LockedInputError("R5-T0 service health drift")
    if identity_hash != config["required_service_identity_sha256"]:
        raise R5LockedInputError("R5-T0 service identity drift")
    work.mkdir(parents=True)
    _atomic_json(work / "failed_work_inventory.json", failed_tree_rows)
    _atomic_bytes(work / "service_health.raw.json", health_raw)
    _atomic_bytes(work / "service_identity.raw.json", identity_raw)
    report = {
        "schema_version": EVIDENCE_SCHEMA,
        "status": "F2_R1_R5_FAILURE_EVIDENCE_LOCK_PASS",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "labels": list(ARCHIVE_LABELS),
        "failure_report_sha256": config["failure_report_sha256"],
        "failure_log_sha256": config["failure_log_sha256"],
        "failed_work_tree_sha256": failed_tree_hash,
        "failed_work_file_count": len(failed_tree_rows),
        "failure_commit": config["failure_commit"],
        "termination_patch_commit": config["termination_patch_commit"],
        "initial_git_head": config["required_initial_head"],
        "execution_git_head": head,
        "initial_git_status_clean": True,
        "service_health": health,
        "service_identity_sha256": identity_hash,
        "episodes_started": 0,
        "provider_requests": 0,
        "task_selection_authorized": False,
        "paper_result_authorized": False,
        "service_started_or_restarted_by_collector": False,
    }
    _atomic_json(work / "F2_R1_R5_T0_EVIDENCE_LOCK.json", report)
    files = {
        str(path.relative_to(work)): sha256_file(path)
        for path in sorted(work.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "schema_version": EVIDENCE_SCHEMA,
        "status": report["status"],
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(work / "F2_R1_R5_T0_MANIFEST.json", manifest)
    work.replace(output)
    _atomic_json(root_report, report)
    _atomic_json(
        marker,
        {
            "schema_version": EVIDENCE_SCHEMA,
            "status": "FAILED_PRE_EXECUTION_ARCHIVE",
            "labels": list(ARCHIVE_LABELS),
            "pre_marker_tree_sha256": failed_tree_hash,
            "evidence_lock": config["output_dir"],
            "evidence_manifest_sha256": manifest["manifest_sha256"],
            "original_failed_files_modified": False,
            "task_selection_authorized": False,
            "paper_result_authorized": False,
        },
    )
    return report


def resolve_repository_path(root: Path, relative: str) -> Path:
    if Path(relative).is_absolute():
        raise R5LockedInputError("locked input path must be repository-relative")
    resolved_root = root.resolve()
    resolved = (resolved_root / relative).resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise R5LockedInputError("locked input path escapes repository root")
    return resolved


def validate_authority_file(
    root: Path, *, relative: str, expected_sha256: str
) -> dict[str, Any]:
    if relative == FORBIDDEN_AUTHORITY_PATH:
        raise R5LockedInputError("obsolete authority filename is forbidden")
    if relative != REQUIRED_AUTHORITY_PATH:
        raise R5LockedInputError("authority path must be the exact audited filename")
    path = resolve_repository_path(root, relative)
    if not path.is_file():
        raise R5LockedInputError("authoritative transplant audit does not exist")
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise R5LockedInputError("authoritative transplant audit SHA256 drift")
    value = _json(path)
    if value.get("status") != "POSITION_TASK_TRANSPLANT_COMPATIBLE":
        raise R5LockedInputError("authoritative transplant audit status drift")
    if value.get("audited_task_count") != 20 or len(value.get("task_rows", [])) != 20:
        raise R5LockedInputError("authoritative transplant audit task count drift")
    return value


def validate_recovery_config(config: Mapping[str, Any]) -> None:
    validate_scientific_config(config)
    expected = {
        "schema_version": RECOVERY_SCHEMA,
        "task_transplant_report": REQUIRED_AUTHORITY_PATH,
        "task_transplant_report_sha256": "9456a2f0fda770bea3aed440ebc9e23e23e117ab1e1233b6571ab50fbcf1f5e9",
        "recovery_reason": "PRE_EXECUTION_LOCKED_INPUT_PATH_MISMATCH",
        "replaces_failed_run_commit": "790426b3df69f9e58d6b66fb92ace7004bdee943",
        "scientific_protocol_changed": False,
        "termination_semantics_changed": False,
        "only_authority_path_corrected": True,
        "output_dir": "outputs/f2_r1_episode_termination/deterministic_revalidation_recovery_v1",
    }
    mismatches = {
        key: {"expected": value, "actual": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise R5LockedInputError(f"R5 recovery config mismatch: {mismatches}")
    if config.get("task_transplant_report") == FORBIDDEN_AUTHORITY_PATH:
        raise R5LockedInputError("obsolete authority filename is forbidden")


def validate_fresh_output(root: Path, config: Mapping[str, Any]) -> Path:
    failed_archive = resolve_repository_path(root, str(config["failed_archive_dir"]))
    output = resolve_repository_path(root, str(config["output_dir"]))
    output_work = output.with_name(f".{output.name}.work")
    if output == failed_archive:
        raise R5LockedInputError("failed-run archive cannot be selected as recovery output")
    if output.exists() or output_work.exists():
        raise R5LockedInputError("recovery output must be a fresh directory")
    return output


def validate_recovery_preconditions(
    root: Path, config: Mapping[str, Any]
) -> dict[str, Any]:
    validate_recovery_config(config)
    authority = validate_authority_file(
        root,
        relative=config["task_transplant_report"],
        expected_sha256=config["task_transplant_report_sha256"],
    )
    locked_reports = (
        (
            "canonical_restore_report",
            "canonical_restore_report_sha256",
            "POSITION_TASK_CANONICAL_RESTORE_PASS",
        ),
        (
            "policy_contract_report",
            "policy_contract_report_sha256",
            "POSITION_TASK_POLICY_CONTRACT_PASS",
        ),
    )
    report_statuses = {}
    for path_key, hash_key, expected_status in locked_reports:
        path = resolve_repository_path(root, config[path_key])
        if not path.is_file() or sha256_file(path) != config[hash_key]:
            raise R5LockedInputError(f"locked input drift: {path_key}")
        value = _json(path)
        if value.get("status") != expected_status:
            raise R5LockedInputError(f"locked input status drift: {path_key}")
        report_statuses[path_key] = expected_status
    root_cause = resolve_repository_path(root, config["termination_root_cause_report"])
    if not root_cause.is_file() or sha256_file(root_cause) != config[
        "termination_root_cause_report_sha256"
    ]:
        raise R5LockedInputError("termination root-cause report drift")
    if "TIME_LIMIT_TERMINATION_NOT_HANDLED" not in root_cause.read_text(
        encoding="utf-8"
    ):
        raise R5LockedInputError("termination root-cause classification drift")
    for commit_key in ("patch_commit", "acceptance_commit", "replaces_failed_run_commit"):
        if subprocess.run(
            ["git", "cat-file", "-e", f"{config[commit_key]}^{{commit}}"],
            cwd=root,
            check=False,
            stdout=subprocess.DEVNULL,
        ).returncode != 0:
            raise R5LockedInputError(f"required commit missing: {commit_key}")
    failed_archive = resolve_repository_path(root, config["failed_archive_dir"])
    marker = failed_archive / config["failed_archive_marker"]
    if not marker.is_file():
        raise R5LockedInputError("failed-run archive marker missing")
    marker_value = _json(marker)
    if marker_value.get("status") != "FAILED_PRE_EXECUTION_ARCHIVE":
        raise R5LockedInputError("failed-run archive status drift")
    validate_fresh_output(root, config)
    service = _json(resolve_repository_path(root, config["service_config"]))
    health_raw = _http_bytes(service["base_url"].rstrip("/") + service["health_path"])
    identity_raw = _http_bytes(service["base_url"].rstrip("/") + service["identity_path"])
    health = json.loads(health_raw)
    identity_hash = hashlib.sha256(identity_raw).hexdigest()
    if health.get("status") != "healthy" or health.get("policy_loaded") is not True:
        raise R5LockedInputError("frozen service health drift")
    if identity_hash != config["required_service_identity_sha256"]:
        raise R5LockedInputError("frozen service identity drift")
    return {
        "schema_version": "c3g_f2_r1_r5_authority_path_report_v1",
        "status": "F2_R1_R5_LOCKED_INPUT_PATH_PASS",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "authority_path": config["task_transplant_report"],
        "authority_path_resolved": str(
            resolve_repository_path(root, config["task_transplant_report"])
        ),
        "authority_sha256": config["task_transplant_report_sha256"],
        "authority_status": authority["status"],
        "audited_task_count": authority["audited_task_count"],
        "locked_report_statuses": report_statuses,
        "termination_root_cause": "TIME_LIMIT_TERMINATION_NOT_HANDLED",
        "patch_commit": config["patch_commit"],
        "acceptance_commit": config["acceptance_commit"],
        "failed_archive_preserved": True,
        "new_output_dir": config["output_dir"],
        "new_output_fresh": True,
        "service_health": health,
        "service_identity_sha256": identity_hash,
        "scientific_protocol_changed": False,
        "termination_semantics_changed": False,
        "only_authority_path_corrected": True,
        "task_selection_authorized": False,
    }


def write_authority_report(path: Path, report: Mapping[str, Any]) -> None:
    if path.exists():
        raise R5LockedInputError("authority path report already exists")
    _atomic_json(path, dict(report))


def _jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        value = json.loads(line)
        if not isinstance(value, dict):
            raise R5LockedInputError(f"JSONL object required: {path}")
        rows.append(value)
    return rows


def independently_validate_recovery(
    root: Path, config: Mapping[str, Any]
) -> dict[str, Any]:
    """Validate all six immutable bundles and the live service after execution."""
    output = resolve_repository_path(root, str(config["output_dir"]))
    try:
        scientific_report = validate_scientific_output(output)
    except Exception as exc:
        raise R5LockedInputError(f"scientific output validation failed: {exc}") from exc
    expected_names = {
        f"{case_id}-repeat-{repeat_index:02d}"
        for case_id in ("known_success", "recovered_time_limit")
        for repeat_index in range(3)
    }
    repeat_root = output / "repeats"
    actual_names = {path.name for path in repeat_root.iterdir() if path.is_dir()}
    if actual_names != expected_names:
        raise R5LockedInputError("recovery repeat directory set drift")
    case_rows: dict[str, list[dict[str, Any]]] = {
        "known_success": [],
        "recovered_time_limit": [],
    }
    termination_steps: dict[str, list[int]] = {
        "known_success": [],
        "recovered_time_limit": [],
    }
    policy_action_rejections = 0
    for name in sorted(expected_names):
        bundle = repeat_root / name
        summary = _json(bundle / "episode_summary.json")
        steps = _jsonl(bundle / "step_rows.jsonl")
        if not steps or steps[-1].get("terminated") is not True:
            raise R5LockedInputError(f"repeat lacks an exact terminal step: {name}")
        case_id = str(summary.get("case_id"))
        if case_id not in case_rows:
            raise R5LockedInputError(f"unknown recovery case: {case_id}")
        case_rows[case_id].append(summary)
        termination_steps[case_id].append(int(steps[-1]["environment_step"]))
        policy_action_rejections += int(summary.get("policy_action_rejection_count", -1))
        if (
            int(summary.get("post_terminal_step_attempts", -1)) != 0
            or int(summary.get("provider_calls_after_terminal", -1)) != 0
            or int(summary.get("infrastructure_failure_count", -1)) != 0
        ):
            raise R5LockedInputError(f"terminal or infrastructure invariant failed: {name}")
    if policy_action_rejections != 0:
        raise R5LockedInputError("policy action rejection count is nonzero")
    for case_id, rows in case_rows.items():
        if len(rows) != 3:
            raise R5LockedInputError(f"case repeat count drift: {case_id}")
        if len(set(termination_steps[case_id])) != 1:
            raise R5LockedInputError(f"termination step nondeterminism: {case_id}")
    success = case_rows["known_success"]
    time_limit = case_rows["recovered_time_limit"]
    if not all(
        row.get("terminal_success") is True
        and row.get("termination_reason") == "SUCCESS"
        for row in success
    ):
        raise R5LockedInputError("known-success outcome drift")
    if not all(
        row.get("terminal_success") is False
        and row.get("termination_reason") == "TIME_LIMIT"
        for row in time_limit
    ):
        raise R5LockedInputError("time-limit outcome drift")
    if termination_steps["recovered_time_limit"] != [400, 400, 400]:
        raise R5LockedInputError("time-limit termination step is not exactly 400")
    service = _json(resolve_repository_path(root, str(config["service_config"])))
    health_raw = _http_bytes(service["base_url"].rstrip("/") + service["health_path"])
    identity_raw = _http_bytes(
        service["base_url"].rstrip("/") + service["identity_path"]
    )
    health = json.loads(health_raw)
    identity_hash = hashlib.sha256(identity_raw).hexdigest()
    if health.get("status") != "healthy" or identity_hash != config[
        "required_service_identity_sha256"
    ]:
        raise R5LockedInputError("post-execution service identity drift")
    return {
        "schema_version": "c3g_f2_r1_r5_independent_validation_v1",
        "status": RECOVERY_PASS,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_scientific_status": scientific_report["status"],
        "repeat_bundles_completed": 6,
        "episodes_completed": 6,
        "case_repeat_counts": {
            case_id: len(rows) for case_id, rows in case_rows.items()
        },
        "termination_steps": termination_steps,
        "post_terminal_step_attempts": 0,
        "provider_requests_after_terminal": 0,
        "infrastructure_failure_count": 0,
        "policy_action_rejection_count": 0,
        "value_error_observed": False,
        "service_identity_drift": False,
        "service_health": health,
        "service_identity_sha256": identity_hash,
        "scientific_protocol_changed": False,
        "termination_semantics_changed": False,
        "only_authority_path_corrected": True,
        "authorization": R1_T6_AUTHORIZED,
        "r1_t6_started": False,
        "full_screen_episode_count": 0,
    }


def write_independent_validation_artifacts(
    root: Path, config: Mapping[str, Any], report: Mapping[str, Any]
) -> dict[str, Any]:
    output = resolve_repository_path(root, str(config["output_dir"]))
    manifest_path = output / str(config["recovery_manifest"])
    report_json = resolve_repository_path(root, str(config["independent_report_json"]))
    report_md = resolve_repository_path(root, str(config["independent_report_md"]))
    route_path = resolve_repository_path(root, str(config["route_report"]))
    for path in (manifest_path, report_json, report_md, route_path):
        if path.exists():
            raise R5LockedInputError(f"independent validation output exists: {path}")
    inventory = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "schema_version": "c3g_f2_r1_r5_recovery_manifest_v1",
        "status": report["status"],
        "files_sha256": inventory,
        "repeat_bundle_count": 6,
        "failed_archive_preserved": True,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    route = {
        "schema_version": "c3g_f2_r1_r5_route_v1",
        "status": report["authorization"],
        "basis": report["status"],
        "r1_t6_started": False,
        "full_screen_episode_count": 0,
    }
    markdown = f"""# F2-R1-R5 Independent Validation

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: validate
- Origin Date: 2026-07-15
- Verification Status: VERIFIED
- Version Label: f2_r1_r5_locked_input_recovery_v1

Status: `{report['status']}`

- Repeat bundles / episodes: 6/6
- Time-limit termination steps: {report['termination_steps']['recovered_time_limit']}
- Post-terminal steps / provider calls: 0 / 0
- Infrastructure failures / policy action rejections: 0 / 0
- Authorization: `{report['authorization']}`
- R1-T6 started: false
"""
    _atomic_json(manifest_path, manifest)
    _atomic_json(report_json, dict(report))
    _atomic_bytes(report_md, markdown.encode("utf-8"))
    _atomic_json(route_path, route)
    return manifest
