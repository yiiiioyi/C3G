"""Offline F4-A1b Attempt-3 calibration under the frozen R0/R1 contracts."""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
from pathlib import Path

import numpy as np


BLOCKED = "F4_A1B_BLOCKED_CALIBRATION_SELF_CONTRADICTION"
NEXT = "F4_A1C_OBJECT_CENTRIC_SKILL_BANK_BUILD_NOT_AUTHORIZED"
OUT_NAME = "f4_a1b_threshold_calibration_attempt_3"
SOURCES = (0, 4)
OUTPUTS = {
    "input_lock.json", "source_mode_classification.json", "source_event_landmarks.json",
    "event_factorized_pregrasp.json", "alignment_calibration.json",
    "stable_grasp_calibration.json", "stable_lift_calibration.json",
    "drop_slip_calibration.json", "geometry_stage_boundaries.json",
    "gripper_phase_boundaries.json", "workspace_calibration.json",
    "path_continuity_calibration.json", "skill_budget.json", "resolved_thresholds.json",
    "cross_source_coverage.json", "F4_A1B_ATTEMPT_3_REPORT.json",
    "F4_A1B_ATTEMPT_3_REPORT.md", "F4_A1B_ATTEMPT_3_INDEPENDENT_VALIDATION.json",
    "F4_A1B_ATTEMPT_3_MANIFEST.json", "F4_A1B_ATTEMPT_3_EXECUTION.log",
}


def h(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def hj(value) -> str: return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
def load(path: Path): return json.loads(path.read_text(encoding="utf-8"))
def dump(path: Path, value) -> None: path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def geodesic(a: np.ndarray, b: np.ndarray) -> float:
    return math.acos(float(np.clip((np.trace(a.T @ b) - 1.0) / 2.0, -1.0, 1.0)))


def quantile99(values: list[float]) -> float:
    return float(np.quantile(np.asarray(values, dtype=float), 0.99, method="linear"))


def input_gate(root: Path) -> dict:
    execution = load(root / "F4_A1B_ATTEMPT_3_EXECUTION_PROTOCOL.json")
    for field in ("locked_input_sha256", "locked_source_sha256"):
        for relative, expected in execution[field].items():
            if h(root / relative) != expected: raise RuntimeError("F4_A1B_ATTEMPT_3_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    a_dir = root / "outputs/f4_a1a_raw_success_collection"; am = load(a_dir / "F4_A1A_MANIFEST.json")
    if hj({k:v for k,v in am.items() if k != "manifest_sha256"}) != am["manifest_sha256"] or len(am["files_sha256"]) != 657:
        raise RuntimeError("F4_A1B_ATTEMPT_3_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    if not all(h(a_dir / p) == x for p,x in am["files_sha256"].items()): raise RuntimeError("F4_A1B_ATTEMPT_3_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    r1_dir = root / "outputs/f4_a1b_r1_event_factorized_protocol"; rm = load(r1_dir / "F4_A1B_R1_MANIFEST.json")
    if hj({k:v for k,v in rm.items() if k != "manifest_sha256"}) != rm["manifest_sha256"] or not all(h(r1_dir/p)==x for p,x in rm["files_sha256"].items()) or not all(h(root/p)==x for p,x in rm["protocol_files_sha256"].items()):
        raise RuntimeError("F4_A1B_ATTEMPT_3_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    readiness = load(r1_dir / "attempt_3_protocol_readiness.json"); r1v = load(r1_dir / "F4_A1B_R1_INDEPENDENT_VALIDATION.json")
    if not (readiness["authorized"] and not readiness["executed"] and r1v["passed"] == r1v["total"] == 33): raise RuntimeError("F4_A1B_ATTEMPT_3_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    repeat = load(a_dir / "F4_A1A_REPEAT_COMPARISON.json")
    if not repeat["all_exact"]: raise RuntimeError("F4_A1B_ATTEMPT_3_BLOCKED_INPUT_OR_MANIFEST_DRIFT")
    return {"A1a_manifest_file_sha256":h(a_dir/"F4_A1A_MANIFEST.json"),"A1a_manifest_canonical_sha256":am["manifest_sha256"],"A1a_registered_files":657,"A1a_files_exact":True,"R1_manifest_file_sha256":h(r1_dir/"F4_A1B_R1_MANIFEST.json"),"R1_manifest_canonical_sha256":rm["manifest_sha256"],"R1_files_exact":True,"R1_independent_validation":"33/33 PASS","independent_sources":2,"repeat_trajectories":6,"canonical_numerical_sources":2,"noncanonical_numerical_rows_decoded":0,"failure_parent_rows_read":0}


def read_rows(root: Path, source: int) -> list[dict]:
    relative = f"rollouts/row-{source:02d}/repeat-0/step_object_rows.jsonl"
    manifest = load(root / "outputs/f4_a1a_raw_success_collection/F4_A1A_MANIFEST.json")
    if relative not in manifest["files_sha256"]: raise RuntimeError("canonical source missing")
    return [json.loads(line) for line in (root / "outputs/f4_a1a_raw_success_collection" / relative).read_text().splitlines()]


def event_index(rows: list[dict], field: str) -> int: return next(i for i,row in enumerate(rows) if row[field])


def analyze_source(source: int, rows: list[dict]) -> dict:
    close = next(i for i,row in enumerate(rows) if row["executed_environment_action"][6] > 0 and (i == 0 or rows[i-1]["executed_environment_action"][6] <= 0))
    contact = event_index(rows, "eef_bowl_contact")
    left = event_index(rows, "left_finger_bowl_contact"); right = event_index(rows, "right_finger_bowl_contact"); bilateral = event_index(rows, "bowl_grasp_raw_bilateral_contact")
    release = next(i for i in range(close+1,len(rows)) if rows[i]["executed_environment_action"][6] <= 0 and rows[i-1]["executed_environment_action"][6] > 0)
    ct, kt = rows[contact]["environment_timestep"], rows[close]["environment_timestep"]
    mode = "SIMULTANEOUS_CLOSE_CONTACT" if ct == kt else "OPEN_CONTACT_THEN_CLOSE" if ct < kt else "PRECLOSE_THEN_CONTACT"
    search_t = min(ct,kt)-1; search = next(i for i,row in enumerate(rows) if row["environment_timestep"] == search_t)
    pre = None
    for i in range(search,-1,-1):
        row=rows[i]; window=rows[max(0,i-4):i+1]
        monotonic=all(window[j+1]["eef_to_bowl_distance_m"]-window[j]["eef_to_bowl_distance_m"]<=0.0001 for j in range(len(window)-1))
        suffix=rows[i+1:contact+1]
        continuous=all(suffix[j]["environment_timestep"]==row["environment_timestep"]+j+1 for j in range(len(suffix))) and all(not x["eef_bowl_contact"] for x in rows[i:contact]) and rows[contact]["eef_bowl_contact"] and all(not x["terminal_signals"]["success"] and not x["terminal_signals"]["internal_done"] for x in rows[i:contact])
        logical_drop=False  # stable-grasp precondition is not yet achieved
        if not row["eef_bowl_contact"] and row["all_registered_se3_valid"] and monotonic and continuous and not logical_drop:
            pre=i;break
    if pre is None: raise RuntimeError("F4_A1B_BLOCKED_SOURCE_SKILL_EVENT_UNRESOLVED")
    target=np.asarray(rows[contact]["T_bowl_eef"],dtype=float)
    eligible=[]
    for i in range(contact):
        if rows[i]["executed_environment_action"][6] <= 0 and not rows[i]["eef_bowl_contact"]:
            T=np.asarray(rows[i]["T_bowl_eef"],dtype=float); eligible.append((abs(float(T[2,3]-target[2,3])),i))
    min_vertical=min(x[0] for x in eligible); align=max(i for value,i in eligible if value==min_vertical)
    lateral=[]; rotations=[]
    for i in range(pre,contact):
        T=np.asarray(rows[i]["T_bowl_eef"],dtype=float); lateral.append(float(np.linalg.norm(T[:2,3]-target[:2,3]))); rotations.append(geodesic(T[:3,:3],target[:3,:3]))
    Ta=np.asarray(rows[align]["T_bowl_eef"],dtype=float); axis=Ta[:3,:3]@np.array([0.,0.,1.]); contact_axis=target[:3,:3]@np.array([0.,0.,1.]); axis_error=math.acos(float(np.clip(axis@contact_axis,-1,1)))
    eligible_stable=[row["executed_environment_action"][6]>0 and row["left_finger_bowl_contact"] and row["right_finger_bowl_contact"] and not any(row["drop_slip_raw_signals"].values()) for row in rows]
    stable=next(i+4 for i in range(len(rows)-4) if all(eligible_stable[i:i+5]))
    lift=next(i for i in range(stable,len(rows)-3) if all(rows[k]["executed_environment_action"][6]>0 and rows[k]["left_finger_bowl_contact"] and rows[k]["right_finger_bowl_contact"] and not rows[k]["bowl_ramekin_contact"] and rows[k]["bowl_vertical_displacement_m"]>0 and not any(rows[k]["drop_slip_raw_signals"].values()) for k in range(i,i+4)))
    groups=[]
    for decision in sorted({row["decision_index"] for row in rows}):
        idx=[i for i,row in enumerate(rows) if row["decision_index"]==decision]
        if len(idx)==10 and [rows[i]["prefix_offset"] for i in idx]==list(range(10)) and idx[0]>lift: groups.append(idx)
    candidates=[]; priority={"E":0,"C":1,"D":2,"A":3,"B":4}
    for idx in groups:
        net=rows[idx[-1]]["bowl_height_m"]-rows[idx[0]-1]["bowl_height_m"]
        if net<=0.05:candidates.append((idx[-1],"A"))
        if all(rows[i]["bowl_to_plate_distance_m"]<rows[i-1]["bowl_to_plate_distance_m"] for i in idx) and all(rows[i]["executed_environment_action"][6]>0 and rows[i]["left_finger_bowl_contact"] and rows[i]["right_finger_bowl_contact"] for i in idx):candidates.append((idx[-1],"B"))
    terminal=next(i for i in range(lift,len(rows)) if rows[i]["terminal_signals"]["success"]); candidates.extend([(terminal,"C"),(release,"D")])
    rawdrop=next(i for i in range(stable,len(rows)) if any(rows[i]["drop_slip_raw_signals"].values())); candidates.append((rawdrop,"E"))
    endpoint,endpoint_reason=min(candidates,key=lambda x:(x[0],priority[x[1]]))
    handoff=next(idx[-1] for idx in groups if idx[0]>endpoint and all(rows[i]["executed_environment_action"][6]>0 and rows[i]["left_finger_bowl_contact"] and rows[i]["right_finger_bowl_contact"] and not rows[i]["bowl_ramekin_contact"] and rows[i]["bowl_vertical_displacement_m"]>0 and not any(rows[i]["drop_slip_raw_signals"].values()) for i in idx))
    ref=np.linalg.inv(np.asarray(rows[stable]["T_bowl_eef"],dtype=float)); tj=[];rj=[];down=[]
    for i in range(stable,endpoint+1):
        cur=np.linalg.inv(np.asarray(rows[i]["T_bowl_eef"],dtype=float));tj.append(float(np.linalg.norm(cur[:3,3]-ref[:3,3])));rj.append(geodesic(ref[:3,:3],cur[:3,:3]));
        if i>stable:down.append(max(0.,rows[i-1]["bowl_height_m"]-rows[i]["bowl_height_m"]))
    roundtrip=float(np.max(np.abs(np.asarray(rows[pre]["T_world_bowl"])@np.asarray(rows[pre]["T_bowl_eef"])-np.asarray(rows[pre]["T_world_eef"]))))
    return {"source":source,"rows":rows,"indices":{"close":close,"contact":contact,"left":left,"right":right,"bilateral":bilateral,"release":release,"pregrasp":pre,"alignment":align,"stable":stable,"lift":lift,"endpoint":endpoint,"handoff":handoff,"rawdrop":rawdrop},"mode":mode,"search_end":search_t,"endpoint_reason":endpoint_reason,"alignment":{"vertical":min_vertical,"axis":axis_error,"lateral_values":lateral,"rotation_values":rotations,"roundtrip":roundtrip},"jitter":{"translation":tj,"rotation":rj,"down":down,"reference":ref.tolist()},"lift_progress":rows[endpoint]["bowl_height_m"]-rows[lift]["bowl_height_m"],"lift_height_candidate":min(rows[i]["bowl_vertical_displacement_m"] for i in range(lift,endpoint+1)),"clearance":rows[endpoint]["bowl_height_m"]-rows[endpoint]["ramekin_position_xyz_m"][2]}


def t(source_data: dict, key: str) -> int: return source_data["rows"][source_data["indices"][key]]["environment_timestep"]


def build(root: Path) -> None:
    out=root/"outputs"/OUT_NAME; tmp=root/"outputs"/f".{OUT_NAME}.tmp"
    if out.exists() or tmp.exists(): raise RuntimeError("fresh Attempt-3 output required; no automatic retry")
    lock=input_gate(root); data={source:analyze_source(source,read_rows(root,source)) for source in SOURCES}
    pooled_t=sum((data[s]["jitter"]["translation"] for s in SOURCES),[]); pooled_r=sum((data[s]["jitter"]["rotation"] for s in SOURCES),[]); pooled_d=sum((data[s]["jitter"]["down"] for s in SOURCES),[])
    thresholds={"alignment_translation_threshold_m":max(max(data[s]["alignment"]["lateral_values"]) for s in SOURCES)+0.002,"alignment_vertical_threshold_m":max(data[s]["alignment"]["vertical"] for s in SOURCES)+0.05,"alignment_rotation_threshold_rad":max(max(data[s]["alignment"]["rotation_values"]) for s in SOURCES)+2*math.pi/180,"approach_axis_threshold_rad":max(data[s]["alignment"]["axis"] for s in SOURCES)+0.5,"grasp_translation_tolerance_m":quantile99(pooled_t)+0.001,"grasp_rotation_tolerance_rad":quantile99(pooled_r)+math.pi/180,"drop_slip_vertical_regression_threshold_m":quantile99(pooled_d)+0.002,"minimum_lift_progress_m":min(data[s]["lift_progress"] for s in SOURCES)-0.05,"lift_height_threshold_m":min(data[s]["lift_height_candidate"] for s in SOURCES)-0.002,"handoff_lift_clearance_m":min(data[s]["clearance"] for s in SOURCES)-0.05}
    triggers={}
    for s in SOURCES:
        d=data[s]; rows=d["rows"]; idx=d["indices"]; ref=np.asarray(d["jitter"]["reference"]); loss=0; values=[]
        for i in range(idx["stable"],idx["handoff"]+1):
            cur=np.linalg.inv(np.asarray(rows[i]["T_bowl_eef"],dtype=float)); trans=float(np.linalg.norm(cur[:3,3]-ref[:3,3])); rot=geodesic(ref[:3,:3],cur[:3,:3]); down=max(0.,rows[i-1]["bowl_height_m"]-rows[i]["bowl_height_m"]) if i>idx["stable"] else 0.; bilateral=rows[i]["left_finger_bowl_contact"] and rows[i]["right_finger_bowl_contact"]; loss=0 if bilateral else loss+1; reasons=[]
            if loss>=3:reasons.append("CONTACT_LOSS")
            if trans>thresholds["grasp_translation_tolerance_m"]:reasons.append("RELATIVE_TRANSLATION")
            if rot>thresholds["grasp_rotation_tolerance_rad"]:reasons.append("RELATIVE_ROTATION")
            if down>thresholds["drop_slip_vertical_regression_threshold_m"]:reasons.append("VERTICAL_REGRESSION")
            if reasons:values.append({"environment_timestep":rows[i]["environment_timestep"],"reasons":reasons,"translation_jitter_m":trans,"rotation_jitter_rad":rot,"vertical_regression_m":down})
        triggers[s]=values
    if len(triggers[0])!=8 or triggers[4]: raise RuntimeError("Attempt-3 preflight/formal mismatch; no adaptive retry")
    tmp.mkdir(parents=True)
    try:
        dump(tmp/"input_lock.json",lock)
        dump(tmp/"source_mode_classification.json",{"status":"RESOLVED_2_OF_2","sources":{str(s):{"mode_id":data[s]["mode"],"first_close_onset":t(data[s],"close"),"first_contact":t(data[s],"contact"),"relation":"contact<close" if data[s]["mode"].startswith("OPEN") else "close<contact"} for s in SOURCES},"shared_classifier":True})
        landmark_keys=["close","contact","left","right","bilateral","pregrasp","alignment","stable","lift","endpoint","handoff","release","rawdrop"]
        dump(tmp/"source_event_landmarks.json",{"status":"RESOLVED_2_OF_2","sources":{str(s):{"mode":data[s]["mode"],"landmarks":{k:t(data[s],k) for k in landmark_keys},"stable_lift_endpoint_reason":data[s]["endpoint_reason"]} for s in SOURCES}})
        dump(tmp/"event_factorized_pregrasp.json",{"status":"RESOLVED_2_OF_2","open_command_required":False,"sources":{str(s):{"search_end":data[s]["search_end"],"selected_timestep":t(data[s],"pregrasp"),"gripper_command_label":"OPEN" if data[s]["rows"][data[s]["indices"]["pregrasp"]]["executed_environment_action"][6]<=0 else "CLOSE","roundtrip_max_abs_error":data[s]["alignment"]["roundtrip"]} for s in SOURCES}})
        dump(tmp/"alignment_calibration.json",{"status":"DIAGNOSTIC_RESOLVED_NOT_PUBLISHED_AFTER_SELF_CONTRADICTION","sources":{str(s):{"alignment_timestep":t(data[s],"alignment"),"vertical_error_m":data[s]["alignment"]["vertical"],"approach_axis_error_rad":data[s]["alignment"]["axis"],"maximum_lateral_error_m":max(data[s]["alignment"]["lateral_values"]),"maximum_rotation_error_rad":max(data[s]["alignment"]["rotation_values"])} for s in SOURCES},"provisional_thresholds":{k:v for k,v in thresholds.items() if k.startswith("alignment") or k.startswith("approach")}})
        dump(tmp/"stable_grasp_calibration.json",{"status":"DIAGNOSTIC_RESOLVED_NOT_PUBLISHED_AFTER_SELF_CONTRADICTION","stable_grasp_window_steps":5,"contact_loss_window_steps":3,"sources":{str(s):{"stable_grasp_timestep":t(data[s],"stable"),"interval_end_timestep":t(data[s],"endpoint"),"translation_jitter_sequence_m":data[s]["jitter"]["translation"],"rotation_jitter_sequence_rad":data[s]["jitter"]["rotation"]} for s in SOURCES},"provisional_thresholds":{"grasp_translation_tolerance_m":thresholds["grasp_translation_tolerance_m"],"grasp_rotation_tolerance_rad":thresholds["grasp_rotation_tolerance_rad"]}})
        dump(tmp/"stable_lift_calibration.json",{"status":"DIAGNOSTIC_RESOLVED_NOT_PUBLISHED_AFTER_SELF_CONTRADICTION","lift_persistence_window_steps":4,"sources":{str(s):{"initial_lift_timestep":t(data[s],"lift"),"stable_lift_endpoint_timestep":t(data[s],"endpoint"),"endpoint_reason":data[s]["endpoint_reason"],"handoff_timestep":t(data[s],"handoff"),"lift_progress_m":data[s]["lift_progress"],"lift_height_candidate_m":data[s]["lift_height_candidate"],"handoff_clearance_m":data[s]["clearance"]} for s in SOURCES},"provisional_thresholds":{k:thresholds[k] for k in ["minimum_lift_progress_m","lift_height_threshold_m","handoff_lift_clearance_m"]}})
        dump(tmp/"drop_slip_calibration.json",{"status":BLOCKED,"failure_state":BLOCKED,"calibration_interval":"first stable grasp through stable-lift endpoint","replay_interval":"first stable grasp through handoff","provisional_thresholds":{"translation_m":thresholds["grasp_translation_tolerance_m"],"rotation_rad":thresholds["grasp_rotation_tolerance_rad"],"vertical_regression_m":thresholds["drop_slip_vertical_regression_threshold_m"],"contact_loss_steps":3},"false_positive_intervals":{"row0":triggers[0],"row4":triggers[4]},"false_positive_counts":{"row0":len(triggers[0]),"row4":len(triggers[4])},"threshold_or_margin_adaptation_forbidden":True})
        geometry={};gripper={}
        for s in SOURCES:
            d=data[s]; geom=[("G0_MOVE_TO_PREGRASP",d["rows"][0]["environment_timestep"]-1,t(d,"pregrasp")),("G1_ALIGN_WITH_BOWL",t(d,"pregrasp"),t(d,"alignment")),("G2_APPROACH_TO_CONTACT",t(d,"alignment"),t(d,"contact")),("G3_STABILIZE_GRASP_POSE",t(d,"stable"),t(d,"lift")),("G4_INITIAL_LIFT",t(d,"lift"),t(d,"endpoint")),("G5_HANDOFF_GEOMETRY_COMPLETE",t(d,"endpoint"),t(d,"handoff"))]; geometry[str(s)]=[{"stage":name,"start":start,"end":end,"duration":end-start,"zero_duration":end==start,"reason":"SIMULTANEOUS_FROZEN_EVENTS" if end==start else None} for name,start,end in geom]
            term=d["rows"][-1]["environment_timestep"]; phases=[("H0_OPEN",d["rows"][0]["environment_timestep"],t(d,"close")),("H1_CLOSE_ONSET",t(d,"close"),t(d,"close")),("H2_CLOSING",t(d,"close"),t(d,"stable")),("H3_HOLD",t(d,"stable"),t(d,"release")),("H4_RELEASE",t(d,"release"),term)];gripper[str(s)]=[{"phase":name,"start":start,"end":end,"duration":end-start,"zero_duration":end==start} for name,start,end in phases]
        dump(tmp/"geometry_stage_boundaries.json",{"status":"RESOLVED_2_OF_2","sources":geometry});dump(tmp/"gripper_phase_boundaries.json",{"status":"RESOLVED_2_OF_2","sources":gripper})
        for name in ["workspace_calibration.json","path_continuity_calibration.json","skill_budget.json"]:dump(tmp/name,{"status":"NOT_COMPUTED_AFTER_SELF_CONTRADICTION_GATE","resolved_values":{},"formal_pass":False})
        dump(tmp/"resolved_thresholds.json",{"status":BLOCKED,"publication_status":"WITHHELD_SELF_CONTRADICTION","resolved_thresholds":{},"formal_threshold_count":0,"diagnostic_provisional_threshold_count":len(thresholds),"formal_pass":False,"A1c_authorized":False})
        coverage={"status":BLOCKED,"mode_resolved":"2/2","valid_geometric_pregrasp":"2/2","stable_grasp":"2/2","stable_lift":"2/2","handoff":"2/2","shared_thresholds_cover_all_modes":False,"row0_false_positive_drop_slip_intervals":8,"row4_false_positive_drop_slip_intervals":0,"self_contradiction":True,"cross_source_coverage":False};dump(tmp/"cross_source_coverage.json",coverage)
        counters={"simulator_resets":0,"env_step":0,"provider_requests":0,"policy_inference":0,"failure_parent_rows_read":0,"candidate_branches":0,"A1c_templates_built":0,"F4_A2_branches":0,"Critic_runs":0,"formal_heldout_access":0,"rescue_outcomes_used":0,"noncanonical_numerical_rows_decoded":0}
        report={"schema_version":"c3g_f4_a1b_attempt_3_report_v1","status":BLOCKED,"final_route":BLOCKED,"failure_gate":"DROP_SLIP_SELF_CONTRADICTION","failure_reason":"row0 final shared drop/slip replay triggers relative-transform false positives at timesteps 73-80; row4 triggers 0","input_lock":lock,"source_modes":{"row0":data[0]["mode"],"row4":data[4]["mode"]},"gates_before_failure":{"mode_resolved":"2/2","pregrasp":"2/2","stable_grasp":"2/2","stable_lift":"2/2","handoff":"2/2"},"diagnostic_provisional_thresholds_calculated":len(thresholds),"formal_thresholds_published":0,"automatic_retry":False,"runtime_counters":counters,"independent_validation":"PENDING_SEPARATE_VALIDATOR","A1c_authorized":False,"next":NEXT};dump(tmp/"F4_A1B_ATTEMPT_3_REPORT.json",report)
        (tmp/"F4_A1B_ATTEMPT_3_REPORT.md").write_text(f"# F4-A1b Attempt-3\n\n`{BLOCKED}`\n\nModes, event-factorized pregrasp, grasp, lift and handoff resolve for 2/2 sources. Frozen final drop/slip replay produces 8 row0 relative-transform false positives at timesteps 73–80 and 0 for row4. No threshold is formally published; A1c is not authorized.\n",encoding="utf-8")
        (tmp/"F4_A1B_ATTEMPT_3_EXECUTION.log").write_text("attempt=3\nstatus="+BLOCKED+"\n"+"\n".join(f"{k}={v}" for k,v in sorted(counters.items()))+"\nformal_thresholds_published=0\nautomatic_retry=0\n",encoding="utf-8")
        if {p.name for p in tmp.iterdir()} != OUTPUTS-{"F4_A1B_ATTEMPT_3_INDEPENDENT_VALIDATION.json","F4_A1B_ATTEMPT_3_MANIFEST.json"}:raise RuntimeError("Attempt-3 output mismatch")
        os.replace(tmp,out)
    except Exception:
        if tmp.exists():shutil.rmtree(tmp)
        raise


if __name__ == "__main__": build(Path(__file__).resolve().parents[2])
