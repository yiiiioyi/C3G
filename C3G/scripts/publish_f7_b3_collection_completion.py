#!/usr/bin/env python3
"""Publish Harm collection completion only after all four family validators pass."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_b_harm_collection_v1";TARGET=OUT/"F7_B3_HARM_COLLECTION_COMPLETION_ROUTE.json";FAMS=("OC","WORLD","BLIND","RESIDUAL")
def jh(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("completion route exists")
 comps=[];vals=[]
 for s in FAMS:
  c=load(OUT/f"F7_B3_{s}_COMPLETION.json");v=load(OUT/f"family_validation/{s.lower()}_v1/F7_B3_{s}_INDEPENDENT_VALIDATION.json")
  if v["status"]!="PASS":raise RuntimeError(f"{s} validation not PASS")
  comps.append(c);vals.append(v)
 formal=sum(x["formal_branch_count"] for x in comps);reuse=sum(x["reuse_branch_count"] for x in comps);new=sum(x["new_simulator_branch_count"] for x in comps)
 checks={"formal_288":formal==288,"reuse_72":reuse==72,"new_216":new==216,"simulator_resets_216":sum(x["simulator_resets"] for x in comps)==216,"infrastructure_zero":not any(x["infrastructure_failures"] for x in comps),"rejection_zero":not any(x["action_rejections"] for x in comps),"postterminal_zero":not any(x["post_terminal_violations"] for x in comps),"automatic_retry_zero":not any(x["automatic_retry"] for x in comps),"oc_prefix_preserved":comps[0]["preserved_prefix_rows"]==3 and comps[0]["rerun_prefix_rows"]==0,"family_validations":all(v["checks_passed"]==v["checks_total"] for v in vals)}
 if not all(checks.values()):raise RuntimeError(f"collection closure failed: {[k for k,v in checks.items() if not v]}")
 route={"schema_version":"c3g_f7_b3_harm_collection_completion_route_v1","status":"F7_B3_HARM_COLLECTION_COMPLETE_288_OF_288","attempt_1_route":"F7_B_INFRASTRUCTURE_BLOCKED_PRESERVED","recovery_attempt":2,"formal":formal,"reuse":reuse,"new":new,"simulator_resets":sum(x["simulator_resets"] for x in comps),"simulator_steps":sum(x["simulator_steps"] for x in comps),"provider_requests":sum(x["provider_requests"] for x in comps),"terminal_success_branches":sum(x["terminal_success_branches"] for x in comps),"preserved_reuse_prefix":3,"rerun_prefix":0,"checks":checks,"family_completion_sha256":{s:fh(OUT/f"F7_B3_{s}_COMPLETION.json") for s in FAMS},"family_validation_sha256":{s:fh(OUT/f"family_validation/{s.lower()}_v1/F7_B3_{s}_INDEPENDENT_VALIDATION.json") for s in FAMS},"forbidden":{"discovery_rerun":0,"calibration":0,"locked":0,"generator_v2":0,"bank_mutation":0,"tuning":0,"training":0}}
 route["route_sha256"]=jh(route);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(route,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":route["status"],"formal":formal,"reuse":reuse,"new":new},sort_keys=True))
if __name__=="__main__":main()
