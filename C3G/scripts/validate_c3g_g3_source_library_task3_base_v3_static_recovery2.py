#!/usr/bin/env python3
"""Recovery-2 static validation; preserves the first validator failure."""
from __future__ import annotations
import ast, hashlib, json, os, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; PREREG=ROOT/"outputs/c3g_g3_source_library_expansion/preregistration"; PROTOCOL=PREREG/"G3_SOURCE_LIBRARY_TASK3_BASE_V3_PROTOCOL.json"; RUNNER=ROOT/"scripts/run_c3g_g3_source_library_task3_base_v3.py"; TARGET=PREREG/"G3_SOURCE_LIBRARY_TASK3_BASE_V3_STATIC_INDEPENDENT_VALIDATION_V2.json"
def h(p):
 d=hashlib.sha256()
 with p.open("rb") as f:
  for c in iter(lambda:f.read(1048576),b""): d.update(c)
 return d.hexdigest()
def main():
 if TARGET.exists(): raise RuntimeError("G3_TASK3_V3_STATIC_V2_NOT_FRESH")
 p=json.loads(PROTOCOL.read_text()); s=RUNNER.read_text(); ast.parse(s); guard=subprocess.run([p["canonical_python"],str(RUNNER)],cwd=ROOT,env={k:v for k,v in os.environ.items() if k!="C3G_G3_TASK3_ROOT"},capture_output=True,text=True,timeout=60)
 checks={"protocol_ready":p.get("status")=="G3_SOURCE_LIBRARY_TASK3_BASE_V3_PROTOCOL_READY","runner_hash":p.get("runner_sha256")==h(RUNNER),"canonical_python_exists":Path(p["canonical_python"]).is_file(),"root_fresh":not (ROOT/p["output_root"]).exists(),"previous_failure_preserved":p.get("previous_v2_failure_preserved") is True,"scope_frozen":p.get("scope")=={"task3_max_rows":30,"repeats_per_parent":2,"stop_after_stable_successes":2,"candidate_execution":False,"target_outcome_read":False,"automatic_retry":False,"dependency_installation":False},"fresh_v3_binding":'task3_base_collection_v3' in s and 'task3_base_collection_v2' not in s,"no_candidate_calls":all(x not in s for x in ('c3g.candidates','get_terminal_success','Candidate(')),"no_target_outcome_calls":all(x not in s for x in ('terminal_success','terminal_reason','outcome_fields')),"guard_before_runtime":guard.returncode!=0,"libero_imports":subprocess.run([p["canonical_python"],"-c","import libero; print(libero.__file__)"],capture_output=True,text=True).returncode==0}
 r={"schema_version":"c3g_g3_source_library_task3_base_v3_static_validation_v2","status":"G3_SOURCE_LIBRARY_TASK3_BASE_V3_STATIC_PASS_EXECUTION_READY" if all(checks.values()) else "G3_SOURCE_LIBRARY_TASK3_BASE_V3_STATIC_FAIL_CLOSED","checks":checks,"passed":sum(checks.values()),"total":len(checks),"supersedes":"G3_SOURCE_LIBRARY_TASK3_BASE_V3_STATIC_INDEPENDENT_VALIDATION.json","simulator_started":False,"provider_requests":0,"candidate_executions":0,"target_outcome_fields_read":0,"automatic_retry":False}
 TARGET.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n"); print(json.dumps({"status":r["status"],"checks":f"{r['passed']}/{r['total']}"},sort_keys=True)); return 0 if all(checks.values()) else 1
if __name__=="__main__": raise SystemExit(main())
