#!/usr/bin/env python3
"""Publish the fixed-duration Base-anchored K8 opportunity matrix and M2 gate."""
import hashlib,json,os
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/c3g_q2_r1_v1/m1_fixed_duration_k8";EX=OUT/"execution"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def atomic(p,v):tmp=p.with_name("."+p.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,p)
def main():
 targets=[OUT/n for n in ("C3G_Q2_R1_M1_OPPORTUNITY_MATRIX.json","C3G_Q2_R1_M1_GATE.json","C3G_Q2_R1_M1_ROUTE.json","C3G_Q2_R1_M1_REPORT.md","C3G_Q2_R1_M1_PUBLICATION_MANIFEST.json")]
 if any(x.exists() for x in targets):raise RuntimeError("publication exists")
 p=load(OUT/"C3G_Q2_R1_M1_PROTOCOL.json");v=load(OUT/"C3G_Q2_R1_M1_COMPLETION_INDEPENDENT_VALIDATION.json");rows=lines(EX/"C3G_Q2_R1_M1_FORMAL_ROWS.jsonl")
 if v["status"]!="PASS":raise RuntimeError("completion not validated")
 groups=defaultdict(list)
 for r in rows:groups[(int(r["canonical_row"]),int(r["candidate_index"]))].append(r)
 arms=[];by_parent={}
 for parent in p["parent_inventory"]["parents"]:
  side="BASE_FAILURE" if parent in p["parent_inventory"]["base_failure"] else "BASE_SUCCESS";parent_arms=[]
  for candidate in range(8):
   rs=sorted(groups[(parent,candidate)],key=lambda x:x["repeat"]);successes=sum(x["terminal_success"] for x in rs);stable=successes in (0,3);truth="STABLE_SUCCESS" if successes==3 else "STABLE_FAILURE" if successes==0 else "UNSTABLE";base_success=sum(x["terminal_success"] for x in groups[(parent,0)])==3
   label="UNSTABLE" if not stable else "BASE_ANCHOR" if candidate==0 else "RESCUE" if not base_success and successes==3 else "SAME_FAILURE" if not base_success else "SAME_SUCCESS" if successes==3 else "HARM"
   arm={"canonical_row":parent,"base_side":side,"candidate_index":candidate,"repeats":3,"successes":successes,"stable":stable,"truth":truth,"base_relative_label":label,"terminal_outcomes":[bool(x["terminal_success"]) for x in rs],"evidence_modes":sorted({x["evidence_mode"] for x in rs}),"simulator_steps":sum(x["simulator_step_count"] for x in rs if x["evidence_mode"]=="NEW_SIMULATOR"),"provider_requests":sum(x["provider_request_count"] for x in rs if x["evidence_mode"]=="NEW_SIMULATOR")};arms.append(arm);parent_arms.append(arm)
  nonbase=parent_arms[1:];successful=[x["candidate_index"] for x in nonbase if x["truth"]=="STABLE_SUCCESS"];failed=[x["candidate_index"] for x in nonbase if x["truth"]=="STABLE_FAILURE"]
  by_parent[str(parent)]={"base_side":side,"base_truth":parent_arms[0]["truth"],"stable_successful_candidates":successful,"stable_failed_candidates":failed,"oracle_success":bool(successful) or parent_arms[0]["truth"]=="STABLE_SUCCESS","candidate_dependent":bool(successful and failed),"parent_specific_alternative":side=="BASE_FAILURE" and parent_arms[1]["truth"]=="STABLE_FAILURE" and any(x in successful for x in [2,3,4,5,6,7]),"slot1_truth":parent_arms[1]["truth"]}
 stable_arms=sum(x["stable"] for x in arms);rescue_parents=[x for x in p["parent_inventory"]["base_failure"] if by_parent[str(x)]["stable_successful_candidates"]];alternatives=[x for x in p["parent_inventory"]["base_failure"] if by_parent[str(x)]["parent_specific_alternative"]];dependent=[x for x in p["parent_inventory"]["parents"] if by_parent[str(x)]["candidate_dependent"]];harm_slot1=[x for x in p["parent_inventory"]["base_success"] if by_parent[str(x)]["slot1_truth"]=="STABLE_FAILURE"]
 clauses={"all_96_arms_stable":stable_arms==96,"minimum_stable_rescue_parents":len(rescue_parents)>=p["m2_gate"]["minimum_stable_rescue_parents"],"minimum_parent_specific_alternative_parents":len(alternatives)>=p["m2_gate"]["minimum_parent_specific_alternative_parents"],"minimum_candidate_dependent_parents":len(dependent)>=p["m2_gate"]["minimum_candidate_dependent_parents"]};m2=all(clauses.values());fixed_dominates=stable_arms==96 and all(by_parent[str(x)]["slot1_truth"]=="STABLE_SUCCESS" for x in rescue_parents) and not harm_slot1;no_opp=stable_arms==96 and not rescue_parents
 route="M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN" if m2 else "M1_FIXED_RULE_DOMINATES_SELECTOR_NOT_NECESSARY" if fixed_dominates else "M1_NO_FIXED_DURATION_OPPORTUNITY" if no_opp else "M1_MATRIX_UNSTABLE_FAIL_CLOSED"
 matrix={"schema_version":"c3g_q2_r1_m1_matrix_v1","status":"C3G_Q2_R1_M1_MATRIX_PUBLISHED","parents":12,"arms_per_parent":8,"formal_branches":288,"reuse_branches":72,"new_branches":216,"formal_fraction":.5,"arms":arms,"parent_summary":by_parent,"formal_rows_sha256":fh(EX/"C3G_Q2_R1_M1_FORMAL_ROWS.jsonl")};matrix["matrix_sha256"]=jh(matrix);atomic(targets[0],matrix)
 gate={"schema_version":"c3g_q2_r1_m1_gate_v1","status":"C3G_Q2_R1_M1_GATE_COMPLETE","stable_arms":stable_arms,"stable_rescue_parents":rescue_parents,"stable_rescue_parent_count":len(rescue_parents),"parent_specific_alternative_parents":alternatives,"parent_specific_alternative_parent_count":len(alternatives),"candidate_dependent_parents":dependent,"candidate_dependent_parent_count":len(dependent),"slot1_harm_success_parents":harm_slot1,"m2_clauses":clauses,"m2_authorized":m2,"fixed_rule_dominates":fixed_dominates,"no_fixed_duration_opportunity":no_opp,"selected_route":route};gate["gate_sha256"]=jh(gate);atomic(targets[1],gate)
 route_obj={"schema_version":"c3g_q2_r1_m1_route_v1","status":route,"unique_route":route,"route_precedence":p["route_precedence"],"matrix_sha256":fh(targets[0]),"gate_sha256":fh(targets[1]),"next":"M2_BASE_ANCHORED_SELECTOR_FEASIBILITY_AUTHORIZED_NOT_RUN" if m2 else "STOP_BEFORE_M2","execution_counters":{"new_simulator_resets":0,"new_env_steps":0,"new_provider_requests":0,"training":0,"generator_mutation":0,"calibration":0,"locked":0}};route_obj["route_sha256"]=jh(route_obj);atomic(targets[2],route_obj)
 report=f"""# C3G-Q2-R1 M1 Fixed-Duration K8 Opportunity Matrix\n\n## Material Passport\n\n- Formal matrix: 12 parents × K8 arms (slot 0 Base + slots 1–7 interventions) × 3 repeats = 288.\n- Exact read-only reuse: 72; new branches: 216; fraction: 0.50.\n- Completion validation: {v['checks_passed']}/{v['checks_total']} PASS.\n\n## Gate\n\n- Stable arms: {stable_arms}/96.\n- Stable Rescue parents: {len(rescue_parents)}/6 {rescue_parents}.\n- Parent-specific alternatives to fixed slot 1: {len(alternatives)} {alternatives}.\n- Candidate-dependent parents: {len(dependent)} {dependent}.\n- Slot-1 Harm on Base-success parents: {len(harm_slot1)} {harm_slot1}.\n\n## Unique route\n\n`{route}`\n\nNo M2 model is trained by this publication. Calibration and Locked remain untouched.\n""";tmp=targets[3].with_name("."+targets[3].name+".tmp");tmp.write_text(report);os.replace(tmp,targets[3])
 manifest={"schema_version":"c3g_q2_r1_m1_publication_manifest_v1","status":"PASS","files_sha256":{x.name:fh(x) for x in targets[:4]},"sources":{"protocol":fh(OUT/"C3G_Q2_R1_M1_PROTOCOL.json"),"completion":fh(EX/"C3G_Q2_R1_M1_COMPLETION.json"),"completion_validation":fh(OUT/"C3G_Q2_R1_M1_COMPLETION_INDEPENDENT_VALIDATION.json")}};manifest["manifest_sha256"]=jh(manifest);atomic(targets[4],manifest)
 print(json.dumps({"status":route,"stable_arms":stable_arms,"rescue_parents":rescue_parents,"alternatives":alternatives,"candidate_dependent":dependent},sort_keys=True))
if __name__=="__main__":main()
