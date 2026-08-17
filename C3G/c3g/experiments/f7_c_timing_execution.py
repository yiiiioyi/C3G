"""Execute preregistered F7-C partial-handoff checkpoints."""
from __future__ import annotations
import json,os,subprocess
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from c3g.experiments.f6_r2_execution import EXPECTED_SERVICE_SHA256,_atomic_json,_atomic_jsonl,_branch_directory,_branch_manifest,_json,_jsonl,_preflight,_run_branch
from c3g.utils.hashing import sha256_file,sha256_json
OUT="outputs/f7_c_timing_handoff_v1";SLUG={"OBJECT_CENTRIC_GEOMETRY_K8":"oc","WORLD_FRAME_GEOMETRY_K8":"world"}
class TimingError(RuntimeError):pass
def _reuse(root,base,family,parent,candidate,repeat,coord,commit):
 row=parent["canonical_row"];slug=SLUG[family];source=root/f"outputs/f6_r2_task5_geometry_generalization/branches/{slug}/row-{row:02d}/candidate-{candidate:02d}/repeat-{repeat}";final=_branch_directory(base,family,row,candidate,repeat);tmp=final.with_name(f".repeat-{repeat}.tmp")
 if final.exists() or tmp.exists():raise TimingError("100pct reuse path not fresh")
 s=_json(source/"branch_summary.json")
 if not s["terminal_success"] or s["service_identity_sha256"]!=EXPECTED_SERVICE_SHA256:raise TimingError("100pct source not stable success")
 summary={"schema_version":"c3g_f7_c_timing_branch_v1","status":"COMPLETE_READ_ONLY_100PCT_REUSE","branch_id":f"timing-{slug}-row-{row:02d}-candidate-{candidate:02d}-pct-100-repeat-{repeat}","canonical_row":row,"family_id":family,"candidate_index":candidate,"repeat":repeat,"timing_checkpoint_percent":100,"full_duration_steps":coord["full_duration_steps"],"checkpoint_steps":coord["full_duration_steps"],"terminal_success":True,"termination_reason":s["termination_reason"],"base_evidence_reused":True,"simulator_reset_count":0,"simulator_step_count":0,"provider_request_count":0,"source_branch":source.relative_to(root).as_posix(),"source_manifest_sha256":sha256_file(source/"branch_manifest.json"),"parent_state_closure_sha256":parent["parent_state_closure_sha256"],"parent_observation_sha256":parent["parent_observation_sha256"],"mapping_coordinate_sha256":coord["coordinate_sha256"],"service_identity_sha256":EXPECTED_SERVICE_SHA256,"service_identity_drift":False,"action_rejection":False,"infrastructure_failure":False,"post_terminal_env_step_count":0,"post_terminal_provider_request_count":0,"automatic_retry":False,"collector_git_commit":commit}
 tmp.mkdir(parents=True);_atomic_json(tmp/"branch_summary.json",summary);_atomic_jsonl(tmp/"step_rows.jsonl",[]);_atomic_jsonl(tmp/"provider_rows.jsonl",[]);_atomic_json(tmp/"reuse_provenance.json",{"read_only":True,"source_manifest_sha256":summary["source_manifest_sha256"],"outcome_recomputed":False});(tmp/"stdout.log").write_text("100pct read-only reuse\n");(tmp/"stderr.log").write_text("");_atomic_json(tmp/"launcher.json",{"launcher_exit_code":0,"python_runner_complete":True,"automatic_retry":False});_branch_manifest(tmp,summary["branch_id"]);final.parent.mkdir(parents=True,exist_ok=True);tmp.replace(final);return summary
def run(root:Path):
 root=root.resolve();out=root/OUT;protocol=_json(out/"F7_C_TIMING_PROTOCOL.json")
 if protocol["status"]!="F7_C_TIMING_PREREGISTERED_NOT_RUN" or sha256_json({k:v for k,v in protocol.items() if k!="protocol_sha256"})!=protocol["protocol_sha256"]:raise TimingError("timing protocol drift")
 completion=out/"F7_C_TIMING_COMPLETION.json"
 if completion.exists() or (out/"checkpoints").exists():raise TimingError("timing execution not fresh")
 service=_preflight(root,"c1_oc");parents={r["canonical_row"]:r for r in service["parents"] if r["split"]=="discovery"};mapping={(r["canonical_row"],r["family_id"],r["candidate_index"],r["timing_checkpoint_percent"]):r for r in _jsonl(out/"F7_C_TIMING_MAPPING.jsonl")};commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip();controller=_json(root/"protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"];graphs={"source_template_row0":_json(root/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),"source_template_row4":_json(root/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json")};env=_json(root/"outputs/f7_b_harm_collection_v1/recovery_attempt_2_v1/F7_B3_RECOVERY_ENVIRONMENT_LOCK.json");rows=[];started=datetime.now(timezone.utc).isoformat()
 try:
  for pair in protocol["pairs"]:
   parent=parents[pair["canonical_row"]];family=pair["family_id"];candidate=pair["candidate_index"]
   fullcoord=dict(mapping[(parent["canonical_row"],family,candidate,75)]);fullcoord["full_duration_steps"]=pair["full_duration_steps"]
   for pct in (25,50,75,100):
    base=out/f"checkpoints/pct-{pct}"
    coord=fullcoord if pct==100 else mapping[(parent["canonical_row"],family,candidate,pct)]
    for repeat in range(3):
     if pct==100:r=_reuse(root,base,family,parent,candidate,repeat,coord,commit)
     else:r=_run_branch(root=root,output=base,family=family,parent=parent,coordinate=coord,repeat=repeat,base_protocol=service["base_protocol"],schema=service["schema"],client=service["client"],identity=service["identity"],identity_sha=service["identity_sha"],graphs=graphs,controller=controller,collector_commit=commit,temporary_namespace="f7-c",summary_extras={"schema_version":"c3g_f7_c_timing_branch_v1","timing_checkpoint_percent":pct,"full_duration_steps":pair["full_duration_steps"],"checkpoint_steps":coord["maximum_intervention_duration"],"candidate_descriptor_sha256":sha256_json(coord["descriptor"]),"python_environment_identity_sha256":env["environment_identity_sha256"],"action_rejection":False,"infrastructure_failure":False},write_branch_launcher_artifacts=True)
     rows.append(r)
 except Exception as exc:
  failure={"schema_version":"c3g_f7_c_timing_failure_v1","status":"F7_C_INFRASTRUCTURE_BLOCKED","completed_rows":len(rows),"error_type":type(exc).__name__,"error":str(exc),"automatic_retry":False};failure["failure_sha256"]=sha256_json(failure);_atomic_json(out/"F7_C_TIMING_FAILURE_LOCK.json",failure);raise
 expected=protocol["workload"]["formal"]
 if len(rows)!=expected:raise TimingError(f"timing formal drift {len(rows)} != {expected}")
 _atomic_jsonl(out/"F7_C_TIMING_BRANCH_ROWS.jsonl",rows);doc={"schema_version":"c3g_f7_c_timing_completion_v1","status":"COMPLETE_PENDING_INDEPENDENT_VALIDATION","formal":len(rows),"reuse":sum(r["base_evidence_reused"] for r in rows),"new":sum(not r["base_evidence_reused"] for r in rows),"simulator_resets":sum(r["simulator_reset_count"] for r in rows),"provider_requests":sum(r["provider_request_count"] for r in rows),"terminal_success_branches":sum(r["terminal_success"] for r in rows),"automatic_retry":False,"started_at_utc":started,"completed_at_utc":datetime.now(timezone.utc).isoformat(),"branch_rows_sha256":sha256_file(out/"F7_C_TIMING_BRANCH_ROWS.jsonl")};doc["completion_sha256"]=sha256_json(doc);_atomic_json(completion,doc);return doc
