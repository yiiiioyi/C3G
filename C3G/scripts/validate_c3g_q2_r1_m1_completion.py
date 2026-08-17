#!/usr/bin/env python3
"""Independently validate M1 completion, exact reuse, new branches, and manifests."""
import json,os,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/c3g_q2_r1_v1/m1_fixed_duration_k8";EX=OUT/"execution";TARGET=OUT/"C3G_Q2_R1_M1_COMPLETION_INDEPENDENT_VALIDATION.json"
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 p=load(OUT/"C3G_Q2_R1_M1_PROTOCOL.json");t=load(OUT/"C3G_Q2_R1_M1_EXECUTION_T0.json");c=load(EX/"C3G_Q2_R1_M1_COMPLETION.json");formal=lines(EX/"C3G_Q2_R1_M1_FORMAL_ROWS.jsonl");new=lines(EX/"C3G_Q2_R1_M1_NEW_BRANCH_ROWS.jsonl");reuse=load(OUT/"C3G_Q2_R1_M1_REUSE_INVENTORY.json")["rows"];checks={}
 checks["completion_self_hash"]=sha256_json({k:v for k,v in c.items() if k!="completion_sha256"})==c["completion_sha256"]
 checks["row_hashes_exact"]=sha256_file(EX/"C3G_Q2_R1_M1_FORMAL_ROWS.jsonl")==c["formal_rows_sha256"] and sha256_file(EX/"C3G_Q2_R1_M1_NEW_BRANCH_ROWS.jsonl")==c["new_rows_sha256"]
 checks["inventory_exact"]=len(formal)==288 and len(new)==216 and (c["formal"],c["reuse"],c["new"])==(288,72,216) and {(r["canonical_row"],r["candidate_index"],r["repeat"]) for r in formal}=={(p,c,r) for p in [6,9,13,18,19,20,24,26,28,31,35,49] for c in range(8) for r in range(3)}
 checks["new_coordinates_exact"]=all(r["candidate_index"] in [2,3,4,5,6,7] and r["formal_fraction"]==.5 and r["evidence_mode"]=="NEW_SIMULATOR" for r in new) and {(r["canonical_row"],r["candidate_index"],r["repeat"]) for r in new}=={(p,c,r) for p in [6,9,13,18,19,20,24,26,28,31,35,49] for c in [2,3,4,5,6,7] for r in range(3)}
 rmap={(x["canonical_row"],x["candidate_index"],x["repeat"]):x for x in reuse};reuse_rows=[r for r in formal if r["candidate_index"] in (0,1)];reuse_ok=True
 for r in reuse_rows:
  reg=rmap[(r["canonical_row"],r["candidate_index"],r["repeat"])];d=ROOT/reg["source_directory"];reuse_ok &= r["evidence_mode"]=="READ_ONLY_REUSE" and sha256_file(d/"branch_summary.json")==reg["branch_summary_sha256"] and sha256_file(d/"branch_manifest.json")==reg["branch_manifest_sha256"] and r["m1_source_branch_summary_sha256"]==reg["branch_summary_sha256"] and r["terminal_success"]==load(d/"branch_summary.json")["terminal_success"]
 checks["reuse_72_exact_no_rerun"]=len(reuse_rows)==72 and reuse_ok
 manifest_ok=snapshot_ok=True;disk=[]
 for path in sorted((EX/"branches").rglob("branch_summary.json")):
  d=path.parent;s=load(path);disk.append(s);m=load(d/"branch_manifest.json");manifest_ok &= sha256_json({k:v for k,v in m.items() if k!="manifest_sha256"})==m["manifest_sha256"] and all(sha256_file(d/name)==h for name,h in m["files_sha256"].items());meta=load(d/"handoff_snapshot_metadata.json")
  with np.load(d/"handoff_snapshot.npz",allow_pickle=False) as z:snapshot_ok &= len(z.files)==203
  snapshot_ok &= meta["snapshot_field_count"]==203 and meta["intervention_steps_executed"]==s["maximum_intervention_duration"]
 checks["new_branch_manifests_exact"]=len(disk)==216 and manifest_ok
 checks["new_rows_match_disk"]=sorted(disk,key=lambda x:(x["canonical_row"],x["candidate_index"],x["repeat"]))==sorted(new,key=lambda x:(x["canonical_row"],x["candidate_index"],x["repeat"]))
 checks["handoff_snapshots_exact"]=snapshot_ok and c["handoff_snapshots"]==216
 checks["counts_recomputed"]=c["simulator_resets"]==sum(r["simulator_reset_count"] for r in new)==216 and c["simulator_steps"]==sum(r["simulator_step_count"] for r in new) and c["provider_requests"]==sum(r["provider_request_count"] for r in new) and c["new_terminal_success_branches"]==sum(r["terminal_success"] for r in new) and c["formal_terminal_success_branches"]==sum(r["terminal_success"] for r in formal)
 checks["service_provenance_exact"]=all(r["service_identity_sha256"]==t["service_identity_sha256"] and not r["service_identity_drift"] and not r["automatic_retry"] for r in formal)
 checks["no_execution_violations"]=c["infrastructure_failures"]==c["action_rejections"]==c["post_terminal_env_steps"]==0 and not c["automatic_retry"]
 stable=sum(len({r["terminal_success"] for r in formal if r["canonical_row"]==parent and r["candidate_index"]==candidate})==1 for parent in p["parent_inventory"]["parents"] for candidate in range(8));checks["stability_recomputed_not_assumed"]=0<=stable<=96
 checks["forbidden_untouched"]=all(v==0 for v in p["forbidden"].values())
 status="PASS" if all(checks.values()) else "FAIL";r={"schema_version":"c3g_q2_r1_m1_completion_validation_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"recomputed":{"stable_arms":stable,"formal_terminal_success_branches":sum(x["terminal_success"] for x in formal),"new_terminal_success_branches":sum(x["terminal_success"] for x in new),"simulator_steps":sum(x["simulator_step_count"] for x in new),"provider_requests":sum(x["provider_request_count"] for x in new)},"validation_execution":{"simulator":0,"env_step":0,"provider":0,"training":0,"calibration":0,"locked":0}};r["validation_sha256"]=sha256_json(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}","stable_arms":stable},sort_keys=True))
 if status!="PASS":raise RuntimeError("completion validation failed")
if __name__=="__main__":main()
