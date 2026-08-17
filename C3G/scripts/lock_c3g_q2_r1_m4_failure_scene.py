#!/usr/bin/env python3
"""Permanently hash-lock the M4 attempt-1 prefix and failed partial scene."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset";EX=OUT/"execution";sys.path.insert(0,str(ROOT))
from c3g.utils.hashing import sha256_file,sha256_json
def main():
 failure=json.loads((EX/"C3G_Q2_R1_M4_FAILURE_LOCK.json").read_text())
 if failure["status"]!="M4_INFRASTRUCTURE_FAIL_CLOSED" or failure["completed_new"]!=19:raise RuntimeError("failure lock drift")
 dirs=sorted(p for p in (EX/"branches/oc").glob("row-*/candidate-*/repeat-*") if (p/"branch_summary.json").is_file())
 if len(dirs)!=19:raise RuntimeError("prefix count drift")
 prefix=[]
 for d in dirs:
  s=json.loads((d/"branch_summary.json").read_text());files={str(p.relative_to(d)):sha256_file(p) for p in sorted(d.rglob("*")) if p.is_file()}
  prefix.append({"canonical_row":s["canonical_row"],"candidate_index":s["candidate_index"],"repeat":s["repeat"],"directory":str(d.relative_to(ROOT)),"files_sha256":files,"bytes":sum(p.stat().st_size for p in d.rglob("*") if p.is_file())})
 failed=EX/"branches/oc/row-08/candidate-07/.repeat-1.c3g-q2-r1-m4.tmp.failed"
 ff={str(p.relative_to(failed)):sha256_file(p) for p in sorted(failed.rglob("*")) if p.is_file()}
 scene={"schema_version":"c3g_q2_r1_m4_attempt_1_failure_scene_v1","status":"M4_ATTEMPT_1_EXTERNAL_PI05_CONNECTION_REFUSED_PREFIX_LOCKED_RECOVERY_NOT_AUTHORIZED",
 "primary_failure":"EXTERNAL_POLICY_SERVICE_CONNECTION_REFUSED","failed_coordinate":{"canonical_row":8,"candidate_index":7,"repeat":1,"phase":"pi05_continuation"},
 "formal_reuse_preserved":330,"complete_new_prefix":19,"complete_formal_prefix":349,"remaining_new_including_failed_coordinate":275,
 "prefix_reruns":0,"automatic_retry":False,"scientific_route_published":False,"failure_lock_sha256":sha256_file(EX/"C3G_Q2_R1_M4_FAILURE_LOCK.json"),
 "prefix_rows":prefix,"prefix_file_count":sum(len(x["files_sha256"]) for x in prefix),"prefix_bytes":sum(x["bytes"] for x in prefix),
 "failed_partial":{"directory":str(failed.relative_to(ROOT)),"files_sha256":ff,"file_count":len(ff),"bytes":sum(p.stat().st_size for p in failed.rglob("*") if p.is_file()),"excluded_from_formal":True}}
 scene["scene_sha256"]=sha256_json(scene);path=OUT/"C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json";path.write_text(json.dumps(scene,indent=2,sort_keys=True)+"\n")
 print(json.dumps({"status":scene["status"],"prefix":19,"formal_prefix":349,"files":scene["prefix_file_count"],"failed_partial_files":len(ff)},sort_keys=True))
if __name__=="__main__":main()
