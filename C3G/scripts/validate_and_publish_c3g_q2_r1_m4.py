#!/usr/bin/env python3
"""Independent M4 validation, audits, diagnostic LOPO and unique route publication."""
import json,math,sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset";EX=OUT/"execution";sys.path.insert(0,str(ROOT))
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def atomic(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_name("."+p.name+".tmp");t.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");t.replace(p)
def ndcg(y,s):
 order=np.argsort(-np.asarray(s));ideal=np.sort(np.asarray(y))[::-1]
 def dcg(a):return sum(float(v)/math.log2(i+2) for i,v in enumerate(a))
 return dcg(np.asarray(y)[order])/(dcg(ideal) or 1.0)
def relvec(p):
 r=p["privileged_relational_features"]
 vals=list(r["source_to_target_translation_xyz_m"])+[r["source_to_target_height_relation_m"]]
 for key in ("T_eef_bowl","T_eef_plate","T_bowl_ramekin"):vals += [r[key][i][3] for i in range(3)]
 return np.asarray(vals,float)
def features(p,c,kind):
 one=np.eye(8)[c];sc=np.asarray(list(p["geometry_scalar_features"].values()),float);bins=np.asarray([p["geometry_bin"]==x for x in ("NEAR_GEOMETRY","MID_GEOMETRY","FAR_GEOMETRY")],float)
 if kind=="candidate_only":return one
 base=np.r_[one,sc,bins,np.outer(one,sc).ravel(),np.outer(one,bins).ravel()]
 if kind=="parent_observable":return base
 rv=relvec(p);return np.r_[base,rv,np.outer(one,rv).ravel()]
def diagnostic(cells,parentby):
 kinds=["candidate_only","parent_observable","privileged_relational"];pred={k:{} for k in kinds};fits=0
 parents=sorted(parentby)
 for held in parents:
  train=[x for x in cells if x["canonical_row"]!=held];test=[x for x in cells if x["canonical_row"]==held]
  for kind in kinds:
   X=np.stack([features(parentby[x["canonical_row"]],x["candidate_index"],kind) for x in train]);y=np.asarray([x["success"] for x in train],int)
   model=make_pipeline(StandardScaler(),LogisticRegression(C=1.0,penalty="l2",solver="liblinear",class_weight="balanced",max_iter=1000,random_state=20260723))
   model.fit(X,y);fits+=1
   for x in test:pred[kind][(held,x["candidate_index"])]=float(model.predict_proba(features(parentby[held],x["candidate_index"],kind).reshape(1,-1))[0,1])
 out={}
 for kind in kinds:
  pair_ok=pair_n=0;top_success=top_rescue=harm=0;top_by={};nd=[]
  for p in parents:
   ys=[next(x["success"] for x in cells if x["canonical_row"]==p and x["candidate_index"]==c) for c in range(8)];ss=[pred[kind][(p,c)] for c in range(8)]
   for i in range(8):
    for j in range(i+1,8):
     if ys[i]==ys[j]:continue
     pair_n+=1;pair_ok+=int((ss[i]>ss[j])==(ys[i]>ys[j]))
   choice=int(np.argmax(ss));top_by[str(p)]={"candidate":choice,"success":bool(ys[choice])};top_success+=int(ys[choice]);nd.append(ndcg(ys,ss))
   if parentby[p]["base_side"]=="BASE_FAILURE":top_rescue+=int(choice>0 and ys[choice])
   else:harm+=int(choice>0 and not ys[choice])
  out[kind]={"pairwise_accuracy":pair_ok/pair_n if pair_n else None,"informative_pairs":pair_n,"top1_success_parents":top_success,"top1_rescue_failure_parents":top_rescue,"top1_harm_success_parents":harm,"mean_ndcg":float(np.mean(nd)),"top1_by_parent":top_by}
 cand=out["candidate_only"];best=max(("parent_observable","privileged_relational"),key=lambda k:out[k]["pairwise_accuracy"])
 corrected=sum(out[best]["top1_by_parent"][str(p)]["success"] and not cand["top1_by_parent"][str(p)]["success"] for p in parents)
 gate=out[best]["pairwise_accuracy"]>=cand["pairwise_accuracy"]+.05 and out[best]["top1_rescue_failure_parents"]>=cand["top1_rescue_failure_parents"] and corrected>=2
 return {"schema_version":"c3g_q2_r1_m4_identifiability_v1","status":"M4_SELECTOR_IDENTIFIABILITY_AUDITED","diagnostic_model_fits":fits,"formal_selector_trained":False,"feature_results":out,"best_relational_feature_set":best,"corrected_held_out_parents":corrected,"positive_gate":gate}
def main():
 p=load(OUT/"C3G_Q2_R1_M4_PROTOCOL.json");c=load(EX/"C3G_Q2_R1_M4_COMPLETION.json");rows=lines(EX/"C3G_Q2_R1_M4_FORMAL_ROWS.jsonl");inv=load(OUT/"C3G_Q2_R1_M4_PARENT_INVENTORY.json");parentby={int(x["canonical_row"]):x for x in inv["rows"]}
 groups=defaultdict(list)
 for x in rows:groups[(int(x["canonical_row"]),int(x["candidate_index"]))].append(x)
 cells=[]
 for (r,k),xs in sorted(groups.items()):
  ys=[bool(x["terminal_success"]) for x in xs];stable=len(xs)==3 and len(set(ys))==1
  cells.append({"canonical_row":r,"candidate_index":k,"base_side":parentby[r]["base_side"],"successes":sum(ys),"stable":stable,"success":bool(ys[0]) if stable else None,"label":"UNSTABLE" if not stable else "BASE_ANCHOR" if k==0 else "RESCUE" if parentby[r]["base_side"]=="BASE_FAILURE" and ys[0] else "SAME_FAILURE" if parentby[r]["base_side"]=="BASE_FAILURE" else "SAME_SUCCESS" if ys[0] else "HARM"})
 checks={"completion_hash":sha256_json({k:v for k,v in c.items() if k!="completion_sha256"})==c["completion_sha256"],"formal_hash":sha256_file(EX/"C3G_Q2_R1_M4_FORMAL_ROWS.jsonl")==c["formal_rows_sha256"],
 "formal_624":len(rows)==624,"coordinates_624":len({(x["canonical_row"],x["candidate_index"],x["repeat"]) for x in rows})==624,"cells_208":len(cells)==208,
 "three_repeats":all(len(v)==3 and {int(x["repeat"]) for x in v}=={0,1,2} for v in groups.values()),"k8_each":all({k for r,k in groups if r==p0}==set(range(8)) for p0 in parentby),
 "identity":all(x["service_identity_sha256"]==c["service_identity_sha256"] and not x.get("service_identity_drift",False) for x in rows),
 "mapping":all(x.get("m4_mapping_coordinate_sha256") for x in rows),"zero_drift":c["infrastructure_failures"]==c["action_rejections"]==c["post_terminal_env_steps"]==0,
 "reuse_new":c["reuse"]==330 and c["new"]==294,"new_checkpoints":c["quarter_checkpoints_new"]==294,"no_retry":not c["automatic_retry"] and all(not x["automatic_retry"] for x in rows)}
 validation={"schema_version":"c3g_q2_r1_m4_independent_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks":checks,"passed":sum(checks.values()),"total":len(checks),"stable_cells":sum(x["stable"] for x in cells),"unstable_cells":sum(not x["stable"] for x in cells)};validation["validation_sha256"]=sha256_json(validation);atomic(OUT/"C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.json",validation)
 if validation["status"]!="PASS":raise SystemExit("M4 independent validation failed")
 byp={}
 for r in sorted(parentby):
  cs=[x for x in cells if x["canonical_row"]==r];non=[x for x in cs if x["candidate_index"]>0];succ=[x["candidate_index"] for x in non if x["success"]];fail=[x["candidate_index"] for x in non if not x["success"]]
  byp[str(r)]={"base_side":parentby[r]["base_side"],"rescue_count":len(succ) if parentby[r]["base_side"]=="BASE_FAILURE" else None,"oracle_at_8":any(x["success"] for x in cs),"best_candidates":succ,
   "same_success_count":len(succ) if parentby[r]["base_side"]=="BASE_SUCCESS" else None,"harm_count":len(fail) if parentby[r]["base_side"]=="BASE_SUCCESS" else None,"keep_base":parentby[r]["base_side"]=="BASE_SUCCESS","forced_intervention_risk":len(fail)/7 if parentby[r]["base_side"]=="BASE_SUCCESS" else None}
 failure=[r for r in parentby if parentby[r]["base_side"]=="BASE_FAILURE"];success=[r for r in parentby if parentby[r]["base_side"]=="BASE_SUCCESS"]
 rescueable=[r for r in failure if byp[str(r)]["rescue_count"]>0];specific=[r for r in failure if not next(x["success"] for x in cells if x["canonical_row"]==r and x["candidate_index"]==1) and byp[str(r)]["rescue_count"]>0]
 dependent=[r for r in failure if byp[str(r)]["rescue_count"] not in (0,7)]
 candstats={}
 universal=[]
 for k in range(1,8):
  fr=[r for r in failure if next(x["success"] for x in cells if x["canonical_row"]==r and x["candidate_index"]==k)]
  harms=[r for r in success if not next(x["success"] for x in cells if x["canonical_row"]==r and x["candidate_index"]==k)]
  candstats[str(k)]={"failure_rescue_parents":fr,"success_harm_parents":harms,"overall_success_parents":sum(next(x["success"] for x in cells if x["canonical_row"]==r and x["candidate_index"]==k) for r in parentby)}
  if set(fr)==set(rescueable) and not harms:universal.append(k)
 opportunity=len(rescueable)>=p["opportunity_gate"]["minimum_rescueable_failure_parents"] and len(specific)>=p["opportunity_gate"]["minimum_parent_specific_alternative_parents"] and len(dependent)>=p["opportunity_gate"]["minimum_candidate_dependent_failure_parents"]
 audit={"schema_version":"c3g_q2_r1_m4_opportunity_safety_v1","status":"M4_OPPORTUNITY_SAFETY_AUDITED","parents":byp,"rescueable_failure_parents":rescueable,"oracle_at_8_failure_coverage":len(rescueable)/13,
  "parent_specific_alternative_parents":specific,"candidate_dependent_failure_parents":dependent,"candidate_summary":candstats,"universal_candidates":universal,"universal_fixed_rule_gate":bool(universal),"opportunity_gate":opportunity}
 audit["audit_sha256"]=sha256_json(audit);atomic(OUT/"C3G_Q2_R1_M4_OPPORTUNITY_SAFETY_AUDIT.json",audit)
 ident=diagnostic(cells,parentby);ident["identifiability_sha256"]=sha256_json(ident);atomic(OUT/"C3G_Q2_R1_M4_SELECTOR_IDENTIFIABILITY_AUDIT.json",ident)
 if validation["unstable_cells"] or validation["status"]!="PASS":route="M4_DATASET_UNSTABLE_OR_INCOMPLETE"
 elif universal:route="M4_UNIVERSAL_FIXED_RULE_DOMINATES"
 elif opportunity and ident["positive_gate"]:route="M4_DISCOVERY_DATASET_READY_SELECTOR_RETRY_AUTHORIZED"
 else:route="M4_OPPORTUNITY_INSUFFICIENT_GENERATOR_ROUTE"
 dataset={"schema_version":"c3g_q2_r1_m4_dataset_v1","status":"M4_FINAL_V1_DISCOVERY_DATASET_PUBLISHED","parents":26,"cells":208,"branches":624,"stable_cells":validation["stable_cells"],"unstable_cells":validation["unstable_cells"],"rows_sha256":c["formal_rows_sha256"],"cell_rows":cells};dataset["dataset_sha256"]=sha256_json(dataset);atomic(OUT/"C3G_Q2_R1_M4_DISCOVERY_DATASET.json",dataset)
 route_doc={"schema_version":"c3g_q2_r1_m4_route_v1","status":route,"unique_route":route,"route_precedence":p["route_precedence"],"selector_retry_authorized_not_run":route=="M4_DISCOVERY_DATASET_READY_SELECTOR_RETRY_AUTHORIZED","claim_boundary":p["claim_boundary"],
 "execution_counters":{"formal_branches":624,"reuse":330,"new_simulator":294,"diagnostic_model_fits":ident["diagnostic_model_fits"],"formal_selector":0,"formal_critic":0,"calibration":0,"locked":0,"visual_model":0,"generator_mutation":0}}
 route_doc["route_sha256"]=sha256_json(route_doc);atomic(OUT/"C3G_Q2_R1_M4_ROUTE.json",route_doc)
 names=["C3G_Q2_R1_M4_PROTOCOL.json","C3G_Q2_R1_M4_PROTOCOL_INDEPENDENT_VALIDATION.json","C3G_Q2_R1_M4_PARENT_INVENTORY.json","C3G_Q2_R1_M4_REUSE_AUDIT.json","C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.json","C3G_Q2_R1_M4_DISCOVERY_DATASET.json","C3G_Q2_R1_M4_OPPORTUNITY_SAFETY_AUDIT.json","C3G_Q2_R1_M4_SELECTOR_IDENTIFIABILITY_AUDIT.json","C3G_Q2_R1_M4_ROUTE.json"]
 manifest={"schema_version":"c3g_q2_r1_m4_manifest_v1","status":"C3G_Q2_R1_M4_PUBLISHED","files_sha256":{n:sha256_file(OUT/n) for n in names}};manifest["manifest_sha256"]=sha256_json(manifest);atomic(OUT/"C3G_Q2_R1_M4_PUBLICATION_MANIFEST.json",manifest)
 ac={"manifest":all(sha256_file(OUT/n)==h for n,h in manifest["files_sha256"].items()),"validation":load(OUT/"C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.json")["status"]=="PASS","route":load(OUT/"C3G_Q2_R1_M4_ROUTE.json")["status"]==route,"hard_stop":route_doc["execution_counters"]["calibration"]==route_doc["execution_counters"]["locked"]==route_doc["execution_counters"]["formal_selector"]==0}
 post={"schema_version":"c3g_q2_r1_m4_post_audit_v1","status":"PASS" if all(ac.values()) else "FAIL","checks":ac};post["audit_sha256"]=sha256_json(post);atomic(OUT/"C3G_Q2_R1_M4_POST_PUBLICATION_AUDIT.json",post)
 print(json.dumps({"status":"PASS","route":route,"stable_cells":validation["stable_cells"],"rescueable":len(rescueable),"specific":len(specific),"dependent":len(dependent),"universal":universal,"identifiability":ident["positive_gate"],"feature_metrics":{k:{z:v for z,v in d.items() if z!="top1_by_parent"} for k,d in ident["feature_results"].items()}},sort_keys=True))
if __name__=="__main__":main()
