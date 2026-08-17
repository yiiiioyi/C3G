#!/usr/bin/env python3
"""Freeze M4 evidence, all 26 parents, exact reuse, workload, gates and routes."""
import hashlib,json,math,os,sys,tempfile
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/"outputs/c3g_q2_r1_v1";OUT=BASE/"m4_final_v1_discovery_dataset";sys.path.insert(0,str(ROOT))
from c3g.experiments.f6_r2_protocol import build_mapping
from c3g.utils.hashing import sha256_file,sha256_json
F6R1=ROOT/"outputs/f6_r1_task5_geometry_expansion";M1=BASE/"m1_fixed_duration_k8";M2=BASE/"m2_base_anchored_selector_feasibility";M3=BASE/"m3_generator_v2_pilot"
FAMILY="OBJECT_CENTRIC_GEOMETRY_K8";EXPECTED_ID="ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def main():
 if OUT.exists():raise RuntimeError("M4 output exists")
 routes={n:load(p) for n,p in {"m1":M1/"C3G_Q2_R1_M1_ROUTE.json","m2":M2/"C3G_Q2_R1_M2_ROUTE.json","m3":M3/"C3G_Q2_R1_M3_ROUTE.json"}.items()}
 if routes["m1"]["status"]!="M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN" or routes["m2"]["status"]!="M2_SELECTOR_FEASIBILITY_NEGATIVE_M3_AUTHORIZED_NOT_RUN" or routes["m3"]["status"]!="M3_V2_NONINFERIOR_NO_GAIN_V1_RETAINED_M4_AUTHORIZED_NOT_RUN" or routes["m3"]["winner_for_m4"]!="V1":raise RuntimeError("M1/M2/M3 authority invalid")
 split=load(F6R1/"preregistered_split.json");parents=list(split["rows"]["discovery"])
 states={int(x["canonical_row"]):x for x in load(F6R1/"base_screen_state_summary.json")["states"]}
 geom={int(x["canonical_row"]):x for x in lines(F6R1/"geometry_fingerprint_rows.jsonl")}
 inv=[]
 for r in parents:
  b=lines(F6R1/f"base_branches/row-{r:02d}/repeat-0/decision_boundaries.jsonl")[0];s=states[r];g=geom[r]
  side="BASE_SUCCESS" if s["status"]=="STABLE_SUCCESS_3_OF_3" else "BASE_FAILURE"
  inv.append({"canonical_row":r,"parent_id":f"task5-row-{r:02d}-decision-000","parent_decision_index":0,"parent_environment_timestep":10,
   "parent_remaining_horizon":390,"parent_state_closure_sha256":b["state_closure_hash"],"parent_observation_sha256":b["observation_hash"],
   "geometry_bin":s["geometry_bin"],"geometry_fingerprint":s["geometry_fingerprint"],"split":"discovery","base_side":side,
   "base_status":s["status"],"base_failure_mechanism":s["failure_mechanism"],"candidate_outcome_fields_read":0,
   "geometry_scalar_features":{"initial_eef_to_bowl_distance_m":g["initial_eef_to_bowl_distance_m"],"minimum_workspace_margin_m":g["minimum_workspace_margin_m"],"source_target_xy_distance_m":g["source_target_xy_distance_m"]},
   "privileged_relational_features":g["canonical_rounded_representation"]})
 if len(inv)!=26 or sum(x["base_side"]=="BASE_FAILURE" for x in inv)!=13:raise RuntimeError("26-parent balance drift")
 full=[x for x in build_mapping(ROOT,inv) if x["family_id"]==FAMILY];mapping=[]
 for x in full:
  y=dict(x);duration=int(y["maximum_intervention_duration"]);y["source_full_coordinate_sha256"]=y.pop("coordinate_sha256")
  y["formal_fraction"]=.5;y["full_duration_steps"]=duration;y["maximum_intervention_duration"]=0 if int(y["candidate_index"])==0 else math.ceil(duration*.5)
  y["descriptor_sha256"]=sha256_json(y["descriptor"]);y["m4_coordinate_sha256"]=sha256_json(y);mapping.append(y)
 mapping.sort(key=lambda x:(int(x["canonical_row"]),int(x["candidate_index"])))
 if len(mapping)!=208:raise RuntimeError("mapping drift")
 mapby={(int(x["canonical_row"]),int(x["candidate_index"])):x for x in mapping}
 m1work={(int(x["canonical_row"]),int(x["candidate_index"])):x for x in lines(M1/"C3G_Q2_R1_M1_WORKLOAD.jsonl")}
 for key,x in m1work.items():
  y=mapby[key]
  if x["descriptor_sha256"]!=y["descriptor_sha256"] or x["maximum_intervention_duration"]!=y["maximum_intervention_duration"]:raise RuntimeError(f"M1 reuse mapping drift {key}")
 formal_rel="outputs/c3g_q2_r1_v1/m1_fixed_duration_k8/recovery_attempt_2/execution/C3G_Q2_R1_M1_FORMAL_ROWS.jsonl";m1rows=lines(ROOT/formal_rel)
 m1parents=set(r for r,_ in m1work);accepted=[]
 for i,row in enumerate(m1rows):
  r,c,q=int(row["canonical_row"]),int(row["candidate_index"]),int(row["repeat"]);source=row.get("m1_source_directory")
  if not source:
   choices=[M1/f"execution/branches/oc/row-{r:02d}/candidate-{c:02d}/repeat-{q}",M1/f"recovery_attempt_2/execution/branches/oc/row-{r:02d}/candidate-{c:02d}/repeat-{q}"]
   hit=[p for p in choices if p.is_dir()]
   if len(hit)!=1:raise RuntimeError(f"M1 branch source ambiguity {(r,c,q)}")
   source=str(hit[0].relative_to(ROOT))
  d=ROOT/source
  checkpoint="NOT_APPLICABLE_BASE" if c==0 else "AVAILABLE_025" if (d/"intervention_checkpoint_025.npz").is_file() else "UNAVAILABLE_HISTORICAL_EXACT_REUSE_NO_RERUN"
  accepted.append({"canonical_row":r,"candidate_index":c,"repeat":q,"source_kind":"M1_FORMAL","source_formal_rows_file":formal_rel,"source_formal_row_index":i,
   "source_directory":source,"branch_summary_sha256":sha256_file(d/"branch_summary.json"),"branch_manifest_sha256":sha256_file(d/"branch_manifest.json"),"quarter_checkpoint_status":checkpoint})
 for r in parents:
  if r in m1parents:continue
  for q in range(3):
   d=F6R1/f"base_branches/row-{r:02d}/repeat-{q}";s=load(d/"branch_summary.json")
   if bool(s["terminal_success"])!=(states[r]["status"]=="STABLE_SUCCESS_3_OF_3") or s["service_identity_sha256"]!=EXPECTED_ID:raise RuntimeError("Base reuse identity drift")
   accepted.append({"canonical_row":r,"candidate_index":0,"repeat":q,"source_kind":"F6_R1_BASE","source_directory":str(d.relative_to(ROOT)),
    "branch_summary_sha256":sha256_file(d/"branch_summary.json"),"branch_manifest_sha256":sha256_file(d/"branch_manifest.json"),"quarter_checkpoint_status":"NOT_APPLICABLE_BASE"})
 if len(accepted)!=330 or len({(x["canonical_row"],x["candidate_index"],x["repeat"]) for x in accepted})!=330:raise RuntimeError("reuse count drift")
 accepted_keys={(x["canonical_row"],x["candidate_index"],x["repeat"]) for x in accepted};work=[]
 for r in parents:
  for c in range(8):
   for q in range(3):
    if (r,c,q) not in accepted_keys:work.append({"schema_version":"c3g_q2_r1_m4_workload_v1","canonical_row":r,"candidate_index":c,"repeat":q,"m4_coordinate_sha256":mapby[(r,c)]["m4_coordinate_sha256"]})
 if len(work)!=294:raise RuntimeError("new count drift")
 # Search all historical branch summaries for relevant coordinates; accepted sources are excluded.
 accepted_paths={str((ROOT/x["source_directory"]/"branch_summary.json").resolve()) for x in accepted};reasons=Counter();considered=0;exact_duplicates=0
 parentby={x["canonical_row"]:x for x in inv}
 for path in ROOT.joinpath("outputs").rglob("branch_summary.json"):
  try:s=load(path);r=int(s.get("canonical_row",-1));c=int(s.get("candidate_index",-1));q=int(s.get("repeat",s.get("repeat_index",-1)))
  except:continue
  if r not in parentby or c not in range(8) or q not in range(3) or str(path.resolve()) in accepted_paths:continue
  considered+=1;target=mapby[(r,c)];reason=None
  if s.get("family_id") not in (None,FAMILY):reason="GENERATOR_OR_FAMILY_MISMATCH"
  elif s.get("parent_state_closure_sha256") not in (None,parentby[r]["parent_state_closure_sha256"]):reason="PARENT_SNAPSHOT_MISMATCH"
  elif s.get("maximum_intervention_duration") not in (None,target["maximum_intervention_duration"]):reason="FRACTION_OR_DURATION_MISMATCH"
  elif s.get("service_identity_sha256") not in (None,EXPECTED_ID):reason="POLICY_IDENTITY_MISMATCH"
  elif c>0 and s.get("mapping_coordinate_sha256") not in (None,target["m4_coordinate_sha256"],m1work.get((r,c),{}).get("m1_coordinate_sha256")):reason="MAPPING_IDENTITY_MISMATCH"
  elif not all(k in s for k in ("terminal_success","service_identity_sha256")):reason="INSUFFICIENT_IDENTITY_FIELDS"
  else:exact_duplicates+=1;continue
  reasons[reason]+=1
 freeze=load(ROOT/"outputs/f7_generator_v1_label_preflight_v1/F7_A_GENERATOR_V1_FREEZE.json")
 impl=["scripts/run_c3g_q2_r1_m4.py","scripts/validate_c3g_q2_r1_m4_protocol.py","scripts/validate_and_publish_c3g_q2_r1_m4.py","c3g/experiments/f6_r2_execution.py"]
 evidence_files={"m1_route":M1/"C3G_Q2_R1_M1_ROUTE.json","m1_manifest":M1/"C3G_Q2_R1_M1_PUBLICATION_MANIFEST.json","m1_validation":M1/"C3G_Q2_R1_M1_PUBLICATION_INDEPENDENT_VALIDATION.json","m1_audit":M1/"C3G_Q2_R1_M1_POST_PUBLICATION_AUDIT.json",
 "m2_route":M2/"C3G_Q2_R1_M2_ROUTE.json","m2_validation":M2/"C3G_Q2_R1_M2_INDEPENDENT_VALIDATION.json","m2_audit":M2/"C3G_Q2_R1_M2_POST_PUBLICATION_AUDIT.json",
 "m3_route":M3/"C3G_Q2_R1_M3_ROUTE.json","m3_manifest":M3/"C3G_Q2_R1_M3_PUBLICATION_MANIFEST.json","m3_validation":M3/"C3G_Q2_R1_M3_INDEPENDENT_VALIDATION.json","m3_audit":M3/"C3G_Q2_R1_M3_POST_PUBLICATION_AUDIT.json",
 "generator_v1_freeze":ROOT/"outputs/f7_generator_v1_label_preflight_v1/F7_A_GENERATOR_V1_FREEZE.json","f6_r1_split":F6R1/"preregistered_split.json","f6_r1_base_state":F6R1/"base_screen_state_summary.json"}
 protocol={"schema_version":"c3g_q2_r1_m4_protocol_v1","status":"C3G_Q2_R1_M4_PREREGISTERED_NOT_RUN","material_passport":{"experiment_id":"C3G-Q2-R1-M4","sample_unit":"parent-candidate cell with 3 deterministic repeats","outcome_blind_freeze":True},
 "evidence_lock":{"m1_route":routes["m1"]["status"],"m2_route":routes["m2"]["status"],"m3_route":routes["m3"]["status"],"m3_v2_disposition":"NONINFERIOR_NO_GAIN_PERMANENTLY_RECORDED","files_sha256":{k:sha256_file(v) for k,v in evidence_files.items()}},
 "generator_freeze":{"winner":"GENERATOR_V1","family_id":FAMILY,"mutation":False,"freeze_sha256":sha256_file(evidence_files["generator_v1_freeze"]),"anchor_bank_tree_sha256":freeze["generator_v1"]["anchor_bank_snapshot"]["tree_sha256"],"k":8,"fraction":.5,"repeats":3},
 "parent_inventory":{"parents":parents,"base_failure":[x["canonical_row"] for x in inv if x["base_side"]=="BASE_FAILURE"],"base_success":[x["canonical_row"] for x in inv if x["base_side"]=="BASE_SUCCESS"],"selection":"complete preregistered F6-R1 Discovery split; candidate outcomes not used"},
 "execution":{"formal_branches":624,"reuse_branches":330,"new_branches":294,"formal_cells":208,"handoff":"frozen pi0.5 after ceil(V1 full duration * 0.50)","dynamic_handoff":False,"automatic_retry":False},
 "checkpoint_policy":{"checkpoint_fraction":.25,"new_intervention_branches_capture_025":True,"historical_exact_reuse_without_025_is_not_rerun":True,"base_checkpoint":"NOT_APPLICABLE","available_historical_intervention_025":sum(x["quarter_checkpoint_status"]=="AVAILABLE_025" for x in accepted),"unavailable_historical_intervention_025":sum(x["quarter_checkpoint_status"].startswith("UNAVAILABLE") for x in accepted)},
 "stability":"exactly 3 repeats with identical terminal outcomes; otherwise UNSTABLE, no majority-vote replacement",
 "opportunity_gate":{"minimum_rescueable_failure_parents":8,"minimum_parent_specific_alternative_parents":3,"minimum_candidate_dependent_failure_parents":5},
 "universal_fixed_rule_gate":"one non-Base candidate stably rescues every rescueable Base-failure parent, has zero stable Harm across all Base-success parents, and equals Oracle@8 failure-parent coverage",
 "selector_identifiability":{"folds":"26-fold LOPO grouped by canonical_row","estimator":"LogisticRegression C=1 l2 liblinear class_weight=balanced max_iter=1000 random_state=20260723; no search","feature_sets":["candidate_only","parent_observable","privileged_relational"],"positive_gate":"best relational feature set pairwise accuracy >= candidate-only + 0.05, top1 Rescue coverage is noninferior, and gains are supported by >=2 held-out parents","formal_model":False},
 "route_precedence":["M4_DATASET_UNSTABLE_OR_INCOMPLETE","M4_UNIVERSAL_FIXED_RULE_DOMINATES","M4_DISCOVERY_DATASET_READY_SELECTOR_RETRY_AUTHORIZED","M4_OPPORTUNITY_INSUFFICIENT_GENERATOR_ROUTE"],
 "route_rules":{"M4_DATASET_UNSTABLE_OR_INCOMPLETE":"any inventory/identity/hash failure or any unstable cell","M4_UNIVERSAL_FIXED_RULE_DOMINATES":"complete stable dataset and universal fixed-rule gate passes","M4_DISCOVERY_DATASET_READY_SELECTOR_RETRY_AUTHORIZED":"complete stable dataset, opportunity gate and selector identifiability gate pass","M4_OPPORTUNITY_INSUFFICIENT_GENERATOR_ROUTE":"complete stable fallback"},
 "claim_boundary":"26 frozen Discovery parents on one simulation task. No Calibration, Locked, visual model, formal Critic/Selector, generalization or causal claim.",
 "implementation_sha256":{x:sha256_file(ROOT/x) for x in impl},"forbidden":{"calibration":0,"locked":0,"formal_critic":0,"formal_selector":0,"visual_model":0,"generator_v1_mutation":0,"generator_v2_mutation":0,"fraction_mutation":0,"dynamic_handoff":0,"automatic_retry":0}}
 protocol["protocol_sha256"]=sha256_json(protocol)
 inventory={"schema_version":"c3g_q2_r1_m4_parent_inventory_v1","status":"M4_26_DISCOVERY_PARENTS_FROZEN","parent_count":26,"base_failure_count":13,"base_success_count":13,"rows":inv};inventory["inventory_sha256"]=sha256_json(inventory)
 audit={"schema_version":"c3g_q2_r1_m4_reuse_audit_v1","status":"M4_REUSE_AUDIT_FROZEN","formal_branches":624,"accepted_reuse_branches":330,"new_branches":294,"historical_summaries_considered":considered,"rejected_reuse_branches":sum(reasons.values()),"exact_duplicate_evidence_not_selected":exact_duplicates,"rejection_reasons":dict(sorted(reasons.items())),"accepted_rows":accepted};audit["reuse_audit_sha256"]=sha256_json(audit)
 stage=Path(tempfile.mkdtemp(prefix=".c3g_q2_m4.",dir=OUT.parent));(stage/"C3G_Q2_R1_M4_PROTOCOL.json").write_text(json.dumps(protocol,indent=2,sort_keys=True)+"\n");(stage/"C3G_Q2_R1_M4_PARENT_INVENTORY.json").write_text(json.dumps(inventory,indent=2,sort_keys=True)+"\n");(stage/"C3G_Q2_R1_M4_REUSE_AUDIT.json").write_text(json.dumps(audit,indent=2,sort_keys=True)+"\n");(stage/"C3G_Q2_R1_M4_MAPPING.jsonl").write_bytes(b"".join(canon(x)+b"\n" for x in mapping));(stage/"C3G_Q2_R1_M4_NEW_WORKLOAD.jsonl").write_bytes(b"".join(canon(x)+b"\n" for x in work));os.replace(stage,OUT)
 print(json.dumps({"status":protocol["status"],"parents":26,"failure":13,"success":13,"formal":624,"reuse":330,"new":294,"rejected":audit["rejected_reuse_branches"],"duplicates":exact_duplicates},sort_keys=True))
if __name__=="__main__":main()
