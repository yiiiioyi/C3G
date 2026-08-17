#!/usr/bin/env python3
"""Post-publication read-only audit; imports no validator."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; BASE=ROOT/"outputs/f7_b_harm_collection_v1"; DATA=BASE/"counterfactual_dataset_v1"; TARGET=DATA/"F7_B_COUNTERFACTUAL_DATASET_POST_AUDIT.json"
def jh(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def sh(d,f):return jh({k:v for k,v in d.items() if k!=f})==d[f]
def main():
 if TARGET.exists():raise RuntimeError("audit exists")
 r=load(BASE/"F7_B_COUNTERFACTUAL_DATASET_ROUTE.json");d=load(DATA/"F7_B_COUNTERFACTUAL_LABEL_DATASET.json");v=load(DATA/"F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json");m=load(DATA/"F7_B_COUNTERFACTUAL_LABEL_MANIFEST.json")
 checks={"route_self_hash":sh(r,"route_sha256"),"dataset_self_hash":sh(d,"dataset_sha256"),"validation_self_hash":sh(v,"validation_sha256"),"manifest_self_hash":sh(m,"manifest_sha256"),"route_files":r["dataset_sha256"]==fh(DATA/"F7_B_COUNTERFACTUAL_LABEL_DATASET.json") and r["validation_sha256"]==fh(DATA/"F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json"),"inventory_288":d["pair_count"]==288 and r["formal"]==288,"reuse_new":r["reuse"]==72 and r["new"]==216,"four_labels_present":all(r["label_inventory"].get(x,0)>0 for x in ("STABLE_RESCUE","STABLE_HARM","STABLE_SAME_SUCCESS","STABLE_SAME_FAILURE")),"forbidden_zero":all(r[k]==0 for k in ("visual_model_training","critic_training","selector_training","calibration","locked","generator_v2","bank_mutation","tuning"))}
 audit={"schema_version":"c3g_f7_b_counterfactual_dataset_post_audit_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks,"route":r["status"]};audit["audit_sha256"]=jh(audit);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(audit,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError(f"post audit failed: {[k for k,v in checks.items() if not v]}")
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","route":r["status"]},sort_keys=True))
if __name__=="__main__":main()
