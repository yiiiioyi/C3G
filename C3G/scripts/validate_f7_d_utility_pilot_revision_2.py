#!/usr/bin/env python3
"""Independent source-only validation for F7-D revision-2."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_REVISION_2_INDEPENDENT_VALIDATION.json"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 r=load(OUT/"F7_D_PILOT_PROTOCOL_REVISION_2.json");r1=load(OUT/"F7_D_PILOT_PROTOCOL_REVISION_1.json");source=(ROOT/"c3g/experiments/f6_r2_execution.py").read_text();checks={"self_hash":jh({k:v for k,v in r.items() if k!="revision_sha256"})==r["revision_sha256"],"r1_preserved":r["supersedes_revision_1_sha256"]==fh(OUT/"F7_D_PILOT_PROTOCOL_REVISION_1.json"),"r1_validation_preserved":r["supersedes_revision_1_validation_sha256"]==fh(OUT/"F7_D_PILOT_REVISION_1_INDEPENDENT_VALIDATION.json"),"science_unchanged":r["unchanged_revision_1"]=={k:r1[k] for k in ("unchanged","revised_execution","mapping_rows")},"mapping_unchanged":r["mapping_sha256"]==fh(OUT/"F7_D_MAPPING_REVISION_1.jsonl"),"runner_hash":r["runner_sha256"]==fh(ROOT/"c3g/experiments/f6_r2_execution.py"),"collision_and_drop_fields_present":'"object_attributed_collision_pairs",' in source and '"drop_slip_event", "maximum_reached_stage"' in source,"no_execution":not (OUT/"branches").exists()}
 v={"schema_version":"c3g_f7_d_pilot_revision_2_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError([k for k,v in checks.items() if not v])
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","formal":180},sort_keys=True))
if __name__=="__main__":main()
