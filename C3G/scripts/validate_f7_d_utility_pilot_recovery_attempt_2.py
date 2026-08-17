#!/usr/bin/env python3
"""Independent validation of dependency-closed F7-D recovery attempt-2."""
import hashlib,json,math,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_INDEPENDENT_VALIDATION.json";BLIND="MAGNITUDE_MATCHED_BLIND_K8";OC="OBJECT_CENTRIC_GEOMETRY_K8"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def reachable(pair):
 b=[r for r in pair if r["family_id"]==BLIND]
 return not b or (len(b)==1 and any(r["family_id"]==OC and r["candidate_index"]==b[0]["candidate_index"] for r in pair))
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 p=load(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_PROTOCOL.json");s=load(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json");m=lines(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_MAPPING.jsonl");old=load(OUT/"F7_D_PILOT_SELECTION.json");failure=load(OUT/"F7_D_PILOT_FAILURE_LOCK.json");groups={}
 for r in m:groups.setdefault((r["canonical_row"],r["family_id"],r["candidate_index"]),[]).append(r)
 checks={"protocol_hash":jh({k:v for k,v in p.items() if k!="protocol_sha256"})==p["protocol_sha256"],"selection_hash":jh(s["pairs"])==s["selection_sha256"] and s["pairs"]==p["selection_revision"]["pairs"],"failure_preserved":p["failure_scene"]["failure_lock_sha256"]==fh(OUT/"F7_D_PILOT_FAILURE_LOCK.json") and failure["completed_rows"]==0,"failure_counts":p["failure_scene"]["pre_step_simulator_resets"]==1 and p["failure_scene"]["env_steps"]==p["failure_scene"]["provider_requests"]==0,"parents_unchanged":p["unchanged"]["parents"]=={"failure":old["failure_parents"],"success":old["success_parents"]},"formal_unchanged":p["unchanged"]["formal"]==p["execution"]["formal"]==180 and p["unchanged"]["new"]==p["unchanged"]["snapshots"]==180,"pair_inventory":len(s["pairs"])==12 and all(r["candidate_outcome_fields_read"]==0 for r in s["pairs"]),"dependency_closed":all(reachable(s["pairs"][i:i+2]) for i in range(0,12,2)),"failed_branch_not_reselected":not any(r["canonical_row"]==31 and r["family_id"]==BLIND and r["candidate_index"]==1 for r in s["pairs"]),"mapping_inventory":len(m)==60 and len(groups)==12 and all(sorted(r["handoff_fraction"] for r in rows)==[.1,.25,.5,.75,1.] for rows in groups.values()),"mapping_hashes":all(r["maximum_intervention_duration"]==max(1,math.ceil(r["full_duration_steps"]*r["handoff_fraction"])) and jh({k:v for k,v in r.items() if k!="coordinate_sha256"})==r["coordinate_sha256"] for r in m),"no_recovery_execution":not (OUT/"recovery_attempt_2").exists(),"automatic_retry_zero":not p["execution"]["automatic_retry"] and p["execution"]["failed_attempt_branch_rerun"]==0}
 v={"schema_version":"c3g_f7_d_recovery_attempt_2_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError([k for k,v in checks.items() if not v])
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","formal":180,"prior_reset":1},sort_keys=True))
if __name__=="__main__":main()
