#!/usr/bin/env python3
"""Issue one canonical-runtime G3 Task3 v3 authorization."""
from __future__ import annotations
import hashlib,json,os
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; PREREG=ROOT/"outputs/c3g_g3_source_library_expansion/preregistration"; PROTOCOL=PREREG/"G3_SOURCE_LIBRARY_TASK3_BASE_V3_PROTOCOL.json"; STATIC=PREREG/"G3_SOURCE_LIBRARY_TASK3_BASE_V3_STATIC_INDEPENDENT_VALIDATION_V2.json"; AUTH=PREREG/"G3_SOURCE_LIBRARY_TASK3_BASE_V3_AUTHORIZATION.json"; OUT=ROOT/"outputs/c3g_g3_source_library_expansion/task3_base_collection_v3"; RUNNER=ROOT/"scripts/run_c3g_g3_source_library_task3_base_v3.py"
def h(p):
 d=hashlib.sha256();
 with p.open("rb") as f:
  for c in iter(lambda:f.read(1048576),b""): d.update(c)
 return d.hexdigest()
def main():
 if AUTH.exists() or OUT.exists(): raise RuntimeError("G3_TASK3_V3_AUTH_NOT_FRESH")
 p=json.loads(PROTOCOL.read_text()); s=json.loads(STATIC.read_text());
 if s.get("status")!="G3_SOURCE_LIBRARY_TASK3_BASE_V3_STATIC_PASS_EXECUTION_READY": raise RuntimeError("G3_TASK3_V3_STATIC_GATE_NOT_PASS")
 a={"schema_version":"c3g_g3_source_library_task3_base_v3_authorization_v1","status":"G3_SOURCE_LIBRARY_TASK3_BASE_V3_CANONICAL_RUNTIME_AUTHORIZED_ONCE","authorized_at_utc":datetime.now(timezone.utc).isoformat(),"protocol":str(PROTOCOL.relative_to(ROOT)),"protocol_sha256":h(PROTOCOL),"static_validation":str(STATIC.relative_to(ROOT)),"static_validation_sha256":h(STATIC),"runner":str(RUNNER.relative_to(ROOT)),"runner_sha256":h(RUNNER),"output_root":str(OUT.relative_to(ROOT)),"canonical_python":p["canonical_python"],"simulator_execution_authorized":True,"provider_probe_authorized":True,"candidate_execution_authorized":False,"candidate_outcome_read_authorized":False,"target_outcome_read_authorized":False,"automatic_retry":False,"dependency_installation_authorized":False,"protocol_modification_authorized":False,"execution_count":1,"remaining_authority":0,"infrastructure_failure_hard_stop":True,"scope":"G3-A Task3 Base-only source collection; max 30 rows, two repeats, stop after two stable successes; canonical pi0lerobot runtime; no Candidate, no target outcomes, no retry."}
 a["authorization_sha256"]=hashlib.sha256(json.dumps(a,sort_keys=True,separators=(",",":")).encode()).hexdigest(); tmp=AUTH.with_name("."+AUTH.name+".tmp"); tmp.write_text(json.dumps(a,indent=2,sort_keys=True)+"\n"); os.replace(tmp,AUTH); print(json.dumps({"status":a["status"],"output_root":a["output_root"]},sort_keys=True))
if __name__=="__main__": main()
