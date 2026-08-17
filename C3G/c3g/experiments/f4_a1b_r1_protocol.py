"""Build the F4-A1b-R1 event-factorized protocol without trajectory reads."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path


PASS = "F4_A1B_R1_EVENT_FACTORIZED_PROTOCOL_PASS"
NEXT = "F4_A1B_CALIBRATION_ATTEMPT_3_AUTHORIZED_NOT_RUN"
OUT_NAME = "f4_a1b_r1_event_factorized_protocol"
ATTACHMENT_SHA256 = "792bbe5a2d0044aa15b62d8fb68bd75f6d573f138fcb8034141df9eaef7409da"
EXPECTED_OUTPUTS = {
    "attempt_2_blocker_lock.json", "event_driven_pregrasp_contract.json",
    "geometry_stage_contract.json", "gripper_phase_contract.json",
    "skill_mode_registry.json", "shared_vs_mode_specific_contract.json",
    "event_tie_break_contract.json", "old_to_new_stage_mapping.json",
    "dependency_graph.json", "attempt_3_protocol_readiness.json",
    "F4_A1B_R1_REPORT.json", "F4_A1B_R1_REPORT.md",
    "F4_A1B_R1_INDEPENDENT_VALIDATION.json", "F4_A1B_R1_MANIFEST.json",
    "F4_A1B_R1_EXECUTION.log",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def classify_mode(first_close_onset: int, first_contact: int) -> str:
    if first_close_onset == first_contact:
        return "SIMULTANEOUS_CLOSE_CONTACT"
    if first_contact < first_close_onset:
        return "OPEN_CONTACT_THEN_CLOSE"
    if first_close_onset < first_contact:
        return "PRECLOSE_THEN_CONTACT"
    raise ValueError("F4_A1B_BLOCKED_UNREGISTERED_SKILL_MODE")


def pregrasp_search_end(first_close_onset: int | None, first_contact: int, *, preclosed_at_start: bool = False) -> int:
    if preclosed_at_start:
        return first_contact - 1
    if first_close_onset is None:
        raise ValueError("F4_A1B_BLOCKED_UNREGISTERED_SKILL_MODE")
    return min(first_close_onset, first_contact) - 1


def acyclic(nodes: list[str], edges: list[list[str]]) -> bool:
    indegree = {n: 0 for n in nodes}
    adjacency = {n: [] for n in nodes}
    for left, right in edges:
        if left not in indegree or right not in indegree:
            return False
        adjacency[left].append(right); indegree[right] += 1
    queue = [n for n, degree in indegree.items() if degree == 0]
    seen = 0
    while queue:
        node = queue.pop(); seen += 1
        for nxt in adjacency[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0: queue.append(nxt)
    return seen == len(nodes)


def contracts() -> dict:
    pregrasp = {
        "schema_version": "c3g_f4_a1b_r1_event_driven_pregrasp_v1",
        "fixed_N_step_lookback_authoritative": False,
        "removed_required_conditions": ["gripper command = open"],
        "gripper_state_role": "LABEL_ONLY_NOT_ELIGIBILITY",
        "search_end_formula": "min(first_close_onset,first_contact)-1 environment step",
        "search_direction": "descending environment timestep from pregrasp_search_end to the first recorded valid geometry row; select the first legal candidate",
        "candidate_conditions": [
            "object-attributed bowl contact is false",
            "T_bowl_eef passes the frozen SE(3) validity contract",
            "candidate passes the non-circular workspace rule",
            "EEF-to-bowl distance over the preceding 5 executed rows has every one-step increase <=0.0001 m",
            "every environment timestep after the candidate through first contact is present; contact stays false before first_contact and becomes true at first_contact",
            "candidate and the continuous-entry suffix contain no terminal or raw drop/slip event",
        ],
        "workspace_rule": {
            "hard_workspace_present": "candidate must be inside the frozen controller/robot hard workspace",
            "hard_workspace_absent": "lock the latest geometry candidate without finite workspace exclusion; derive DEVELOPMENT_TEACHER_WORKSPACE_ONLY later from the locked candidate-to-handoff source envelope, then validate the candidate is inside it",
            "non_feedback": "workspace validation may PASS or block the source but must never relocate the locked candidate or alter skill mode",
            "label": "DEVELOPMENT_TEACHER_WORKSPACE_ONLY",
            "claim_exclusion": "NOT A ROBOT_GLOBAL_WORKSPACE CLAIM",
        },
        "tie_break": "latest environment timestep; if duplicate records share that timestep, apply the event tie-break only to record order and require identical geometry",
        "close_contact_simultaneous": "pregrasp_search_end=event_timestep-1",
        "preclosed_at_trajectory_start": {
            "search_end": "first_contact-1",
            "search_interval": "entire recorded pre-contact geometry interval",
            "required_label": "PRE-CLOSED-AT-TRAJECTORY-START",
        },
        "missing_or_nonunique_close_or_contact": "F4_A1B_BLOCKED_UNREGISTERED_SKILL_MODE",
        "no_legal_geometry_candidate": "F4_A1B_BLOCKED_SOURCE_SKILL_EVENT_UNRESOLVED",
        "forbidden": ["restore fixed lookback", "require open command", "use pregrasp result to change skill mode", "move anchor after workspace validation"],
        "registered_example_only_not_numerically_revalidated": {"source_row": 4, "first_close_onset": 36, "first_contact": 46, "expected_pregrasp_search_end": 35},
    }
    modes = {
        "schema_version": "c3g_f4_a1b_r1_skill_modes_v1",
        "classification_inputs": ["first executed close onset", "first object-attributed contact"],
        "classification_order": ["equality first", "contact before close", "close before contact"],
        "modes": [
            {"mode_id": "OPEN_CONTACT_THEN_CLOSE", "declared_relation": "first_contact<=first_close_onset", "exclusive_classifier": "first_contact<first_close_onset after equality is assigned first"},
            {"mode_id": "PRECLOSE_THEN_CONTACT", "declared_relation": "first_close_onset<first_contact", "exclusive_classifier": "first_close_onset<first_contact"},
            {"mode_id": "SIMULTANEOUS_CLOSE_CONTACT", "declared_relation": "first_close_onset==first_contact", "exclusive_classifier": "first_close_onset==first_contact"},
        ],
        "complete_and_mutually_exclusive_when_both_events_unique": True,
        "uncovered_or_unresolved_relation": "F4_A1B_BLOCKED_UNREGISTERED_SKILL_MODE",
        "automatic_mode_creation_forbidden": True,
        "pregrasp_or_threshold_feedback_into_classification_forbidden": True,
    }
    geometry = {
        "schema_version": "c3g_f4_a1b_r1_geometry_stages_v1", "shared_timeline_with_gripper_channel": True,
        "overlap_with_gripper_phases_allowed": True,
        "stages": [
            {"stage": "G0_MOVE_TO_PREGRASP", "start": "earliest recorded policy decision boundary with a continuous valid geometry path satisfying frozen approach monotonicity to the locked pregrasp candidate", "end": "locked geometric pregrasp candidate"},
            {"stage": "G1_ALIGN_WITH_BOWL", "start": "G0.end", "end": "source alignment anchor"},
            {"stage": "G2_APPROACH_TO_CONTACT", "start": "G1.end", "end": "first object-attributed contact", "may_overlap": ["H1_CLOSE_ONSET", "H2_CLOSING"]},
            {"stage": "G3_STABILIZE_GRASP_POSE", "start": "first stable-grasp timestep", "end": "initial-lift onset", "condition": "stable grasp remains active", "zero_duration_allowed": True},
            {"stage": "G4_INITIAL_LIFT", "start": "initial-lift onset", "end": "stable-lift endpoint", "precondition": "stable grasp achieved"},
            {"stage": "G5_HANDOFF_GEOMETRY_COMPLETE", "start": "stable-lift endpoint", "end": "handoff-eligible boundary"},
        ],
        "ordering": ["G0.start<=G0.end", "G0.end<=G1.end", "G1.end<=G2.end", "G2.end<=G3.start", "G3.start<=G3.end", "G3.end<=G4.end", "G4.end<=G5.end"],
        "negative_duration_forbidden": True, "zero_duration_reason": "SIMULTANEOUS_FROZEN_EVENTS",
        "G2_completion_required_before_H1": False,
    }
    gripper = {
        "schema_version": "c3g_f4_a1b_r1_gripper_phases_v1", "shared_timeline_with_geometry_channel": True,
        "phases": [
            {"phase": "H0_OPEN", "start": "trajectory start", "end": "first executed close onset", "preclosed_case": "zero-duration at trajectory start with PRE-CLOSED-AT-TRAJECTORY-START"},
            {"phase": "H1_CLOSE_ONSET", "start": "first executed close onset", "end": "same timestep", "zero_duration_event": True},
            {"phase": "H2_CLOSING", "start": "H1", "end": "first stable-grasp timestep", "may_overlap": ["G1", "G2"]},
            {"phase": "H3_HOLD", "start": "first stable-grasp timestep", "end": "first release, terminal success, or recorded end, whichever is earliest"},
            {"phase": "H4_RELEASE", "start": "first executed release onset", "end": "terminal or recorded end", "optional": True},
        ],
        "relations": ["H1 may be before, equal to, or after first contact", "G2 may overlap H1/H2", "G4 starts only after stable grasp", "H4 must not precede handoff unless task success is already true"],
        "ordering": ["H0.start<=H0.end", "H0.end=H1.start=H1.end", "H1.end<=H2.end", "H2.end<=H3.end", "H4.start<=H4.end when H4 exists"],
        "negative_duration_forbidden": True, "zero_duration_reason": "SIMULTANEOUS_FROZEN_EVENTS",
    }
    shared = {
        "schema_version": "c3g_f4_a1b_r1_shared_mode_parameters_v1",
        "shared_exact": ["SE(3) convention", "object-attributed contact definition", "stable grasp definition", "stable lift definition", "drop/slip definition", "workspace bounds", "path continuity limits", "handoff condition", "success definition"],
        "mode_specific_allowed_exact": ["close onset relative to contact", "pregrasp-to-contact duration", "closing duration", "hold duration", "source trajectory", "source-specific pregrasp/contact/grasp/lift anchors"],
        "mode_specific_forbidden_exact": ["success definition", "stable grasp definition", "lift completion definition", "safety limit", "drop/slip definition"],
        "global_threshold_coverage_requirement": "one shared global safety/success threshold set must cover every registered mode and both canonical sources",
    }
    tie = {
        "schema_version": "c3g_f4_a1b_r1_event_tie_break_v1",
        "priority_high_to_low": ["terminal/drop-slip", "release", "handoff", "stable lift", "initial lift", "stable grasp", "first contact", "first close onset", "pregrasp"],
        "scope": "record ordering only for events at the same environment timestep",
        "mode_classification_uses_true_timesteps": True,
        "same_timestep_close_contact_mode": "SIMULTANEOUS_CLOSE_CONTACT",
        "zero_duration_allowed": True, "negative_duration_forbidden": True,
    }
    mapping = {
        "schema_version": "c3g_f4_a1b_r1_stage_migration_v1",
        "old_contract_disposition": ["SUPERSEDED_FOR_SKILL_EXTRACTION", "PRESERVED_FOR_HISTORY", "NOT_USED_BY_ATTEMPT_3"],
        "mapping": [
            {"old": "S0_MOVE_TO_PREGRASP", "new": ["G0_MOVE_TO_PREGRASP"]},
            {"old": "S1_ALIGN_WITH_BOWL", "new": ["G1_ALIGN_WITH_BOWL"]},
            {"old": "S2_DESCEND_TO_CONTACT", "new": ["G2_APPROACH_TO_CONTACT"]},
            {"old": "S3_CLOSE_AND_HOLD", "new": ["H1_CLOSE_ONSET", "H2_CLOSING", "H3_HOLD"]},
            {"old": "S4_VERIFY_GRASP", "new": ["G3_STABILIZE_GRASP_POSE"], "condition": "stable grasp"},
            {"old": "S5_INITIAL_LIFT", "new": ["G4_INITIAL_LIFT"]},
            {"old": "S6_HANDOFF_TO_PI05", "new": ["G5_HANDOFF_GEOMETRY_COMPLETE", "HANDOFF_CONTINUATION"]},
        ],
        "complete": True, "direct_old_serial_contract_use_by_A1c_forbidden": True,
    }
    nodes = [
        "raw_close_contact_events", "skill_mode_classification", "event_driven_pregrasp_search_end",
        "geometric_pregrasp_candidate", "geometric_stage_boundaries", "gripper_phase_boundaries",
        "stable_grasp_lift_landmarks", "shared_nonworkspace_thresholds", "handoff_landmark",
        "development_teacher_workspace_bounds", "pregrasp_workspace_validation",
        "geometric_pregrasp_anchor_acceptance", "mode_specific_durations", "skill_budget",
    ]
    edges = [
        ["raw_close_contact_events", "skill_mode_classification"],
        ["skill_mode_classification", "event_driven_pregrasp_search_end"],
        ["raw_close_contact_events", "event_driven_pregrasp_search_end"],
        ["event_driven_pregrasp_search_end", "geometric_pregrasp_candidate"],
        ["geometric_pregrasp_candidate", "geometric_stage_boundaries"],
        ["raw_close_contact_events", "geometric_stage_boundaries"],
        ["geometric_stage_boundaries", "gripper_phase_boundaries"],
        ["geometric_stage_boundaries", "stable_grasp_lift_landmarks"],
        ["gripper_phase_boundaries", "stable_grasp_lift_landmarks"],
        ["stable_grasp_lift_landmarks", "shared_nonworkspace_thresholds"],
        ["stable_grasp_lift_landmarks", "handoff_landmark"],
        ["geometric_pregrasp_candidate", "development_teacher_workspace_bounds"],
        ["handoff_landmark", "development_teacher_workspace_bounds"],
        ["development_teacher_workspace_bounds", "pregrasp_workspace_validation"],
        ["geometric_pregrasp_candidate", "pregrasp_workspace_validation"],
        ["pregrasp_workspace_validation", "geometric_pregrasp_anchor_acceptance"],
        ["skill_mode_classification", "mode_specific_durations"],
        ["geometric_pregrasp_anchor_acceptance", "mode_specific_durations"],
        ["geometric_stage_boundaries", "mode_specific_durations"],
        ["gripper_phase_boundaries", "mode_specific_durations"],
        ["shared_nonworkspace_thresholds", "mode_specific_durations"],
        ["mode_specific_durations", "skill_budget"],
        ["shared_nonworkspace_thresholds", "skill_budget"],
        ["development_teacher_workspace_bounds", "skill_budget"],
    ]
    forbidden = [
        ["geometric_pregrasp_candidate", "skill_mode_classification"],
        ["shared_nonworkspace_thresholds", "raw_close_contact_events"],
        ["failure_parent_rescue_results", "skill_mode_classification"],
        ["skill_budget", "raw_close_contact_events"],
        ["skill_budget", "geometric_pregrasp_candidate"],
        ["pregrasp_workspace_validation", "geometric_pregrasp_candidate"],
    ]
    dag = {
        "schema_version": "c3g_f4_a1b_r1_dependency_graph_v1", "nodes": nodes, "edges": edges,
        "forbidden_edges": forbidden, "acyclic": acyclic(nodes, edges), "non_feedback_workspace_resolution": True,
        "skill_budget_contract": {
            "overlapping_channel_accounting": "use elapsed critical-path time, never sum overlapping G and H durations",
            "source_event_factorized_duration": "handoff_boundary-pregrasp_anchor",
            "maximum_mode_duration": "max(source_event_factorized_duration for accepted source templates assigned to that mode)",
            "corrective_skill_steps": "connector_steps+max(maximum_mode_duration across observed registered modes)",
            "required_remaining_horizon": "corrective_skill_steps+20+100",
            "safety_margin_authority": "R0 frozen 20 actions",
            "continuation_reserve_authority": "R0 frozen 100 actions",
        },
    }
    readiness = {
        "schema_version": "c3g_f4_a1b_attempt_3_readiness_v1", "status": NEXT,
        "authorized": True, "executed": False, "automatic_execution_forbidden": True,
        "required_sources": ["row0 canonical numerical source", "row4 canonical numerical source"],
        "source_modes_may_differ": True, "shared_global_safety_success_thresholds": True,
        "source_specific_templates_preserved": True,
        "zero_use_contract": {"failure_parents": 0, "rescue_outcomes": 0, "candidate_branches": 0, "A1c_templates": 0, "F4-A2": 0, "Critic": 0},
        "gates": ["row0 mode resolved=true", "row4 mode resolved=true", "valid geometric pregrasp=2/2", "stable grasp=2/2", "stable lift=2/2", "shared thresholds cover all modes=true"],
        "blocked_unregistered_mode": "F4_A1B_BLOCKED_UNREGISTERED_SKILL_MODE",
    }
    return {"event_driven_pregrasp_contract": pregrasp, "geometry_stage_contract": geometry, "gripper_phase_contract": gripper, "skill_mode_registry": modes, "shared_vs_mode_specific_contract": shared, "event_tie_break_contract": tie, "old_to_new_stage_mapping": mapping, "dependency_graph": dag, "attempt_3_protocol_readiness": readiness}


def render_protocol(name: str, protocol: dict) -> str:
    c = protocol["contracts"]
    return (
        f"# {name}\n\nStatus: `{protocol['status']}`\n\n"
        "This revision replaces fixed-lookback/open-command pregrasp eligibility with an event-driven geometric anchor, separates geometry and gripper channels, and registers three mutually exclusive close/contact modes.\n\n"
        f"- Search end: `{c['event_driven_pregrasp_contract']['search_end_formula']}`\n"
        f"- Modes: {', '.join(x['mode_id'] for x in c['skill_mode_registry']['modes'])}\n"
        f"- Dependency DAG acyclic: `{c['dependency_graph']['acyclic']}`\n"
        "- Attempt-2 evidence is preserved; no A1a numerical row or threshold is read/calculated.\n"
        f"- Next: `{protocol['next']}` (not executed).\n"
    )


def build(root: Path) -> None:
    output = root / "outputs" / OUT_NAME
    temporary = root / "outputs" / f".{OUT_NAME}.tmp"
    if output.exists() or temporary.exists():
        raise RuntimeError("fresh R1 output directory required")
    attempt2 = root / "outputs/f4_a1b_threshold_calibration_attempt_2"
    manifest = load(attempt2 / "F4_A1B_ATTEMPT_2_MANIFEST.json")
    if sha256_json({k: v for k, v in manifest.items() if k != "manifest_sha256"}) != manifest["manifest_sha256"]:
        raise RuntimeError("F4_A1B_R1_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    if len(manifest["files_sha256"]) != 18 or not all(sha256_file(attempt2 / path) == digest for path, digest in manifest["files_sha256"].items()):
        raise RuntimeError("F4_A1B_R1_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    report = load(attempt2 / "F4_A1B_ATTEMPT_2_REPORT.json")
    validation = load(attempt2 / "F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION.json")
    resolved = load(attempt2 / "resolved_thresholds.json")
    a1a = load(root / "F4_A1A_COMPLETION.json")
    a1a_manifest_path = root / "outputs/f4_a1a_raw_success_collection/F4_A1A_MANIFEST.json"
    a1a_manifest = load(a1a_manifest_path)
    if not (report["status"] == "F4_A1B_BLOCKED_SOURCE_SKILL_EVENT_UNRESOLVED" and report["thresholds_calculated"] == 0 and validation["passed"] == validation["total"] == 28 and resolved["resolved_thresholds"] == {} and resolved["resolved_threshold_count"] == 0):
        raise RuntimeError("F4_A1B_R1_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    if not (a1a["completed_rollouts"] == a1a["terminal_successes"] == 6 and a1a["row_0_repeat_exact"] and a1a["row_4_repeat_exact"] and a1a["step_rows"] == a1a["valid_se3_rows"] == 1194 and len(a1a_manifest["files_sha256"]) == 657 and sha256_file(a1a_manifest_path) == "9e074663e2aa7a9ad31353c96a7fa1930984e7a8aa703b2466facdcbe1dacbc0" and sha256_json({k:v for k,v in a1a_manifest.items() if k != "manifest_sha256"}) == a1a_manifest["manifest_sha256"] == "d941d579471a5573e5de1d6b792dc6dfde9ad9fa8d12f17d5ed51fc3a14e3e57"):
        raise RuntimeError("F4_A1B_R1_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    execution = load(root / "F4_A1B_R1_EXECUTION_PROTOCOL.json")
    if any(sha256_file(root / path) != digest for path, digest in execution["locked_historical_sha256"].items()):
        raise RuntimeError("F4_A1B_R1_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    if any(sha256_file(root / path) != digest for path, digest in execution["locked_source_sha256"].items()):
        raise RuntimeError("F4_A1B_R1_BLOCKED_INPUT_OR_MANIFEST_DRIFT")

    c = contracts()
    if not c["dependency_graph"]["acyclic"]:
        raise RuntimeError("F4_A1B_R1_CIRCULAR_DEPENDENCY")
    blocker = {
        "schema_version": "c3g_f4_a1b_r1_attempt_2_blocker_lock_v1", "status": "PRESERVED",
        "attempt_2_status": report["status"], "attempt_2_report_sha256": sha256_file(attempt2 / "F4_A1B_ATTEMPT_2_REPORT.json"),
        "attempt_2_validation_sha256": sha256_file(attempt2 / "F4_A1B_ATTEMPT_2_INDEPENDENT_VALIDATION.json"),
        "attempt_2_manifest_file_sha256": sha256_file(attempt2 / "F4_A1B_ATTEMPT_2_MANIFEST.json"),
        "attempt_2_manifest_canonical_sha256": manifest["manifest_sha256"],
        "resolved_thresholds_file_sha256": manifest["files_sha256"]["resolved_thresholds.json"],
        "resolved_thresholds": {}, "thresholds_calculated": 0,
        "registered_blocker_facts_only": {"row4_first_contact": 46, "row4_first_close_command": 36, "old_fixed_window": [36, 45], "legal_open_command_candidates": 0, "nearest_open_no_contact": 35},
        "interpretation": "old protocol cannot represent the successful PRECLOSE_THEN_CONTACT mode; this is not A1a data failure or OCS-C3G rescue failure",
        "old_attempt_2_protocol_disposition": ["PRESERVED", "BLOCKED_ON_ROW4_PREGRASP", "SUPERSEDED_FOR_ATTEMPT_3"],
    }
    protocol = {
        "schema_version": "c3g_f4_a1b_r1_event_factorized_protocol_v1", "task_id": "F4-A1b-R1",
        "status": PASS, "next": NEXT, "authorization_attachment_sha256": ATTACHMENT_SHA256,
        "attempt_2_blocker_lock": blocker,
        "a1a_inventory_lock": {"completion_sha256": sha256_file(root / "F4_A1A_COMPLETION.json"), "manifest_file_sha256": sha256_file(a1a_manifest_path), "manifest_canonical_sha256": a1a_manifest["manifest_sha256"], "registered_files": 657, "numerical_members_opened": 0},
        "contracts": c,
        "runtime_counters": {"a1a_numerical_trajectory_rows_read": 0, "thresholds_calculated": 0, "simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_branch": 0, "a1c_templates_built": 0, "f4_a2_branches": 0, "critic_runs": 0, "failure_parent_numerical_rows_read": 0, "rescue_outcomes_used": 0},
    }
    attempt3 = dict(protocol)
    attempt3.update({"schema_version": "c3g_f4_a1b_calibration_attempt_3_protocol_v1", "task_id": "F4-A1b Calibration Attempt-3", "status": NEXT, "executed": False})
    for name, value in [("F4_A1B_R1_EVENT_FACTORIZED_PROTOCOL", protocol), ("F4_A1B_CALIBRATION_ATTEMPT_3_PROTOCOL", attempt3)]:
        dump(root / "protocols" / f"{name}.json", value)
        (root / "protocols" / f"{name}.md").write_text(render_protocol(name, value), encoding="utf-8")
    temporary.mkdir(parents=True)
    try:
        dump(temporary / "attempt_2_blocker_lock.json", blocker)
        for key, value in c.items(): dump(temporary / f"{key}.json", value)
        final_report = {
            "schema_version": "c3g_f4_a1b_r1_report_v1", "status": PASS, "next": NEXT,
            "attempt_2_blocker_preserved": True, "fixed_lookback_authoritative": False,
            "open_command_required_for_geometric_pregrasp": False, "skill_modes_registered": 3,
            "channels": ["GEOMETRY_G0_G5", "GRIPPER_H0_H4"], "dependency_DAG_acyclic": True,
            "old_stage_mapping_complete": True, "attempt_3_authorized": True, "attempt_3_executed": False,
            "a1a_inventory_lock": protocol["a1a_inventory_lock"],
            "runtime_counters": protocol["runtime_counters"], "independent_validation": "PENDING_SEPARATE_VALIDATOR",
        }
        dump(temporary / "F4_A1B_R1_REPORT.json", final_report)
        (temporary / "F4_A1B_R1_REPORT.md").write_text(f"# F4-A1b-R1\n\n`{PASS}`\n\nEvent-factorized pregrasp and skill-mode protocol frozen. Attempt-2 remains preserved. No trajectory numerical row was read and no threshold was calculated.\n\nNext: `{NEXT}`.\n", encoding="utf-8")
        (temporary / "F4_A1B_R1_EXECUTION.log").write_text("builder=protocol_only\na1a_numerical_trajectory_rows_read=0\nthresholds_calculated=0\nsimulator_reset=0\nenv.step=0\nprovider_request=0\ncandidate_branch=0\na1c_templates_built=0\nf4_a2_branches=0\ncritic_runs=0\nfailure_parent_numerical_rows_read=0\nrescue_outcomes_used=0\nattempt_3_executed=0\n", encoding="utf-8")
        expected_builder = EXPECTED_OUTPUTS - {"F4_A1B_R1_INDEPENDENT_VALIDATION.json", "F4_A1B_R1_MANIFEST.json"}
        if {p.name for p in temporary.iterdir()} != expected_builder: raise RuntimeError("R1 builder output mismatch")
        os.replace(temporary, output)
    except Exception:
        if temporary.exists(): shutil.rmtree(temporary)
        raise


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[2])
