#!/usr/bin/env python3
"""Prepare G3 Task3 canonical-runtime v3 recovery."""
from __future__ import annotations
import hashlib, json, os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; PREREG=ROOT/"outputs/c3g_g3_source_library_expansion/preregistration"; OUT=ROOT/"outputs/c3g_g3_source_library_expansion/task3_base_collection_v3"; PROTOCOL=PREREG/"G3_SOURCE_LIBRARY_TASK3_BASE_V3_PROTOCOL.json"; AUTH=PREREG/"G3_SOURCE_LIBRARY_TASK3_BASE_V3_AUTHORIZATION.json"; RUNNER=ROOT/"scripts/run_c3g_g3_source_library_task3_base_v3.py"
def h(p):
 d=hashlib.sha256();
 with p.open("rb") as f:
  for c in iter(lambda:f.read(1048576),b""): d.update(c)
 return d.hexdigest()
def main():
 if PROTOCOL.exists() or AUTH.exists() or OUT.exists(): raise RuntimeError("G3_TASK3_V3_NOT_FRESH")
 old=PREREG/"G3_SOURCE_LIBRARY_TASK3_BASE_V2_AUTHORIZATION.json"; failure=ROOT/"outputs/c3g_g3_source_library_expansion/task3_base_collection_v2/G3_TASK3_BASE_COLLECTION_FAILURE.json"
 p={"schema_version":"c3g_g3_source_library_task3_base_v3_protocol_v1","status":"G3_SOURCE_LIBRARY_TASK3_BASE_V3_PROTOCOL_READY","runner":str(RUNNER.relative_to(ROOT)),"runner_sha256":h(RUNNER),"canonical_python":"/home/yixiuhong/.conda/envs/pi0lerobot/bin/python","output_root":str(OUT.relative_to(ROOT)),"display":":99","required_environment":{"MUJOCO_GL":"glx","PYOPENGL_PLATFORM":"glx","LIBGL_ALWAYS_SOFTWARE":"1","C3G_DEVICE":"cpu","CUDA_VISIBLE_DEVICES":""},"scope":{"task3_max_rows":30,"repeats_per_parent":2,"stop_after_stable_successes":2,"candidate_execution":False,"target_outcome_read":False,"automatic_retry":False,"dependency_installation":False},"previous_v2_failure_preserved":failure.is_file(),"previous_v2_authorization_sha256":h(old),"previous_v2_failure_sha256":h(failure),"authorization_issued":False}
 tmp=PROTOCOL.with_name("."+PROTOCOL.name+".tmp"); tmp.write_text(json.dumps(p,indent=2,sort_keys=True)+"\n"); os.replace(tmp,PROTOCOL); print(json.dumps({"status":p["status"],"runner_sha256":p["runner_sha256"]},sort_keys=True))
if __name__=="__main__": main()
