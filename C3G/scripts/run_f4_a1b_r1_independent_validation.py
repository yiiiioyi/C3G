#!/usr/bin/env python3
"""Independent R1 validator; intentionally does not import the protocol builder."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f4_a1b_r1_event_factorized_protocol"
PASS = "F4_A1B_R1_EVENT_FACTORIZED_PROTOCOL_PASS"
NEXT = "F4_A1B_CALIBRATION_ATTEMPT_3_AUTHORIZED_NOT_RUN"
EXPECTED = {"attempt_2_blocker_lock.json", "event_driven_pregrasp_contract.json", "geometry_stage_contract.json", "gripper_phase_contract.json", "skill_mode_registry.json", "shared_vs_mode_specific_contract.json", "event_tie_break_contract.json", "old_to_new_stage_mapping.json", "dependency_graph.json", "attempt_3_protocol_readiness.json", "F4_A1B_R1_REPORT.json", "F4_A1B_R1_REPORT.md", "F4_A1B_R1_INDEPENDENT_VALIDATION.json", "F4_A1B_R1_MANIFEST.json", "F4_A1B_R1_EXECUTION.log"}
HISTORICAL = {"F4_A1B_ATTEMPT_2_REPORT.json": "40644734da5060385fc9e4136414404343d02959a8d9e2f196d6defda57d336f", "F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION.json": "56819eadc0cc0577004ca5969cc76752cd05c8b4f0e509dad3832a053074d0c8", "F4_A1B_ATTEMPT_2_MANIFEST.json": "5a8e6b4d164e00305022264450c419a2f4f326ae34a86bb3713108b641350be8"}


def h(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def hj(value): return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
def load(path): return json.loads(Path(path).read_text(encoding="utf-8"))
def dump(path, value): Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def acyclic(nodes, edges):
    indegree = {node: 0 for node in nodes}; adjacency = {node: [] for node in nodes}
    for left, right in edges:
        if left not in indegree or right not in indegree: return False
        adjacency[left].append(right); indegree[right] += 1
    queue = [node for node, degree in indegree.items() if degree == 0]; seen = 0
    while queue:
        node = queue.pop(); seen += 1
        for nxt in adjacency[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0: queue.append(nxt)
    return seen == len(nodes)


def main():
    preclose = EXPECTED - {"F4_A1B_R1_INDEPENDENT_VALIDATION.json", "F4_A1B_R1_MANIFEST.json"}
    if {p.name for p in OUT.iterdir() if p.is_file()} != preclose: raise RuntimeError("fresh R1 builder output required")
    blocker = load(OUT / "attempt_2_blocker_lock.json"); pregrasp = load(OUT / "event_driven_pregrasp_contract.json")
    geometry = load(OUT / "geometry_stage_contract.json"); gripper = load(OUT / "gripper_phase_contract.json")
    modes = load(OUT / "skill_mode_registry.json"); shared = load(OUT / "shared_vs_mode_specific_contract.json")
    tie = load(OUT / "event_tie_break_contract.json"); mapping = load(OUT / "old_to_new_stage_mapping.json")
    dag = load(OUT / "dependency_graph.json"); readiness = load(OUT / "attempt_3_protocol_readiness.json")
    report = load(OUT / "F4_A1B_R1_REPORT.json")
    p2 = ROOT / "outputs/f4_a1b_threshold_calibration_attempt_2"; m2 = load(p2 / "F4_A1B_ATTEMPT_2_MANIFEST.json")
    resolved2 = load(p2 / "resolved_thresholds.json")
    a1a = load(ROOT / "F4_A1A_COMPLETION.json"); am = load(ROOT / "outputs/f4_a1a_raw_success_collection/F4_A1A_MANIFEST.json")
    execution = load(ROOT / "F4_A1B_R1_EXECUTION_PROTOCOL.json")
    builder = (ROOT / "c3g/experiments/f4_a1b_r1_protocol.py").read_text(encoding="utf-8"); tree = ast.parse(builder)
    imports = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
    protocols = [load(ROOT / "protocols/F4_A1B_R1_EVENT_FACTORIZED_PROTOCOL.json"), load(ROOT / "protocols/F4_A1B_CALIBRATION_ATTEMPT_3_PROTOCOL.json")]
    expected_modes = {"OPEN_CONTACT_THEN_CLOSE", "PRECLOSE_THEN_CONTACT", "SIMULTANEOUS_CLOSE_CONTACT"}
    expected_shared = ["SE(3) convention", "object-attributed contact definition", "stable grasp definition", "stable lift definition", "drop/slip definition", "workspace bounds", "path continuity limits", "handoff condition", "success definition"]
    expected_specific = ["close onset relative to contact", "pregrasp-to-contact duration", "closing duration", "hold duration", "source trajectory", "source-specific pregrasp/contact/grasp/lift anchors"]
    expected_priority = ["terminal/drop-slip", "release", "handoff", "stable lift", "initial lift", "stable grasp", "first contact", "first close onset", "pregrasp"]
    expected_old = {"S0_MOVE_TO_PREGRASP", "S1_ALIGN_WITH_BOWL", "S2_DESCEND_TO_CONTACT", "S3_CLOSE_AND_HOLD", "S4_VERIFY_GRASP", "S5_INITIAL_LIFT", "S6_HANDOFF_TO_PI05"}
    checks = {
        "Attempt2_historical_files_exact": all(h(p2 / name) == digest for name, digest in HISTORICAL.items()),
        "execution_locked_historical_hashes_exact": all(h(ROOT / path) == digest for path, digest in execution["locked_historical_sha256"].items()),
        "execution_locked_source_hashes_exact": all(h(ROOT / path) == digest for path, digest in execution["locked_source_sha256"].items()),
        "Attempt2_manifest_canonical_and_files_exact": hj({k:v for k,v in m2.items() if k != "manifest_sha256"}) == m2["manifest_sha256"] == "92736cb23a60669ca4476737fda96e9f4c3f6a55fe3817e73a080fe1a7b58835" and len(m2["files_sha256"]) == 18 and all(h(p2 / p) == x for p,x in m2["files_sha256"].items()),
        "Attempt2_blocker_and_empty_thresholds_preserved": blocker["attempt_2_status"] == "F4_A1B_BLOCKED_SOURCE_SKILL_EVENT_UNRESOLVED" and blocker["resolved_thresholds"] == resolved2["resolved_thresholds"] == {} and blocker["thresholds_calculated"] == resolved2["resolved_threshold_count"] == 0,
        "registered_blocker_facts_exact": blocker["registered_blocker_facts_only"] == {"row4_first_contact":46,"row4_first_close_command":36,"old_fixed_window":[36,45],"legal_open_command_candidates":0,"nearest_open_no_contact":35},
        "A1a_metadata_preserved": a1a["completed_rollouts"] == a1a["terminal_successes"] == 6 and a1a["row_0_repeat_exact"] and a1a["row_4_repeat_exact"] and a1a["step_rows"] == a1a["valid_se3_rows"] == 1194 and len(am["files_sha256"]) == 657 and h(ROOT / "outputs/f4_a1a_raw_success_collection/F4_A1A_MANIFEST.json") == "9e074663e2aa7a9ad31353c96a7fa1930984e7a8aa703b2466facdcbe1dacbc0" and hj({k:v for k,v in am.items() if k != "manifest_sha256"}) == am["manifest_sha256"],
        "builder_has_no_numerical_trajectory_reader": ".jsonl" not in builder and "step_object" not in builder and "numpy" not in imports and "np" not in imports,
        "runtime_boundaries_all_zero": all(value == 0 for value in report["runtime_counters"].values()),
        "fixed_lookback_removed": pregrasp["fixed_N_step_lookback_authoritative"] is False and "restore fixed lookback" in pregrasp["forbidden"],
        "open_command_not_required": pregrasp["removed_required_conditions"] == ["gripper command = open"] and pregrasp["gripper_state_role"] == "LABEL_ONLY_NOT_ELIGIBILITY",
        "search_end_formula_unique": pregrasp["search_end_formula"] == "min(first_close_onset,first_contact)-1 environment step" and pregrasp["registered_example_only_not_numerically_revalidated"]["expected_pregrasp_search_end"] == 35,
        "preclosed_and_simultaneous_edges_frozen": pregrasp["close_contact_simultaneous"] == "pregrasp_search_end=event_timestep-1" and pregrasp["preclosed_at_trajectory_start"]["required_label"] == "PRE-CLOSED-AT-TRAJECTORY-START",
        "workspace_rule_non_circular": "must never relocate" in pregrasp["workspace_rule"]["non_feedback"] and dag["non_feedback_workspace_resolution"] is True and ["pregrasp_workspace_validation","geometric_pregrasp_candidate"] in dag["forbidden_edges"],
        "geometry_channel_G0_G5_exact": [x["stage"].split("_",1)[0] for x in geometry["stages"]] == [f"G{i}" for i in range(6)] and geometry["G2_completion_required_before_H1"] is False,
        "gripper_channel_H0_H4_exact": [x["phase"].split("_",1)[0] for x in gripper["phases"]] == [f"H{i}" for i in range(5)] and gripper["shared_timeline_with_geometry_channel"] is True,
        "geometry_gripper_overlap_explicit": geometry["overlap_with_gripper_phases_allowed"] is True and any("G2 may overlap H1/H2" == x for x in gripper["relations"]),
        "three_skill_modes_registered_exact": {x["mode_id"] for x in modes["modes"]} == expected_modes and modes["complete_and_mutually_exclusive_when_both_events_unique"] is True,
        "simultaneous_classifier_unique": modes["classification_order"][0] == "equality first" and tie["same_timestep_close_contact_mode"] == "SIMULTANEOUS_CLOSE_CONTACT",
        "shared_fields_exact": shared["shared_exact"] == expected_shared,
        "mode_specific_fields_exact": shared["mode_specific_allowed_exact"] == expected_specific,
        "mode_specific_safety_overrides_forbidden": shared["mode_specific_forbidden_exact"] == ["success definition", "stable grasp definition", "lift completion definition", "safety limit", "drop/slip definition"],
        "event_tie_break_exact": tie["priority_high_to_low"] == expected_priority and tie["scope"].startswith("record ordering only") and tie["mode_classification_uses_true_timesteps"] is True,
        "old_to_new_mapping_complete": {x["old"] for x in mapping["mapping"]} == expected_old and mapping["complete"] is True and len(mapping["mapping"]) == 7,
        "old_contract_disposition_exact": mapping["old_contract_disposition"] == ["SUPERSEDED_FOR_SKILL_EXTRACTION", "PRESERVED_FOR_HISTORY", "NOT_USED_BY_ATTEMPT_3"] and blocker["old_attempt_2_protocol_disposition"] == ["PRESERVED", "BLOCKED_ON_ROW4_PREGRASP", "SUPERSEDED_FOR_ATTEMPT_3"],
        "dependency_DAG_acyclic_independent": dag["acyclic"] is True and acyclic(dag["nodes"], dag["edges"]),
        "dependency_order_matches_frozen_sequence": ["geometric_stage_boundaries","gripper_phase_boundaries"] in dag["edges"] and ["gripper_phase_boundaries","stable_grasp_lift_landmarks"] in dag["edges"] and ["stable_grasp_lift_landmarks","shared_nonworkspace_thresholds"] in dag["edges"] and ["mode_specific_durations","skill_budget"] in dag["edges"],
        "overlap_aware_skill_budget_unique": dag["skill_budget_contract"]["source_event_factorized_duration"] == "handoff_boundary-pregrasp_anchor" and dag["skill_budget_contract"]["corrective_skill_steps"] == "connector_steps+max(maximum_mode_duration across observed registered modes)" and dag["skill_budget_contract"]["required_remaining_horizon"] == "corrective_skill_steps+20+100" and "never sum overlapping" in dag["skill_budget_contract"]["overlapping_channel_accounting"],
        "forbidden_feedback_edges_absent": all(edge not in dag["edges"] for edge in dag["forbidden_edges"]),
        "Attempt3_readiness_exact": readiness["status"] == NEXT and readiness["authorized"] is True and readiness["executed"] is False and readiness["source_modes_may_differ"] is True and readiness["shared_global_safety_success_thresholds"] is True,
        "failure_parent_rescue_A1c_F4A2_Critic_zero": all(value == 0 for value in readiness["zero_use_contract"].values()),
        "protocols_versioned_and_not_executed": protocols[0]["status"] == PASS and protocols[1]["status"] == NEXT and protocols[1]["executed"] is False,
        "builder_files_exact_preclose": {p.name for p in OUT.iterdir() if p.is_file()} == preclose,
    }
    status = "F4_A1B_R1_INDEPENDENT_VALIDATION_PASS" if all(checks.values()) else "F4_A1B_R1_INDEPENDENT_VALIDATION_FAIL"
    validation = {"schema_version":"c3g_f4_a1b_r1_independent_validation_v1","status":status,"independent_implementation":True,"imports_protocol_builder":False,"checks":checks,"passed":sum(checks.values()),"total":len(checks),"failed_checks":[k for k,v in checks.items() if not v]}
    if not all(checks.values()): dump(OUT / "F4_A1B_R1_INDEPENDENT_VALIDATION.json", validation); return 1
    report["independent_validation"] = status; report["independent_validation_checks"] = f"{len(checks)}/{len(checks)}"
    dump(OUT / "F4_A1B_R1_REPORT.json", report)
    (OUT / "F4_A1B_R1_REPORT.md").write_text(f"# F4-A1b-R1\n\n`{PASS}`\n\nIndependent validation: `{status}` ({len(checks)}/{len(checks)}). No trajectory numerical row was read and no threshold was calculated.\n\nNext: `{NEXT}`; not executed.\n", encoding="utf-8")
    dump(OUT / "F4_A1B_R1_INDEPENDENT_VALIDATION.json", validation)
    nonmanifest = EXPECTED - {"F4_A1B_R1_MANIFEST.json"}
    if {p.name for p in OUT.iterdir() if p.is_file()} != nonmanifest: raise RuntimeError("R1 post-validation output mismatch")
    manifest = {"schema_version":"c3g_f4_a1b_r1_manifest_v1","status":PASS,"files_sha256":{name:h(OUT/name) for name in sorted(nonmanifest)},"protocol_files_sha256":{name:h(ROOT/name) for name in ["protocols/F4_A1B_R1_EVENT_FACTORIZED_PROTOCOL.json","protocols/F4_A1B_R1_EVENT_FACTORIZED_PROTOCOL.md","protocols/F4_A1B_CALIBRATION_ATTEMPT_3_PROTOCOL.json","protocols/F4_A1B_CALIBRATION_ATTEMPT_3_PROTOCOL.md"]},"expected_total_output_files_including_manifest":15,"files_exact":True}
    manifest["manifest_sha256"] = hj(manifest); dump(OUT / "F4_A1B_R1_MANIFEST.json", manifest)
    final = load(OUT / "F4_A1B_R1_MANIFEST.json")
    if {p.name for p in OUT.iterdir() if p.is_file()} != EXPECTED or hj({k:v for k,v in final.items() if k != "manifest_sha256"}) != final["manifest_sha256"] or not all(h(OUT/p)==x for p,x in final["files_sha256"].items()) or not all(h(ROOT/p)==x for p,x in final["protocol_files_sha256"].items()): raise RuntimeError("R1 manifest closure failed")
    return 0


if __name__ == "__main__": raise SystemExit(main())
