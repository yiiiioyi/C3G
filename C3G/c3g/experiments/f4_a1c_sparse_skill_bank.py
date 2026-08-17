"""Build two sparse event-factorized object-centric source skill graphs."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

import numpy as np


PASS = "F4_A1C_SPARSE_OBJECT_CENTRIC_SKILL_BANK_PASS"
OUT_NAME = "f4_a1c_sparse_object_centric_skill_bank"
SOURCES = (0, 4)
GEOMETRY_NAMES = ("pregrasp", "alignment", "contact", "stable_grasp", "initial_lift", "handoff")
GRIPPER_NAMES = ("close_onset", "closing", "hold", "release")
EXPECTED = {
    "graph_schema.json", "source_graph_row0.json", "source_graph_row4.json",
    "skill_bank_index.json", "F4_A1C_REPORT.json", "F4_A1C_REPORT.md",
    "F4_A1C_EXECUTION.log", "F4_A1C_INDEPENDENT_VALIDATION.json", "F4_A1C_MANIFEST.json",
}


def h(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hj(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def rows(root: Path, source: int) -> list[dict]:
    path = root / f"outputs/f4_a1a_raw_success_collection/rollouts/row-{source:02d}/repeat-0/step_object_rows.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def input_gate(root: Path) -> dict:
    execution = load(root / "F4_A1C_EXECUTION_PROTOCOL.json")
    for field in ("locked_input_sha256", "locked_source_sha256"):
        for relative, expected in execution[field].items():
            if h(root / relative) != expected:
                raise RuntimeError("F4_A1C_BLOCKED_INPUT_OR_SOURCE_DRIFT")
    a1b = load(root / "F4_A1B_COMPLETION.json")
    if a1b["status"] != "F4_A1B_THRESHOLD_CALIBRATION_PASS" or a1b["formal_threshold_count"] != 10:
        raise RuntimeError("F4_A1C_BLOCKED_A1B_NOT_COMPLETE")
    a1a_dir = root / "outputs/f4_a1a_raw_success_collection"
    a1a_manifest = load(a1a_dir / "F4_A1A_MANIFEST.json")
    if hj({k: v for k, v in a1a_manifest.items() if k != "manifest_sha256"}) != a1a_manifest["manifest_sha256"] or len(a1a_manifest["files_sha256"]) != 657:
        raise RuntimeError("F4_A1C_BLOCKED_A1A_MANIFEST_DRIFT")
    if not all(h(a1a_dir / p) == expected for p, expected in a1a_manifest["files_sha256"].items()):
        raise RuntimeError("F4_A1C_BLOCKED_A1A_MANIFEST_DRIFT")
    a1b_dir = root / "outputs/f4_a1b_threshold_calibration_attempt_4"
    a1b_manifest = load(a1b_dir / "F4_A1B_ATTEMPT_4_MANIFEST.json")
    if hj({k: v for k, v in a1b_manifest.items() if k != "manifest_sha256"}) != a1b_manifest["manifest_sha256"]:
        raise RuntimeError("F4_A1C_BLOCKED_A1B_MANIFEST_DRIFT")
    if not all(h(a1b_dir / p) == expected for p, expected in a1b_manifest["files_sha256"].items()):
        raise RuntimeError("F4_A1C_BLOCKED_A1B_MANIFEST_DRIFT")
    repeat = load(a1a_dir / "F4_A1A_REPEAT_COMPARISON.json")
    if not repeat["all_exact"]:
        raise RuntimeError("F4_A1C_BLOCKED_SOURCE_REPEAT_DRIFT")
    return {
        "A1a_manifest_file_sha256": h(a1a_dir / "F4_A1A_MANIFEST.json"),
        "A1a_manifest_canonical_sha256": a1a_manifest["manifest_sha256"],
        "A1a_files_exact": True,
        "A1a_repeat_identity_exact": True,
        "A1b_completion_sha256": h(root / "F4_A1B_COMPLETION.json"),
        "A1b_manifest_file_sha256": h(a1b_dir / "F4_A1B_ATTEMPT_4_MANIFEST.json"),
        "A1b_manifest_canonical_sha256": a1b_manifest["manifest_sha256"],
        "A1b_files_exact": True,
        "canonical_numerical_sources": 2,
        "noncanonical_numerical_rows_decoded": 0,
        "failure_parent_rows_read": 0,
    }


def at_timestep(source_rows: list[dict], timestep: int) -> dict:
    matches = [row for row in source_rows if row["environment_timestep"] == timestep]
    if len(matches) != 1:
        raise RuntimeError(f"non-unique source timestep {timestep}")
    return matches[0]


def topological_order(nodes: list[str], edges: list[dict]) -> list[str]:
    incoming = {node: 0 for node in nodes}
    outgoing = {node: [] for node in nodes}
    for edge in edges:
        outgoing[edge["from"]].append(edge["to"])
        incoming[edge["to"]] += 1
    ready = sorted(node for node, count in incoming.items() if count == 0)
    order = []
    while ready:
        node = ready.pop(0)
        order.append(node)
        for target in sorted(outgoing[node]):
            incoming[target] -= 1
            if incoming[target] == 0:
                ready.append(target)
                ready.sort()
    if len(order) != len(nodes):
        raise RuntimeError("F4_A1C_BLOCKED_CYCLIC_GRAPH")
    return order


def graph_for_source(root: Path, source: int, landmarks: dict, thresholds: dict) -> dict:
    source_rows = rows(root, source)
    info = landmarks["sources"][str(source)]
    lm = info["landmarks"]
    geometry_timesteps = {
        "pregrasp": lm["pregrasp"], "alignment": lm["alignment"], "contact": lm["contact"],
        "stable_grasp": lm["stable"], "initial_lift": lm["lift"], "handoff": lm["handoff"],
    }
    conditions = {
        "pregrasp": "valid_object_frame_pose AND no_object_contact",
        "alignment": "alignment_translation_rotation_axis_thresholds_satisfied",
        "contact": "first_object_attributed_eef_bowl_contact",
        "stable_grasp": "five_step_close_bilateral_contact_no_drop_window_complete",
        "initial_lift": "four_step_stable_lift_window_begins",
        "handoff": "complete_ten_step_stable_hold_lift_prefix_after_endpoint",
    }
    geometry_nodes = []
    for name in GEOMETRY_NAMES:
        row = at_timestep(source_rows, geometry_timesteps[name])
        transform = np.asarray(row["T_bowl_eef"], dtype=float)
        if transform.shape != (4, 4) or not np.isfinite(transform).all() or not row["all_registered_se3_valid"]:
            raise RuntimeError("F4_A1C_BLOCKED_INVALID_OBJECT_FRAME_TRANSFORM")
        geometry_nodes.append({
            "id": f"geometry/{name}", "kind": name,
            "environment_timestep": geometry_timesteps[name],
            "target_T_bowl_eef": transform.tolist(),
            "completion_event": conditions[name],
        })
    gripper_nodes = [
        {"id": "gripper/close_onset", "kind": "close_onset", "start_timestep": lm["close"], "end_timestep": lm["close"], "symbolic_state": "CLOSE_ONSET", "completion_event": "first_executed_close_onset"},
        {"id": "gripper/closing", "kind": "closing", "start_timestep": lm["close"], "end_timestep": lm["stable"], "symbolic_state": "CLOSING", "completion_event": "stable_grasp_event"},
        {"id": "gripper/hold", "kind": "hold", "start_timestep": lm["stable"], "end_timestep": lm["release"], "symbolic_state": "HOLD", "completion_event": "release_or_handoff_continuation"},
        {"id": "gripper/release", "kind": "release", "start_timestep": lm["release"], "end_timestep": lm["release"], "symbolic_state": "RELEASE_ONSET", "completion_event": "first_executed_release_onset"},
    ]
    geometry_edges = []
    for first, second in zip(GEOMETRY_NAMES, GEOMETRY_NAMES[1:]):
        duration = geometry_timesteps[second] - geometry_timesteps[first]
        geometry_edges.append({
            "from": f"geometry/{first}", "to": f"geometry/{second}",
            "channel": "geometry", "controller": "CLOSED_LOOP_SE3_TO_TARGET_NODE",
            "termination": conditions[second], "source_duration_steps": duration,
            "timeout_steps": duration + 5,
        })
    gripper_edges = [
        {"from": "gripper/close_onset", "to": "gripper/closing", "channel": "gripper", "transition": "BEGIN_CLOSING"},
        {"from": "gripper/closing", "to": "gripper/hold", "channel": "gripper", "transition": "STABLE_GRASP_TO_HOLD"},
        {"from": "gripper/hold", "to": "gripper/release", "channel": "gripper", "transition": "RELEASE_EVENT"},
    ]
    if info["mode"] == "OPEN_CONTACT_THEN_CLOSE":
        mode_edge = {"from": "geometry/contact", "to": "gripper/close_onset", "channel": "coupling", "relation": "CONTACT_THEN_CLOSE"}
    elif info["mode"] == "PRECLOSE_THEN_CONTACT":
        mode_edge = {"from": "gripper/close_onset", "to": "geometry/contact", "channel": "coupling", "relation": "PRECLOSE_THEN_CONTACT"}
    else:
        mode_edge = {"from": "geometry/contact", "to": "gripper/close_onset", "channel": "coupling", "relation": "SIMULTANEOUS"}
    coupling_edges = [
        mode_edge,
        {"from": "gripper/closing", "to": "geometry/stable_grasp", "channel": "coupling", "relation": "CLOSING_SUPPORTS_STABLE_GRASP"},
        {"from": "geometry/stable_grasp", "to": "gripper/hold", "channel": "coupling", "relation": "STABLE_GRASP_ENTERS_HOLD"},
        {"from": "gripper/hold", "to": "geometry/initial_lift", "channel": "coupling", "relation": "HOLD_REQUIRED_FOR_LIFT"},
        {"from": "geometry/handoff", "to": "gripper/release", "channel": "coupling", "relation": "RELEASE_NOT_BEFORE_HANDOFF"},
    ]
    all_edges = geometry_edges + gripper_edges + coupling_edges
    all_nodes = [node["id"] for node in geometry_nodes + gripper_nodes]
    order = topological_order(all_nodes, all_edges)
    parameter_payload = {
        "mode": info["mode"],
        "geometry": [{"kind": node["kind"], "timestep": node["environment_timestep"], "target": node["target_T_bowl_eef"]} for node in geometry_nodes],
        "gripper": [{"kind": node["kind"], "start": node["start_timestep"], "end": node["end_timestep"]} for node in gripper_nodes],
    }
    return {
        "schema_version": "c3g_f4_a1c_sparse_source_graph_v1",
        "template_id": f"source_template_row{source}", "source_row": source, "canonical_repeat": 0,
        "object_frame": "bowl", "mode": info["mode"],
        "geometry_nodes": geometry_nodes, "gripper_nodes": gripper_nodes,
        "geometry_edges": geometry_edges, "gripper_edges": gripper_edges, "coupling_edges": coupling_edges,
        "acyclic": True, "topological_order": order,
        "shared_thresholds": thresholds,
        "closed_loop_execution": True, "event_termination": True,
        "dense_action_storage": False, "dense_pose_trajectory_storage": False,
        "stored_numeric_action_count": 0, "stored_source_step_count": 0,
        "skill_parameter_fingerprint": hj(parameter_payload),
    }


def build(root: Path) -> None:
    final = root / "outputs" / OUT_NAME
    temporary = root / "outputs" / f".{OUT_NAME}.tmp"
    if final.exists() or temporary.exists():
        raise RuntimeError("fresh A1c output required; automatic retry forbidden")
    lock = input_gate(root)
    a1b_dir = root / "outputs/f4_a1b_threshold_calibration_attempt_4"
    landmarks = load(a1b_dir / "source_event_landmarks.json")
    thresholds = load(a1b_dir / "resolved_thresholds.json")["resolved_thresholds"]
    graphs = {source: graph_for_source(root, source, landmarks, thresholds) for source in SOURCES}
    if graphs[0]["skill_parameter_fingerprint"] == graphs[4]["skill_parameter_fingerprint"]:
        raise RuntimeError("F4_A1C_BLOCKED_TEMPLATES_NOT_DISTINGUISHABLE")
    temporary.mkdir(parents=True)
    try:
        schema = {
            "schema_version": "c3g_f4_a1c_sparse_graph_schema_v1",
            "geometry_nodes_exact": list(GEOMETRY_NAMES), "gripper_nodes_exact": list(GRIPPER_NAMES),
            "geometry_node_count": 6, "gripper_node_count": 4,
            "object_frame": "bowl", "matrix_payloads_per_graph": 6,
            "allowed_numeric_sequence": "six isolated 4x4 T_bowl_eef node targets only",
            "forbidden_fields": ["executed_action_row_indices", "event_aligned_object_frame_trajectory", "action_sequence", "dense_actions", "dense_pose_trajectory", "observation_sequence"],
        }
        dump(temporary / "graph_schema.json", schema)
        for source in SOURCES:
            dump(temporary / f"source_graph_row{source}.json", graphs[source])
        bank = {
            "schema_version": "c3g_f4_a1c_sparse_skill_bank_index_v1", "status": PASS,
            "templates": [
                {"template_id": graphs[s]["template_id"], "source_row": s, "graph_file": f"source_graph_row{s}.json", "mode": graphs[s]["mode"], "skill_parameter_fingerprint": graphs[s]["skill_parameter_fingerprint"]}
                for s in SOURCES
            ],
            "template_count": 2, "valid_templates": "2/2", "geometry_nodes_per_template": 6,
            "gripper_nodes_per_template": 4, "total_sparse_nodes": 20,
            "modes_covered": sorted({graphs[s]["mode"] for s in SOURCES}),
            "templates_distinguishable": True, "all_graphs_acyclic": True,
            "dense_action_count": 0, "generator_ready_awaiting_authorization": True,
            "bank_fingerprint": hj([graphs[s]["skill_parameter_fingerprint"] for s in SOURCES]),
        }
        dump(temporary / "skill_bank_index.json", bank)
        counters = {
            "simulator_resets": 0, "env_steps": 0, "provider_requests": 0,
            "failure_parent_rows_read": 0, "candidate_branches": 0, "generator_runs": 0,
            "critic_runs": 0, "rescue_outcomes_read": 0, "noncanonical_numerical_rows_decoded": 0,
            "stored_numeric_actions": 0, "stored_source_steps": 0,
        }
        report = {
            "schema_version": "c3g_f4_a1c_sparse_skill_bank_report_v1", "status": PASS,
            "task_id": "F4-A1c sparse object-centric skill-bank build", "input_lock": lock,
            "templates_built": 2, "valid_templates": "2/2", "source_rows": [0, 4],
            "geometry_nodes_per_template": 6, "gripper_nodes_per_template": 4,
            "total_sparse_nodes": 20, "combined_graphs_acyclic": True,
            "dense_action_storage": False, "templates_distinguishable": True,
            "runtime_counters": counters, "automatic_retry": False,
            "independent_validation": "PENDING_SEPARATE_VALIDATOR",
            "next": "TASK5_GENERATOR_GO_NO_GO_AWAITING_AUTHORIZATION",
        }
        dump(temporary / "F4_A1C_REPORT.json", report)
        (temporary / "F4_A1C_REPORT.md").write_text(
            f"# F4-A1c Sparse Skill Bank\n\nStatus: `{PASS}`\n\n"
            "Two source graphs contain exactly six object-centric geometry nodes and four independent gripper nodes each. No dense actions or pose trajectories are stored. Generator and Critic were not run.\n",
            encoding="utf-8",
        )
        (temporary / "F4_A1C_EXECUTION.log").write_text(
            "status=" + PASS + "\n" + "\n".join(f"{key}={value}" for key, value in sorted(counters.items())) + "\nautomatic_retry=0\n",
            encoding="utf-8",
        )
        expected_builder = EXPECTED - {"F4_A1C_INDEPENDENT_VALIDATION.json", "F4_A1C_MANIFEST.json"}
        if {path.name for path in temporary.iterdir()} != expected_builder:
            raise RuntimeError("A1c builder artifact set mismatch")
        os.replace(temporary, final)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[2])
