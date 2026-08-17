#!/usr/bin/env python3
"""Independent validation of exact S4 suffix integration and failure resolution."""

from __future__ import annotations
import json,tempfile
from pathlib import Path
from c3g.utils.hashing import sha256_file,sha256_json

ROOT=Path(__file__).resolve().parents[1];P1=ROOT/"outputs/c3g_p1_task_perturbation_feasibility_v1";AUTHORITY=P1/"p1_s3_s6_execution_v1";CONTROL=P1/"p1_r6r2_s4_s6_formal_execution_v1";FORMAL=CONTROL/"s4_formal_execution";RECOVERY=P1/"p1_r6r2_s4_suffix_recovery_v1";SUFFIX_EXEC=RECOVERY/"suffix_execution"
ORDER=AUTHORITY/"P1_S4_FORMAL_EXECUTION_ORDER.jsonl";INVENTORY=AUTHORITY/"P1_S3_FROZEN_PARENT_INVENTORY.jsonl";PREFIX_REGISTRY=RECOVERY/"P1_S4_PREFIX_1278_MANIFEST_REGISTRY.jsonl";SUFFIX_ORDER=RECOVERY/"P1_S4_SUFFIX_18_EXECUTION_ORDER.jsonl";SUFFIX_COMPLETION=SUFFIX_EXEC/"P1_S4_SUFFIX_EXECUTION_COMPLETION.json";INTEGRATION=RECOVERY/"P1_S4_SUFFIX_INTEGRATION.json";FAILURE=CONTROL/"P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json";SUFFIX_FAILURE=RECOVERY/"P1_S4_SUFFIX_EXECUTION_FAILURE_LOCK.json";OUTPUT=CONTROL/"P1_S4_SUFFIX_RECOVERY_COMPLETION_VALIDATION.json"
def load(p):return json.loads(p.read_text())
def rows(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def sh(v,k):return v[k]==sha256_json({x:y for x,y in v.items() if x!=k})
def atomic(p,v):
 with tempfile.NamedTemporaryFile("w",dir=p.parent,delete=False) as h:json.dump(v,h,indent=2,sort_keys=True);h.write("\n");t=Path(h.name)
 t.replace(p)
def branch_path(c,inv,root):
 row=int(inv[c["parent_id"]]["synthetic_row"]);return root/"branches/oc"/f"row-{row:02d}"/f"candidate-{int(c['candidate_id']):02d}"/f"repeat-{int(c['repeat_id'])}"
def manifest_exact(d):
 m=load(d/"branch_manifest.json");return m["status"]=="COMPLETE" and sh(m,"manifest_sha256") and all((d/n).is_file() and sha256_file(d/n)==x for n,x in m["files_sha256"].items())
def main():
 if OUTPUT.exists():raise SystemExit("P1_S4_SUFFIX_COMPLETION_VALIDATION_NOT_FRESH")
 full=rows(ORDER);suffix=rows(SUFFIX_ORDER);inv={x["formal_parent_id"]:x for x in rows(INVENTORY)};registry=rows(PREFIX_REGISTRY);failure=load(FAILURE);completion=load(SUFFIX_COMPLETION);integration=load(INTEGRATION);formal_completion=load(FORMAL/"P1_S4_FORMAL_COMPLETION.json");formal_rows=rows(FORMAL/"P1_S4_FORMAL_BRANCH_ROWS.jsonl")
 checks={
  "historical_failure_preserved_exact":failure["completed_prefix_branches"]==1278 and failure["automatic_retry"] is False and sh(failure,"failure_sha256"),
  "prefix_registry_current_1278":len(registry)==1278 and all(sha256_file(ROOT/x["relative_manifest"])==x["manifest_sha256"] for x in registry),
  "suffix_completion_exact_18":completion["status"]=="P1_S4_SUFFIX_18_COMPLETE_PENDING_INTEGRATION" and completion["branches"]==18 and sh(completion,"completion_sha256"),
  "no_suffix_failure_or_retry":not SUFFIX_FAILURE.exists() and completion["automatic_retry"] is False,
  "suffix_order_exact":suffix==full[1278:] and len(suffix)==18,
  "suffix_source_and_integrated_hashes_exact":all(manifest_exact(branch_path(c,inv,SUFFIX_EXEC)) and manifest_exact(branch_path(c,inv,FORMAL)) and sha256_file(branch_path(c,inv,SUFFIX_EXEC)/"branch_manifest.json")==sha256_file(branch_path(c,inv,FORMAL)/"branch_manifest.json") for c in suffix),
  "all_1296_manifests_exact":len(list((FORMAL/"branches").rglob("branch_manifest.json")))==1296 and all(manifest_exact(branch_path(c,inv,FORMAL)) for c in full),
  "integration_exact":integration["status"]=="P1_S4_SUFFIX_18_INTEGRATED_FULL_1296_PENDING_INDEPENDENT_VALIDATION" and integration["prefix_reuse"]==1278 and integration["suffix_new"]==18 and integration["incomplete_branch_reuse"]==0 and sh(integration,"integration_sha256"),
  "formal_rows_exact_order":len(formal_rows)==1296 and [(x["s3_parent_id"],int(x["candidate_index"]),int(x["repeat"])) for x in formal_rows]==[(x["parent_id"],int(x["candidate_id"]),int(x["repeat_id"])) for x in full],
  "formal_completion_exact":formal_completion["status"]=="P1_S4_FORMAL_1296_COMPLETE_PENDING_INDEPENDENT_VALIDATION" and formal_completion["branches"]==1296 and formal_completion["exact_prefix_reuse"]==1278 and formal_completion["new_suffix_branches"]==18 and formal_completion["incomplete_branch_reuse"]==0 and formal_completion["formal_rows_sha256"]==sha256_file(FORMAL/"P1_S4_FORMAL_BRANCH_ROWS.jsonl") and sh(formal_completion,"completion_sha256"),
  "historical_failure_resolved_not_erased":integration["historical_failure_preserved"] is True and formal_completion["historical_failure_preserved"] is True,
  "outcome_boundary_exact":integration["outcome_access_started_only_after_1296_manifests"] is True,
 }
 passed=all(checks.values());value={"schema_version":"c3g_p1_s4_suffix_recovery_completion_validation_v1","status":"P1_S4_SUFFIX_RECOVERY_RESOLVED_FULL_1296_PASS" if passed else "P1_S4_SUFFIX_RECOVERY_COMPLETION_FAIL","checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"prefix_reuse":1278,"suffix_new":18,"full_branches":1296,"unresolved_infrastructure_failure":not passed,"automatic_retry":False,"source_sha256":{"failure":sha256_file(FAILURE),"prefix_registry":sha256_file(PREFIX_REGISTRY),"suffix_completion":sha256_file(SUFFIX_COMPLETION),"integration":sha256_file(INTEGRATION),"formal_completion":sha256_file(FORMAL/"P1_S4_FORMAL_COMPLETION.json"),"formal_rows":sha256_file(FORMAL/"P1_S4_FORMAL_BRANCH_ROWS.jsonl")}};value["validation_sha256"]=sha256_json(value);atomic(OUTPUT,value);print(value["status"]);return 0 if passed else 1
if __name__=="__main__":raise SystemExit(main())
