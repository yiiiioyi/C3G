#!/usr/bin/env python3
import hashlib,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0_V2.json"
from c3g.experiments.f6_r2_execution import _preflight
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 if TARGET.exists() or (OUT/"recovery_attempt_3").exists():raise RuntimeError("T0-v2 not fresh")
 pre=_preflight(ROOT,"c1_oc");paths={"shared_runner":ROOT/"c3g/experiments/f6_r2_execution.py","recovery_runner":ROOT/"c3g/experiments/f7_d_utility_pilot_recovery_execution.py","wrapper":ROOT/"scripts/run_f7_d_utility_pilot_recovery_attempt_3.py","protocol":OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_PROTOCOL.json","protocol_validation":OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_INDEPENDENT_VALIDATION.json","selection":OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json","mapping":OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_MAPPING.jsonl"};r={"schema_version":"c3g_f7_d_attempt_3_execution_t0_v2","status":"F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0_V2_PASS_NOT_RUN","canonical_python":sys.executable,"service_health":pre["health"],"service_identity_sha256":pre["identity_sha"],"launcher_guard_revision_sha256":fh(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_LAUNCHER_GUARD_REVISION.json"),"launcher_guard_validation_sha256":fh(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_LAUNCHER_GUARD_INDEPENDENT_VALIDATION.json"),"source_hashes":{k:fh(p) for k,p in paths.items()},"prior_diagnostic_counters":{"simulator_resets":2,"env_steps":10,"provider_request_attempts":1,"provider_successes":0,"completed_formal_branches":0,"handoff_snapshots":1},"attempt_3_execution_counters":{"simulator_reset":0,"env_step":0,"provider_request":0,"branches":0,"automatic_retry":0}};r["t0_sha256"]=jh(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":r["status"],"service":r["service_identity_sha256"],"counters":r["attempt_3_execution_counters"]},sort_keys=True))
if __name__=="__main__":main()
