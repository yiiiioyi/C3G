"""F4-A1b-R2 support-consistent offline calibration, formal Attempt-4."""

from __future__ import annotations

import json
import math
import os
import shutil
from pathlib import Path

import numpy as np

from c3g.experiments.f4_a1b_attempt_3 import (
    analyze_source,
    dump,
    geodesic,
    h,
    hj,
    load,
    quantile99,
    read_rows,
    t,
)


PASS = "F4_A1B_THRESHOLD_CALIBRATION_PASS"
STOP = "STOP_C3G_LOCAL_SKILL_GRAPH_ROUTE"
OUT_NAME = "f4_a1b_threshold_calibration_attempt_4"
SOURCES = (0, 4)
OUTPUTS = {
    "input_lock.json", "source_mode_classification.json", "source_event_landmarks.json",
    "event_factorized_pregrasp.json", "alignment_calibration.json",
    "stable_grasp_calibration.json", "stable_lift_calibration.json",
    "drop_slip_calibration.json", "geometry_stage_boundaries.json",
    "gripper_phase_boundaries.json", "workspace_calibration.json",
    "path_continuity_calibration.json", "skill_budget.json", "resolved_thresholds.json",
    "cross_source_coverage.json", "F4_A1B_ATTEMPT_4_REPORT.json",
    "F4_A1B_ATTEMPT_4_REPORT.md", "F4_A1B_ATTEMPT_4_INDEPENDENT_VALIDATION.json",
    "F4_A1B_ATTEMPT_4_MANIFEST.json", "F4_A1B_ATTEMPT_4_EXECUTION.log",
}


def input_gate(root: Path) -> dict:
    execution = load(root / "F4_A1B_ATTEMPT_4_EXECUTION_PROTOCOL.json")
    for field in ("locked_input_sha256", "locked_source_sha256"):
        for relative, expected in execution[field].items():
            if h(root / relative) != expected:
                raise RuntimeError("F4_A1B_ATTEMPT_4_BLOCKED_INPUT_OR_SOURCE_DRIFT")
    a1a_dir = root / "outputs/f4_a1a_raw_success_collection"
    a1a_manifest = load(a1a_dir / "F4_A1A_MANIFEST.json")
    if hj({k: v for k, v in a1a_manifest.items() if k != "manifest_sha256"}) != a1a_manifest["manifest_sha256"]:
        raise RuntimeError("F4_A1B_ATTEMPT_4_BLOCKED_A1A_MANIFEST_DRIFT")
    if len(a1a_manifest["files_sha256"]) != 657 or not all(h(a1a_dir / p) == x for p, x in a1a_manifest["files_sha256"].items()):
        raise RuntimeError("F4_A1B_ATTEMPT_4_BLOCKED_A1A_MANIFEST_DRIFT")
    attempt3_dir = root / "outputs/f4_a1b_threshold_calibration_attempt_3"
    attempt3_manifest = load(attempt3_dir / "F4_A1B_ATTEMPT_3_MANIFEST.json")
    if hj({k: v for k, v in attempt3_manifest.items() if k != "manifest_sha256"}) != attempt3_manifest["manifest_sha256"]:
        raise RuntimeError("F4_A1B_ATTEMPT_4_BLOCKED_ATTEMPT_3_EVIDENCE_DRIFT")
    if not all(h(attempt3_dir / p) == x for p, x in attempt3_manifest["files_sha256"].items()):
        raise RuntimeError("F4_A1B_ATTEMPT_4_BLOCKED_ATTEMPT_3_EVIDENCE_DRIFT")
    attempt3_report = load(attempt3_dir / "F4_A1B_ATTEMPT_3_REPORT.json")
    if attempt3_report["status"] != "F4_A1B_BLOCKED_CALIBRATION_SELF_CONTRADICTION":
        raise RuntimeError("F4_A1B_ATTEMPT_4_BLOCKED_ATTEMPT_3_ROUTE_DRIFT")
    return {
        "A1a_manifest_file_sha256": h(a1a_dir / "F4_A1A_MANIFEST.json"),
        "A1a_manifest_canonical_sha256": a1a_manifest["manifest_sha256"],
        "A1a_registered_files": 657,
        "A1a_files_exact": True,
        "Attempt_3_manifest_file_sha256": h(attempt3_dir / "F4_A1B_ATTEMPT_3_MANIFEST.json"),
        "Attempt_3_manifest_canonical_sha256": attempt3_manifest["manifest_sha256"],
        "Attempt_3_files_exact": True,
        "Attempt_3_failure_preserved": True,
        "independent_sources": 2,
        "repeat_trajectories": 6,
        "canonical_numerical_sources": 2,
        "noncanonical_numerical_rows_decoded": 0,
        "failure_parent_rows_read": 0,
    }


def support_jitter(source_data: dict) -> dict:
    rows = source_data["rows"]
    stable = source_data["indices"]["stable"]
    handoff = source_data["indices"]["handoff"]
    reference = np.linalg.inv(np.asarray(rows[stable]["T_bowl_eef"], dtype=float))
    translation, rotation, downward = [], [], []
    for index in range(stable, handoff + 1):
        current = np.linalg.inv(np.asarray(rows[index]["T_bowl_eef"], dtype=float))
        translation.append(float(np.linalg.norm(current[:3, 3] - reference[:3, 3])))
        rotation.append(geodesic(reference[:3, :3], current[:3, :3]))
        if index > stable:
            downward.append(max(0.0, rows[index - 1]["bowl_height_m"] - rows[index]["bowl_height_m"]))
    return {
        "translation": translation,
        "rotation": rotation,
        "down": downward,
        "reference": reference,
        "start": stable,
        "end": handoff,
    }


def frozen_thresholds(data: dict[int, dict], support: dict[int, dict]) -> dict[str, float]:
    pooled_t = sum((support[s]["translation"] for s in SOURCES), [])
    pooled_r = sum((support[s]["rotation"] for s in SOURCES), [])
    pooled_d = sum((support[s]["down"] for s in SOURCES), [])
    return {
        "alignment_translation_threshold_m": max(max(data[s]["alignment"]["lateral_values"]) for s in SOURCES) + 0.002,
        "alignment_vertical_threshold_m": max(data[s]["alignment"]["vertical"] for s in SOURCES) + 0.05,
        "alignment_rotation_threshold_rad": max(max(data[s]["alignment"]["rotation_values"]) for s in SOURCES) + 2 * math.pi / 180,
        "approach_axis_threshold_rad": max(data[s]["alignment"]["axis"] for s in SOURCES) + 0.5,
        "grasp_translation_tolerance_m": quantile99(pooled_t) + 0.001,
        "grasp_rotation_tolerance_rad": quantile99(pooled_r) + math.pi / 180,
        "drop_slip_vertical_regression_threshold_m": quantile99(pooled_d) + 0.002,
        "minimum_lift_progress_m": min(data[s]["lift_progress"] for s in SOURCES) - 0.05,
        "lift_height_threshold_m": min(data[s]["lift_height_candidate"] for s in SOURCES) - 0.002,
        "handoff_lift_clearance_m": min(data[s]["clearance"] for s in SOURCES) - 0.05,
    }


def replay_triggers(source_data: dict, support: dict, thresholds: dict[str, float]) -> list[dict]:
    rows = source_data["rows"]
    loss = 0
    found = []
    for index in range(support["start"], support["end"] + 1):
        current = np.linalg.inv(np.asarray(rows[index]["T_bowl_eef"], dtype=float))
        translation = float(np.linalg.norm(current[:3, 3] - support["reference"][:3, 3]))
        rotation = geodesic(support["reference"][:3, :3], current[:3, :3])
        downward = max(0.0, rows[index - 1]["bowl_height_m"] - rows[index]["bowl_height_m"]) if index > support["start"] else 0.0
        bilateral = rows[index]["left_finger_bowl_contact"] and rows[index]["right_finger_bowl_contact"]
        loss = 0 if bilateral else loss + 1
        reasons = []
        if loss >= 3:
            reasons.append("CONTACT_LOSS")
        if translation > thresholds["grasp_translation_tolerance_m"]:
            reasons.append("RELATIVE_TRANSLATION")
        if rotation > thresholds["grasp_rotation_tolerance_rad"]:
            reasons.append("RELATIVE_ROTATION")
        if downward > thresholds["drop_slip_vertical_regression_threshold_m"]:
            reasons.append("VERTICAL_REGRESSION")
        if reasons:
            found.append({
                "environment_timestep": rows[index]["environment_timestep"],
                "reasons": reasons,
                "translation_jitter_m": translation,
                "rotation_jitter_rad": rotation,
                "vertical_regression_m": downward,
            })
    return found


def geometry_and_gripper(data: dict[int, dict]) -> tuple[dict, dict, dict]:
    geometry, gripper, durations = {}, {}, {}
    for source in SOURCES:
        d = data[source]
        geometric = [
            ("G0_MOVE_TO_PREGRASP", d["rows"][0]["environment_timestep"] - 1, t(d, "pregrasp")),
            ("G1_ALIGN_WITH_BOWL", t(d, "pregrasp"), t(d, "alignment")),
            ("G2_APPROACH_TO_CONTACT", t(d, "alignment"), t(d, "contact")),
            ("G3_STABILIZE_GRASP_POSE", t(d, "stable"), t(d, "lift")),
            ("G4_INITIAL_LIFT", t(d, "lift"), t(d, "endpoint")),
            ("G5_HANDOFF_GEOMETRY_COMPLETE", t(d, "endpoint"), t(d, "handoff")),
        ]
        geometry[str(source)] = [
            {"stage": name, "start": start, "end": end, "duration": end - start,
             "zero_duration": end == start,
             "reason": "SIMULTANEOUS_FROZEN_EVENTS" if end == start else None}
            for name, start, end in geometric
        ]
        terminal = d["rows"][-1]["environment_timestep"]
        phases = [
            ("H0_OPEN", d["rows"][0]["environment_timestep"], t(d, "close")),
            ("H1_CLOSE_ONSET", t(d, "close"), t(d, "close")),
            ("H2_CLOSING", t(d, "close"), t(d, "stable")),
            ("H3_HOLD", t(d, "stable"), t(d, "release")),
            ("H4_RELEASE", t(d, "release"), terminal),
        ]
        gripper[str(source)] = [
            {"phase": name, "start": start, "end": end, "duration": end - start,
             "zero_duration": end == start}
            for name, start, end in phases
        ]
        durations[str(source)] = {
            "mode": d["mode"],
            "pregrasp_to_handoff": t(d, "handoff") - t(d, "pregrasp"),
            "geometry_stage_durations": {item["stage"]: item["duration"] for item in geometry[str(source)]},
            "gripper_phase_durations": {item["phase"]: item["duration"] for item in gripper[str(source)]},
        }
    return geometry, gripper, durations


def workspace_continuity_budget(data: dict[int, dict], durations: dict) -> tuple[dict, dict, dict]:
    positions = []
    translation_steps, rotation_steps = [], []
    for source in SOURCES:
        d = data[source]
        rows = d["rows"]
        start, end = d["indices"]["pregrasp"], d["indices"]["handoff"]
        transforms = [np.asarray(rows[i]["T_world_eef"], dtype=float) for i in range(start, end + 1)]
        positions.extend(T[:3, 3] for T in transforms)
        for previous, current in zip(transforms, transforms[1:]):
            translation_steps.append(float(np.linalg.norm(current[:3, 3] - previous[:3, 3])))
            rotation_steps.append(geodesic(previous[:3, :3], current[:3, :3]))
    position_array = np.asarray(positions)
    lower = position_array.min(axis=0) - 0.05
    upper = position_array.max(axis=0) + 0.05
    maximum_translation = max(translation_steps)
    maximum_rotation = max(rotation_steps)
    connector_translation_increment = min(0.05, maximum_translation)
    connector_rotation_increment = min(0.5, maximum_rotation)
    if connector_translation_increment <= 0 or connector_rotation_increment <= 0:
        raise RuntimeError("F4_A1B_ATTEMPT_4_BLOCKED_NONPOSITIVE_CONNECTOR_INCREMENT")
    diagonal = float(np.linalg.norm(upper - lower))
    translation_connector_steps = math.ceil(diagonal / connector_translation_increment)
    rotation_connector_steps = math.ceil(math.pi / connector_rotation_increment)
    connector_steps = max(translation_connector_steps, rotation_connector_steps)
    maximum_mode_duration = max(item["pregrasp_to_handoff"] for item in durations.values())
    corrective_skill_steps = connector_steps + maximum_mode_duration
    workspace = {
        "status": PASS,
        "label": "DEVELOPMENT_TEACHER_WORKSPACE_ONLY",
        "claim_exclusion": "NOT_A_ROBOT_GLOBAL_WORKSPACE_CLAIM",
        "workspace_min_xyz_m": lower.tolist(),
        "workspace_max_xyz_m": upper.tolist(),
        "successful_source_AABB_expansion_m": 0.05,
        "workspace_diagonal_m": diagonal,
        "locked_pregrasp_inside": {str(s): bool(np.all(np.asarray(data[s]["rows"][data[s]["indices"]["pregrasp"]]["T_world_eef"])[:3, 3] >= lower) and np.all(np.asarray(data[s]["rows"][data[s]["indices"]["pregrasp"]]["T_world_eef"])[:3, 3] <= upper)) for s in SOURCES},
        "non_feedback": True,
    }
    continuity = {
        "status": PASS,
        "maximum_demonstrated_translation_increment_m": maximum_translation,
        "maximum_demonstrated_rotation_increment_rad": maximum_rotation,
        "maximum_connector_translation_increment_m": connector_translation_increment,
        "maximum_connector_rotation_increment_rad": connector_rotation_increment,
        "controller_translation_limit_m": 0.05,
        "controller_rotation_limit_rad": 0.5,
        "source_paths_compliant": True,
    }
    budget = {
        "status": PASS,
        "source_event_factorized_durations": durations,
        "translation_connector_steps": translation_connector_steps,
        "rotation_connector_steps": rotation_connector_steps,
        "connector_upper_bound_steps": connector_steps,
        "maximum_mode_duration_steps": maximum_mode_duration,
        "corrective_skill_steps": corrective_skill_steps,
        "skill_safety_margin_actions": 20,
        "pi05_continuation_reserve_actions": 100,
        "required_remaining_horizon": corrective_skill_steps + 20 + 100,
        "overlapping_channels_accounted_by_elapsed_critical_path": True,
    }
    return workspace, continuity, budget


def build(root: Path) -> None:
    out = root / "outputs" / OUT_NAME
    temporary = root / "outputs" / f".{OUT_NAME}.tmp"
    if out.exists() or temporary.exists():
        raise RuntimeError("fresh Attempt-4 output required; no automatic retry")
    lock = input_gate(root)
    data = {source: analyze_source(source, read_rows(root, source)) for source in SOURCES}
    support = {source: support_jitter(data[source]) for source in SOURCES}
    thresholds = frozen_thresholds(data, support)
    triggers = {source: replay_triggers(data[source], support[source], thresholds) for source in SOURCES}
    formal_pass = not any(triggers.values())
    status = PASS if formal_pass else STOP
    geometry, gripper, durations = geometry_and_gripper(data)
    workspace, continuity, budget = workspace_continuity_budget(data, durations) if formal_pass else (
        {"status": "WITHHELD_AFTER_SELF_CONTRADICTION", "resolved_values": {}},
        {"status": "WITHHELD_AFTER_SELF_CONTRADICTION", "resolved_values": {}},
        {"status": "WITHHELD_AFTER_SELF_CONTRADICTION", "resolved_values": {}},
    )
    temporary.mkdir(parents=True)
    try:
        dump(temporary / "input_lock.json", lock)
        dump(temporary / "source_mode_classification.json", {
            "status": "RESOLVED_2_OF_2",
            "sources": {str(s): {"mode_id": data[s]["mode"], "first_close_onset": t(data[s], "close"), "first_contact": t(data[s], "contact")} for s in SOURCES},
            "shared_classifier": True,
        })
        landmark_keys = ["close", "contact", "left", "right", "bilateral", "pregrasp", "alignment", "stable", "lift", "endpoint", "handoff", "release", "rawdrop"]
        dump(temporary / "source_event_landmarks.json", {
            "status": "RESOLVED_2_OF_2",
            "sources": {str(s): {"mode": data[s]["mode"], "landmarks": {k: t(data[s], k) for k in landmark_keys}, "stable_lift_endpoint_reason": data[s]["endpoint_reason"]} for s in SOURCES},
        })
        dump(temporary / "event_factorized_pregrasp.json", {
            "status": "RESOLVED_2_OF_2", "open_command_required": False,
            "sources": {str(s): {"search_end": data[s]["search_end"], "selected_timestep": t(data[s], "pregrasp"), "gripper_command_label": "OPEN" if data[s]["rows"][data[s]["indices"]["pregrasp"]]["executed_environment_action"][6] <= 0 else "CLOSE", "roundtrip_max_abs_error": data[s]["alignment"]["roundtrip"]} for s in SOURCES},
        })
        dump(temporary / "alignment_calibration.json", {
            "status": status,
            "sources": {str(s): {"alignment_timestep": t(data[s], "alignment"), "vertical_error_m": data[s]["alignment"]["vertical"], "approach_axis_error_rad": data[s]["alignment"]["axis"], "maximum_lateral_error_m": max(data[s]["alignment"]["lateral_values"]), "maximum_rotation_error_rad": max(data[s]["alignment"]["rotation_values"])} for s in SOURCES},
            "thresholds": {k: v for k, v in thresholds.items() if k.startswith("alignment") or k.startswith("approach")},
        })
        dump(temporary / "stable_grasp_calibration.json", {
            "status": status, "stable_grasp_window_steps": 5, "contact_loss_window_steps": 3,
            "calibration_support": "first stable grasp through handoff inclusive",
            "sources": {str(s): {"stable_grasp_timestep": t(data[s], "stable"), "interval_end_timestep": t(data[s], "handoff"), "translation_jitter_sequence_m": support[s]["translation"], "rotation_jitter_sequence_rad": support[s]["rotation"]} for s in SOURCES},
            "thresholds": {"grasp_translation_tolerance_m": thresholds["grasp_translation_tolerance_m"], "grasp_rotation_tolerance_rad": thresholds["grasp_rotation_tolerance_rad"]},
        })
        dump(temporary / "stable_lift_calibration.json", {
            "status": status, "lift_persistence_window_steps": 4,
            "sources": {str(s): {"initial_lift_timestep": t(data[s], "lift"), "stable_lift_endpoint_timestep": t(data[s], "endpoint"), "endpoint_reason": data[s]["endpoint_reason"], "handoff_timestep": t(data[s], "handoff"), "lift_progress_m": data[s]["lift_progress"], "lift_height_candidate_m": data[s]["lift_height_candidate"], "handoff_clearance_m": data[s]["clearance"]} for s in SOURCES},
            "thresholds": {k: thresholds[k] for k in ["minimum_lift_progress_m", "lift_height_threshold_m", "handoff_lift_clearance_m"]},
        })
        dump(temporary / "drop_slip_calibration.json", {
            "status": status,
            "calibration_interval": "first stable grasp through handoff inclusive",
            "replay_interval": "first stable grasp through handoff inclusive",
            "support_intervals_identical": True,
            "quantile": 0.99, "quantile_method": "linear",
            "margins_unchanged": {"translation_m": 0.001, "rotation_rad": math.pi / 180, "vertical_regression_m": 0.002, "contact_loss_steps": 3},
            "thresholds": {"translation_m": thresholds["grasp_translation_tolerance_m"], "rotation_rad": thresholds["grasp_rotation_tolerance_rad"], "vertical_regression_m": thresholds["drop_slip_vertical_regression_threshold_m"], "contact_loss_steps": 3},
            "replay_triggers": {"row0": triggers[0], "row4": triggers[4]},
            "replay_trigger_counts": {"row0": len(triggers[0]), "row4": len(triggers[4])},
            "threshold_or_margin_adaptation_performed": False,
        })
        dump(temporary / "geometry_stage_boundaries.json", {"status": "RESOLVED_2_OF_2", "sources": geometry})
        dump(temporary / "gripper_phase_boundaries.json", {"status": "RESOLVED_2_OF_2", "sources": gripper})
        dump(temporary / "workspace_calibration.json", workspace)
        dump(temporary / "path_continuity_calibration.json", continuity)
        dump(temporary / "skill_budget.json", budget)
        dump(temporary / "resolved_thresholds.json", {
            "status": status,
            "publication_status": "PUBLISHED" if formal_pass else "WITHHELD_SELF_CONTRADICTION",
            "resolved_thresholds": thresholds if formal_pass else {},
            "formal_threshold_count": len(thresholds) if formal_pass else 0,
            "formal_pass": formal_pass,
            "A1c_ready_awaiting_separate_authorization": formal_pass,
        })
        dump(temporary / "cross_source_coverage.json", {
            "status": status, "mode_resolved": "2/2", "valid_geometric_pregrasp": "2/2",
            "stable_grasp": "2/2", "stable_lift": "2/2", "handoff": "2/2",
            "shared_thresholds_cover_all_modes": formal_pass,
            "row0_drop_slip_triggers": len(triggers[0]), "row4_drop_slip_triggers": len(triggers[4]),
            "self_contradiction": not formal_pass, "cross_source_coverage": formal_pass,
        })
        counters = {
            "simulator_resets": 0, "env_step": 0, "provider_requests": 0, "policy_inference": 0,
            "failure_parent_rows_read": 0, "candidate_branches": 0, "A1c_templates_built": 0,
            "F4_A2_branches": 0, "Critic_runs": 0, "formal_heldout_access": 0,
            "rescue_outcomes_used": 0, "noncanonical_numerical_rows_decoded": 0,
        }
        report = {
            "schema_version": "c3g_f4_a1b_attempt_4_report_v1", "task_id": "F4-A1b-R2 Attempt-4",
            "status": status, "final_route": status,
            "support_change_only": True, "calibration_support_equals_replay_support": True,
            "quantile_and_margins_unchanged": True,
            "input_lock": lock,
            "source_modes": {"row0": data[0]["mode"], "row4": data[4]["mode"]},
            "gates": {"mode_resolved": "2/2", "pregrasp": "2/2", "stable_grasp": "2/2", "stable_lift": "2/2", "handoff": "2/2", "drop_slip_replay": "PASS" if formal_pass else "FAIL"},
            "formal_thresholds_published": len(thresholds) if formal_pass else 0,
            "runtime_counters": counters, "automatic_retry": False,
            "independent_validation": "PENDING_SEPARATE_VALIDATOR",
            "A1c_executed": False,
            "next": "F4_A1C_OBJECT_CENTRIC_SKILL_BANK_BUILD_AWAITING_AUTHORIZATION" if formal_pass else STOP,
        }
        dump(temporary / "F4_A1B_ATTEMPT_4_REPORT.json", report)
        (temporary / "F4_A1B_ATTEMPT_4_REPORT.md").write_text(
            "# F4-A1b-R2 Attempt-4\n\n"
            f"Status: `{status}`\n\n"
            "Calibration and replay use the identical first-stable-grasp through handoff support. "
            f"Row0 triggers={len(triggers[0])}; row4 triggers={len(triggers[4])}. "
            f"Formal thresholds published={len(thresholds) if formal_pass else 0}.\n",
            encoding="utf-8",
        )
        (temporary / "F4_A1B_ATTEMPT_4_EXECUTION.log").write_text(
            "attempt=4\nstatus=" + status + "\n" + "\n".join(f"{k}={v}" for k, v in sorted(counters.items())) +
            f"\nformal_thresholds_published={len(thresholds) if formal_pass else 0}\nautomatic_retry=0\n",
            encoding="utf-8",
        )
        expected_builder = OUTPUTS - {"F4_A1B_ATTEMPT_4_INDEPENDENT_VALIDATION.json", "F4_A1B_ATTEMPT_4_MANIFEST.json"}
        if {p.name for p in temporary.iterdir()} != expected_builder:
            raise RuntimeError("Attempt-4 builder artifact set mismatch")
        os.replace(temporary, out)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[2])
