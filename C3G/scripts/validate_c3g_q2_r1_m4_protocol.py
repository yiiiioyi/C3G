#!/usr/bin/env python3
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset";sys.path.insert(0,str(ROOT))
from c3g.utils.hashing import sha256_json
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def main():
 p=load(OUT/"C3G_Q2_R1_M4_PROTOCOL.json");inv=load(OUT/"C3G_Q2_R1_M4_PARENT_INVENTORY.json");reuse=load(OUT/"C3G_Q2_R1_M4_REUSE_AUDIT.json");m=lines(OUT/"C3G_Q2_R1_M4_MAPPING.jsonl");w=lines(OUT/"C3G_Q2_R1_M4_NEW_WORKLOAD.jsonl")
 checks={"self_hash":sha256_json({k:v for k,v in p.items() if k!="protocol_sha256"})==p["protocol_sha256"],"authority_routes":p["evidence_lock"]["m1_route"]=="M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN" and p["evidence_lock"]["m2_route"]=="M2_SELECTOR_FEASIBILITY_NEGATIVE_M3_AUTHORIZED_NOT_RUN" and p["evidence_lock"]["m3_route"]=="M3_V2_NONINFERIOR_NO_GAIN_V1_RETAINED_M4_AUTHORIZED_NOT_RUN",
 "parents_26":inv["parent_count"]==26 and len(inv["rows"])==26,"balanced_sides":inv["base_failure_count"]==inv["base_success_count"]==13,
 "outcome_blind_inventory":all(x["candidate_outcome_fields_read"]==0 for x in inv["rows"]),"mapping_208":len(m)==208 and len({(x["canonical_row"],x["candidate_index"]) for x in m})==208,
 "k8_each":all({x["candidate_index"] for x in m if x["canonical_row"]==r}==set(range(8)) for r in p["parent_inventory"]["parents"]),
 "fixed_contract":all(x["formal_fraction"]==.5 and x["repeats"]==3 for x in m),"reuse_330":reuse["accepted_reuse_branches"]==330 and len(reuse["accepted_rows"])==330,
 "new_294":reuse["new_branches"]==294 and len(w)==294,"coordinate_partition":len({(x["canonical_row"],x["candidate_index"],x["repeat"]) for x in reuse["accepted_rows"]}|{(x["canonical_row"],x["candidate_index"],x["repeat"]) for x in w})==624,
 "checkpoint_boundary":p["checkpoint_policy"]["historical_exact_reuse_without_025_is_not_rerun"] and p["checkpoint_policy"]["new_intervention_branches_capture_025"],
 "routes_exact":p["route_precedence"]==["M4_DATASET_UNSTABLE_OR_INCOMPLETE","M4_UNIVERSAL_FIXED_RULE_DOMINATES","M4_DISCOVERY_DATASET_READY_SELECTOR_RETRY_AUTHORIZED","M4_OPPORTUNITY_INSUFFICIENT_GENERATOR_ROUTE"],
 "forbidden_zero":all(v==0 for v in p["forbidden"].values()),"no_execution":not (OUT/"execution").exists()}
 result={"schema_version":"c3g_q2_r1_m4_protocol_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks":checks,"passed":sum(checks.values()),"total":len(checks)};result["validation_sha256"]=sha256_json(result)
 (OUT/"C3G_Q2_R1_M4_PROTOCOL_INDEPENDENT_VALIDATION.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");print(json.dumps(result,sort_keys=True))
 if result["status"]!="PASS":raise SystemExit(1)
if __name__=="__main__":main()
