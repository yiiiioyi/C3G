#!/usr/bin/env python3
"""Independent branch-level recomputation of World/OC/Blind metrics."""

from __future__ import annotations

import base64
import hashlib
import json
import numpy as np
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"; NAME = "c2_world_independent_recomputation_v1"
OC="OBJECT_CENTRIC_GEOMETRY_K8"; WORLD="WORLD_FRAME_GEOMETRY_K8"; BLIND="MAGNITUDE_MATCHED_BLIND_K8"; FAMILIES=(OC,WORLD,BLIND); PARENTS=[31,26,9,19,18,28]; SERVICE="ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
STABLE=("terminal_success","termination_reason","final_environment_timestep","maximum_reached_stage","failure_type","action_sequence_hash","intervention_steps_executed","continuation_duration")


def f(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()
def h(v:Any)->str:return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def j(path:Path)->dict[str,Any]:return json.loads(path.read_text())
def jl(path:Path)->list[dict[str,Any]]:return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
def action_hash(rows:list[dict[str,Any]])->str:
    value=np.ascontiguousarray(np.asarray([row["environment_action"] for row in rows],dtype=np.float64),dtype=np.float64); d=hashlib.sha256(); d.update(str(value.shape).encode("ascii")); d.update(value.tobytes()); return d.hexdigest()


def main()->None:
    final,tmp=OUT/NAME,OUT/f".{NAME}.tmp"
    if final.exists() or tmp.exists():raise RuntimeError("recomputation path must be fresh")
    mapping_rows=jl(OUT/"candidate_family_mapping.jsonl"); mapping={(x["family_id"],x["canonical_row"],x["candidate_index"]):x for x in mapping_rows if x["split"]=="discovery" and x["family_id"] in FAMILIES}
    branches=[]; raw_exact=identity_exact=action_exact=runtime_exact=isolation_exact=True; actual=set()
    slugs={OC:"oc",WORLD:"world",BLIND:"blind"}
    for family in FAMILIES:
      for parent in PARENTS:
       for candidate in range(8):
        for repeat in range(3):
         d=OUT/f"branches/{slugs[family]}/row-{parent:02d}/candidate-{candidate:02d}/repeat-{repeat}"; s=j(d/"branch_summary.json"); m=j(d/"branch_manifest.json"); steps=jl(d/"step_rows.jsonl"); providers=jl(d/"provider_rows.jsonl")
         actual.add((family,parent,candidate,repeat));branches.append(s)
         raw_exact &= m["manifest_sha256"]==h({k:v for k,v in m.items() if k!="manifest_sha256"}) and all(f(d/n)==v for n,v in m["files_sha256"].items())
         coord=mapping[(family,parent,candidate)]; identity_exact &= s["family_id"]==family and s["canonical_row"]==parent and s["candidate_index"]==candidate and s["repeat"]==repeat and s["mapping_coordinate_sha256"]==coord["coordinate_sha256"] and s["parent_state_closure_sha256"]==coord["parent_state_closure_sha256"] and s["parent_observation_sha256"]==coord["parent_observation_sha256"] and s["service_identity_sha256"]==SERVICE and not s["service_identity_drift"] and (s["termination_reason"]=="SUCCESS")==bool(s["terminal_success"])
         if candidate==0:
          source=j(ROOT/s["source_branch_summary_path"]); action_exact &= s["action_sequence_hash"]==source["action_sequence_hash"]
          runtime_exact &= s["base_evidence_reused"] and s["simulator_reset_count"]==s["simulator_step_count"]==s["provider_request_count"]==0 and not steps and not providers and f(ROOT/s["source_branch_summary_path"])==s["source_branch_summary_sha256"]
         else:
          action_exact &= s["action_sequence_hash"]==action_hash(steps)
          runtime_exact &= not s["base_evidence_reused"] and s["simulator_reset_count"]==1 and s["simulator_step_count"]==len(steps) and s["provider_request_count"]==len(providers) and s["post_terminal_env_step_count"]==s["post_terminal_provider_request_count"]==0 and all(x["identity_sha256"]==SERVICE for x in providers)
          if family==WORLD:
           intervention=[x for x in steps if x["phase"]=="family_intervention"]; isolation_exact &= s["action_path_object_pose_reads"]==s["action_path_graph_target_reads"]==0 and s["action_path_source_world_target_reads"]==len(intervention) and all(not x["action_path_isolation"]["object_pose_read"] and not x["action_path_isolation"]["graph_target_read"] and x["action_path_isolation"]["source_world_target_read"] for x in intervention)
    grouped=defaultdict(list)
    for s in branches:grouped[(s["family_id"],s["canonical_row"],s["candidate_index"])].append(s)
    pair_success={}; stable_count=Counter()
    for key,rows in grouped.items():
      rows.sort(key=lambda x:x["repeat"]); stable=len(rows)==3 and [x["repeat"] for x in rows]==[0,1,2] and all(len({json.dumps(x[field],sort_keys=True) for x in rows})==1 for field in STABLE); stable_count[key[0]]+=stable; pair_success[key]=stable and all(x["terminal_success"] for x in rows)
    metrics={}
    for family in FAMILIES:
      fam=[x for x in branches if x["family_id"]==family]; success={(p,c) for (ff,p,c),v in pair_success.items() if ff==family and v}; rescue=sorted({p for p,c in success if c!=0})
      metrics[family]={"formal_branches":len(fam),"new_simulator_branches":sum(not x["base_evidence_reused"] for x in fam),"reuse_branches":sum(x["base_evidence_reused"] for x in fam),"stable_candidate_pairs":stable_count[family],"stable_successful_pairs":len(success),"stable_rescue_geometries":len(rescue),"rescue_geometry_rows":rescue,"terminal_success_branches":sum(x["terminal_success"] for x in fam),"candidate_success_rate":sum(x["terminal_success"] for x in fam)/len(fam),"infrastructure_failures":sum(x["failure_type"]=="INFRASTRUCTURE_FAILURE" for x in fam),"action_rejections":sum(x["failure_type"]=="POLICY_ACTION_REJECTION" for x in fam),"post_terminal_violations":sum(bool(x["post_terminal_env_step_count"] or x["post_terminal_provider_request_count"]) for x in fam),"failure_mechanisms":dict(Counter(str(x["failure_type"]) for x in fam if not x["terminal_success"]))}
    sets={family:{(p,c) for (ff,p,c),v in pair_success.items() if ff==family and v} for family in FAMILIES}
    comparisons={"world_only_vs_oc":len(sets[WORLD]-sets[OC]),"oc_only_vs_world":len(sets[OC]-sets[WORLD]),"world_oc_ties":48-len(sets[WORLD]-sets[OC])-len(sets[OC]-sets[WORLD]),"world_only_vs_blind":len(sets[WORLD]-sets[BLIND]),"blind_only_vs_world":len(sets[BLIND]-sets[WORLD])}
    checks={"cartesian_432_exact":len(actual)==432 and actual=={(family,p,c,r) for family in FAMILIES for p in PARENTS for c in range(8) for r in range(3)},"raw_manifests_exact":raw_exact,"identities_exact":identity_exact,"candidate_action_hashes_exact":action_exact,"runtime_and_reuse_exact":runtime_exact,"world_isolation_exact":isolation_exact,"all_pairs_stable":all(v==48 for v in stable_count.values()),"world_metrics_exact":metrics[WORLD]["stable_successful_pairs"]==25 and metrics[WORLD]["stable_rescue_geometries"]==6 and metrics[WORLD]["terminal_success_branches"]==75,"oc_metrics_exact":metrics[OC]["stable_successful_pairs"]==24 and metrics[OC]["stable_rescue_geometries"]==6 and metrics[OC]["terminal_success_branches"]==72,"blind_metrics_exact":metrics[BLIND]["stable_successful_pairs"]==10 and metrics[BLIND]["stable_rescue_geometries"]==4 and metrics[BLIND]["terminal_success_branches"]==30,"comparisons_exact":comparisons=={"world_only_vs_oc":8,"oc_only_vs_world":7,"world_oc_ties":33,"world_only_vs_blind":17,"blind_only_vs_world":2},"integrity_failures_zero":all(metrics[fam][key]==0 for fam in FAMILIES for key in ("infrastructure_failures","action_rejections","post_terminal_violations"))}
    result={"schema_version":"c3g_f6_r2_c2_world_independent_recomputation_v1","status":"F6_R2_C2_WORLD_INDEPENDENT_RECOMPUTATION_PASS" if all(checks.values()) else "F6_R2_C2_WORLD_INDEPENDENT_RECOMPUTATION_FAIL","created_at_utc":datetime.now(timezone.utc).isoformat(),"checks":checks,"passed_check_count":sum(checks.values()),"total_check_count":len(checks),"metrics":metrics,"comparisons":comparisons,"world_aggregate_final_values_read":0,"execution_boundary":{"world_rerun":0,"new_world_branches":0,"old_residual":0,"calibration":0,"locked_geometry":0,"critic":0,"selector":0,"generator_tuning":0}}
    result["recomputation_sha256"]=h(result);tmp.mkdir(parents=True);(tmp/"F6_R2_C2_WORLD_INDEPENDENT_RECOMPUTATION.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");(tmp/"F6_R2_C2_WORLD_INDEPENDENT_RECOMPUTATION.md").write_text(f"# World independent recomputation\n\nStatus: `{result['status']}`. Checks: {result['passed_check_count']}/{result['total_check_count']}. No aggregate final value was read.\n");files={p.name:f(p) for p in sorted(tmp.iterdir())};manifest={"schema_version":"c3g_f6_r2_c2_world_recomputation_manifest_v1","status":result["status"],"files_sha256":files};manifest["manifest_sha256"]=h(manifest);(tmp/"F6_R2_C2_WORLD_INDEPENDENT_RECOMPUTATION_MANIFEST.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n");tmp.replace(final);print(result["status"],result["passed_check_count"],result["total_check_count"])
    if not all(checks.values()):raise SystemExit(1)


if __name__=="__main__":main()
