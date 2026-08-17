#!/usr/bin/env python3
"""Revision-1: require new 1.00 branches so every fraction has a replay snapshot."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_PROTOCOL_REVISION_1.json";MAPPING=OUT/"F7_D_MAPPING_REVISION_1.jsonl"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def main():
 if TARGET.exists() or MAPPING.exists():raise RuntimeError("revision exists")
 old=load(OUT/"F7_D_PILOT_PROTOCOL.json");validation=load(OUT/"F7_D_PILOT_T0_INDEPENDENT_VALIDATION.json");partial=lines(OUT/"F7_D_PARTIAL_MAPPING.jsonl")
 if validation["status"]!="PASS" or old["workload"]["formal"]!=180:raise RuntimeError("attempt-1 authority mismatch")
 source={}
 for path in (ROOT/"outputs/f6_r2_task5_geometry_generalization/candidate_family_mapping.jsonl",ROOT/"outputs/f7_b_harm_collection_v1/F7_B_HARM_CANDIDATE_MAPPING.jsonl"):
  for row in lines(path):source[(row["canonical_row"],row["family_id"],row["candidate_index"])]=row
 full=[]
 for pair in old["pairs"]:
  row=dict(source[(pair["canonical_row"],pair["family_id"],pair["candidate_index"])]);row["handoff_fraction"]=1.0;row["full_duration_steps"]=row["maximum_intervention_duration"];row["candidate_outcome_fields_read"]=0;row.pop("coordinate_sha256",None);row["coordinate_sha256"]=jh(row);full.append(row)
 mapping=partial+full
 revision={"schema_version":"c3g_f7_d_utility_pilot_protocol_revision_1","status":"F7_D_UTILITY_PILOT_REVISION_1_PREREGISTERED_NOT_RUN","supersedes_protocol_sha256":fh(OUT/"F7_D_PILOT_PROTOCOL.json"),"supersedes_validation_sha256":fh(OUT/"F7_D_PILOT_T0_INDEPENDENT_VALIDATION.json"),"reason":"Read-only 1.00 sources lack serialized 203-field intervention-to-Base handoff snapshots; all five fractions must publish snapshots.","unchanged":{"selection_sha256":load(OUT/"F7_D_PILOT_SELECTION.json")["selection_sha256"],"pairs":old["pairs"],"handoff_fractions":[.1,.25,.5,.75,1.0],"repeats":3,"formal":180,"utility_graph_fields":old["utility_graph_fields"],"gate":old["gate"],"route_precedence":old["route_precedence"],"forbidden":old["forbidden"]},"revised_execution":{"new":180,"reuse":0,"simulator_resets_expected":180,"handoff_snapshots_expected":180,"provider_requests":"measured, not thresholded","automatic_retry":False},"mapping_rows":len(mapping),"runner_sha256":fh(ROOT/"c3g/experiments/f6_r2_execution.py")};revision["revision_sha256"]=jh(revision)
 tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(revision,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);tmp=MAPPING.with_name("."+MAPPING.name+".tmp");tmp.write_bytes(b"".join(canon(r)+b"\n" for r in mapping));os.replace(tmp,MAPPING)
 print(json.dumps({"status":revision["status"],"formal":180,"new":180,"reuse":0,"snapshots":180},sort_keys=True))
if __name__=="__main__":main()
