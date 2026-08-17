#!/usr/bin/env python3
from __future__ import annotations
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; PR=ROOT/"outputs/c3g_g3_source_library_expansion/preregistration"; OUT=ROOT/"outputs/c3g_g3_source_library_expansion/task3_base_collection_v5"; PRO=PR/"G3_SOURCE_LIBRARY_TASK3_BASE_V5_PROTOCOL.json"; AUTH=PR/"G3_SOURCE_LIBRARY_TASK3_BASE_V5_AUTHORIZATION.json"; RUN=ROOT/"scripts/run_c3g_g3_source_library_task3_base_v5.py"
def h(p):
 d=hashlib.sha256();
 with p.open("rb") as f:
  for c in iter(lambda:f.read(1048576),b""): d.update(c)
 return d.hexdigest()
def main():
 if PRO.exists() or AUTH.exists() or OUT.exists(): raise RuntimeError("G3_TASK3_V5_NOT_FRESH")
 old=PR/"G3_SOURCE_LIBRARY_TASK3_BASE_V4_AUTHORIZATION.json"; fail=ROOT/"outputs/c3g_g3_source_library_expansion/task3_base_collection_v4/G3_TASK3_BASE_COLLECTION_FAILURE.json"; v1=ROOT/"scripts/run_c3g_g3_source_library_task3_base.py"; protocol=PR/"G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"; validator=ROOT/"scripts/validate_c3g_g3_source_library_expansion.py"; validation=PR/"G3_SOURCE_LIBRARY_EXPANSION_INDEPENDENT_VALIDATION.json"
 p={"schema_version":"c3g_g3_source_library_task3_base_v5_protocol_v1","status":"G3_SOURCE_LIBRARY_TASK3_BASE_V5_PROTOCOL_READY","runner":str(RUN.relative_to(ROOT)),"runner_sha256":h(RUN),"frozen_runner":str(v1.relative_to(ROOT)),"frozen_runner_sha256":h(v1),"protocol":str(protocol.relative_to(ROOT)),"protocol_sha256":h(protocol),"validation":str(validation.relative_to(ROOT)),"validator":str(validator.relative_to(ROOT)),"validator_sha256":h(validator),"canonical_python":"/home/yixiuhong/.conda/envs/pi0lerobot/bin/python","output_root":str(OUT.relative_to(ROOT)),"scope":{"task3_max_rows":30,"repeats_per_parent":2,"stop_after_stable_successes":2,"candidate_execution":False,"target_outcome_read":False,"automatic_retry":False},"previous_v4_failure_preserved":fail.is_file(),"previous_v4_authorization_sha256":h(old),"authorization_issued":False}
 t=PRO.with_name("."+PRO.name+".tmp"); t.write_text(json.dumps(p,indent=2,sort_keys=True)+"\n"); os.replace(t,PRO); print(json.dumps({"status":p["status"],"runner_sha256":p["runner_sha256"]},sort_keys=True))
if __name__=="__main__": main()
