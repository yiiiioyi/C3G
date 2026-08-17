#!/usr/bin/env python3
"""Atomically integrate the validated 18-branch suffix and publish full S4 rows."""

from __future__ import annotations

import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT=Path(__file__).resolve().parents[1]; P1=ROOT/"outputs/c3g_p1_task_perturbation_feasibility_v1"; AUTHORITY=P1/"p1_s3_s6_execution_v1"; CONTROL=P1/"p1_r6r2_s4_s6_formal_execution_v1"; FORMAL=CONTROL/"s4_formal_execution"; RECOVERY=P1/"p1_r6r2_s4_suffix_recovery_v1"; SUFFIX_EXEC=RECOVERY/"suffix_execution"
ORDER=AUTHORITY/"P1_S4_FORMAL_EXECUTION_ORDER.jsonl"; INVENTORY=AUTHORITY/"P1_S3_FROZEN_PARENT_INVENTORY.jsonl"; CANDIDATES=AUTHORITY/"P1_S4_CANDIDATE_CONTRACT.jsonl"; PREFIX_REGISTRY=RECOVERY/"P1_S4_PREFIX_1278_MANIFEST_REGISTRY.jsonl"; SUFFIX_ORDER=RECOVERY/"P1_S4_SUFFIX_18_EXECUTION_ORDER.jsonl"; SUFFIX_COMPLETION=SUFFIX_EXEC/"P1_S4_SUFFIX_EXECUTION_COMPLETION.json"; FAILURE=CONTROL/"P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json"; SUFFIX_FAILURE=RECOVERY/"P1_S4_SUFFIX_EXECUTION_FAILURE_LOCK.json"; CHECKPOINTS=CONTROL/"P1_S4_ENGINEERING_CHECKPOINTS.jsonl"; INTEGRATION=RECOVERY/"P1_S4_SUFFIX_INTEGRATION.json"


def load(path): return json.loads(path.read_text())
def rows(path): return [json.loads(x) for x in path.read_text().splitlines() if x]
def atomic_json(path,value):
    with tempfile.NamedTemporaryFile("w",dir=path.parent,delete=False) as h: json.dump(value,h,indent=2,sort_keys=True);h.write("\n");tmp=Path(h.name)
    tmp.replace(path)
def atomic_jsonl(path,values):
    with tempfile.NamedTemporaryFile("w",dir=path.parent,delete=False) as h:
        for value in values:h.write(json.dumps(value,sort_keys=True)+"\n")
        tmp=Path(h.name)
    tmp.replace(path)
def branch_path(coordinate,inventory,root):
    row=int(inventory[coordinate["parent_id"]]["synthetic_row"]); return root/"branches/oc"/f"row-{row:02d}"/f"candidate-{int(coordinate['candidate_id']):02d}"/f"repeat-{int(coordinate['repeat_id'])}"
def manifest_exact(directory):
    m=load(directory/"branch_manifest.json"); return m["status"]=="COMPLETE" and m["manifest_sha256"]==sha256_json({k:v for k,v in m.items() if k!="manifest_sha256"}) and all((directory/name).is_file() and sha256_file(directory/name)==digest for name,digest in m["files_sha256"].items())


def main():
    if INTEGRATION.exists() or (FORMAL/"P1_S4_FORMAL_COMPLETION.json").exists() or (FORMAL/"P1_S4_FORMAL_BRANCH_ROWS.jsonl").exists(): raise SystemExit("P1_S4_SUFFIX_INTEGRATION_NOT_FRESH")
    if SUFFIX_FAILURE.exists(): raise SystemExit("P1_S4_SUFFIX_FAILURE_PRESENT")
    completion=load(SUFFIX_COMPLETION); full_order=rows(ORDER); suffix=rows(SUFFIX_ORDER); inventory={x["formal_parent_id"]:x for x in rows(INVENTORY)}; candidates={(x["parent_id"],int(x["candidate_id"])):x for x in rows(CANDIDATES)}; registry=rows(PREFIX_REGISTRY)
    if not (completion["status"]=="P1_S4_SUFFIX_18_COMPLETE_PENDING_INTEGRATION" and completion["branches"]==18 and completion["completion_sha256"]==sha256_json({k:v for k,v in completion.items() if k!="completion_sha256"}) and suffix==full_order[1278:] and len(registry)==1278 and load(FAILURE)["completed_prefix_branches"]==1278): raise SystemExit("P1_S4_SUFFIX_INTEGRATION_AUTHORITY_INVALID")
    if not all(sha256_file(ROOT/x["relative_manifest"])==x["manifest_sha256"] for x in registry): raise SystemExit("P1_S4_PREFIX_DRIFT_BEFORE_INTEGRATION")
    pairs=[]
    for coordinate in suffix:
        source=branch_path(coordinate,inventory,SUFFIX_EXEC); destination=branch_path(coordinate,inventory,FORMAL)
        if not manifest_exact(source) or destination.exists(): raise SystemExit(f"P1_S4_SUFFIX_SOURCE_OR_DESTINATION_INVALID:{coordinate['execution_index']}")
        pairs.append((coordinate,source,destination))
    for coordinate,source,destination in pairs:
        destination.parent.mkdir(parents=True,exist_ok=True); temporary=destination.with_name(f".{destination.name}.suffix-import.tmp")
        if temporary.exists(): raise SystemExit("P1_S4_SUFFIX_IMPORT_TEMP_NOT_FRESH")
        shutil.copytree(source,temporary)
        if not manifest_exact(temporary) or sha256_file(temporary/"branch_manifest.json")!=sha256_file(source/"branch_manifest.json"): raise SystemExit("P1_S4_SUFFIX_IMPORT_COPY_DRIFT")
        temporary.replace(destination)
    manifests=list((FORMAL/"branches").rglob("branch_manifest.json"))
    if len(manifests)!=1296: raise SystemExit("P1_S4_INTEGRATED_MANIFEST_COUNT_INVALID")
    summaries=[]
    for coordinate in full_order:
        directory=branch_path(coordinate,inventory,FORMAL)
        if not manifest_exact(directory): raise SystemExit("P1_S4_INTEGRATED_MANIFEST_INVALID")
        summary=load(directory/"branch_summary.json"); item=inventory[coordinate["parent_id"]]; contract=candidates[(coordinate["parent_id"],int(coordinate["candidate_id"]))]
        if not (summary["s3_parent_id"]==coordinate["parent_id"] and int(summary["candidate_index"])==int(coordinate["candidate_id"]) and int(summary["repeat"])==int(coordinate["repeat_id"]) and summary["parent_state_closure_sha256"]==item["parent_state_closure_sha256"] and summary["parent_observation_sha256"]==item["parent_observation_sha256"] and summary["candidate_static_contract_sha256"]==contract["candidate_static_contract_sha256"] and summary["formal_fraction"]==0.5 and summary["formal_k"]==8): raise SystemExit(f"P1_S4_INTEGRATED_SUMMARY_IDENTITY_DRIFT:{coordinate['execution_index']}")
        summaries.append(summary)
    checkpoint_rows=rows(CHECKPOINTS)
    if not (len(checkpoint_rows)==8 and [x["shard"] for x in checkpoint_rows]==list(range(1,9))): raise SystemExit("P1_S4_PREVIOUS_CHECKPOINTS_INVALID")
    final_checkpoint={"schema_version":"c3g_p1_s4_engineering_checkpoint_v1","shard":9,"complete_prefix_branches":1296,"last_execution_index":1295,"last_branch_id":full_order[-1]["branch_id"],"complete_manifest_count":1296,"scientific_outcome_fields_read":0,"automatic_retry":False,"suffix_recovery":True}; final_checkpoint["checkpoint_sha256"]=sha256_json(final_checkpoint)
    with CHECKPOINTS.open("a",encoding="utf-8") as h:h.write(json.dumps(final_checkpoint,sort_keys=True)+"\n")
    rows_path=FORMAL/"P1_S4_FORMAL_BRANCH_ROWS.jsonl"; atomic_jsonl(rows_path,summaries)
    full_completion={"schema_version":"c3g_p1_s4_formal_completion_v1","status":"P1_S4_FORMAL_1296_COMPLETE_PENDING_INDEPENDENT_VALIDATION","branches":1296,"parents":54,"formal_k":8,"repeats":3,"engineering_shards":9,"service_identity_sha256":"ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64","automatic_retry":False,"started_at_utc":load(CONTROL/"P1_S4_FORMAL_PREFLIGHT.json")["created_at_utc"],"completed_at_utc":datetime.now(timezone.utc).isoformat(),"formal_rows_sha256":sha256_file(rows_path),"checkpoint_rows_sha256":sha256_file(CHECKPOINTS),"historical_failure_preserved":True,"exact_prefix_reuse":1278,"new_suffix_branches":18,"incomplete_branch_reuse":0}; full_completion["completion_sha256"]=sha256_json(full_completion); atomic_json(FORMAL/"P1_S4_FORMAL_COMPLETION.json",full_completion)
    value={"schema_version":"c3g_p1_s4_suffix_integration_v1","status":"P1_S4_SUFFIX_18_INTEGRATED_FULL_1296_PENDING_INDEPENDENT_VALIDATION","created_at_utc":datetime.now(timezone.utc).isoformat(),"prefix_reuse":1278,"suffix_new":18,"full_branches":1296,"historical_failure_preserved":True,"incomplete_branch_reuse":0,"outcome_access_started_only_after_1296_manifests":True,"automatic_retry":False,"source_sha256":{"failure":sha256_file(FAILURE),"prefix_registry":sha256_file(PREFIX_REGISTRY),"suffix_completion":sha256_file(SUFFIX_COMPLETION),"suffix_order":sha256_file(SUFFIX_ORDER),"formal_rows":sha256_file(rows_path),"formal_completion":sha256_file(FORMAL/"P1_S4_FORMAL_COMPLETION.json"),"checkpoints":sha256_file(CHECKPOINTS)}}; value["integration_sha256"]=sha256_json(value); atomic_json(INTEGRATION,value); print(value["status"]); return 0


if __name__=="__main__": raise SystemExit(main())
