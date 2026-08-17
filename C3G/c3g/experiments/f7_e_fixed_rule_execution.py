"""Execute the frozen F7-E fixed-duration rule exactly once."""
from __future__ import annotations
import json, subprocess
from datetime import datetime, timezone
from pathlib import Path
from c3g.experiments.f6_r2_execution import _append_log,_atomic_json,_atomic_jsonl,_json,_jsonl,_preflight,_run_branch
from c3g.utils.hashing import sha256_file,sha256_json

OUT="outputs/f7_e_fixed_duration_rule_v1"
class F7EExecutionError(RuntimeError): pass

def run(root:Path):
 root=root.resolve(); out=root/OUT; execution=out/"execution"
 protocol=_json(out/"F7_E_PROTOCOL.json"); validation=_json(out/"F7_E_PROTOCOL_INDEPENDENT_VALIDATION.json")
 inventory=_json(out/"F7_E_NONPILOT_PARENT_INVENTORY.json"); workload=_jsonl(out/"F7_E_FIXED_WORKLOAD.jsonl")
 t0=_json(out/"F7_E_EXECUTION_T0.json"); t0v=_json(out/"F7_E_EXECUTION_T0_INDEPENDENT_VALIDATION.json")
 if protocol["status"]!="F7_E_FIXED_RULE_PREREGISTERED_NOT_RUN" or validation["status"]!="PASS" or t0["status"]!="F7_E_EXECUTION_T0_PASS_NOT_RUN" or t0v["status"]!="PASS": raise F7EExecutionError("authority invalid")
 locked={"shared_runner":root/"c3g/experiments/f6_r2_execution.py","runner":root/"c3g/experiments/f7_e_fixed_rule_execution.py","wrapper":root/"scripts/run_f7_e_fixed_rule.py","protocol":out/"F7_E_PROTOCOL.json","protocol_validation":out/"F7_E_PROTOCOL_INDEPENDENT_VALIDATION.json","inventory":out/"F7_E_NONPILOT_PARENT_INVENTORY.json","workload":out/"F7_E_FIXED_WORKLOAD.jsonl"}
 if any(sha256_file(path)!=t0["source_hashes"][name] for name,path in locked.items()): raise F7EExecutionError("T0 source drift")
 if execution.exists(): raise F7EExecutionError("execution path not fresh; retry forbidden")
 service=_preflight(root,"c1_oc")
 if service["identity_sha"]!=t0["service_identity_sha256"] or service["identity_sha"]!=protocol["service"]["expected_identity_sha256"]: raise F7EExecutionError("service identity drift")
 failures={int(r["canonical_row"]):r for r in service["parents"] if r["split"]=="discovery"}
 successes={int(r["canonical_row"]):r for r in _json(root/"outputs/f7_b_harm_collection_v1/F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"]}
 parents={**failures,**successes}; side={int(r["canonical_row"]):r["base_side"] for r in inventory["parents"]}
 controller=_json(root/"protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"]
 graphs={"source_template_row0":_json(root/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),"source_template_row4":_json(root/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json")}
 commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip(); started=datetime.now(timezone.utc).isoformat(); rows=[]; log=execution/"F7_E_EXECUTION.log"
 try:
  for coordinate in workload:
   row=int(coordinate["canonical_row"]); parent=parents[row]
   for repeat in range(3):
    summary=_run_branch(root=root,output=execution,family="OBJECT_CENTRIC_GEOMETRY_K8",parent=parent,coordinate=coordinate,repeat=repeat,base_protocol=service["base_protocol"],schema=service["schema"],client=service["client"],identity=service["identity"],identity_sha=service["identity_sha"],graphs=graphs,controller=controller,collector_commit=commit,temporary_namespace="f7-e-fixed-050",summary_extras={"schema_version":"c3g_f7_e_fixed_rule_branch_v1","base_side":side[row],"fixed_fraction":.5,"full_duration_steps":91,"early_checkpoint_fraction":.25,"action_rejection":False,"infrastructure_failure":False},write_branch_launcher_artifacts=True,capture_handoff_snapshot=True,request_namespace="f7e-fixed-050",capture_intervention_checkpoints={"025":23})
    rows.append(summary);_append_log(log,f"branch_complete={len(rows)}/18 row={row} side={side[row]} repeat={repeat} success={str(summary['terminal_success']).lower()} steps={summary['simulator_step_count']} provider={summary['provider_request_count']}")
 except Exception as exc:
  failure={"schema_version":"c3g_f7_e_failure_v1","status":"F7_E_EXECUTION_INFRASTRUCTURE_BLOCKED","completed_rows":len(rows),"error_type":type(exc).__name__,"error":str(exc),"automatic_retry":False,"completed_prefix_preserved":True};failure["failure_sha256"]=sha256_json(failure);_atomic_json(execution/"F7_E_FAILURE_LOCK.json",failure);raise
 if len(rows)!=18: raise F7EExecutionError("formal inventory mismatch")
 rows_path=execution/"F7_E_BRANCH_ROWS.jsonl";_atomic_jsonl(rows_path,rows)
 completion={"schema_version":"c3g_f7_e_completion_v1","status":"F7_E_FIXED_RULE_COMPLETE_PENDING_INDEPENDENT_VALIDATION","formal":18,"new":18,"reuse":0,"simulator_resets":sum(r["simulator_reset_count"] for r in rows),"simulator_steps":sum(r["simulator_step_count"] for r in rows),"provider_requests":sum(r["provider_request_count"] for r in rows),"terminal_success_branches":sum(r["terminal_success"] for r in rows),"handoff_snapshots":sum(r["handoff_snapshot_captured"] for r in rows),"early_checkpoints":sum(r["intervention_checkpoints_captured"]==["025"] for r in rows),"infrastructure_failures":sum(r["infrastructure_failure"] for r in rows),"action_rejections":sum(r["action_rejection"] for r in rows),"post_terminal_env_steps":sum(r["post_terminal_env_step_count"] for r in rows),"automatic_retry":False,"service_identity_sha256":service["identity_sha"],"started_at_utc":started,"completed_at_utc":datetime.now(timezone.utc).isoformat(),"branch_rows_sha256":sha256_file(rows_path)};completion["completion_sha256"]=sha256_json(completion);_atomic_json(execution/"F7_E_COMPLETION.json",completion);return completion
