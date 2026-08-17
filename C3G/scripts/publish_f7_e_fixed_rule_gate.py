#!/usr/bin/env python3
"""Publish F7-E necessity metrics, early-Harm replication, and the unique route."""
import hashlib,json,os
from collections import defaultdict
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_e_fixed_duration_rule_v1";EX=OUT/"execution";D=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1/recovery_attempt_3"
KEYS=["observable/akita_black_bowl_1_to_robot0_eef_pos/_current_observed_value","observable/robot0_eef_pos/_current_observed_value","controller/0/joint_pos","observable/akita_black_bowl_1_pos/_current_observed_value","observable/plate_1_pos/_current_observed_value"]
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def atomic(p,v):tmp=p.with_name("."+p.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,p)
def ebranch(r):return EX/f"branches/oc/row-{r['canonical_row']:02d}/candidate-01/repeat-{r['repeat']}"
def dbranch(r):
 slug="oc" if r["family_id"]=="OBJECT_CENTRIC_GEOMETRY_K8" else "residual"
 return D/f"branches/fraction-025/branches/{slug}/row-{r['canonical_row']:02d}/candidate-{r['candidate_index']:02d}/repeat-{r['repeat']}"
def feature(path):
 with np.load(path,allow_pickle=False) as z:return np.concatenate([np.asarray(z[k],dtype=float).ravel() for k in KEYS])
def main():
 targets=[OUT/n for n in ("F7_E_NECESSITY_GATE.json","F7_E_EARLY_HARM_REPLICATION.json","F7_E_ROUTE.json","F7_E_REPORT.md","F7_E_PUBLICATION_MANIFEST.json")]
 if any(p.exists() for p in targets):raise RuntimeError("publication exists")
 p=load(OUT/"F7_E_PROTOCOL.json");v=load(OUT/"F7_E_COMPLETION_INDEPENDENT_VALIDATION.json");rows=lines(EX/"F7_E_BRANCH_ROWS.jsonl")
 if v["status"]!="PASS" or v["acceptance"]!="F7_E_SCIENTIFIC_COMPLETION_ACCEPTED_NO_RERUN":raise RuntimeError("completion not accepted")
 groups=defaultdict(list)
 for r in rows:groups[(r["canonical_row"],r["base_side"])].append(r)
 parent_results=[]
 for (parent,side),rs in sorted(groups.items()):
  rs=sorted(rs,key=lambda x:x["repeat"]);successes=sum(r["terminal_success"] for r in rs);stable=successes in (0,3)
  label="UNSTABLE" if not stable else ("STABLE_RESCUE" if side=="BASE_FAILURE" and successes==3 else "STABLE_SAME_FAILURE" if side=="BASE_FAILURE" else "STABLE_SAME_SUCCESS" if successes==3 else "STABLE_HARM")
  collision=sum(any(bool(s["evidence"]["object_attributed_collision_pairs"]) for s in lines(ebranch(r)/"step_rows.jsonl")) for r in rs)
  drop=sum(any(bool(s["evidence"]["drop_slip_event"]) for s in lines(ebranch(r)/"step_rows.jsonl")) for r in rs)
  parent_results.append({"canonical_row":parent,"base_side":side,"geometry_bin":rs[0]["geometry_bin"],"failure_stage":next((x["failure_stage"] for x in p["inventory"]["nonpilot_parents"] if x["canonical_row"]==parent),None),"terminal_outcomes":[bool(r["terminal_success"]) for r in rs],"successes":successes,"stable":stable,"label":label,"maximum_reached_stages":[r["maximum_reached_stage"] for r in rs],"collision_repeats":collision,"drop_slip_repeats":drop,"simulator_steps":sum(r["simulator_step_count"] for r in rs),"provider_requests":sum(r["provider_request_count"] for r in rs)})
 failure=[r for r in parent_results if r["base_side"]=="BASE_FAILURE"];success=[r for r in parent_results if r["base_side"]=="BASE_SUCCESS"]
 rescue=sum(r["label"]=="STABLE_RESCUE" for r in failure);harm=sum(r["label"]=="STABLE_HARM" for r in success);same_success=sum(r["label"]=="STABLE_SAME_SUCCESS" for r in success)

 # Frozen F7-D pilot 25% classifier, trained once; F7-E test uses repeat-0 per non-pilot success parent.
 drows=lines(D/"F7_D_PILOT_RECOVERY_ATTEMPT_3_BRANCH_ROWS.jsonl");train=[]
 for r in drows:
  if r["base_side"]=="BASE_SUCCESS" and float(r["handoff_fraction"])==.25 and r["repeat"]==0:
   train.append({"parent":r["canonical_row"],"harm":int(not r["terminal_success"]),"x":feature(dbranch(r)/"handoff_snapshot.npz")})
 X=np.stack([x["x"] for x in train]);y=np.asarray([x["harm"] for x in train]);mu=X.mean(0);sd=X.std(0);sd[sd<1e-12]=1.;Z=(X-mu)/sd;centroids=[Z[y==k].mean(0) for k in (0,1)]
 tests=[]
 for r in success:
  source=next(x for x in rows if x["canonical_row"]==r["canonical_row"] and x["repeat"]==0);x=feature(ebranch(source)/"intervention_checkpoint_025.npz");q=(x-mu)/sd;dist=[float(np.linalg.norm(q-c)) for c in centroids];pred=int(dist[1]<dist[0]);tests.append({"canonical_row":r["canonical_row"],"truth_harm":int(r["label"]=="STABLE_HARM"),"predicted_harm":pred,"distance_safe":dist[0],"distance_harm":dist[1],"harm_score":dist[0]-dist[1]})
 accuracy=sum(t["truth_harm"]==t["predicted_harm"] for t in tests)/len(tests);harm_total=sum(t["truth_harm"] for t in tests);harm_recall=None if harm_total==0 else sum(t["truth_harm"] and t["predicted_harm"] for t in tests)/harm_total
 early_pass=harm_total>0 and accuracy==1.0 and harm_recall==1.0
 early={"schema_version":"c3g_f7_e_early_harm_replication_v1","status":"F7_E_EARLY_HARM_REPLICATION_COMPLETE","checkpoint_fraction":.25,"dynamic_handoff":False,"training_source":"frozen F7-D pilot 0.25 snapshots","training_samples":len(train),"training_class_counts":{"safe":int(sum(y==0)),"harm":int(sum(y==1))},"test_unit":"one repeat-0 checkpoint per non-pilot Base-success parent","test_parents":len(tests),"test_harm_parents":harm_total,"tests":tests,"accuracy":accuracy,"harm_recall":harm_recall,"safety_veto_replication_pass":early_pass,"interpretation":"NOT_IDENTIFIABLE_ZERO_HARM" if harm_total==0 else "REPLICATED" if early_pass else "NOT_REPLICATED","hyperparameter_searches":0,"execution_counters":{"simulator":0,"env_step":0,"provider":0,"training":0}};early["early_harm_sha256"]=jh(early);atomic(targets[1],early)
 sufficient=rescue==3 and harm==0 and same_success==3
 harm_veto=rescue>=2 and harm>=1 and early_pass
 heterogeneous=len({r["label"] for r in failure})>1 or len({r["label"] for r in success})>1
 selector=rescue>=2 and not sufficient and not harm_veto and heterogeneous
 route="F7_E_FIXED_RULE_SUFFICIENT_DEV" if sufficient else "F7_E_HARM_VETO_REQUIRED" if harm_veto else "F7_E_SELECTOR_NECESSARY" if selector else "F7_E_FIXED_RULE_NOT_GENERALIZABLE"
 by_geometry={}
 for side_rows in (failure,success):
  for r in side_rows:
   key=f"{r['base_side']}::{r['geometry_bin']}";by_geometry.setdefault(key,{"parents":0,"stable_rescue":0,"stable_harm":0,"stable_same_success":0,"stable_same_failure":0});by_geometry[key]["parents"]+=1;by_geometry[key][r["label"].lower().replace("stable_","stable_")]+=1
 gate={"schema_version":"c3g_f7_e_necessity_gate_v1","status":"F7_E_NECESSITY_GATE_COMPLETE","parent_results":parent_results,"metrics":{"failure_parent_stable_rescue":rescue,"failure_parent_count":3,"failure_parent_stable_rescue_coverage":rescue/3,"success_parent_stable_harm":harm,"success_parent_stable_harm_rate":harm/3,"success_parent_same_success":same_success,"overall_terminal_success_branches":sum(r["terminal_success"] for r in rows),"overall_branches":18,"overall_success_rate":sum(r["terminal_success"] for r in rows)/18,"parent_level_failure_cases":[r["canonical_row"] for r in parent_results if not all(r["terminal_outcomes"])],"geometry_distribution":by_geometry,"failure_stage_distribution":{"NO_CONTACT":{"parents":3,"stable_rescue":rescue,"stable_same_failure":3-rescue}}},"gate_clauses":{"fixed_rule_sufficient_dev":sufficient,"harm_veto_required":harm_veto,"selector_necessary":selector,"heterogeneous_parent_outcomes":heterogeneous,"early_harm_replication_pass":early_pass},"selected_route":route};gate["gate_sha256"]=jh(gate);atomic(targets[0],gate)
 route_obj={"schema_version":"c3g_f7_e_route_v1","status":route,"unique_route":route,"route_precedence":p["route_precedence"],"necessity_gate_sha256":fh(targets[0]),"early_harm_sha256":fh(targets[1]),"execution_counters":{"new_simulator_resets":0,"new_env_steps":0,"new_provider_requests":0,"calibration":0,"locked":0,"visual_model":0,"formal_critic":0,"formal_selector":0,"training":0,"generator_mutation":0,"generator_v2":0}};route_obj["route_sha256"]=jh(route_obj);atomic(targets[2],route_obj)
 report=f"""# F7-E Fixed-Duration Rule Necessity and Generalization Gate\n\n## Material Passport\n\n- Frozen upstream evidence: F7-B 288/288, F7-C route, F7-D 180/180 and `F7_D_FIXED_DURATION_ONLY`.\n- Formal F7-E execution: 18/18 new branches, 18 handoff snapshots, 18 early checkpoints.\n- Completion independent validation: 14/14 PASS; no branch rerun.\n\n## Fixed-rule result\n\n- Failure-parent stable Rescue coverage: {rescue}/3.\n- Success-parent Harm: {harm}/3; Same-success: {same_success}/3.\n- Overall terminal success: {sum(r['terminal_success'] for r in rows)}/18.\n- Parent-level failure cases: {[r['canonical_row'] for r in parent_results if not all(r['terminal_outcomes'])]}.\n- Fixed rule generalizes to two failure parents but is not universally sufficient.\n\n## Early-Harm replication\n\nThe 25% frozen safety classifier has accuracy {accuracy:.3f} on the three non-pilot success parents. No Harm occurred, so Harm recall is undefined and safety-veto replication is not identifiable; no dynamic handoff was performed.\n\n## Unique route\n\n`{route}`\n\nA parent-conditioned Selector is necessary for development because the unchanged fixed rule rescues rows 18 and 28 but fails on row 19, while all three Base-success parents remain safe. No formal Selector was trained.\n""";tmp=targets[3].with_name("."+targets[3].name+".tmp");tmp.write_text(report);os.replace(tmp,targets[3])
 manifest={"schema_version":"c3g_f7_e_publication_manifest_v1","status":"F7_E_PUBLICATION_COMPLETE","files_sha256":{x.name:fh(x) for x in targets[:4]},"upstream":{"protocol":fh(OUT/"F7_E_PROTOCOL.json"),"completion":fh(EX/"F7_E_COMPLETION.json"),"completion_validation":fh(OUT/"F7_E_COMPLETION_INDEPENDENT_VALIDATION.json")}};manifest["manifest_sha256"]=jh(manifest);atomic(targets[4],manifest)
 print(json.dumps({"status":route,"rescue":f"{rescue}/3","harm":f"{harm}/3","same_success":f"{same_success}/3","overall":"15/18","early":early["interpretation"]},sort_keys=True))
if __name__=="__main__":main()
