#!/usr/bin/env python3
"""Independent validation of F7-D full-snapshot protocol revision-1."""
import hashlib,json,math,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_REVISION_1_INDEPENDENT_VALIDATION.json"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 old=load(OUT/"F7_D_PILOT_PROTOCOL.json");sel=load(OUT/"F7_D_PILOT_SELECTION.json");r=load(OUT/"F7_D_PILOT_PROTOCOL_REVISION_1.json");mapping=lines(OUT/"F7_D_MAPPING_REVISION_1.jsonl");groups={}
 for row in mapping:groups.setdefault((row["canonical_row"],row["family_id"],row["candidate_index"]),[]).append(row)
 mapping_ok=len(mapping)==60 and all(sorted(x["handoff_fraction"] for x in values)==[.1,.25,.5,.75,1.0] for values in groups.values()) and all(x["maximum_intervention_duration"]==max(1,math.ceil(x["full_duration_steps"]*x["handoff_fraction"])) and jh({k:v for k,v in x.items() if k!="coordinate_sha256"})==x["coordinate_sha256"] for x in mapping)
 checks={"revision_self_hash":jh({k:v for k,v in r.items() if k!="revision_sha256"})==r["revision_sha256"],"old_protocol_preserved":r["supersedes_protocol_sha256"]==fh(OUT/"F7_D_PILOT_PROTOCOL.json"),"old_validation_preserved":r["supersedes_validation_sha256"]==fh(OUT/"F7_D_PILOT_T0_INDEPENDENT_VALIDATION.json"),"selection_unchanged":r["unchanged"]["selection_sha256"]==sel["selection_sha256"] and r["unchanged"]["pairs"]==old["pairs"],"fractions_repeats_formal_unchanged":r["unchanged"]["handoff_fractions"]==[.1,.25,.5,.75,1.0] and r["unchanged"]["repeats"]==3 and r["unchanged"]["formal"]==180,"gates_routes_forbidden_unchanged":r["unchanged"]["gate"]==old["gate"] and r["unchanged"]["route_precedence"]==old["route_precedence"] and r["unchanged"]["forbidden"]==old["forbidden"],"execution_exact":r["revised_execution"]=={"new":180,"reuse":0,"simulator_resets_expected":180,"handoff_snapshots_expected":180,"provider_requests":"measured, not thresholded","automatic_retry":False},"mapping_recomputed":mapping_ok,"runner_hash":r["runner_sha256"]==fh(ROOT/"c3g/experiments/f6_r2_execution.py"),"no_execution":not (OUT/"branches").exists() and not (OUT/"F7_D_PILOT_COMPLETION.json").exists()}
 v={"schema_version":"c3g_f7_d_pilot_revision_1_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError([k for k,v in checks.items() if not v])
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","formal":180,"snapshots":180},sort_keys=True))
if __name__=="__main__":main()
