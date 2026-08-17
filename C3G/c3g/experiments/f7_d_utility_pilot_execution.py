"""Execute the revision-2 F7-D full-snapshot utility pilot exactly once."""
from __future__ import annotations
import json,subprocess
from datetime import datetime,timezone
from pathlib import Path
from c3g.experiments.f6_r2_execution import _append_log,_atomic_json,_atomic_jsonl,_json,_jsonl,_preflight,_run_branch
from c3g.utils.hashing import sha256_file,sha256_json

OUT="outputs/f7_d_counterfactual_utility_graph_pilot_v1"
class F7DExecutionError(RuntimeError):pass

def run(root:Path):
 root=root.resolve();out=root/OUT;protocol=_json(out/"F7_D_PILOT_PROTOCOL_REVISION_2.json");validation=_json(out/"F7_D_PILOT_REVISION_2_INDEPENDENT_VALIDATION.json");selection=_json(out/"F7_D_PILOT_SELECTION.json");mapping_rows=_jsonl(out/"F7_D_MAPPING_REVISION_1.jsonl")
 if protocol["status"]!="F7_D_UTILITY_PILOT_REVISION_2_PREREGISTERED_NOT_RUN" or sha256_json({k:v for k,v in protocol.items() if k!="revision_sha256"})!=protocol["revision_sha256"] or validation["status"]!="PASS":raise F7DExecutionError("revision-2 authority invalid")
 if sha256_file(root/"c3g/experiments/f6_r2_execution.py")!=protocol["runner_sha256"] or sha256_file(out/"F7_D_MAPPING_REVISION_1.jsonl")!=protocol["mapping_sha256"]:raise F7DExecutionError("runner/mapping drift")
 if (out/"branches").exists() or (out/"F7_D_PILOT_COMPLETION.json").exists():raise F7DExecutionError("execution path not fresh")
 service=_preflight(root,"c1_oc");failure_parents={r["canonical_row"]:r for r in service["parents"] if r["split"]=="discovery"};success_parents={r["canonical_row"]:r for r in _json(root/"outputs/f7_b_harm_collection_v1/F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"]};parents={**failure_parents,**success_parents};mapping={(r["canonical_row"],r["family_id"],r["candidate_index"],round(float(r["handoff_fraction"]),2)):r for r in mapping_rows}
 controller=_json(root/"protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"];graphs={"source_template_row0":_json(root/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),"source_template_row4":_json(root/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json")};commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip();rows=[];started=datetime.now(timezone.utc).isoformat();log=out/"F7_D_PILOT_EXECUTION.log"
 try:
  for pair in selection["pairs"]:
   parent=parents[pair["canonical_row"]]
   for fraction in (.10,.25,.50,.75,1.0):
    coordinate=mapping[(pair["canonical_row"],pair["family_id"],pair["candidate_index"],round(fraction,2))];base=out/f"branches/fraction-{int(round(fraction*100)):03d}"
    for repeat in range(3):
     summary=_run_branch(root=root,output=base,family=pair["family_id"],parent=parent,coordinate=coordinate,repeat=repeat,base_protocol=service["base_protocol"],schema=service["schema"],client=service["client"],identity=service["identity"],identity_sha=service["identity_sha"],graphs=graphs,controller=controller,collector_commit=commit,temporary_namespace="f7-d-utility",summary_extras={"schema_version":"c3g_f7_d_utility_pilot_branch_v1","base_side":pair["base_side"],"handoff_fraction":fraction,"full_duration_steps":pair["full_duration_steps"],"requested_handoff_steps":coordinate["maximum_intervention_duration"],"action_rejection":False,"infrastructure_failure":False},write_branch_launcher_artifacts=True,capture_handoff_snapshot=True)
     rows.append(summary);_append_log(log,f"branch_complete={len(rows)}/180 side={pair['base_side']} row={pair['canonical_row']} family={pair['family_id']} candidate={pair['candidate_index']} fraction={fraction:.2f} repeat={repeat} success={str(summary['terminal_success']).lower()} steps={summary['simulator_step_count']} provider={summary['provider_request_count']}")
 except Exception as exc:
  failure={"schema_version":"c3g_f7_d_utility_pilot_failure_v1","status":"F7_D_UTILITY_PILOT_INFRASTRUCTURE_BLOCKED","completed_rows":len(rows),"error_type":type(exc).__name__,"error":str(exc),"automatic_retry":False,"completed_prefix_preserved":True};failure["failure_sha256"]=sha256_json(failure);_atomic_json(out/"F7_D_PILOT_FAILURE_LOCK.json",failure);raise
 if len(rows)!=180:raise F7DExecutionError(f"formal inventory {len(rows)} != 180")
 _atomic_jsonl(out/"F7_D_PILOT_BRANCH_ROWS.jsonl",rows);completion={"schema_version":"c3g_f7_d_utility_pilot_completion_v1","status":"F7_D_UTILITY_PILOT_COMPLETE_PENDING_INDEPENDENT_VALIDATION","formal":180,"new":180,"reuse":0,"simulator_resets":sum(r["simulator_reset_count"] for r in rows),"simulator_steps":sum(r["simulator_step_count"] for r in rows),"provider_requests":sum(r["provider_request_count"] for r in rows),"terminal_success_branches":sum(r["terminal_success"] for r in rows),"handoff_snapshots":sum(r["handoff_snapshot_captured"] and r["handoff_snapshot_field_count"]==203 for r in rows),"infrastructure_failures":sum(r["infrastructure_failure"] for r in rows),"action_rejections":sum(r["action_rejection"] for r in rows),"post_terminal_env_steps":sum(r["post_terminal_env_step_count"] for r in rows),"automatic_retry":False,"started_at_utc":started,"completed_at_utc":datetime.now(timezone.utc).isoformat(),"branch_rows_sha256":sha256_file(out/"F7_D_PILOT_BRANCH_ROWS.jsonl")};completion["completion_sha256"]=sha256_json(completion);_atomic_json(out/"F7_D_PILOT_COMPLETION.json",completion);return completion
