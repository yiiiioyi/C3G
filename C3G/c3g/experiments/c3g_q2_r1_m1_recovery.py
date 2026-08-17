"""Prefix-preserving M1 recovery attempt-2; executable only after explicit T0."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.f6_r2_execution import (
    _append_log,
    _atomic_json,
    _atomic_jsonl,
    _json,
    _jsonl,
    _preflight,
    _run_branch,
)
from c3g.utils.hashing import sha256_file, sha256_json

BASE_REL = "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
RECOVERY_REL = BASE_REL + "/recovery_attempt_2"
FAMILY = "OBJECT_CENTRIC_GEOMETRY_K8"


class M1RecoveryError(RuntimeError):
    pass


def _verify_self_hash(payload: dict, field: str) -> bool:
    return sha256_json({key: value for key, value in payload.items() if key != field}) == payload[field]


def run(root: Path) -> dict:
    root = root.resolve()
    base = root / BASE_REL
    recovery = root / RECOVERY_REL
    execution = recovery / "execution"
    protocol = _json(recovery / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json")
    protocol_validation = _json(recovery / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL_INDEPENDENT_VALIDATION.json")
    t0_path = recovery / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0.json"
    t0_validation_path = recovery / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0_INDEPENDENT_VALIDATION.json"

    # These checks deliberately precede preflight and any output-directory creation.
    if not t0_path.exists() or not t0_validation_path.exists():
        raise M1RecoveryError("explicit recovery authorization T0 is absent")
    t0 = _json(t0_path)
    t0_validation = _json(t0_validation_path)
    if protocol["status"] != "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREREGISTERED_AWAITING_EXPLICIT_AUTHORIZATION":
        raise M1RecoveryError("recovery protocol status mismatch")
    if protocol_validation["status"] != "PASS" or t0["status"] != "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZED_T0_PASS_NOT_RUN" or t0_validation["status"] != "PASS":
        raise M1RecoveryError("recovery authority chain invalid")
    if not _verify_self_hash(t0, "t0_sha256") or not _verify_self_hash(t0_validation, "validation_sha256"):
        raise M1RecoveryError("authorization T0 hash invalid")
    if not t0["explicit_user_authorization_recorded"]:
        raise M1RecoveryError("explicit authorization not recorded")
    if execution.exists():
        raise M1RecoveryError("attempt-2 execution path is not fresh; retry forbidden")

    source_paths = {
        "shared_runner": root / "c3g/experiments/f6_r2_execution.py",
        "recovery_runner": root / "c3g/experiments/c3g_q2_r1_m1_recovery.py",
        "recovery_wrapper": root / "scripts/run_c3g_q2_r1_m1_recovery_attempt_2.py",
        "authorization_locker": root / "scripts/lock_c3g_q2_r1_m1_recovery_attempt_2_authorization_t0.py",
        "authorization_validator": root / "scripts/validate_c3g_q2_r1_m1_recovery_attempt_2_authorization_t0.py",
        "completion_validator": root / "scripts/validate_c3g_q2_r1_m1_recovery_attempt_2_completion.py",
        "publisher": root / "scripts/publish_c3g_q2_r1_m1_recovery_attempt_2.py",
        "publication_validator": root / "scripts/validate_c3g_q2_r1_m1_recovery_attempt_2_publication.py",
        "post_publication_audit": root / "scripts/audit_c3g_q2_r1_m1_recovery_attempt_2_post_publication.py",
        "original_protocol": base / "C3G_Q2_R1_M1_PROTOCOL.json",
        "original_workload": base / "C3G_Q2_R1_M1_WORKLOAD.jsonl",
        "historical_reuse_inventory": base / "C3G_Q2_R1_M1_REUSE_INVENTORY.json",
        "recovery_protocol": recovery / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json",
        "recovery_protocol_validation": recovery / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL_INDEPENDENT_VALIDATION.json",
        "prefix_inventory": recovery / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREFIX_INVENTORY.json",
        "remaining_workload": recovery / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_REMAINING_WORKLOAD.jsonl",
    }
    if any(sha256_file(path) != t0["source_hashes"].get(name) for name, path in source_paths.items()):
        raise M1RecoveryError("authorization T0 source drift")

    prefix_inventory = _json(source_paths["prefix_inventory"])["rows"]
    for row in prefix_inventory:
        directory = root / row["source_directory"]
        if sha256_file(directory / "branch_summary.json") != row["branch_summary_sha256"] or sha256_file(directory / "branch_manifest.json") != row["branch_manifest_sha256"]:
            raise M1RecoveryError("attempt-1 prefix drift")
    if len(prefix_inventory) != 188:
        raise M1RecoveryError("attempt-1 prefix count drift")

    remaining = _jsonl(source_paths["remaining_workload"])
    if len(remaining) != 28:
        raise M1RecoveryError("remaining suffix count drift")
    failed_partial = root / protocol["failed_partial_boundary"]["directory"]
    if not failed_partial.is_dir():
        raise M1RecoveryError("attempt-1 failed partial scene drift")

    service = _preflight(root, "c1_oc")
    if service["identity_sha"] != t0["service_identity_sha256"]:
        raise M1RecoveryError("service identity drift")

    failures = {int(row["canonical_row"]): row for row in service["parents"] if row["split"] == "discovery"}
    successes = {
        int(row["canonical_row"]): row
        for row in _json(root / "outputs/f7_b_harm_collection_v1/F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"]
    }
    parents = {**failures, **successes}
    controller = _json(root / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"]
    graphs = {
        "source_template_row0": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": _json(root / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    collector_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    started = datetime.now(timezone.utc).isoformat()
    recovery_rows = []
    log = execution / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_EXECUTION.log"
    try:
        for entry in remaining:
            parent = int(entry["canonical_row"])
            candidate = int(entry["candidate_index"])
            repeat = int(entry["repeat"])
            coordinate = dict(entry["original_coordinate"])
            coordinate["coordinate_sha256"] = coordinate["m1_coordinate_sha256"]
            summary = _run_branch(
                root=root,
                output=execution,
                family=FAMILY,
                parent=parents[parent],
                coordinate=coordinate,
                repeat=repeat,
                base_protocol=service["base_protocol"],
                schema=service["schema"],
                client=service["client"],
                identity=service["identity"],
                identity_sha=service["identity_sha"],
                graphs=graphs,
                controller=controller,
                collector_commit=collector_commit,
                temporary_namespace="c3g-q2-r1-m1-recovery-attempt-2",
                summary_extras={
                    "schema_version": "c3g_q2_r1_m1_new_branch_v1",
                    "formal_fraction": 0.5,
                    "full_duration_steps": coordinate["full_duration_steps"],
                    "evidence_mode": "NEW_SIMULATOR",
                    "m1_mapping_coordinate_sha256": coordinate["m1_coordinate_sha256"],
                    "action_rejection": False,
                    "infrastructure_failure": False,
                    "m1_recovery_attempt": 2,
                },
                write_branch_launcher_artifacts=True,
                capture_handoff_snapshot=True,
                request_namespace=f"c3g-q2-r1-m1-recovery-attempt-2-fixed050-candidate-{candidate:02d}",
            )
            recovery_rows.append(summary)
            _append_log(
                log,
                f"recovery_branch_complete={len(recovery_rows)}/28 unified_new={188 + len(recovery_rows)}/216 "
                f"row={parent} candidate={candidate} repeat={repeat} success={str(summary['terminal_success']).lower()} "
                f"steps={summary['simulator_step_count']} provider={summary['provider_request_count']}",
            )
    except Exception as exc:
        failure = {
            "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_failure_v1",
            "status": "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_INFRASTRUCTURE_BLOCKED",
            "attempt_1_prefix_preserved": 188,
            "completed_recovery_rows": len(recovery_rows),
            "unified_completed_new_rows": 188 + len(recovery_rows),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "automatic_retry": False,
            "scientific_route_published": False,
        }
        failure["failure_sha256"] = sha256_json(failure)
        _atomic_json(execution / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_FAILURE_LOCK.json", failure)
        raise

    if len(recovery_rows) != 28:
        raise M1RecoveryError("recovery did not complete exactly 28 branches")

    prefix_summaries = [_json(root / row["source_directory"] / "branch_summary.json") for row in prefix_inventory]
    unified_new = prefix_summaries + recovery_rows
    new_registry = {
        (int(row["canonical_row"]), int(row["candidate_index"]), int(row["repeat"])): row
        for row in unified_new
    }
    if len(new_registry) != 216:
        raise M1RecoveryError("unified new-branch registry mismatch")

    original_workload = _jsonl(base / "C3G_Q2_R1_M1_WORKLOAD.jsonl")
    reuse_rows = _json(base / "C3G_Q2_R1_M1_REUSE_INVENTORY.json")["rows"]
    reuse_registry = {(row["canonical_row"], row["candidate_index"], row["repeat"]): row for row in reuse_rows}
    formal_rows = []
    for coordinate in original_workload:
        parent, candidate = int(coordinate["canonical_row"]), int(coordinate["candidate_index"])
        for repeat in range(3):
            if candidate in (0, 1):
                registered = reuse_registry[(parent, candidate, repeat)]
                source = root / registered["source_directory"]
                summary = dict(_json(source / "branch_summary.json"))
                summary.update(
                    {
                        "m1_schema_version": "c3g_q2_r1_m1_formal_row_v1",
                        "formal_fraction": 0.5,
                        "evidence_mode": "READ_ONLY_REUSE",
                        "m1_source_directory": registered["source_directory"],
                        "m1_source_branch_summary_sha256": registered["branch_summary_sha256"],
                        "m1_source_branch_manifest_sha256": registered["branch_manifest_sha256"],
                        "m1_execution_identity_sha256": registered["execution_identity_sha256"],
                        "m1_mapping_coordinate_sha256": coordinate["m1_coordinate_sha256"],
                    }
                )
            else:
                summary = new_registry[(parent, candidate, repeat)]
            formal_rows.append(summary)
    if len(formal_rows) != 288:
        raise M1RecoveryError("unified formal inventory mismatch")

    formal_path = execution / "C3G_Q2_R1_M1_FORMAL_ROWS.jsonl"
    new_path = execution / "C3G_Q2_R1_M1_NEW_BRANCH_ROWS.jsonl"
    recovery_path = execution / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_NEW_ROWS.jsonl"
    _atomic_jsonl(formal_path, formal_rows)
    _atomic_jsonl(new_path, unified_new)
    _atomic_jsonl(recovery_path, recovery_rows)
    completion = {
        "schema_version": "c3g_q2_r1_m1_recovery_attempt_2_completion_v1",
        "status": "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "formal": 288,
        "historical_reuse": 72,
        "attempt_1_prefix": 188,
        "attempt_2_new": 28,
        "unified_new": 216,
        "attempt_1_reruns": 0,
        "automatic_retry": False,
        "simulator_resets_attempt_2": sum(row["simulator_reset_count"] for row in recovery_rows),
        "simulator_steps_attempt_2": sum(row["simulator_step_count"] for row in recovery_rows),
        "provider_requests_attempt_2": sum(row["provider_request_count"] for row in recovery_rows),
        "unified_terminal_success_branches": sum(bool(row["terminal_success"]) for row in formal_rows),
        "infrastructure_failures": sum(bool(row["infrastructure_failure"]) for row in recovery_rows),
        "action_rejections": sum(bool(row["action_rejection"]) for row in recovery_rows),
        "post_terminal_env_steps": sum(row["post_terminal_env_step_count"] for row in recovery_rows),
        "service_identity_sha256": service["identity_sha"],
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "formal_rows_sha256": sha256_file(formal_path),
        "new_rows_sha256": sha256_file(new_path),
        "recovery_rows_sha256": sha256_file(recovery_path),
    }
    completion["completion_sha256"] = sha256_json(completion)
    _atomic_json(execution / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION.json", completion)
    return completion
