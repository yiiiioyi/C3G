#!/usr/bin/env python3
"""Execute the single authorized 18-branch S4 suffix without retry."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.c3g_p1_s3_parent import build_s3_adapter, load_snapshot
from c3g.experiments.c3g_p1_t5_r5_runtime import runtime_identity
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
RECOVERY = P1 / "p1_r6r2_s4_suffix_recovery_v1"
ORDER = RECOVERY / "P1_S4_SUFFIX_18_EXECUTION_ORDER.jsonl"
INVENTORY = AUTHORITY / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
CANDIDATES = AUTHORITY / "P1_S4_CANDIDATE_CONTRACT.jsonl"
AUTH = RECOVERY / "P1_S4_SUFFIX_RECOVERY_AUTHORIZATION.json"
PREP_VALIDATION = RECOVERY / "P1_S4_SUFFIX_RECOVERY_PREPARATION_INDEPENDENT_VALIDATION.json"
OUTPUT = RECOVERY / "suffix_execution"
PREFLIGHT = RECOVERY / "P1_S4_SUFFIX_EXECUTION_PREFLIGHT.json"
FAILURE = RECOVERY / "P1_S4_SUFFIX_EXECUTION_FAILURE_LOCK.json"
EXPECTED_SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def load(path): return json.loads(path.read_text())
def rows(path): return [json.loads(line) for line in path.read_text().splitlines() if line]
def atomic_json(path, value):
    temporary=path.with_name(f".{path.name}.tmp"); temporary.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n"); temporary.replace(path)


def preflight():
    runtime=runtime_identity(import_modules=True)
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES") != "": raise SystemExit("P1_S4_SUFFIX_CPU_GUARD_FAIL")
    if OUTPUT.exists() or PREFLIGHT.exists() or FAILURE.exists(): raise SystemExit("P1_S4_SUFFIX_EXECUTION_PATH_NOT_FRESH")
    auth, validation = load(AUTH), load(PREP_VALIDATION)
    order=rows(ORDER)
    config_raw=load(ROOT/"configs/external_policy_identity.json")
    client=ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config_raw))
    health=dict(client.health()); identity=client.identity(); identity_sha=sha256_json(identity.to_dict())
    checks={
        "preparation_independent_pass": validation["status"] == "P1_S4_PREFIX_1278_REUSE_SUFFIX_18_READY" and validation["checks_passed"] == validation["checks_total"],
        "authorization_exact": auth["status"] == "P1_S4_SUFFIX_18_EXPLICITLY_AUTHORIZED" and auth["authorization_sha256"] == sha256_json({k:v for k,v in auth.items() if k!="authorization_sha256"}),
        "suffix_order_exact": len(order)==18 and [x["execution_index"] for x in order]==list(range(1278,1296)) and auth["source_sha256"]["suffix_order"]==sha256_file(ORDER),
        "authority_exact": auth["source_sha256"]["inventory"]==sha256_file(INVENTORY) and auth["source_sha256"]["candidate_contract"]==sha256_file(CANDIDATES),
        "runtime_exact": runtime["python_executable"]=="/home/yixiuhong/.conda/envs/pi0lerobot/bin/python" and runtime["python_version"]=="3.10.19",
        "service_exact": health.get("status")=="healthy" and health.get("policy_loaded") is True and identity_sha==EXPECTED_SERVICE,
        "fresh_output": not OUTPUT.exists(),
        "no_retry_or_mutation": auth["automatic_retry"] is False and auth["candidate_or_protocol_mutation"]==0,
    }
    value={"schema_version":"c3g_p1_s4_suffix_execution_preflight_v1","status":"P1_S4_SUFFIX_18_EXECUTION_READY" if all(checks.values()) else "P1_S4_SUFFIX_EXECUTION_BLOCKED","created_at_utc":datetime.now(timezone.utc).isoformat(),"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"runtime_identity":runtime,"service_health":health,"service_identity_sha256":identity_sha,"formal_outcome_fields_read":0,"source_sha256":{"authorization":sha256_file(AUTH),"preparation_validation":sha256_file(PREP_VALIDATION),"order":sha256_file(ORDER),"inventory":sha256_file(INVENTORY),"candidate_contract":sha256_file(CANDIDATES)}}
    value["preflight_sha256"]=sha256_json(value); atomic_json(PREFLIGHT,value)
    if not all(checks.values()): raise SystemExit("P1_S4_SUFFIX_EXECUTION_BLOCKED")
    return identity, identity_sha


def main():
    identity,identity_sha=preflight()
    from c3g.experiments.f6_r2_execution import FAMILIES,_append_log,_atomic_json,_atomic_jsonl,_run_branch
    inventory={x["formal_parent_id"]:x for x in rows(INVENTORY)}
    candidates={(x["parent_id"],int(x["candidate_id"])):x for x in rows(CANDIDATES)}
    order=rows(ORDER)
    base_protocol=load(ROOT/"F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    schema=load(ROOT/"F2_R2_OBSERVABILITY_SCHEMA.json")
    client=ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(load(ROOT/"configs/external_policy_identity.json")))
    graphs={"source_template_row0":load(ROOT/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),"source_template_row4":load(ROOT/"outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json")}
    controller=load(ROOT/"protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"]
    commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    started=datetime.now(timezone.utc).isoformat(); OUTPUT.mkdir(); log=OUTPUT/"P1_S4_SUFFIX_EXECUTION.log"; summaries=[]; family=FAMILIES[0]
    try:
        for coordinate in order:
            parent_id=coordinate["parent_id"]; candidate_id=int(coordinate["candidate_id"]); repeat_id=int(coordinate["repeat_id"]); item=inventory[parent_id]; contract=candidates[(parent_id,candidate_id)]
            snapshot=load_snapshot(ROOT/item["parent_closure_file"],item["parent_state_closure_sha256"])
            def factory(root,protocol_data,row,frozen_snapshot=snapshot,parent_item=item):
                return build_s3_adapter(root=root,base_protocol=protocol_data,synthetic_row=row,reset_seed=int(parent_item["reset_seed"]),snapshot=frozen_snapshot)
            parent={"canonical_row":int(item["synthetic_row"]),"split":"p1_s3_independent_structured_selector_cohort","geometry_bin":"S3_NEW_GEOMETRY","geometry_fingerprint":item["geometry_fingerprint"],"parent_state_closure_sha256":item["parent_state_closure_sha256"],"parent_observation_sha256":item["parent_observation_sha256"],"parent_environment_timestep":int(item["parent_environment_timestep"])}
            formal_coordinate={**contract["frozen_coordinate"],"candidate_index":candidate_id,"coordinate_sha256":contract["coordinate_sha256"]}
            summary=_run_branch(root=ROOT,output=OUTPUT,family=family,parent=parent,coordinate=formal_coordinate,repeat=repeat_id,base_protocol=base_protocol,schema=schema,client=client,identity=identity,identity_sha=identity_sha,graphs=graphs,controller=controller,collector_commit=commit,temporary_namespace="p1-s4-suffix-recovery",summary_extras={"schema_version":"c3g_p1_s4_formal_branch_v1","s3_parent_id":parent_id,"source_registered_parent_id":item["source_registered_parent_id"],"parent_spec_sha256":item["parent_spec_sha256"],"parent_closure_file_sha256":item["parent_closure_file_sha256"],"perturbation_vector_sha256":item["perturbation_vector_sha256"],"perturbation_type":item["perturbation_type"],"severity":item["severity"],"direction_sign":item["direction_sign"],"magnitude_m":item["magnitude_m"],"formal_fraction":0.5,"formal_k":8,"candidate_semantic_id":contract["candidate_semantic_id"],"candidate_static_contract_sha256":contract["candidate_static_contract_sha256"],"selector_v1_candidate":contract["selector_v1_candidate"],"candidate_reselection_authorized":False,"automatic_retry":False,"historical_outcome_reads":0,"suffix_recovery_execution":True,"original_execution_index":int(coordinate["execution_index"])},write_branch_launcher_artifacts=True,request_namespace=f"p1-s4-{parent_id}-candidate-{candidate_id:02d}",force_execute_base=True,adapter_factory=factory)
            summaries.append(summary); _append_log(log,f"branch_complete={len(summaries)}/18 execution_index={coordinate['execution_index']} branch={coordinate['branch_id']}")
    except Exception as exc:
        failure={"schema_version":"c3g_p1_s4_suffix_execution_failure_v1","status":"P1_S4_SUFFIX_INFRASTRUCTURE_HARD_STOP","completed_suffix_branches":len(summaries),"error_type":type(exc).__name__,"error":str(exc),"completed_suffix_preserved":True,"incomplete_branch_excluded":True,"automatic_retry":False,"scientific_outcome_inspection":0}; failure["failure_sha256"]=sha256_json(failure); _atomic_json(FAILURE,failure); raise
    rows_path=OUTPUT/"P1_S4_SUFFIX_BRANCH_ROWS.jsonl"; _atomic_jsonl(rows_path,summaries)
    completion={"schema_version":"c3g_p1_s4_suffix_execution_completion_v1","status":"P1_S4_SUFFIX_18_COMPLETE_PENDING_INTEGRATION","branches":len(summaries),"first_execution_index":1278,"last_execution_index":1295,"service_identity_sha256":identity_sha,"automatic_retry":False,"started_at_utc":started,"completed_at_utc":datetime.now(timezone.utc).isoformat(),"suffix_rows_sha256":sha256_file(rows_path),"preflight_sha256":sha256_file(PREFLIGHT)}; completion["completion_sha256"]=sha256_json(completion); _atomic_json(OUTPUT/"P1_S4_SUFFIX_EXECUTION_COMPLETION.json",completion); print(completion["status"]); return 0


if __name__=="__main__": raise SystemExit(main())
