#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/c3g_q2_r1_v1/m1_fixed_duration_k8";TARGET=OUT/"C3G_Q2_R1_M1_POST_PUBLICATION_AUDIT.json"
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("audit exists")
 m=load(OUT/"C3G_Q2_R1_M1_PUBLICATION_MANIFEST.json");v=load(OUT/"C3G_Q2_R1_M1_PUBLICATION_INDEPENDENT_VALIDATION.json");r=load(OUT/"C3G_Q2_R1_M1_ROUTE.json");c=load(OUT/"execution/C3G_Q2_R1_M1_COMPLETION.json");checks={"publication_unchanged":all(sha256_file(OUT/name)==h for name,h in m["files_sha256"].items()),"validation_pass":v["status"]=="PASS" and v["recomputed_route"]==r["unique_route"],"formal_counts_unchanged":(c["formal"],c["reuse"],c["new"])==(288,72,216) and not c["automatic_retry"],"hard_stops_zero":all(x==0 for x in r["execution_counters"].values()),"route_is_unique":r["unique_route"] in r["route_precedence"]};status="PASS" if all(checks.values()) else "FAIL";x={"schema_version":"c3g_q2_r1_m1_post_audit_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"route":r["unique_route"]};x["audit_sha256"]=sha256_json(x);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(x,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}","route":r["unique_route"]},sort_keys=True))
 if status!="PASS":raise RuntimeError("post audit failed")
if __name__=="__main__":main()
