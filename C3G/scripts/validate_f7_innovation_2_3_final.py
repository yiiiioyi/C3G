#!/usr/bin/env python3
"""Independent final validator; imports no publisher, trainer, timing runner, or prior validator."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_innovation_2_3_closure_v1";TARGET=OUT/"F7_FINAL_INDEPENDENT_VALIDATION.json"
def jh(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def sh(d,f):return jh({k:v for k,v in d.items() if k!=f})==d[f]
def main():
 if TARGET.exists():raise RuntimeError("final validation exists")
 r=load(OUT/"F7_INNOVATION_2_3_FEASIBILITY_ROUTE.json");b=ROOT/"outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_ROUTE.json";c=ROOT/"outputs/f7_c_timing_handoff_v1/F7_C_TIMING_ROUTE.json";req=load(OUT/"F7_V2_DESIGN_REQUIREMENTS.json")
 checks={"route_self_hash":sh(r,"route_sha256"),"joint_status":r["status"]=="F7_INNOVATION_2_3_FEASIBILITY_CLOSED","child_hashes":r["innovation_2_route_sha256"]==fh(b) and r["innovation_3_route_sha256"]==fh(c),"innovation2_full_pass":r["innovation_2_route"]=="F7_B_FULL_COUNTERFACTUAL_LABEL_FEASIBILITY_PASS","innovation3_conclusive":r["innovation_3_route"] in ("F7_C_DYNAMIC_HANDOFF_SIGNAL_PRESENT","F7_C_FIXED_SHORT_HANDOFF_SUFFICIENT","F7_C_FULL_DURATION_REQUIRED"),"answers_12":len(r["answers"])==12,"v2_requirements_only":req["status"]=="REQUIREMENTS_ONLY_IMPLEMENTATION_NOT_AUTHORIZED","v2_implementation_zero":not any(req["implementation_counts"].values()),"forbidden_zero":not any(r["forbidden_counts"].values()),"reports_present":all((OUT/name).is_file() for name in ("F7_COUNTERFACTUAL_LABEL_FEASIBILITY_REPORT.md","F7_HANDOFF_TIMING_FEASIBILITY_REPORT.md","F7_INNOVATION_2_3_SUMMARY.md","F7_V2_DESIGN_REQUIREMENTS.md"))}
 v={"schema_version":"c3g_f7_final_independent_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks,"joint_route":r["status"]};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError(f"final validation failed: {[k for k,v in checks.items() if not v]}")
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}"},sort_keys=True))
if __name__=="__main__":main()
