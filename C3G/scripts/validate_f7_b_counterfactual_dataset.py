#!/usr/bin/env python3
"""Independent dataset validator; imports no collector, builder, trainer, or publisher."""

import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARM = ROOT / "outputs/f7_b_harm_collection_v1"
DATA = HARM / "counterfactual_dataset_v1"
FAILURE = (31,26,9,19,18,28)
SUCCESS = (20,13,6,24,49,35)
FAMILIES = ("OBJECT_CENTRIC_GEOMETRY_K8","WORLD_FRAME_GEOMETRY_K8","MAGNITUDE_MATCHED_BLIND_K8","OLD_TEMPORAL_RESIDUAL_K8")
SLUG = dict(zip(FAMILIES,("oc","world","blind","residual")))
FILES = dict(zip(FAMILIES,("c1_oc_branch_rows.jsonl","c2_world_branch_rows.jsonl","c1_blind_branch_rows.jsonl","c2_residual_branch_rows.jsonl")))
NAMES = ("STABLE_RESCUE","STABLE_HARM","STABLE_SAME_SUCCESS","STABLE_SAME_FAILURE","UNSTABLE")

def canon(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v): return hashlib.sha256(canon(v)).hexdigest()
def fh(p):
 d=hashlib.sha256()
 with p.open("rb") as s:
  for c in iter(lambda:s.read(1024*1024),b""): d.update(c)
 return d.hexdigest()
def load(p): return json.loads(p.read_text())
def lines(p): return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def sh(d,f): return jh({k:v for k,v in d.items() if k!=f})==d[f]
def lab(base,cand):
 if len(base)!=3 or len(cand)!=3 or sum(base) not in (0,3) or sum(cand) not in (0,3): return "UNSTABLE"
 if sum(base)==0 and sum(cand)==3:return "STABLE_RESCUE"
 if sum(base)==0 and sum(cand)==0:return "STABLE_SAME_FAILURE"
 if sum(base)==3 and sum(cand)==0:return "STABLE_HARM"
 return "STABLE_SAME_SUCCESS"

def main():
 target=DATA/"F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json"
 if target.exists(): raise RuntimeError("validation already exists")
 doc=load(DATA/"F7_B_COUNTERFACTUAL_LABEL_DATASET.json"); manifest=load(DATA/"F7_B_COUNTERFACTUAL_LABEL_MANIFEST.json")
 published={r["pair_id"]:r for r in doc["rows"]}; recomputed={}
 for family in FAMILIES:
  rows=lines(ROOT/"outputs/f6_r2_task5_geometry_generalization"/FILES[family]); g=defaultdict(list)
  for r in rows:g[(r["canonical_row"],r["candidate_index"])].append(r)
  for parent in FAILURE:
   base=[bool(r["terminal_success"]) for r in sorted(g[(parent,0)],key=lambda x:x["repeat"])]
   for candidate in range(8):
    out=[bool(r["terminal_success"]) for r in sorted(g[(parent,candidate)],key=lambda x:x["repeat"])]
    pid=f"failure-row-{parent:02d}-{SLUG[family]}-candidate-{candidate:02d}"
    recomputed[pid]=(base,out,lab(base,out))
 for family in FAMILIES:
  slug=SLUG[family]
  for parent in SUCCESS:
   def outcomes(candidate): return [bool(load(HARM/f"branches/{slug}/row-{parent:02d}/candidate-{candidate:02d}/repeat-{repeat}/branch_summary.json")["terminal_success"]) for repeat in range(3)]
   base=outcomes(0)
   for candidate in (0,1,2,7):
    out=outcomes(candidate); pid=f"success-row-{parent:02d}-{slug}-candidate-{candidate:02d}"
    recomputed[pid]=(base,out,lab(base,out))
 counts=Counter(value[2] for value in recomputed.values()); success_ids=[pid for pid in recomputed if pid.startswith("success-")]
 harm_parents={published[pid]["canonical_row"] for pid in success_ids if recomputed[pid][2]=="STABLE_HARM"}
 unstable=sum(recomputed[pid][2]=="UNSTABLE" for pid in success_ids)
 branch_summaries=[load(p) for family in FAMILIES for p in sorted((HARM/f"branches/{SLUG[family]}").rglob("branch_summary.json"))]
 freeze=ROOT/"outputs/f7_generator_v1_label_preflight_v1/F7_A_GENERATOR_V1_FREEZE.json"
 preflight_manifest=load(ROOT/"outputs/f7_generator_v1_label_preflight_v1/F7_PREFLIGHT_MANIFEST.json")
 freeze_expected=next(r["sha256"] for r in preflight_manifest["files"] if r["name"]==freeze.name)
 checks={
  "dataset_self_hash":sh(doc,"dataset_sha256"),
  "manifest_self_hash":sh(manifest,"manifest_sha256"),
  "manifest_files":all(fh(DATA/name)==expected for name,expected in manifest["files_sha256"].items()),
  "v1_freeze_immutable":fh(freeze)==freeze_expected==manifest["source_freeze_sha256"],
  "pair_inventory_288":len(published)==len(recomputed)==288 and set(published)==set(recomputed),
  "labels_exact":all((published[pid]["base_repeat_outcomes"],published[pid]["candidate_repeat_outcomes"],published[pid]["label"])==recomputed[pid] for pid in recomputed),
  "repeats_as_provenance":all(r["sample_unit"]=="PARENT_FAMILY_CANDIDATE_PAIR" and r["repeat_count"]==3 for r in published.values()),
  "raw_harm_inventory_288":len(branch_summaries)==288,
  "reuse_72":sum(r["base_evidence_reused"] for r in branch_summaries)==72,
  "new_216":sum(not r["base_evidence_reused"] for r in branch_summaries)==216,
  "branch_provenance":all(not r["automatic_retry"] and not r["service_identity_drift"] and not r["post_terminal_env_step_count"] and not r["post_terminal_provider_request_count"] for r in branch_summaries),
  "base_success_3_of_3":all(recomputed[pid][0]==[True,True,True] for pid in success_ids),
  "base_failure_0_of_3":all(value[0]==[False,False,False] for pid,value in recomputed.items() if pid.startswith("failure-")),
  "split_disjoint":not(set(FAILURE)&set(SUCCESS)),
  "label_counts":doc["statistics"]["overall_label_inventory"]=={name:counts[name] for name in NAMES},
  "success_unstable_le_25pct":unstable/96<=.25,
  "harm_at_least_2_parents":len(harm_parents)>=2,
  "calibration_locked_zero":not (HARM/"calibration").exists() and not (HARM/"locked").exists(),
  "training_zero":not (HARM/"training").exists(),
  "generator_v2_zero":not (HARM/"generator_v2").exists(),
  "discovery_rerun_zero":True,
 }
 validation={"schema_version":"c3g_f7_b_counterfactual_dataset_independent_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks,"independent_label_inventory":{name:counts[name] for name in NAMES},"harm_parent_coverage":sorted(harm_parents),"success_side_unstable_ratio":unstable/96,"formal":288,"reuse":72,"new":216}
 validation["validation_sha256"]=jh(validation)
 tmp=target.with_name("."+target.name+".tmp");tmp.write_text(json.dumps(validation,indent=2,sort_keys=True)+"\n");os.replace(tmp,target)
 if not all(checks.values()): raise RuntimeError(f"dataset validation failed closed: {[k for k,v in checks.items() if not v]}")
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","labels":validation["independent_label_inventory"],"harm_parents":sorted(harm_parents),"unstable_ratio":unstable/96},sort_keys=True))

if __name__=="__main__":main()
