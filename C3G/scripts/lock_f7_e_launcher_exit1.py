#!/usr/bin/env python3
"""Permanently lock the post-completion xvfb-run cleanup exit-1 scene."""
import json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_e_fixed_duration_rule_v1";TARGET=OUT/"F7_E_LAUNCHER_EXIT1_LOCK.json"
sys.path.insert(0,str(ROOT))
from c3g.utils.hashing import sha256_file,sha256_json
def main():
 if TARGET.exists():raise RuntimeError("launcher lock exists")
 cpath=OUT/"execution/F7_E_COMPLETION.json";rpath=OUT/"execution/F7_E_BRANCH_ROWS.jsonl";c=json.loads(cpath.read_text())
 if c["formal"]!=18 or c["status"]!="F7_E_FIXED_RULE_COMPLETE_PENDING_INDEPENDENT_VALIDATION":raise RuntimeError("atomic Python completion absent")
 result={"schema_version":"c3g_f7_e_launcher_exit1_lock_v1","status":"F7_E_PYTHON_COMPLETE_XVFB_CLEANUP_EXIT1_LOCKED","launcher_exit_code":1,"python_runner_exit_before_wrapper_cleanup":0,"stderr_signature":"/usr/bin/xvfb-run: line 186: kill: PID: No such process","classification":"XVFB_CLEANUP_ALREADY_EXITED_PID_AFTER_ATOMIC_PYTHON_COMPLETION","completion_sha256":sha256_file(cpath),"branch_rows_sha256":sha256_file(rpath),"completed_formal":18,"automatic_retry":False,"rerun_authorized":False};result["lock_sha256"]=sha256_json(result);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":result["status"],"rerun":False},sort_keys=True))
if __name__=="__main__":main()
