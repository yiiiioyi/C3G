#!/usr/bin/env python3
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset";sys.path.insert(0,str(ROOT))
from c3g.utils.hashing import sha256_file,sha256_json
def main():
 s=json.loads((OUT/"C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json").read_text());checks={}
 checks["self_hash"]=sha256_json({k:v for k,v in s.items() if k!="scene_sha256"})==s["scene_sha256"]
 checks["classification"]=s["primary_failure"]=="EXTERNAL_POLICY_SERVICE_CONNECTION_REFUSED" and not s["automatic_retry"] and not s["scientific_route_published"]
 checks["counts"]=s["complete_new_prefix"]==19 and s["complete_formal_prefix"]==349 and s["remaining_new_including_failed_coordinate"]==275
 checks["prefix_unique"]=len(s["prefix_rows"])==19 and len({(x["canonical_row"],x["candidate_index"],x["repeat"]) for x in s["prefix_rows"]})==19
 checks["prefix_hashes"]=all(sha256_file(ROOT/x["directory"]/n)==h for x in s["prefix_rows"] for n,h in x["files_sha256"].items())
 f=s["failed_partial"];checks["failed_partial_hashes"]=f["file_count"]==4 and f["excluded_from_formal"] and all(sha256_file(ROOT/f["directory"]/n)==h for n,h in f["files_sha256"].items())
 checks["no_completion"]=not (OUT/"execution/C3G_Q2_R1_M4_COMPLETION.json").exists()
 checks["no_route"]=not (OUT/"C3G_Q2_R1_M4_ROUTE.json").exists()
 result={"schema_version":"c3g_q2_r1_m4_failure_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks":checks,"passed":sum(checks.values()),"total":len(checks)};result["validation_sha256"]=sha256_json(result)
 (OUT/"C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");print(json.dumps(result,sort_keys=True))
 if result["status"]!="PASS":raise SystemExit(1)
if __name__=="__main__":main()
