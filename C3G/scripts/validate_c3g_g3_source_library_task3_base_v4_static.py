#!/usr/bin/env python3
from __future__ import annotations
import ast,hashlib,json,os,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; PR=ROOT/"outputs/c3g_g3_source_library_expansion/preregistration"; PRO=PR/"G3_SOURCE_LIBRARY_TASK3_BASE_V4_PROTOCOL.json"; RUN=ROOT/"scripts/run_c3g_g3_source_library_task3_base_v4.py"; TAR=PR/"G3_SOURCE_LIBRARY_TASK3_BASE_V4_STATIC_INDEPENDENT_VALIDATION.json"
def h(p):
 d=hashlib.sha256();
 with p.open("rb") as f:
  for c in iter(lambda:f.read(1048576),b""): d.update(c)
 return d.hexdigest()
def main():
 if TAR.exists(): raise RuntimeError("G3_TASK3_V4_STATIC_NOT_FRESH")
 p=json.loads(PRO.read_text()); s=RUN.read_text(); ast.parse(s); g=subprocess.run([p["canonical_python"],str(RUN)],cwd=ROOT,env=os.environ.copy(),capture_output=True,text=True,timeout=60)
 checks={"protocol_ready":p.get("status")=="G3_SOURCE_LIBRARY_TASK3_BASE_V4_PROTOCOL_READY","runner_hash":p.get("runner_sha256")==h(RUN),"canonical_python":Path(p["canonical_python"]).is_file(),"root_fresh":not (ROOT/p["output_root"]).exists(),"validator_hash":p.get("validator_sha256")==h(ROOT/p["validator"]),"previous_failure":p.get("previous_v3_failure_preserved") is True,"scope":p.get("scope")=={"task3_max_rows":30,"repeats_per_parent":2,"stop_after_stable_successes":2,"candidate_execution":False,"target_outcome_read":False,"automatic_retry":False},"no_candidate_calls":all(x not in s for x in ('c3g.candidates','get_terminal_success','Candidate(')),"guard_before_runtime":g.returncode!=0,"libero_imports":subprocess.run([p["canonical_python"],"-c","import libero"],capture_output=True).returncode==0}
 r={"schema_version":"c3g_g3_source_library_task3_base_v4_static_validation_v1","status":"G3_SOURCE_LIBRARY_TASK3_BASE_V4_STATIC_PASS_EXECUTION_READY" if all(checks.values()) else "G3_SOURCE_LIBRARY_TASK3_BASE_V4_STATIC_FAIL_CLOSED","checks":checks,"passed":sum(checks.values()),"total":len(checks),"simulator_started":False,"provider_requests":0,"candidate_executions":0,"target_outcome_fields_read":0,"automatic_retry":False}; TAR.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n"); print(json.dumps({"status":r["status"],"checks":f"{r['passed']}/{r['total']}"},sort_keys=True)); return 0 if all(checks.values()) else 1
if __name__=="__main__": raise SystemExit(main())
