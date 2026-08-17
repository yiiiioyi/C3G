import json
from pathlib import Path

from c3g.experiments.f4_a1c_sparse_skill_bank import (
    GEOMETRY_NAMES,
    GRIPPER_NAMES,
    graph_for_source,
    load,
    topological_order,
)


ROOT = Path(__file__).resolve().parents[1]
A1B = ROOT / "outputs/f4_a1b_threshold_calibration_attempt_4"


def graphs():
    landmarks = load(A1B / "source_event_landmarks.json")
    thresholds = load(A1B / "resolved_thresholds.json")["resolved_thresholds"]
    return {source: graph_for_source(ROOT, source, landmarks, thresholds) for source in (0, 4)}


def test_exact_sparse_node_inventory():
    for graph in graphs().values():
        assert tuple(node["kind"] for node in graph["geometry_nodes"]) == GEOMETRY_NAMES
        assert tuple(node["kind"] for node in graph["gripper_nodes"]) == GRIPPER_NAMES
        assert len(graph["geometry_nodes"]) == 6 and len(graph["gripper_nodes"]) == 4
        assert graph["stored_numeric_action_count"] == graph["stored_source_step_count"] == 0


def test_source_mode_edges_and_combined_dag():
    built = graphs()
    assert built[0]["coupling_edges"][0]["relation"] == "CONTACT_THEN_CLOSE"
    assert built[4]["coupling_edges"][0]["relation"] == "PRECLOSE_THEN_CONTACT"
    for graph in built.values():
        nodes = [node["id"] for node in graph["geometry_nodes"] + graph["gripper_nodes"]]
        edges = graph["geometry_edges"] + graph["gripper_edges"] + graph["coupling_edges"]
        assert topological_order(nodes, edges) == graph["topological_order"]


def test_graphs_are_object_centric_and_distinguishable_without_dense_payloads():
    built = graphs()
    assert built[0]["skill_parameter_fingerprint"] != built[4]["skill_parameter_fingerprint"]
    for graph in built.values():
        assert graph["object_frame"] == "bowl"
        assert graph["dense_action_storage"] is graph["dense_pose_trajectory_storage"] is False
        encoded = json.dumps(graph, sort_keys=True).lower()
        assert "executed_action_row_indices" not in encoded
        assert "event_aligned_object_frame_trajectory" not in encoded
        assert "action_sequence" not in encoded
