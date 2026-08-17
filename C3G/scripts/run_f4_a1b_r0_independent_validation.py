#!/usr/bin/env python3
"""Independent F4-A1b-R0 validator; never imports the protocol builder."""

from __future__ import annotations

import ast
import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f4_a1b_r0_protocol_completion"
OSC = Path("/home/yixiuhong/.conda/envs/pi0lerobot/lib/python3.10/site-packages/robosuite/controllers/config/osc_pose.json")
EXPECTED_OUTPUTS = {
    "authoritative_gap_inventory.json", "resolved_gap_definitions.json",
    "event_tie_break_contract.json", "stage_boundary_contract.json",
    "alignment_formula_contract.json", "relative_transform_jitter_contract.json",
    "stable_lift_contract.json", "workspace_connector_contract.json",
    "skill_budget_dependency_graph.json", "F4_A1B_R0_REPORT.json",
    "F4_A1B_R0_REPORT.md", "F4_A1B_R0_INDEPENDENT_VALIDATION.json",
    "F4_A1B_R0_MANIFEST.json", "F4_A1B_R0_EXECUTION.log",
}
HISTORICAL = {
    "F4_A1B_PROTOCOL_INCOMPLETE.json": "c40e3cef79e033568039baef23d3d8cb815def981dac226a6e55ffc2ef9e3678",
    "F4_A1B_BLOCKED_RESULT.json": "a910ddd8c722dc3490d9689aa3b385bd4b049a40c77173010646b1765894799c",
    "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json": "2744d7b053b9af3e7a1ccba8bc3d1f900fef92b2e625f37212aeadefcad9102e",
    "outputs/f4_a1b_threshold_calibration/F4_A1B_REPORT.json": "cb4636b110105ec9696989e485d07324656dbd7d7dc4f8176f59d3cb9c0684d9",
    "outputs/f4_a1b_threshold_calibration/F4_A1B_INDEPENDENT_VALIDATION.json": "7450a6dfcff77fb541f1d2b0795c4bdc6664d77419bcfd9079289f74d3162491",
    "outputs/f4_a1b_threshold_calibration/F4_A1B_MANIFEST.json": "58e911612693f045ee30aefa3d2febaa1f55f84abfc93a6654c00431f6911fb7",
}
REQUIRED_GAP_FIELDS = {
    "gap_id", "original_missing_definition", "resolved_semantic_definition",
    "deterministic_formula", "authority_source", "required_input_fields", "units",
    "edge_case_behavior", "failure_state", "test_cases",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def is_nonempty(value) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def acyclic(nodes: list[str], edges: list[list[str]]) -> bool:
    if len(nodes) != len(set(nodes)) or any(len(e) != 2 for e in edges):
        return False
    node_set = set(nodes)
    if any(a not in node_set or b not in node_set for a, b in edges):
        return False
    indegree = {n: 0 for n in nodes}
    adjacency = {n: [] for n in nodes}
    for a, b in edges:
        adjacency[a].append(b)
        indegree[b] += 1
    queue = [n for n in nodes if indegree[n] == 0]
    seen = 0
    while queue:
        node = queue.pop()
        seen += 1
        for nxt in adjacency[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    return seen == len(nodes)


def main() -> int:
    preclose_expected = EXPECTED_OUTPUTS - {"F4_A1B_R0_INDEPENDENT_VALIDATION.json", "F4_A1B_R0_MANIFEST.json"}
    present_preclose = {p.name for p in OUT.iterdir() if p.is_file()}
    if present_preclose != preclose_expected:
        raise RuntimeError(f"validator requires exact fresh builder publication: {sorted(present_preclose)}")

    incomplete = load(ROOT / "F4_A1B_PROTOCOL_INCOMPLETE.json")
    inventory = load(OUT / "authoritative_gap_inventory.json")
    definitions = load(OUT / "resolved_gap_definitions.json")
    completion = load(ROOT / "protocols/F4_A1B_R0_DETERMINISTIC_DEFINITION_COMPLETION.json")
    v2 = load(ROOT / "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL_V2.json")
    old_protocol = load(ROOT / "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json")
    a1a_manifest = load(ROOT / "outputs/f4_a1a_raw_success_collection/F4_A1A_MANIFEST.json")
    report = load(OUT / "F4_A1B_R0_REPORT.json")
    tie = load(OUT / "event_tie_break_contract.json")
    stages = load(OUT / "stage_boundary_contract.json")
    alignment = load(OUT / "alignment_formula_contract.json")
    jitter = load(OUT / "relative_transform_jitter_contract.json")
    stable = load(OUT / "stable_lift_contract.json")
    workspace = load(OUT / "workspace_connector_contract.json")
    dag = load(OUT / "skill_budget_dependency_graph.json")
    osc = load(OSC)
    builder_path = ROOT / "c3g/experiments/f4_a1b_r0_protocol_completion.py"
    builder_text = builder_path.read_text(encoding="utf-8")
    builder_ast = ast.parse(builder_text)

    old_gaps = incomplete["incomplete_definitions"]
    expected_ids = [f"F4-A1B-GAP-{i:02d}" for i in range(1, 17)]
    inventory_originals = [{k: v for k, v in item.items() if k != "gap_id"} for item in inventory["items"]]
    q_t = (osc["output_max"][0] - osc["output_min"][0]) / (osc["input_max"] - osc["input_min"])
    q_r = (osc["output_max"][3] - osc["output_min"][3]) / (osc["input_max"] - osc["input_min"])
    expected_priority = ["drop_slip", "terminal", "release", "stable_lift_endpoint", "initial_lift", "stable_grasp", "contact", "close_onset", "pregrasp", "alignment"]
    expected_endpoint_keys = {"A_vertical_stagnation", "B_transport_onset", "C_terminal_success", "D_release_open", "E_drop_slip"}
    expected_stage_keys = {"S0_MOVE_TO_PREGRASP", "S1_ALIGN_WITH_BOWL", "S2_DESCEND_TO_CONTACT", "S3_CLOSE_AND_HOLD", "S4_VERIFY_GRASP", "S5_INITIAL_LIFT"}
    expected_edges = {
        ("raw_event_landmarks", "S0_S5_boundaries"),
        ("S0_S5_boundaries", "source_stage_durations"),
        ("source_stage_durations", "maximum_per_stage_durations"),
        ("workspace_bounds", "workspace_diagonal"),
        ("workspace_diagonal", "translation_connector_steps"),
        ("maximum_connector_translation_increment", "translation_connector_steps"),
        ("maximum_connector_rotation_increment", "rotation_connector_steps"),
        ("translation_connector_steps", "connector_steps"),
        ("rotation_connector_steps", "connector_steps"),
        ("connector_steps", "corrective_skill_steps"),
        ("maximum_per_stage_durations", "corrective_skill_steps"),
        ("corrective_skill_steps", "required_remaining_horizon"),
        ("r0_skill_safety_margin", "required_remaining_horizon"),
        ("pi05_continuation_reserve", "required_remaining_horizon"),
    }
    imports = {alias.name.split(".")[0] for node in ast.walk(builder_ast) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
    forbidden_data_markers = ["source_event_landmark_rows", "STEP_OBJECT_ROWS", ".npz", "rollouts/", "raw_steps.jsonl", "resolved_thresholds.json"]

    checks = {
        "authority_gap_inventory_count_16": len(old_gaps) == 16 and incomplete["incomplete_definition_count"] == 16,
        "authority_gap_inventory_sha_exact": digest(ROOT / "F4_A1B_PROTOCOL_INCOMPLETE.json") == HISTORICAL["F4_A1B_PROTOCOL_INCOMPLETE.json"],
        "derived_gap_ids_exact_and_explained": inventory["count"] == 16 and [x["gap_id"] for x in inventory["items"]] == expected_ids and "1-based" in inventory["gap_id_derivation"],
        "inventory_preserves_originals_one_to_one": inventory_originals == old_gaps,
        "resolved_gap_count_exact": len(definitions) == 16 and report["resolved_gap_count"] == 16 and report["unresolved_gap_count"] == 0 and report["extra_invented_gap_replacement_count"] == 0,
        "resolved_gap_ids_exact": [x["gap_id"] for x in definitions] == expected_ids,
        "resolved_gaps_preserve_originals_one_to_one": [x["original_missing_definition"] for x in definitions] == old_gaps,
        "resolved_gap_schema_and_content_complete": all(set(x) == REQUIRED_GAP_FIELDS and all(is_nonempty(x[k]) for k in REQUIRED_GAP_FIELDS) for x in definitions),
        "protocol_and_artifact_definitions_identical": completion["resolved_gap_definitions"] == definitions == v2["resolved_gap_definitions"],
        "action_quanta_independently_derived": math.isclose(q_t, 0.05) and math.isclose(q_r, 0.5) and completion["action_quanta"]["translation_m"] == q_t and completion["action_quanta"]["rotation_rad"] == q_r,
        "controller_authority_hashes_exact": digest(OSC) == old_protocol["authority_files"]["osc_pose_config"]["sha256"] and digest(ROOT / "c3g/action/adapter.py") == old_protocol["authority_files"]["c3g_action_contract"]["sha256"] and digest(Path(old_protocol["authority_files"]["robosuite_controller_scaling"]["path"])) == old_protocol["authority_files"]["robosuite_controller_scaling"]["sha256"],
        "a1a_manifest_inventory_only_exact": digest(ROOT / "outputs/f4_a1a_raw_success_collection/F4_A1A_MANIFEST.json") == "9e074663e2aa7a9ad31353c96a7fa1930984e7a8aa703b2466facdcbe1dacbc0" and len(a1a_manifest["files_sha256"]) == 657 and completion["authority_audit"]["a1a_manifest_inventory_only"]["registered_file_count"] == 657 and completion["authority_audit"]["a1a_manifest_inventory_only"]["numerical_member_opened"] is False,
        "handoff_boundary_unique_and_prefix_complete": stable["handoff"].startswith("first policy decision boundary") and completion["execution_prefix_steps"] == 10 and all(token in stable["handoff"] for token in ["stable grasp", "no bowl-ramekin contact", "stable initial-lift", "no drop/slip", "close/hold", "all 10"]),
        "alignment_anchor_and_vertical_formula_unique": alignment["anchor"].startswith("last open-gripper") and alignment["argmin_tie_break"] == "latest timestep" and alignment["alignment_vertical_threshold"] == f"max(source_vertical_error_m)+translation_action_quantum({q_t} m)",
        "approach_axis_so3_formula_unique": "minimum SO(3) rotation" in alignment["approach_axis_error_semantics"] and alignment["approach_axis_error_rad"].startswith("acos(clip(dot(") and alignment["approach_axis_threshold"] == f"max(source_axis_error_rad)+rotation_action_quantum({q_r} rad)",
        "relative_transform_jitter_reference_unique": jitter["reference"] == "T_eef_bowl at the first stable-grasp timestep" and jitter["translation_jitter_m"] == "norm(t_current-t_reference)" and "trace(R_reference.T @ R_current)" in jitter["rotation_jitter_rad"] and jitter["channels_separate"] is True,
        "stable_grasp_interval_selection_unique": stable["stable_grasp"].startswith("earliest fifth consecutive executed step") and "later provisional stable runs are not pooled" in jitter["interval"],
        "stable_lift_endpoint_A_to_E_exact": set(stable["endpoint_candidates"]) == expected_endpoint_keys and stable["endpoint"].startswith("minimum candidate timestep") and tie["stable_lift_A_to_E_tie_break"] == ["E_drop_slip", "C_terminal_success", "D_release_open", "A_vertical_stagnation", "B_transport_onset"],
        "stable_lift_endpoint_non_circular": "drop_slip_raw_signals" in stable["endpoint_candidates"]["E_drop_slip"] and "never feeds back" in stable["anti_cycle_rule"],
        "minimum_lift_progress_formula_exact": stable["minimum_lift_progress_m"] == f"min(source_lift_progress_m)-{q_t}" and stable["source_lift_progress_m"] == "bowl_z[endpoint]-bowl_z[initial_lift_onset]",
        "handoff_clearance_formula_exact": stable["handoff_clearance_m"] == f"min(source_handoff_clearance_m)-{q_t}" and stable["source_handoff_clearance_m"] == "bowl_z[endpoint]-ramekin_z[endpoint]",
        "workspace_authority_audit_and_fallback_exact": osc["position_limits"] is None and workspace["authority_audit"]["authoritative_hard_workspace_present"] is False and workspace["authority_audit"]["selected_resolution_mode"] == "successful-source AABB expanded by one translation action quantum" and workspace["fallback_label"] == "DEVELOPMENT_TEACHER_WORKSPACE_ONLY" and workspace["claim_exclusion"] == "NOT A ROBOT_GLOBAL_WORKSPACE CLAIM",
        "connector_translation_formula_unique": workspace["maximum_connector_translation_increment"] == "min(controller_translation_increment_limit,maximum demonstrated per-step translation norm across both canonical sources)" and workspace["controller_translation_increment_limit_m"] == q_t,
        "connector_rotation_formula_unique_so3": workspace["maximum_connector_rotation_increment"] == "min(controller_rotation_increment_limit,maximum demonstrated per-step SO(3) geodesic increment across both canonical sources)" and workspace["controller_rotation_increment_limit_rad"] == q_r and workspace["quaternion_element_difference_forbidden"] is True,
        "stage_boundaries_S0_through_S5_exact": expected_stage_keys.issubset(stages) and stages["S3_CLOSE_AND_HOLD"]["start"].startswith("min(first executed gripper-close onset") and stages["S4_VERIFY_GRASP"]["zero_duration_allowed"] is True and stages["S5_INITIAL_LIFT"]["end"] == "unique handoff-eligible decision boundary",
        "stage_monotonic_invariants_exact": stages["monotonic_invariants"] == ["S0.start<=S0.end", "S0.end<=S1.end", "S1.end<=S2.end", "S2.end<=S3.end", "S3.end<=S4.end", "S4.end<=S5.end"],
        "global_event_tie_break_exact": tie["global_priority_high_to_low"] == expected_priority and tie["same_timestep_rule"].startswith("retain every event") and "zero-duration" in tie["same_timestep_rule"],
        "maximum_stage_and_segment_duration_exact": v2["skill_budget_contract"]["maximum_per_stage_duration"].startswith("max(duration") and v2["skill_budget_contract"]["maximum_segment_duration"] == "maximum_per_stage_duration[segment]+5",
        "connector_upper_bound_formula_exact": v2["skill_budget_contract"]["translation_connector_steps"] == "ceil(workspace_diagonal/maximum_connector_translation_increment)" and v2["skill_budget_contract"]["rotation_connector_steps"] == "ceil(pi/maximum_connector_rotation_increment)" and v2["skill_budget_contract"]["connector_steps"] == "max(translation_connector_steps,rotation_connector_steps)",
        "corrective_and_remaining_horizon_formula_exact": v2["skill_budget_contract"]["corrective_skill_steps"] == "connector_steps+sum(maximum_per_stage_duration[S1:S5])" and v2["skill_budget_contract"]["required_remaining_horizon"] == "corrective_skill_steps+20+100",
        "r0_safety_margin_authority_present": old_protocol["skill_budget_algorithm"]["corrective_skill_budget"].endswith("+ 20 actions") and v2["skill_budget_contract"]["skill_safety_margin_actions"] == 20 and completion["authority_audit"]["r0_skill_budget_authority"]["derived_skill_safety_margin_actions"] == 20,
        "continuation_reserve_authority_present": old_protocol["skill_budget_algorithm"]["pi05_continuation_reserve_actions"] == 100 and v2["skill_budget_contract"]["pi05_continuation_reserve_actions"] == 100,
        "dependency_dag_edges_exact_and_acyclic": {tuple(e) for e in dag["edges"]} == expected_edges and acyclic(dag["nodes"], dag["edges"]),
        "forbidden_dependency_edges_absent": all(edge not in dag["edges"] for edge in dag["forbidden_edges"]),
        "builder_has_no_trajectory_or_runtime_import": not ({"numpy", "robosuite", "libero"} & imports) and not any(marker in builder_text for marker in forbidden_data_markers),
        "no_A1a_numerical_trajectory_read": report["runtime_counters"]["a1a_numerical_trajectory_rows_read"] == 0 and report["access_contract"]["a1a_numerical_member_opened"] is False and report["access_contract"]["trajectory_loader_present"] is False,
        "no_threshold_calculated": report["runtime_counters"]["threshold_calculated"] == 0 and report["access_contract"]["calibration_threshold_evaluator_invoked"] is False and "resolved_thresholds.json" not in present_preclose,
        "all_forbidden_runtime_counters_zero": all(v == 0 for v in report["runtime_counters"].values()),
        "historical_blocked_state_preserved": report["historical_blocked_state_preserved"] == {"status": "F4_A1B_BLOCKED_PROTOCOL_INCOMPLETE", "sources_calibrated": "0/2", "resolved_thresholds": 0, "simulator_provider_candidate_f4_a2_critic": 0},
        "old_blocked_evidence_hashes_exact": all(digest(ROOT / path) == expected for path, expected in HISTORICAL.items()) and report["preserved_evidence_sha256"] == HISTORICAL,
        "old_protocol_disposition_exact": completion["old_protocol_disposition"] == ["PRESERVED", "NOT_EXECUTED_FOR_CALIBRATION", "SUPERSEDED_AFTER_PROTOCOL_INCOMPLETE_GATE"],
        "protocol_versions_and_status_exact": completion["status"] == "F4_A1B_R0_DETERMINISTIC_DEFINITION_COMPLETION_PASS" and v2["protocol_state"] == "DEFINITION_COMPLETE_CALIBRATION_NOT_RUN" and report["next"] == "F4_A1B_CALIBRATION_ATTEMPT_2_AUTHORIZED_NOT_RUN",
        "fresh_builder_output_files_exact": present_preclose == preclose_expected,
        "report_waited_for_independent_validator": report["independent_validation"] == "PENDING_SEPARATE_VALIDATOR",
    }

    status = "F4_A1B_R0_INDEPENDENT_VALIDATION_PASS" if all(checks.values()) else "F4_A1B_R0_INDEPENDENT_VALIDATION_FAIL"
    validation = {
        "schema_version": "c3g_f4_a1b_r0_independent_validation_v2",
        "independent_implementation": True,
        "imports_builder_aggregation": False,
        "checks": checks,
        "passed": sum(checks.values()), "total": len(checks),
        "failed_checks": [name for name, passed in checks.items() if not passed],
        "post_write_manifest_audit_required": True,
        "status": status,
    }
    if not all(checks.values()):
        dump(OUT / "F4_A1B_R0_INDEPENDENT_VALIDATION.json", validation)
        return 1

    report["independent_validation"] = "F4_A1B_R0_INDEPENDENT_VALIDATION_PASS"
    report["independent_validation_checks"] = f"{len(checks)}/{len(checks)}"
    dump(OUT / "F4_A1B_R0_REPORT.json", report)
    (OUT / "F4_A1B_R0_REPORT.md").write_text(
        "# F4-A1b-R0 report\n\n"
        "`F4_A1B_R0_DETERMINISTIC_DEFINITION_COMPLETION_PASS`\n\n"
        f"16/16 authority gaps resolved and independently validated ({len(checks)}/{len(checks)} checks). "
        "No threshold was calculated and no A1a numerical trajectory row was read. "
        "Historical blocked state remains 0/2 sources and 0 thresholds.\n\n"
        "Next: `F4_A1B_CALIBRATION_ATTEMPT_2_AUTHORIZED_NOT_RUN`.\n",
        encoding="utf-8",
    )
    dump(OUT / "F4_A1B_R0_INDEPENDENT_VALIDATION.json", validation)

    expected_nonmanifest = EXPECTED_OUTPUTS - {"F4_A1B_R0_MANIFEST.json"}
    actual_nonmanifest = {p.name for p in OUT.iterdir() if p.is_file()}
    if actual_nonmanifest != expected_nonmanifest:
        raise RuntimeError("post-validation non-manifest file set is not exact")
    files = sorted((OUT / name) for name in expected_nonmanifest)
    payload = {
        "schema_version": "c3g_f4_a1b_r0_manifest_v2",
        "files": [{"path": p.name, "sha256": digest(p), "bytes": p.stat().st_size} for p in files],
        "registered_file_count": len(files),
        "expected_total_output_files_including_manifest": len(EXPECTED_OUTPUTS),
        "files_exact": True,
        "canonical": True,
        "external_protocols": {
            "protocols/F4_A1B_R0_DETERMINISTIC_DEFINITION_COMPLETION.json": digest(ROOT / "protocols/F4_A1B_R0_DETERMINISTIC_DEFINITION_COMPLETION.json"),
            "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL_V2.json": digest(ROOT / "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL_V2.json"),
        },
    }
    canonical_payload = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["canonical_payload_sha256"] = hashlib.sha256(canonical_payload).hexdigest()
    dump(OUT / "F4_A1B_R0_MANIFEST.json", payload)

    final_names = {p.name for p in OUT.iterdir() if p.is_file()}
    registered = {item["path"]: item["sha256"] for item in load(OUT / "F4_A1B_R0_MANIFEST.json")["files"]}
    post_write_ok = final_names == EXPECTED_OUTPUTS and set(registered) == expected_nonmanifest and all(digest(OUT / name) == value for name, value in registered.items())
    if not post_write_ok:
        raise RuntimeError("post-write manifest audit failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
