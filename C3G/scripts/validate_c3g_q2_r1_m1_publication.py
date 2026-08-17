#!/usr/bin/env python3
"""Independent recomputation of the published M1 matrix gate and route."""
import json,os,sys
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/c3g_q2_r1_v1/m1_fixed_duration_k8";EX=OUT/"execution";TARGET=OUT/"C3G_Q2_R1_M1_PUBLICATION_INDEPENDENT_VALIDATION.json"
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 p=load(OUT/"C3G_Q2_R1_M1_PROTOCOL.json");matrix=load(OUT/"C3G_Q2_R1_M1_OPPORTUNITY_MATRIX.json");gate=load(OUT/"C3G_Q2_R1_M1_GATE.json");route=load(OUT/"C3G_Q2_R1_M1_ROUTE.json");manifest=load(OUT/"C3G_Q2_R1_M1_PUBLICATION_MANIFEST.json");rows=lines(EX/"C3G_Q2_R1_M1_FORMAL_ROWS.jsonl");checks={}
 checks["manifest_self_hash"]=sha256_json({k:v for k,v in manifest.items() if k!="manifest_sha256"})==manifest["manifest_sha256"]
 checks["published_hashes_exact"]=all(sha256_file(OUT/name)==h for name,h in manifest["files_sha256"].items())
 checks["source_hashes_exact"]=manifest["sources"]=={"protocol":sha256_file(OUT/"C3G_Q2_R1_M1_PROTOCOL.json"),"completion":sha256_file(EX/"C3G_Q2_R1_M1_COMPLETION.json"),"completion_validation":sha256_file(OUT/"C3G_Q2_R1_M1_COMPLETION_INDEPENDENT_VALIDATION.json")}
 checks["matrix_self_hash"]=sha256_json({k:v for k,v in matrix.items() if k!="matrix_sha256"})==matrix["matrix_sha256"]
 checks["gate_self_hash"]=sha256_json({k:v for k,v in gate.items() if k!="gate_sha256"})==gate["gate_sha256"]
 checks["route_self_hash"]=sha256_json({k:v for k,v in route.items() if k!="route_sha256"})==route["route_sha256"]
 groups=defaultdict(list)
 for r in rows:groups[(r["canonical_row"],r["candidate_index"])].append(r)
 stable={k:len(v)==3 and len({x["terminal_success"] for x in v})==1 for k,v in groups.items()};truth={k:"STABLE_SUCCESS" if stable[k] and all(x["terminal_success"] for x in v) else "STABLE_FAILURE" if stable[k] else "UNSTABLE" for k,v in groups.items()};parents=p["parent_inventory"]["parents"];failures=p["parent_inventory"]["base_failure"]
 rescue=[parent for parent in failures if any(truth[(parent,c)]=="STABLE_SUCCESS" for c in range(1,8))];alts=[parent for parent in failures if truth[(parent,1)]=="STABLE_FAILURE" and any(truth[(parent,c)]=="STABLE_SUCCESS" for c in range(2,8))];dep=[parent for parent in parents if any(truth[(parent,c)]=="STABLE_SUCCESS" for c in range(1,8)) and any(truth[(parent,c)]=="STABLE_FAILURE" for c in range(1,8))];harm1=[parent for parent in p["parent_inventory"]["base_success"] if truth[(parent,1)]=="STABLE_FAILURE"]
 stable_count=sum(stable.values());clauses={"all_96_arms_stable":stable_count==96,"minimum_stable_rescue_parents":len(rescue)>=2,"minimum_parent_specific_alternative_parents":len(alts)>=1,"minimum_candidate_dependent_parents":len(dep)>=2};m2=all(clauses.values());fixed=stable_count==96 and all(truth[(x,1)]=="STABLE_SUCCESS" for x in rescue) and not harm1;noopp=stable_count==96 and not rescue;recomputed="M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN" if m2 else "M1_FIXED_RULE_DOMINATES_SELECTOR_NOT_NECESSARY" if fixed else "M1_NO_FIXED_DURATION_OPPORTUNITY" if noopp else "M1_MATRIX_UNSTABLE_FAIL_CLOSED"
 checks["formal_inventory_exact"]=len(rows)==288 and len(groups)==96 and all(len(v)==3 for v in groups.values())
 checks["metrics_recomputed"]=gate["stable_arms"]==stable_count and gate["stable_rescue_parents"]==rescue and gate["parent_specific_alternative_parents"]==alts and gate["candidate_dependent_parents"]==dep and gate["slot1_harm_success_parents"]==harm1
 checks["gate_clauses_recomputed"]=gate["m2_clauses"]==clauses and gate["m2_authorized"]==m2
 checks["unique_route_recomputed"]=recomputed==gate["selected_route"]==route["unique_route"]
 checks["no_parent_split_or_training"]=p["m2_split_boundary"].startswith("all future M2 train/test folds grouped by canonical_row") and all(v==0 for v in route["execution_counters"].values())
 status="PASS" if all(checks.values()) else "FAIL";r={"schema_version":"c3g_q2_r1_m1_publication_validation_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"recomputed_route":recomputed,"recomputed":{"stable_arms":stable_count,"rescue_parents":rescue,"alternative_parents":alts,"candidate_dependent_parents":dep,"slot1_harm_success_parents":harm1},"validation_execution":{"simulator":0,"env_step":0,"provider":0,"training":0,"calibration":0,"locked":0}};r["validation_sha256"]=sha256_json(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}","route":recomputed},sort_keys=True))
 if status!="PASS":raise RuntimeError("M1 publication validation failed")
if __name__=="__main__":main()
