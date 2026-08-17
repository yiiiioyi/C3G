#!/usr/bin/env python3
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_c_timing_handoff_v1";TARGET=OUT/"F7_C_TIMING_ROUTE.json"
def jh(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("route exists")
 v=load(OUT/"F7_C_TIMING_INDEPENDENT_VALIDATION.json");m=load(OUT/"F7_C_TIMING_METRICS.json")
 if v["status"]!="PASS" or v["route"]!=m["route"]:raise RuntimeError("timing validation drift")
 implication={"F7_C_DYNAMIC_HANDOFF_SIGNAL_PRESENT":"KEEP_RESUME_VERIFIER_DUAL_THRESHOLD_DWELL_HYSTERESIS","F7_C_FIXED_SHORT_HANDOFF_SUFFICIENT":"SIMPLIFY_TO_SUPPORT_AWARE_GATE_FIXED_SHORT_INTERVENTION","F7_C_FULL_DURATION_REQUIRED":"REMOVE_COMPLEX_RESUME_VERIFIER_USE_FULL_SHORT_INTERVENTION","F7_C_TIMING_INCONCLUSIVE":"STOP_NO_DESIGN_DECISION"}[m["route"]]
 r={"schema_version":"c3g_f7_c_timing_route_v1","status":m["route"],"design_implication":implication,"metrics_sha256":fh(OUT/"F7_C_TIMING_METRICS.json"),"validation_sha256":fh(OUT/"F7_C_TIMING_INDEPENDENT_VALIDATION.json"),"unstable_ratio":m["unstable_ratio"],"nonmonotonic_pair_ratio":m["nonmonotonic_pair_ratio"],"success_preservation":m["success_preservation"],"transition_parents":m["transition_parents"],"calibration":0,"locked":0,"training":0,"generator_v2":0,"bank_mutation":0};r["route_sha256"]=jh(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);(OUT/"F7_HANDOFF_TIMING_FEASIBILITY_REPORT.md").write_text(f"# F7-C Handoff Timing Feasibility\n\n- Route: `{r['status']}`\n- Design: `{implication}`\n- Preservation: `{m['success_preservation']}`\n- Unstable ratio: `{m['unstable_ratio']}`\n- Nonmonotonic ratio: `{m['nonmonotonic_pair_ratio']}`\n")
 print(json.dumps({"status":r["status"],"design":implication},sort_keys=True))
if __name__=="__main__":main()
