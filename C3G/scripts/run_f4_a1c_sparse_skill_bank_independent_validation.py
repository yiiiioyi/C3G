#!/usr/bin/env python3
"""Independent validator for the F4-A1c sparse object-centric skill bank."""

import hashlib
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f4_a1c_sparse_object_centric_skill_bank"
PASS = "F4_A1C_SPARSE_OBJECT_CENTRIC_SKILL_BANK_PASS"
GEOMETRY = ["pregrasp", "alignment", "contact", "stable_grasp", "initial_lift", "handoff"]
GRIPPER = ["close_onset", "closing", "hold", "release"]
EXPECTED = {
    "graph_schema.json", "source_graph_row0.json", "source_graph_row4.json",
    "skill_bank_index.json", "F4_A1C_REPORT.json", "F4_A1C_REPORT.md",
    "F4_A1C_EXECUTION.log", "F4_A1C_INDEPENDENT_VALIDATION.json", "F4_A1C_MANIFEST.json",
}


def h(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hj(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def source_rows(source):
    path = ROOT / f"outputs/f4_a1a_raw_success_collection/rollouts/row-{source:02d}/repeat-0/step_object_rows.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def by_timestep(rows, timestep):
    matches = [row for row in rows if row["environment_timestep"] == timestep]
    if len(matches) != 1:
        raise RuntimeError("independent source timestep non-unique")
    return matches[0]


def is_se3(value):
    transform = np.asarray(value, dtype=float)
    if transform.shape != (4, 4) or not np.isfinite(transform).all():
        return False
    rotation = transform[:3, :3]
    return np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5) and abs(np.linalg.det(rotation) - 1.0) < 1e-5 and np.allclose(transform[3], [0, 0, 0, 1], atol=1e-8)


def independent_topological(nodes, edges):
    incoming = {node: 0 for node in nodes}
    outgoing = {node: [] for node in nodes}
    for edge in edges:
        if edge["from"] not in incoming or edge["to"] not in incoming:
            return []
        incoming[edge["to"]] += 1
        outgoing[edge["from"]].append(edge["to"])
    ready = sorted(node for node, count in incoming.items() if count == 0)
    result = []
    while ready:
        node = ready.pop(0)
        result.append(node)
        for target in sorted(outgoing[node]):
            incoming[target] -= 1
            if incoming[target] == 0:
                ready.append(target)
                ready.sort()
    return result


def forbidden_payload(value):
    forbidden = {
        "executed_action_row_indices", "event_aligned_object_frame_trajectory",
        "action_sequence", "dense_actions", "dense_pose_trajectory", "observation_sequence",
    }
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in forbidden or forbidden_payload(child):
                return True
    elif isinstance(value, list):
        return any(forbidden_payload(child) for child in value)
    return False


def graph_checks(source, graph, landmarks, thresholds):
    rows = source_rows(source)
    lm = landmarks["sources"][str(source)]["landmarks"]
    expected_times = {
        "pregrasp": lm["pregrasp"], "alignment": lm["alignment"], "contact": lm["contact"],
        "stable_grasp": lm["stable"], "initial_lift": lm["lift"], "handoff": lm["handoff"],
    }
    geometry_inventory = [node["kind"] for node in graph["geometry_nodes"]] == GEOMETRY
    gripper_inventory = [node["kind"] for node in graph["gripper_nodes"]] == GRIPPER
    transforms_exact = True
    transforms_valid = True
    for node in graph["geometry_nodes"]:
        timestep = expected_times[node["kind"]]
        row = by_timestep(rows, timestep)
        transforms_exact &= node["environment_timestep"] == timestep and np.array_equal(np.asarray(node["target_T_bowl_eef"]), np.asarray(row["T_bowl_eef"]))
        transforms_valid &= is_se3(node["target_T_bowl_eef"]) and row["all_registered_se3_valid"]
    gripper_by_kind = {node["kind"]: node for node in graph["gripper_nodes"]}
    gripper_exact = (
        gripper_by_kind["close_onset"]["start_timestep"] == gripper_by_kind["close_onset"]["end_timestep"] == lm["close"]
        and gripper_by_kind["closing"]["start_timestep"] == lm["close"]
        and gripper_by_kind["closing"]["end_timestep"] == lm["stable"]
        and gripper_by_kind["hold"]["start_timestep"] == lm["stable"]
        and gripper_by_kind["hold"]["end_timestep"] == lm["release"]
        and gripper_by_kind["release"]["start_timestep"] == gripper_by_kind["release"]["end_timestep"] == lm["release"]
    )
    contact_row = by_timestep(rows, lm["contact"])
    stable_row = by_timestep(rows, lm["stable"])
    lift_row = by_timestep(rows, lm["lift"])
    event_evidence = (
        contact_row["eef_bowl_contact"]
        and stable_row["executed_environment_action"][6] > 0
        and stable_row["left_finger_bowl_contact"] and stable_row["right_finger_bowl_contact"]
        and not any(stable_row["drop_slip_raw_signals"].values())
        and not lift_row["bowl_ramekin_contact"] and lift_row["bowl_vertical_displacement_m"] > 0
    )
    edges = graph["geometry_edges"] + graph["gripper_edges"] + graph["coupling_edges"]
    nodes = [node["id"] for node in graph["geometry_nodes"] + graph["gripper_nodes"]]
    order = independent_topological(nodes, edges)
    mode_relation = graph["coupling_edges"][0]["relation"]
    expected_relation = "CONTACT_THEN_CLOSE" if source == 0 else "PRECLOSE_THEN_CONTACT"
    return {
        "inventory_exact": geometry_inventory and gripper_inventory and len(nodes) == 10,
        "object_frame_exact": graph["object_frame"] == "bowl",
        "landmark_transforms_exact": transforms_exact,
        "all_node_transforms_valid_se3": transforms_valid,
        "gripper_events_exact": gripper_exact,
        "raw_event_evidence": event_evidence,
        "mode_dependency_exact": mode_relation == expected_relation and graph["mode"] == landmarks["sources"][str(source)]["mode"],
        "combined_graph_acyclic": len(order) == len(nodes) and graph["acyclic"] is True and graph["topological_order"] == order,
        "shared_thresholds_exact": graph["shared_thresholds"] == thresholds,
        "no_dense_payload": not forbidden_payload(graph) and graph["dense_action_storage"] is False and graph["dense_pose_trajectory_storage"] is False and graph["stored_numeric_action_count"] == graph["stored_source_step_count"] == 0,
    }


def main():
    preclose = EXPECTED - {"F4_A1C_INDEPENDENT_VALIDATION.json", "F4_A1C_MANIFEST.json"}
    if {path.name for path in OUT.iterdir()} != preclose:
        raise RuntimeError("fresh A1c builder output required")
    execution = load(ROOT / "F4_A1C_EXECUTION_PROTOCOL.json")
    schema = load(OUT / "graph_schema.json")
    bank = load(OUT / "skill_bank_index.json")
    report = load(OUT / "F4_A1C_REPORT.json")
    landmarks = load(ROOT / "outputs/f4_a1b_threshold_calibration_attempt_4/source_event_landmarks.json")
    thresholds = load(ROOT / "outputs/f4_a1b_threshold_calibration_attempt_4/resolved_thresholds.json")["resolved_thresholds"]
    graphs = {source: load(OUT / f"source_graph_row{source}.json") for source in (0, 4)}
    per_source = {source: graph_checks(source, graphs[source], landmarks, thresholds) for source in (0, 4)}
    checks = {
        "locked_inputs_exact": all(h(ROOT / p) == expected for p, expected in execution["locked_input_sha256"].items()),
        "locked_sources_exact": all(h(ROOT / p) == expected for p, expected in execution["locked_source_sha256"].items()),
        "builder_files_exact": {path.name for path in OUT.iterdir()} == preclose,
        "schema_exact": schema["geometry_nodes_exact"] == GEOMETRY and schema["gripper_nodes_exact"] == GRIPPER and schema["geometry_node_count"] == 6 and schema["gripper_node_count"] == 4,
        "two_templates_exact": bank["template_count"] == 2 and bank["valid_templates"] == "2/2" and [item["source_row"] for item in bank["templates"]] == [0, 4],
        "row0_inventory_exact": per_source[0]["inventory_exact"],
        "row4_inventory_exact": per_source[4]["inventory_exact"],
        "object_frame_exact_both": per_source[0]["object_frame_exact"] and per_source[4]["object_frame_exact"],
        "landmark_transforms_exact_both": per_source[0]["landmark_transforms_exact"] and per_source[4]["landmark_transforms_exact"],
        "all_12_node_transforms_valid_se3": per_source[0]["all_node_transforms_valid_se3"] and per_source[4]["all_node_transforms_valid_se3"],
        "gripper_events_exact_both": per_source[0]["gripper_events_exact"] and per_source[4]["gripper_events_exact"],
        "raw_event_evidence_both": per_source[0]["raw_event_evidence"] and per_source[4]["raw_event_evidence"],
        "mode_dependencies_exact": per_source[0]["mode_dependency_exact"] and per_source[4]["mode_dependency_exact"],
        "combined_graphs_acyclic": per_source[0]["combined_graph_acyclic"] and per_source[4]["combined_graph_acyclic"],
        "thresholds_exact_both": per_source[0]["shared_thresholds_exact"] and per_source[4]["shared_thresholds_exact"],
        "dense_payload_absent_both": per_source[0]["no_dense_payload"] and per_source[4]["no_dense_payload"] and bank["dense_action_count"] == 0,
        "templates_distinguishable": graphs[0]["skill_parameter_fingerprint"] != graphs[4]["skill_parameter_fingerprint"] and bank["templates_distinguishable"] is True,
        "runtime_boundaries_zero": len(report["runtime_counters"]) == 11 and all(value == 0 for value in report["runtime_counters"].values()),
        "generator_critic_not_run": report["runtime_counters"]["generator_runs"] == report["runtime_counters"]["critic_runs"] == report["runtime_counters"]["candidate_branches"] == 0,
        "formal_route_exact": report["status"] == bank["status"] == PASS and report["templates_built"] == 2 and report["automatic_retry"] is False,
    }
    validation_status = "F4_A1C_INDEPENDENT_VALIDATION_PASS" if all(checks.values()) else "F4_A1C_INDEPENDENT_VALIDATION_FAIL"
    validation = {
        "schema_version": "c3g_f4_a1c_sparse_skill_bank_independent_validation_v1",
        "status": validation_status, "independent_implementation": True,
        "imports_builder": False, "checks": checks,
        "passed": sum(checks.values()), "total": len(checks),
        "failed_checks": [key for key, value in checks.items() if not value],
        "per_source_checks": {str(source): per_source[source] for source in (0, 4)},
    }
    dump(OUT / "F4_A1C_INDEPENDENT_VALIDATION.json", validation)
    if not all(checks.values()):
        return 1
    report["independent_validation"] = validation_status
    report["independent_validation_checks"] = f"{len(checks)}/{len(checks)}"
    dump(OUT / "F4_A1C_REPORT.json", report)
    (OUT / "F4_A1C_REPORT.md").write_text(
        f"# F4-A1c Sparse Skill Bank\n\nStatus: `{PASS}`\n\n"
        f"Independent validation: `{validation_status}` ({len(checks)}/{len(checks)}). "
        "Both graphs have exactly 6 geometry + 4 gripper nodes, valid object-frame targets, acyclic event dependencies and zero dense action payloads. Generator and Critic were not run.\n",
        encoding="utf-8",
    )
    nonmanifest = EXPECTED - {"F4_A1C_MANIFEST.json"}
    manifest = {
        "schema_version": "c3g_f4_a1c_sparse_skill_bank_manifest_v1", "status": PASS,
        "files_sha256": {name: h(OUT / name) for name in sorted(nonmanifest)},
        "expected_total_files_including_manifest": 9, "files_exact": True,
    }
    manifest["manifest_sha256"] = hj(manifest)
    dump(OUT / "F4_A1C_MANIFEST.json", manifest)
    final = load(OUT / "F4_A1C_MANIFEST.json")
    if {path.name for path in OUT.iterdir()} != EXPECTED or hj({k: v for k, v in final.items() if k != "manifest_sha256"}) != final["manifest_sha256"] or not all(h(OUT / p) == expected for p, expected in final["files_sha256"].items()):
        raise RuntimeError("A1c manifest closure failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
