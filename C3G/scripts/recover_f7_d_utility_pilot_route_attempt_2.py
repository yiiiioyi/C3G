#!/usr/bin/env python3
"""Freeze dependency-closed outcome-blind F7-D recovery attempt-2."""
import hashlib,json,math,os
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];F6=ROOT/"outputs/f6_r2_task5_geometry_generalization";B=ROOT/"outputs/f7_b_harm_collection_v1";OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_PROTOCOL.json"
FAMILIES=("OBJECT_CENTRIC_GEOMETRY_K8","WORLD_FRAME_GEOMETRY_K8","MAGNITUDE_MATCHED_BLIND_K8","OLD_TEMPORAL_RESIDUAL_K8");BLIND="MAGNITUDE_MATCHED_BLIND_K8";OC="OBJECT_CENTRIC_GEOMETRY_K8"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def one(v,x):return [float(v==z) for z in x]
def vector(r,m):
 s=m[r["candidate_index"]];v=s.get("variant") or {};d=r["descriptor"];blind=np.asarray(d.get("unit_directions_translation_rotation",[]),dtype=float);bs=[0.]*6 if blind.size==0 else np.mean(np.abs(blind),axis=0).reshape(-1).tolist();slot=d.get("frozen_protocol_slot",{})
 return np.asarray(one(r["family_id"],FAMILIES)+[r["candidate_index"]/7]+one(s["mode"],["CONTACT_THEN_CLOSE","PRECLOSE_THEN_CONTACT"])+[r["maximum_intervention_duration"]/400,len(d.get("geometric_targets",[]))/6,float(v.get("contact_z_offset_m",0)),float(v.get("pregrasp_z_offset_m",0)),float(v.get("wrist_yaw_rad",0)),float(v.get("lift_scale",1)-1),float(v.get("extra_hold_steps",0))/10,float(slot.get("amplitude",0)),*bs])
def reachable(a,b):
 blind=[r for r in (a,b) if r["family_id"]==BLIND]
 if not blind:return True
 return len(blind)==1 and any(r["family_id"]==OC and r["candidate_index"]==blind[0]["candidate_index"] for r in (a,b))
def choose(row,mapping,matrix):
 pool=sorted([r for r in mapping if r["canonical_row"]==row and r["candidate_index"]>0],key=lambda r:r["coordinate_id"]);choices=[]
 for i in range(len(pool)):
  for k in range(i+1,len(pool)):
   if reachable(pool[i],pool[k]):choices.append((-float(np.linalg.norm(vector(pool[i],matrix)-vector(pool[k],matrix))),pool[i]["coordinate_id"],pool[k]["coordinate_id"],pool[i],pool[k]))
 if not choices:raise RuntimeError("no reachable candidate pair")
 return sorted(choices,key=lambda x:x[:3])[0],len(pool),len(choices)
def main():
 if TARGET.exists():raise RuntimeError("attempt-2 exists")
 failure=load(OUT/"F7_D_PILOT_FAILURE_LOCK.json");old=load(OUT/"F7_D_PILOT_SELECTION.json");r2=load(OUT/"F7_D_PILOT_PROTOCOL_REVISION_2.json")
 if failure["completed_rows"]!=0 or "paired OC action reference missing" not in failure["error"]:raise RuntimeError("failure scene mismatch")
 fm=lines(F6/"candidate_family_mapping.jsonl");sm=lines(B/"F7_B_HARM_CANDIDATE_MAPPING.jsonl");matrix={r["candidate_index"]:r for r in load(ROOT/"outputs/f4_task5_generator_go_no_go/candidate_matrix.json")["descriptors"]};pairs=[];mapping=[]
 for side,parents,source in (("BASE_FAILURE",old["failure_parents"],fm),("BASE_SUCCESS",old["success_parents"],sm)):
  for parent in parents:
   best,pool,reachable_count=choose(parent,source,matrix)
   for rank,row in enumerate((best[3],best[4])):
    pair={"base_side":side,"canonical_row":parent,"family_id":row["family_id"],"candidate_index":row["candidate_index"],"coordinate_id":row["coordinate_id"],"coordinate_sha256":row["coordinate_sha256"],"full_duration_steps":row["maximum_intervention_duration"],"descriptor_distance_pair":-best[0],"descriptor_pool_size":pool,"reachable_pair_count":reachable_count,"representative_rank":rank,"candidate_outcome_fields_read":0};pairs.append(pair)
    for fraction in (.1,.25,.5,.75,1.0):
     x=dict(row);x["handoff_fraction"]=fraction;x["full_duration_steps"]=row["maximum_intervention_duration"];x["maximum_intervention_duration"]=max(1,math.ceil(row["maximum_intervention_duration"]*fraction));x["candidate_outcome_fields_read"]=0;x.pop("coordinate_sha256",None);x["coordinate_sha256"]=jh(x);mapping.append(x)
 if len(pairs)!=12 or len(mapping)!=60 or not all(reachable(*[r for r in [next(x for x in (fm+sm) if x["coordinate_id"]==p["coordinate_id"]),next(x for x in (fm+sm) if x["coordinate_id"]==q["coordinate_id"])]]) for p,q in zip(pairs[::2],pairs[1::2])):raise RuntimeError("recovery selection invalid")
 failed_dirs=sorted(str(p.relative_to(ROOT)) for p in (OUT/"branches").rglob("*") if p.is_file());scene={"failure_lock_sha256":fh(OUT/"F7_D_PILOT_FAILURE_LOCK.json"),"runner_log_sha256":fh(OUT/"runner.log"),"completed_formal_rows":0,"pre_step_simulator_resets":1,"env_steps":0,"provider_requests":0,"failed_files":failed_dirs,"automatic_retry":False}
 protocol={"schema_version":"c3g_f7_d_utility_pilot_recovery_attempt_2_v1","status":"F7_D_UTILITY_PILOT_RECOVERY_ATTEMPT_2_PREREGISTERED_NOT_RUN","supersedes_revision_2_sha256":fh(OUT/"F7_D_PILOT_PROTOCOL_REVISION_2.json"),"failure_scene":scene,"unchanged":{"parents":{"failure":old["failure_parents"],"success":old["success_parents"]},"handoff_fractions":[.1,.25,.5,.75,1.0],"repeats":3,"formal":180,"new":180,"snapshots":180,"gate":r2["unchanged_revision_1"]["unchanged"]["gate"],"route_precedence":r2["unchanged_revision_1"]["unchanged"]["route_precedence"],"forbidden":r2["unchanged_revision_1"]["unchanged"]["forbidden"]},"selection_revision":{"rule":"maximum descriptor-distance pair among dependency-closed reachable pairs","blind_dependency":"Blind(family,index) requires paired OC(same index) in the selected pair and executes after OC","candidate_outcome_fields_read":0,"pairs":pairs},"execution":{"namespace":"recovery_attempt_2","formal":180,"completed_prefix_reused":0,"failed_attempt_branch_rerun":0,"prior_pre_step_resets":1,"expected_new_resets":180,"automatic_retry":False},"mapping_rows":60};protocol["protocol_sha256"]=jh(protocol)
 for name,value in (("F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json",{"schema_version":"c3g_f7_d_recovery_selection_v1","status":"FROZEN_DEPENDENCY_CLOSED_OUTCOME_BLIND","pairs":pairs,"selection_sha256":jh(pairs)}),("F7_D_PILOT_RECOVERY_ATTEMPT_2_PROTOCOL.json",protocol)):
  path=OUT/name;tmp=path.with_name("."+path.name+".tmp");tmp.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n");os.replace(tmp,path)
 path=OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_MAPPING.jsonl";tmp=path.with_name("."+path.name+".tmp");tmp.write_bytes(b"".join(canon(r)+b"\n" for r in mapping));os.replace(tmp,path)
 print(json.dumps({"status":protocol["status"],"pairs":[(r["canonical_row"],r["family_id"],r["candidate_index"]) for r in pairs],"formal":180,"prior_reset":1},sort_keys=True))
if __name__=="__main__":main()
