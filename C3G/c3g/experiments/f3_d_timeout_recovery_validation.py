"""Independent validation for F3-D-R0 timeout evidence and R1 protocol."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from c3g.utils.hashing import sha256_file, sha256_json


ROUTE = "F3_D_R0_RESUME_PROTOCOL_READY"
PARENTS = (1, 2, 3, 5)


class F3DR0ValidationError(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _canonical(value: Mapping[str, Any]) -> str:
    return sha256_json({key: item for key, item in value.items() if key != "manifest_sha256"})


def _atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _coordinates() -> list[tuple[int, int, int]]:
    return [(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)]


def _client_infer_identity_precedes_payload(client_source: str) -> bool:
    start = client_source.index("    def infer(\n")
    end = client_source.index("\ndef _array_hash", start)
    infer_source = client_source[start:end]
    identity = infer_source.index("identity = self.identity()")
    payload = infer_source.index("payload = build_inference_payload(")
    return identity < payload


def validate_timeout_recovery_audit(*, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    output = root / "outputs/f3_d_timeout_recovery"
    original = root / "outputs/f3_d_candidate_truth_pilot"
    checks: dict[str, bool] = {}

    manifest = _json(output / "F3_D_R0_MANIFEST.json")
    checks["initial_manifest_self_hash_exact"] = _canonical(manifest) == manifest["manifest_sha256"]
    checks["initial_manifest_files_exact"] = all(
        (output / relative).is_file() and sha256_file(output / relative) == expected
        for relative, expected in manifest["files_sha256"].items()
    )
    evidence = _json(output / "F3_D_R0_EVIDENCE_LOCK.json")
    checks["evidence_lock_checks_all_pass"] = (
        evidence["status"] == "F3_D_R0_EVIDENCE_LOCK_PASS"
        and evidence["checks"]["all_checks_pass"] is True
        and all(evidence["checks"].values())
    )
    dirs = sorted(original.glob("branches/row-*/candidate-*/repeat-*"))
    observed: list[tuple[int, int, int]] = []
    branch_exact = True
    providers: list[dict[str, Any]] = []
    for path in dirs:
        summary = _json(path / "branch_summary.json")
        observed.append((summary["parent_row"], summary["candidate_index"], summary["repeat_index"]))
        branch_manifest = _json(path / "branch_manifest.json")
        branch_exact = branch_exact and bool(
            _canonical(branch_manifest) == branch_manifest["manifest_sha256"]
            and all(sha256_file(path / relative) == expected for relative, expected in branch_manifest["files_sha256"].items())
        )
        providers.extend(_jsonl(path / "provider_request_rows.jsonl"))
    checks["original_45_branches_independently_exact"] = len(dirs) == 45 and branch_exact
    checks["original_coordinates_are_frozen_prefix"] = observed == _coordinates()[:45]
    checks["failed_coordinate_not_formally_published"] = not (original / "branches/row-02/candidate-07/repeat-0").exists()
    temporary = sorted(str(path.relative_to(original)) for path in original.glob("branches/**/.*.tmp") if path.is_dir())
    checks["failed_temporary_path_unique"] = temporary == ["branches/row-02/candidate-07/.repeat-0.tmp"]

    latency = _json(output / "F3_D_R0_PROVIDER_LATENCY_AUDIT.json")
    by_parent: dict[str, int] = {}
    by_candidate: dict[str, int] = {}
    for row in providers:
        by_parent[str(row["parent_row"])] = by_parent.get(str(row["parent_row"]), 0) + 1
        by_candidate[str(row["candidate_index"])] = by_candidate.get(str(row["candidate_index"]), 0) + 1
    no_timing = all(
        not ({"latency", "latency_seconds", "request_start_timestamp", "response_timestamp", "duration_ms"} & set(row))
        for row in providers
    )
    no_payload_size = all(
        not ({"request_body_bytes", "payload_bytes", "payload_size"} & set(row)) for row in providers
    )
    checks["successful_request_count_1599_exact"] = len(providers) == 1599
    checks["successful_request_group_counts_exact"] = (
        by_parent == {"1": 864, "2": 735}
        and by_candidate == {"0": 213, "1": 213, "2": 213, "3": 213, "4": 213, "5": 213, "6": 213, "7": 108}
    )
    checks["latency_missingness_reported_without_fabrication"] = bool(
        no_timing and no_payload_size
        and latency["latency_seconds"] == {"minimum": None, "p50": None, "median": None, "p90": None, "p95": None, "p99": None, "maximum": None}
        and latency["sustained_latency_increase"] is None
        and latency["successful_request_near_120_seconds"] is None
        and latency["payload_size_latency_relationship"] is None
        and latency["outcome_fields_read_for_grouping"] is False
    )
    expected_last20 = [row["request_id"] for row in providers[-20:]]
    checks["last_20_successful_request_ids_exact"] = [row["request_id"] for row in latency["last_20_successful_requests"]] == expected_last20

    excerpt = (output / "evidence/service_log_failure_excerpt.log").read_text(encoding="utf-8")
    server = (output / "evidence/server_source_snapshot.py").read_text(encoding="utf-8")
    client = (output / "evidence/client_source_snapshot.py").read_text(encoding="utf-8")
    process = _json(output / "evidence/service_process_snapshot.json")
    root_cause = _json(output / "F3_D_R0_TIMEOUT_ROOT_CAUSE.json")
    checks["identity_get_and_broken_pipe_evidence_exact"] = (
        'GET /identity HTTP/1.1" 200' in excerpt
        and "BrokenPipeError: [Errno 32] Broken pipe" in excerpt
        and "self.wfile.write(body)" in server
        and _client_infer_identity_precedes_payload(client)
    )
    checks["same_service_process_preserved"] = (
        process["process_present"] is True
        and process["pid"] == 656874
        and "server.py --config deployment/runtime_service_config_v3.json" in process["cmdline"]
    )
    checks["root_cause_classification_b_supported"] = bool(
        root_cause["status"] == "SERVICE_QUEUE_OR_PROCESS_STALL"
        and root_cause["classification_route"] == "B"
        and root_cause["failure_stage"] == "CLIENT_INFER_PRE_ACTION_IDENTITY_GET_RESPONSE"
        and root_cause["failed_action_post_reached_server"] is False
        and root_cause["failed_identity_get_reached_server"] is True
        and root_cause["server_exception"] == "BrokenPipeError: [Errno 32] Broken pipe"
        and root_cause["process_restart_evidence"] is False
        and root_cause["service_identity_drift"] is False
        and root_cause["action_semantics_affected"] is False
        and root_cause["specific_stall_mechanism"] is None
        and root_cause["timeout_change_supported"] is False
    )

    eligibility = _json(output / "F3_D_R0_RESUME_ELIGIBILITY.json")
    checks["resume_eligibility_gate_exact"] = bool(
        eligibility["resume_eligible"] is True
        and all(eligibility["checks"].values())
        and eligibility["final_route"] == ROUTE
    )
    resume = _json(output / "F3_D_R1_RESUME_PROTOCOL.json")
    remaining = [(row["parent_row"], row["candidate_index"], row["repeat_index"]) for row in resume["remaining_coordinates"]]
    checks["resume_coordinates_exact_51"] = (
        resume["remaining_branch_count"] == 51
        and remaining == _coordinates()[45:]
        and resume["resume_from_coordinate"] == {"parent_row": 2, "candidate_index": 7, "repeat_index": 0}
    )
    checks["resume_protocol_science_and_transport_exact"] = bool(
        resume["status"] == "F3_D_R1_RESUME_PROTOCOL_FROZEN_NOT_AUTHORIZED_NOT_RUN"
        and resume["authorization"] == "NOT_RECEIVED"
        and resume["original_completed_branches_read_only"] is True
        and resume["original_failed_temporary_path_preserve_and_isolate"] is True
        and resume["runtime"] == {
            "candidate_budget": 8,
            "candidate_execution_prefix": 10,
            "continuation_execution_prefix": 10,
            "policy_seed": 0,
            "max_environment_timestep": 400,
            "client_timeout_seconds": 120.0,
            "client_timeout_changed": False,
            "automatic_retry": False,
        }
        and all(resume["scientific_inputs_unchanged"].values())
        and resume["critic_training_authorized"] is False
        and resume["formal_held_out_authorized"] is False
    )
    forbidden = ("F3_D_METRICS.json", "F3_D_PAIR_STABILITY_ROWS.jsonl", "F3_D_FAMILY_SUMMARY.json", "F3_D_REPORT.json")
    checks["no_partial_formal_metrics"] = not any((original / name).exists() for name in forbidden)
    checks["r0_zero_execution_boundaries"] = bool(
        evidence["new_simulator_resets"] == 0
        and evidence["new_environment_steps"] == 0
        and evidence["new_provider_requests"] == 0
        and evidence["partial_outcomes_used_for_tuning"] is False
        and evidence["critic_trained"] is False
    )
    checks["all_checks_pass"] = all(checks.values())
    validation = {
        "schema_version": "c3g_f3_d_r0_independent_validation_v1",
        "status": "F3_D_R0_INDEPENDENT_VALIDATION_PASS" if checks["all_checks_pass"] else "F3_D_R0_INDEPENDENT_VALIDATION_FAILED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "check_count": len(checks) - 1,
        "checks": checks,
        "final_route": ROUTE if checks["all_checks_pass"] else "F3_D_R0_UNRESOLVED_PROVIDER_TIMEOUT_STOP",
        "audit_implementation_imported": False,
        "new_simulator_branches": 0,
        "new_provider_requests": 0,
        "critic_trained": False,
    }
    current_validation = output / "F3_D_R0_INDEPENDENT_VALIDATION.json"
    preserved_attempt_1 = output / "F3_D_R0_INDEPENDENT_VALIDATION_ATTEMPT_1_FAILED.json"
    if current_validation.exists() and not preserved_attempt_1.exists():
        prior = _json(current_validation)
        if prior.get("status") == "F3_D_R0_INDEPENDENT_VALIDATION_FAILED":
            _atomic_json(preserved_attempt_1, prior)
    validation["attempt_index"] = 2 if preserved_attempt_1.exists() else 1
    validation["attempt_1_failure_preserved"] = preserved_attempt_1.exists()
    _atomic_json(current_validation, validation)
    files = {
        str(path.relative_to(output)): sha256_file(path)
        for path in sorted(output.rglob("*"))
        if path.is_file() and path.name != "F3_D_R0_MANIFEST.json"
    }
    final_manifest = {"schema_version": "c3g_f3_d_r0_manifest_v1", "status": validation["final_route"], "files_sha256": files}
    final_manifest["manifest_sha256"] = sha256_json(final_manifest)
    _atomic_json(output / "F3_D_R0_MANIFEST.json", final_manifest)
    if not checks["all_checks_pass"]:
        raise F3DR0ValidationError(f"R0 independent validation failed: {checks}")
    return validation
