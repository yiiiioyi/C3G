"""Offline F3-B multi-parent recoverability audit and canonical parent gate."""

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


GATE_PASS = "F3_B_MULTI_PARENT_RECOVERABILITY_GATE_PASS"
F3_C_AUTHORIZED = "F3_C_STAGE_CONDITIONED_K8_PROTOCOL_AUTHORIZED_NOT_RUN"
LOW_RECOVERABILITY = "STOP_CANDIDATE_ROUTE_LOW_RECOVERABILITY_CONFIRMED"
INVALID_PARENT_EVIDENCE = "F3_B_PIPELINE_BLOCKED_PARENT_EVIDENCE_INVALID"
INPUT_DRIFT = "F3_B_PIPELINE_BLOCKED_INPUT_DRIFT"


class F3BError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise F3BError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")
    ).hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def atomic_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def atomic_json(path: Path, value: Any) -> None:
    atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def atomic_jsonl(path: Path, rows: list[Mapping[str, Any]]) -> None:
    atomic_bytes(
        path,
        b"".join(
            (json.dumps(row, sort_keys=True) + "\n").encode() for row in rows
        ),
    )


def atomic_text(path: Path, value: str) -> None:
    atomic_bytes(path, value.encode("utf-8"))


def first_persistent_distance_increase(
    rows: list[Mapping[str, Any]], *, consecutive: int = 3
) -> int | None:
    distances = [
        float(row["pre_action_evidence"]["eef_to_black_bowl_distance"])
        for row in rows
    ]
    minimum = min(range(len(distances)), key=distances.__getitem__)
    for start in range(minimum + 1, len(distances) - consecutive + 1):
        if all(
            distances[index] > distances[index - 1] + 1e-12
            for index in range(start, start + consecutive)
        ):
            return int(rows[start]["decision_index"])
    return None


def _normalized_repeat_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _normalized_repeat_value(nested)
            for key, nested in value.items()
            if key not in {"parent_id", "bundle_id", "repeat_index", "exact_restore"}
        }
    if isinstance(value, list):
        return [_normalized_repeat_value(nested) for nested in value]
    return value


def _npz_exact(first: Path, second: Path) -> bool:
    with np.load(first, allow_pickle=False) as left, np.load(
        second, allow_pickle=False
    ) as right:
        return set(left.files) == set(right.files) and all(
            np.array_equal(np.asarray(left[key]), np.asarray(right[key]))
            for key in left.files
        )


def _verify_manifest(directory: Path, name: str) -> dict[str, Any]:
    manifest = load_json(directory / name)
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    require(
        manifest.get("manifest_sha256") == sha256_json(canonical),
        f"manifest self-hash drift: {directory / name}",
    )
    for relative, expected in manifest["files_sha256"].items():
        path = directory / relative
        require(
            path.is_file() and sha256_file(path) == expected,
            f"manifest file drift: {path}",
        )
    return manifest


def _parent_dir(input_dir: Path, row: Mapping[str, Any]) -> Path:
    return (
        input_dir
        / "episodes"
        / str(row["bundle_id"])
        / "parents"
        / f"decision-{int(row['decision_index']):03d}"
    )


def _first_close_onset(
    input_dir: Path, rows: list[Mapping[str, Any]]
) -> dict[str, int] | None:
    for row in rows:
        parent = _parent_dir(input_dir, row)
        with np.load(parent / "base_actions.npz", allow_pickle=False) as archive:
            action = np.asarray(archive["environment"])
        prefix = int(row["executed_prefix_steps"])
        indices = np.flatnonzero(action[:prefix, -1] > 0.0)
        if indices.size:
            offset = int(indices[0])
            return {
                "source_decision": int(row["decision_index"]),
                "source_environment_timestep": int(row["environment_timestep"]),
                "executed_prefix_offset_zero_based": offset,
                "onset_environment_timestep": int(row["environment_timestep"])
                + offset
                + 1,
            }
    return None


def _first_contact(rows: list[Mapping[str, Any]]) -> dict[str, Any] | None:
    events = [
        event
        for row in rows
        for event in row["events_during_executed_prefix"]
        if event.get("event") == "FIRST_BOWL_CONTACT"
    ]
    if not events:
        return None
    return min(events, key=lambda row: int(row["environment_timestep"]))


def _source_lock(root: Path, protocol: Mapping[str, Any]) -> str:
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True
    ).strip()
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, capture_output=True, check=False
    )
    require(status.returncode == 0 and not status.stdout, "worktree is not clean")
    for relative, expected in protocol["audit_source_sha256"].items():
        path = root / relative
        require(path.is_file() and sha256_file(path) == expected, f"source drift: {relative}")
        committed = subprocess.check_output(["git", "show", f"{commit}:{relative}"], cwd=root)
        require(hashlib.sha256(committed).hexdigest() == expected, f"source not exact at commit: {relative}")
    return commit


def verify_inputs(root: Path, protocol: Mapping[str, Any]) -> dict[str, Any]:
    input_dir = root / protocol["input_dir"]
    output_dir = root / protocol["output_dir"]
    require(input_dir.is_dir(), "F3-A input directory missing")
    require(not output_dir.exists(), "F3-B output path is not fresh")
    for relative, expected in protocol["input_authority_sha256"].items():
        path = root / relative
        require(path.is_file() and sha256_file(path) == expected, f"input drift: {relative}")
    historical = protocol["historical_f2_r2_t3"]
    for path_key, hash_key in (
        ("report", "report_sha256"),
        ("validation", "validation_sha256"),
        ("manifest", "manifest_sha256"),
    ):
        path = root / historical[path_key]
        require(
            path.is_file() and sha256_file(path) == historical[hash_key],
            f"historical F2-R2-T3 evidence drift: {path_key}",
        )
    collection_manifest = _verify_manifest(input_dir, "F3_A_COLLECTION_MANIFEST.json")
    validation_dir = input_dir / "independent_validation"
    validation_manifest = _verify_manifest(
        validation_dir, "F3_A_INDEPENDENT_VALIDATION_MANIFEST.json"
    )
    collection = load_json(input_dir / "F3_A_COLLECTION_REPORT.json")
    validation = load_json(validation_dir / "F3_A_INDEPENDENT_VALIDATION.json")
    final = load_json(root / "F3_A_STAGE_AWARE_MULTI_PARENT_REPLAY_REPORT.json")
    erratum = load_json(root / "F3_A_VALIDATION_TIMESERIES_ERRATUM.json")
    require(
        final.get("status") == "F3_A_STAGE_AWARE_MULTI_PARENT_REPLAY_COMPLETE"
        and collection.get("status") == "F3_A_STAGE_AWARE_MULTI_PARENT_REPLAY_PASS"
        and validation.get("status") == "F3_A_INDEPENDENT_VALIDATION_PASS",
        "F3-A completion status drift",
    )
    require(
        collection.get("rollout_count") == 8
        and collection.get("parent_snapshot_count") == 312
        and validation.get("deterministic_rollout_count") == 8
        and validation.get("exact_restore_count") == 312
        and validation.get("snapshot_field_count") == 203,
        "F3-A accepted counts drift",
    )
    require(
        erratum["correct_semantics"]["environment_timesteps_per_repeat"]
        == list(range(10, 400, 10))
        and erratum["correct_semantics"]["remaining_horizon_per_repeat"]
        == list(range(390, 0, -10)),
        "F3-A time-series erratum drift",
    )
    rows = load_jsonl(validation_dir / "validated_parent_timeseries_rows.jsonl")
    restore_rows = load_jsonl(validation_dir / "restore_validation_rows.jsonl")
    require(len(rows) == len(restore_rows) == 312, "F3-A parent inventory drift")
    restore_by_id = {row["parent_id"]: row for row in restore_rows}
    groups: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for row in rows:
        key = (int(row["init_row"]), int(row["repeat_index"]))
        groups.setdefault(key, []).append(row)
        restored = restore_by_id.get(row["parent_id"])
        require(
            restored is not None
            and restored["exact_restore"] is True
            and int(restored["snapshot_field_count"]) == 203
            and row["exact_restore"] is True
            and row["pre_terminal"] is True,
            f"invalid F3-A parent evidence: {row['parent_id']}",
        )
        stored = load_json(_parent_dir(input_dir, row) / "parent_metadata.json")
        require(
            {**stored, "exact_restore": True} == row,
            f"validated parent row differs from immutable metadata: {row['parent_id']}",
        )
    require(
        set(groups) == {(row, repeat) for row in (1, 2, 3, 5) for repeat in (0, 1)},
        "F3-A parent group set drift",
    )
    repeat_exact: dict[tuple[int, int], bool] = {}
    for init_row in (1, 2, 3, 5):
        first = sorted(groups[(init_row, 0)], key=lambda row: int(row["decision_index"]))
        second = sorted(groups[(init_row, 1)], key=lambda row: int(row["decision_index"]))
        require(
            [int(row["decision_index"]) for row in first]
            == [int(row["decision_index"]) for row in second]
            == list(range(39)),
            f"decision inventory drift for row {init_row}",
        )
        for left, right in zip(first, second):
            left_dir = _parent_dir(input_dir, left)
            right_dir = _parent_dir(input_dir, right)
            exact = bool(
                _normalized_repeat_value(left) == _normalized_repeat_value(right)
                and (left_dir / "observation.bin").read_bytes()
                == (right_dir / "observation.bin").read_bytes()
                and _npz_exact(left_dir / "snapshot.npz", right_dir / "snapshot.npz")
                and _npz_exact(
                    left_dir / "base_actions.npz", right_dir / "base_actions.npz"
                )
            )
            repeat_exact[(init_row, int(left["decision_index"]))] = exact
            require(exact, f"repeat parent payload mismatch: row {init_row} decision {left['decision_index']}")
    schema = load_json(root / protocol["observability_schema"])
    forbidden = set(schema["privileged_fields_forbidden_from_policy_or_critic"])
    require(
        not forbidden.intersection(schema["policy_provider_request_fields"])
        and not forbidden.intersection(schema["future_critic_feature_fields"]),
        "privileged schema overlap",
    )
    return {
        "input_dir": input_dir,
        "rows": rows,
        "groups": groups,
        "repeat_exact": repeat_exact,
        "collection_manifest_sha256": sha256_file(
            input_dir / "F3_A_COLLECTION_MANIFEST.json"
        ),
        "validation_manifest_sha256": sha256_file(
            validation_dir / "F3_A_INDEPENDENT_VALIDATION_MANIFEST.json"
        ),
        "collection_registered_file_count": len(collection_manifest["files_sha256"]),
        "validation_registered_file_count": len(validation_manifest["files_sha256"]),
        "privileged_forbidden": forbidden,
    }


def _rejection_reasons(
    *,
    row: Mapping[str, Any],
    failure_type: str,
    temporal_valid: bool,
    horizon_sufficient: bool,
    object_state_recoverable: bool,
    snapshot_observation_exact: bool,
    repeat_exact: bool,
    selected_decision: int,
) -> list[str]:
    reasons: list[str] = []
    if not temporal_valid:
        reasons.append(
            "AFTER_MINIMUM_DISTANCE_CORRECTION_WINDOW"
            if failure_type == "NO_CONTACT"
            else "NOT_STRICTLY_BEFORE_EARLIEST_CLOSE_OR_CONTACT_EVENT"
        )
    if not horizon_sufficient:
        reasons.append("REMAINING_HORIZON_BELOW_100")
    if not object_state_recoverable:
        reasons.append("OBJECT_STATE_NOT_RECOVERABLE")
    if not snapshot_observation_exact:
        reasons.append("SNAPSHOT_OR_OBSERVATION_NOT_EXACT")
    if not repeat_exact:
        reasons.append("REPEAT_PAYLOAD_NOT_EXACT")
    eligible = not reasons
    if int(row["repeat_index"]) == 1:
        reasons.append("REPEAT_1_DETERMINISM_ONLY_CANONICAL_BYTES_FROM_REPEAT_0")
    elif eligible and int(row["decision_index"]) < selected_decision:
        reasons.append("ELIGIBLE_BUT_EARLIER_THAN_LATEST_CANONICAL_PARENT")
    elif eligible and int(row["decision_index"]) > selected_decision:
        reasons.append("ELIGIBLE_BUT_NOT_SELECTED_TIE_BREAK_INCONSISTENCY")
    return reasons


def _failure_audit(
    *,
    input_context: Mapping[str, Any],
    protocol: Mapping[str, Any],
    init_row: int,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    input_dir: Path = input_context["input_dir"]
    first = sorted(
        input_context["groups"][(init_row, 0)],
        key=lambda row: int(row["decision_index"]),
    )
    second = sorted(
        input_context["groups"][(init_row, 1)],
        key=lambda row: int(row["decision_index"]),
    )
    summary = load_json(
        input_dir
        / "episodes"
        / str(first[0]["bundle_id"])
        / "episode_summary.json"
    )
    failure_type = str(summary["primary_failure_type"])
    maximum_stage = str(summary["maximum_reached_stage"])
    distances = [
        float(row["pre_action_evidence"]["eef_to_black_bowl_distance"])
        for row in first
    ]
    minimum_decision = min(range(len(distances)), key=distances.__getitem__)
    persistent = first_persistent_distance_increase(first)
    close_first = _first_close_onset(input_dir, first)
    close_second = _first_close_onset(input_dir, second)
    contact_first = _first_contact(first)
    contact_second = _first_contact(second)
    contact_step = (
        None if contact_first is None else int(contact_first["environment_timestep"])
    )
    repeat_window_exact = bool(
        minimum_decision
        == min(
            range(len(second)),
            key=lambda index: float(
                second[index]["pre_action_evidence"]["eef_to_black_bowl_distance"]
            ),
        )
        and persistent == first_persistent_distance_increase(second)
        and close_first == close_second
        and (
            None
            if contact_second is None
            else int(contact_second["environment_timestep"])
        )
        == contact_step
    )
    require(repeat_window_exact, f"correction window differs across repeats: row {init_row}")
    if failure_type == "NO_CONTACT":
        window_end_decision = minimum_decision
        window_end_step = int(first[minimum_decision]["environment_timestep"])
        earliest_event_step = None
    elif failure_type == "FAILED_GRASP":
        require(close_first is not None, "FAILED_GRASP close onset missing")
        event_steps = [int(close_first["onset_environment_timestep"])]
        if contact_step is not None:
            event_steps.append(contact_step)
        earliest_event_step = min(event_steps)
        temporal_candidates = [
            row
            for row in first
            if int(row["environment_timestep"]) < earliest_event_step
        ]
        require(temporal_candidates, "FAILED_GRASP has no pre-event decision boundary")
        window_end_decision = max(int(row["decision_index"]) for row in temporal_candidates)
        window_end_step = int(first[window_end_decision]["environment_timestep"])
    else:
        raise F3BError(f"unsupported failure type: {failure_type}")
    provisional: list[dict[str, Any]] = []
    for row in first + second:
        decision = int(row["decision_index"])
        evidence = row["pre_action_evidence"]
        temporal_valid = (
            decision <= minimum_decision
            if failure_type == "NO_CONTACT"
            else int(row["environment_timestep"]) < int(earliest_event_step)
        )
        horizon_sufficient = int(row["remaining_horizon"]) >= int(
            protocol["parent_legality"]["minimum_remaining_horizon"]
        )
        common_object_valid = bool(
            not evidence["irrecoverable_geometry"]
            and not evidence["drop_slip_event"]
            and not evidence["task_success"]
        )
        not_wrongly_displaced = True
        if failure_type == "FAILED_GRASP":
            not_wrongly_displaced = bool(
                float(evidence["bowl_displacement_from_initial_pose"])
                <= float(
                    protocol["parent_legality"][
                        "failed_grasp_max_pre_failure_displacement_m"
                    ]
                )
                and not evidence["gripper_to_bowl_contact"]
                and not evidence["bowl_grasp_state"]
                and not evidence["object_attributed_collision_pairs"]
            )
        object_state_recoverable = common_object_valid and not_wrongly_displaced
        snapshot_observation_exact = bool(
            row["exact_restore"]
            and int(row["snapshot_field_count"]) == 203
            and row["pre_terminal"]
        )
        repeat_exact = bool(input_context["repeat_exact"][(init_row, decision)])
        legal = bool(
            temporal_valid
            and horizon_sufficient
            and object_state_recoverable
            and snapshot_observation_exact
            and repeat_exact
        )
        provisional.append(
            {
                "schema_version": "c3g_f3_b_parent_window_row_v1",
                "init_row": init_row,
                "repeat_index": int(row["repeat_index"]),
                "parent_id": row["parent_id"],
                "decision_index": decision,
                "environment_timestep": int(row["environment_timestep"]),
                "remaining_horizon": int(row["remaining_horizon"]),
                "failure_type": failure_type,
                "maximum_stage": maximum_stage,
                "minimum_distance_decision": minimum_decision,
                "minimum_distance_environment_timestep": int(
                    first[minimum_decision]["environment_timestep"]
                ),
                "minimum_eef_to_bowl_distance_m": distances[minimum_decision],
                "first_persistent_deviation_decision": persistent,
                "first_close_onset": close_first,
                "first_bowl_contact_environment_timestep": contact_step,
                "earliest_close_or_contact_environment_timestep": earliest_event_step,
                "correction_window_start_decision": 0,
                "correction_window_end_decision": window_end_decision,
                "correction_window_start_environment_timestep": int(
                    first[0]["environment_timestep"]
                ),
                "correction_window_end_environment_timestep": window_end_step,
                "temporal_window_valid": temporal_valid,
                "horizon_sufficient": horizon_sufficient,
                "object_state_recoverable": object_state_recoverable,
                "object_not_wrongly_displaced": not_wrongly_displaced,
                "bowl_displacement_from_initial_m": float(
                    evidence["bowl_displacement_from_initial_pose"]
                ),
                "snapshot_observation_exact": snapshot_observation_exact,
                "snapshot_field_count": int(row["snapshot_field_count"]),
                "repeat_exact": repeat_exact,
                "legal_parent": legal,
                "snapshot_hash": row["snapshot_closure_sha256"],
                "observation_hash": row["observation_bytes_sha256"],
                "raw_action_hash": row["raw_action_sha256"],
                "postprocessed_action_hash": row["postprocessed_action_sha256"],
                "environment_action_hash": row["environment_action_sha256"],
                "selected": False,
                "rejection_reasons": [],
            }
        )
    legal_repeat_zero = [
        row
        for row in provisional
        if row["repeat_index"] == 0 and row["legal_parent"]
    ]
    selected_decision = (
        -1
        if not legal_repeat_zero
        else max(int(row["decision_index"]) for row in legal_repeat_zero)
    )
    selected = next(
        (
            row
            for row in provisional
            if row["repeat_index"] == 0
            and row["decision_index"] == selected_decision
            and row["legal_parent"]
        ),
        None,
    )
    for row in provisional:
        row["selected"] = bool(
            selected is not None
            and row["repeat_index"] == 0
            and row["decision_index"] == selected_decision
        )
        if not row["selected"]:
            row["rejection_reasons"] = _rejection_reasons(
                row=row,
                failure_type=failure_type,
                temporal_valid=bool(row["temporal_window_valid"]),
                horizon_sufficient=bool(row["horizon_sufficient"]),
                object_state_recoverable=bool(row["object_state_recoverable"]),
                snapshot_observation_exact=bool(row["snapshot_observation_exact"]),
                repeat_exact=bool(row["repeat_exact"]),
                selected_decision=selected_decision,
            )
            require(row["rejection_reasons"], f"non-selected parent lacks rejection: {row['parent_id']}")
    evidence_complete = bool(
        len(provisional) == 78
        and repeat_window_exact
        and all(row["snapshot_observation_exact"] for row in provisional)
        and all(row["repeat_exact"] for row in provisional)
    )
    action_recoverable = selected is not None and evidence_complete
    confidence = 0.95 if action_recoverable else 0.99
    failure_row = {
        "schema_version": "c3g_f3_b_failure_recoverability_v1",
        "init_row": init_row,
        "failure_type": failure_type,
        "maximum_stage": maximum_stage,
        "correction_window_start": {
            "decision": 0,
            "environment_timestep": int(first[0]["environment_timestep"]),
        },
        "correction_window_end": {
            "decision": window_end_decision,
            "environment_timestep": window_end_step,
        },
        "minimum_distance_decision": minimum_decision,
        "minimum_eef_to_bowl_distance_m": distances[minimum_decision],
        "first_persistent_deviation_decision": persistent,
        "first_close_onset": close_first,
        "first_bowl_contact_environment_timestep": contact_step,
        "repeat_window_exact": repeat_window_exact,
        "evidence_complete": evidence_complete,
        "recoverability_assessed": evidence_complete,
        "action_recoverable": action_recoverable,
        "valid_legal_parent_count_all_repeats": sum(
            bool(row["legal_parent"]) for row in provisional
        ),
        "confidence": confidence,
        "confidence_threshold": float(protocol["gate"]["minimum_selected_confidence"]),
    }
    canonical = {
        "schema_version": "c3g_f3_b_canonical_parent_v1",
        "init_row": init_row,
        "failure_type": failure_type,
        "maximum_stage": maximum_stage,
        "correction_window_start": failure_row["correction_window_start"],
        "correction_window_end": failure_row["correction_window_end"],
        "selected_decision": None if selected is None else selected_decision,
        "selected_environment_timestep": (
            None if selected is None else int(selected["environment_timestep"])
        ),
        "remaining_horizon": (
            None if selected is None else int(selected["remaining_horizon"])
        ),
        "snapshot_hash": None if selected is None else selected["snapshot_hash"],
        "observation_hash": None if selected is None else selected["observation_hash"],
        "repeat_exact": bool(selected is not None and selected["repeat_exact"]),
        "object_state_recoverable": bool(
            selected is not None and selected["object_state_recoverable"]
        ),
        "local_action_change_sufficient": bool(selected is not None),
        "action_recoverable": action_recoverable,
        "confidence": confidence,
        "selected": selected is not None,
        "canonical_repeat_index": 0 if selected is not None else None,
        "deterministic_validation_repeat_index": 1 if selected is not None else None,
        "selection_tie_break": "LATEST_LEGAL_DECISION_THEN_REPEAT_0_CANONICAL_BYTES",
        "candidate_outcome_used_for_selection": False,
        "development_parent_only_not_final_online_trigger": True,
    }
    return provisional, canonical, failure_row


def _compute_gate(
    failures: list[Mapping[str, Any]], canonical: list[Mapping[str, Any]], protocol: Mapping[str, Any]
) -> dict[str, Any]:
    evidence = sum(bool(row["evidence_complete"]) for row in failures)
    assessed = sum(bool(row["recoverability_assessed"]) for row in failures)
    recoverable = sum(bool(row["action_recoverable"]) for row in failures)
    valid_canonical = sum(bool(row["selected"]) for row in canonical)
    proportion = recoverable / assessed if assessed else None
    confidence_pass = all(
        float(row["confidence"]) >= float(protocol["gate"]["minimum_selected_confidence"])
        for row in canonical
        if row["selected"]
    )
    evidence_pass = evidence >= int(protocol["gate"]["minimum_evidence_complete_count"])
    assessed_pass = assessed >= int(protocol["gate"]["minimum_assessed_count"])
    proportion_pass = bool(
        proportion is not None
        and proportion >= float(protocol["gate"]["minimum_recoverable_proportion"])
    )
    canonical_pass = valid_canonical >= int(protocol["gate"]["minimum_canonical_parent_count"])
    if not evidence_pass or not assessed_pass:
        status = INVALID_PARENT_EVIDENCE
        next_state = "NONE_STOPPED"
    elif proportion_pass and canonical_pass and confidence_pass:
        status = GATE_PASS
        next_state = F3_C_AUTHORIZED
    else:
        status = LOW_RECOVERABILITY
        next_state = "NONE_STOPPED"
    return {
        "evidence_complete_count": evidence,
        "recoverability_assessed_count": assessed,
        "recoverable_count": recoverable,
        "recoverable_proportion": proportion,
        "valid_canonical_parent_count": valid_canonical,
        "selected_confidence_gate_passed": confidence_pass,
        "thresholds": dict(protocol["gate"]),
        "evidence_gate_passed": evidence_pass,
        "assessment_gate_passed": assessed_pass,
        "recoverable_proportion_gate_passed": proportion_pass,
        "canonical_parent_gate_passed": canonical_pass,
        "status": status,
        "next_state": next_state,
    }


def _markdown(report: Mapping[str, Any]) -> str:
    gate = report["gate"]
    lines = [
        "## Material Passport",
        "",
        "- Origin Skill: academic-research-suite/experiment-agent",
        "- Origin Mode: validate",
        f"- Origin Date: {report['created_at_utc']}",
        "- Verification Status: PENDING_INDEPENDENT_VALIDATION",
        "- Version Label: f3_b_multi_parent_recoverability_v1",
        "",
        "# F3-B Stage-aware Multi-parent Recoverability Re-audit",
        "",
        f"Status: `{report['status']}`",
        "",
        "| Row | Failure | Window | Selected decision/timestep | Remaining | Recoverable | Confidence |",
        "|---:|---|---|---|---:|---|---:|",
    ]
    for failure, parent in zip(report["failure_rows"], report["canonical_parent_rows"]):
        lines.append(
            f"| {failure['init_row']} | {failure['failure_type']} | "
            f"{failure['correction_window_start']['decision']}..{failure['correction_window_end']['decision']} | "
            f"{parent['selected_decision']}/{parent['selected_environment_timestep']} | "
            f"{parent['remaining_horizon']} | {str(parent['action_recoverable']).lower()} | "
            f"{parent['confidence']:.2f} |"
        )
    lines.extend(
        [
            "",
            "## Gate",
            "",
            f"- Evidence-complete failures: {gate['evidence_complete_count']}/4",
            f"- Assessed failures: {gate['recoverability_assessed_count']}/4",
            f"- Recoverable failures: {gate['recoverable_count']}/4",
            f"- Recoverable proportion: {gate['recoverable_proportion']:.2%}",
            f"- Valid canonical parents: {gate['valid_canonical_parent_count']}",
            f"- Final route: `{gate['next_state']}`",
            "",
            "Canonical selection uses only frozen Base trajectory evidence and the latest legal "
            "decision tie-break. Candidate outcomes do not exist and were not used.",
            "",
            "The historical F2-R2-T3 1/4 result remains preserved as a single-parent protocol "
            "result; F3-B does not overwrite it.",
            "",
            "No simulator reset/step, Base rerun, policy request, candidate generation, "
            "Candidate Truth, Opportunity, Selector, or Critic operation was performed. "
            "F3-C is not executed by this task.",
            "",
        ]
    )
    return "\n".join(lines)


def run_audit(*, repo_root: Path | str, protocol_path: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol_path = Path(protocol_path).resolve()
    protocol = load_json(protocol_path)
    require(
        protocol.get("status") == "F3_B_PROTOCOL_LOCKED_AUTHORIZED_NOT_EXECUTED",
        "F3-B protocol is not locked and authorized",
    )
    commit = _source_lock(root, protocol)
    inputs = verify_inputs(root, protocol)
    parent_rows: list[dict[str, Any]] = []
    canonical_rows: list[dict[str, Any]] = []
    failure_rows: list[dict[str, Any]] = []
    for init_row in (1, 2, 3, 5):
        parents, canonical, failure = _failure_audit(
            input_context=inputs, protocol=protocol, init_row=init_row
        )
        parent_rows.extend(parents)
        canonical_rows.append(canonical)
        failure_rows.append(failure)
    gate = _compute_gate(failure_rows, canonical_rows, protocol)
    rejected = [row for row in parent_rows if not row["selected"]]
    require(len(parent_rows) == 312 and len(rejected) == 308, "parent output count drift")
    created = datetime.now(timezone.utc).isoformat()
    source_hashes = {
        relative: sha256_file(root / relative)
        for relative in protocol["audit_source_sha256"]
    }
    report = {
        "schema_version": "c3g_f3_b_recoverability_report_v1",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent",
            "origin_mode": "validate",
            "origin_date": created,
            "verification_status": "PENDING_INDEPENDENT_VALIDATION",
            "version_label": "f3_b_multi_parent_recoverability_v1",
        },
        "created_at_utc": created,
        "status": gate["status"],
        "audit_git_commit": commit,
        "audit_source_sha256": source_hashes,
        "selected_task": {
            "suite": "libero_spatial_swap",
            "task_id": 5,
            "failure_init_rows": [1, 2, 3, 5],
        },
        "input_lock": {
            "status": "F3_B_T0_INPUT_LOCK_PASS",
            "f3_a_status": "COMPLETE",
            "rollout_count": 8,
            "parent_count": 312,
            "parent_payload_repeat_exact_count": 156,
            "collection_manifest_sha256": inputs["collection_manifest_sha256"],
            "validation_manifest_sha256": inputs["validation_manifest_sha256"],
            "input_authority_sha256": dict(protocol["input_authority_sha256"]),
        },
        "historical_f2_r2_t3": {
            "classification": "HISTORICAL_SINGLE_PARENT_PROTOCOL_RESULT",
            "status": "STOP_CANDIDATE_ROUTE_LOW_RECOVERABILITY",
            "recoverable_count": 1,
            "failure_count": 4,
            "recoverable_proportion": 0.25,
            "preserved_not_overwritten": True,
            "report_sha256": protocol["historical_f2_r2_t3"]["report_sha256"],
        },
        "failure_rows": failure_rows,
        "canonical_parent_rows": canonical_rows,
        "gate": gate,
        "route": {
            "status": gate["next_state"],
            "f3_c_authorized": gate["next_state"] == F3_C_AUTHORIZED,
            "f3_c_executed": False,
            "formal_opportunity": "NOT_RUN",
            "critic": "NOT_AUTHORIZED",
        },
        "privileged_evidence_scope": "DEVELOPMENT_PARENT_AUDIT_ONLY_NOT_FINAL_ONLINE_TRIGGER",
        "execution_boundaries": {
            "simulator_rollouts": 0,
            "simulator_resets": 0,
            "environment_steps": 0,
            "base_rollouts_rerun": 0,
            "policy_inference_requests": 0,
            "candidate_generated": False,
            "candidate_truth_run": False,
            "opportunity_run": False,
            "selector_trained": False,
            "critic_trained": False,
            "f3_c_executed": False,
            "frozen_policy_modified": False,
            "task_modified": False,
            "success_definition_modified": False,
            "execution_prefix_modified": False,
            "horizon_modified": False,
            "failure_rows_modified": False,
        },
    }
    output = root / protocol["output_dir"]
    temporary = output.with_name(f".{output.name}.tmp")
    if temporary.exists():
        raise F3BError("F3-B temporary output path already exists")
    temporary.mkdir(parents=True)
    try:
        atomic_json(temporary / "F3_B_RECOVERABILITY_REPORT.json", report)
        atomic_text(temporary / "F3_B_RECOVERABILITY_REPORT.md", _markdown(report))
        atomic_jsonl(temporary / "parent_window_rows.jsonl", parent_rows)
        atomic_json(temporary / "canonical_parent_rows.json", canonical_rows)
        atomic_jsonl(temporary / "rejected_parent_rows.jsonl", rejected)
        atomic_text(
            temporary / "F3_B_EXECUTION.log",
            json.dumps(
                {
                    "status": report["status"],
                    "audit_git_commit": commit,
                    "created_at_utc": created,
                    "parent_rows": len(parent_rows),
                    "canonical_parents": gate["valid_canonical_parent_count"],
                    "simulator_rollouts": 0,
                    "simulator_resets": 0,
                    "environment_steps": 0,
                    "provider_requests": 0,
                    "candidate_generated": False,
                    "critic_trained": False,
                },
                sort_keys=True,
            )
            + "\n",
        )
        temporary.replace(output)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise
    return report
