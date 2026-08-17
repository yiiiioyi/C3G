#!/usr/bin/env python3
from __future__ import annotations
import hashlib,json,os
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; PR=ROOT/"outputs/c3g_g3_source_library_expansion/preregistration"; PRO=PR/"G3_SOURCE_LIBRARY_TASK3_BASE_V5_PROTOCOL.json"; STA=PR/"G3_SOURCE_LIBRARY_TASK3_BASE_V5_STATIC_INDEPENDENT_VALIDATION.json"; AUTH=PR/"G3_SOURCE_LIBRARY_TASK3_BASE_V5_AUTHORIZATION.json"; OUT=ROOT/"outputs/c3g_g3_source_library_expansion/task3_base_collection_v5"; V1=ROOT/"scripts/run_c3g_g3_source_library_task3_base.py"; VAL=ROOT/"scripts/validate_c3g_g3_source_library_expansion.py"; P=ROOT/"outputs/c3g_g3_source_library_expansion/preregistration/G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"; V=ROOT/"outputs/c3g_g3_source_library_expansion/preregistration/G3_SOURCE_LIBRARY_EXPANSION_INDEPENDENT_VALIDATION.json"
def h(p):
 d=hashlib.sha256();
 with p.open("rb") as f:
  for c in iter(lambda:f.read(1048576),b""): d.update(c)
 return d.hexdigest()
def main():
 if AUTH.exists() or OUT.exists(): raise RuntimeError("G3_TASK3_V5_AUTH_NOT_FRESH")
 s=json.loads(STA.read_text());
 if s.get("status")!="G3_SOURCE_LIBRARY_TASK3_BASE_V5_STATIC_PASS_EXECUTION_READY": raise RuntimeError("G3_TASK3_V5_STATIC_GATE_NOT_PASS")
 a={"schema_version":"c3g_g3_source_library_task3_base_v5_authorization_v1","status":"G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_AUTHORIZED_ONCE","recovery_status":"G3_SOURCE_LIBRARY_TASK3_BASE_V5_CANONICAL_RUNTIME_AUTHORIZED_ONCE","authorized_at_utc":datetime.now(timezone.utc).isoformat(),"protocol":str(P.relative_to(ROOT)),"protocol_sha256":h(P),"static_validation":str(STA.relative_to(ROOT)),"static_validation_sha256":h(STA),"runner":str(V1.relative_to(ROOT)),"runner_sha256":h(V1),"recovery_runner":str((ROOT/"scripts/run_c3g_g3_source_library_task3_base_v5.py").relative_to(ROOT)),"recovery_runner_sha256":h(ROOT/"scripts/run_c3g_g3_source_library_task3_base_v5.py"),"output_root":str(OUT.relative_to(ROOT)),"validator":str(VAL.relative_to(ROOT)),"validator_sha256":h(VAL),"canonical_python":"/home/yixiuhong/.conda/envs/pi0lerobot/bin/python","candidate_execution_authorized":False,"candidate_outcome_read_authorized":False,"target_outcome_read_authorized":False,"automatic_retry":False,"dependency_installation_authorized":False,"protocol_modification_authorized":False,"execution_count":1,"remaining_authority":0,"stop_after_stable_successes":2,"task3_max_rows":30,"task3_repeats_per_parent":2,"infrastructure_failure_hard_stop":True,"previous_failure_roots":["task3_base_collection_v1","task3_base_collection_v2","task3_base_collection_v3","task3_base_collection_v4"],"scope":"G3-A Task3 Base-only source collection; original protocol/runner/validator identity preserved; canonical runtime only; no Candidate, target outcome, retry, install, or protocol change."}
 a["authorization_sha256"]=hashlib.sha256(json.dumps(a,sort_keys=True,separators=(",",":")).encode()).hexdigest(); t=AUTH.with_name("."+AUTH.name+".tmp"); t.write_text(json.dumps(a,indent=2,sort_keys=True)+"\n"); os.replace(t,AUTH); print(json.dumps({"status":a["recovery_status"],"output_root":a["output_root"]},sort_keys=True))
if __name__=="__main__": main()
