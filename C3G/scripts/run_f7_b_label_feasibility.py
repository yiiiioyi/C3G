#!/usr/bin/env python3
"""Run the frozen CPU-only privileged LOPO feasibility audit (never an online model)."""

from __future__ import annotations

import hashlib,json,math,os
from collections import Counter,defaultdict
from pathlib import Path
from typing import Any
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score,roc_auc_score,precision_recall_curve,confusion_matrix
from sklearn.preprocessing import StandardScaler

ROOT=Path(__file__).resolve().parents[1]; BASE=ROOT/"outputs/f7_b_harm_collection_v1"; DATA=BASE/"counterfactual_dataset_v1"; OUT=BASE/"label_feasibility_v1"
FAMILIES=("OBJECT_CENTRIC_GEOMETRY_K8","WORLD_FRAME_GEOMETRY_K8","MAGNITUDE_MATCHED_BLIND_K8","OLD_TEMPORAL_RESIDUAL_K8"); SLUG=dict(zip(FAMILIES,("oc","world","blind","residual")))
TASKS={"rescue":("BASE_FAILURE","STABLE_RESCUE","STABLE_SAME_FAILURE"),"harm":("BASE_SUCCESS","STABLE_HARM","STABLE_SAME_SUCCESS")}; MODELS=("M0","M1","M2","M3","M4")

def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def sh(d,f):return jh({k:v for k,v in d.items() if k!=f})==d[f]
def one(value,vocab):return [float(value==item) for item in vocab]

def action_features(side,parent,family,candidate):
 root=(ROOT/"outputs/f6_r2_task5_geometry_generalization/branches" if side=="BASE_FAILURE" else BASE/"branches")
 vals=[]
 for repeat in range(3):
  path=root/SLUG[family]/f"row-{parent:02d}"/f"candidate-{candidate:02d}"/f"repeat-{repeat}"/"step_rows.jsonl"
  if path.is_file():
   for row in lines(path):
    if row.get("phase")=="family_intervention":vals.append(np.asarray(row["environment_action"],dtype=float))
 if not vals:return [0.0,0.0,0.0,0.0]
 a=np.stack(vals); trans=np.linalg.norm(a[:,:3],axis=1); rot=np.linalg.norm(a[:,3:6],axis=1)
 return [float(trans.mean()),float(rot.mean()),float(np.linalg.norm(a[-1,:6])),float(np.linalg.norm(a[:,:6],axis=1).mean())]

def feature_rows(dataset):
 geom={r["canonical_row"]:r for r in lines(ROOT/"outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl")}
 bins={r["canonical_row"]:r["geometry_bin"] for r in lines(ROOT/"outputs/f6_r1_task5_geometry_expansion/geometry_bin_assignments.jsonl")}
 f6map={(r["canonical_row"],r["family_id"],r["candidate_index"]):r for r in lines(ROOT/"outputs/f6_r2_task5_geometry_generalization/candidate_family_mapping.jsonl")}
 f7map={(r["canonical_row"],r["family_id"],r["candidate_index"]):r for r in lines(BASE/"F7_B_HARM_CANDIDATE_MAPPING.jsonl")}
 matrix={r["candidate_index"]:r for r in load(ROOT/"outputs/f4_task5_generator_go_no_go/candidate_matrix.json")["descriptors"]}
 result=[]
 for row in dataset:
  parent=row["canonical_row"]; side=row["base_side"]; family=row["family_id"]; candidate=row["candidate_index"]; g=geom[parent]
  rep=g["canonical_rounded_representation"]; state_cat=one(bins[parent],["FAR_GEOMETRY","MID_GEOMETRY","NEAR_GEOMETRY"])+one(side,["BASE_FAILURE","BASE_SUCCESS"])
  state_cont=[g["source_target_xy_distance_m"],g["initial_eef_to_bowl_distance_m"],g["minimum_workspace_margin_m"],*rep["source_to_target_translation_xyz_m"],rep["source_to_target_height_relation_m"]]
  coord=(f6map if side=="BASE_FAILURE" else f7map)[(parent,family,candidate)]; desc=coord["descriptor"]; source=matrix[candidate]; template=source.get("source_template") or "none"; mode=source.get("mode") or "BASE"
  cand_cat=one(family,FAMILIES)+one(candidate,range(8))+one(template,["none","source_template_row0","source_template_row4"])+one(mode,["BASE","CONTACT_THEN_CLOSE","PRECLOSE_THEN_CONTACT"])
  variant=source.get("variant") or {}; residual=desc.get("frozen_protocol_slot",{}).get("amplitude",0.0)
  directions=np.asarray(desc.get("unit_directions_translation_rotation",[]),dtype=float)
  blind=[0.0]*6 if directions.size==0 else np.mean(np.abs(directions),axis=0).reshape(-1).tolist()
  target_count=len(desc.get("geometric_targets",[])); duration=coord["maximum_intervention_duration"]
  cand_cont=[duration/400.0,target_count/6.0,float(variant.get("contact_z_offset_m",0)),float(variant.get("pregrasp_z_offset_m",0)),float(variant.get("wrist_yaw_rad",0)),float(variant.get("lift_scale",1)-1),float(variant.get("extra_hold_steps",0))/10.0,float(residual),*blind,*action_features(side,parent,family,candidate)]
  result.append({**row,"state_cat":state_cat,"state_cont":state_cont,"candidate_cat":cand_cat,"candidate_cont":cand_cont})
 return result

def matrix(rows,model):
 if model=="M1":return np.asarray([r["candidate_cat"][:12] for r in rows]),[]
 if model=="M2":return np.asarray([r["state_cat"]+r["state_cont"] for r in rows]),list(range(5,12))
 if model=="M3":return np.asarray([r["candidate_cat"]+r["candidate_cont"] for r in rows]),list(range(18,18+len(rows[0]["candidate_cont"])))
 return np.asarray([r["state_cat"]+r["state_cont"]+r["candidate_cat"]+r["candidate_cont"] for r in rows]),list(range(5,12))+list(range(12+18,12+18+len(rows[0]["candidate_cont"])))

def fit_predict(train,test,ytrain,model,multiclass=False):
 if model=="M0":
  if multiclass:
   classes=sorted(set(ytrain));counts=Counter(ytrain);p=np.asarray([counts[c]/len(ytrain) for c in classes]);return np.tile(p,(len(test),1)),classes
  return np.full(len(test),float(np.mean(ytrain))),[0,1]
 xtr,cont=matrix(train,"M4" if model=="M4" else model);xte,_=matrix(test,"M4" if model=="M4" else model)
 if cont:
  scaler=StandardScaler().fit(xtr[:,cont]);xtr=xtr.copy();xte=xte.copy();xtr[:,cont]=scaler.transform(xtr[:,cont]);xte[:,cont]=scaler.transform(xte[:,cont])
 if len(set(ytrain))<2:
  if multiclass:return np.ones((len(test),1)),[ytrain[0]]
  return np.full(len(test),float(ytrain[0])),[0,1]
 clf=LogisticRegression(C=1.0,penalty="l2",solver="liblinear",class_weight="balanced",max_iter=1000,random_state=20260721).fit(xtr,ytrain)
 prob=clf.predict_proba(xte)
 if multiclass:return prob,clf.classes_.tolist()
 return prob[:,list(clf.classes_).index(1)],[0,1]

def safe_ap(y,p):return float(average_precision_score(y,p))
def safe_auc(y,p):return None if len(set(y))<2 else float(roc_auc_score(y,p))
def ece(y,p):
 total=len(y);value=0.0
 for lo in np.linspace(0,.9,10):
  mask=(p>=lo)&(p<(lo+.1) if lo<.9 else p<=1)
  if mask.any():value+=mask.mean()*abs(float(np.mean(y[mask]))-float(np.mean(p[mask])))
 return float(value)
def fixed_metrics(y,p):
 n=max(1,int(math.ceil(.25*len(y))));idx=np.argsort(-p)[:n];precision=float(np.mean(y[idx]));coverage=n/len(y)
 prec,rec,thr=precision_recall_curve(y,p);valid=np.where(prec>=.8)[0];recall=float(np.max(rec[valid])) if len(valid) else 0.0
 return {"auprc":safe_ap(y,p),"auroc":safe_auc(y,p),"precision_at_25pct_coverage":precision,"actual_coverage":coverage,"recall_at_precision_0_80":recall,"ece_10":ece(y,p)}

def run_binary(name,rows):
 side,pos,neg=TASKS[name];subset=[r for r in rows if r["base_side"]==side and r["label"] in (pos,neg)];parents=sorted({r["canonical_row"] for r in subset});pred={m:np.zeros(len(subset)) for m in MODELS};folds=[]
 for parent in parents:
  ti=[i for i,r in enumerate(subset) if r["canonical_row"]!=parent];vi=[i for i,r in enumerate(subset) if r["canonical_row"]==parent];train=[subset[i] for i in ti];test=[subset[i] for i in vi];yt=[int(subset[i]["label"]==pos) for i in ti]
  for model in MODELS:pred[model][vi]=fit_predict(train,test,yt,model)[0]
  folds.append({"held_out_parent":parent,"train_parents":sorted({r["canonical_row"] for r in train}),"test_pair_count":len(test)})
 y=np.asarray([int(r["label"]==pos) for r in subset]);metrics={};parent_ap={m:{} for m in MODELS}
 for model in MODELS:
  per={}
  for parent in parents:
   idx=np.asarray([i for i,r in enumerate(subset) if r["canonical_row"]==parent]);ym=y[idx];pm=pred[model][idx];per[str(parent)]={**fixed_metrics(ym,pm),"confusion":confusion_matrix(ym,pm>=.5,labels=[0,1]).tolist()};parent_ap[model][parent]=per[str(parent)]["auprc"]
  family={}
  for fam in FAMILIES:
   idx=np.asarray([i for i,r in enumerate(subset) if r["family_id"]==fam]);family[fam]=fixed_metrics(y[idx],pred[model][idx])
  metrics[model]={"global":fixed_metrics(y,pred[model]),"parent_macro_auprc":float(np.mean(list(parent_ap[model].values()))),"parent_macro_auroc":float(np.mean([x["auroc"] for x in per.values() if x["auroc"] is not None])) if any(x["auroc"] is not None for x in per.values()) else None,"per_parent":per,"per_family":family}
 best=max(("M1","M2","M3"),key=lambda m:metrics[m]["parent_macro_auprc"]);diffs=np.asarray([parent_ap["M4"][p]-parent_ap[best][p] for p in parents]);rng=np.random.default_rng(20260722);boot=np.asarray([np.mean(rng.choice(diffs,size=len(diffs),replace=True)) for _ in range(2000)])
 comparison={"best_simplified":best,"m4_auprc_gain":metrics["M4"]["parent_macro_auprc"]-metrics[best]["parent_macro_auprc"],"m4_better_state_only_parents":sum(parent_ap["M4"][p]>parent_ap["M2"][p] for p in parents),"m4_better_family_slot":metrics["M4"]["parent_macro_auprc"]>metrics["M1"]["parent_macro_auprc"],"positive_gain_families":sum(metrics["M4"]["per_family"][f]["auprc"]>metrics[best]["per_family"][f]["auprc"] for f in FAMILIES),"bootstrap_mean":float(np.mean(boot)),"bootstrap_95pct":[float(np.quantile(boot,.025)),float(np.quantile(boot,.975))],"id_only_memory_risk":{"family_slot_auprc":metrics["M1"]["parent_macro_auprc"],"m4_minus_family_slot":metrics["M4"]["parent_macro_auprc"]-metrics["M1"]["parent_macro_auprc"]}}
 predictions=[{"pair_id":r["pair_id"],"canonical_row":r["canonical_row"],"family_id":r["family_id"],"candidate_index":r["candidate_index"],"target":int(r["label"]==pos),"probability":{m:float(pred[m][i]) for m in MODELS}} for i,r in enumerate(subset)]
 return {"task":name,"positive":pos,"negative":neg,"pair_count":len(subset),"positive_count":int(y.sum()),"parent_count":len(parents),"folds":folds,"metrics":metrics,"comparison":comparison,"predictions":predictions}

def main():
 protocol=load(OUT/"F7_B_LABEL_FEASIBILITY_PROTOCOL.json");route=load(BASE/"F7_B_COUNTERFACTUAL_DATASET_ROUTE.json")
 if not sh(protocol,"protocol_sha256") or route["status"]!="F7_B_COUNTERFACTUAL_DATASET_READY_NOT_TRAINED":raise RuntimeError("feasibility authority not ready")
 dataset=load(DATA/"F7_B_COUNTERFACTUAL_LABEL_DATASET.json")["rows"];rows=feature_rows(dataset);rescue=run_binary("rescue",rows);harm=run_binary("harm",rows)
 stable=[r for r in rows if r["label"]!="UNSTABLE"];classes=["STABLE_RESCUE","STABLE_HARM","STABLE_SAME_SUCCESS","STABLE_SAME_FAILURE"];class_to={c:i for i,c in enumerate(classes)};parents=sorted({r["canonical_row"] for r in stable});fourpred={m:{} for m in MODELS}
 for parent in parents:
  train=[r for r in stable if r["canonical_row"]!=parent];test=[r for r in stable if r["canonical_row"]==parent];yt=[class_to[r["label"]] for r in train]
  for m in MODELS:
   probs,cl=fit_predict(train,test,yt,m,multiclass=True)
   for r,p in zip(test,probs):fourpred[m][r["pair_id"]]={classes[int(c)]:float(v) for c,v in zip(cl,p)}
 labels=route["label_inventory"];unstable=route["success_side_unstable_ratio"];g=protocol["pass_gate"]
 def task_pass(x):
  c=x["comparison"];m=x["metrics"]["M4"]
  return c["m4_auprc_gain"]>=g["m4_parent_macro_auprc_gain_over_best_m1_m2_m3_min"] and c["m4_better_state_only_parents"]>=g["m4_better_than_state_only_heldout_parents_min"] and c["m4_better_family_slot"] and c["positive_gain_families"]>=g["gain_positive_families_min"] and m["global"]["ece_10"]<=g["m4_ece_max"]
 coverage={"rescue_parents":len(route.get("rescue_parent_coverage",load(DATA/"F7_B_COUNTERFACTUAL_LABEL_DATASET.json")["statistics"]["rescue_parent_coverage"])),"harm_parents":len(route["harm_parent_coverage"]),"stable_harm_pairs":labels["STABLE_HARM"]}
 gate={"rescue_parent_coverage":coverage["rescue_parents"]>=g["rescue_parent_coverage_min"],"harm_parent_coverage":coverage["harm_parents"]>=g["harm_parent_coverage_min"],"stable_harm_pairs":coverage["stable_harm_pairs"]>=g["stable_harm_pairs_min"],"repeat_instability":unstable<=g["repeat_instability_max"],"rescue_learning":task_pass(rescue),"harm_learning":task_pass(harm)}
 if not gate["repeat_instability"]:status="F7_B_LABEL_REPEAT_INSTABILITY"
 elif not all(gate[k] for k in ("rescue_parent_coverage","harm_parent_coverage","stable_harm_pairs")):status="F7_B_RESCUE_FEASIBLE_HARM_DATA_INSUFFICIENT"
 elif not gate["rescue_learning"] or not gate["harm_learning"]:status="F7_B_COUNTERFACTUAL_LABEL_NOT_LEARNABLE"
 else:status="F7_B_FULL_COUNTERFACTUAL_LABEL_FEASIBILITY_PASS"
 metrics={"schema_version":"c3g_f7_b_label_feasibility_metrics_v1","status":status,"protocol_sha256":protocol["protocol_sha256"],"cpu_only":True,"final_online_model":False,"coverage":coverage,"gate":gate,"rescue":rescue,"harm":harm,"four_class":{"role":"AUXILIARY","classes":classes,"pair_count":len(stable),"predictions":fourpred},"training_counts":{"privileged_feasibility_model_fits":6*5*2+12*5,"visual_model":0,"critic":0,"selector":0}}
 metrics["metrics_sha256"]=jh(metrics);(OUT/"F7_B_LABEL_FEASIBILITY_METRICS.json").write_bytes(canon(metrics)+b"\n")
 report="# F7-B Privileged Label Feasibility Audit\n\n"+f"- Route: `{status}`\n- Rescue M4 parent-macro AUPRC: `{rescue['metrics']['M4']['parent_macro_auprc']:.6f}`; gain `{rescue['comparison']['m4_auprc_gain']:.6f}`\n- Harm M4 parent-macro AUPRC: `{harm['metrics']['M4']['parent_macro_auprc']:.6f}`; gain `{harm['comparison']['m4_auprc_gain']:.6f}`\n- Coverage: `{coverage}`\n- Gate: `{gate}`\n- These are CPU-only privileged feasibility fits, not deployable visual/online models.\n"
 (OUT/"F7_COUNTERFACTUAL_LABEL_FEASIBILITY_REPORT.md").write_text(report)
 route_doc={"schema_version":"c3g_f7_b_label_feasibility_route_v1","status":status,"metrics_sha256":fh(OUT/"F7_B_LABEL_FEASIBILITY_METRICS.json"),"protocol_sha256":fh(OUT/"F7_B_LABEL_FEASIBILITY_PROTOCOL.json"),"coverage":coverage,"gate":gate,"visual_model_training":0,"critic_training":0,"selector_training":0,"calibration":0,"locked":0,"generator_v2":0};route_doc["route_sha256"]=jh(route_doc);(OUT/"F7_B_LABEL_FEASIBILITY_ROUTE.json").write_text(json.dumps(route_doc,indent=2,sort_keys=True)+"\n")
 print(json.dumps({"status":status,"coverage":coverage,"gate":gate,"rescue_gain":rescue["comparison"]["m4_auprc_gain"],"harm_gain":harm["comparison"]["m4_auprc_gain"]},sort_keys=True))
if __name__=="__main__":main()
