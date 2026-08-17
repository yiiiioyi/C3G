#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_e_fixed_duration_rule_v1";TARGET=OUT/"F7_E_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
sys.path.insert(0,str(ROOT))
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 t=load(OUT/"F7_E_EXECUTION_T0.json");p=load(OUT/"F7_E_PROTOCOL.json")
 paths={"shared_runner":ROOT/"c3g/experiments/f6_r2_execution.py","runner":ROOT/"c3g/experiments/f7_e_fixed_rule_execution.py","wrapper":ROOT/"scripts/run_f7_e_fixed_rule.py","protocol":OUT/"F7_E_PROTOCOL.json","protocol_validation":OUT/"F7_E_PROTOCOL_INDEPENDENT_VALIDATION.json","inventory":OUT/"F7_E_NONPILOT_PARENT_INVENTORY.json","workload":OUT/"F7_E_FIXED_WORKLOAD.jsonl"}
 checks={"t0_self_hash":sha256_json({k:v for k,v in t.items() if k!="t0_sha256"})==t["t0_sha256"],"source_hashes_exact":all(sha256_file(x)==t["source_hashes"][k] for k,x in paths.items()),"service_identity_locked":t["service_identity_sha256"]==p["service"]["expected_identity_sha256"],"service_health_pass":t["service_health_status"]=="healthy","zero_execution":all(x==0 for x in t["execution_counters"].values()),"formal_exact":t["formal"]==18,"execution_fresh":not (OUT/"execution").exists()}
 status="PASS" if all(checks.values()) else "FAIL";r={"schema_version":"c3g_f7_e_execution_t0_validation_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks)};r["validation_sha256"]=sha256_json(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}"},sort_keys=True))
 if status!="PASS":raise RuntimeError("T0 validation failed")
if __name__=="__main__":main()
