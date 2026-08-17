#!/usr/bin/env python3
"""Independent zero-execution validator for F7-D pilot preregistration."""
import hashlib,json,math,os
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];F6=ROOT/"outputs/f6_r2_task5_geometry_generalization";B=ROOT/"outputs/f7_b_harm_collection_v1";C=ROOT/"outputs/f7_cd_utility_graph_feasibility_v1";OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_T0_INDEPENDENT_VALIDATION.json"
FAMILIES=("OBJECT_CENTRIC_GEOMETRY_K8","WORLD_FRAME_GEOMETRY_K8","MAGNITUDE_MATCHED_BLIND_K8","OLD_TEMPORAL_RESIDUAL_K8");BINS=("FAR_GEOMETRY","MID_GEOMETRY","NEAR_GEOMETRY")
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def sh(d,f):return jh({k:v for k,v in d.items() if k!=f})==d[f]
def one(v,x):return [float(v==z) for z in x]
def vector(r,m):
 s=m[r["candidate_index"]];v=s.get("variant") or {};d=r["descriptor"];blind=np.asarray(d.get("unit_directions_translation_rotation",[]),dtype=float);bs=[0.]*6 if blind.size==0 else np.mean(np.abs(blind),axis=0).reshape(-1).tolist();slot=d.get("frozen_protocol_slot",{})
 return np.asarray(one(r["family_id"],FAMILIES)+[r["candidate_index"]/7]+one(s["mode"],["CONTACT_THEN_CLOSE","PRECLOSE_THEN_CONTACT"])+[r["maximum_intervention_duration"]/400,len(d.get("geometric_targets",[]))/6,float(v.get("contact_z_offset_m",0)),float(v.get("pregrasp_z_offset_m",0)),float(v.get("wrist_yaw_rad",0)),float(v.get("lift_scale",1)-1),float(v.get("extra_hold_steps",0))/10,float(slot.get("amplitude",0)),*bs])
def selected(parents):
 out=[]
 for b in BINS:
  e=sorted([r for r in parents if r["geometry_bin"]==b and r not in out],key=lambda r:(r["geometry_fingerprint"],r["canonical_row"]))
  if e and len(out)<3:out.append(e[0])
 out+=sorted([r for r in parents if r not in out],key=lambda r:(r["geometry_fingerprint"],r["canonical_row"]))[:3-len(out)];return [r["canonical_row"] for r in out]
def main():
 if TARGET.exists():raise RuntimeError("T0 validation exists")
 p=load(OUT/"F7_D_PILOT_PROTOCOL.json");s=load(OUT/"F7_D_PILOT_SELECTION.json");partial=lines(OUT/"F7_D_PARTIAL_MAPPING.jsonl");dataset=load(B/"counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json")["rows"];rescue={r["canonical_row"] for r in dataset if r["label"]=="STABLE_RESCUE"};harm={r["canonical_row"] for r in dataset if r["label"]=="STABLE_HARM"};fi=[r for r in load(F6/"selected_parent_inventory.json")["rows"] if r["split"]=="discovery" and r["canonical_row"] in rescue];si=[r for r in load(B/"F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"] if r["canonical_row"] in harm];fm=lines(F6/"candidate_family_mapping.jsonl");sm=lines(B/"F7_B_HARM_CANDIDATE_MAPPING.jsonl");matrix={r["candidate_index"]:r for r in load(ROOT/"outputs/f4_task5_generator_go_no_go/candidate_matrix.json")["descriptors"]}
 checks={"protocol_hash":sh(p,"protocol_sha256"),"selection_hash":jh(s["pairs"])==s["selection_sha256"],"offline_authority":load(C/"F7_C_UTILITY_GRAPH_INDEPENDENT_VALIDATION.json")["status"]=="PASS" and load(C/"F7_C_UTILITY_GRAPH_ROUTE.json")["status"] in ("PAIRWISE_UTILITY_FEASIBLE","PREFIX_RESPONSE_FEASIBLE"),"parents_recomputed":s["failure_parents"]==selected(fi) and s["success_parents"]==selected(si),"pair_count":len(s["pairs"])==len(p["pairs"])==12,"parent_pair_inventory":len({(r["base_side"],r["canonical_row"]) for r in s["pairs"]})==6 and all(sum(q["base_side"]==r["base_side"] and q["canonical_row"]==r["canonical_row"] for q in s["pairs"])==2 for r in s["pairs"]),"outcome_blind_candidates":all(r["candidate_outcome_fields_read"]==0 for r in s["pairs"]),"workload":p["workload"]=={"parents":6,"pairs":12,"handoff_fractions":[.1,.25,.5,.75,1.0],"repeats":3,"formal":180,"new":144,"reuse_full_fraction":36,"simulator_resets_expected":144},"partial_count":len(partial)==48,"partial_fractions":sorted({r["handoff_fraction"] for r in partial})==[.1,.25,.5,.75],"forbidden_zero":all(v==0 for v in p["forbidden"].values())}
 max_ok=True
 for pairgroup in {(r["base_side"],r["canonical_row"]) for r in s["pairs"]}:
  side,row=pairgroup;mapping=fm if side=="BASE_FAILURE" else sm;pool=sorted([r for r in mapping if r["canonical_row"]==row and r["candidate_index"]>0],key=lambda r:r["coordinate_id"]);allpairs=[]
  for i in range(len(pool)):
   for j in range(i+1,len(pool)):allpairs.append((-float(np.linalg.norm(vector(pool[i],matrix)-vector(pool[j],matrix))),pool[i]["coordinate_id"],pool[j]["coordinate_id"]))
  best=sorted(allpairs)[0];actual=sorted(r["coordinate_id"] for r in s["pairs"] if r["base_side"]==side and r["canonical_row"]==row);max_ok &= actual==[best[1],best[2]]
 checks["candidate_max_distance_recomputed"]=max_ok
 partial_ok=True
 source={(r["canonical_row"],r["family_id"],r["candidate_index"]):r for r in fm+sm}
 for r in partial:
  x=source[(r["canonical_row"],r["family_id"],r["candidate_index"])];partial_ok &= r["maximum_intervention_duration"]==max(1,math.ceil(x["maximum_intervention_duration"]*r["handoff_fraction"])) and r["full_duration_steps"]==x["maximum_intervention_duration"] and jh({k:v for k,v in r.items() if k!="coordinate_sha256"})==r["coordinate_sha256"]
 checks["partial_mapping_recomputed"]=partial_ok
 checks["source_hashes"] = p["source_hashes"]["runner"]==fh(ROOT/"c3g/experiments/f6_r2_execution.py") and p["source_hashes"]["offline_route"]==fh(C/"F7_C_UTILITY_GRAPH_ROUTE.json")
 checks["no_execution_outputs"]=not (OUT/"branches").exists() and not (OUT/"F7_D_PILOT_COMPLETION.json").exists()
 v={"schema_version":"c3g_f7_d_pilot_t0_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError([k for k,v in checks.items() if not v])
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","formal":180,"new":144,"reuse":36},sort_keys=True))
if __name__=="__main__":main()
