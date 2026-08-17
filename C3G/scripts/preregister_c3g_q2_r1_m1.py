#!/usr/bin/env python3
"""Freeze the M1 Base-anchored K8 fixed-duration matrix and exact reuse inventory."""
import hashlib,json,math,os,tempfile,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/"outputs/c3g_q2_r1_v1";OUT=BASE/"m1_fixed_duration_k8"
sys.path.insert(0,str(ROOT))
from c3g.experiments.f6_r2_protocol import build_mapping
F6=ROOT/"outputs/f6_r2_task5_geometry_generalization";B=ROOT/"outputs/f7_b_harm_collection_v1";D=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1/recovery_attempt_3";E=ROOT/"outputs/f7_e_fixed_duration_rule_v1"
FAMILY="OBJECT_CENTRIC_GEOMETRY_K8";PILOT={6,9,26,31,35,49};EXPECTED_ID="ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def semantic(row,descriptor_hash):return {"canonical_row":row["canonical_row"],"family_id":row["family_id"],"candidate_index":row["candidate_index"],"repeat":row["repeat"],"parent_state_closure_sha256":row["parent_state_closure_sha256"],"parent_observation_sha256":row["parent_observation_sha256"],"service_identity_sha256":row["service_identity_sha256"],"maximum_intervention_duration":row["maximum_intervention_duration"],"descriptor_sha256":descriptor_hash,"continuation":"frozen pi0.5 / prefix 10 / horizon 400 / seed 0"}
def main():
 if OUT.exists():raise RuntimeError("M1 protocol exists")
 m0=load(BASE/"m0_method_lock/C3G_Q2_R1_M0_METHOD_LOCK.json");m0v=load(BASE/"m0_method_lock/C3G_Q2_R1_M0_INDEPENDENT_VALIDATION.json")
 if m0["status"]!="C3G_Q2_R1_M0_METHOD_LOCK_PASS_M1_AUTHORIZED_NOT_RUN" or m0v["status"]!="PASS":raise RuntimeError("M0 authority invalid")
 dataset=load(B/"counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json");sides={}
 for r in dataset["rows"]:sides.setdefault(int(r["canonical_row"]),r["base_side"])
 parents=sorted(sides)
 if parents!=[6,9,13,18,19,20,24,26,28,31,35,49]:raise RuntimeError("parent inventory drift")
 fp={int(x["canonical_row"]):x for x in load(F6/"selected_parent_inventory.json")["rows"]};sp={int(x["canonical_row"]):x for x in load(B/"F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"]};parent_source={**fp,**sp}
 fm=lines(F6/"candidate_family_mapping.jsonl");success_full=build_mapping(ROOT,[sp[row] for row in sorted(sp)]);source={(int(r["canonical_row"]),int(r["candidate_index"])):r for r in fm+success_full if r["family_id"]==FAMILY and int(r["canonical_row"]) in parents}
 workload=[]
 for parent in parents:
  for candidate in range(8):
   x=dict(source[(parent,candidate)]);full=int(x["maximum_intervention_duration"]);x["source_full_coordinate_sha256"]=x.pop("coordinate_sha256");x["formal_fraction"]=.5;x["full_duration_steps"]=full;x["maximum_intervention_duration"]=0 if candidate==0 else math.ceil(full*.5);x["descriptor_sha256"]=jh(x["descriptor"]);x["m1_coordinate_sha256"]=jh(x);workload.append(x)
 if len(workload)!=96 or sum(x["candidate_index"]==0 and x["maximum_intervention_duration"]==0 for x in workload)!=12:raise RuntimeError("workload drift")
 reuse=[]
 for parent in parents:
  p=parent_source[parent]
  for repeat in range(3):
   if sides[parent]=="BASE_FAILURE":base=F6/f"branches/oc/row-{parent:02d}/candidate-00/repeat-{repeat}"
   else:base=B/f"branches/oc/row-{parent:02d}/candidate-00/repeat-{repeat}"
   b=load(base/"branch_summary.json");bd=workload[parents.index(parent)*8]["descriptor_sha256"]
   if b["candidate_index"]!=0 or b["maximum_intervention_duration"]!=0 or b["service_identity_sha256"]!=EXPECTED_ID or b["parent_state_closure_sha256"]!=p["parent_state_closure_sha256"]:raise RuntimeError("Base reuse identity drift")
   reuse.append({"arm":"BASE_SLOT_0","canonical_row":parent,"candidate_index":0,"repeat":repeat,"source_directory":str(base.relative_to(ROOT)),"branch_summary_sha256":fh(base/"branch_summary.json"),"branch_manifest_sha256":fh(base/"branch_manifest.json"),"execution_identity":semantic(b,bd),"execution_identity_sha256":jh(semantic(b,bd))})
   cand=D/f"branches/fraction-050/branches/oc/row-{parent:02d}/candidate-01/repeat-{repeat}" if parent in PILOT else E/f"execution/branches/oc/row-{parent:02d}/candidate-01/repeat-{repeat}"
   c=load(cand/"branch_summary.json");cd=workload[parents.index(parent)*8+1]["descriptor_sha256"]
   if c["candidate_index"]!=1 or c["maximum_intervention_duration"]!=46 or c["service_identity_sha256"]!=EXPECTED_ID or c["parent_state_closure_sha256"]!=p["parent_state_closure_sha256"]:raise RuntimeError("candidate1 reuse identity drift")
   reuse.append({"arm":"FIXED_OC_SLOT_1","canonical_row":parent,"candidate_index":1,"repeat":repeat,"source_directory":str(cand.relative_to(ROOT)),"branch_summary_sha256":fh(cand/"branch_summary.json"),"branch_manifest_sha256":fh(cand/"branch_manifest.json"),"execution_identity":semantic(c,cd),"execution_identity_sha256":jh(semantic(c,cd))})
 if len(reuse)!=72 or len({(x["canonical_row"],x["candidate_index"],x["repeat"]) for x in reuse})!=72:raise RuntimeError("reuse inventory drift")
 protocol={"schema_version":"c3g_q2_r1_m1_protocol_v1","status":"C3G_Q2_R1_M1_PREREGISTERED_NOT_RUN","material_passport":{"experiment_id":"C3G-Q2-R1-M1","sample_unit":"parent-arm with 3 deterministic repeats","outcome_blind_freeze":True},"m0":{"method_lock_sha256":fh(BASE/"m0_method_lock/C3G_Q2_R1_M0_METHOD_LOCK.json"),"validation_sha256":fh(BASE/"m0_method_lock/C3G_Q2_R1_M0_INDEPENDENT_VALIDATION.json")},"parent_inventory":{"parents":parents,"base_failure":[x for x in parents if sides[x]=="BASE_FAILURE"],"base_success":[x for x in parents if sides[x]=="BASE_SUCCESS"],"selection":"complete frozen F7 parent set; no candidate outcomes used"},"k8_semantics":{"family_id":FAMILY,"slot_0":"Base anchor, zero intervention","slots_1_to_7":"immutable Generator V1 interventions","arm_count":8,"no_ninth_duplicate_base":True},"execution":{"formal_fraction":.5,"repeats":3,"formal_arms":96,"formal_branches":288,"reuse_branches":72,"new_branches":216,"new_candidate_indices":[2,3,4,5,6,7],"handoff":"frozen pi0.5 after ceil(full_duration*0.5)","checkpoint_025":"NOT_REQUIRED_IN_M1","automatic_retry":False},"reuse_rule":"reuse iff parent closure, observation, family, candidate, repeat, descriptor, duration, service identity, continuation contract, branch manifest and branch summary are exact; extra diagnostic snapshots do not affect execution identity","stability":"3/3 identical terminal outcomes; otherwise UNSTABLE","opportunity":{"Base_failure_success":"Rescue","Base_success_failure":"Harm","parent_specific_alternative":"on a Base-failure parent, slot1 is stable failure and at least one slot2..7 is stable success","candidate_dependent_parent":"same parent has at least one stable-success and one stable-failure non-Base arm"},"m2_gate":{"minimum_stable_rescue_parents":2,"minimum_parent_specific_alternative_parents":1,"minimum_candidate_dependent_parents":2,"required":"all three clauses and 96/96 stable arms"},"route_precedence":["M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN","M1_FIXED_RULE_DOMINATES_SELECTOR_NOT_NECESSARY","M1_NO_FIXED_DURATION_OPPORTUNITY","M1_MATRIX_UNSTABLE_FAIL_CLOSED"],"route_rules":{"M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN":"M2 gate passes","M1_FIXED_RULE_DOMINATES_SELECTOR_NOT_NECESSARY":"matrix stable, slot1 rescues every rescueable Base-failure parent and harms no Base-success parent","M1_NO_FIXED_DURATION_OPPORTUNITY":"matrix stable and no non-Base stable Rescue parent","M1_MATRIX_UNSTABLE_FAIL_CLOSED":"fallback"},"m2_split_boundary":"all future M2 train/test folds grouped by canonical_row; no parent crosses fold","sources_sha256":{"generator_protocol":fh(ROOT/"protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"),"mapping_builder":fh(ROOT/"c3g/experiments/f6_r2_protocol.py"),"failure_mapping":fh(F6/"candidate_family_mapping.jsonl"),"historical_success_k4_mapping":fh(B/"F7_B_HARM_CANDIDATE_MAPPING.jsonl"),"success_parent_inventory":fh(B/"F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json"),"source_graph_row0":fh(ROOT/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),"source_graph_row4":fh(ROOT/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),"f7_dataset":fh(B/"counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json")},"success_full_mapping_derivation":{"method":"frozen build_mapping over already-frozen six success parent snapshots","coordinates":192,"oc_coordinates":48,"candidate_outcome_fields_read":0},"forbidden":{"generator_v1_mutation":0,"generator_v2":0,"calibration":0,"locked":0,"training":0,"visual_model":0,"local_pi05":0,"world_model":0,"online_rl":0,"automatic_retry":0}};protocol["protocol_sha256"]=jh(protocol)
 inv={"schema_version":"c3g_q2_r1_m1_reuse_v1","status":"M1_REUSE_72_FROZEN","rows":reuse,"reuse_sha256":jh(reuse)}
 stage=Path(tempfile.mkdtemp(prefix=".c3g_q2_m1.",dir=OUT.parent));(stage/"C3G_Q2_R1_M1_PROTOCOL.json").write_text(json.dumps(protocol,indent=2,sort_keys=True)+"\n");(stage/"C3G_Q2_R1_M1_REUSE_INVENTORY.json").write_text(json.dumps(inv,indent=2,sort_keys=True)+"\n");(stage/"C3G_Q2_R1_M1_WORKLOAD.jsonl").write_bytes(b"".join(canon(x)+b"\n" for x in workload));os.replace(stage,OUT)
 print(json.dumps({"status":protocol["status"],"parents":12,"arms":96,"formal":288,"reuse":72,"new":216},sort_keys=True))
if __name__=="__main__":main()
