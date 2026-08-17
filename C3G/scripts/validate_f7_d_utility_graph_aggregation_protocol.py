#!/usr/bin/env python3
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];RUN=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1/recovery_attempt_3";TARGET=RUN/"F7_D_UTILITY_GRAPH_AGGREGATION_PROTOCOL_INDEPENDENT_VALIDATION.json"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 p=load(RUN/"F7_D_UTILITY_GRAPH_AGGREGATION_PROTOCOL.json");checks={"self_hash":jh({k:v for k,v in p.items() if k!="protocol_sha256"})==p["protocol_sha256"],"stable_suffix":p["earliest_stable_handoff"].startswith("minimum sampled fraction with stable success"),"fixed_gate":"all six parents" in p["fixed_duration_gate"],"gain":p["early_response"]["clear_gain_min"]==p["go_gate"]["early_response_or_pairwise_gain_over_old_static_m4_min"]==.05,"boundary_min":p["go_gate"]["stable_handoff_boundary_parents_min"]==4,"routes":p["route_precedence"]==["F7_D_COUNTERFACTUAL_UTILITY_GRAPH_FEASIBLE","F7_D_FIXED_DURATION_ONLY","F7_D_MORE_PARENT_DIVERSITY_REQUIRED","F7_D_STOP_DYNAMIC_ROUTING"],"no_execution":all(v==0 for v in p["forbidden"].values())};v={"schema_version":"c3g_f7_d_utility_graph_aggregation_protocol_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError([k for k,x in checks.items() if not x])
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","execution":"NOT_RUN"},sort_keys=True))
if __name__=="__main__":main()
