#!/usr/bin/env python3
"""Lock F7-D execution code/environment at zero reset/provider count."""
import hashlib,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_EXECUTION_T0.json"
from c3g.experiments.f6_r2_execution import _preflight
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 if TARGET.exists() or (OUT/"branches").exists():raise RuntimeError("T0 not fresh")
 pre=_preflight(ROOT,"c1_oc");r={"schema_version":"c3g_f7_d_execution_t0_v1","status":"F7_D_EXECUTION_T0_PASS_NOT_RUN","canonical_python":sys.executable,"service_health":pre["health"],"service_identity_sha256":pre["identity_sha"],"source_hashes":{"shared_runner":fh(ROOT/"c3g/experiments/f6_r2_execution.py"),"pilot_runner":fh(ROOT/"c3g/experiments/f7_d_utility_pilot_execution.py"),"wrapper":fh(ROOT/"scripts/run_f7_d_utility_pilot.py"),"revision_2":fh(OUT/"F7_D_PILOT_PROTOCOL_REVISION_2.json"),"revision_2_validation":fh(OUT/"F7_D_PILOT_REVISION_2_INDEPENDENT_VALIDATION.json"),"mapping":fh(OUT/"F7_D_MAPPING_REVISION_1.jsonl")},"execution_counters":{"simulator_reset":0,"env_step":0,"provider_request":0,"branches":0,"automatic_retry":0}};r["t0_sha256"]=jh(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":r["status"],"service":r["service_identity_sha256"],"counters":r["execution_counters"]},sort_keys=True))
if __name__=="__main__":main()
