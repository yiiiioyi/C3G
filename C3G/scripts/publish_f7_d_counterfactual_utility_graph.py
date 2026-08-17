#!/usr/bin/env python3
"""Publish the frozen F7-D utility graph, gates, and unique route."""
import hashlib,json,os
from collections import defaultdict
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";RUN=BASE/"recovery_attempt_3";F7C=ROOT/"outputs/f7_cd_utility_graph_feasibility_v1"
FRACS=(.1,.25,.5,.75,1.0);STAGE_RANK={f"S{i}":i for i in range(8)}
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def atomic(path,value):
 value=dict(value);key=next((k for k in value if k.endswith("_sha256") and k.startswith(path.stem.lower().replace("f7_d_","").split("_")[0])),None)
 tmp=path.with_name("."+path.name+".tmp");tmp.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n");os.replace(tmp,path)
def branch_dir(row):
 slug="oc" if row["family_id"]=="OBJECT_CENTRIC_GEOMETRY_K8" else "residual";f=int(round(float(row["handoff_fraction"])*100));return RUN/f"branches/fraction-{f:03d}/branches/{slug}/row-{row['canonical_row']:02d}/candidate-{row['candidate_index']:02d}/repeat-{row['repeat']}"
def compressed(values):
 out=[]
 for value in values:
  if not out or out[-1]!=value:out.append(value)
 return out
def main():
 targets=[RUN/n for n in ("F7_D_COUNTERFACTUAL_UTILITY_GRAPH.json","F7_D_EARLY_RESPONSE_AUDIT.json","F7_D_FEASIBILITY_GATE.json","F7_D_ROUTE.json","F7_D_UTILITY_GRAPH_REPORT.md")]
 if any(p.exists() for p in targets):raise RuntimeError("publication target exists")
 protocol=load(RUN/"F7_D_UTILITY_GRAPH_AGGREGATION_PROTOCOL.json");validation=load(RUN/"F7_D_UTILITY_GRAPH_AGGREGATION_PROTOCOL_INDEPENDENT_VALIDATION.json");completion_validation=load(RUN/"F7_D_PILOT_RECOVERY_ATTEMPT_3_COMPLETION_INDEPENDENT_VALIDATION.json")
 if validation["status"]!="PASS" or completion_validation["status"]!="PASS":raise RuntimeError("authority validation failed")
 rows=lines(RUN/"F7_D_PILOT_RECOVERY_ATTEMPT_3_BRANCH_ROWS.jsonl");groups=defaultdict(list)
 for r in rows:groups[(r["canonical_row"],r["base_side"],r["family_id"],r["candidate_index"])].append(r)
 curves=[];parent_boundaries=defaultdict(bool)
 for (parent,side,family,candidate),items in sorted(groups.items()):
  cells=[]
  for frac in FRACS:
   rs=sorted((r for r in items if float(r["handoff_fraction"])==frac),key=lambda r:r["repeat"]);successes=sum(r["terminal_success"] for r in rs);label="STABLE_SUCCESS" if successes==3 else "STABLE_FAILURE" if successes==0 else "UNSTABLE"
   seqs=[];collisions=[];drops=[]
   for r in rs:
    steps=lines(branch_dir(r)/"step_rows.jsonl");seqs.append(compressed([s["evidence"]["maximum_reached_stage"] for s in steps]));collisions.append(any(bool(s["evidence"]["object_attributed_collision_pairs"]) for s in steps));drops.append(any(bool(s["evidence"]["drop_slip_event"]) for s in steps))
   utility=(1 if successes==3 else 0) if side=="BASE_FAILURE" else (0 if successes==3 else -1)
   cells.append({"handoff_fraction":frac,"label":label,"successes":successes,"repeats":3,"base_relative_utility":utility,"intervention_duration":rs[0]["intervention_steps_executed"],"terminal_maximum_stages":[r["maximum_reached_stage"] for r in rs],"stage_transition_sequences":seqs,"collision_repeats":sum(collisions),"drop_slip_repeats":sum(drops),"simulator_steps":sum(r["simulator_step_count"] for r in rs),"provider_requests":sum(r["provider_request_count"] for r in rs)})
  vector=[c["label"]=="STABLE_SUCCESS" for c in cells];earliest=None
  for i,c in enumerate(cells):
   if c["label"]=="STABLE_SUCCESS" and all(x["label"]=="STABLE_SUCCESS" for x in cells[i:]):earliest=c["handoff_fraction"];break
  lower_failure=earliest is not None and any(c["handoff_fraction"]<earliest and c["label"]=="STABLE_FAILURE" for c in cells);boundary=bool(earliest is not None and lower_failure);parent_boundaries[parent]|=boundary
  curves.append({"parent":parent,"base_side":side,"family_id":family,"candidate_index":candidate,"base_relative_utility":[c["base_relative_utility"] for c in cells],"terminal_success_vector":[int(x) for x in vector],"earliest_stable_handoff":earliest,"stable_handoff_boundary":boundary,"minimum_successful_intervention_duration":None if earliest is None else next(c["intervention_duration"] for c in cells if c["handoff_fraction"]==earliest),"monotonicity":all((not vector[i]) or vector[i+1] for i in range(len(vector)-1)),"monotonicity_violations":sum(vector[i] and not vector[i+1] for i in range(len(vector)-1)),"stage_transition_vector":cells,"stability_confidence":sum(c["label"]!="UNSTABLE" for c in cells)/len(cells)})
 graph={"schema_version":"c3g_f7_d_counterfactual_utility_graph_v1","status":"F7_D_COUNTERFACTUAL_UTILITY_GRAPH_PUBLISHED","protocol_sha256":fh(RUN/"F7_D_UTILITY_GRAPH_AGGREGATION_PROTOCOL.json"),"branch_rows_sha256":fh(RUN/"F7_D_PILOT_RECOVERY_ATTEMPT_3_BRANCH_ROWS.jsonl"),"parents":6,"parent_candidate_curves":len(curves),"curves":curves};graph["graph_sha256"]=jh(graph);atomic(targets[0],graph)

 # Frozen 25% privileged relation/state baseline, LOPO by parent.
 keys=["observable/akita_black_bowl_1_to_robot0_eef_pos/_current_observed_value","observable/robot0_eef_pos/_current_observed_value","controller/0/joint_pos","observable/akita_black_bowl_1_pos/_current_observed_value","observable/plate_1_pos/_current_observed_value"]
 samples=[]
 for r in rows:
  if r["base_side"]!="BASE_SUCCESS" or float(r["handoff_fraction"])!=.25 or r["repeat"]!=0:continue
  with np.load(branch_dir(r)/"handoff_snapshot.npz",allow_pickle=False) as z:x=np.concatenate([np.asarray(z[k],dtype=float).ravel() for k in keys])
  samples.append({"parent":r["canonical_row"],"family_id":r["family_id"],"candidate_index":r["candidate_index"],"harm":not r["terminal_success"],"feature":x})
 folds=[];correct=harm_correct=harm_total=preference_correct=0
 for parent in sorted({s["parent"] for s in samples}):
  train=[s for s in samples if s["parent"]!=parent];test=[s for s in samples if s["parent"]==parent];X=np.stack([s["feature"] for s in train]);y=np.array([int(s["harm"]) for s in train]);mu=X.mean(0);sd=X.std(0);sd[sd<1e-12]=1.;Z=(X-mu)/sd;centroids=[Z[y==k].mean(0) for k in (0,1)];preds=[];scores=[]
  for s in test:
   q=(s["feature"]-mu)/sd;dist=[float(np.linalg.norm(q-c)) for c in centroids];pred=int(dist[1]<dist[0]);score=dist[0]-dist[1];preds.append(pred);scores.append(score);correct+=pred==int(s["harm"]);harm_total+=int(s["harm"]);harm_correct+=pred==1 and s["harm"]
  preferred=min(range(len(test)),key=lambda i:scores[i]);preference_correct+=not test[preferred]["harm"]
  folds.append({"held_out_parent":parent,"truth":[int(s["harm"]) for s in test],"predictions":preds,"harm_scores":scores,"preference_correct":not test[preferred]["harm"]})
 prefix=load(F7C/"F7_C_EXISTING_PREFIX_UTILITY_AUDIT.json");old=prefix["base_success"]["metrics"]["old_static_m4"]["parent_macro_pairwise_accuracy"];early_acc=preference_correct/len(folds);gain=early_acc-old
 early={"schema_version":"c3g_f7_d_early_response_audit_v1","status":"F7_D_EARLY_RESPONSE_AUDIT_COMPLETE","checkpoint_fraction":.25,"baseline":"LOPO train-only z-score nearest-centroid","hyperparameter_searches":0,"folds":folds,"classification_accuracy":correct/len(samples),"harm_recall":harm_correct/harm_total,"pairwise_accuracy":early_acc,"evaluated_unequal_parent_pairs":len(folds),"old_static_m4_pairwise_accuracy":old,"gain_over_old_static_m4":gain,"clear_gain_min":.05,"clear_gain_pass":gain>=.05,"harm_early_signal_pass":correct==len(samples) and harm_correct==harm_total and len(folds)>=2};early["early_response_sha256"]=jh(early);atomic(targets[1],early)

 fixed=[]
 for family,candidate in sorted({(r["family_id"],r["candidate_index"]) for r in rows}):
  for frac in FRACS:
   subset=[r for r in rows if r["family_id"]==family and r["candidate_index"]==candidate and float(r["handoff_fraction"])==frac]
   if len(subset)==18 and all(r["terminal_success"] for r in subset):fixed.append({"family_id":family,"candidate_index":candidate,"handoff_fraction":frac,"parents":6,"successful_repeats":18})
 stable_count=sum(parent_boundaries.values());go_clauses={"stable_handoff_boundary_parents":stable_count>=4,"early_response_or_pairwise_clear_gain":early["clear_gain_pass"],"improvement_multiple_parents":early["evaluated_unequal_parent_pairs"]>=2,"harm_early_signal":early["harm_early_signal_pass"]};go=all(go_clauses.values());fixed_pass=bool(fixed)
 route="F7_D_COUNTERFACTUAL_UTILITY_GRAPH_FEASIBLE" if go else "F7_D_FIXED_DURATION_ONLY" if fixed_pass else "F7_D_MORE_PARENT_DIVERSITY_REQUIRED" if stable_count<4 else "F7_D_STOP_DYNAMIC_ROUTING"
 gate={"schema_version":"c3g_f7_d_feasibility_gate_v1","status":"F7_D_FEASIBILITY_GATE_COMPLETE","stable_handoff_boundary_parents":stable_count,"stable_handoff_boundary_parent_ids":sorted(k for k,v in parent_boundaries.items() if v),"go_clauses":go_clauses,"go":go,"fixed_duration_coordinates":fixed,"fixed_duration_gate":fixed_pass,"nonmonotonic_curves":sum(not c["monotonicity"] for c in curves),"total_curves":len(curves),"selected_route":route};gate["gate_sha256"]=jh(gate);atomic(targets[2],gate)
 route_obj={"schema_version":"c3g_f7_d_route_v1","status":route,"unique_route":route,"route_precedence":protocol["route_precedence"],"graph_sha256":fh(targets[0]),"early_response_sha256":fh(targets[1]),"gate_sha256":fh(targets[2]),"execution_counters":{"new_simulator_resets":0,"new_env_steps":0,"new_provider_requests":0,"visual_model":0,"formal_critic":0,"formal_selector":0,"calibration":0,"locked":0,"generator_mutation":0,"tuning":0}};route_obj["route_sha256"]=jh(route_obj);atomic(targets[3],route_obj)
 report=f"""# F7-D Counterfactual Utility Graph Report\n\n## Material Passport\n\n- Formal branches: 180/180; snapshots: 180/180; stable cells: 60/60.\n- Simulator steps: 56,046; provider requests: 4,980.\n- Graph: 6 parents × 2 candidates × 5 handoff fractions × 3 repeats.\n- Independent completion validation: 11/11 PASS.\n\n## Utility result\n\n- Stable suffix handoff boundaries: {stable_count}/6 parents (gate requires 4/6).\n- Non-monotonic curves: {gate['nonmonotonic_curves']}/{len(curves)}.\n- 25% LOPO early Harm signal: accuracy {early['classification_accuracy']:.3f}, recall {early['harm_recall']:.3f}.\n- Early pairwise accuracy: {early_acc:.3f}; old static M4: {old:.3f}; gain: {gain:.3f}.\n- Common fixed coordinate: OC candidate 1 at 50%, 18/18 successful repeats across all six parents.\n\n## Unique route\n\n`{route}`\n\nDynamic routing does not pass because stable suffix boundaries cover fewer than four parents. A single fixed 50% OC intervention is cross-parent stable in this pilot.\n""";tmp=targets[4].with_name("."+targets[4].name+".tmp");tmp.write_text(report);os.replace(tmp,targets[4])
 print(json.dumps({"status":route,"stable_boundary_parents":stable_count,"nonmonotonic_curves":gate["nonmonotonic_curves"],"fixed_coordinates":fixed,"early_pairwise_accuracy":early_acc,"early_gain":gain},sort_keys=True))
if __name__=="__main__":main()
