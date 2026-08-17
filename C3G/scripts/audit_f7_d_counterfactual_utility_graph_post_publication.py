#!/usr/bin/env python3
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];RUN=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1/recovery_attempt_3";TARGET=RUN/"F7_D_POST_PUBLICATION_READ_ONLY_AUDIT.json"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("audit exists")
 validation=load(RUN/"F7_D_UTILITY_GRAPH_PUBLICATION_INDEPENDENT_VALIDATION.json");route=load(RUN/"F7_D_ROUTE.json");current={k:fh(RUN/name) for k,name in {"graph":"F7_D_COUNTERFACTUAL_UTILITY_GRAPH.json","early":"F7_D_EARLY_RESPONSE_AUDIT.json","gate":"F7_D_FEASIBILITY_GATE.json","route":"F7_D_ROUTE.json","report":"F7_D_UTILITY_GRAPH_REPORT.md"}.items()};checks={"validation_pass":validation["status"]=="PASS" and validation["checks_passed"]==validation["checks_total"],"hashes_unchanged":current==validation["audited_files_sha256"],"unique_route":route["status"]==route["unique_route"]=="F7_D_FIXED_DURATION_ONLY","hard_stops":all(v==0 for v in route["execution_counters"].values()),"calibration_locked_absent":not (ROOT/"outputs/f6_r2_c2_full_execution_v1/calibration").exists() and not (ROOT/"outputs/f6_r2_c2_full_execution_v1/locked").exists()};a={"schema_version":"c3g_f7_d_post_publication_audit_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks,"published_route":"F7_D_FIXED_DURATION_ONLY","audited_files_sha256":current};a["audit_sha256"]=jh(a);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(a,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError([k for k,x in checks.items() if not x])
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","route":a["published_route"]},sort_keys=True))
if __name__=="__main__":main()
