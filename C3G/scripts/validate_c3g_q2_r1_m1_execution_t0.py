#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/c3g_q2_r1_v1/m1_fixed_duration_k8";TARGET=OUT/"C3G_Q2_R1_M1_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 t=load(OUT/"C3G_Q2_R1_M1_EXECUTION_T0.json");p=load(OUT/"C3G_Q2_R1_M1_PROTOCOL.json");paths={"shared_runner":ROOT/"c3g/experiments/f6_r2_execution.py","runner":ROOT/"c3g/experiments/c3g_q2_r1_m1_execution.py","wrapper":ROOT/"scripts/run_c3g_q2_r1_m1.py","protocol":OUT/"C3G_Q2_R1_M1_PROTOCOL.json","protocol_validation":OUT/"C3G_Q2_R1_M1_PROTOCOL_INDEPENDENT_VALIDATION.json","workload":OUT/"C3G_Q2_R1_M1_WORKLOAD.jsonl","reuse":OUT/"C3G_Q2_R1_M1_REUSE_INVENTORY.json"};checks={"self_hash":sha256_json({k:v for k,v in t.items() if k!="t0_sha256"})==t["t0_sha256"],"source_hashes":all(sha256_file(x)==t["source_hashes"][k] for k,x in paths.items()),"service_exact":t["service_identity_sha256"]=="ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64" and t["service_health_status"]=="healthy","counts_exact":(t["formal"],t["reuse"],t["new"])==(288,72,216),"zero_execution":all(v==0 for v in t["execution_counters"].values()),"execution_fresh":not (OUT/"execution").exists(),"forbidden_zero":all(v==0 for v in p["forbidden"].values())};status="PASS" if all(checks.values()) else "FAIL";r={"schema_version":"c3g_q2_r1_m1_t0_validation_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks)};r["validation_sha256"]=sha256_json(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}"},sort_keys=True))
 if status!="PASS":raise RuntimeError("T0 validation failed")
if __name__=="__main__":main()
