#!/usr/bin/env python3
"""Independent validation of the atomically published 18-branch F7-E execution."""
import hashlib,json,os,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));OUT=ROOT/"outputs/f7_e_fixed_duration_rule_v1";EX=OUT/"execution";TARGET=OUT/"F7_E_COMPLETION_INDEPENDENT_VALIDATION.json"
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 p=load(OUT/"F7_E_PROTOCOL.json");t=load(OUT/"F7_E_EXECUTION_T0.json");c=load(EX/"F7_E_COMPLETION.json");rows=lines(EX/"F7_E_BRANCH_ROWS.jsonl");lock=load(OUT/"F7_E_LAUNCHER_EXIT1_LOCK.json")
 checks={}
 checks["completion_self_hash"]=sha256_json({k:v for k,v in c.items() if k!="completion_sha256"})==c["completion_sha256"]
 checks["rows_hash_exact"]=sha256_file(EX/"F7_E_BRANCH_ROWS.jsonl")==c["branch_rows_sha256"]
 checks["formal_inventory_exact"]=len(rows)==18 and c["formal"]==c["new"]==18 and c["reuse"]==0
 expected={(r,repeat) for r in [13,18,19,20,24,28] for repeat in range(3)}
 checks["coordinates_exact"]={(int(r["canonical_row"]),int(r["repeat"])) for r in rows}==expected and all(r["family_id"]=="OBJECT_CENTRIC_GEOMETRY_K8" and r["candidate_index"]==1 and r["fixed_fraction"]==.5 and r["maximum_intervention_duration"]==46 for r in rows)
 checks["service_and_provenance_exact"]=all(r["service_identity_sha256"]==t["service_identity_sha256"] and not r["service_identity_drift"] and not r["automatic_retry"] and not r["candidate_outcome_inspection_for_mapping"] for r in rows)
 checks["counts_recomputed"]=c["simulator_resets"]==sum(r["simulator_reset_count"] for r in rows)==18 and c["simulator_steps"]==sum(r["simulator_step_count"] for r in rows) and c["provider_requests"]==sum(r["provider_request_count"] for r in rows) and c["terminal_success_branches"]==sum(r["terminal_success"] for r in rows)==15
 checks["no_execution_violations"]=c["infrastructure_failures"]==c["action_rejections"]==c["post_terminal_env_steps"]==0 and not c["automatic_retry"]
 manifest_ok=True;snapshot_ok=True;checkpoint_ok=True;disk_rows=[]
 for path in sorted((EX/"branches").rglob("branch_summary.json")):
  d=path.parent;summary=load(path);disk_rows.append(summary);manifest=load(d/"branch_manifest.json")
  manifest_ok &= sha256_json({k:v for k,v in manifest.items() if k!="manifest_sha256"})==manifest["manifest_sha256"] and all(sha256_file(d/name)==h for name,h in manifest["files_sha256"].items())
  hm=load(d/"handoff_snapshot_metadata.json");em=load(d/"intervention_checkpoint_025_metadata.json")
  with np.load(d/"handoff_snapshot.npz",allow_pickle=False) as z:snapshot_ok &= len(z.files)==203
  with np.load(d/"intervention_checkpoint_025.npz",allow_pickle=False) as z:checkpoint_ok &= len(z.files)==203
  snapshot_ok &= hm["snapshot_field_count"]==203 and hm["intervention_steps_executed"]==46
  checkpoint_ok &= em["snapshot_field_count"]==203 and em["checkpoint_intervention_step"]==23 and em["environment_timestep"]==33
 checks["branch_manifests_exact"]=len(disk_rows)==18 and manifest_ok
 checks["branch_rows_match_disk"]=sorted(disk_rows,key=lambda x:(x["canonical_row"],x["repeat"]))==sorted(rows,key=lambda x:(x["canonical_row"],x["repeat"]))
 checks["handoff_snapshots_exact"]=snapshot_ok and c["handoff_snapshots"]==18
 checks["early_checkpoints_exact"]=checkpoint_ok and c["early_checkpoints"]==18
 groups={row:[r["terminal_success"] for r in rows if r["canonical_row"]==row] for row in [13,18,19,20,24,28]}
 checks["repeat_stability_exact"]=all(len(v)==3 and len(set(v))==1 for v in groups.values()) and groups=={13:[True]*3,18:[True]*3,19:[False]*3,20:[True]*3,24:[True]*3,28:[True]*3}
 checks["launcher_scene_preserved_no_rerun"]=lock["launcher_exit_code"]==1 and lock["completed_formal"]==18 and not lock["automatic_retry"] and not lock["rerun_authorized"] and lock["completion_sha256"]==sha256_file(EX/"F7_E_COMPLETION.json")
 checks["forbidden_untouched"]=all(v==0 for k,v in p["forbidden"].items() if k not in {"automatic_retry"})
 status="PASS" if all(checks.values()) else "FAIL";result={"schema_version":"c3g_f7_e_completion_validation_v1","status":status,"checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"recomputed":{"terminal_success_branches":sum(r["terminal_success"] for r in rows),"simulator_steps":sum(r["simulator_step_count"] for r in rows),"provider_requests":sum(r["provider_request_count"] for r in rows),"parent_outcomes":{str(k):v for k,v in groups.items()}},"acceptance":"F7_E_SCIENTIFIC_COMPLETION_ACCEPTED_NO_RERUN" if status=="PASS" else "FAIL_CLOSED"};result["validation_sha256"]=sha256_json(result);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":status,"checks":f"{sum(checks.values())}/{len(checks)}","acceptance":result["acceptance"]},sort_keys=True))
 if status!="PASS":raise RuntimeError("completion validation failed")
if __name__=="__main__":main()
