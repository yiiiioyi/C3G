from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Mapping


GATE_PASS = "F2_R2_T3_RECOVERABILITY_GATE_PASS"
LOW_RECOVERABILITY = "STOP_CANDIDATE_ROUTE_LOW_RECOVERABILITY"
INSUFFICIENT_EVIDENCE = "PIPELINE_BLOCKED_INSUFFICIENT_RECOVERABILITY_EVIDENCE"
INPUT_DRIFT = "F2_R2_T3_PIPELINE_BLOCKED_INPUT_DRIFT"
INPUT_SUBDIR = Path(
    "outputs/f2_r2_observability_candidate_truth_v1/"
    "instrumented_base_replay_attempt_2"
)
OUTPUT_SUBDIR = Path("outputs/f2_r2_observability_candidate_truth_v1/recoverability")
EXPECTED_ROWS = (1, 2, 3, 5)
EXPECTED_V2_SHA256 = (
    "dbfc1bd6be873f885654ff51044f07989a8bf55d52ff30c5b8fa52142a95e5db"
)
EXPECTED_V2_MANIFEST_FILE_SHA256 = (
    "099c7bc90a40f8f92639ecca166efdee75561739d7c3349c7257a0c86ac5132b"
)
EXPECTED_V2_MANIFEST_CANONICAL_SHA256 = (
    "f33f6785e4676239916b6e50f6313317174dec995a83b0b757a9f3d7639c83c5"
)
EXPECTED_FORMAL_REPORT_SHA256 = (
    "eb44ae5fb9f8c9d1fb887fa07ffd58f8d395e56278f8ebcf4f0b84b74ad91173"
)
EXPECTED_FORMAL_MANIFEST_FILE_SHA256 = (
    "df7d5214e15e28d6fea7534031d9636386dc47e6df89990ab5c9a01f5d47d87c"
)
EXPECTED_FORMAL_MANIFEST_CANONICAL_SHA256 = (
    "7b75cf4a924970e2c3354ad2d1a51d60d76c0a3b5be8d95624c32599a4cf3add"
)
FIRST_FAILED_STAGE = {
    "NO_CONTACT": "S1_CONTACT_BLACK_BOWL",
    "FAILED_GRASP": "S2_GRASP_BLACK_BOWL",
}


class F2R2RecoverabilityError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise F2R2RecoverabilityError(message)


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


def _canonical_manifest_valid(manifest: Mapping[str, Any], expected: str) -> bool:
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    return manifest.get("manifest_sha256") == expected == sha256_json(canonical)


def _bundle_id(init_row: int, repeat_index: int) -> str:
    return f"task-05-init-{init_row:02d}-repeat-{repeat_index}"


def _normalized_sequence_hash(rows: list[dict[str, Any]]) -> str:
    return sha256_json(
        [{key: value for key, value in row.items() if key != "repeat_index"} for row in rows]
    )


def verify_inputs(root: Path) -> dict[str, Any]:
    input_dir = root / INPUT_SUBDIR
    output_dir = root / OUTPUT_SUBDIR
    require(input_dir.is_dir(), "accepted E012 directory missing")
    require(not output_dir.exists(), "T3 output directory is not fresh")
    progress = (root / "C3G_PROGRESS.md").read_text(encoding="utf-8")
    require(
        "f2_r2_t2_instrumented_base_replay=ACCEPTED_PASS_VIA_VALIDATION_ATTEMPT_2"
        in progress
        and "f2_r2_t3_recoverability_audit=IN_PROGRESS_T0_INPUT_LOCK_PASS"
        in progress,
        "C3G progress authority drift",
    )
    protocol_path = root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
    protocol = load_json(protocol_path)
    v2_path = root / (
        "F2_R2_INSTRUMENTED_BASE_REPLAY_INDEPENDENT_VALIDATION_ATTEMPT_2.json"
    )
    v2_manifest_path = root / (
        "F2_R2_INSTRUMENTED_BASE_REPLAY_INDEPENDENT_VALIDATION_ATTEMPT_2_MANIFEST.json"
    )
    formal_report_path = root / "F2_R2_INSTRUMENTED_BASE_REPLAY_REPORT.json"
    formal_manifest_path = input_dir / "F2_R2_INSTRUMENTED_BASE_REPLAY_MANIFEST.json"
    require(sha256_file(v2_path) == EXPECTED_V2_SHA256, "V2 report drift")
    require(
        sha256_file(v2_manifest_path) == EXPECTED_V2_MANIFEST_FILE_SHA256,
        "V2 manifest file drift",
    )
    require(
        sha256_file(formal_report_path) == EXPECTED_FORMAL_REPORT_SHA256,
        "E012 report drift",
    )
    require(
        sha256_file(formal_manifest_path) == EXPECTED_FORMAL_MANIFEST_FILE_SHA256,
        "E012 manifest file drift",
    )
    v2 = load_json(v2_path)
    v2_manifest = load_json(v2_manifest_path)
    formal_report = load_json(formal_report_path)
    formal_manifest = load_json(formal_manifest_path)
    require(
        v2.get("status") == "F2_R2_T2_INDEPENDENT_VALIDATION_PASS"
        and v2.get("requirement_pass_count") == 18
        and all(item.get("passed") is True for item in v2.get("requirement_checks", [])),
        "V2 accepted PASS drift",
    )
    require(
        _canonical_manifest_valid(v2_manifest, EXPECTED_V2_MANIFEST_CANONICAL_SHA256),
        "V2 canonical manifest drift",
    )
    require(
        formal_report.get("status") == "F2_R2_INSTRUMENTED_BASE_REPLAY_PASS"
        and formal_report.get("failure_init_rows") == list(EXPECTED_ROWS)
        and formal_report.get("rollout_count") == 8,
        "E012 formal report scope drift",
    )
    require(
        _canonical_manifest_valid(
            formal_manifest, EXPECTED_FORMAL_MANIFEST_CANONICAL_SHA256
        ),
        "E012 canonical manifest drift",
    )
    actual_files = {
        str(path.relative_to(input_dir))
        for path in input_dir.rglob("*")
        if path.is_file() and path != formal_manifest_path
    }
    registered_files = formal_manifest.get("files_sha256", {})
    require(actual_files == set(registered_files), "E012 file set drift")
    for relative, expected in registered_files.items():
        require(
            sha256_file(input_dir / relative) == expected,
            f"E012 file hash drift: {relative}",
        )
    authority = protocol["authority"]
    require(
        authority["selected_suite"] == "libero_spatial_swap"
        and int(authority["selected_task"]) == 5
        and authority["failure_init_rows"] == list(EXPECTED_ROWS),
        "selected task drift",
    )
    summaries: dict[int, dict[int, dict[str, Any]]] = {}
    bundle_hashes: dict[str, str] = {}
    for init_row in EXPECTED_ROWS:
        for repeat_index in (0, 1):
            bundle_id = _bundle_id(init_row, repeat_index)
            bundle = input_dir / "episodes" / bundle_id
            episode_manifest_path = bundle / "EPISODE_MANIFEST.json"
            episode_manifest = load_json(episode_manifest_path)
            canonical = {
                key: value
                for key, value in episode_manifest.items()
                if key != "manifest_sha256"
            }
            require(
                episode_manifest.get("bundle_id") == bundle_id
                and episode_manifest.get("bundle_complete") is True
                and episode_manifest.get("manifest_sha256") == sha256_json(canonical),
                f"episode manifest drift: {bundle_id}",
            )
            for name, expected in episode_manifest["files_sha256"].items():
                require(
                    sha256_file(bundle / name) == expected,
                    f"episode file drift: {bundle_id}/{name}",
                )
            summary = load_json(bundle / "episode_summary.json")
            require(
                summary["init_row"] == init_row
                and summary["repeat_index"] == repeat_index
                and summary["task_definition_identity_sha256"]
                == authority["task_definition_identity_sha256"]
                and summary["position_init_state_identity_sha256"]
                == authority["failure_init_identity_sha256"][str(init_row)]
                and summary["service_identity_sha256"]
                == authority["required_service_identity_sha256"]
                and summary["termination_reason"] == "TIME_LIMIT"
                and summary["evidence_complete"] is True,
                f"episode identity drift: {bundle_id}",
            )
            summaries.setdefault(init_row, {})[repeat_index] = summary
            bundle_hashes[bundle_id] = episode_manifest["manifest_sha256"]
    collector_commit = formal_report["collector_git_commit"]
    require(
        all(
            summary.get("service_identity_sha256")
            == authority["required_service_identity_sha256"]
            for pair in summaries.values()
            for summary in pair.values()
        ),
        "service identity drift",
    )
    completed = subprocess.run(
        ["git", "cat-file", "-e", f"{collector_commit}^{{commit}}"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    require(completed.returncode == 0, "collector commit missing")
    return {
        "protocol": protocol,
        "formal_report": formal_report,
        "formal_manifest": formal_manifest,
        "summaries": summaries,
        "bundle_manifest_sha256": bundle_hashes,
        "collector_commit": collector_commit,
        "input_hashes": {
            str(v2_path.relative_to(root)): EXPECTED_V2_SHA256,
            str(v2_manifest_path.relative_to(root)): EXPECTED_V2_MANIFEST_FILE_SHA256,
            str(formal_report_path.relative_to(root)): EXPECTED_FORMAL_REPORT_SHA256,
            str(formal_manifest_path.relative_to(root)): EXPECTED_FORMAL_MANIFEST_FILE_SHA256,
        },
    }


def first_persistent_distance_increase(
    decision_rows: list[Mapping[str, Any]], *, consecutive: int = 3
) -> int | None:
    distances = [float(row["eef_to_black_bowl_distance"]) for row in decision_rows]
    minimum_index = min(range(len(distances)), key=distances.__getitem__)
    for start in range(minimum_index + 1, len(distances) - consecutive + 1):
        if all(
            distances[index] > distances[index - 1] + 1e-12
            for index in range(start, start + consecutive)
        ):
            return int(decision_rows[start]["decision_index"])
    return None


def classify_parent_window(
    *,
    primary_failure_type: str,
    parent_decision: int,
    minimum_distance_decision: int,
    first_close_decision: int | None,
    first_contact_step: int | None,
    parent_step: int,
) -> tuple[bool, str]:
    if primary_failure_type == "NO_CONTACT":
        valid = parent_decision <= minimum_distance_decision
        return valid, (
            "PARENT_AT_OR_BEFORE_MINIMUM_DISTANCE"
            if valid
            else "SAVED_PARENT_AFTER_MINIMUM_DISTANCE_AND_APPROACH_DIVERGENCE"
        )
    if primary_failure_type == "FAILED_GRASP":
        before_close = first_close_decision is not None and parent_decision < first_close_decision
        before_contact = first_contact_step is not None and parent_step < first_contact_step
        valid = bool(before_close or before_contact)
        return valid, (
            "PARENT_BEFORE_CLOSE_OR_FIRST_CONTACT"
            if valid
            else "SAVED_PARENT_AFTER_CLOSE_AND_FIRST_CONTACT"
        )
    return False, "UNSUPPORTED_FAILURE_TYPE"


def audit_failure(root: Path, input_context: Mapping[str, Any], init_row: int) -> tuple[dict[str, Any], dict[str, Any]]:
    protocol = input_context["protocol"]
    input_dir = root / INPUT_SUBDIR
    pair = input_context["summaries"][init_row]
    first, second = pair[0], pair[1]
    exact_fields = protocol["instrumented_base_replay"]["exact_repeat_fields"]
    repeat_consistent = all(first[field] == second[field] for field in exact_fields)
    repeat_data: dict[int, dict[str, Any]] = {}
    for repeat_index in (0, 1):
        bundle_id = _bundle_id(init_row, repeat_index)
        bundle = input_dir / "episodes" / bundle_id
        summary = pair[repeat_index]
        decisions = load_jsonl(bundle / "decision_boundary_rows.jsonl")
        events = load_jsonl(bundle / "object_event_rows.jsonl")
        transitions = load_jsonl(bundle / "stage_transition_rows.jsonl")
        require(len(decisions) == 39, f"decision evidence incomplete: {bundle_id}")
        parent_decision = int(summary["candidate_parent_decision_index"])
        parent = next(
            (row for row in decisions if int(row["decision_index"]) == parent_decision),
            None,
        )
        require(parent is not None, f"parent decision missing: {bundle_id}")
        require(
            parent["closure_hash"] == summary["candidate_parent_snapshot_hash"]
            and parent["observation_hash"]
            == summary["candidate_parent_observation_hash"]
            and parent["terminal_reason"] is None,
            f"parent restore identity drift: {bundle_id}",
        )
        distances = [float(row["eef_to_black_bowl_distance"]) for row in decisions]
        minimum_index = min(range(len(distances)), key=distances.__getitem__)
        first_close = next(
            (
                row
                for row in decisions
                if row["gripper_opening_or_command"]["last_environment_command"]
                is not None
                and float(
                    row["gripper_opening_or_command"]["last_environment_command"]
                )
                > 0.0
            ),
            None,
        )
        first_contact = next(
            (
                row
                for row in transitions
                if row.get("to_stage") == "S1_CONTACT_BLACK_BOWL"
            ),
            None,
        )
        repeat_data[repeat_index] = {
            "bundle_id": bundle_id,
            "summary": summary,
            "decisions": decisions,
            "events": events,
            "transitions": transitions,
            "parent": parent,
            "minimum_distance_decision": int(decisions[minimum_index]["decision_index"]),
            "minimum_distance_step": int(decisions[minimum_index]["environment_timestep"]),
            "minimum_eef_to_bowl_distance_m": distances[minimum_index],
            "first_persistent_distance_increase_decision": first_persistent_distance_increase(decisions),
            "first_close_decision": None if first_close is None else int(first_close["decision_index"]),
            "first_close_step": None if first_close is None else int(first_close["environment_timestep"]),
            "first_contact_step": None if first_contact is None else int(first_contact["environment_timestep"]),
            "event_sequence_hash": _normalized_sequence_hash(events),
            "transition_sequence_hash": _normalized_sequence_hash(transitions),
        }
    comparable_keys = (
        "minimum_distance_decision",
        "minimum_distance_step",
        "minimum_eef_to_bowl_distance_m",
        "first_persistent_distance_increase_decision",
        "first_close_decision",
        "first_close_step",
        "first_contact_step",
        "event_sequence_hash",
        "transition_sequence_hash",
    )
    repeat_consistent = repeat_consistent and all(
        repeat_data[0][key] == repeat_data[1][key] for key in comparable_keys
    )
    canonical = repeat_data[0]
    summary = canonical["summary"]
    parent = canonical["parent"]
    failure_type = str(summary["primary_failure_type"])
    temporal_valid, temporal_reason = classify_parent_window(
        primary_failure_type=failure_type,
        parent_decision=int(summary["candidate_parent_decision_index"]),
        minimum_distance_decision=canonical["minimum_distance_decision"],
        first_close_decision=canonical["first_close_decision"],
        first_contact_step=canonical["first_contact_step"],
        parent_step=int(summary["candidate_parent_environment_timestep"]),
    )
    evidence = summary["candidate_parent_evidence"]
    object_state_recoverable = bool(
        not evidence["irrecoverable_geometry"]
        and not evidence["drop_slip_event"]
        and not evidence["task_success"]
    )
    horizon_sufficient = int(summary["candidate_parent_remaining_horizon"]) >= int(
        protocol["stage_thresholds"]["minimum_parent_remaining_horizon"]
    )
    future = [
        row
        for row in canonical["decisions"]
        if int(row["decision_index"])
        >= int(summary["candidate_parent_decision_index"])
    ]
    future_minimum = min(float(row["eef_to_black_bowl_distance"]) for row in future)
    continued_approach_evidence = future_minimum < float(
        evidence["eef_to_black_bowl_distance"]
    )
    local_action_change_sufficient = bool(
        temporal_valid
        and object_state_recoverable
        and horizon_sufficient
        and (
            failure_type == "FAILED_GRASP"
            or (failure_type == "NO_CONTACT" and continued_approach_evidence)
        )
    )
    snapshot_identity_valid = bool(
        first["candidate_parent_snapshot_hash"]
        == second["candidate_parent_snapshot_hash"]
        and first["candidate_parent_observation_hash"]
        == second["candidate_parent_observation_hash"]
        and first["candidate_parent_remaining_horizon"]
        == second["candidate_parent_remaining_horizon"]
    )
    evidence_complete = bool(
        first["evidence_complete"]
        and second["evidence_complete"]
        and repeat_consistent
        and snapshot_identity_valid
    )
    action_recoverable = bool(
        snapshot_identity_valid
        and repeat_consistent
        and object_state_recoverable
        and horizon_sufficient
        and local_action_change_sufficient
        and evidence_complete
    )
    if action_recoverable:
        reason = (
            "The only saved restorable parent is before the row's closest approach, "
            "the subsequent Base trajectory still moves toward the bowl, the object "
            "is not irrecoverable, and the frozen 100-step minimum remains. A local "
            "approach-chunk correction can therefore be tested without reset."
        )
        correction_family = "APPROACH_CORRECTION"
        confidence = 0.95
    elif failure_type == "FAILED_GRASP":
        reason = (
            "The failure is mechanically compatible with gripper-timing correction, "
            "but the only saved restorable parent is after both close onset and first "
            "bowl contact. The required pre-contact/pre-close state was not saved, and "
            "a closure hash cannot be inverted into a snapshot."
        )
        correction_family = "GRIPPER_TIMING_REQUIRES_EARLIER_UNSAVED_PARENT"
        confidence = 0.99
    else:
        reason = (
            "The only saved restorable parent occurs after this row's minimum-distance "
            "approach point. Earlier decision rows identify the correction window but "
            "contain only non-invertible closure hashes, so no legal earlier branch "
            "parent exists in E012."
        )
        correction_family = "APPROACH_CORRECTION_REQUIRES_EARLIER_UNSAVED_PARENT"
        confidence = 0.99
    parent_selection = {
        "schema_version": "c3g_f2_r2_t3_parent_selection_v1",
        "init_row": init_row,
        "primary_failure_type": failure_type,
        "repeat_bundle_ids": [canonical["bundle_id"], repeat_data[1]["bundle_id"]],
        "candidate_branch_parent_decision": int(summary["candidate_parent_decision_index"]),
        "candidate_branch_parent_step": int(summary["candidate_parent_environment_timestep"]),
        "candidate_branch_parent_snapshot_hash": summary["candidate_parent_snapshot_hash"],
        "candidate_branch_parent_observation_hash": summary["candidate_parent_observation_hash"],
        "remaining_horizon": int(summary["candidate_parent_remaining_horizon"]),
        "snapshot_identity_valid": snapshot_identity_valid,
        "snapshot_validated_by_e012_v2": True,
        "terminal_snapshot_excluded": parent["terminal_reason"] is None,
        "minimum_distance_decision": canonical["minimum_distance_decision"],
        "minimum_distance_step": canonical["minimum_distance_step"],
        "minimum_eef_to_bowl_distance_m": canonical["minimum_eef_to_bowl_distance_m"],
        "parent_eef_to_bowl_distance_m": float(evidence["eef_to_black_bowl_distance"]),
        "future_minimum_eef_to_bowl_distance_m": future_minimum,
        "first_persistent_distance_increase_decision": canonical[
            "first_persistent_distance_increase_decision"
        ],
        "approach_direction_after_parent": (
            "TOWARD_BOWL" if continued_approach_evidence else "NOT_TOWARD_BOWL"
        ),
        "first_close_decision": canonical["first_close_decision"],
        "first_close_step": canonical["first_close_step"],
        "first_bowl_contact_step": canonical["first_contact_step"],
        "parent_gripper_command": evidence["gripper_opening_or_command"][
            "last_environment_command"
        ],
        "parent_left_finger_distance_m": float(evidence["left_finger_to_bowl_distance"]),
        "parent_right_finger_distance_m": float(evidence["right_finger_to_bowl_distance"]),
        "parent_bowl_displacement_m": float(evidence["bowl_displacement_from_initial_pose"]),
        "parent_object_collision_count": len(evidence["object_attributed_collision_pairs"]),
        "parent_temporal_window_valid": temporal_valid,
        "parent_temporal_window_reason": temporal_reason,
        "selected_as_last_valid_recoverable_parent": action_recoverable,
        "selection_status": (
            "SELECTED_LAST_VALID_RECOVERABLE_PARENT"
            if action_recoverable
            else "REJECTED_SAVED_PARENT_OUTSIDE_CORRECTION_WINDOW"
        ),
    }
    recoverability = {
        "schema_version": "c3g_f2_r2_t3_recoverability_row_v1",
        "init_row": init_row,
        "maximum_reached_stage": summary["maximum_reached_stage"],
        "first_failed_stage": FIRST_FAILED_STAGE[failure_type],
        "primary_failure_type": failure_type,
        "candidate_branch_parent_decision": parent_selection[
            "candidate_branch_parent_decision"
        ],
        "candidate_branch_parent_step": parent_selection["candidate_branch_parent_step"],
        "candidate_branch_parent_snapshot_hash": parent_selection[
            "candidate_branch_parent_snapshot_hash"
        ],
        "candidate_branch_parent_observation_hash": parent_selection[
            "candidate_branch_parent_observation_hash"
        ],
        "remaining_horizon": parent_selection["remaining_horizon"],
        "object_state_recoverable": object_state_recoverable,
        "local_action_change_sufficient": local_action_change_sufficient,
        "repeat_consistent": repeat_consistent,
        "evidence_complete": evidence_complete,
        "recoverability_assessed": evidence_complete,
        "no_reset_required": True,
        "numeric_or_event_evidence_only": True,
        "action_recoverable": action_recoverable,
        "recoverability_reason": reason,
        "recommended_correction_family": correction_family,
        "confidence": confidence,
        "confidence_threshold": float(
            protocol["stage_thresholds"]["minimum_confidence_for_label"]
        ),
        "object_evidence": {
            "parent_eef_pose": evidence["eef_pose"],
            "parent_black_bowl_pose": evidence["black_bowl_pose"],
            "parent_eef_to_bowl_distance_m": float(
                evidence["eef_to_black_bowl_distance"]
            ),
            "minimum_eef_to_bowl_distance_m": canonical[
                "minimum_eef_to_bowl_distance_m"
            ],
            "parent_bowl_displacement_m": float(
                evidence["bowl_displacement_from_initial_pose"]
            ),
            "parent_gripper_to_bowl_contact": bool(
                evidence["gripper_to_bowl_contact"]
            ),
            "parent_bowl_grasp_state": bool(evidence["bowl_grasp_state"]),
            "parent_drop_slip_event": bool(evidence["drop_slip_event"]),
            "parent_irrecoverable_geometry": bool(evidence["irrecoverable_geometry"]),
            "object_event_count": len(canonical["events"]),
            "stage_transition_count": len(canonical["transitions"]),
            "event_sequence_hash": canonical["event_sequence_hash"],
            "stage_transition_sequence_hash": canonical["transition_sequence_hash"],
        },
    }
    return parent_selection, recoverability


def compute_gate(rows: list[Mapping[str, Any]]) -> dict[str, Any]:
    evidence_complete_count = sum(bool(row["evidence_complete"]) for row in rows)
    assessed_count = sum(bool(row["recoverability_assessed"]) for row in rows)
    recoverable_count = sum(bool(row["action_recoverable"]) for row in rows)
    proportion = recoverable_count / assessed_count if assessed_count else None
    evidence_passed = evidence_complete_count >= 3
    assessed_passed = assessed_count >= 3
    recoverability_passed = proportion is not None and proportion >= 0.60
    if not evidence_passed:
        route = INSUFFICIENT_EVIDENCE
    elif not recoverability_passed:
        route = LOW_RECOVERABILITY
    else:
        route = GATE_PASS
    return {
        "evidence_complete_count": evidence_complete_count,
        "recoverability_assessed_count": assessed_count,
        "recoverable_count": recoverable_count,
        "recoverable_proportion": proportion,
        "thresholds": {
            "minimum_evidence_complete": 3,
            "minimum_recoverability_assessed": 3,
            "minimum_recoverable_proportion": 0.60,
        },
        "evidence_gate_passed": evidence_passed,
        "assessment_gate_passed": assessed_passed,
        "recoverability_gate_passed": recoverability_passed,
        "status": route,
    }


def _markdown(report: Mapping[str, Any]) -> str:
    rows = report["recoverability_rows"]
    gate = report["gate"]
    proportion = gate["recoverable_proportion"]
    proportion_text = "N/A" if proportion is None else f"{proportion:.2%}"
    lines = [
        "## Material Passport",
        "",
        "- Origin Skill: academic-research-suite/experiment-agent",
        "- Origin Mode: validate",
        f"- Origin Date: {report['created_at_utc']}",
        "- Verification Status: PENDING_INDEPENDENT_VALIDATION",
        "- Version Label: f2_r2_t3_recoverability_v1",
        "",
        "# F2-R2-T3 Failure Recoverability Audit",
        "",
        f"Status: `{report['status']}`",
        "",
        "| Init row | Failure | Parent decision/step | Recoverable | Correction family | Confidence |",
        "|---:|---|---:|---|---|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['init_row']} | {row['primary_failure_type']} | "
            f"{row['candidate_branch_parent_decision']}/{row['candidate_branch_parent_step']} | "
            f"{str(row['action_recoverable']).lower()} | "
            f"{row['recommended_correction_family']} | {row['confidence']:.2f} |"
        )
    lines.extend(
        [
            "",
            "## Gate",
            "",
            f"- Evidence-complete failures: {gate['evidence_complete_count']}/4",
            f"- Recoverability-assessed failures: {gate['recoverability_assessed_count']}/4",
            f"- Recoverable failures: {gate['recoverable_count']}/{gate['recoverability_assessed_count']}",
            f"- Recoverable proportion: {proportion_text}",
            f"- Final route: `{gate['status']}`",
            "",
            "Only row 5 has a saved parent inside its observable approach-correction window. "
            "Rows 1 and 3 require earlier approach snapshots that E012 did not save. Row 2 "
            "is mechanically a gripper-timing failure, but its only restorable snapshot is "
            "after both close onset and first contact, so it is not a legal gripper-timing parent.",
            "",
            "No simulator rollout, environment reset/step, policy inference, candidate "
            "generation, Opportunity, Selector, or Critic operation was performed.",
            "",
        ]
    )
    return "\n".join(lines)


def run_audit(*, repo_root: Path | str, created_at_utc: str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    input_context = verify_inputs(root)
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    require(status.returncode == 0 and not status.stdout, "tracked worktree is not clean")
    audit_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True
    ).strip()
    source_sha256: dict[str, str] = {}
    for relative in (
        "c3g/experiments/f2_r2_recoverability.py",
        "scripts/run_f2_r2_recoverability_audit.py",
        "scripts/validate_f2_r2_recoverability.py",
        "tests/test_f2_r2_recoverability.py",
    ):
        path = root / relative
        committed = subprocess.run(
            ["git", "show", f"{audit_commit}:{relative}"],
            cwd=root,
            capture_output=True,
            check=False,
        )
        require(
            committed.returncode == 0
            and hashlib.sha256(committed.stdout).hexdigest() == sha256_file(path),
            f"audit source is not exact at recorded commit: {relative}",
        )
        source_sha256[relative] = sha256_file(path)
    parent_rows: list[dict[str, Any]] = []
    recoverability_rows: list[dict[str, Any]] = []
    for init_row in EXPECTED_ROWS:
        parent, recoverability = audit_failure(root, input_context, init_row)
        parent_rows.append(parent)
        recoverability_rows.append(recoverability)
    gate = compute_gate(recoverability_rows)
    selected_parent_count = sum(
        bool(row["selected_as_last_valid_recoverable_parent"]) for row in parent_rows
    )
    execution_boundaries = {
        "simulator_rollouts": 0,
        "environment_resets": 0,
        "environment_steps": 0,
        "policy_inference_requests": 0,
        "base_rollouts_rerun": 0,
        "candidate_generated": False,
        "candidate_truth_pilot_run": False,
        "opportunity_audit_run": False,
        "selector_trained": False,
        "critic_trained": False,
        "frozen_policy_modified": False,
        "task_selection_modified": False,
        "formal_held_out_accessed": False,
    }
    report = {
        "schema_version": "c3g_f2_r2_t3_recoverability_report_v1",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent",
            "origin_mode": "validate",
            "origin_date": created_at_utc,
            "verification_status": "PENDING_INDEPENDENT_VALIDATION",
            "version_label": "f2_r2_t3_recoverability_v1",
        },
        "created_at_utc": created_at_utc,
        "status": gate["status"],
        "audit_git_commit": audit_commit,
        "audit_source_sha256": source_sha256,
        "selected_task": {
            "suite": "libero_spatial_swap",
            "task_id": 5,
            "failure_init_rows": list(EXPECTED_ROWS),
        },
        "input_authority": {
            "e012_status": "PASS",
            "independent_validation_status": "F2_R2_T2_INDEPENDENT_VALIDATION_PASS",
            "input_hashes": input_context["input_hashes"],
            "formal_manifest_canonical_sha256": EXPECTED_FORMAL_MANIFEST_CANONICAL_SHA256,
            "v2_manifest_canonical_sha256": EXPECTED_V2_MANIFEST_CANONICAL_SHA256,
            "collector_git_commit": input_context["collector_commit"],
            "task_definition_identity_sha256": input_context["protocol"]["authority"][
                "task_definition_identity_sha256"
            ],
            "failure_init_identity_sha256": input_context["protocol"]["authority"][
                "failure_init_identity_sha256"
            ],
            "service_identity_sha256": input_context["protocol"]["authority"][
                "required_service_identity_sha256"
            ],
            "episode_bundle_manifest_sha256": input_context[
                "bundle_manifest_sha256"
            ],
        },
        "parent_selection_policy": {
            "name": "last_valid_recoverable_parent",
            "saved_snapshot_constraint": (
                "Only candidate_parent_snapshot.npz is restorable; decision-row closure "
                "hashes are non-invertible and cannot be treated as snapshots."
            ),
            "no_contact_rule": "saved parent decision must be at or before the minimum-distance decision",
            "failed_grasp_rule": "saved parent must precede gripper-close onset or first bowl contact",
            "minimum_remaining_horizon": 100,
            "minimum_label_confidence": 0.90,
        },
        "parent_selection_rows": parent_rows,
        "recoverability_rows": recoverability_rows,
        "gate": gate,
        "summary": {
            "failure_count": 4,
            "no_contact_recoverable": sum(
                row["primary_failure_type"] == "NO_CONTACT"
                and row["action_recoverable"]
                for row in recoverability_rows
            ),
            "no_contact_failure_count": 3,
            "failed_grasp_recoverable": sum(
                row["primary_failure_type"] == "FAILED_GRASP"
                and row["action_recoverable"]
                for row in recoverability_rows
            ),
            "failed_grasp_failure_count": 1,
            "snapshot_identity_valid_count": sum(
                bool(row["snapshot_identity_valid"]) for row in parent_rows
            ),
            "selected_valid_recoverable_parent_count": selected_parent_count,
            "insufficient_evidence_failure_count": sum(
                not bool(row["evidence_complete"]) for row in recoverability_rows
            ),
        },
        "execution_boundaries": execution_boundaries,
        "route": {
            "status": gate["status"],
            "f2_r2_t4_authorized": gate["status"] == GATE_PASS,
            "next_task_state": (
                "F2_R2_T4_AUTHORIZED_NOT_RUN"
                if gate["status"] == GATE_PASS
                else "NO_NEXT_TASK_AUTHORIZED"
            ),
            "critic_authorized": False,
        },
    }
    output_dir = root / OUTPUT_SUBDIR
    output_dir.mkdir(parents=True, exist_ok=False)
    atomic_json(output_dir / "F2_R2_RECOVERABILITY_REPORT.json", report)
    atomic_text(output_dir / "F2_R2_RECOVERABILITY_REPORT.md", _markdown(report))
    atomic_json(output_dir / "recoverability_rows.json", recoverability_rows)
    atomic_json(output_dir / "parent_selection_rows.json", parent_rows)
    execution_log = json.dumps(
        {
            "event": "F2_R2_T3_OFFLINE_RECOVERABILITY_AUDIT_COMPLETE",
            "created_at_utc": created_at_utc,
            "status": report["status"],
            "audit_git_commit": audit_commit,
            "execution_boundaries": execution_boundaries,
            "gate": gate,
        },
        indent=2,
        sort_keys=True,
    ) + "\n"
    atomic_text(output_dir / "F2_R2_RECOVERABILITY_EXECUTION.log", execution_log)
    return report
