#!/usr/bin/env python3
"""Run only the frozen missing M4 V1 coordinates; no resume and no retry."""
from __future__ import annotations

import json, math, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from c3g.experiments.f6_r2_execution import _atomic_json,_atomic_jsonl,_json,_jsonl,_preflight,_run_branch
from c3g.utils.hashing import sha256_file,sha256_json

OUT=ROOT/"outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset";EX=OUT/"execution"
FAMILY="OBJECT_CENTRIC_GEOMETRY_K8";EXPECTED_ID="ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"

def main():
    protocol=_json(OUT/"C3G_Q2_R1_M4_PROTOCOL.json");pv=_json(OUT/"C3G_Q2_R1_M4_PROTOCOL_INDEPENDENT_VALIDATION.json")
    if protocol["status"]!="C3G_Q2_R1_M4_PREREGISTERED_NOT_RUN" or pv["status"]!="PASS":raise RuntimeError("M4 protocol authority invalid")
    if EX.exists():raise RuntimeError("M4 execution path is not fresh; retry/resume forbidden")
    for name,h in protocol["implementation_sha256"].items():
        if sha256_file(ROOT/name)!=h:raise RuntimeError(f"M4 implementation drift: {name}")
    service=_preflight(ROOT,"c1_oc")
    if service["identity_sha"]!=EXPECTED_ID:raise RuntimeError("service identity drift")
    parents={int(x["canonical_row"]):x for x in _json(OUT/"C3G_Q2_R1_M4_PARENT_INVENTORY.json")["rows"]}
    mapping=_jsonl(OUT/"C3G_Q2_R1_M4_MAPPING.jsonl");mapping_by={(int(x["canonical_row"]),int(x["candidate_index"])):x for x in mapping}
    workload=_jsonl(OUT/"C3G_Q2_R1_M4_NEW_WORKLOAD.jsonl")
    controller=_json(ROOT/"protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"]
    graphs={"source_template_row0":_json(ROOT/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),"source_template_row4":_json(ROOT/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json")}
    commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip();started=datetime.now(timezone.utc).isoformat();rows=[]
    try:
        for item in workload:
            parent,candidate,repeat=int(item["canonical_row"]),int(item["candidate_index"]),int(item["repeat"])
            coordinate=dict(mapping_by[(parent,candidate)]);coordinate["coordinate_sha256"]=coordinate["m4_coordinate_sha256"]
            checkpoint=math.ceil(int(coordinate["full_duration_steps"])*.25)
            summary=_run_branch(
                root=ROOT,output=EX,family=FAMILY,parent=parents[parent],coordinate=coordinate,repeat=repeat,
                base_protocol=service["base_protocol"],schema=service["schema"],client=service["client"],identity=service["identity"],
                identity_sha=service["identity_sha"],graphs=graphs,controller=controller,collector_commit=commit,
                temporary_namespace="c3g-q2-r1-m4",summary_extras={"schema_version":"c3g_q2_r1_m4_new_branch_v1","formal_fraction":.5,
                "full_duration_steps":coordinate["full_duration_steps"],"evidence_mode":"NEW_SIMULATOR","base_side":parents[parent]["base_side"],
                "m4_mapping_coordinate_sha256":coordinate["m4_coordinate_sha256"],"quarter_checkpoint_step":checkpoint,
                "infrastructure_failure":False,"action_rejection":False},write_branch_launcher_artifacts=True,capture_handoff_snapshot=True,
                capture_intervention_checkpoints={"025":checkpoint},request_namespace=f"c3g-q2-r1-m4-v1-fixed050-candidate-{candidate:02d}")
            rows.append(summary)
            print(json.dumps({"complete":len(rows),"of":294,"row":parent,"candidate":candidate,"repeat":repeat,"success":summary["terminal_success"]}),flush=True)
    except Exception as exc:
        failure={"schema_version":"c3g_q2_r1_m4_failure_v1","status":"M4_INFRASTRUCTURE_FAIL_CLOSED","completed_new":len(rows),"error_type":type(exc).__name__,"error":str(exc),"automatic_retry":False,"route_published":False}
        failure["failure_sha256"]=sha256_json(failure);_atomic_json(EX/"C3G_Q2_R1_M4_FAILURE_LOCK.json",failure);raise
    if len(rows)!=294:raise RuntimeError("new workload incomplete")
    newreg={(int(x["canonical_row"]),int(x["candidate_index"]),int(x["repeat"])):x for x in rows}
    reuse=_json(OUT/"C3G_Q2_R1_M4_REUSE_AUDIT.json")["accepted_rows"];reusereg={(int(x["canonical_row"]),int(x["candidate_index"]),int(x["repeat"])):x for x in reuse}
    formal=[]
    for coord in mapping:
        p,c=int(coord["canonical_row"]),int(coord["candidate_index"])
        for q in range(3):
            key=(p,c,q)
            if key in newreg:row=dict(newreg[key])
            else:
                reg=reusereg[key]
                if reg["source_kind"]=="M1_FORMAL":
                    row=dict(_jsonl(ROOT/reg["source_formal_rows_file"])[int(reg["source_formal_row_index"])])
                else:
                    source=ROOT/reg["source_directory"];base=_json(source/"branch_summary.json")
                    row={"schema_version":"c3g_q2_r1_m4_base_reuse_v1","status":"COMPLETE_READ_ONLY_BASE_REUSE","family_id":FAMILY,
                    "canonical_row":p,"candidate_index":0,"repeat":q,"split":"discovery","base_side":parents[p]["base_side"],
                    "terminal_success":bool(base["terminal_success"]),"termination_reason":base["termination_reason"],
                    "final_environment_timestep":int(base["terminal_timestep"]),"maximum_reached_stage":base["maximum_reached_stage"],
                    "parent_state_closure_sha256":parents[p]["parent_state_closure_sha256"],"parent_observation_sha256":parents[p]["parent_observation_sha256"],
                    "mapping_coordinate_sha256":coord["m4_coordinate_sha256"],"maximum_intervention_duration":0,"intervention_steps_executed":0,
                    "simulator_reset_count":0,"simulator_step_count":0,"provider_request_count":0,"post_terminal_env_step_count":0,
                    "post_terminal_provider_request_count":0,"service_identity_sha256":EXPECTED_ID,"service_identity_drift":False,"automatic_retry":False,
                    "evidence_mode":"READ_ONLY_REUSE","m4_source_directory":reg["source_directory"],"m4_source_summary_sha256":reg["branch_summary_sha256"],
                    "quarter_checkpoint_status":"NOT_APPLICABLE_BASE","action_sequence_hash":base["action_sequence_hash"]}
                row.update({"m4_schema_version":"c3g_q2_r1_m4_formal_row_v1","m4_evidence_mode":"READ_ONLY_REUSE","m4_mapping_coordinate_sha256":coord["m4_coordinate_sha256"],
                    "m4_reuse_source":reg["source_kind"],"quarter_checkpoint_status":reg["quarter_checkpoint_status"]})
            formal.append(row)
    if len(formal)!=624:raise RuntimeError("formal inventory mismatch")
    _atomic_jsonl(EX/"C3G_Q2_R1_M4_NEW_ROWS.jsonl",rows);_atomic_jsonl(EX/"C3G_Q2_R1_M4_FORMAL_ROWS.jsonl",formal)
    completion={"schema_version":"c3g_q2_r1_m4_completion_v1","status":"C3G_Q2_R1_M4_EXECUTION_COMPLETE_PENDING_VALIDATION","formal":624,"reuse":330,"new":294,
        "simulator_resets":sum(x["simulator_reset_count"] for x in rows),"simulator_steps":sum(x["simulator_step_count"] for x in rows),
        "provider_requests":sum(x["provider_request_count"] for x in rows),"infrastructure_failures":sum(bool(x["infrastructure_failure"]) for x in rows),
        "action_rejections":sum(bool(x["action_rejection"]) for x in rows),"post_terminal_env_steps":sum(x["post_terminal_env_step_count"] for x in rows),
        "quarter_checkpoints_new":sum("025" in x["intervention_checkpoints_captured"] for x in rows),"automatic_retry":False,
        "service_identity_sha256":service["identity_sha"],"started_at_utc":started,"completed_at_utc":datetime.now(timezone.utc).isoformat(),
        "formal_rows_sha256":sha256_file(EX/"C3G_Q2_R1_M4_FORMAL_ROWS.jsonl"),"new_rows_sha256":sha256_file(EX/"C3G_Q2_R1_M4_NEW_ROWS.jsonl")}
    completion["completion_sha256"]=sha256_json(completion);_atomic_json(EX/"C3G_Q2_R1_M4_COMPLETION.json",completion);print(json.dumps(completion,sort_keys=True))
if __name__=="__main__":main()
