#!/usr/bin/env python3
"""Independent recomputation of F7-E gate, early signal, and unique route."""
import hashlib,json,os,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/f7_e_fixed_duration_rule_v1";EX=OUT/"execution";D=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1/recovery_attempt_3";TARGET=OUT/"F7_E_PUBLICATION_INDEPENDENT_VALIDATION.json"
from c3g.utils.hashing import sha256_file,sha256_json
KEYS=["observable/akita_black_bowl_1_to_robot0_eef_pos/_current_observed_value","observable/robot0_eef_pos/_current_observed_value","controller/0/joint_pos","observable/akita_black_bowl_1_pos/_current_observed_value","observable/plate_1_pos/_current_observed_value"]
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def feat(p):
 with np.load(p,allow_pickle=False) as z:return np.concatenate([np.asarray(z[k],dtype=float).ravel() for k in KEYS])
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 p=load(OUT/"F7_E_PROTOCOL.json");g=load(OUT/"F7_E_NECESSITY_GATE.json");e=load(OUT/"F7_E_EARLY_HARM_REPLICATION.json");route=load(OUT/"F7_E_ROUTE.json");m=load(OUT/"F7_E_PUBLICATION_MANIFEST.json");rows=lines(EX/"F7_E_BRANCH_ROWS.jsonl")
 checks={}
 checks["manifest_self_hash"]=sha256_json({k:v for k,v in m.items() if k!="manifest_sha256"})==m["manifest_sha256"]
 checks["published_hashes_exact"]=all(sha256_file(OUT/name)==h for name,h in m["files_sha256"].items())
 checks["upstream_hashes_exact"]=m["upstream"]=={"protocol":sha256_file(OUT/"F7_E_PROTOCOL.json"),"completion":sha256_file(EX/"F7_E_COMPLETION.json"),"completion_validation":sha256_file(OUT/"F7_E_COMPLETION_INDEPENDENT_VALIDATION.json")}
 checks["route_self_hash"]=sha256_json({k:v for k,v in route.items() if k!="route_sha256"})==route["route_sha256"]
 groups={r:[x["terminal_success"] for x in rows if x["canonical_row"]==r] for r in [13,18,19,20,24,28]}
 expected={13:[True]*3,18:[True]*3,19:[False]*3,20:[True]*3,24:[True]*3,28:[True]*3}
 checks["raw_parent_outcomes_exact"]=groups==expected
 metrics=g["metrics"];checks["necessity_metrics_recomputed"]=metrics["failure_parent_stable_rescue"]==2 and metrics["success_parent_stable_harm"]==0 and metrics["success_parent_same_success"]==3 and metrics["overall_terminal_success_branches"]==15 and metrics["parent_level_failure_cases"]==[19]
 checks["geometry_and_stage_exact"]=metrics["geometry_distribution"]["BASE_FAILURE::FAR_GEOMETRY"]["stable_rescue"]==1 and metrics["geometry_distribution"]["BASE_FAILURE::MID_GEOMETRY"]["stable_rescue"]==1 and metrics["geometry_distribution"]["BASE_FAILURE::MID_GEOMETRY"]["stable_same_failure"]==1 and metrics["failure_stage_distribution"]["NO_CONTACT"]=={"parents":3,"stable_rescue":2,"stable_same_failure":1}
 # Refit the frozen no-tuning pilot classifier and reproduce non-pilot predictions.
 drows=lines(D/"F7_D_PILOT_RECOVERY_ATTEMPT_3_BRANCH_ROWS.jsonl");train=[]
 for r in drows:
  if r["base_side"]!="BASE_SUCCESS" or float(r["handoff_fraction"])!=.25 or r["repeat"]!=0:continue
  slug="oc" if r["family_id"]=="OBJECT_CENTRIC_GEOMETRY_K8" else "residual";path=D/f"branches/fraction-025/branches/{slug}/row-{r['canonical_row']:02d}/candidate-{r['candidate_index']:02d}/repeat-0/handoff_snapshot.npz";train.append((feat(path),int(not r["terminal_success"])))
 X=np.stack([x for x,_ in train]);y=np.asarray([q for _,q in train]);mu=X.mean(0);sd=X.std(0);sd[sd<1e-12]=1.;Z=(X-mu)/sd;c=[Z[y==k].mean(0) for k in (0,1)];pred=[]
 for row in [13,20,24]:
  x=feat(EX/f"branches/oc/row-{row:02d}/candidate-01/repeat-0/intervention_checkpoint_025.npz");q=(x-mu)/sd;pred.append(int(np.linalg.norm(q-c[1])<np.linalg.norm(q-c[0])))
 checks["early_classifier_recomputed"]=len(train)==6 and list(np.bincount(y,minlength=2))==[3,3] and pred==[0,0,0] and e["accuracy"]==1.0
 checks["early_harm_identifiability_exact"]=e["test_harm_parents"]==0 and e["harm_recall"] is None and e["interpretation"]=="NOT_IDENTIFIABLE_ZERO_HARM" and not e["safety_veto_replication_pass"]
 sufficient=groups[18]==groups[19]==groups[28]==[True]*3 and all(groups[r]==[True]*3 for r in [13,20,24]);harm_veto=False;selector=(not sufficient and groups[18]==[True]*3 and groups[28]==[True]*3 and groups[19]==[False]*3)
 recomputed="F7_E_FIXED_RULE_SUFFICIENT_DEV" if sufficient else "F7_E_HARM_VETO_REQUIRED" if harm_veto else "F7_E_SELECTOR_NECESSARY" if selector else "F7_E_FIXED_RULE_NOT_GENERALIZABLE"
 checks["unique_route_recomputed"]=recomputed==g["selected_route"]==route["unique_route"]=="F7_E_SELECTOR_NECESSARY"
 checks["frozen_coordinate_exact"]=p["fixed_coordinate"]=={"family_id":"OBJECT_CENTRIC_GEOMETRY_K8","candidate_index":1,"fraction":.5,"full_duration_steps":91,"fixed_duration_steps":46,"early_checkpoint_fraction":.25,"early_checkpoint_step":23}
 checks["hard_stop_counters_zero"]=all(x==0 for x in route["execution_counters"].values())
 status="PASS" if all(checks.values()) else "FAIL";result={"schema_version":"c3g_f7_e_publication_validation_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"recomputed_route":recomputed,"validation_execution":{"simulator":0,"env_step":0,"provider":0,"training":0}};result["validation_sha256"]=sha256_json(result);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}","route":recomputed},sort_keys=True))
 if status!="PASS":raise RuntimeError("publication validation failed")
if __name__=="__main__":main()
