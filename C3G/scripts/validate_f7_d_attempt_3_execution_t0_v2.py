#!/usr/bin/env python3
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0_V2_INDEPENDENT_VALIDATION.json"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("T0-v2 validation exists")
 t=load(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0_V2.json");paths={"shared_runner":ROOT/"c3g/experiments/f6_r2_execution.py","recovery_runner":ROOT/"c3g/experiments/f7_d_utility_pilot_recovery_execution.py","wrapper":ROOT/"scripts/run_f7_d_utility_pilot_recovery_attempt_3.py","protocol":OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_PROTOCOL.json","protocol_validation":OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_INDEPENDENT_VALIDATION.json","selection":OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json","mapping":OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_MAPPING.jsonl"};checks={"self_hash":jh({k:v for k,v in t.items() if k!="t0_sha256"})==t["t0_sha256"],"sources":all(fh(p)==t["source_hashes"][k] for k,p in paths.items()),"guard_validation":load(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_LAUNCHER_GUARD_INDEPENDENT_VALIDATION.json")["status"]=="PASS","canonical_python":t["canonical_python"]=="/home/yixiuhong/.conda/envs/pi0lerobot/bin/python","service":t["service_health"].get("status")=="healthy" and t["service_identity_sha256"]=="ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64","prior_exact":t["prior_diagnostic_counters"]=={"simulator_resets":2,"env_steps":10,"provider_request_attempts":1,"provider_successes":0,"completed_formal_branches":0,"handoff_snapshots":1},"zero_new":all(x==0 for x in t["attempt_3_execution_counters"].values()),"no_execution":not (OUT/"recovery_attempt_3").exists()};v={"schema_version":"c3g_f7_d_attempt_3_execution_t0_v2_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError([k for k,x in checks.items() if not x])
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","execution":"NOT_RUN"},sort_keys=True))
if __name__=="__main__":main()
