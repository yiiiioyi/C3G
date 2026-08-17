#!/usr/bin/env python3
"""Independent validation of the C3G-Q2-R1 F7 evidence and revised method lock."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/c3g_q2_r1_v1/m0_method_lock";TARGET=OUT/"C3G_Q2_R1_M0_INDEPENDENT_VALIDATION.json"
TREES={"f7_b":"outputs/f7_b_harm_collection_v1","f7_c":"outputs/f7_cd_utility_graph_feasibility_v1","f7_d":"outputs/f7_d_counterfactual_utility_graph_pilot_v1","f7_e":"outputs/f7_e_fixed_duration_rule_v1"}
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("M0 validation exists")
 m=load(OUT/"C3G_Q2_R1_M0_F7_EVIDENCE_MANIFEST.json");p=load(OUT/"C3G_Q2_R1_M0_METHOD_LOCK.json");checks={}
 checks["manifest_self_hash"]=jh({k:v for k,v in m.items() if k!="manifest_sha256"})==m["manifest_sha256"]
 actual=[];trees={}
 for tree,rel in TREES.items():
  rows=[]
  for path in sorted(x for x in (ROOT/rel).rglob("*") if x.is_file()):
   item={"path":str(path.relative_to(ROOT)),"bytes":path.stat().st_size,"sha256":fh(path)};actual.append(item);rows.append(item)
  trees[tree]={"path":rel,"file_count":len(rows),"bytes":sum(x["bytes"] for x in rows),"tree_sha256":jh(rows)}
 checks["all_f7_files_exact"]=actual==m["files"] and trees==m["trees"] and len(actual)==m["file_count"] and sum(x["bytes"] for x in actual)==m["total_bytes"]
 checks["failure_scenes_complete"]=m["failure_scene_files"]==[x for x in actual if any(t in Path(x["path"]).name.upper() for t in ("FAILURE","FAILED","EXIT1"))] and len(m["failure_scene_files"])>0
 checks["method_self_hash"]=jh({k:v for k,v in p.items() if k!="method_lock_sha256"})==p["method_lock_sha256"]
 checks["manifest_bound"]=p["evidence_manifest_sha256"]==fh(OUT/"C3G_Q2_R1_M0_F7_EVIDENCE_MANIFEST.json")
 f=p["frozen_facts"];checks["f7_facts_exact"]=f["f7_b_dataset_pairs"]==288 and f["labels"]=={"Rescue":59,"Harm":35,"Same-success":61,"Same-failure":133,"Unstable":0} and (f["f7_c_route"],f["f7_d_route"],f["f7_e_route"])==("PAIRWISE_UTILITY_FEASIBLE","F7_D_FIXED_DURATION_ONLY","F7_E_SELECTOR_NECESSARY")
 checks["dynamic_and_duration_frozen"]=f["dynamic_handoff"]==f["earliest_resume_prediction"]=="PERMANENTLY_STOPPED" and f["formal_intervention_fraction"]==.5 and f["early_harm_checkpoint"]==.25
 checks["three_contributions_closed"]=len(p["contributions"])==3 and [x["id"] for x in p["contributions"]]==[1,2,3] and all(x["independence"] for x in p["contributions"])
 k=p["generator_v1_k8_semantics"];checks["k8_base_semantics_exact"]=k["slot_0"].startswith("Base anchor") and k["slots_1_to_7"].startswith("seven immutable") and k["matrix_arms_per_parent"]==8 and not k["mutation_permitted"]
 checks["online_framework_exact"]=len(p["online_framework"])==7 and "25%" in p["online_framework"][3] and "0.50" in p["online_framework"][5]
 checks["global_boundaries_exact"]=all(v is True for k,v in p["global_boundaries"].items() if k in {"simulation_only","protocol_threshold_route_freeze_before_outcome","outcome_blind_parent_bank_slot_selection","locked_once_after_full_method_freeze"}) and all(v is False for k,v in p["global_boundaries"].items() if k in {"local_pi05_load_or_training","world_model","online_rl","visual_large_model","automatic_retry"})
 checks["all_stage_contracts_present"]=set(p["stage_contracts"])=={f"M{i}" for i in range(1,10)}
 checks["publication_routes_frozen"]=p["publication_routes"]["precedence"]==["ROUTE_A","ROUTE_B","ROUTE_C","NO_PUBLICATION_ROUTE"] and p["publication_routes"]["negative_result_preservation"].startswith("F7")
 checks["zero_execution"]=all(v==0 for v in p["execution_counters"].values()) and f["calibration"]==f["locked"]=="NOT_ACCESSED"
 status="PASS" if all(checks.values()) else "FAIL";r={"schema_version":"c3g_q2_r1_m0_validation_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"recomputed":{"file_count":len(actual),"total_bytes":sum(x["bytes"] for x in actual),"failure_scene_files":len(m["failure_scene_files"])},"validation_execution":{"simulator":0,"env_step":0,"provider":0,"training":0,"calibration":0,"locked":0}};r["validation_sha256"]=jh(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}","files":len(actual)},sort_keys=True))
 if status!="PASS":raise RuntimeError("M0 validation failed")
if __name__=="__main__":main()
