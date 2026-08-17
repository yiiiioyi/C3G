#!/usr/bin/env python3
"""Final post-publication read-only audit; imports no independent validator."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_innovation_2_3_closure_v1";TARGET=OUT/"F7_FINAL_POST_PUBLICATION_AUDIT.json"
def jh(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def sh(d,f):return jh({k:v for k,v in d.items() if k!=f})==d[f]
def main():
 if TARGET.exists():raise RuntimeError("audit exists")
 r=load(OUT/"F7_INNOVATION_2_3_FEASIBILITY_ROUTE.json");v=load(OUT/"F7_FINAL_INDEPENDENT_VALIDATION.json");freeze=ROOT/"outputs/f7_generator_v1_label_preflight_v1/F7_A_GENERATOR_V1_FREEZE.json";manifest=load(ROOT/"outputs/f7_generator_v1_label_preflight_v1/F7_PREFLIGHT_MANIFEST.json");expected=next(x["sha256"] for x in manifest["files"] if x["name"]==freeze.name)
 checks={"route_self_hash":sh(r,"route_sha256"),"validation_self_hash":sh(v,"validation_sha256"),"validation_pass":v["status"]=="PASS","v1_freeze_immutable":fh(freeze)==expected,"joint_closed":r["status"]=="F7_INNOVATION_2_3_FEASIBILITY_CLOSED","stopped_before_v2":r["stopped_before_generator_v2"],"forbidden_zero":not any(r["forbidden_counts"].values()),"required_files":all((OUT/x).is_file() for x in ("F7_INNOVATION_2_3_FEASIBILITY_ROUTE.json","F7_COUNTERFACTUAL_LABEL_FEASIBILITY_REPORT.md","F7_HANDOFF_TIMING_FEASIBILITY_REPORT.md","F7_INNOVATION_2_3_SUMMARY.md","F7_V2_DESIGN_REQUIREMENTS.md","F7_FINAL_INDEPENDENT_VALIDATION.json"))}
 a={"schema_version":"c3g_f7_final_post_publication_audit_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks,"route":r["status"]};a["audit_sha256"]=jh(a);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(a,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError(f"audit failed: {[k for k,v in checks.items() if not v]}")
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","route":r["status"]},sort_keys=True))
if __name__=="__main__":main()
