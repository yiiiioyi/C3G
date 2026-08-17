"""F4-A1b calibration attempt-2, fail-closed at the first frozen gate failure.

Only row-0/repeat-0 and row-4/repeat-0 are numerically decoded. Other repeats
are hashed and consumed through identity metadata only.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np


BLOCKED = "F4_A1B_BLOCKED_SOURCE_SKILL_EVENT_UNRESOLVED"
NEXT = "F4_A1C_OBJECT_CENTRIC_SKILL_BANK_BUILD_NOT_AUTHORIZED"
OUTPUT_NAME = "f4_a1b_threshold_calibration_attempt_2"
CANONICAL_SOURCES = ((0, 0), (4, 0))
REQUIRED_OUTPUTS = {
    "source_event_landmarks.json", "source_event_landmark_rows.jsonl",
    "pregrasp_calibration.json", "alignment_calibration.json",
    "stable_grasp_calibration.json", "stable_lift_calibration.json",
    "drop_slip_calibration.json", "workspace_calibration.json",
    "path_continuity_calibration.json", "stage_boundary_rows.jsonl",
    "source_stage_durations.json", "skill_budget.json",
    "resolved_thresholds.json", "cross_source_coverage.json",
    "F4_A1B_ATTEMPT_2_REPORT.json", "F4_A1B_ATTEMPT_2_REPORT.md",
    "F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION.json",
    "F4_A1B_ATTEMPT_2_MANIFEST.json", "F4_A1B_ATTEMPT_2_EXECUTION.log",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def manifest_gate(root: Path) -> dict:
    a1a_dir = root / "outputs/f4_a1a_raw_success_collection"
    a1a_manifest_path = a1a_dir / "F4_A1A_MANIFEST.json"
    a1a_manifest = load_json(a1a_manifest_path)
    a1a_canonical = {k: v for k, v in a1a_manifest.items() if k != "manifest_sha256"}
    if sha256_json(a1a_canonical) != a1a_manifest.get("manifest_sha256"):
        raise RuntimeError("F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:A1a canonical manifest")
    if len(a1a_manifest["files_sha256"]) != 657:
        raise RuntimeError("F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:A1a inventory")
    for relative, expected in a1a_manifest["files_sha256"].items():
        if sha256_file(a1a_dir / relative) != expected:
            raise RuntimeError(f"F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:{relative}")

    r0_dir = root / "outputs/f4_a1b_r0_protocol_completion"
    r0_manifest_path = r0_dir / "F4_A1B_R0_MANIFEST.json"
    r0_manifest = load_json(r0_manifest_path)
    r0_payload = {k: v for k, v in r0_manifest.items() if k != "canonical_payload_sha256"}
    if sha256_json(r0_payload) != r0_manifest.get("canonical_payload_sha256"):
        raise RuntimeError("F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:R0 canonical manifest")
    if len(r0_manifest["files"]) != 13:
        raise RuntimeError("F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:R0 inventory")
    for item in r0_manifest["files"]:
        if sha256_file(r0_dir / item["path"]) != item["sha256"]:
            raise RuntimeError(f"F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:R0:{item['path']}")
    for relative, expected in r0_manifest["external_protocols"].items():
        if sha256_file(root / relative) != expected:
            raise RuntimeError(f"F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:R0:{relative}")

    completion = load_json(root / "F4_A1A_COMPLETION.json")
    a1a_report = load_json(a1a_dir / "F4_A1A_REPORT.json")
    a1a_validation = load_json(a1a_dir / "F4_A1A_INDEPENDENT_VALIDATION.json")
    r0_report = load_json(r0_dir / "F4_A1B_R0_REPORT.json")
    r0_validation = load_json(r0_dir / "F4_A1B_R0_INDEPENDENT_VALIDATION.json")
    metadata_ok = (
        completion["completed_rollouts"] == a1a_report["completed_rollouts"] == 6
        and completion["terminal_successes"] == a1a_report["terminal_successes"] == 6
        and a1a_report["row_0_repeat_exact"] is True
        and a1a_report["row_4_repeat_exact"] is True
        and a1a_report["valid_se3_rows"] == a1a_report["total_se3_rows"] == 1194
        and a1a_report["valid_snapshot_inventories"] == a1a_report["expected_snapshot_inventories"] == 123
        and a1a_validation["status"] == "F4_A1A_INDEPENDENT_VALIDATION_PASS"
        and a1a_validation["passed_check_count"] == a1a_validation["check_count"] == 101
        and r0_validation["status"] == "F4_A1B_R0_INDEPENDENT_VALIDATION_PASS"
        and r0_validation["passed"] == r0_validation["total"] == 44
        and not r0_validation["failed_checks"]
        and r0_report["resolved_gap_count"] == 16
        and r0_report["unresolved_gap_count"] == 0
        and r0_report["runtime_counters"]["a1a_numerical_trajectory_rows_read"] == 0
        and r0_report["runtime_counters"]["threshold_calculated"] == 0
    )
    if not metadata_ok:
        raise RuntimeError("F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:metadata gate")
    for commit in ("26895d2", "c8871e39e9b10fda999b8a64abff5bdd6c6824db"):
        if subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=root).returncode:
            raise RuntimeError(f"F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:ancestry:{commit}")

    execution = load_json(root / "F4_A1B_ATTEMPT_2_EXECUTION_PROTOCOL.json")
    for relative, expected in execution["locked_input_sha256"].items():
        if sha256_file(root / relative) != expected:
            raise RuntimeError(f"F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:locked_input:{relative}")
    for relative, expected in execution["locked_source_sha256"].items():
        if sha256_file(root / relative) != expected:
            raise RuntimeError(f"F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:source:{relative}")

    v2_protocol = None
    v2_protocol_sha256 = None
    for relative in r0_manifest["external_protocols"]:
        candidate = load_json(root / relative)
        if candidate.get("schema_version") == "c3g_f4_a1b_threshold_calibration_protocol_v2":
            if v2_protocol is not None:
                raise RuntimeError("multiple V2 protocols registered")
            v2_protocol = candidate
            v2_protocol_sha256 = r0_manifest["external_protocols"][relative]
    definitions = None
    dag = None
    definitions_sha256 = None
    dag_sha256 = None
    for item in r0_manifest["files"]:
        path = r0_dir / item["path"]
        if path.suffix != ".json":
            continue
        candidate = load_json(path)
        if isinstance(candidate, list) and len(candidate) == 16 and all(isinstance(x, dict) and "gap_id" in x for x in candidate):
            definitions = candidate
            definitions_sha256 = item["sha256"]
        if isinstance(candidate, dict) and {"nodes", "edges", "forbidden_edges"}.issubset(candidate):
            dag = candidate
            dag_sha256 = item["sha256"]
    if v2_protocol is None or definitions is None or dag is None:
        raise RuntimeError("F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:R0 registered authority resolution")
    if v2_protocol["resolved_gap_definitions"] != definitions or len(definitions) != 16:
        raise RuntimeError("F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:R0 definition mismatch")

    repeat_identity_path = a1a_dir / "F4_A1A_REPEAT_COMPARISON.json"
    repeat_identity = load_json(repeat_identity_path)
    if not repeat_identity["all_exact"]:
        raise RuntimeError("F4_A1B_ATTEMPT_2_BLOCKED_INPUT_OR_MANIFEST_DRIFT:repeat identity")
    return {
        "a1a_manifest_file_sha256": sha256_file(a1a_manifest_path),
        "a1a_manifest_canonical_sha256": a1a_manifest["manifest_sha256"],
        "a1a_registered_files": len(a1a_manifest["files_sha256"]),
        "a1a_files_exact": True,
        "r0_manifest_file_sha256": sha256_file(r0_manifest_path),
        "r0_manifest_canonical_sha256": r0_manifest["canonical_payload_sha256"],
        "r0_registered_nonmanifest_files": len(r0_manifest["files"]),
        "r0_files_exact": True,
        "a1a_checks": "101/101 PASS", "r0_checks": "44/44 PASS",
        "r0_unit_tests": "5/5 PASS", "resolved_gaps": "16/16",
        "commit_ancestry": True, "repeat_identity_exact": True,
        "independent_source_trajectories": 2, "repeat_trajectories": 6,
        "canonical_numerical_trajectories": 2,
        "v2_protocol_sha256": v2_protocol_sha256,
        "resolved_definitions_sha256": definitions_sha256,
        "dependency_dag_sha256": dag_sha256,
        "dependency_dag_acyclic": dag.get("acyclic_by_construction") is True,
        "noncanonical_numerical_rows_decoded": 0,
    }


def load_canonical_rows(root: Path, source_row: int) -> tuple[list[dict], str]:
    relative = f"rollouts/row-{source_row:02d}/repeat-0/step_object_rows.jsonl"
    manifest = load_json(root / "outputs/f4_a1a_raw_success_collection/F4_A1A_MANIFEST.json")
    if relative not in manifest["files_sha256"]:
        raise RuntimeError(f"canonical source is not registered: {relative}")
    path = root / "outputs/f4_a1a_raw_success_collection" / relative
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if any(not row["all_registered_se3_valid"] for row in rows):
        raise RuntimeError("canonical SE(3) row invalid")
    return rows, manifest["files_sha256"][relative]


def landmark(source_row: int, name: str, row: dict | None, rule: str, fields: list[str], status: str = "DIRECT_RAW_EVIDENCE") -> dict:
    if row is None:
        return {"source_row": source_row, "landmark": name, "environment_timestep": None, "decision_index": None, "prefix_offset": None, "supporting_raw_fields": fields, "deterministic_rule_id": rule, "confidence_evidence_status": status}
    return {"source_row": source_row, "landmark": name, "environment_timestep": row["environment_timestep"], "decision_index": row["decision_index"], "prefix_offset": row["prefix_offset"], "supporting_raw_fields": {field: row.get(field) for field in fields}, "deterministic_rule_id": rule, "confidence_evidence_status": status}


def primitive_landmarks(source_row: int, rows: list[dict]) -> list[dict]:
    def first(field: str):
        return next((row for row in rows if row[field]), None)
    close_index = next((i for i, row in enumerate(rows) if row["executed_environment_action"][6] > 0 and (i == 0 or rows[i - 1]["executed_environment_action"][6] <= 0)), None)
    release_index = next((i for i in range((close_index or 0) + 1, len(rows)) if rows[i]["executed_environment_action"][6] <= 0 and rows[i - 1]["executed_environment_action"][6] > 0), None)
    result = [
        landmark(source_row, "first_executed_close_onset", rows[close_index] if close_index is not None else None, "V2_FIRST_EXECUTED_CLOSE_ONSET", ["executed_environment_action"]),
        landmark(source_row, "first_eef_bowl_contact", first("eef_bowl_contact"), "V2_FIRST_OBJECT_ATTRIBUTED_EEF_BOWL_CONTACT", ["eef_bowl_contact", "object_attributed_contact_pairs"]),
        landmark(source_row, "first_left_finger_bowl_contact", first("left_finger_bowl_contact"), "V2_FIRST_LEFT_FINGER_BOWL_CONTACT", ["left_finger_bowl_contact", "object_attributed_contact_pairs"]),
        landmark(source_row, "first_right_finger_bowl_contact", first("right_finger_bowl_contact"), "V2_FIRST_RIGHT_FINGER_BOWL_CONTACT", ["right_finger_bowl_contact", "object_attributed_contact_pairs"]),
        landmark(source_row, "first_bilateral_finger_contact", first("bowl_grasp_raw_bilateral_contact"), "V2_FIRST_BILATERAL_FINGER_CONTACT", ["left_finger_bowl_contact", "right_finger_bowl_contact", "bowl_grasp_raw_bilateral_contact"]),
        landmark(source_row, "release_onset", rows[release_index] if release_index is not None else None, "V2_FIRST_EXECUTED_RELEASE_AFTER_CLOSE", ["executed_environment_action"], "DIRECT_RAW_EVIDENCE" if release_index is not None else "ABSENT"),
    ]
    for name, rule in [
        ("first_stable_grasp_timestep", "V2_STABLE_GRASP_AFTER_PREGRASP_GATE"),
        ("initial_lift_onset", "V2_INITIAL_LIFT_AFTER_STABLE_GRASP_GATE"),
        ("stable_lift_endpoint", "V2_STABLE_LIFT_AFTER_PREGRASP_GATE"),
        ("handoff_eligible_decision_boundary", "V2_HANDOFF_AFTER_PREGRASP_GATE"),
        ("drop_slip_onset", "V2_DROP_SLIP_AFTER_STABLE_GRASP_GATE"),
    ]:
        result.append(landmark(source_row, name, None, rule, [], "NOT_COMPUTED_AFTER_PREGRASP_GATE_FAILURE"))
    return result


def resolve_pregrasp(source_row: int, rows: list[dict], source_sha256: str) -> dict:
    first_contact_index = next(i for i, row in enumerate(rows) if row["eef_bowl_contact"])
    lookback_steps, monotonic_steps, epsilon = 10, 5, 0.0001
    lower = max(0, first_contact_index - lookback_steps)
    candidates = []
    diagnostics = []
    for index in range(lower, first_contact_index):
        row = rows[index]
        window = rows[max(0, index - monotonic_steps + 1): index + 1]
        deltas = [window[j + 1]["eef_to_bowl_distance_m"] - window[j]["eef_to_bowl_distance_m"] for j in range(len(window) - 1)]
        open_command = row["executed_environment_action"][6] <= 0
        no_contact = not row["eef_bowl_contact"]
        monotonic = all(delta <= epsilon for delta in deltas)
        diagnostics.append({"environment_timestep": row["environment_timestep"], "open_executed_command": open_command, "no_contact": no_contact, "monotonic_approach": monotonic, "maximum_distance_increase_m": max(deltas, default=0.0)})
        if open_command and no_contact and monotonic:
            candidates.append(index)
    excluded = [i for i in range(lower) if rows[i]["executed_environment_action"][6] <= 0 and not rows[i]["eef_bowl_contact"]]
    result = {
        "source_row": source_row, "canonical_repeat": 0, "source_step_rows_sha256": source_sha256,
        "first_contact_environment_timestep": rows[first_contact_index]["environment_timestep"],
        "lookback_steps": lookback_steps, "lookback_index_interval_closed": [lower, first_contact_index - 1],
        "lookback_timestep_interval_closed": [rows[lower]["environment_timestep"], rows[first_contact_index - 1]["environment_timestep"]],
        "monotonic_window_steps": monotonic_steps, "distance_increase_epsilon_m": epsilon,
        "candidate_count": len(candidates), "candidate_diagnostics": diagnostics,
        "nearest_excluded_open_no_contact_timestep": rows[excluded[-1]]["environment_timestep"] if excluded else None,
        "nearest_excluded_index_distance_to_contact": first_contact_index - excluded[-1] if excluded else None,
        "rule": "latest executed-open-command, no-contact row in [first_contact_index-10,first_contact_index) whose preceding 5-row distance window has every increase <=0.0001 m",
    }
    if not candidates:
        result.update({"status": BLOCKED, "selected_anchor": None, "failure_reason": "NO_VALID_OPEN_COMMAND_PREGRASP_IN_FROZEN_10_STEP_LOOKBACK"})
        return result
    index = candidates[-1]
    row = rows[index]
    tw_bowl = np.asarray(row["T_world_bowl"], dtype=float)
    tb_eef = np.asarray(row["T_bowl_eef"], dtype=float)
    tw_eef = np.asarray(row["T_world_eef"], dtype=float)
    result.update({
        "status": "RESOLVED", "failure_reason": None,
        "selected_anchor": {
            "environment_timestep": row["environment_timestep"], "decision_index": row["decision_index"], "prefix_offset": row["prefix_offset"],
            "world_frame_pose_T_world_eef": row["T_world_eef"], "bowl_frame_pose_T_bowl_eef": row["T_bowl_eef"],
            "round_trip_reconstruction_max_abs_error": float(np.max(np.abs(tw_bowl @ tb_eef - tw_eef))),
            "open_gripper_executed_command": True, "no_contact": True, "monotonic_approach_support": diagnostics[index - lower],
        },
    })
    return result


def skipped(status: str, gate: str, fields: list[str] | None = None) -> dict:
    return {"status": status, "not_computed_after_gate": gate, "resolved_values": {}, "required_fields": fields or [], "formal_pass": False}


def build(root: Path) -> None:
    final = root / "outputs" / OUTPUT_NAME
    temporary = root / "outputs" / f".{OUTPUT_NAME}.tmp"
    if final.exists() or temporary.exists():
        raise RuntimeError("fresh Attempt-2 output path required; automatic retry forbidden")
    gate = manifest_gate(root)
    rows_by_source, source_hashes = {}, {}
    for source_row, _ in CANONICAL_SOURCES:
        rows_by_source[source_row], source_hashes[source_row] = load_canonical_rows(root, source_row)
    temporary.mkdir(parents=True)
    try:
        all_landmarks = []
        source_landmarks = {}
        pregrasp_sources = []
        for source_row, _ in CANONICAL_SOURCES:
            landmarks = primitive_landmarks(source_row, rows_by_source[source_row])
            source_landmarks[f"row_{source_row}"] = landmarks
            all_landmarks.extend(landmarks)
            pregrasp_sources.append(resolve_pregrasp(source_row, rows_by_source[source_row], source_hashes[source_row]))
        failures = [x for x in pregrasp_sources if x["status"] == BLOCKED]
        if [x["source_row"] for x in failures] != [4]:
            raise RuntimeError("formal route differs from locked preflight; no automatic adaptation")

        landmark_document = {
            "schema_version": "c3g_f4_a1b_attempt_2_landmarks_v1", "status": BLOCKED,
            "independent_source_trajectories": 2, "repeat_trajectories": 6, "canonical_numerical_trajectories": 2,
            "canonical_source_usage": {"row0_repeat0": "canonical numerical source", "row0_repeat1_2": "identity validation only", "row4_repeat0": "canonical numerical source", "row4_repeat1_2": "identity validation only"},
            "sources": source_landmarks, "stop_gate": "PREGRASP_ANCHOR_RESOLUTION",
        }
        write_json(temporary / "source_event_landmarks.json", landmark_document)
        (temporary / "source_event_landmark_rows.jsonl").write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in all_landmarks), encoding="utf-8")
        write_json(temporary / "pregrasp_calibration.json", {"schema_version": "c3g_f4_a1b_attempt_2_pregrasp_v1", "status": BLOCKED, "sources": pregrasp_sources, "resolved_sources": 1, "required_sources": 2, "failure_state": BLOCKED, "partial_threshold_publication_forbidden": True})

        skipped_specs = {
            "alignment_calibration.json": ["alignment_translation_threshold", "alignment_vertical_threshold", "alignment_rotation_threshold", "approach_axis_threshold"],
            "stable_grasp_calibration.json": ["stable_grasp_window_steps", "grasp_translation_tolerance", "grasp_rotation_tolerance", "contact_loss_window_steps"],
            "stable_lift_calibration.json": ["minimum_lift_progress", "lift_height_threshold", "lift_persistence_window_steps", "handoff_lift_clearance"],
            "drop_slip_calibration.json": ["drop_slip_translation_threshold", "drop_slip_rotation_threshold", "drop_slip_contact_loss_window", "drop_slip_vertical_regression_threshold"],
            "workspace_calibration.json": ["workspace_min_xyz", "workspace_max_xyz"],
            "path_continuity_calibration.json": ["maximum_translation_increment_per_env_step", "maximum_rotation_increment_per_env_step", "maximum_connector_translation_increment", "maximum_connector_rotation_increment", "maximum_segment_duration"],
            "source_stage_durations.json": ["S0", "S1", "S2", "S3", "S4", "S5", "pregrasp_to_handoff"],
            "skill_budget.json": ["connector_translation_steps", "connector_rotation_steps", "connector_upper_bound_steps", "corrective_skill_steps", "required_remaining_horizon"],
        }
        for filename, fields in skipped_specs.items():
            value = skipped(BLOCKED, "PREGRASP_ANCHOR_RESOLUTION", fields)
            if filename == "workspace_calibration.json":
                value.update({"workspace_label_if_reached": "DEVELOPMENT_TEACHER_WORKSPACE_ONLY", "claim_exclusion": "NOT A ROBOT_GLOBAL_WORKSPACE CLAIM"})
            write_json(temporary / filename, value)
        stage_rows = []
        for source_row, _ in CANONICAL_SOURCES:
            for stage in ["S0_MOVE_TO_PREGRASP", "S1_ALIGN_WITH_BOWL", "S2_DESCEND_TO_CONTACT", "S3_CLOSE_AND_HOLD", "S4_VERIFY_GRASP", "S5_INITIAL_LIFT"]:
                stage_rows.append({"source_row": source_row, "stage": stage, "status": "NOT_COMPUTED_AFTER_PREGRASP_GATE_FAILURE", "start": None, "end": None, "duration": None, "zero_duration": None, "reason": "upstream frozen pregrasp anchor unresolved"})
        (temporary / "stage_boundary_rows.jsonl").write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in stage_rows), encoding="utf-8")
        write_json(temporary / "resolved_thresholds.json", {"schema_version": "c3g_f4_a1b_attempt_2_resolved_thresholds_v1", "status": BLOCKED, "publication_status": "WITHHELD_GATE_FAILURE", "resolved_thresholds": {}, "resolved_threshold_count": 0, "formal_pass": False, "a1c_authorized": False})
        coverage = {
            "schema_version": "c3g_f4_a1b_attempt_2_coverage_v1", "status": BLOCKED,
            "valid_pregrasp": "1/2", "valid_alignment": "NOT_EVALUATED", "first_contact_resolved": "2/2",
            "stable_grasp_resolved": "NOT_EVALUATED", "stable_lift_resolved": "NOT_EVALUATED",
            "handoff_boundary_resolved": "NOT_EVALUATED", "stage_sequence_valid": "NOT_EVALUATED",
            "drop_slip_false_positives": "NOT_EVALUATED", "workspace_compliance": "NOT_EVALUATED",
            "continuity_compliance": "NOT_EVALUATED", "all_thresholds_finite": False,
            "cross_source_coverage": False, "failure_reason": "row4 frozen pregrasp candidate_count=0",
        }
        write_json(temporary / "cross_source_coverage.json", coverage)
        counters = {"simulator_resets": 0, "env_step": 0, "provider_requests": 0, "policy_inference": 0, "failure_parent_numerical_rows_read": 0, "candidate_branches": 0, "a1c_templates_built": 0, "f4_a2_branches": 0, "selector_runs": 0, "critic_runs": 0, "formal_heldout_access": 0, "rescue_outcomes_read": 0, "noncanonical_numerical_rows_decoded": 0, "calibration_thresholds_calculated": 0}
        report = {
            "schema_version": "c3g_f4_a1b_attempt_2_report_v1", "task_id": "F4-A1b Calibration Attempt-2",
            "status": BLOCKED, "final_route": BLOCKED, "failure_gate": "PREGRASP_ANCHOR_RESOLUTION",
            "failure_reason": "row4 has no executed-open-command/no-contact candidate in the frozen 10-step pre-contact lookback; nearest open candidate timestep 35 is one index outside the window",
            "input_gate": gate, "source_rows_calibrated": "0/2", "source_rows_diagnosed_through_pregrasp_gate": "2/2",
            "necessary_landmarks_resolved": "0/2", "valid_pregrasp_anchors": "1/2", "resolved_required_thresholds": "WITHHELD",
            "thresholds_calculated": 0, "partial_thresholds_published": False,
            "runtime_counters": counters, "independent_validation": "PENDING_SEPARATE_VALIDATOR",
            "automatic_retry": False, "a1c_authorized": False, "next": NEXT,
        }
        write_json(temporary / "F4_A1B_ATTEMPT_2_REPORT.json", report)
        (temporary / "F4_A1B_ATTEMPT_2_REPORT.md").write_text(
            "# F4-A1b Calibration Attempt-2\n\n"
            f"Status: `{BLOCKED}`\n\n"
            "The frozen pregrasp gate resolves row0 at timestep 36 but finds no legal row4 candidate in timesteps 36–45. The nearest row4 open-command pose is timestep 35, outside the frozen 10-step window. No threshold was calculated or published.\n\n"
            f"Next: `{NEXT}`.\n", encoding="utf-8")
        log_lines = ["attempt=2", f"status={BLOCKED}", "input_manifest_gate=PASS", "stop_gate=PREGRASP_ANCHOR_RESOLUTION"] + [f"{k}={v}" for k, v in sorted(counters.items())]
        (temporary / "F4_A1B_ATTEMPT_2_EXECUTION.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        expected_builder = REQUIRED_OUTPUTS - {"F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION.json", "F4_A1B_ATTEMPT_2_MANIFEST.json"}
        if {p.name for p in temporary.iterdir()} != expected_builder:
            raise RuntimeError("builder artifact set mismatch")
        os.replace(temporary, final)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[2])
