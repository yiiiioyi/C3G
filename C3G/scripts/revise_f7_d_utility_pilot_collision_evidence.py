#!/usr/bin/env python3
"""Revision-2: lock collision evidence inclusion without changing science or workload."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_PROTOCOL_REVISION_2.json"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if TARGET.exists():raise RuntimeError("revision-2 exists")
 r1=load(OUT/"F7_D_PILOT_PROTOCOL_REVISION_1.json");v1=load(OUT/"F7_D_PILOT_REVISION_1_INDEPENDENT_VALIDATION.json")
 if v1["status"]!="PASS":raise RuntimeError("revision-1 invalid")
 r={"schema_version":"c3g_f7_d_utility_pilot_protocol_revision_2","status":"F7_D_UTILITY_PILOT_REVISION_2_PREREGISTERED_NOT_RUN","supersedes_revision_1_sha256":fh(OUT/"F7_D_PILOT_PROTOCOL_REVISION_1.json"),"supersedes_revision_1_validation_sha256":fh(OUT/"F7_D_PILOT_REVISION_1_INDEPENDENT_VALIDATION.json"),"reason":"Persist tracker-computed object_attributed_collision_pairs in every new step row, alongside existing drop_slip_event.","unchanged_revision_1":{k:r1[k] for k in ("unchanged","revised_execution","mapping_rows")},"mapping_sha256":fh(OUT/"F7_D_MAPPING_REVISION_1.jsonl"),"runner_sha256":fh(ROOT/"c3g/experiments/f6_r2_execution.py"),"required_step_evidence":["object_attributed_collision_pairs","drop_slip_event","maximum_reached_stage","bowl_vertical_displacement_from_initial"]};r["revision_sha256"]=jh(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":r["status"],"science_changed":False,"formal":180},sort_keys=True))
if __name__=="__main__":main()
