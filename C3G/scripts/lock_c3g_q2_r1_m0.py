#!/usr/bin/env python3
"""Lock all F7 evidence and the revised three-contribution C3G-Q2-R1 method."""
from __future__ import annotations
import hashlib,json,os,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs/c3g_q2_r1_v1/m0_method_lock"
TREES={"f7_b":"outputs/f7_b_harm_collection_v1","f7_c":"outputs/f7_cd_utility_graph_feasibility_v1","f7_d":"outputs/f7_d_counterfactual_utility_graph_pilot_v1","f7_e":"outputs/f7_e_fixed_duration_rule_v1"}
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if OUT.exists():raise RuntimeError("M0 lock exists")
 OUT.parent.mkdir(parents=True,exist_ok=True)
 files=[];tree_summary={}
 for tree,rel in TREES.items():
  base=ROOT/rel;rows=[]
  for path in sorted(p for p in base.rglob("*") if p.is_file()):
   item={"path":str(path.relative_to(ROOT)),"bytes":path.stat().st_size,"sha256":fh(path)};files.append(item);rows.append(item)
  tree_summary[tree]={"path":rel,"file_count":len(rows),"bytes":sum(x["bytes"] for x in rows),"tree_sha256":jh(rows)}
 dataset=load(ROOT/"outputs/f7_b_harm_collection_v1/counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json")
 croute=load(ROOT/"outputs/f7_cd_utility_graph_feasibility_v1/F7_C_UTILITY_GRAPH_ROUTE.json")
 droute=load(ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1/recovery_attempt_3/F7_D_ROUTE.json")
 eroute=load(ROOT/"outputs/f7_e_fixed_duration_rule_v1/F7_E_ROUTE.json")
 labels=dataset["statistics"]["overall_label_inventory"]
 if dataset["pair_count"]!=288 or labels!={"STABLE_RESCUE":59,"STABLE_HARM":35,"STABLE_SAME_SUCCESS":61,"STABLE_SAME_FAILURE":133,"UNSTABLE":0}:raise RuntimeError("F7-B drift")
 if (croute["status"],droute["unique_route"],eroute["unique_route"])!=("PAIRWISE_UTILITY_FEASIBLE","F7_D_FIXED_DURATION_ONLY","F7_E_SELECTOR_NECESSARY"):raise RuntimeError("route drift")
 failures=[x for x in files if any(token in Path(x["path"]).name.upper() for token in ("FAILURE","FAILED","EXIT1"))]
 manifest={"schema_version":"c3g_q2_r1_m0_evidence_manifest_v1","status":"C3G_Q2_R1_F7_EVIDENCE_LOCKED","trees":tree_summary,"files":files,"failure_scene_files":failures,"file_count":len(files),"total_bytes":sum(x["bytes"] for x in files)};manifest["manifest_sha256"]=jh(manifest)
 method={
  "schema_version":"c3g_q2_r1_m0_method_lock_v1","status":"C3G_Q2_R1_M0_METHOD_LOCK_PASS_M1_AUTHORIZED_NOT_RUN",
  "frozen_facts":{"f7_b_dataset_pairs":288,"labels":{"Rescue":59,"Harm":35,"Same-success":61,"Same-failure":133,"Unstable":0},"f7_c_route":"PAIRWISE_UTILITY_FEASIBLE","f7_d_route":"F7_D_FIXED_DURATION_ONLY","f7_e_route":"F7_E_SELECTOR_NECESSARY","dynamic_handoff":"PERMANENTLY_STOPPED","earliest_resume_prediction":"PERMANENTLY_STOPPED","formal_intervention_fraction":.50,"early_harm_checkpoint":.25,"generator_v1":"PERMANENT_READ_ONLY","calibration":"NOT_ACCESSED","locked":"NOT_ACCESSED"},
  "contributions":[
   {"id":1,"name":"Stage-Conditioned Relational Recovery Grammar","independence":"Generator contribution; may survive analytic/learned Selector ablation","claim":"phase conditions K=8 allocation across E-O, O-Source, O-Goal, E-Goal, gravity/world relations"},
   {"id":2,"name":"Base-Anchored Counterfactual Affordance Ranker","independence":"Ranking contribution; Base is explicit anchor and Abstain is distinct","claim":"select among Base anchor, frozen candidate arms, and Abstain without cross-parent leakage"},
   {"id":3,"name":"Fixed-Horizon Selective Recovery with Early-Harm Veto","independence":"Safety contribution; Harm is a hard barrier and cannot be offset by Rescue score","claim":"checkpoint-only veto at 25%, otherwise fixed 50% intervention then frozen Base continuation"}],
  "online_framework":["default frozen pi0.5","Generator emits frozen K=8 arm schema","Ranker selects Base/candidate/Abstain","candidate reaches 25% checkpoint","abort only on explicit Early-Harm veto","otherwise continue to fixed fraction 0.50","handoff to frozen pi0.5"],
  "generator_v1_k8_semantics":{"authority":"protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json","slot_0":"Base anchor / FROZEN_PI05_CONTINUATION / zero intervention","slots_1_to_7":"seven immutable intervention candidates","matrix_arms_per_parent":8,"base_plus_k8_wording_resolution":"Base is embedded as registered slot 0; never duplicate Base as a ninth arm","mutation_permitted":False},
  "global_boundaries":{"simulation_only":True,"client_device":"CPU_ONLY","pi05_access":"USER_MANAGED_HTTP_SERVICE_ONLY","local_pi05_load_or_training":False,"world_model":False,"online_rl":False,"visual_large_model":False,"automatic_retry":False,"protocol_threshold_route_freeze_before_outcome":True,"parent_group_split":"NO_PARENT_CROSS_TRAIN_TEST","outcome_blind_parent_bank_slot_selection":True,"locked_once_after_full_method_freeze":True},
  "stage_contracts":{"M1":"12 F7 parents x K8 arms including Base slot0 x 3 repeats at fraction .50; exact identity reuse only","M2":"conditional on parent-specific successful alternatives; six frozen baselines; no large Set Transformer","M3":"phase-conditioned relation grammar V2 pilot versus strongest OC/World single-frame baseline","M4":"freeze winning Generator; 26 Discovery parents x K8 x 3 at .50 plus .25 diagnostics","M5":"analytic affordance plus lightweight residual; Candidate/Keep Base/Abstain; independent Harm barrier","M6":"Base/fixed/phase/analytic/learned/learned+safety/Oracle; no dynamic handoff","M7":"Calibration may tune only Harm/support/abstention/margin thresholds","M8":"Locked exactly once after full freeze; no backward modification","M9":"object translation/source-support/goal-support perturbations; conditional relation-chain second task"},
  "publication_routes":{"precedence":["ROUTE_A","ROUTE_B","ROUTE_C","NO_PUBLICATION_ROUTE"],"ROUTE_A":"Generator + learned Ranker + safety all pass","ROUTE_B":"Generator + analytic Ranker pass; learned residual has no gain","ROUTE_C":"Generator stable under perturbations and Locked; Selector remains negative ablation","NO_PUBLICATION_ROUTE":"fallback if A/B/C evidence gates fail","negative_result_preservation":"F7 and all later negative results may never be deleted, overwritten, or rewritten"},
  "evidence_manifest_sha256":None,"execution_counters":{"simulator":0,"env_step":0,"provider":0,"training":0,"generator_mutation":0,"calibration":0,"locked":0}}
 method["evidence_manifest_sha256"]="PENDING_FILE_HASH"
 stage=Path(tempfile.mkdtemp(prefix=".c3g_q2_m0.",dir=OUT.parent));mp=stage/"C3G_Q2_R1_M0_F7_EVIDENCE_MANIFEST.json";mp.write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n");method["evidence_manifest_sha256"]=fh(mp);method["method_lock_sha256"]=jh(method);(stage/"C3G_Q2_R1_M0_METHOD_LOCK.json").write_text(json.dumps(method,indent=2,sort_keys=True)+"\n");os.replace(stage,OUT)
 print(json.dumps({"status":method["status"],"files":len(files),"bytes":manifest["total_bytes"],"failure_scenes":len(failures)},sort_keys=True))
if __name__=="__main__":main()
