#!/usr/bin/env python3
"""Lock F7-E execution sources and live service identity without inference."""
import json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from c3g.experiments.f6_r2_execution import _preflight
from c3g.utils.hashing import sha256_file,sha256_json
OUT=ROOT/"outputs/f7_e_fixed_duration_rule_v1";TARGET=OUT/"F7_E_EXECUTION_T0.json"
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists() or (OUT/"execution").exists():raise RuntimeError("T0/execution path not fresh")
 p=load(OUT/"F7_E_PROTOCOL.json");v=load(OUT/"F7_E_PROTOCOL_INDEPENDENT_VALIDATION.json")
 if p["status"]!="F7_E_FIXED_RULE_PREREGISTERED_NOT_RUN" or v["status"]!="PASS":raise RuntimeError("protocol authority invalid")
 service=_preflight(ROOT,"c1_oc")
 if service["identity_sha"]!=p["service"]["expected_identity_sha256"]:raise RuntimeError("service identity drift")
 paths={"shared_runner":ROOT/"c3g/experiments/f6_r2_execution.py","runner":ROOT/"c3g/experiments/f7_e_fixed_rule_execution.py","wrapper":ROOT/"scripts/run_f7_e_fixed_rule.py","protocol":OUT/"F7_E_PROTOCOL.json","protocol_validation":OUT/"F7_E_PROTOCOL_INDEPENDENT_VALIDATION.json","inventory":OUT/"F7_E_NONPILOT_PARENT_INVENTORY.json","workload":OUT/"F7_E_FIXED_WORKLOAD.jsonl"}
 result={"schema_version":"c3g_f7_e_execution_t0_v1","status":"F7_E_EXECUTION_T0_PASS_NOT_RUN","source_hashes":{k:sha256_file(x) for k,x in paths.items()},"service_identity_sha256":service["identity_sha"],"service_health_status":service["health"].get("status"),"service_pid":service["health"].get("pid"),"formal":18,"execution_counters":{"simulator_reset":0,"env_step":0,"provider_inference":0,"training":0,"generator_mutation":0,"calibration":0,"locked":0}}
 result["t0_sha256"]=sha256_json(result);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":result["status"],"service":service["health"].get("status"),"identity":service["identity_sha"]},sort_keys=True))
if __name__=="__main__":main()
