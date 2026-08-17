from __future__ import annotations

import hashlib
import json
import urllib.request
from pathlib import Path
from typing import Any, Iterable, Mapping


BLOCKED = "PIPELINE_BLOCKED_INSUFFICIENT_FAILURE_EVIDENCE"
PROTOCOL_LOCKED = "F2_T5_PROTOCOL_LOCKED_NOT_EXECUTED"


class FailureRecoverabilityAuditError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(value, encoding="utf-8")
    temporary.replace(path)


def _http_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5.0) as response:
        return response.read()


def _nested_key_paths(value: Any, prefix: str = "") -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    if isinstance(value, Mapping):
        for key, nested in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            found.setdefault(str(key), []).append(path)
            child = _nested_key_paths(nested, path)
            for child_key, paths in child.items():
                found.setdefault(child_key, []).extend(paths)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            child = _nested_key_paths(nested, f"{prefix}[{index}]")
            for child_key, paths in child.items():
                found.setdefault(child_key, []).extend(paths)
    return found


def _verify_protocol(root: Path, protocol: Mapping[str, Any]) -> None:
    if protocol.get("status") != PROTOCOL_LOCKED:
        raise FailureRecoverabilityAuditError("F2-T5 protocol is not locked")
    selected = protocol["selected_task"]
    if (selected["suite"], int(selected["task_id"])) != (
        "libero_spatial_swap",
        5,
    ):
        raise FailureRecoverabilityAuditError("selected task drift")
    authority = protocol["authority_inputs"]
    for path_key, hash_key in (
        ("formal_report", "formal_report_sha256"),
        ("formal_manifest", "formal_manifest_file_sha256"),
        ("selected_task_route", "selected_task_route_sha256"),
        ("screen_config", "screen_config_sha256"),
        ("service_config", "service_config_sha256"),
    ):
        path = root / str(authority[path_key])
        if sha256_file(path) != authority[hash_key]:
            raise FailureRecoverabilityAuditError(f"authority input drift: {path_key}")
    completed = __import__("subprocess").run(
        ["git", "cat-file", "-e", f"{authority['termination_patch_commit']}^{{commit}}"],
        cwd=root,
        check=False,
        capture_output=True,
    )
    if completed.returncode != 0:
        raise FailureRecoverabilityAuditError("termination patch commit unavailable")


def _verify_episode_bundles(
    root: Path, protocol: Mapping[str, Any]
) -> list[dict[str, Any]]:
    authority = protocol["authority_inputs"]
    output = root / str(authority["screen_output_dir"])
    manifest = load_json(root / str(authority["formal_manifest"]))
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if sha256_json(canonical) != authority["formal_manifest_canonical_sha256"]:
        raise FailureRecoverabilityAuditError("formal manifest canonical hash drift")
    if manifest.get("manifest_sha256") != authority["formal_manifest_canonical_sha256"]:
        raise FailureRecoverabilityAuditError("formal manifest registered hash drift")
    files = manifest.get("files_sha256", {})
    for relative, expected in files.items():
        if sha256_file(output / relative) != expected:
            raise FailureRecoverabilityAuditError(f"formal output drift: {relative}")
    bundles: list[dict[str, Any]] = []
    for relative in sorted(files):
        if not relative.endswith("/EPISODE_MANIFEST.json"):
            continue
        episode_manifest = load_json(output / relative)
        registered = episode_manifest.get("manifest_sha256")
        episode_canonical = {
            key: value
            for key, value in episode_manifest.items()
            if key != "manifest_sha256"
        }
        if sha256_json(episode_canonical) != registered:
            raise FailureRecoverabilityAuditError(
                f"episode bundle manifest hash invalid: {relative}"
            )
        episode_dir = (output / relative).parent
        for name, expected in episode_manifest["files_sha256"].items():
            if sha256_file(episode_dir / name) != expected:
                raise FailureRecoverabilityAuditError(
                    f"episode bundle file drift: {relative}/{name}"
                )
        bundles.append(
            {
                "suite": episode_manifest["suite"],
                "task_id": int(episode_manifest["task_id"]),
                "episode_index": int(episode_manifest["episode_index"]),
                "path": relative,
                "manifest_sha256": registered,
            }
        )
    if len(bundles) != int(authority["required_episode_bundle_count"]):
        raise FailureRecoverabilityAuditError("episode bundle count drift")
    return bundles


def _service_lock(root: Path, protocol: Mapping[str, Any]) -> dict[str, Any]:
    authority = protocol["authority_inputs"]
    service = load_json(root / str(authority["service_config"]))
    base = str(service["base_url"]).rstrip("/")
    health_raw = _http_bytes(base + str(service["health_path"]))
    identity_raw = _http_bytes(base + str(service["identity_path"]))
    health = json.loads(health_raw)
    identity_hash = hashlib.sha256(identity_raw).hexdigest()
    if (
        health.get("status") != "healthy"
        or health.get("policy_loaded") is not True
        or int(health.get("pid", -1)) != int(authority["required_service_pid"])
        or identity_hash != authority["required_service_identity_sha256"]
    ):
        raise FailureRecoverabilityAuditError("live frozen service identity drift")
    return {"health": health, "identity_sha256": identity_hash}


def diagnose_episode(
    summary: Mapping[str, Any],
    step_rows: Iterable[Mapping[str, Any]],
    required_fields: Iterable[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    steps = list(step_rows)
    key_paths = _nested_key_paths({"summary": summary, "steps": steps})
    availability = {
        field: {
            "available": bool(key_paths.get(field)),
            "paths": key_paths.get(field, []),
        }
        for field in required_fields
    }
    evidence_complete = all(row["available"] for row in availability.values())
    success = bool(summary["terminal_success"])
    stage_row = {
        "suite": summary["suite"],
        "task_id": int(summary["task_id"]),
        "episode_index": int(summary["episode_index"]),
        "init_row": int(summary["episode_index"]),
        "terminal_success": success,
        "termination_reason": summary["termination_reason"],
        "maximum_reached_stage": "SUCCESS" if success else None,
        "maximum_stage_evidence": (
            "environment_terminal_success_predicate" if success else None
        ),
        "stage_time_steps": {
            "APPROACH_BLACK_BOWL": None,
            "CONTACT_BLACK_BOWL": None,
            "GRASP_BLACK_BOWL": None,
            "LIFT_FROM_RAMEKIN": None,
            "TRANSPORT_TO_PLATE": None,
            "PLACE_ON_PLATE": None,
            "RELEASE": None,
            "SUCCESS": None,
        },
        "required_evidence_availability": availability,
        "evidence_complete": evidence_complete,
        "saved_step_row_count": len(steps),
        "saved_evidence_note": (
            "terminal success directly establishes SUCCESS, but intermediate stages remain unavailable"
            if success
            else "hashes and aggregate contact booleans cannot establish object-level stages"
        ),
    }
    failure_row = {
        "suite": summary["suite"],
        "task_id": int(summary["task_id"]),
        "episode_index": int(summary["episode_index"]),
        "init_row": int(summary["episode_index"]),
        "position_init_state_identity_sha256": summary[
            "position_init_state_identity_sha256"
        ],
        "maximum_reached_stage": None,
        "first_meaningful_contact_step": None,
        "grasp_achieved": None,
        "lift_achieved": None,
        "transport_achieved": None,
        "place_achieved": None,
        "drop_slip": None,
        "collision": None,
        "final_bowl_pose": None,
        "final_eef_pose": None,
        "distance_to_successful_terminal_condition": None,
        "primary_failure_type": None,
        "secondary_failure_types": [],
        "action_recoverable": None,
        "confidence": 0.0,
        "label_status": "INSUFFICIENT_EVIDENCE",
        "terminal_reason": summary["termination_reason"],
        "step_count": int(summary["step_count"]),
        "decision_count": int(summary["decision_count"]),
        "evidence_fields": {
            "initial_state_closure_hash": summary["initial_state_closure_hash"],
            "initial_observation_hash": summary["initial_observation_hash"],
            "final_state_closure_hash": summary["final_state_closure_hash"],
            "final_observation_hash": summary["final_observation_hash"],
            "action_sequence_hash": summary["action_sequence_hash"],
            "aggregate_final_failure_signals": summary["failure_signals"],
            "required_evidence_availability": availability,
            "hashes_are_noninvertible": True,
            "aggregate_contact_is_not_object_attributed_or_trajectory_complete": True,
        },
    }
    return stage_row, failure_row


def _report_markdown(report: Mapping[str, Any]) -> str:
    missing = ", ".join(report["evidence_audit"]["universally_missing_fields"])
    return f"""## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: validate
- Origin Date: {report['created_at_utc']}
- Verification Status: ANALYZED
- Version Label: f2_t5_failure_recoverability_v1

# F2-T5 Selected-Task Failure Recoverability Audit

Status: `{report['status']}`

The locked task is `libero_spatial_swap/task5`. All six saved Base episodes and all 72 formal bundle hashes were verified. The selected task still has 2 successes and 4 `TIME_LIMIT` failures, with zero infrastructure failures.

No recoverability label is scientifically supportable from the saved evidence. The episode bundles contain state/observation/action hashes and coarse aggregate contact flags, but not the object-level numeric trajectory evidence required by the frozen protocol. Universally missing fields: {missing}.

Accordingly, all four failure rows remain explicitly unclassified (`action_recoverable = null`); recoverable count and proportion are not computed. No task screen was rerun, no policy request was made, and no candidate, Opportunity, Selector, or Critic work was started.

Route: `{report['route']['status']}`. F2-T6 is not authorized.
"""


def run_audit(
    *, repo_root: Path | str, protocol_path: Path | str, created_at_utc: str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol_file = Path(protocol_path).resolve()
    protocol = load_json(protocol_file)
    _verify_protocol(root, protocol)
    bundles = _verify_episode_bundles(root, protocol)
    service = _service_lock(root, protocol)
    authority = protocol["authority_inputs"]
    selected = protocol["selected_task"]
    route_source = load_json(root / str(authority["selected_task_route"]))
    report_source = load_json(root / str(authority["formal_report"]))
    if (
        route_source.get("status") != "F2_T4_BASE_SCREEN_PASS"
        or route_source.get("primary_task_status") != "PRIMARY_TASK_SELECTED"
        or route_source.get("f2_t5_authorization") != "F2_T5_AUTHORIZED"
    ):
        raise FailureRecoverabilityAuditError("F2-T5 authority route drift")
    registered_task = report_source["selected_primary_task"]
    if (
        registered_task["suite"] != selected["suite"]
        or int(registered_task["task_id"]) != int(selected["task_id"])
        or registered_task["task_definition_identity_sha256"]
        != selected["task_definition_identity_sha256"]
    ):
        raise FailureRecoverabilityAuditError("selected task report drift")
    output = root / str(authority["screen_output_dir"])
    all_rows = load_jsonl(output / "base_rollouts.jsonl")
    task_rows = sorted(
        [
            row
            for row in all_rows
            if row["suite"] == selected["suite"]
            and int(row["task_id"]) == int(selected["task_id"])
        ],
        key=lambda row: int(row["episode_index"]),
    )
    if [int(row["episode_index"]) for row in task_rows] != selected["episode_indices"]:
        raise FailureRecoverabilityAuditError("selected episode identity drift")
    successes = [row for row in task_rows if bool(row["terminal_success"])]
    failures = [row for row in task_rows if not bool(row["terminal_success"])]
    if [int(row["episode_index"]) for row in successes] != selected[
        "expected_success_indices"
    ]:
        raise FailureRecoverabilityAuditError("selected success episode drift")
    if [int(row["episode_index"]) for row in failures] != selected[
        "expected_failure_indices"
    ]:
        raise FailureRecoverabilityAuditError("selected failure episode drift")
    if any(row["termination_reason"] != "TIME_LIMIT" for row in failures):
        raise FailureRecoverabilityAuditError("selected failure terminal reason drift")
    if any(int(row["infrastructure_failure_count"]) != 0 for row in task_rows):
        raise FailureRecoverabilityAuditError("selected episode infrastructure failure")

    stage_rows: list[dict[str, Any]] = []
    failure_rows: list[dict[str, Any]] = []
    for summary in task_rows:
        episode_dir = output / (
            f"episodes/suite-00-{selected['suite']}-task-{int(selected['task_id']):02d}-"
            f"episode-{int(summary['episode_index']):02d}"
        )
        steps = load_jsonl(episode_dir / "step_rows.jsonl")
        stage_row, failure_row = diagnose_episode(
            summary, steps, protocol["required_numeric_or_event_evidence"]
        )
        stage_rows.append(stage_row)
        if not bool(summary["terminal_success"]):
            failure_rows.append(failure_row)
    complete_failures = sum(
        bool(row["evidence_complete"])
        for row in stage_rows
        if not bool(row["terminal_success"])
    )
    universally_missing = [
        field
        for field in protocol["required_numeric_or_event_evidence"]
        if all(
            not row["required_evidence_availability"][field]["available"]
            for row in stage_rows
        )
    ]
    if complete_failures != 0:
        raise FailureRecoverabilityAuditError(
            "unexpected complete evidence requires a separately locked classifier"
        )
    init_identities = {
        str(row["episode_index"]): row["position_init_state_identity_sha256"]
        for row in task_rows
    }
    report = {
        "schema_version": "c3g_f2_t5_failure_recoverability_report_v1",
        "material_passport": {
            "origin_skill": "experiment-agent",
            "origin_mode": "validate",
            "origin_date": created_at_utc,
            "verification_status": "ANALYZED",
            "version_label": "f2_t5_failure_recoverability_v1",
        },
        "created_at_utc": created_at_utc,
        "status": BLOCKED,
        "protocol_sha256": sha256_file(protocol_file),
        "authority_lock": {
            "formal_report_sha256": authority["formal_report_sha256"],
            "formal_manifest_file_sha256": authority[
                "formal_manifest_file_sha256"
            ],
            "formal_manifest_canonical_sha256": authority[
                "formal_manifest_canonical_sha256"
            ],
            "selected_task_route_sha256": authority[
                "selected_task_route_sha256"
            ],
            "termination_patch_commit": authority["termination_patch_commit"],
            "episode_bundle_count": len(bundles),
            "episode_bundles": bundles,
            "live_service": service,
        },
        "selected_task": {
            **selected,
            "init_row_identity_sha256": init_identities,
            "success_count": len(successes),
            "failure_count": len(failures),
            "success_rate": len(successes) / len(task_rows),
            "failure_terminal_reasons": {"TIME_LIMIT": len(failures)},
        },
        "frozen_task_stages": protocol["frozen_task_stages"],
        "evidence_audit": {
            "episode_count": len(task_rows),
            "success_reference_count": len(successes),
            "failure_count": len(failures),
            "evidence_complete_failure_count": complete_failures,
            "recoverability_assessed_failure_count": 0,
            "recoverable_count": None,
            "recoverable_proportion": None,
            "universally_missing_fields": universally_missing,
            "failure_type_distribution": {"UNCLASSIFIED_INSUFFICIENT_EVIDENCE": 4},
            "failure_stage_distribution": {"UNDETERMINED": 4},
            "selected_development_parents": [],
            "saved_evidence_limitation": (
                "cryptographic hashes are noninvertible and aggregate contact flags are neither object-attributed nor trajectory-complete"
            ),
        },
        "continue_gate": {
            **protocol["continue_gate"],
            "passed": False,
            "f2_t6_authorized": False,
        },
        "route": {
            "status": BLOCKED,
            "basis": "ALL_FOUR_FAILURES_LACK_REQUIRED_OBJECT_LEVEL_NUMERIC_OR_EVENT_EVIDENCE",
            "f2_t6_candidate_truth_audit_authorized": False,
        },
        "data_use": protocol["data_use"],
        "execution_boundaries": {
            "environment_rerun_count": 0,
            "policy_provider_request_count": 0,
            "candidate_generation_used": False,
            "candidate_truth_audit_run": False,
            "opportunity_or_oracle_run": False,
            "selector_or_critic_trained": False,
            "policy_modified": False,
            "task_reselected": False,
        },
    }
    output_dir = root / str(protocol["outputs"]["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=False)
    atomic_json(root / str(protocol["outputs"]["report_json"]), report)
    atomic_text(
        root / str(protocol["outputs"]["report_md"]), _report_markdown(report)
    )
    atomic_json(output_dir / str(protocol["outputs"]["failure_rows"]), failure_rows)
    atomic_text(
        output_dir / str(protocol["outputs"]["stage_rows"]),
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in stage_rows),
    )
    atomic_json(output_dir / str(protocol["outputs"]["route"]), report["route"])
    return report
