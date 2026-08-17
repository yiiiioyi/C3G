#!/usr/bin/env python3
"""Independent recomputation and post-publication audit of F7-D route."""
import hashlib,json,os
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];RUN=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1/recovery_attempt_3";TARGET=RUN/"F7_D_UTILITY_GRAPH_PUBLICATION_INDEPENDENT_VALIDATION.json";FRACS=(.1,.25,.5,.75,1.)
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def main():
 if TARGET.exists():raise RuntimeError("publication validation exists")
 paths={"graph":RUN/"F7_D_COUNTERFACTUAL_UTILITY_GRAPH.json","early":RUN/"F7_D_EARLY_RESPONSE_AUDIT.json","gate":RUN/"F7_D_FEASIBILITY_GATE.json","route":RUN/"F7_D_ROUTE.json","report":RUN/"F7_D_UTILITY_GRAPH_REPORT.md"};g=load(paths["graph"]);e=load(paths["early"]);gate=load(paths["gate"]);route=load(paths["route"]);rows=lines(RUN/"F7_D_PILOT_RECOVERY_ATTEMPT_3_BRANCH_ROWS.jsonl");groups=defaultdict(list)
 for r in rows:groups[(r["canonical_row"],r["family_id"],r["candidate_index"],float(r["handoff_fraction"]))].append(bool(r["terminal_success"]))
 stable={k:(all(v),not any(v)) for k,v in groups.items()};boundary_parents=set();nonmono=0
 for parent,family,candidate in sorted({k[:3] for k in groups}):
  vector=[stable[(parent,family,candidate,f)][0] for f in FRACS];nonmono+=sum(vector[i] and not vector[i+1] for i in range(4))>0
  for i,f in enumerate(FRACS):
   if vector[i] and all(vector[i:]) and any(stable[(parent,family,candidate,lower)][1] for lower in FRACS[:i]):boundary_parents.add(parent);break
 fixed=[]
 for family,candidate in sorted({k[1:3] for k in groups}):
  for f in FRACS:
   values=[x for (parent,fam,cand,frac),outcomes in groups.items() if fam==family and cand==candidate and frac==f for x in outcomes]
   if len(values)==18 and all(values):fixed.append((family,candidate,f))
 route_expected="F7_D_COUNTERFACTUAL_UTILITY_GRAPH_FEASIBLE" if len(boundary_parents)>=4 and e["clear_gain_pass"] and e["harm_early_signal_pass"] and e["evaluated_unequal_parent_pairs"]>=2 else "F7_D_FIXED_DURATION_ONLY" if fixed else "F7_D_MORE_PARENT_DIVERSITY_REQUIRED" if len(boundary_parents)<4 else "F7_D_STOP_DYNAMIC_ROUTING"
 checks={"graph_hash":jh({k:v for k,v in g.items() if k!="graph_sha256"})==g["graph_sha256"],"early_hash":jh({k:v for k,v in e.items() if k!="early_response_sha256"})==e["early_response_sha256"],"gate_hash":jh({k:v for k,v in gate.items() if k!="gate_sha256"})==gate["gate_sha256"],"route_hash":jh({k:v for k,v in route.items() if k!="route_sha256"})==route["route_sha256"],"inventory":len(rows)==180 and len(groups)==60 and all(len(v)==3 and len(set(v))==1 for v in groups.values()),"graph_inventory":g["parents"]==6 and g["parent_candidate_curves"]==len(g["curves"])==12,"stable_boundaries":len(boundary_parents)==gate["stable_handoff_boundary_parents"]==1 and sorted(boundary_parents)==gate["stable_handoff_boundary_parent_ids"],"nonmonotonic":nonmono==gate["nonmonotonic_curves"]==9,"fixed_coordinate":fixed==[("OBJECT_CENTRIC_GEOMETRY_K8",1,.5)] and gate["fixed_duration_gate"],"early_signal":e["pairwise_accuracy"]==e["classification_accuracy"]==e["harm_recall"]==1.0 and e["gain_over_old_static_m4"]>=.05,"unique_route":route_expected==gate["selected_route"]==route["status"]==route["unique_route"]=="F7_D_FIXED_DURATION_ONLY","publication_links":route["graph_sha256"]==fh(paths["graph"]) and route["early_response_sha256"]==fh(paths["early"]) and route["gate_sha256"]==fh(paths["gate"]),"hard_stops":all(v==0 for v in route["execution_counters"].values()),"completion_validation":load(RUN/"F7_D_PILOT_RECOVERY_ATTEMPT_3_COMPLETION_INDEPENDENT_VALIDATION.json")["status"]=="PASS"}
 v={"schema_version":"c3g_f7_d_utility_graph_publication_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks,"recomputed":{"stable_boundary_parents":sorted(boundary_parents),"nonmonotonic_curves":nonmono,"fixed_coordinates":[{"family_id":x[0],"candidate_index":x[1],"handoff_fraction":x[2]} for x in fixed],"route":route_expected},"audited_files_sha256":{k:fh(p) for k,p in paths.items()}};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError([k for k,x in checks.items() if not x])
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","route":route_expected,"stable_boundary_parents":len(boundary_parents),"nonmonotonic_curves":nonmono},sort_keys=True))
if __name__=="__main__":main()
