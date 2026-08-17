#!/usr/bin/env python3
"""Independent validation of M1 workload, reuse identities, gates, and hard stops."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/c3g_q2_r1_v1/m1_fixed_duration_k8";TARGET=OUT/"C3G_Q2_R1_M1_PROTOCOL_INDEPENDENT_VALIDATION.json"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 p=load(OUT/"C3G_Q2_R1_M1_PROTOCOL.json");inv=load(OUT/"C3G_Q2_R1_M1_REUSE_INVENTORY.json");w=lines(OUT/"C3G_Q2_R1_M1_WORKLOAD.jsonl");checks={}
 checks["protocol_self_hash"]=jh({k:v for k,v in p.items() if k!="protocol_sha256"})==p["protocol_sha256"]
 checks["m0_authority_exact"]=p["m0"]=={"method_lock_sha256":fh(ROOT/"outputs/c3g_q2_r1_v1/m0_method_lock/C3G_Q2_R1_M0_METHOD_LOCK.json"),"validation_sha256":fh(ROOT/"outputs/c3g_q2_r1_v1/m0_method_lock/C3G_Q2_R1_M0_INDEPENDENT_VALIDATION.json")}
 parents=[6,9,13,18,19,20,24,26,28,31,35,49];checks["parents_complete_outcome_blind"]=p["parent_inventory"]["parents"]==parents and p["parent_inventory"]["base_failure"]==[9,18,19,26,28,31] and p["parent_inventory"]["base_success"]==[6,13,20,24,35,49]
 checks["k8_semantics_exact"]=p["k8_semantics"]=={"family_id":"OBJECT_CENTRIC_GEOMETRY_K8","slot_0":"Base anchor, zero intervention","slots_1_to_7":"immutable Generator V1 interventions","arm_count":8,"no_ninth_duplicate_base":True}
 checks["workload_coordinates_exact"]=len(w)==96 and {(x["canonical_row"],x["candidate_index"]) for x in w}=={(r,c) for r in parents for c in range(8)} and all(x["formal_fraction"]==.5 and x["maximum_intervention_duration"]==(0 if x["candidate_index"]==0 else (x["full_duration_steps"]+1)//2) and jh({k:v for k,v in x.items() if k!="m1_coordinate_sha256"})==x["m1_coordinate_sha256"] for x in w)
 checks["workload_counts_exact"]=p["execution"]["formal_branches"]==288 and p["execution"]["reuse_branches"]==72 and p["execution"]["new_branches"]==216 and p["execution"]["new_candidate_indices"]==[2,3,4,5,6,7]
 checks["reuse_self_hash"]=jh(inv["rows"])==inv["reuse_sha256"] and len(inv["rows"])==72
 reuse_ok=True
 for x in inv["rows"]:
  d=ROOT/x["source_directory"];summary=load(d/"branch_summary.json");reuse_ok &= fh(d/"branch_summary.json")==x["branch_summary_sha256"] and fh(d/"branch_manifest.json")==x["branch_manifest_sha256"] and summary["canonical_row"]==x["canonical_row"] and summary["candidate_index"]==x["candidate_index"] and summary["repeat"]==x["repeat"] and summary["service_identity_sha256"]=="ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64" and jh(x["execution_identity"])==x["execution_identity_sha256"]
 checks["reuse_sources_exact"]=reuse_ok and {(x["canonical_row"],x["candidate_index"],x["repeat"]) for x in inv["rows"]}=={(r,c,k) for r in parents for c in [0,1] for k in range(3)}
 checks["candidate1_duration_exact"]=all(x["execution_identity"]["maximum_intervention_duration"]==46 for x in inv["rows"] if x["candidate_index"]==1)
 checks["gates_frozen_before_outcome"]=p["m2_gate"]=={"minimum_stable_rescue_parents":2,"minimum_parent_specific_alternative_parents":1,"minimum_candidate_dependent_parents":2,"required":"all three clauses and 96/96 stable arms"} and len(p["route_precedence"])==4
 checks["parent_split_boundary_exact"]=p["m2_split_boundary"].startswith("all future M2 train/test folds grouped by canonical_row")
 source_paths={"generator_protocol":"protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json","mapping_builder":"c3g/experiments/f6_r2_protocol.py","failure_mapping":"outputs/f6_r2_task5_geometry_generalization/candidate_family_mapping.jsonl","historical_success_k4_mapping":"outputs/f7_b_harm_collection_v1/F7_B_HARM_CANDIDATE_MAPPING.jsonl","success_parent_inventory":"outputs/f7_b_harm_collection_v1/F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json","source_graph_row0":"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json","source_graph_row4":"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json","f7_dataset":"outputs/f7_b_harm_collection_v1/counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json"}
 checks["source_hashes_exact"]=all(fh(ROOT/path)==p["sources_sha256"][name] for name,path in source_paths.items()) and p["success_full_mapping_derivation"]=={"method":"frozen build_mapping over already-frozen six success parent snapshots","coordinates":192,"oc_coordinates":48,"candidate_outcome_fields_read":0}
 checks["forbidden_zero"]=all(v==0 for v in p["forbidden"].values()) and not p["execution"]["automatic_retry"]
 status="PASS" if all(checks.values()) else "FAIL";r={"schema_version":"c3g_q2_r1_m1_protocol_validation_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"recomputed":{"formal":288,"reuse":72,"new":216},"validation_execution":{"simulator":0,"env_step":0,"provider":0,"training":0,"calibration":0,"locked":0}};r["validation_sha256"]=jh(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}"},sort_keys=True))
 if status!="PASS":raise RuntimeError("M1 validation failed")
if __name__=="__main__":main()
