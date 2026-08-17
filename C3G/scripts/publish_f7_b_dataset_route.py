#!/usr/bin/env python3
"""Publish the data-quality route after independent validation."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/"outputs/f7_b_harm_collection_v1/counterfactual_dataset_v1"; ROUTE=ROOT/"outputs/f7_b_harm_collection_v1/F7_B_COUNTERFACTUAL_DATASET_ROUTE.json"
def jh(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if ROUTE.exists():raise RuntimeError("route exists")
 v=load(DATA/"F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json"); d=load(DATA/"F7_B_COUNTERFACTUAL_LABEL_DATASET.json")
 if v["status"]!="PASS":raise RuntimeError("independent validation not PASS")
 labels=v["independent_label_inventory"]; hp=v["harm_parent_coverage"]; unstable=v["success_side_unstable_ratio"]
 if unstable>.25:status="F7_B_LABEL_REPEAT_INSTABILITY"
 elif len(hp)<2:status="F7_B_RESCUE_FEASIBLE_HARM_DATA_INSUFFICIENT"
 else:status="F7_B_COUNTERFACTUAL_DATASET_READY_NOT_TRAINED"
 route={"schema_version":"c3g_f7_b_counterfactual_dataset_route_v1","status":status,"dataset_sha256":fh(DATA/"F7_B_COUNTERFACTUAL_LABEL_DATASET.json"),"validation_sha256":fh(DATA/"F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json"),"label_inventory":labels,"harm_parent_coverage":hp,"success_side_unstable_ratio":unstable,"formal":288,"reuse":72,"new":216,"privileged_feasibility_training":0,"visual_model_training":0,"critic_training":0,"selector_training":0,"calibration":0,"locked":0,"generator_v2":0,"bank_mutation":0,"tuning":0}
 route["route_sha256"]=jh(route);tmp=ROUTE.with_name("."+ROUTE.name+".tmp");tmp.write_text(json.dumps(route,indent=2,sort_keys=True)+"\n");os.replace(tmp,ROUTE)
 print(json.dumps({"status":status,"labels":labels,"harm_parents":hp,"unstable_ratio":unstable},sort_keys=True))
if __name__=="__main__":main()
