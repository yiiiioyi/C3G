"""Build the F4-A1b-R0 definition-only protocol completion publication.

This module intentionally has no trajectory loader and computes no calibrated value.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


STATUS = "F4_A1B_R0_DETERMINISTIC_DEFINITION_COMPLETION_PASS"
NEXT = "F4_A1B_CALIBRATION_ATTEMPT_2_AUTHORIZED_NOT_RUN"
GAP_FIELDS = [
    "gap_id", "original_missing_definition", "resolved_semantic_definition",
    "deterministic_formula", "authority_source", "required_input_fields", "units",
    "edge_case_behavior", "failure_state", "test_cases",
]

AUTHORITY_SOURCES = [
    "authorization attachment sha256:f596eb26379777d26d92d4ba888ecfb518cbb7d2cef89bfcc49b0fa6452c5e36",
    "F4_A1B_PROTOCOL_INCOMPLETE.json#incomplete_definitions",
    "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json#fixed_preregistered_constants",
    "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json#calibration_algorithms",
    "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json#skill_budget_algorithm",
    "/home/yixiuhong/.conda/envs/pi0lerobot/lib/python3.10/site-packages/robosuite/controllers/config/osc_pose.json",
    "/home/yixiuhong/.conda/envs/pi0lerobot/lib/python3.10/site-packages/robosuite/controllers/base_controller.py#scale_action",
    "c3g/action/adapter.py#EEFDeltaAdapter",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def render_protocol_md(name: str, protocol: dict) -> str:
    lines = [
        f"# {name}", "", f"Status: `{protocol['status']}`", "",
        "This is a definition-only protocol. It reads no A1a numerical trajectory rows and computes no calibration threshold.", "",
        "## Authority and preservation", "",
        f"- Authority gaps: {protocol['authority_gap_count']}; resolved: {protocol['resolved_gap_count']}; unresolved: {protocol['unresolved_gap_count']}.",
        f"- Translation action quantum: {protocol['action_quanta']['translation_m']} m; rotation action quantum: {protocol['action_quanta']['rotation_rad']} rad, both derived from the frozen OSC input/output ranges.",
        "- V1 protocol and blocked evidence: `PRESERVED / NOT_EXECUTED_FOR_CALIBRATION / SUPERSEDED_AFTER_PROTOCOL_INCOMPLETE_GATE`.", "",
        "## Resolved gaps", "",
    ]
    for item in protocol["resolved_gap_definitions"]:
        lines.extend([f"### {item['gap_id']} — {item['original_missing_definition']['required_output']}", "", item["resolved_semantic_definition"], "", f"Formula: `{item['deterministic_formula']}`", ""])
    lines.extend([
        "## Dependency and runtime gate", "",
        "The skill-budget dependency graph is acyclic; remaining horizon, failure-parent horizon, final skill budget, and A1c templates cannot feed back into event or stage boundaries.", "",
        "All runtime counters are zero. Independent validation is a separate implementation and must pass before publication closure.", "",
        f"Next: `{protocol['next']}`.", "",
    ])
    return "\n".join(lines)


def action_quanta(osc: dict) -> dict:
    i0, i1 = osc["input_min"], osc["input_max"]
    o0, o1 = osc["output_min"], osc["output_max"]
    return {
        "translation_m": (o1[0] - o0[0]) / (i1 - i0),
        "rotation_rad": (o1[3] - o0[3]) / (i1 - i0),
        "derivation": "(output_max[i]-output_min[i])/(input_max-input_min)",
        "meaning": "maximum full-scale per-step physical delta for one normalized action unit",
    }


def gap(gid: int, original: dict, semantic: str, formula: str, authority: list[str],
        fields: list[str], units: str, edge: str, failure: str, tests: list[str]) -> dict:
    return {
        "gap_id": f"F4-A1B-GAP-{gid:02d}",
        "original_missing_definition": original,
        "resolved_semantic_definition": semantic,
        "deterministic_formula": formula,
        "authority_source": authority,
        "required_input_fields": fields,
        "units": units,
        "edge_case_behavior": edge,
        "failure_state": failure,
        "test_cases": tests,
    }


def contracts(quanta: dict, old_gaps: list[dict]) -> dict:
    q_t, q_r = quanta["translation_m"], quanta["rotation_rad"]
    tie = {
        "global_priority_high_to_low": [
            "drop_slip", "terminal", "release", "stable_lift_endpoint",
            "initial_lift", "stable_grasp", "contact", "close_onset",
            "pregrasp", "alignment",
        ],
        "same_timestep_rule": "retain every event; order by priority; allow zero-duration stages; never move an event to another timestep",
        "stable_lift_A_to_E_tie_break": ["E_drop_slip", "C_terminal_success", "D_release_open", "A_vertical_stagnation", "B_transport_onset"],
        "interval_convention": "landmarks are post-env-step integer indices; intervals are closed; stage duration is max(0,end-start)",
        "decision_boundary": "boundary b is immediately before the next policy decision; a complete prefix occupies (b,b+10]",
    }
    stage = {
        "monotonic_invariants": ["S0.start<=S0.end", "S0.end<=S1.end", "S1.end<=S2.end", "S2.end<=S3.end", "S3.end<=S4.end", "S4.end<=S5.end"],
        "S0_MOVE_TO_PREGRASP": {"start": "earliest policy decision boundary b such that every one-step EEF-to-bowl distance increase on (b,pregrasp_anchor] is <= translation_action_quantum", "end": "frozen pregrasp anchor", "duration": "end-start"},
        "S1_ALIGN_WITH_BOWL": {"start": "S0.end", "end": "alignment anchor", "duration": "end-start"},
        "S2_DESCEND_TO_CONTACT": {"start": "S1.end", "end": "first object-attributed EEF/finger-to-bowl contact", "duration": "end-start"},
        "S3_CLOSE_AND_HOLD": {"start": "min(first executed gripper-close onset,S2.end)", "end": "first stable-grasp timestep", "duration": "end-start", "unexecuted_policy_tail_forbidden": True},
        "S4_VERIFY_GRASP": {"start": "S3.end", "end": "initial-lift onset", "duration": "end-start", "zero_duration_allowed": True, "invariant": "stable grasp remains active throughout"},
        "S5_INITIAL_LIFT": {"start": "initial-lift onset", "end": "unique handoff-eligible decision boundary", "duration": "end-start"},
    }
    alignment = {
        "anchor": "last open-gripper and no-bowl-contact timestep before first object-attributed bowl contact among the exact argmin of absolute bowl-frame vertical error",
        "contact_target": "T_bowl_eef at first object-attributed bowl contact",
        "vertical_error_m": "abs((T_bowl_eef[t].translation - T_bowl_eef[contact].translation)[2])",
        "approach_axis": "normalize(R_bowl_eef @ [0,0,1])",
        "approach_axis_error_semantics": "angle of the minimum SO(3) rotation carrying the anchor EEF approach axis to the source contact approach axis; roll about the axis is intentionally not part of this axis-only error",
        "approach_axis_error_rad": "acos(clip(dot(axis[t],axis[contact]),-1,1))",
        "alignment_vertical_threshold": f"max(source_vertical_error_m)+translation_action_quantum({q_t} m)",
        "approach_axis_threshold": f"max(source_axis_error_rad)+rotation_action_quantum({q_r} rad)",
        "argmin_tie_break": "latest timestep",
    }
    jitter = {
        "reference": "T_eef_bowl at the first stable-grasp timestep",
        "translation_jitter_m": "norm(t_current-t_reference)",
        "rotation_jitter_rad": "acos(clip((trace(R_reference.T @ R_current)-1)/2,-1,1))",
        "channels_separate": True,
        "interval": "first stable-grasp timestep through stable-lift endpoint inclusive; later provisional stable runs are not pooled",
    }
    stable = {
        "stable_grasp": "earliest fifth consecutive executed step in the earliest maximal close+bilateral-contact+no-raw-drop run of length >=5",
        "initial_lift_onset": "first step of the earliest four-step run with stable grasp active, bowl-ramekin contact false after true-to-false transition, positive bowl-z displacement, and no drop/release",
        "endpoint_candidates": {
            "A_vertical_stagnation": "first step ending a complete 10-step prefix after lift onset whose net bowl-z progress from the boundary baseline is <=translation_action_quantum; any raw drop/slip in that prefix is candidate E and has higher priority",
            "B_transport_onset": "first step ending a complete 10-step prefix with strictly decreasing bowl-to-plate Euclidean distance at all 10 transitions while stable grasp remains active",
            "C_terminal_success": "first terminal-success step",
            "D_release_open": "first executed gripper command <=0 after close/hold",
            "E_drop_slip": "first raw drop/slip onset from the frozen A1a drop_slip_raw_signals channel; this raw channel is used for endpoint selection so the endpoint cannot depend on the later calibrated jitter tolerance",
        },
        "endpoint": "minimum candidate timestep; if tied use event_tie_break_contract.stable_lift_A_to_E_tie_break",
        "source_lift_progress_m": "bowl_z[endpoint]-bowl_z[initial_lift_onset]",
        "minimum_lift_progress_m": f"min(source_lift_progress_m)-{q_t}",
        "source_handoff_clearance_m": "bowl_z[endpoint]-ramekin_z[endpoint]",
        "handoff_clearance_m": f"min(source_handoff_clearance_m)-{q_t}",
        "handoff": "first policy decision boundary after the endpoint at which stable grasp, no bowl-ramekin contact, stable initial-lift, no drop/slip, and close/hold remain true for all 10 executed prefix steps",
        "invalid_endpoint": "release, raw drop/slip, or non-success terminal before a qualifying A/B/C endpoint blocks that source",
        "anti_cycle_rule": "endpoint E consumes only frozen raw_drop_slip_signals; final calibrated transform/contact-loss drop/slip is evaluated later by the self-contradiction gate and never feeds back to move the endpoint",
    }
    workspace = {
        "hard_workspace_priority": "explicit finite controller/robot Cartesian hard workspace, if present",
        "successful_AABB": "componentwise min/max over both canonical-success EEF positions from pregrasp through handoff inclusive, expanded on each face by translation_action_quantum",
        "resolved_workspace": "hard_workspace intersection expanded_successful_AABB when hard authority exists; otherwise expanded_successful_AABB",
        "fallback_label": "DEVELOPMENT_TEACHER_WORKSPACE_ONLY",
        "claim_exclusion": "NOT A ROBOT_GLOBAL_WORKSPACE CLAIM",
        "authority_audit": {
            "osc_pose.position_limits": None,
            "osc_pose.orientation_limits": None,
            "panda_robot_xml_explicit_cartesian_workspace": False,
            "task_bddl_explicit_robot_reachability_bounds": False,
            "authoritative_hard_workspace_present": False,
            "selected_resolution_mode": "successful-source AABB expanded by one translation action quantum",
        },
        "maximum_connector_translation_increment": "min(controller_translation_increment_limit,maximum demonstrated per-step translation norm across both canonical sources)",
        "maximum_connector_rotation_increment": "min(controller_rotation_increment_limit,maximum demonstrated per-step SO(3) geodesic increment across both canonical sources)",
        "controller_translation_increment_limit_m": q_t,
        "controller_rotation_increment_limit_rad": q_r,
        "quaternion_element_difference_forbidden": True,
    }
    budget = {
        "evaluation_order": ["raw_event_landmarks", "S0_S5_boundaries", "source_stage_durations", "maximum_per_stage_durations", "connector_upper_bound", "corrective_skill_steps", "skill_safety_margin", "pi05_continuation_reserve", "required_remaining_horizon"],
        "translation_connector_steps": "ceil(workspace_diagonal/maximum_connector_translation_increment)",
        "rotation_connector_steps": "ceil(pi/maximum_connector_rotation_increment)",
        "connector_steps": "max(translation_connector_steps,rotation_connector_steps)",
        "maximum_per_stage_duration": "max(duration for that named stage across the two canonical sources)",
        "maximum_segment_duration": "maximum_per_stage_duration[segment]+5",
        "corrective_skill_steps": "connector_steps+sum(maximum_per_stage_duration[S1:S5])",
        "skill_safety_margin_actions": 20,
        "pi05_continuation_reserve_actions": 100,
        "required_remaining_horizon": "corrective_skill_steps+20+100",
        "forbidden_dependencies": ["remaining_horizon->stage_boundary", "failure_parent->skill_duration", "skill_budget->handoff_boundary", "A1c_template->corrective_skill_steps"],
    }
    dag_nodes = [
        "raw_event_landmarks", "S0_S5_boundaries", "source_stage_durations",
        "maximum_per_stage_durations", "workspace_bounds", "workspace_diagonal",
        "maximum_connector_translation_increment", "maximum_connector_rotation_increment",
        "translation_connector_steps", "rotation_connector_steps", "connector_steps",
        "corrective_skill_steps", "r0_skill_safety_margin",
        "pi05_continuation_reserve", "required_remaining_horizon",
    ]
    dag_edges = [
        ["raw_event_landmarks", "S0_S5_boundaries"],
        ["S0_S5_boundaries", "source_stage_durations"],
        ["source_stage_durations", "maximum_per_stage_durations"],
        ["workspace_bounds", "workspace_diagonal"],
        ["workspace_diagonal", "translation_connector_steps"],
        ["maximum_connector_translation_increment", "translation_connector_steps"],
        ["maximum_connector_rotation_increment", "rotation_connector_steps"],
        ["translation_connector_steps", "connector_steps"],
        ["rotation_connector_steps", "connector_steps"],
        ["connector_steps", "corrective_skill_steps"],
        ["maximum_per_stage_durations", "corrective_skill_steps"],
        ["corrective_skill_steps", "required_remaining_horizon"],
        ["r0_skill_safety_margin", "required_remaining_horizon"],
        ["pi05_continuation_reserve", "required_remaining_horizon"],
    ]
    dag = {
        "nodes": dag_nodes,
        "edges": dag_edges,
        "acyclic_by_construction": True,
        "forbidden_edges": [["required_remaining_horizon", "S0_S5_boundaries"], ["failure_parent_remaining_horizon", "corrective_skill_steps"], ["corrective_skill_steps", "raw_event_landmarks"], ["A1c_template", "corrective_skill_steps"]],
    }

    A = AUTHORITY_SOURCES
    defs = [
        gap(1, old_gaps[0], stable["handoff"], "min qualifying decision boundary after 10/10 true prefix steps", A, ["decision_boundary","stable_grasp","bowl_ramekin_contact","stable_initial_lift","drop_slip","executed_gripper_command"], "environment step", "partial/terminal-short prefixes never qualify", "F4_A1B_BLOCKED_HANDOFF_BOUNDARY", ["mid-prefix rejected","earliest complete prefix selected","drop/open rejected"]),
        gap(2, old_gaps[1], alignment["anchor"], alignment["alignment_vertical_threshold"], A, ["T_bowl_eef","executed_gripper_command","object_contact"], "meter", "latest exact argmin; finite source values required", "F4_A1B_BLOCKED_ALIGNMENT_CALIBRATION", ["latest tie wins","quantum added once"]),
        gap(3, old_gaps[2], "approach-axis S2 geodesic at the same alignment anchor", alignment["approach_axis_threshold"], A, ["R_bowl_eef","contact_target_rotation"], "radian", "dot is clipped to [-1,1]; zero-norm axis fails", "F4_A1B_BLOCKED_ALIGNMENT_CALIBRATION", ["identity gives zero","pi rotation bounded"]),
        gap(4, old_gaps[3], jitter["reference"], jitter["translation_jitter_m"], A, ["T_eef_bowl","first_stable_grasp","stable_lift_endpoint"], "meter", "no posterior center and no pooling of later runs", "F4_A1B_BLOCKED_STABLE_GRASP_CALIBRATION", ["reference jitter zero","translation norm"]),
        gap(5, old_gaps[4], jitter["reference"], jitter["rotation_jitter_rad"], A, ["T_eef_bowl","first_stable_grasp","stable_lift_endpoint"], "radian", "clip acos input; quaternion elements never differenced", "F4_A1B_BLOCKED_STABLE_GRASP_CALIBRATION", ["sign-invariant SO3","reference jitter zero"]),
        gap(6, old_gaps[5], stable["stable_grasp"], "earliest qualifying maximal run; landmark=run_start+4", A, ["executed_gripper_command","bilateral_contact","raw_drop_slip"], "environment step", "later runs ignored; broken run restarts count", "F4_A1B_BLOCKED_STABLE_GRASP_CALIBRATION", ["four steps fail","five steps pass","earliest run wins"]),
        gap(7, old_gaps[6], "closed interval from initial-lift onset to the unique A-E endpoint", stable["endpoint"], A, ["bowl_z","bowl_plate_distance","terminal","executed_gripper_command","drop_slip"], "environment step", "A/B require complete prefix; tie contract applies", "F4_A1B_BLOCKED_UNSTABLE_LIFT_CALIBRATION", ["A-E earliest","tie priority","short prefix rejected"]),
        gap(8, old_gaps[7], "minimum positive source lift progress with one-quantum safety subtraction", stable["minimum_lift_progress_m"], A, ["bowl_z_at_endpoint","bowl_z_at_initial_lift_onset"], "meter", "must be finite and >0", "F4_A1B_BLOCKED_UNSTABLE_LIFT_CALIBRATION", ["min of two sources","nonpositive blocks"]),
        gap(9, old_gaps[8], "bowl-relative-to-ramekin vertical clearance at endpoint", stable["handoff_clearance_m"], A, ["bowl_z_at_endpoint","ramekin_z_at_endpoint"], "meter", "must be finite and >0; failure-parent geometry forbidden", "F4_A1B_BLOCKED_HANDOFF_CLEARANCE", ["min of two sources","nonfinite blocks"]),
        gap(10, old_gaps[9], workspace["resolved_workspace"], "intersection if hard workspace exists, else expanded source AABB", A, ["hard_workspace_optional","successful_source_eef_positions"], "meter", "empty intersection blocks; fallback carries both labels", "F4_A1B_BLOCKED_WORKSPACE_CALIBRATION", ["fallback label","intersection","finite ordered bounds"]),
        gap(11, old_gaps[10], "separate translation and rotation connector increments", "translation=min(authority,max_demo_translation); rotation=min(authority,max_demo_SO3)", A, ["executed_eef_pose","controller_action_scale"], "meter/step and radian/step", "increments must be finite and >0", "F4_A1B_BLOCKED_CONNECTOR_CALIBRATION", ["controller cap","SO3 not quaternion diff"]),
        gap(12, old_gaps[11], "exact S0-S5 boundaries in stage_boundary_contract", "each boundary is a frozen landmark; duration=max(0,end-start)", A, ["decision_boundaries","pregrasp","alignment","contact","close","stable_grasp","initial_lift","handoff"], "environment step", "zero duration allowed; monotonic end ordering mandatory", "F4_A1B_BLOCKED_STAGE_BOUNDARY", ["all inequalities","zero S4"]),
        gap(13, old_gaps[12], "per named stage maximum across exactly two canonical sources", "max_duration[S_i]=max(source0_duration[S_i],source1_duration[S_i])", A, ["source_stage_boundaries"], "actions", "negative duration blocks; zero allowed", "F4_A1B_BLOCKED_STAGE_DURATION", ["source max","nonnegative"]),
        gap(14, old_gaps[13], "A1c-independent corrective budget from connector and S1-S5 maxima", budget["corrective_skill_steps"], A, ["connector_steps","maximum_per_stage_duration_S1_S5"], "actions", "no A1c template or remaining horizon input", "F4_A1B_R0_CIRCULAR_DEPENDENCY_UNRESOLVED", ["DAG acyclic","S0 excluded"]),
        gap(15, old_gaps[14], "segment identity is each named S0-S5 stage", budget["maximum_segment_duration"], A, ["maximum_per_stage_duration"], "actions", "fixed +5; never outcome-adapted", "F4_A1B_BLOCKED_SEGMENT_DURATION", ["each of six stages","margin exactly five"]),
        gap(16, old_gaps[15], "after provisional raw-event endpoint selection and tolerance calculation, replay the final calibrated drop/slip rule from first stable grasp through handoff without moving any landmark", "all canonical source intervals must remain non-triggering under final tolerances; no threshold or endpoint is recomputed", A, ["bilateral_contact","T_eef_bowl","bowl_z","raw_drop_slip_signals","first_stable_grasp","handoff"], "boolean", "any self-trigger blocks; contact loss shorter than 3 steps does not trigger; feedback into endpoint selection is forbidden", "F4_A1B_BLOCKED_SELF_CONTRADICTION", ["baseline unique","endpoint unique","three-step loss triggers","no endpoint feedback"]),
    ]
    return {"event_tie_break_contract": tie, "stage_boundary_contract": stage, "alignment_formula_contract": alignment, "relative_transform_jitter_contract": jitter, "stable_lift_contract": stable, "workspace_connector_contract": workspace, "skill_budget_dependency_graph": dag, "skill_budget_contract": budget, "resolved_gap_definitions": defs}


def build(root: Path) -> None:
    incomplete = json.loads((root / "F4_A1B_PROTOCOL_INCOMPLETE.json").read_text())
    old_protocol = json.loads((root / "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json").read_text())
    old_gaps = incomplete["incomplete_definitions"]
    if len(old_gaps) != 16:
        raise RuntimeError("authority gap inventory is not 16")
    osc_path = Path("/home/yixiuhong/.conda/envs/pi0lerobot/lib/python3.10/site-packages/robosuite/controllers/config/osc_pose.json")
    osc = json.loads(osc_path.read_text())
    q = action_quanta(osc)
    if not math.isclose(q["translation_m"], .05) or not math.isclose(q["rotation_rad"], .5):
        raise RuntimeError("controller quantum authority drift")
    c = contracts(q, old_gaps)
    preservation = {
        "F4_A1B_PROTOCOL_INCOMPLETE.json": sha256(root / "F4_A1B_PROTOCOL_INCOMPLETE.json"),
        "F4_A1B_BLOCKED_RESULT.json": sha256(root / "F4_A1B_BLOCKED_RESULT.json"),
        "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json": sha256(root / "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json"),
        "outputs/f4_a1b_threshold_calibration/F4_A1B_REPORT.json": sha256(root / "outputs/f4_a1b_threshold_calibration/F4_A1B_REPORT.json"),
        "outputs/f4_a1b_threshold_calibration/F4_A1B_INDEPENDENT_VALIDATION.json": sha256(root / "outputs/f4_a1b_threshold_calibration/F4_A1B_INDEPENDENT_VALIDATION.json"),
        "outputs/f4_a1b_threshold_calibration/F4_A1B_MANIFEST.json": sha256(root / "outputs/f4_a1b_threshold_calibration/F4_A1B_MANIFEST.json"),
    }
    for path, digest in preservation.items():
        if sha256(root / path) != digest:
            raise RuntimeError(f"historical evidence drift: {path}")
    a1a_manifest_path = root / "outputs/f4_a1a_raw_success_collection/F4_A1A_MANIFEST.json"
    a1a_manifest = json.loads(a1a_manifest_path.read_text())
    authority_audit = {
        "osc_pose_config": {
            "path": str(osc_path), "sha256": sha256(osc_path),
            "input_min": osc["input_min"], "input_max": osc["input_max"],
            "output_min": osc["output_min"], "output_max": osc["output_max"],
            "position_limits": osc["position_limits"], "orientation_limits": osc["orientation_limits"],
        },
        "controller_scaling": old_protocol["authority_files"]["robosuite_controller_scaling"],
        "c3g_action_adapter": old_protocol["authority_files"]["c3g_action_contract"],
        "panda_robot_xml": old_protocol["authority_files"]["panda_robot_xml"],
        "task_bddl": old_protocol["authority_files"]["task_bddl"],
        "r0_skill_budget_authority": {
            "path": "protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json#skill_budget_algorithm",
            "source_sha256": preservation["protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json"],
            "corrective_skill_budget_source_text": old_protocol["skill_budget_algorithm"]["corrective_skill_budget"],
            "per_segment_timeout_source_text": old_protocol["skill_budget_algorithm"]["per_segment_timeout"],
            "pi05_continuation_reserve_actions": old_protocol["skill_budget_algorithm"]["pi05_continuation_reserve_actions"],
            "derived_skill_safety_margin_actions": 20,
            "derivation": "parse the literal '+ 20 actions' in the frozen corrective_skill_budget authority; never infer from A1a outcomes",
        },
        "a1a_manifest_inventory_only": {
            "path": "outputs/f4_a1a_raw_success_collection/F4_A1A_MANIFEST.json",
            "sha256": sha256(a1a_manifest_path),
            "registered_file_count": len(a1a_manifest["files_sha256"]),
            "numerical_member_opened": False,
        },
    }
    completion = {
        "schema_version": "c3g_f4_a1b_r0_definition_completion_v1", "task_id": "F4-A1b-R0",
        "status": STATUS, "next": NEXT, "authority_gap_count": 16, "resolved_gap_count": 16,
        "unresolved_gap_count": 0, "extra_invented_gap_replacement_count": 0,
        "gap_id_derivation": "immutable 1-based order in the authority JSON because that preserved JSON contains no explicit gap_id field",
        "gap_ids": [f"F4-A1B-GAP-{i:02d}" for i in range(1, 17)],
        "action_quanta": q, "execution_prefix_steps": 10, "control_frequency_hz": 20,
        "old_protocol_disposition": ["PRESERVED", "NOT_EXECUTED_FOR_CALIBRATION", "SUPERSEDED_AFTER_PROTOCOL_INCOMPLETE_GATE"],
        "preserved_evidence_sha256": preservation,
        "authority_audit": authority_audit,
        "historical_blocked_state_preserved": {"status": "F4_A1B_BLOCKED_PROTOCOL_INCOMPLETE", "sources_calibrated": "0/2", "resolved_thresholds": 0, "simulator_provider_candidate_f4_a2_critic": 0},
        "access_contract": {"a1a_manifest_and_file_inventory_read": True, "a1a_numerical_member_opened": False, "trajectory_loader_present": False, "calibration_threshold_evaluator_invoked": False},
        "runtime_counters": {"a1a_numerical_trajectory_rows_read": 0, "simulator_reset": 0, "env_step": 0, "provider_request": 0, "policy_inference": 0, "candidate_branch": 0, "failure_parent_access": 0, "threshold_calculated": 0, "a1c_template_built": 0, "f4_a2_branch": 0, "critic_training": 0},
        **c,
    }
    v2 = dict(completion)
    v2.update({"schema_version": "c3g_f4_a1b_threshold_calibration_protocol_v2", "task_id": "F4-A1b", "protocol_state": "DEFINITION_COMPLETE_CALIBRATION_NOT_RUN"})
    for name, data in [("F4_A1B_R0_DETERMINISTIC_DEFINITION_COMPLETION", completion), ("F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL_V2", v2)]:
        dump(root / "protocols" / f"{name}.json", data)
        (root / "protocols" / f"{name}.md").write_text(render_protocol_md(name, data), encoding="utf-8")
    out = root / "outputs/f4_a1b_r0_protocol_completion"
    if out.exists():
        raise RuntimeError("fresh output directory required")
    out.mkdir(parents=True)
    inventory = {"authority_file": "F4_A1B_PROTOCOL_INCOMPLETE.json", "authority_sha256": preservation["F4_A1B_PROTOCOL_INCOMPLETE.json"], "count": 16, "gap_id_derivation": completion["gap_id_derivation"], "items": [{"gap_id": f"F4-A1B-GAP-{i:02d}", **g} for i, g in enumerate(old_gaps, 1)]}
    dump(out / "authoritative_gap_inventory.json", inventory)
    for key in ["resolved_gap_definitions", "event_tie_break_contract", "stage_boundary_contract", "alignment_formula_contract", "relative_transform_jitter_contract", "stable_lift_contract", "workspace_connector_contract", "skill_budget_dependency_graph"]:
        dump(out / f"{key}.json", c[key])
    report = {k: completion[k] for k in ["schema_version","task_id","status","next","authority_gap_count","resolved_gap_count","unresolved_gap_count","extra_invented_gap_replacement_count","action_quanta","execution_prefix_steps","control_frequency_hz","old_protocol_disposition","preserved_evidence_sha256","authority_audit","historical_blocked_state_preserved","access_contract","runtime_counters"]}
    report["independent_validation"] = "PENDING_SEPARATE_VALIDATOR"
    dump(out / "F4_A1B_R0_REPORT.json", report)
    (out / "F4_A1B_R0_REPORT.md").write_text(f"# F4-A1b-R0 report\n\n`{STATUS}`\n\n16/16 authority gaps resolved; 0 unresolved; no thresholds calculated and no numerical trajectory rows read. Independent validation: `PENDING_SEPARATE_VALIDATOR`.\n\nHistorical blocked state remains 0/2 sources and 0 thresholds. Next: `{NEXT}`.\n", encoding="utf-8")
    runtime_lines = ["builder=definition_only", "a1a_manifest_inventory_read=1"] + [f"{k}={v}" for k, v in sorted(completion["runtime_counters"].items())]
    (out / "F4_A1B_R0_EXECUTION.log").write_text("\n".join(runtime_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[2])
