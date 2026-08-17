#!/usr/bin/env python3
"""Independent F4-A1b-R2 Attempt-4 validator; never imports either builder."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f4_a1b_threshold_calibration_attempt_4"
PASS = "F4_A1B_THRESHOLD_CALIBRATION_PASS"
STOP = "STOP_C3G_LOCAL_SKILL_GRAPH_ROUTE"
EXPECTED = {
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


def h(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hj(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def geo(a, b):
    return math.acos(float(np.clip((np.trace(a.T @ b) - 1) / 2, -1, 1)))


def q99(values):
    return float(np.quantile(np.asarray(values, dtype=float), 0.99, method="linear"))


def raw_rows(source):
    path = ROOT / f"outputs/f4_a1a_raw_success_collection/rollouts/row-{source:02d}/repeat-0/step_object_rows.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def independent(source):
    rows = raw_rows(source)
    close = next(i for i, row in enumerate(rows) if row["executed_environment_action"][6] > 0 and (i == 0 or rows[i - 1]["executed_environment_action"][6] <= 0))
    contact = next(i for i, row in enumerate(rows) if row["eef_bowl_contact"])
    close_t, contact_t = rows[close]["environment_timestep"], rows[contact]["environment_timestep"]
    mode = "SIMULTANEOUS_CLOSE_CONTACT" if close_t == contact_t else "OPEN_CONTACT_THEN_CLOSE" if contact_t < close_t else "PRECLOSE_THEN_CONTACT"
    search_t = min(close_t, contact_t) - 1
    search = next(i for i, row in enumerate(rows) if row["environment_timestep"] == search_t)
    pregrasp = None
    for index in range(search, -1, -1):
        window = rows[max(0, index - 4):index + 1]
        monotonic = all(window[j + 1]["eef_to_bowl_distance_m"] - window[j]["eef_to_bowl_distance_m"] <= 0.0001 for j in range(len(window) - 1))
        suffix = rows[index + 1:contact + 1]
        continuous = all(suffix[j]["environment_timestep"] == rows[index]["environment_timestep"] + j + 1 for j in range(len(suffix)))
        contact_path = all(not row["eef_bowl_contact"] for row in rows[index:contact]) and rows[contact]["eef_bowl_contact"]
        terminal_free = all(not row["terminal_signals"]["success"] and not row["terminal_signals"]["internal_done"] for row in rows[index:contact])
        if not rows[index]["eef_bowl_contact"] and rows[index]["all_registered_se3_valid"] and monotonic and continuous and contact_path and terminal_free:
            pregrasp = index
            break
    if pregrasp is None:
        raise RuntimeError("independent pregrasp unresolved")
    target = np.asarray(rows[contact]["T_bowl_eef"], dtype=float)
    eligible_alignment = []
    for index in range(contact):
        if rows[index]["executed_environment_action"][6] <= 0 and not rows[index]["eef_bowl_contact"]:
            transform = np.asarray(rows[index]["T_bowl_eef"], dtype=float)
            eligible_alignment.append((abs(float(transform[2, 3] - target[2, 3])), index))
    vertical = min(item[0] for item in eligible_alignment)
    alignment = max(index for value, index in eligible_alignment if value == vertical)
    lateral, alignment_rotation = [], []
    for index in range(pregrasp, contact):
        transform = np.asarray(rows[index]["T_bowl_eef"], dtype=float)
        lateral.append(float(np.linalg.norm(transform[:2, 3] - target[:2, 3])))
        alignment_rotation.append(geo(transform[:3, :3], target[:3, :3]))
    aligned = np.asarray(rows[alignment]["T_bowl_eef"], dtype=float)
    axis = aligned[:3, :3] @ np.array([0.0, 0.0, 1.0])
    target_axis = target[:3, :3] @ np.array([0.0, 0.0, 1.0])
    axis_error = math.acos(float(np.clip(axis @ target_axis, -1, 1)))
    stable_flags = [row["executed_environment_action"][6] > 0 and row["left_finger_bowl_contact"] and row["right_finger_bowl_contact"] and not any(row["drop_slip_raw_signals"].values()) for row in rows]
    stable = next(i + 4 for i in range(len(rows) - 4) if all(stable_flags[i:i + 5]))
    lift = next(i for i in range(stable, len(rows) - 3) if all(rows[k]["executed_environment_action"][6] > 0 and rows[k]["left_finger_bowl_contact"] and rows[k]["right_finger_bowl_contact"] and not rows[k]["bowl_ramekin_contact"] and rows[k]["bowl_vertical_displacement_m"] > 0 and not any(rows[k]["drop_slip_raw_signals"].values()) for k in range(i, i + 4)))
    groups = []
    for decision in sorted({row["decision_index"] for row in rows}):
        indices = [i for i, row in enumerate(rows) if row["decision_index"] == decision]
        if len(indices) == 10 and [rows[i]["prefix_offset"] for i in indices] == list(range(10)) and indices[0] > lift:
            groups.append(indices)
    candidates = []
    for indices in groups:
        if rows[indices[-1]]["bowl_height_m"] - rows[indices[0] - 1]["bowl_height_m"] <= 0.05:
            candidates.append((indices[-1], "A"))
        if all(rows[i]["bowl_to_plate_distance_m"] < rows[i - 1]["bowl_to_plate_distance_m"] for i in indices) and all(rows[i]["executed_environment_action"][6] > 0 and rows[i]["left_finger_bowl_contact"] and rows[i]["right_finger_bowl_contact"] for i in indices):
            candidates.append((indices[-1], "B"))
    release = next(i for i in range(close + 1, len(rows)) if rows[i]["executed_environment_action"][6] <= 0 and rows[i - 1]["executed_environment_action"][6] > 0)
    terminal = next(i for i in range(lift, len(rows)) if rows[i]["terminal_signals"]["success"])
    rawdrop = next(i for i in range(stable, len(rows)) if any(rows[i]["drop_slip_raw_signals"].values()))
    candidates.extend([(terminal, "C"), (release, "D"), (rawdrop, "E")])
    priority = {"E": 0, "C": 1, "D": 2, "A": 3, "B": 4}
    endpoint, endpoint_reason = min(candidates, key=lambda item: (item[0], priority[item[1]]))
    handoff = next(indices[-1] for indices in groups if indices[0] > endpoint and all(rows[i]["executed_environment_action"][6] > 0 and rows[i]["left_finger_bowl_contact"] and rows[i]["right_finger_bowl_contact"] and not rows[i]["bowl_ramekin_contact"] and rows[i]["bowl_vertical_displacement_m"] > 0 and not any(rows[i]["drop_slip_raw_signals"].values()) for i in indices))
    reference = np.linalg.inv(np.asarray(rows[stable]["T_bowl_eef"], dtype=float))
    translation, rotation, downward = [], [], []
    for index in range(stable, handoff + 1):
        current = np.linalg.inv(np.asarray(rows[index]["T_bowl_eef"], dtype=float))
        translation.append(float(np.linalg.norm(current[:3, 3] - reference[:3, 3])))
        rotation.append(geo(reference[:3, :3], current[:3, :3]))
        if index > stable:
            downward.append(max(0.0, rows[index - 1]["bowl_height_m"] - rows[index]["bowl_height_m"]))
    return {
        "rows": rows, "mode": mode, "close": close, "contact": contact, "pregrasp": pregrasp,
        "alignment": alignment, "stable": stable, "lift": lift, "endpoint": endpoint,
        "endpoint_reason": endpoint_reason, "handoff": handoff, "release": release, "rawdrop": rawdrop,
        "vertical": vertical, "lateral": lateral, "alignment_rotation": alignment_rotation,
        "axis_error": axis_error, "reference": reference, "translation": translation,
        "rotation": rotation, "downward": downward,
        "lift_progress": rows[endpoint]["bowl_height_m"] - rows[lift]["bowl_height_m"],
        "lift_height": min(rows[i]["bowl_vertical_displacement_m"] for i in range(lift, endpoint + 1)),
        "clearance": rows[endpoint]["bowl_height_m"] - rows[endpoint]["ramekin_position_xyz_m"][2],
    }


def replay(data, thresholds):
    rows = data["rows"]
    loss, found = 0, []
    for index in range(data["stable"], data["handoff"] + 1):
        current = np.linalg.inv(np.asarray(rows[index]["T_bowl_eef"], dtype=float))
        translation = float(np.linalg.norm(current[:3, 3] - data["reference"][:3, 3]))
        rotation = geo(data["reference"][:3, :3], current[:3, :3])
        downward = max(0.0, rows[index - 1]["bowl_height_m"] - rows[index]["bowl_height_m"]) if index > data["stable"] else 0.0
        loss = 0 if rows[index]["left_finger_bowl_contact"] and rows[index]["right_finger_bowl_contact"] else loss + 1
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
            found.append(rows[index]["environment_timestep"])
    return found


def workspace_budget(data):
    positions, translation_steps, rotation_steps, durations = [], [], [], []
    for source in (0, 4):
        item = data[source]
        transforms = [np.asarray(item["rows"][i]["T_world_eef"], dtype=float) for i in range(item["pregrasp"], item["handoff"] + 1)]
        positions.extend(transform[:3, 3] for transform in transforms)
        for previous, current in zip(transforms, transforms[1:]):
            translation_steps.append(float(np.linalg.norm(current[:3, 3] - previous[:3, 3])))
            rotation_steps.append(geo(previous[:3, :3], current[:3, :3]))
        durations.append(item["rows"][item["handoff"]]["environment_timestep"] - item["rows"][item["pregrasp"]]["environment_timestep"])
    positions = np.asarray(positions)
    lower, upper = positions.min(axis=0) - 0.05, positions.max(axis=0) + 0.05
    max_t, max_r = max(translation_steps), max(rotation_steps)
    inc_t, inc_r = min(0.05, max_t), min(0.5, max_r)
    connector_t = math.ceil(float(np.linalg.norm(upper - lower)) / inc_t)
    connector_r = math.ceil(math.pi / inc_r)
    connector = max(connector_t, connector_r)
    corrective = connector + max(durations)
    return {
        "lower": lower.tolist(), "upper": upper.tolist(), "max_t": max_t, "max_r": max_r,
        "inc_t": inc_t, "inc_r": inc_r, "connector_t": connector_t, "connector_r": connector_r,
        "connector": connector, "maximum_mode_duration": max(durations), "corrective": corrective,
        "required": corrective + 20 + 100,
    }


def main():
    preclose = EXPECTED - {"F4_A1B_ATTEMPT_4_INDEPENDENT_VALIDATION.json", "F4_A1B_ATTEMPT_4_MANIFEST.json"}
    if {path.name for path in OUT.iterdir()} != preclose:
        raise RuntimeError("fresh Attempt-4 builder output required")
    execution = load(ROOT / "F4_A1B_ATTEMPT_4_EXECUTION_PROTOCOL.json")
    data = {source: independent(source) for source in (0, 4)}
    pooled_t = data[0]["translation"] + data[4]["translation"]
    pooled_r = data[0]["rotation"] + data[4]["rotation"]
    pooled_d = data[0]["downward"] + data[4]["downward"]
    thresholds = {
        "alignment_translation_threshold_m": max(max(data[s]["lateral"]) for s in (0, 4)) + 0.002,
        "alignment_vertical_threshold_m": max(data[s]["vertical"] for s in (0, 4)) + 0.05,
        "alignment_rotation_threshold_rad": max(max(data[s]["alignment_rotation"]) for s in (0, 4)) + 2 * math.pi / 180,
        "approach_axis_threshold_rad": max(data[s]["axis_error"] for s in (0, 4)) + 0.5,
        "grasp_translation_tolerance_m": q99(pooled_t) + 0.001,
        "grasp_rotation_tolerance_rad": q99(pooled_r) + math.pi / 180,
        "drop_slip_vertical_regression_threshold_m": q99(pooled_d) + 0.002,
        "minimum_lift_progress_m": min(data[s]["lift_progress"] for s in (0, 4)) - 0.05,
        "lift_height_threshold_m": min(data[s]["lift_height"] for s in (0, 4)) - 0.002,
        "handoff_lift_clearance_m": min(data[s]["clearance"] for s in (0, 4)) - 0.05,
    }
    triggers = {source: replay(data[source], thresholds) for source in (0, 4)}
    expected_status = PASS if not any(triggers.values()) else STOP
    report = load(OUT / "F4_A1B_ATTEMPT_4_REPORT.json")
    drop = load(OUT / "drop_slip_calibration.json")
    resolved = load(OUT / "resolved_thresholds.json")
    workspace = load(OUT / "workspace_calibration.json")
    continuity = load(OUT / "path_continuity_calibration.json")
    budget = load(OUT / "skill_budget.json")
    modes = load(OUT / "source_mode_classification.json")
    landmarks = load(OUT / "source_event_landmarks.json")
    wb = workspace_budget(data)
    published = resolved["resolved_thresholds"]
    checks = {
        "locked_inputs_exact": all(h(ROOT / p) == x for p, x in execution["locked_input_sha256"].items()),
        "locked_sources_exact": all(h(ROOT / p) == x for p, x in execution["locked_source_sha256"].items()),
        "independent_sources_only": report["input_lock"]["canonical_numerical_sources"] == 2 and report["input_lock"]["noncanonical_numerical_rows_decoded"] == 0 and report["input_lock"]["failure_parent_rows_read"] == 0,
        "modes_exact": data[0]["mode"] == modes["sources"]["0"]["mode_id"] == "OPEN_CONTACT_THEN_CLOSE" and data[4]["mode"] == modes["sources"]["4"]["mode_id"] == "PRECLOSE_THEN_CONTACT",
        "pregrasp_exact": data[0]["rows"][data[0]["pregrasp"]]["environment_timestep"] == 36 and data[4]["rows"][data[4]["pregrasp"]]["environment_timestep"] == 35,
        "landmarks_exact": tuple(data[0]["rows"][data[0][k]]["environment_timestep"] for k in ["stable", "lift", "endpoint", "handoff"]) == (54, 54, 70, 80) and tuple(data[4]["rows"][data[4][k]]["environment_timestep"] for k in ["stable", "lift", "endpoint", "handoff"]) == (53, 53, 70, 80) and landmarks["sources"]["0"]["stable_lift_endpoint_reason"] == landmarks["sources"]["4"]["stable_lift_endpoint_reason"] == "B",
        "support_identical": drop["calibration_interval"] == drop["replay_interval"] == "first stable grasp through handoff inclusive" and drop["support_intervals_identical"] is True,
        "quantile_margin_lock": drop["quantile"] == 0.99 and drop["quantile_method"] == "linear" and drop["margins_unchanged"] == {"translation_m": 0.001, "rotation_rad": math.pi / 180, "vertical_regression_m": 0.002, "contact_loss_steps": 3} and drop["threshold_or_margin_adaptation_performed"] is False,
        "thresholds_recomputed": expected_status == PASS and set(published) == set(thresholds) and all(abs(published[k] - value) < 1e-12 for k, value in thresholds.items()),
        "zero_success_replay_triggers": triggers == {0: [], 4: []} and drop["replay_trigger_counts"] == {"row0": 0, "row4": 0},
        "workspace_recomputed": expected_status == PASS and np.allclose(workspace["workspace_min_xyz_m"], wb["lower"], atol=1e-12) and np.allclose(workspace["workspace_max_xyz_m"], wb["upper"], atol=1e-12) and all(workspace["locked_pregrasp_inside"].values()),
        "continuity_recomputed": expected_status == PASS and abs(continuity["maximum_demonstrated_translation_increment_m"] - wb["max_t"]) < 1e-12 and abs(continuity["maximum_demonstrated_rotation_increment_rad"] - wb["max_r"]) < 1e-12 and abs(continuity["maximum_connector_translation_increment_m"] - wb["inc_t"]) < 1e-12 and abs(continuity["maximum_connector_rotation_increment_rad"] - wb["inc_r"]) < 1e-12,
        "budget_recomputed": expected_status == PASS and budget["translation_connector_steps"] == wb["connector_t"] and budget["rotation_connector_steps"] == wb["connector_r"] and budget["connector_upper_bound_steps"] == wb["connector"] and budget["maximum_mode_duration_steps"] == wb["maximum_mode_duration"] and budget["corrective_skill_steps"] == wb["corrective"] and budget["required_remaining_horizon"] == wb["required"],
        "formal_route_exact": report["status"] == expected_status == resolved["status"] and report["formal_thresholds_published"] == resolved["formal_threshold_count"] == 10 and resolved["formal_pass"] is True and report["A1c_executed"] is False,
        "runtime_boundaries_zero": all(value == 0 for value in report["runtime_counters"].values()),
        "automatic_retry_false": report["automatic_retry"] is False,
        "builder_files_exact": {path.name for path in OUT.iterdir()} == preclose,
    }
    validation_status = "F4_A1B_ATTEMPT_4_INDEPENDENT_VALIDATION_PASS" if all(checks.values()) else "F4_A1B_ATTEMPT_4_INDEPENDENT_VALIDATION_FAIL"
    validation = {
        "schema_version": "c3g_f4_a1b_attempt_4_independent_validation_v1",
        "status": validation_status, "independent_implementation": True,
        "imports_attempt_4_builder": False, "checks": checks,
        "passed": sum(checks.values()), "total": len(checks),
        "failed_checks": [key for key, value in checks.items() if not value],
        "recomputed_replay_triggers": {"row0": triggers[0], "row4": triggers[4]},
    }
    dump(OUT / "F4_A1B_ATTEMPT_4_INDEPENDENT_VALIDATION.json", validation)
    if not all(checks.values()):
        return 1
    report["independent_validation"] = validation_status
    report["independent_validation_checks"] = f"{len(checks)}/{len(checks)}"
    dump(OUT / "F4_A1B_ATTEMPT_4_REPORT.json", report)
    (OUT / "F4_A1B_ATTEMPT_4_REPORT.md").write_text(
        "# F4-A1b-R2 Attempt-4\n\n"
        f"Status: `{report['status']}`\n\n"
        f"Independent validation: `{validation_status}` ({len(checks)}/{len(checks)}). "
        "Calibration and replay supports are identical; row0/row4 drop-slip triggers are 0/0; ten frozen thresholds are published.\n",
        encoding="utf-8",
    )
    nonmanifest = EXPECTED - {"F4_A1B_ATTEMPT_4_MANIFEST.json"}
    manifest = {
        "schema_version": "c3g_f4_a1b_attempt_4_manifest_v1", "status": report["status"],
        "files_sha256": {name: h(OUT / name) for name in sorted(nonmanifest)},
        "expected_total_files_including_manifest": 20, "files_exact": True,
    }
    manifest["manifest_sha256"] = hj(manifest)
    dump(OUT / "F4_A1B_ATTEMPT_4_MANIFEST.json", manifest)
    final = load(OUT / "F4_A1B_ATTEMPT_4_MANIFEST.json")
    if {path.name for path in OUT.iterdir()} != EXPECTED or hj({k: v for k, v in final.items() if k != "manifest_sha256"}) != final["manifest_sha256"] or not all(h(OUT / p) == x for p, x in final["files_sha256"].items()):
        raise RuntimeError("Attempt-4 manifest closure failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
