#!/usr/bin/env python3
"""Freeze F7-C timing pairs and checkpoint workload before checkpoint outcomes."""
import hashlib,json,math,os,tempfile
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; F6=ROOT/"outputs/f6_r2_task5_geometry_generalization"; OUT=ROOT/"outputs/f7_c_timing_handoff_v1"
PARENTS=(31,26,9,19,18,28); FAMILIES=("OBJECT_CENTRIC_GEOMETRY_K8","WORLD_FRAME_GEOMETRY_K8"); SLUG=dict(zip(FAMILIES,("oc","world"))); FILES=dict(zip(FAMILIES,("c1_oc_branch_rows.jsonl","c2_world_branch_rows.jsonl")))
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def main():
 if OUT.exists():raise RuntimeError("timing output exists")
 broute=load(ROOT/"outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_ROUTE.json")
 if broute["status"]!="F7_B_FULL_COUNTERFACTUAL_LABEL_FEASIBILITY_PASS":raise RuntimeError("innovation-2 full PASS required")
 selected=[]
 for parent in PARENTS:
  for family in FAMILIES:
   rows=lines(F6/FILES[family]);g=defaultdict(list)
   for r in rows:
    if r["canonical_row"]==parent:g[r["candidate_index"]].append(bool(r["terminal_success"]))
   eligible=sorted(c for c,v in g.items() if c!=0 and len(v)==3 and sum(v)==3)
   if eligible:selected.append({"canonical_row":parent,"family_id":family,"candidate_index":eligible[0],"selection_rule":"lowest candidate ID stable Rescue within family","checkpoint_outcome_fields_read":0})
 if len(selected)>12 or {r["canonical_row"] for r in selected}!=set(PARENTS) or any(sum(r["canonical_row"]==p for r in selected)>2 for p in PARENTS):raise RuntimeError("timing selection coverage drift")
 mapping={(r["canonical_row"],r["family_id"],r["candidate_index"]):r for r in lines(F6/"candidate_family_mapping.jsonl")};coordinates=[]
 for pair in selected:
  source=mapping[(pair["canonical_row"],pair["family_id"],pair["candidate_index"])];full=source["maximum_intervention_duration"]
  pair["full_duration_steps"]=full
  for pct in (25,50,75):
   row=dict(source);row["timing_checkpoint_percent"]=pct;row["full_duration_steps"]=full;row["maximum_intervention_duration"]=max(1,math.ceil(full*pct/100));row["checkpoint_outcome_fields_read"]=0;row.pop("coordinate_sha256",None);row["coordinate_sha256"]=jh(row);coordinates.append(row)
 count=len(selected);workload={"selected_pairs":count,"formal":count*4*3,"reuse_100pct":count*3,"new_checkpoints":count*3*3,"checkpoint_percentages":[25,50,75,100],"repeats":3}
 protocol={"schema_version":"c3g_f7_c_timing_protocol_v1","status":"F7_C_TIMING_PREREGISTERED_NOT_RUN","innovation_2_route_sha256":fh(ROOT/"outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_ROUTE.json"),"selection":{"families":list(FAMILIES),"parent_order":list(PARENTS),"max_pairs_per_parent":2,"within_family":"lowest candidate ID","prefer":"one OC and one World","max_pairs":12,"checkpoint_outcomes_read":0},"pairs":selected,"checkpoint_rule":{"percentages":[25,50,75,100],"step_rounding":"ceil(full_duration * percentage / 100), minimum 1","100pct":"read-only reuse of F6-R2 Discovery formal branch","new":[25,50,75]},"workload":workload,"route_rules":{"inconclusive":{"unstable_ratio_gt":.25,"nonmonotonic_pair_ratio_gt":.25},"fixed_short":{"any_le_75_success_preservation_min":.90,"parent_coverage_drop_max":1},"dynamic":{"transition_parent_min":3,"earliest_levels_min":2,"no_fixed_le_75_preserves_90pct":True},"full_required":{"majority_earliest_100pct":True,"le_75_below_90pct":True}},"forbidden":{"calibration":0,"locked":0,"generator_v2":0,"bank_mutation":0,"tuning":0,"training":0}}
 protocol["protocol_sha256"]=jh(protocol);OUT.parent.mkdir(parents=True,exist_ok=True);stage=Path(tempfile.mkdtemp(prefix=".f7_c_timing_handoff_v1.",dir=OUT.parent));(stage/"F7_C_TIMING_PAIR_SELECTION.json").write_bytes(canon({"schema_version":"c3g_f7_c_timing_pair_selection_v1","status":"FROZEN","pairs":selected,"pair_count":count,"selection_sha256":jh(selected)})+b"\n");(stage/"F7_C_TIMING_PROTOCOL.json").write_text(json.dumps(protocol,indent=2,sort_keys=True)+"\n");(stage/"F7_C_TIMING_MAPPING.jsonl").write_bytes(b"".join(canon(r)+b"\n" for r in coordinates));os.replace(stage,OUT)
 print(json.dumps({"status":protocol["status"],"pairs":count,"workload":workload},sort_keys=True))
if __name__=="__main__":main()
