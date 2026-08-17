#!/usr/bin/env python3
"""Outcome-blind preregistration for the conditional 180-branch F7-D pilot."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
F6 = ROOT / "outputs/f6_r2_task5_geometry_generalization"
B = ROOT / "outputs/f7_b_harm_collection_v1"
C = ROOT / "outputs/f7_cd_utility_graph_feasibility_v1"
OUT = ROOT / "outputs/f7_d_counterfactual_utility_graph_pilot_v1"
FAMILIES = ("OBJECT_CENTRIC_GEOMETRY_K8", "WORLD_FRAME_GEOMETRY_K8", "MAGNITUDE_MATCHED_BLIND_K8", "OLD_TEMPORAL_RESIDUAL_K8")
BIN_ORDER = ("FAR_GEOMETRY", "MID_GEOMETRY", "NEAR_GEOMETRY")


def canonical(value): return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
def object_hash(value): return hashlib.sha256(canonical(value)).hexdigest()
def file_hash(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path): return json.loads(path.read_text())
def lines(path): return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def parent_selection(parents):
    selected=[]
    for geometry_bin in BIN_ORDER:
        eligible=sorted([row for row in parents if row["geometry_bin"]==geometry_bin and row not in selected],key=lambda row:(row["geometry_fingerprint"],row["canonical_row"]))
        if eligible and len(selected)<3: selected.append(eligible[0])
    remaining=sorted([row for row in parents if row not in selected],key=lambda row:(row["geometry_fingerprint"],row["canonical_row"]))
    selected.extend(remaining[:3-len(selected)])
    return selected


def one(value,vocab): return [float(value==item) for item in vocab]


def descriptor_vector(row,matrix):
    source=matrix[row["candidate_index"]]; variant=source.get("variant") or {}; descriptor=row["descriptor"]
    blind=np.asarray(descriptor.get("unit_directions_translation_rotation",[]),dtype=float)
    blind_summary=[0.0]*6 if blind.size==0 else np.mean(np.abs(blind),axis=0).reshape(-1).tolist()
    slot=descriptor.get("frozen_protocol_slot",{})
    return np.asarray(one(row["family_id"],FAMILIES)+[row["candidate_index"]/7.0]+one(source["mode"],["CONTACT_THEN_CLOSE","PRECLOSE_THEN_CONTACT"])+[row["maximum_intervention_duration"]/400.0,len(descriptor.get("geometric_targets",[]))/6.0,float(variant.get("contact_z_offset_m",0)),float(variant.get("pregrasp_z_offset_m",0)),float(variant.get("wrist_yaw_rad",0)),float(variant.get("lift_scale",1)-1),float(variant.get("extra_hold_steps",0))/10.0,float(slot.get("amplitude",0)),*blind_summary],dtype=float)


def candidate_pair(parent,mapping,matrix):
    rows=sorted([row for row in mapping if row["canonical_row"]==parent["canonical_row"] and row["candidate_index"]>0],key=lambda row:row["coordinate_id"])
    vectors={row["coordinate_id"]:descriptor_vector(row,matrix) for row in rows}; best=None
    for i in range(len(rows)):
        for j in range(i+1,len(rows)):
            distance=float(np.linalg.norm(vectors[rows[i]["coordinate_id"]]-vectors[rows[j]["coordinate_id"]])); key=(-distance,rows[i]["coordinate_id"],rows[j]["coordinate_id"])
            if best is None or key<best[0]: best=(key,rows[i],rows[j],distance)
    if best is None: raise RuntimeError("no candidate pair")
    return best[1],best[2],best[3],len(rows)


def main():
    if OUT.exists(): raise RuntimeError("F7-D output exists")
    route=load(C/"F7_C_UTILITY_GRAPH_ROUTE.json"); validation=load(C/"F7_C_UTILITY_GRAPH_INDEPENDENT_VALIDATION.json"); offline_protocol=load(C/"F7_C_UTILITY_GRAPH_OFFLINE_PROTOCOL.json")
    if route["status"] not in ("PAIRWISE_UTILITY_FEASIBLE","PREFIX_RESPONSE_FEASIBLE") or not route["f7_d_authorized"] or validation["status"]!="PASS" or validation["recomputed_route"]!=route["status"]: raise RuntimeError("F7-D not authorized")
    dataset=load(B/"counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json")["rows"]
    rescue_parents={row["canonical_row"] for row in dataset if row["label"]=="STABLE_RESCUE"}; harm_parents={row["canonical_row"] for row in dataset if row["label"]=="STABLE_HARM"}
    failure_inventory=[row for row in load(F6/"selected_parent_inventory.json")["rows"] if row["split"]=="discovery" and row["canonical_row"] in rescue_parents]
    success_inventory=[row for row in load(B/"F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"] if row["canonical_row"] in harm_parents]
    selected_failure=parent_selection(failure_inventory); selected_success=parent_selection(success_inventory)
    if len(selected_failure) != 3 or len(selected_success) != 3: raise RuntimeError("parent selection count")
    failure_mapping=lines(F6/"candidate_family_mapping.jsonl"); success_mapping=lines(B/"F7_B_HARM_CANDIDATE_MAPPING.jsonl"); matrix={row["candidate_index"]:row for row in load(ROOT/"outputs/f4_task5_generator_go_no_go/candidate_matrix.json")["descriptors"]}
    pairs=[]; partial=[]
    for side,parents,mapping in (("BASE_FAILURE",selected_failure,failure_mapping),("BASE_SUCCESS",selected_success,success_mapping)):
        for parent in parents:
            left,right,distance,pool=candidate_pair(parent,mapping,matrix)
            for rank,source in enumerate((left,right)):
                pair={"base_side":side,"canonical_row":parent["canonical_row"],"geometry_bin":parent["geometry_bin"],"geometry_fingerprint":parent["geometry_fingerprint"],"family_id":source["family_id"],"candidate_index":source["candidate_index"],"coordinate_id":source["coordinate_id"],"coordinate_sha256":source["coordinate_sha256"],"full_duration_steps":source["maximum_intervention_duration"],"descriptor_distance_pair":distance,"descriptor_pool_size":pool,"representative_rank":rank,"candidate_outcome_fields_read":0}
                pairs.append(pair)
                for fraction in (.10,.25,.50,.75):
                    row=dict(source);row["handoff_fraction"]=fraction;row["full_duration_steps"]=source["maximum_intervention_duration"];row["maximum_intervention_duration"]=max(1,math.ceil(source["maximum_intervention_duration"]*fraction));row["candidate_outcome_fields_read"]=0;row.pop("coordinate_sha256",None);row["coordinate_sha256"]=object_hash(row);partial.append(row)
    if len(pairs)!=12 or len({(p["base_side"],p["canonical_row"]) for p in pairs})!=6 or any(sum(q["base_side"]==p["base_side"] and q["canonical_row"]==p["canonical_row"] for q in pairs)!=2 for p in pairs): raise RuntimeError("pair inventory drift")
    workload={"parents":6,"pairs":12,"handoff_fractions":[.10,.25,.50,.75,1.0],"repeats":3,"formal":180,"new":144,"reuse_full_fraction":36,"simulator_resets_expected":144}
    source_hashes={"offline_route":file_hash(C/"F7_C_UTILITY_GRAPH_ROUTE.json"),"offline_validation":file_hash(C/"F7_C_UTILITY_GRAPH_INDEPENDENT_VALIDATION.json"),"offline_protocol":file_hash(C/"F7_C_UTILITY_GRAPH_OFFLINE_PROTOCOL.json"),"failure_inventory":file_hash(F6/"selected_parent_inventory.json"),"success_inventory":file_hash(B/"F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json"),"failure_mapping":file_hash(F6/"candidate_family_mapping.jsonl"),"success_mapping":file_hash(B/"F7_B_HARM_CANDIDATE_MAPPING.jsonl"),"runner":file_hash(ROOT/"c3g/experiments/f6_r2_execution.py")}
    protocol={"schema_version":"c3g_f7_d_utility_pilot_protocol_v1","status":"F7_D_UTILITY_PILOT_PREREGISTERED_NOT_RUN","f7_c_route":route["status"],"source_hashes":source_hashes,"parent_selection":{"eligible_rescue_parents":sorted(rescue_parents),"eligible_harm_parents":sorted(harm_parents),"rule":"geometry-bin coverage FAR/MID/NEAR then geometry_fingerprint lexical order","outcome_use":"labels only establish Rescue/Harm parent eligibility; selection uses geometry only"},"candidate_selection":{"rule":offline_protocol["conditional_f7_d"]["candidate_selection"],"features":"frozen family/index/mode/duration/targets/variant/residual/blind descriptors","candidate_outcome_fields_read":0},"pairs":pairs,"handoff":{"fractions":[.10,.25,.50,.75,1.0],"step_rounding":"ceil(full_duration*fraction), minimum 1","snapshot":"complete LIBERO replay snapshot at intervention-to-Base boundary","continuation":"frozen pi0.5 immediately after snapshot","full_fraction":"read-only reuse of existing formal branch and terminal evidence"},"workload":workload,"utility_graph_fields":["base_relative_utility","earliest_stable_handoff","monotonicity","minimum_successful_intervention_duration","stage_transition_vector","stability_confidence"],"gate":{"stable_handoff_boundary_parents_min":4,"pairwise_or_prefix_must_exceed_old_static_m4":True,"improvement_parents_min":2,"harm_early_signal_required":True},"route_precedence":["F7_D_COUNTERFACTUAL_UTILITY_GRAPH_FEASIBLE","F7_D_FIXED_DURATION_ONLY","F7_D_MORE_PARENT_DIVERSITY_REQUIRED","F7_D_STOP_DYNAMIC_ROUTING"],"forbidden":{"visual_model":0,"formal_critic":0,"formal_selector":0,"calibration":0,"locked":0,"generator_v1_mutation":0,"generator_v2_mutation":0,"automatic_retry":0}}
    protocol["protocol_sha256"]=object_hash(protocol)
    selection={"schema_version":"c3g_f7_d_utility_pilot_selection_v1","status":"FROZEN_OUTCOME_BLIND_CANDIDATE_SELECTION","failure_parents":[row["canonical_row"] for row in selected_failure],"success_parents":[row["canonical_row"] for row in selected_success],"pairs":pairs,"selection_sha256":object_hash(pairs)}
    stage=Path(tempfile.mkdtemp(prefix=".f7_d_utility_pilot.",dir=OUT.parent));(stage/"F7_D_PILOT_SELECTION.json").write_text(json.dumps(selection,indent=2,sort_keys=True)+"\n");(stage/"F7_D_PILOT_PROTOCOL.json").write_text(json.dumps(protocol,indent=2,sort_keys=True)+"\n");(stage/"F7_D_PARTIAL_MAPPING.jsonl").write_bytes(b"".join(canonical(row)+b"\n" for row in partial));os.replace(stage,OUT)
    print(json.dumps({"status":protocol["status"],"failure_parents":selection["failure_parents"],"success_parents":selection["success_parents"],"workload":workload},sort_keys=True))


if __name__=="__main__": main()
