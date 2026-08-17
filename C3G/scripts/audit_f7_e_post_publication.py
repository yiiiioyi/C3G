#!/usr/bin/env python3
"""Final read-only consistency audit; writes only its audit record."""
import json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/f7_e_fixed_duration_rule_v1";TARGET=OUT/"F7_E_POST_PUBLICATION_READ_ONLY_AUDIT.json"
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("audit exists")
 m=load(OUT/"F7_E_PUBLICATION_MANIFEST.json");v=load(OUT/"F7_E_PUBLICATION_INDEPENDENT_VALIDATION.json");r=load(OUT/"F7_E_ROUTE.json");c=load(OUT/"execution/F7_E_COMPLETION.json")
 checks={"manifest_files_unchanged":all(sha256_file(OUT/name)==h for name,h in m["files_sha256"].items()),"validation_pass":v["status"]=="PASS" and v["recomputed_route"]==r["unique_route"],"unique_route_exact":r["unique_route"]=="F7_E_SELECTOR_NECESSARY","formal_execution_unchanged":c["formal"]==18 and c["new"]==18 and c["reuse"]==0 and c["automatic_retry"] is False,"hard_stop_zero":all(x==0 for x in r["execution_counters"].values())};status="PASS" if all(checks.values()) else "FAIL";result={"schema_version":"c3g_f7_e_post_publication_audit_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"published_route":r["unique_route"]};result["audit_sha256"]=sha256_json(result);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}","route":r["unique_route"]},sort_keys=True))
 if status!="PASS":raise RuntimeError("post audit failed")
if __name__=="__main__":main()
