#!/usr/bin/env python3
"""Independent, outcome-blind validation of the frozen F7-E protocol."""
import hashlib, json, os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/"outputs/f7_e_fixed_duration_rule_v1"
TARGET=OUT/"F7_E_PROTOCOL_INDEPENDENT_VALIDATION.json"
def canon(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v): return hashlib.sha256(canon(v)).hexdigest()
def fh(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text())
def main():
 if TARGET.exists(): raise RuntimeError("validation exists")
 p=load(OUT/"F7_E_PROTOCOL.json"); inv=load(OUT/"F7_E_NONPILOT_PARENT_INVENTORY.json"); rows=[json.loads(x) for x in (OUT/"F7_E_FIXED_WORKLOAD.jsonl").read_text().splitlines() if x]
 checks={}
 checks["protocol_self_hash"]=jh({k:v for k,v in p.items() if k!="protocol_sha256"})==p["protocol_sha256"]
 checks["all_source_hashes_exact"]=all(fh(ROOT/name)==expected for name,expected in p["frozen_evidence"]["files_sha256"].items())
 checks["upstream_routes_exact"]=p["frozen_evidence"]["f7_c_route"]=="PAIRWISE_UTILITY_FEASIBLE" and p["frozen_evidence"]["f7_d_route"]=="F7_D_FIXED_DURATION_ONLY"
 checks["upstream_counts_exact"]=p["frozen_evidence"]["f7_b_pairs"]==288 and p["frozen_evidence"]["f7_d_branches"]==180 and p["frozen_evidence"]["f7_b_labels"]=={"STABLE_RESCUE":59,"STABLE_HARM":35,"STABLE_SAME_SUCCESS":61,"STABLE_SAME_FAILURE":133,"UNSTABLE":0}
 parents=inv["parents"]; checks["nonpilot_complement_exact"]=[r["canonical_row"] for r in parents]==[13,18,19,20,24,28] and set(p["inventory"]["pilot_parents"])=={6,9,26,31,35,49}
 checks["base_sides_exact"]=[r["canonical_row"] for r in parents if r["base_side"]=="BASE_FAILURE"]==[18,19,28] and [r["canonical_row"] for r in parents if r["base_side"]=="BASE_SUCCESS"]==[13,20,24]
 checks["parent_integrity_exact"]=all(r["snapshot_verified"] and r["parent_remaining_horizon"]==390 and r["candidate_outcome_fields_read"]==0 for r in parents)
 checks["fixed_coordinate_only"]=len(rows)==6 and all(r["family_id"]=="OBJECT_CENTRIC_GEOMETRY_K8" and r["candidate_index"]==1 and r["fixed_fraction"]==.5 and r["maximum_intervention_duration"]==46 and r["early_checkpoint_step"]==23 for r in rows)
 checks["workload_exact"]=p["workload"]=={"parents":6,"candidates_per_parent":1,"fractions":[.5],"repeats":3,"formal":18,"new":18,"reuse":0}
 checks["route_exhaustive_unique"]=p["route_precedence"]==["F7_E_FIXED_RULE_SUFFICIENT_DEV","F7_E_HARM_VETO_REQUIRED","F7_E_SELECTOR_NECESSARY","F7_E_FIXED_RULE_NOT_GENERALIZABLE"] and len(p["route_rules"])==4
 checks["forbidden_zero"]=all(v==0 for v in p["forbidden"].values())
 checks["inventory_self_hash"]=jh(parents)==inv["inventory_sha256"]
 status="PASS" if all(checks.values()) else "FAIL"
 result={"schema_version":"c3g_f7_e_protocol_validation_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"validator_execution":{"simulator":0,"env_step":0,"provider":0,"training":0}}
 result["validation_sha256"]=jh(result); tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}"},sort_keys=True))
 if status!="PASS": raise RuntimeError("F7-E protocol validation failed")
if __name__=="__main__":main()
