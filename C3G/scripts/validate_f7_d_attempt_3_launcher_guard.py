#!/usr/bin/env python3
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_LAUNCHER_GUARD_INDEPENDENT_VALIDATION.json"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("guard validation exists")
 r=load(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_LAUNCHER_GUARD_REVISION.json");text=(ROOT/"c3g/experiments/f7_d_utility_pilot_recovery_execution.py").read_text();checks={"self_hash":jh({k:v for k,v in r.items() if k!="revision_sha256"})==r["revision_sha256"],"runner_hash":fh(ROOT/"c3g/experiments/f7_d_utility_pilot_recovery_execution.py")==r["runner_sha256"],"guard_fix":"recovery_attempt_{attempt}.py" in text and 't0_version = "_V2" if attempt == 3 else ""' in text,"zero_execution":all(r["failed_launch"][k]==0 for k in ("simulator_resets","env_steps","provider_requests","branches")),"science_unchanged":not r["fix"]["scientific_logic_changed"] and not r["fix"]["request_namespace_changed"],"no_execution_path":not (OUT/"recovery_attempt_3").exists()};v={"schema_version":"c3g_f7_d_attempt_3_launcher_guard_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError([k for k,x in checks.items() if not x])
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","execution":"NOT_RUN"},sort_keys=True))
if __name__=="__main__":main()
