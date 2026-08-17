"""Execute only the 216 missing M1 fixed-duration K8 branches, never reusable rows."""
from __future__ import annotations
import json,subprocess
from datetime import datetime,timezone
from pathlib import Path
from c3g.experiments.f6_r2_execution import _append_log,_atomic_json,_atomic_jsonl,_json,_jsonl,_preflight,_run_branch
from c3g.utils.hashing import sha256_file,sha256_json
OUT="outputs/c3g_q2_r1_v1/m1_fixed_duration_k8";FAMILY="OBJECT_CENTRIC_GEOMETRY_K8"
class M1ExecutionError(RuntimeError):pass
def run(root:Path):
 root=root.resolve();out=root/OUT;ex=out/"execution";p=_json(out/"C3G_Q2_R1_M1_PROTOCOL.json");v=_json(out/"C3G_Q2_R1_M1_PROTOCOL_INDEPENDENT_VALIDATION.json");t=_json(out/"C3G_Q2_R1_M1_EXECUTION_T0.json");tv=_json(out/"C3G_Q2_R1_M1_EXECUTION_T0_INDEPENDENT_VALIDATION.json");work=_jsonl(out/"C3G_Q2_R1_M1_WORKLOAD.jsonl");reuse=_json(out/"C3G_Q2_R1_M1_REUSE_INVENTORY.json")["rows"]
 if p["status"]!="C3G_Q2_R1_M1_PREREGISTERED_NOT_RUN" or v["status"]!="PASS" or t["status"]!="C3G_Q2_R1_M1_EXECUTION_T0_PASS_NOT_RUN" or tv["status"]!="PASS":raise M1ExecutionError("authority invalid")
 locked={"shared_runner":root/"c3g/experiments/f6_r2_execution.py","runner":root/"c3g/experiments/c3g_q2_r1_m1_execution.py","wrapper":root/"scripts/run_c3g_q2_r1_m1.py","protocol":out/"C3G_Q2_R1_M1_PROTOCOL.json","protocol_validation":out/"C3G_Q2_R1_M1_PROTOCOL_INDEPENDENT_VALIDATION.json","workload":out/"C3G_Q2_R1_M1_WORKLOAD.jsonl","reuse":out/"C3G_Q2_R1_M1_REUSE_INVENTORY.json"}
 if any(sha256_file(path)!=t["source_hashes"][name] for name,path in locked.items()):raise M1ExecutionError("T0 source drift")
 if ex.exists():raise M1ExecutionError("execution path not fresh; retry forbidden")
 service=_preflight(root,"c1_oc")
 if service["identity_sha"]!=t["service_identity_sha256"]:raise M1ExecutionError("service identity drift")
 failures={int(r["canonical_row"]):r for r in service["parents"] if r["split"]=="discovery"};successes={int(r["canonical_row"]):r for r in _json(root/"outputs/f7_b_harm_collection_v1/F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"]};parents={**failures,**successes};rmap={(r["canonical_row"],r["candidate_index"],r["repeat"]):r for r in reuse}
 controller=_json(root/"protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"];graphs={"source_template_row0":_json(root/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),"source_template_row4":_json(root/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json")};commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip();started=datetime.now(timezone.utc).isoformat();rows=[];new_rows=[];log=ex/"C3G_Q2_R1_M1_EXECUTION.log"
 try:
  for coordinate in work:
   parent=int(coordinate["canonical_row"]);candidate=int(coordinate["candidate_index"])
   for repeat in range(3):
    if candidate in (0,1):
     reg=rmap[(parent,candidate,repeat)];source=root/reg["source_directory"];summary=dict(_json(source/"branch_summary.json"));summary.update({"m1_schema_version":"c3g_q2_r1_m1_formal_row_v1","formal_fraction":.5,"evidence_mode":"READ_ONLY_REUSE","m1_source_directory":reg["source_directory"],"m1_source_branch_summary_sha256":reg["branch_summary_sha256"],"m1_source_branch_manifest_sha256":reg["branch_manifest_sha256"],"m1_execution_identity_sha256":reg["execution_identity_sha256"],"m1_mapping_coordinate_sha256":coordinate["m1_coordinate_sha256"]})
    else:
     runtime_coordinate={**coordinate,"coordinate_sha256":coordinate["m1_coordinate_sha256"]}
     summary=_run_branch(root=root,output=ex,family=FAMILY,parent=parents[parent],coordinate=runtime_coordinate,repeat=repeat,base_protocol=service["base_protocol"],schema=service["schema"],client=service["client"],identity=service["identity"],identity_sha=service["identity_sha"],graphs=graphs,controller=controller,collector_commit=commit,temporary_namespace="c3g-q2-r1-m1",summary_extras={"schema_version":"c3g_q2_r1_m1_new_branch_v1","formal_fraction":.5,"full_duration_steps":coordinate["full_duration_steps"],"evidence_mode":"NEW_SIMULATOR","m1_mapping_coordinate_sha256":coordinate["m1_coordinate_sha256"],"action_rejection":False,"infrastructure_failure":False},write_branch_launcher_artifacts=True,capture_handoff_snapshot=True,request_namespace=f"c3g-q2-r1-m1-fixed050-candidate-{candidate:02d}")
     new_rows.append(summary);_append_log(log,f"new_branch_complete={len(new_rows)}/216 formal={len(rows)+1}/288 row={parent} candidate={candidate} repeat={repeat} success={str(summary['terminal_success']).lower()} steps={summary['simulator_step_count']} provider={summary['provider_request_count']}")
    rows.append(summary)
 except Exception as exc:
  failure={"schema_version":"c3g_q2_r1_m1_failure_v1","status":"C3G_Q2_R1_M1_INFRASTRUCTURE_BLOCKED","completed_formal_rows":len(rows),"completed_new_rows":len(new_rows),"error_type":type(exc).__name__,"error":str(exc),"automatic_retry":False,"completed_prefix_preserved":True};failure["failure_sha256"]=sha256_json(failure);_atomic_json(ex/"C3G_Q2_R1_M1_FAILURE_LOCK.json",failure);raise
 if len(rows)!=288 or len(new_rows)!=216:raise M1ExecutionError("inventory mismatch")
 formal=ex/"C3G_Q2_R1_M1_FORMAL_ROWS.jsonl";newp=ex/"C3G_Q2_R1_M1_NEW_BRANCH_ROWS.jsonl";_atomic_jsonl(formal,rows);_atomic_jsonl(newp,new_rows)
 c={"schema_version":"c3g_q2_r1_m1_completion_v1","status":"C3G_Q2_R1_M1_COMPLETE_PENDING_INDEPENDENT_VALIDATION","formal":288,"reuse":72,"new":216,"simulator_resets":sum(r["simulator_reset_count"] for r in new_rows),"simulator_steps":sum(r["simulator_step_count"] for r in new_rows),"provider_requests":sum(r["provider_request_count"] for r in new_rows),"new_terminal_success_branches":sum(r["terminal_success"] for r in new_rows),"formal_terminal_success_branches":sum(r["terminal_success"] for r in rows),"handoff_snapshots":sum(r["handoff_snapshot_captured"] for r in new_rows),"infrastructure_failures":sum(r["infrastructure_failure"] for r in new_rows),"action_rejections":sum(r["action_rejection"] for r in new_rows),"post_terminal_env_steps":sum(r["post_terminal_env_step_count"] for r in new_rows),"automatic_retry":False,"service_identity_sha256":service["identity_sha"],"started_at_utc":started,"completed_at_utc":datetime.now(timezone.utc).isoformat(),"formal_rows_sha256":sha256_file(formal),"new_rows_sha256":sha256_file(newp)};c["completion_sha256"]=sha256_json(c);_atomic_json(ex/"C3G_Q2_R1_M1_COMPLETION.json",c);return c
