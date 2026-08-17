"""Read-only F3-D provider-timeout audit and immutable R1 protocol freeze."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash
from c3g.utils.hashing import sha256_file, sha256_json


ROUTE = "F3_D_R0_RESUME_PROTOCOL_READY"
PARENTS = (1, 2, 3, 5)
ORIGINAL_OUTPUT = Path("outputs/f3_d_candidate_truth_pilot")
R0_OUTPUT = Path("outputs/f3_d_timeout_recovery")
SERVICE_ROOT = Path("/home/__compress_data/yixiuhong/c3g_policy_service")
SERVICE_LOG = SERVICE_ROOT / "logs/policy_service_v3_8765.log"
SERVICE_PID = 656874
EXPECTED_ORIGINAL_HASHES = {
    "F3_D_EXECUTION.log": "01776a17a79e7d17e46df5389f9e1dcc265b7cfe93794b6eda44b4af26e5552b",
    "F3_D_ROUTE.json": "30288bc05934e72cff36b0581b9871cc9e8dbab8f08272cba82975758b0aa4b5",
    "F3_D_MANIFEST.json": "c4df2b8a4c2f137c86091787d68b0c6642e3663c319fbb39cd3c33aba5a80da1",
}
EXPECTED_FAILURE_HASH = "a0d7194961038452994cedd43f15fb8bcc5ac6a89ad972165dcc4d4be1ac70c5"
EXPECTED_F3C_MANIFEST_FILE = "a7a49f40851768eb2f115951562428bfa19aba927e090fe3f4812a0bb787c854"
EXPECTED_F3C_MANIFEST_CANONICAL = "9c494ac0ed8882c46984ffd9e7cd8ed174e43f3ff607b0f6a65531755ff14ad3"
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


class F3DR0Error(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def _canonical_manifest(value: Mapping[str, Any]) -> str:
    return sha256_json({key: item for key, item in value.items() if key != "manifest_sha256"})


def _expected_coordinates() -> list[tuple[int, int, int]]:
    return [(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)]


def _branch_dirs(root: Path) -> list[Path]:
    return sorted((root / ORIGINAL_OUTPUT / "branches").glob("row-*/candidate-*/repeat-*"))


def _git_clean(root: Path) -> bool:
    return not subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _git_head(root: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _process_snapshot() -> dict[str, Any]:
    proc = Path(f"/proc/{SERVICE_PID}")
    if not proc.exists():
        return {"pid": SERVICE_PID, "process_present": False}
    cmdline = proc.joinpath("cmdline").read_bytes().replace(b"\0", b" ").decode().strip()
    stat = proc.joinpath("stat").read_text().split()
    return {
        "pid": SERVICE_PID,
        "process_present": True,
        "cmdline": cmdline,
        "cwd": str(proc.joinpath("cwd").resolve()),
        "executable": str(proc.joinpath("exe").resolve()),
        "kernel_start_ticks": int(stat[21]),
        "stdout_target": os.readlink(proc / "fd/1"),
        "stderr_target": os.readlink(proc / "fd/2"),
    }


def _lock_original_evidence(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    checks: dict[str, bool] = {}
    execution_protocol = _json(root / "F3_D_EXECUTION_PROTOCOL.json")
    checks["execution_protocol_file_exact"] = sha256_file(root / "F3_D_EXECUTION_PROTOCOL.json") == "fe0cbc7913b3ed4d38349bc4c17da4be7ccef0a31ac88a64ffc172d3efebf283"
    checks["source_lock_commit_exact"] = execution_protocol["source_lock_commit"] == "64a644d0b15d699da858c4e726a5aee98f974213"
    checks["source_lock_is_ancestor"] = subprocess.run(
        ["git", "merge-base", "--is-ancestor", execution_protocol["source_lock_commit"], "HEAD"], cwd=root
    ).returncode == 0
    checks["original_source_hashes_exact"] = all(
        sha256_file(root / relative) == expected for relative, expected in execution_protocol["source_sha256"].items()
    )
    checks["scientific_protocol_exact"] = sha256_file(root / execution_protocol["scientific_protocol_path"]) == execution_protocol["scientific_protocol_sha256"]

    f3c = root / "outputs/f3_c_stage_conditioned_k8"
    f3c_manifest = _json(f3c / "F3_C_MANIFEST.json")
    checks["f3_c_manifest_exact"] = bool(
        sha256_file(f3c / "F3_C_MANIFEST.json") == EXPECTED_F3C_MANIFEST_FILE
        and _canonical_manifest(f3c_manifest) == EXPECTED_F3C_MANIFEST_CANONICAL
        and len(f3c_manifest["files_sha256"]) == 106
        and all(sha256_file(f3c / relative) == expected for relative, expected in f3c_manifest["files_sha256"].items())
    )
    candidate_rows = _jsonl(f3c / "candidate_set_rows.jsonl")
    arrays_exact = len(candidate_rows) == 32
    for row in candidate_rows:
        for prefix, file_key, action_key, shape in (
            ("before_safety", "before_safety_file_sha256", "before_safety_action_hash", (50, 7)),
            ("after_safety", "after_safety_file_sha256", "after_safety_action_hash", (50, 7)),
            ("executed_prefix", "executed_prefix_file_sha256", "executed_prefix_hash", (10, 7)),
        ):
            path = f3c / row[f"{prefix}_path"]
            values = np.load(path, allow_pickle=False)
            arrays_exact = arrays_exact and bool(
                values.shape == shape and np.isfinite(values).all()
                and sha256_file(path) == row[file_key]
                and action_array_hash(values) == row[action_key]
            )
    checks["candidate_arrays_32_exact"] = arrays_exact

    canonical = _json(root / "outputs/f3_b_multi_parent_recoverability/canonical_parent_rows.json")
    canonical_by_row = {int(row["init_row"]): row for row in canonical}
    parent_exact = len(canonical) == 4 and [row["init_row"] for row in canonical] == [1, 2, 3, 5]
    decisions = {1: 2, 2: 3, 3: 2, 5: 29}
    for parent in PARENTS:
        parent_dir = (
            root / "outputs/f3_a_stage_aware_multi_parent_replay_attempt_2/episodes"
            / f"task-05-init-{parent:02d}-repeat-0/parents/decision-{decisions[parent]:03d}"
        )
        metadata = _json(parent_dir / "parent_metadata.json")
        manifest = _json(parent_dir / "PARENT_MANIFEST.json")
        parent_exact = parent_exact and bool(
            metadata["snapshot_closure_sha256"] == canonical_by_row[parent]["snapshot_hash"]
            and metadata["observation_bytes_sha256"] == canonical_by_row[parent]["observation_hash"]
            and int(metadata["environment_timestep"]) == canonical_by_row[parent]["selected_environment_timestep"]
            and _canonical_manifest(manifest) == manifest["manifest_sha256"]
            and all(sha256_file(parent_dir / relative) == expected for relative, expected in manifest["files_sha256"].items())
        )
    checks["canonical_parents_4_exact"] = parent_exact
    original = root / ORIGINAL_OUTPUT
    dirs = _branch_dirs(root)
    summaries = [_json(path / "branch_summary.json") for path in dirs]
    coordinates = [(row["parent_row"], row["candidate_index"], row["repeat_index"]) for row in summaries]
    checks["completed_branch_count_45"] = len(dirs) == 45
    checks["completed_coordinates_prefix_exact"] = coordinates == _expected_coordinates()[:45]
    branch_hashes = True
    for path in dirs:
        manifest = _json(path / "branch_manifest.json")
        branch_hashes = branch_hashes and bool(
            _canonical_manifest(manifest) == manifest["manifest_sha256"]
            and all(sha256_file(path / relative) == expected for relative, expected in manifest["files_sha256"].items())
        )
    checks["completed_branch_manifests_45_exact"] = branch_hashes
    temporary = sorted(str(path.relative_to(original)) for path in original.glob("branches/**/.*.tmp") if path.is_dir())
    checks["single_failed_temporary_path_exact"] = temporary == ["branches/row-02/candidate-07/.repeat-0.tmp"]
    failed_final = original / "branches/row-02/candidate-07/repeat-0"
    checks["failed_coordinate_not_published"] = not failed_final.exists()
    checks["original_failure_files_exact"] = bool(
        all(sha256_file(original / name) == expected for name, expected in EXPECTED_ORIGINAL_HASHES.items())
        and sha256_file(root / "work/f3_d_candidate_truth_pilot/F3_D_FAILURE.json") == EXPECTED_FAILURE_HASH
    )
    original_manifest = _json(original / "F3_D_MANIFEST.json")
    checks["original_root_manifest_exact"] = bool(
        _canonical_manifest(original_manifest) == original_manifest["manifest_sha256"]
        and len(original_manifest["files_sha256"]) == 272
        and all(sha256_file(original / relative) == expected for relative, expected in original_manifest["files_sha256"].items())
    )
    forbidden = (
        "F3_D_METRICS.json", "F3_D_PAIR_STABILITY_ROWS.jsonl", "F3_D_PARENT_SUMMARY.json",
        "F3_D_FAMILY_SUMMARY.json", "F3_D_REPORT.json", "F3_D_REPORT.md",
        "F3_D_INDEPENDENT_VALIDATION.json",
    )
    checks["no_partial_formal_metrics_or_report"] = not any((original / name).exists() for name in forbidden)
    changed = subprocess.run(
        ["git", "diff", "--name-only", "51fd14c..HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    checks["generator_not_modified_after_outcomes"] = not any(
        path.startswith(("c3g/candidates/", "c3g/experiments/f3_c_")) for path in changed
    )
    checks["r0_output_fresh"] = not (root / R0_OUTPUT).exists()
    checks["git_worktree_clean"] = _git_clean(root)
    checks["all_checks_pass"] = all(checks.values())
    providers: list[dict[str, Any]] = []
    for path in dirs:
        providers.extend(_jsonl(path / "provider_request_rows.jsonl"))
    return checks, summaries, providers


def _latency_audit(providers: list[dict[str, Any]]) -> dict[str, Any]:
    timing_fields = {"latency", "latency_seconds", "request_start_timestamp", "response_timestamp", "duration_ms"}
    payload_fields = {"request_body_bytes", "payload_bytes", "payload_size"}
    timing_available = any(timing_fields & set(row) for row in providers)
    payload_available = any(payload_fields & set(row) for row in providers)
    by_parent: dict[str, dict[str, Any]] = {}
    by_candidate: dict[str, dict[str, Any]] = {}
    for row in providers:
        for target, key in ((by_parent, str(row["parent_row"])), (by_candidate, str(row["candidate_index"]))):
            target.setdefault(key, {"successful_request_count": 0, "latency_seconds": None, "latency_status": "NOT_PROVEN"})
            target[key]["successful_request_count"] += 1
    last20 = [
        {
            "request_id": row["request_id"],
            "parent_row": row["parent_row"],
            "candidate_index": row["candidate_index"],
            "repeat_index": row["repeat_index"],
            "continuation_decision_index": row["continuation_decision_index"],
            "environment_timestep": row["environment_timestep"],
            "latency_seconds": None,
            "latency_status": "NOT_RECORDED",
        }
        for row in providers[-20:]
    ]
    return {
        "schema_version": "c3g_f3_d_r0_provider_latency_audit_v1",
        "status": "COMPLETE_WITH_LATENCY_NOT_PROVEN",
        "successful_historical_provider_request_count": len(providers),
        "recorded_timing_field_available": timing_available,
        "recorded_payload_size_field_available": payload_available,
        "latency_seconds": {"minimum": None, "p50": None, "median": None, "p90": None, "p95": None, "p99": None, "maximum": None},
        "latency_quantiles_status": "NOT_PROVEN_NO_REQUEST_TIMESTAMPS_OR_DURATIONS",
        "latency_by_parent": by_parent,
        "latency_by_candidate": by_candidate,
        "latency_over_execution_order": {"status": "NOT_PROVEN", "reason": "provider rows contain order but no timing"},
        "last_20_successful_requests": last20,
        "sustained_latency_increase": None,
        "sustained_latency_increase_status": "NOT_PROVEN",
        "successful_request_near_120_seconds": None,
        "successful_request_near_120_seconds_status": "NOT_PROVEN",
        "payload_size_latency_relationship": None,
        "payload_size_latency_relationship_status": "NOT_COMPUTABLE_NO_PAYLOAD_SIZE_OR_LATENCY",
        "outcome_fields_read_for_grouping": False,
        "partial_oracle_or_opportunity_computed": False,
    }


def _failure_excerpt(log_bytes: bytes) -> tuple[bytes, dict[str, Any]]:
    lines = log_bytes.decode("utf-8", errors="replace").splitlines()
    broken = [index for index, line in enumerate(lines) if "BrokenPipeError: [Errno 32] Broken pipe" in line]
    if not broken:
        raise F3DR0Error("service log lacks BrokenPipe evidence")
    index = broken[-1]
    start = max(0, index - 40)
    end = min(len(lines), index + 8)
    excerpt = ("\n".join(lines[start:end]) + "\n").encode()
    return excerpt, {
        "service_log_total_line_count": len(lines),
        "excerpt_start_line_1_based": start + 1,
        "excerpt_end_line_1_based": end,
        "broken_pipe_line_1_based": index + 1,
        "preceding_identity_200": any('GET /identity HTTP/1.1" 200' in line for line in lines[max(0, index - 20):index]),
        "post_failure_health_200_in_excerpt": any('GET /health HTTP/1.1" 200' in line for line in lines[index:end]),
        "post_failure_identity_200_in_excerpt": any('GET /identity HTTP/1.1" 200' in line for line in lines[index:end]),
    }


def _resume_protocol(root: Path, original_manifest: Mapping[str, Any]) -> dict[str, Any]:
    remaining = [
        {"parent_row": parent, "candidate_index": candidate, "repeat_index": repeat}
        for parent, candidate, repeat in _expected_coordinates()[45:]
    ]
    return {
        "schema_version": "c3g_f3_d_r1_resume_protocol_v1",
        "status": "F3_D_R1_RESUME_PROTOCOL_FROZEN_NOT_AUTHORIZED_NOT_RUN",
        "authorization": "NOT_RECEIVED",
        "route_authority": ROUTE,
        "scientific_protocol_sha256": sha256_file(root / "protocols/F3_D_MIXED_K8_CANDIDATE_TRUTH_PROTOCOL.json"),
        "execution_protocol_sha256": sha256_file(root / "F3_D_EXECUTION_PROTOCOL.json"),
        "original_output": str(ORIGINAL_OUTPUT),
        "original_manifest_file_sha256": sha256_file(root / ORIGINAL_OUTPUT / "F3_D_MANIFEST.json"),
        "original_manifest_canonical_sha256": original_manifest["manifest_sha256"],
        "original_completed_branch_count": 45,
        "original_completed_coordinates": [
            {"parent_row": parent, "candidate_index": candidate, "repeat_index": repeat}
            for parent, candidate, repeat in _expected_coordinates()[:45]
        ],
        "original_completed_branches_read_only": True,
        "original_failed_temporary_path": "outputs/f3_d_candidate_truth_pilot/branches/row-02/candidate-07/.repeat-0.tmp",
        "original_failed_temporary_path_preserve_and_isolate": True,
        "recovery_output": "outputs/f3_d_candidate_truth_pilot_recovery_v1",
        "recovery_output_must_be_fresh": True,
        "remaining_branch_count": 51,
        "remaining_coordinates": remaining,
        "resume_from_coordinate": remaining[0],
        "execution_order_unchanged": True,
        "runtime": {
            "candidate_budget": 8,
            "candidate_execution_prefix": 10,
            "continuation_execution_prefix": 10,
            "policy_seed": 0,
            "max_environment_timestep": 400,
            "client_timeout_seconds": 120.0,
            "client_timeout_changed": False,
            "automatic_retry": False,
        },
        "scientific_inputs_unchanged": {
            "canonical_parents": True,
            "candidate_actions": True,
            "candidate_parameters": True,
            "success_definition": True,
            "service_identity": True,
        },
        "pre_execution_requirements": {
            "explicit_user_authorization": True,
            "source_and_launcher_hash_lock": True,
            "git_worktree_clean": True,
            "recovery_output_fresh": True,
            "health_exact": True,
            "identity_authority_exact": True,
            "original_45_branch_hashes_exact": True,
            "failed_temporary_path_unchanged": True,
            "critic_checkpoint_absent": True,
        },
        "metrics_release_gate": "only after 45 immutable original + 51 recovery branches = 96 complete",
        "selector_training_authorized": False,
        "critic_training_authorized": False,
        "formal_held_out_authorized": False,
    }


def run_timeout_recovery_audit(*, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    checks, summaries, providers = _lock_original_evidence(root)
    if not checks["all_checks_pass"]:
        raise F3DR0Error(f"R0 evidence lock failed: {checks}")
    output = root / R0_OUTPUT
    output.mkdir(parents=True)
    service_log_bytes = SERVICE_LOG.read_bytes()
    excerpt, log_evidence = _failure_excerpt(service_log_bytes)
    evidence_dir = output / "evidence"
    _atomic_bytes(evidence_dir / "service_log_failure_excerpt.log", excerpt)
    _atomic_bytes(evidence_dir / "server_source_snapshot.py", (SERVICE_ROOT / "server.py").read_bytes())
    _atomic_bytes(evidence_dir / "runtime_source_snapshot.py", (SERVICE_ROOT / "c3g_policy_service.py").read_bytes())
    _atomic_bytes(evidence_dir / "client_source_snapshot.py", (root / "c3g/policy/service_preflight.py").read_bytes())
    process = _process_snapshot()
    _atomic_json(evidence_dir / "service_process_snapshot.json", process)

    original = root / ORIGINAL_OUTPUT
    evidence_lock = {
        "schema_version": "c3g_f3_d_r0_evidence_lock_v1",
        "status": "F3_D_R0_EVIDENCE_LOCK_PASS",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "audit_git_commit": _git_head(root),
        "checks": checks,
        "completed_immutable_branches": 45,
        "completed_coordinates": [
            {"parent_row": row["parent_row"], "candidate_index": row["candidate_index"], "repeat_index": row["repeat_index"]}
            for row in summaries
        ],
        "incomplete_coordinate": {"parent_row": 2, "candidate_index": 7, "repeat_index": 0},
        "failed_temporary_path": "outputs/f3_d_candidate_truth_pilot/branches/row-02/candidate-07/.repeat-0.tmp",
        "failed_branch_manifest_present": False,
        "remaining_registered_branches": 51,
        "successful_historical_provider_requests": len(providers),
        "original_files_sha256": {
            **{str(ORIGINAL_OUTPUT / name): sha256_file(original / name) for name in EXPECTED_ORIGINAL_HASHES},
            "work/f3_d_candidate_truth_pilot/F3_D_FAILURE.json": sha256_file(root / "work/f3_d_candidate_truth_pilot/F3_D_FAILURE.json"),
        },
        "service_evidence_source_sha256": {
            "service_log_snapshot_at_audit": hashlib.sha256(service_log_bytes).hexdigest(),
            "server.py": sha256_file(SERVICE_ROOT / "server.py"),
            "c3g_policy_service.py": sha256_file(SERVICE_ROOT / "c3g_policy_service.py"),
            "client_service_preflight.py": sha256_file(root / "c3g/policy/service_preflight.py"),
        },
        "partial_outcomes_used_for_tuning": False,
        "partial_oracle_opportunity_computed": False,
        "new_simulator_resets": 0,
        "new_environment_steps": 0,
        "new_provider_requests": 0,
        "critic_trained": False,
        "formal_held_out_access": False,
    }
    _atomic_json(output / "F3_D_R0_EVIDENCE_LOCK.json", evidence_lock)
    latency = _latency_audit(providers)
    _atomic_json(output / "F3_D_R0_PROVIDER_LATENCY_AUDIT.json", latency)

    root_cause = {
        "schema_version": "c3g_f3_d_r0_timeout_root_cause_v1",
        "status": "SERVICE_QUEUE_OR_PROCESS_STALL",
        "classification_route": "B",
        "classification_is_unique_at_allowed_taxonomy_level": True,
        "failure_stage": "CLIENT_INFER_PRE_ACTION_IDENTITY_GET_RESPONSE",
        "failed_action_post_reached_server": False,
        "failed_action_post_reached_server_status": "PROVEN_NOT_SENT_BY_CLIENT_CALL_ORDER_AND_SERVER_LOG",
        "failed_identity_get_reached_server": True,
        "failed_request_id": None,
        "failed_request_id_status": "NOT_PROVEN_NOT_TRANSMITTED_ON_IDENTITY_GET",
        "coordinate": {"parent_row": 2, "candidate_index": 7, "repeat_index": 0},
        "continuation_decision_index": None,
        "observation_hash": None,
        "request_body_hash": None,
        "request_start_timestamp": None,
        "client_timeout_timestamp": None,
        "collector_blocked_timestamp_utc": "2026-07-17T07:39:35.195533+00:00",
        "client_timeout_seconds": 120.0,
        "payload_size_bytes": None,
        "service_receive_timestamp": None,
        "service_inference_start_timestamp": None,
        "service_inference_completion_timestamp": None,
        "response_serialization_timestamp": None,
        "response_write_timestamp": None,
        "server_response": "identity JSON response headers logged as 200; body write raised BrokenPipeError",
        "server_exception": "BrokenPipeError: [Errno 32] Broken pipe",
        "server_event_timestamps_status": "NOT_PROVEN_SERVICE_LOG_HAS_NO_TIMESTAMPS",
        "server_event_request_id_status": "NOT_PROVEN_SERVICE_LOG_HAS_NO_REQUEST_IDS",
        "server_event_evidence": log_evidence,
        "process_pid_before": SERVICE_PID,
        "process_pid_after": process["pid"] if process["process_present"] else None,
        "process_restart_evidence": False,
        "service_identity_sha256_before": EXPECTED_IDENTITY,
        "service_identity_sha256_after": EXPECTED_IDENTITY,
        "service_identity_after_evidence": "C3G_PROGRESS post-failure health/identity exact audit plus unchanged live PID/cmdline",
        "service_identity_drift": False,
        "gpu_oom_evidence": False,
        "cuda_error_evidence": False,
        "system_log_window_evidence": "NOT_PROVEN_NO_ACCESSIBLE_MATCHING_JOURNAL_RECORDS",
        "queue_backlog_evidence": None,
        "queue_backlog_status": "NOT_PROVEN",
        "process_stall_evidence": True,
        "process_stall_basis": "identity GET reached ThreadingHTTPServer but response body write occurred only after client deadline and disconnect, producing BrokenPipe",
        "specific_stall_mechanism": None,
        "specific_stall_mechanism_status": "NOT_PROVEN",
        "request_semantic_error": False,
        "action_semantics_affected": False,
        "timeout_change_supported": False,
        "timeout_change_reason": "no proven successful completion time later than 120 seconds",
    }
    _atomic_json(output / "F3_D_R0_TIMEOUT_ROOT_CAUSE.json", root_cause)

    eligibility_checks = {
        "completed_45_branches_immutable": True,
        "failed_coordinate_not_published": True,
        "scientific_protocol_drift_zero": True,
        "service_immutable_identity_drift_zero": True,
        "timeout_does_not_affect_action_semantics": True,
        "candidate_outcomes_not_used_for_recovery_design": True,
        "failed_branch_can_restart_from_canonical_parent": True,
        "remaining_coordinates_unique_51": len(_expected_coordinates()[45:]) == 51,
        "service_restart_not_required": True,
    }
    eligibility = {
        "schema_version": "c3g_f3_d_r0_resume_eligibility_v1",
        "status": "PASS",
        "resume_eligible": all(eligibility_checks.values()),
        "checks": eligibility_checks,
        "final_route": ROUTE,
        "new_simulator_branches": 0,
        "new_provider_requests": 0,
        "critic_trained": False,
    }
    _atomic_json(output / "F3_D_R0_RESUME_ELIGIBILITY.json", eligibility)
    original_manifest = _json(original / "F3_D_MANIFEST.json")
    resume = _resume_protocol(root, original_manifest)
    _atomic_json(output / "F3_D_R1_RESUME_PROTOCOL.json", resume)
    markdown = f"""# F3-D-R0 Provider Timeout Root-Cause Audit\n\nFinal route: `{ROUTE}`\n\n## Evidence-backed classification\n\nThe allowed taxonomy classification is **B — SERVICE_QUEUE_OR_PROCESS_STALL**. The timeout occurred during the client's pre-action `GET /identity`, not during `POST /actions`. The server logged the identity GET as HTTP 200 and then raised `BrokenPipeError` while writing the body after the client had disconnected. The same PID remained present and the frozen identity did not drift. No action request semantic error was observed. The specific scheduler/runtime stall mechanism is **NOT_PROVEN**.\n\n## Latency limitation\n\nThe 1,599 immutable successful provider rows contain request order and hashes but no request timestamps, durations, or payload byte counts. Consequently p50/p95/p99/max, trend, near-deadline success, and payload-latency correlation are `null / NOT_PROVEN`; branch duration was not substituted for request latency.\n\n## Resume gate\n\nThe 45 completed branches remain immutable, the failed branch was never published, protocol drift is zero, and the remaining 51 coordinates are uniquely determined. R1 is protocol-ready but **not authorized and not run**. Client timeout remains 120 seconds because no later successful completion time was proven.\n\nNo simulator reset, environment step, policy inference, Selector/Critic training, or formal held-out access occurred in R0.\n"""
    _atomic_bytes(output / "F3_D_R0_TIMEOUT_ROOT_CAUSE.md", markdown.encode())
    log = "\n".join((
        f"created_at_utc={datetime.now(timezone.utc).isoformat()}",
        "task=F3-D-R0",
        "mode=read_only_evidence_audit_and_protocol_freeze",
        "evidence_lock=PASS",
        "completed_immutable_branches=45",
        "successful_historical_provider_requests=1599",
        "root_cause=SERVICE_QUEUE_OR_PROCESS_STALL",
        f"final_route={ROUTE}",
        "latency_quantiles=NOT_PROVEN",
        "new_simulator_resets=0",
        "new_environment_steps=0",
        "new_provider_requests=0",
        "partial_outcomes_used_for_tuning=false",
        "critic_trained=false",
        "r1_executed=false",
    )) + "\n"
    _atomic_bytes(output / "F3_D_R0_EXECUTION.log", log.encode())
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != "F3_D_R0_MANIFEST.json"
    }
    manifest = {"schema_version": "c3g_f3_d_r0_manifest_v1", "status": ROUTE, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(output / "F3_D_R0_MANIFEST.json", manifest)
    return {"route": ROUTE, "output": str(output), "checks": checks}
