#!/usr/bin/env python3
"""Independent Attempt-3 self-contradiction validator."""
import hashlib,json,math
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f4_a1b_threshold_calibration_attempt_3"
BLOCKED="F4_A1B_BLOCKED_CALIBRATION_SELF_CONTRADICTION"
EXPECTED={"input_lock.json","source_mode_classification.json","source_event_landmarks.json","event_factorized_pregrasp.json","alignment_calibration.json","stable_grasp_calibration.json","stable_lift_calibration.json","drop_slip_calibration.json","geometry_stage_boundaries.json","gripper_phase_boundaries.json","workspace_calibration.json","path_continuity_calibration.json","skill_budget.json","resolved_thresholds.json","cross_source_coverage.json","F4_A1B_ATTEMPT_3_REPORT.json","F4_A1B_ATTEMPT_3_REPORT.md","F4_A1B_ATTEMPT_3_INDEPENDENT_VALIDATION.json","F4_A1B_ATTEMPT_3_MANIFEST.json","F4_A1B_ATTEMPT_3_EXECUTION.log"}
def h(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def hj(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def load(p):return json.loads(Path(p).read_text())
def dump(p,x):Path(p).write_text(json.dumps(x,indent=2,sort_keys=True)+"\n")
def geo(a,b):return math.acos(float(np.clip((np.trace(a.T@b)-1)/2,-1,1)))
def q(x):return float(np.quantile(np.asarray(x),.99,method="linear"))
def rows(s):return [json.loads(x) for x in (ROOT/f"outputs/f4_a1a_raw_success_collection/rollouts/row-{s:02d}/repeat-0/step_object_rows.jsonl").read_text().splitlines()]

def independent(s):
 R=rows(s);close=next(i for i,r in enumerate(R) if r["executed_environment_action"][6]>0 and (i==0 or R[i-1]["executed_environment_action"][6]<=0));contact=next(i for i,r in enumerate(R) if r["eef_bowl_contact"]);ct,kt=R[contact]["environment_timestep"],R[close]["environment_timestep"];mode="SIMULTANEOUS_CLOSE_CONTACT" if ct==kt else "OPEN_CONTACT_THEN_CLOSE" if ct<kt else "PRECLOSE_THEN_CONTACT";end_t=min(ct,kt)-1;end=next(i for i,r in enumerate(R) if r["environment_timestep"]==end_t);pre=None
 for i in range(end,-1,-1):
  w=R[max(0,i-4):i+1];mono=all(w[j+1]["eef_to_bowl_distance_m"]-w[j]["eef_to_bowl_distance_m"]<=.0001 for j in range(len(w)-1));suffix=R[i+1:contact+1];continuous=all(suffix[j]["environment_timestep"]==R[i]["environment_timestep"]+j+1 for j in range(len(suffix))) and all(not x["eef_bowl_contact"] for x in R[i:contact]) and R[contact]["eef_bowl_contact"]
  if not R[i]["eef_bowl_contact"] and R[i]["all_registered_se3_valid"] and mono and continuous:pre=i;break
 eligible=[r["executed_environment_action"][6]>0 and r["left_finger_bowl_contact"] and r["right_finger_bowl_contact"] and not any(r["drop_slip_raw_signals"].values()) for r in R];stable=next(i+4 for i in range(len(R)-4) if all(eligible[i:i+5]));lift=next(i for i in range(stable,len(R)-3) if all(R[k]["executed_environment_action"][6]>0 and R[k]["left_finger_bowl_contact"] and R[k]["right_finger_bowl_contact"] and not R[k]["bowl_ramekin_contact"] and R[k]["bowl_vertical_displacement_m"]>0 and not any(R[k]["drop_slip_raw_signals"].values()) for k in range(i,i+4)));groups=[]
 for d in sorted({r["decision_index"] for r in R}):
  idx=[i for i,r in enumerate(R) if r["decision_index"]==d]
  if len(idx)==10 and [R[i]["prefix_offset"] for i in idx]==list(range(10)) and idx[0]>lift:groups.append(idx)
 cand=[]
 for idx in groups:
  if R[idx[-1]]["bowl_height_m"]-R[idx[0]-1]["bowl_height_m"]<=.05:cand.append((idx[-1],"A"))
  if all(R[i]["bowl_to_plate_distance_m"]<R[i-1]["bowl_to_plate_distance_m"] for i in idx) and all(R[i]["left_finger_bowl_contact"] and R[i]["right_finger_bowl_contact"] for i in idx):cand.append((idx[-1],"B"))
 release=next(i for i in range(close+1,len(R)) if R[i]["executed_environment_action"][6]<=0 and R[i-1]["executed_environment_action"][6]>0);terminal=next(i for i in range(lift,len(R)) if R[i]["terminal_signals"]["success"]);rawdrop=next(i for i in range(stable,len(R)) if any(R[i]["drop_slip_raw_signals"].values()));cand += [(terminal,"C"),(release,"D"),(rawdrop,"E")];priority={"E":0,"C":1,"D":2,"A":3,"B":4};endpoint,reason=min(cand,key=lambda x:(x[0],priority[x[1]]));handoff=next(idx[-1] for idx in groups if idx[0]>endpoint and all(R[i]["executed_environment_action"][6]>0 and R[i]["left_finger_bowl_contact"] and R[i]["right_finger_bowl_contact"] and not R[i]["bowl_ramekin_contact"] and R[i]["bowl_vertical_displacement_m"]>0 and not any(R[i]["drop_slip_raw_signals"].values()) for i in idx));ref=np.linalg.inv(np.asarray(R[stable]["T_bowl_eef"]));tj=[];rj=[];downs=[]
 for i in range(stable,endpoint+1):
  T=np.linalg.inv(np.asarray(R[i]["T_bowl_eef"]));tj.append(float(np.linalg.norm(T[:3,3]-ref[:3,3])));rj.append(geo(ref[:3,:3],T[:3,:3]));
  if i>stable:downs.append(max(0.,R[i-1]["bowl_height_m"]-R[i]["bowl_height_m"]))
 return {"R":R,"mode":mode,"close":close,"contact":contact,"pre":pre,"stable":stable,"lift":lift,"endpoint":endpoint,"reason":reason,"handoff":handoff,"ref":ref,"tj":tj,"rj":rj,"downs":downs}

def main():
 preclose=EXPECTED-{"F4_A1B_ATTEMPT_3_INDEPENDENT_VALIDATION.json","F4_A1B_ATTEMPT_3_MANIFEST.json"}
 if {p.name for p in OUT.iterdir()}!=preclose:raise RuntimeError("fresh builder output required")
 d={s:independent(s) for s in (0,4)};tt=sum((d[s]["tj"] for s in d),[]);rr=sum((d[s]["rj"] for s in d),[]);dd=sum((d[s]["downs"] for s in d),[]);thr=(q(tt)+.001,q(rr)+math.pi/180,q(dd)+.002);triggers={}
 for s,x in d.items():
  R=x["R"];loss=0;found=[]
  for i in range(x["stable"],x["handoff"]+1):
   T=np.linalg.inv(np.asarray(R[i]["T_bowl_eef"]));tv=float(np.linalg.norm(T[:3,3]-x["ref"][:3,3]));rv=geo(x["ref"][:3,:3],T[:3,:3]);dv=max(0.,R[i-1]["bowl_height_m"]-R[i]["bowl_height_m"]) if i>x["stable"] else 0;loss=0 if R[i]["left_finger_bowl_contact"] and R[i]["right_finger_bowl_contact"] else loss+1;reasons=[]
   if loss>=3:reasons.append("CONTACT_LOSS")
   if tv>thr[0]:reasons.append("RELATIVE_TRANSLATION")
   if rv>thr[1]:reasons.append("RELATIVE_ROTATION")
   if dv>thr[2]:reasons.append("VERTICAL_REGRESSION")
   if reasons:found.append(R[i]["environment_timestep"])
  triggers[s]=found
 report=load(OUT/"F4_A1B_ATTEMPT_3_REPORT.json");drop=load(OUT/"drop_slip_calibration.json");resolved=load(OUT/"resolved_thresholds.json");modes=load(OUT/"source_mode_classification.json");land=load(OUT/"source_event_landmarks.json")
 execution=load(ROOT/"F4_A1B_ATTEMPT_3_EXECUTION_PROTOCOL.json")
 checks={
  "locked_inputs_exact":all(h(ROOT/p)==x for p,x in execution["locked_input_sha256"].items()),"locked_sources_exact":all(h(ROOT/p)==x for p,x in execution["locked_source_sha256"].items()),
  "only_two_canonical_sources":report["input_lock"]["canonical_numerical_sources"]==2 and report["input_lock"]["noncanonical_numerical_rows_decoded"]==0,
  "modes_independent_exact":d[0]["mode"]=="OPEN_CONTACT_THEN_CLOSE" and d[4]["mode"]=="PRECLOSE_THEN_CONTACT" and modes["sources"]["0"]["mode_id"]==d[0]["mode"] and modes["sources"]["4"]["mode_id"]==d[4]["mode"],
  "pregrasp_independent_2_of_2":d[0]["R"][d[0]["pre"]]["environment_timestep"]==36 and d[4]["R"][d[4]["pre"]]["environment_timestep"]==35,
  "stable_lift_handoff_independent":tuple(d[0]["R"][d[0][k]]["environment_timestep"] for k in ["stable","lift","endpoint","handoff"])==(54,54,70,80) and tuple(d[4]["R"][d[4][k]]["environment_timestep"] for k in ["stable","lift","endpoint","handoff"])==(53,53,70,80) and d[0]["reason"]==d[4]["reason"]=="B",
  "shared_jitter_thresholds_recomputed":abs(drop["provisional_thresholds"]["translation_m"]-thr[0])<1e-12 and abs(drop["provisional_thresholds"]["rotation_rad"]-thr[1])<1e-12 and abs(drop["provisional_thresholds"]["vertical_regression_m"]-thr[2])<1e-12,
  "self_contradiction_independent_exact":triggers[0]==list(range(73,81)) and triggers[4]==[] and drop["false_positive_counts"]=={"row0":8,"row4":0},
  "published_landmarks_match":land["sources"]["0"]["landmarks"]["stable"]==54 and land["sources"]["4"]["landmarks"]["pregrasp"]==35,
  "formal_thresholds_withheld":resolved["resolved_thresholds"]=={} and resolved["formal_threshold_count"]==0 and not resolved["formal_pass"],
  "downstream_not_computed":all(load(OUT/name)["resolved_values"]=={} for name in ["workspace_calibration.json","path_continuity_calibration.json","skill_budget.json"]),
  "failure_route_exact":report["status"]==BLOCKED and report["failure_gate"]=="DROP_SLIP_SELF_CONTRADICTION" and not report["A1c_authorized"],
  "runtime_boundaries_zero":all(x==0 for x in report["runtime_counters"].values()),"automatic_retry_false":report["automatic_retry"] is False,
  "builder_files_exact":{p.name for p in OUT.iterdir()}==preclose}
 status="F4_A1B_ATTEMPT_3_BLOCKED_RESULT_INDEPENDENTLY_VALIDATED" if all(checks.values()) else "F4_A1B_ATTEMPT_3_INDEPENDENT_VALIDATION_FAIL";val={"schema_version":"c3g_f4_a1b_attempt_3_independent_validation_v1","status":status,"independent_implementation":True,"imports_builder":False,"checks":checks,"passed":sum(checks.values()),"total":len(checks),"failed_checks":[k for k,v in checks.items() if not v]}
 if not all(checks.values()):dump(OUT/"F4_A1B_ATTEMPT_3_INDEPENDENT_VALIDATION.json",val);return 1
 report["independent_validation"]=status;report["independent_validation_checks"]=f"{len(checks)}/{len(checks)}";dump(OUT/"F4_A1B_ATTEMPT_3_REPORT.json",report);(OUT/"F4_A1B_ATTEMPT_3_REPORT.md").write_text(f"# F4-A1b Attempt-3\n\n`{BLOCKED}`\n\nIndependent validation: `{status}` ({len(checks)}/{len(checks)}). Row0 has 8 frozen-rule false positives at timesteps 73–80; row4 has 0. Formal thresholds are withheld and A1c is not authorized.\n");dump(OUT/"F4_A1B_ATTEMPT_3_INDEPENDENT_VALIDATION.json",val)
 nonmanifest=EXPECTED-{"F4_A1B_ATTEMPT_3_MANIFEST.json"};manifest={"schema_version":"c3g_f4_a1b_attempt_3_manifest_v1","status":BLOCKED,"files_sha256":{n:h(OUT/n) for n in sorted(nonmanifest)},"expected_total_files_including_manifest":20,"files_exact":True};manifest["manifest_sha256"]=hj(manifest);dump(OUT/"F4_A1B_ATTEMPT_3_MANIFEST.json",manifest);final=load(OUT/"F4_A1B_ATTEMPT_3_MANIFEST.json")
 if {p.name for p in OUT.iterdir()}!=EXPECTED or hj({k:v for k,v in final.items() if k!="manifest_sha256"})!=final["manifest_sha256"] or not all(h(OUT/p)==x for p,x in final["files_sha256"].items()):raise RuntimeError("manifest closure failed")
 return 0
if __name__=="__main__":raise SystemExit(main())
