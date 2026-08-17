#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/c3g_q2_r1_v1/m1_fixed_duration_k8";TARGET=OUT/"C3G_Q2_R1_M1_EXECUTION_T0.json"
from c3g.experiments.f6_r2_execution import _preflight
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists() or (OUT/"execution").exists():raise RuntimeError("T0/execution not fresh")
 p=load(OUT/"C3G_Q2_R1_M1_PROTOCOL.json");v=load(OUT/"C3G_Q2_R1_M1_PROTOCOL_INDEPENDENT_VALIDATION.json")
 if p["status"]!="C3G_Q2_R1_M1_PREREGISTERED_NOT_RUN" or v["status"]!="PASS":raise RuntimeError("protocol invalid")
 service=_preflight(ROOT,"c1_oc");paths={"shared_runner":ROOT/"c3g/experiments/f6_r2_execution.py","runner":ROOT/"c3g/experiments/c3g_q2_r1_m1_execution.py","wrapper":ROOT/"scripts/run_c3g_q2_r1_m1.py","protocol":OUT/"C3G_Q2_R1_M1_PROTOCOL.json","protocol_validation":OUT/"C3G_Q2_R1_M1_PROTOCOL_INDEPENDENT_VALIDATION.json","workload":OUT/"C3G_Q2_R1_M1_WORKLOAD.jsonl","reuse":OUT/"C3G_Q2_R1_M1_REUSE_INVENTORY.json"}
 r={"schema_version":"c3g_q2_r1_m1_execution_t0_v1","status":"C3G_Q2_R1_M1_EXECUTION_T0_PASS_NOT_RUN","source_hashes":{k:sha256_file(x) for k,x in paths.items()},"service_identity_sha256":service["identity_sha"],"service_health_status":service["health"].get("status"),"service_pid":service["health"].get("pid"),"formal":288,"reuse":72,"new":216,"execution_counters":{"simulator_reset":0,"env_step":0,"provider_inference":0,"training":0,"generator_mutation":0,"calibration":0,"locked":0}};r["t0_sha256"]=sha256_json(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":r["status"],"service":r["service_health_status"],"identity":r["service_identity_sha256"]},sort_keys=True))
if __name__=="__main__":main()
