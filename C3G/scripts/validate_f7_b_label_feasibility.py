#!/usr/bin/env python3
"""Independent feasibility result validator; does not import the trainer."""
import hashlib,json,os
from pathlib import Path
import numpy as np
from sklearn.metrics import average_precision_score
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/"outputs/f7_b_harm_collection_v1/label_feasibility_v1"; TARGET=OUT/"F7_B_LABEL_FEASIBILITY_INDEPENDENT_VALIDATION.json"
def jh(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def sh(d,f):return jh({k:v for k,v in d.items() if k!=f})==d[f]
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 p=load(OUT/"F7_B_LABEL_FEASIBILITY_PROTOCOL.json");m=load(OUT/"F7_B_LABEL_FEASIBILITY_METRICS.json");r=load(OUT/"F7_B_LABEL_FEASIBILITY_ROUTE.json")
 recomputed={}; split_ok=True;prediction_ok=True
 for task in ("rescue","harm"):
  x=m[task]; parent_metrics={model:[] for model in ("M0","M1","M2","M3","M4")}; seen=set()
  for fold in x["folds"]:
   split_ok &= fold["held_out_parent"] not in fold["train_parents"] and len(fold["train_parents"])==5
  byparent={}
  for row in x["predictions"]:
   prediction_ok &= row["pair_id"] not in seen and set(row["probability"])=={"M0","M1","M2","M3","M4"} and all(0<=v<=1 for v in row["probability"].values());seen.add(row["pair_id"]);byparent.setdefault(row["canonical_row"],[]).append(row)
  for parent,rows in byparent.items():
   y=np.asarray([z["target"] for z in rows])
   for model in parent_metrics:parent_metrics[model].append(float(average_precision_score(y,[z["probability"][model] for z in rows])))
  macros={model:float(np.mean(values)) for model,values in parent_metrics.items()};best=max(("M1","M2","M3"),key=lambda z:macros[z])
  recomputed[task]={"parent_macro_auprc":macros,"best_simplified":best,"m4_gain":macros["M4"]-macros[best],"m4_better_state_only_parents":sum(a>b for a,b in zip(parent_metrics["M4"],parent_metrics["M2"]))}
 g=p["pass_gate"]
 expected_gate=dict(m["gate"])
 expected_gate["rescue_learning"]=recomputed["rescue"]["m4_gain"]>=g["m4_parent_macro_auprc_gain_over_best_m1_m2_m3_min"] and recomputed["rescue"]["m4_better_state_only_parents"]>=g["m4_better_than_state_only_heldout_parents_min"] and m["rescue"]["comparison"]["m4_better_family_slot"] and m["rescue"]["comparison"]["positive_gain_families"]>=g["gain_positive_families_min"] and m["rescue"]["metrics"]["M4"]["global"]["ece_10"]<=g["m4_ece_max"]
 expected_gate["harm_learning"]=recomputed["harm"]["m4_gain"]>=g["m4_parent_macro_auprc_gain_over_best_m1_m2_m3_min"] and recomputed["harm"]["m4_better_state_only_parents"]>=g["m4_better_than_state_only_heldout_parents_min"] and m["harm"]["comparison"]["m4_better_family_slot"] and m["harm"]["comparison"]["positive_gain_families"]>=g["gain_positive_families_min"] and m["harm"]["metrics"]["M4"]["global"]["ece_10"]<=g["m4_ece_max"]
 if not expected_gate["repeat_instability"]:expected="F7_B_LABEL_REPEAT_INSTABILITY"
 elif not all(expected_gate[k] for k in ("rescue_parent_coverage","harm_parent_coverage","stable_harm_pairs")):expected="F7_B_RESCUE_FEASIBLE_HARM_DATA_INSUFFICIENT"
 elif not expected_gate["rescue_learning"] or not expected_gate["harm_learning"]:expected="F7_B_COUNTERFACTUAL_LABEL_NOT_LEARNABLE"
 else:expected="F7_B_FULL_COUNTERFACTUAL_LABEL_FEASIBILITY_PASS"
 checks={"protocol_self_hash":sh(p,"protocol_sha256"),"protocol_preoutcome_status":p["status"]=="FROZEN_BEFORE_HARM_OUTCOMES_AVAILABLE","metrics_self_hash":sh(m,"metrics_sha256"),"route_self_hash":sh(r,"route_sha256"),"route_file_hashes":r["metrics_sha256"]==fh(OUT/"F7_B_LABEL_FEASIBILITY_METRICS.json") and r["protocol_sha256"]==fh(OUT/"F7_B_LABEL_FEASIBILITY_PROTOCOL.json"),"lopo_parent_isolation":split_ok,"prediction_inventory":prediction_ok,"parent_macro_recomputed":all(abs(recomputed[t]["parent_macro_auprc"][model]-m[t]["metrics"][model]["parent_macro_auprc"])<1e-12 for t in recomputed for model in recomputed[t]["parent_macro_auprc"]),"comparison_recomputed":all(abs(recomputed[t]["m4_gain"]-m[t]["comparison"]["m4_auprc_gain"])<1e-12 for t in recomputed),"gate_recomputed":expected_gate==m["gate"]==r["gate"],"route_recomputed":expected==m["status"]==r["status"],"cpu_only":m["cpu_only"] and not m["final_online_model"],"forbidden_training_zero":all(r[k]==0 for k in ("visual_model_training","critic_training","selector_training","calibration","locked","generator_v2"))}
 validation={"schema_version":"c3g_f7_b_label_feasibility_independent_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks,"recomputed":recomputed,"route":expected};validation["validation_sha256"]=jh(validation);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(validation,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError(f"validation failed: {[k for k,v in checks.items() if not v]}")
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","route":expected},sort_keys=True))
if __name__=="__main__":main()
