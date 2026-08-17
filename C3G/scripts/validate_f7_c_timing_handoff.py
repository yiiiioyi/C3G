#!/usr/bin/env python3
"""Independent F7-C checkpoint validator and metric recomputation."""
import hashlib,json,os
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/"outputs/f7_c_timing_handoff_v1"; TARGET=OUT/"F7_C_TIMING_INDEPENDENT_VALIDATION.json"
def jh(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def sh(d,f):return jh({k:v for k,v in d.items() if k!=f})==d[f]
def main():
 if TARGET.exists():raise RuntimeError("validation exists")
 p=load(OUT/"F7_C_TIMING_PROTOCOL.json");c=load(OUT/"F7_C_TIMING_COMPLETION.json");rows=lines(OUT/"F7_C_TIMING_BRANCH_ROWS.jsonl");expected={(q["canonical_row"],q["family_id"],q["candidate_index"],pct,rep) for q in p["pairs"] for pct in (25,50,75,100) for rep in range(3)};seen=set();guards=True;manifests=True
 grouped=defaultdict(list)
 for r in rows:
  key=(r["canonical_row"],r["family_id"],r["candidate_index"],r["timing_checkpoint_percent"],r["repeat"]);seen.add(key);grouped[key[:4]].append(bool(r["terminal_success"]));guards &= not r["automatic_retry"] and not r["service_identity_drift"] and not r["post_terminal_env_step_count"] and not r["post_terminal_provider_request_count"] and not r["action_rejection"] and not r["infrastructure_failure"]
  slug="oc" if r["family_id"].startswith("OBJECT") else "world";d=OUT/f"checkpoints/pct-{r['timing_checkpoint_percent']}/branches/{slug}/row-{r['canonical_row']:02d}/candidate-{r['candidate_index']:02d}/repeat-{r['repeat']}";m=load(d/"branch_manifest.json");manifests &= sh(m,"manifest_sha256") and all(fh(d/name)==value for name,value in m["files_sha256"].items())
 pairrows=[];unstable=0;nonmono=0;earliest=[];transition_parents=set();percheckpoint={pct:{"stable_success_pairs":0,"stable_failure_pairs":0,"unstable_pairs":0,"parent_coverage":set()} for pct in (25,50,75,100)}
 for q in p["pairs"]:
  statuses=[]
  for pct in (25,50,75,100):
   values=grouped[(q["canonical_row"],q["family_id"],q["candidate_index"],pct)];success=sum(values);status="STABLE_SUCCESS" if success==3 else "STABLE_FAILURE" if success==0 else "UNSTABLE";statuses.append(status);percheckpoint[pct]["stable_success_pairs"]+=status=="STABLE_SUCCESS";percheckpoint[pct]["stable_failure_pairs"]+=status=="STABLE_FAILURE";percheckpoint[pct]["unstable_pairs"]+=status=="UNSTABLE";unstable+=status=="UNSTABLE"
   if status=="STABLE_SUCCESS":percheckpoint[pct]["parent_coverage"].add(q["canonical_row"])
  first=next((pct for pct,status in zip((25,50,75,100),statuses) if status=="STABLE_SUCCESS"),None);earliest.append(first);bad=any(statuses[i]=="STABLE_SUCCESS" and statuses[j]=="STABLE_FAILURE" for i in range(4) for j in range(i+1,4));nonmono+=bad
  if first and first>25 and any(status=="STABLE_FAILURE" for status in statuses[:(first//25)-1]):transition_parents.add(q["canonical_row"])
  pairrows.append({**q,"checkpoint_status":dict(zip(("25","50","75","100"),statuses)),"earliest_stable_handoff_percent":first,"nonmonotonic":bad,"intervention_steps_saved":0 if first is None else q["full_duration_steps"]-max(1,__import__('math').ceil(q["full_duration_steps"]*first/100))})
 count=len(p["pairs"]);preservation={str(pct):percheckpoint[pct]["stable_success_pairs"]/count for pct in (25,50,75,100)};fullparents=len(percheckpoint[100]["parent_coverage"]);fixed=[]
 for pct in (25,50,75):
  if preservation[str(pct)]>=.9 and fullparents-len(percheckpoint[pct]["parent_coverage"])<=1:fixed.append(pct)
 unstable_ratio=unstable/(count*4);nonmono_ratio=nonmono/count;levels=sorted({x for x in earliest if x is not None});rules=p["route_rules"]
 if unstable_ratio>rules["inconclusive"]["unstable_ratio_gt"] or nonmono_ratio>rules["inconclusive"]["nonmonotonic_pair_ratio_gt"]:route="F7_C_TIMING_INCONCLUSIVE"
 elif fixed:route="F7_C_FIXED_SHORT_HANDOFF_SUFFICIENT"
 elif len(transition_parents)>=rules["dynamic"]["transition_parent_min"] and len(levels)>=rules["dynamic"]["earliest_levels_min"] and max(preservation[str(x)] for x in (25,50,75))<.9:route="F7_C_DYNAMIC_HANDOFF_SIGNAL_PRESENT"
 elif sum(x==100 for x in earliest)>count/2 and max(preservation[str(x)] for x in (25,50,75))<.9:route="F7_C_FULL_DURATION_REQUIRED"
 else:route="F7_C_TIMING_INCONCLUSIVE"
 serialcheckpoint={str(pct):{**{k:v for k,v in d.items() if k!="parent_coverage"},"parent_coverage":sorted(d["parent_coverage"])} for pct,d in percheckpoint.items()};metrics={"schema_version":"c3g_f7_c_timing_metrics_v1","status":"PASS","route":route,"pair_count":count,"checkpoint_pair_count":count*4,"unstable_ratio":unstable_ratio,"nonmonotonic_pair_ratio":nonmono_ratio,"transition_parents":sorted(transition_parents),"earliest_level_set":levels,"fixed_checkpoint_candidates":fixed,"success_preservation":preservation,"per_checkpoint":serialcheckpoint,"pairs":pairrows,"oc_world":{"OC":Counter(x["earliest_stable_handoff_percent"] for x in pairrows if x["family_id"].startswith("OBJECT")),"WORLD":Counter(x["earliest_stable_handoff_percent"] for x in pairrows if x["family_id"].startswith("WORLD"))}}
 metrics["oc_world"]={k:{str(a):b for a,b in v.items()} for k,v in metrics["oc_world"].items()};metrics["metrics_sha256"]=jh(metrics);(OUT/"F7_C_TIMING_METRICS.json").write_text(json.dumps(metrics,indent=2,sort_keys=True)+"\n")
 checks={"protocol_self_hash":sh(p,"protocol_sha256"),"completion_self_hash":sh(c,"completion_sha256"),"formal_exact":len(rows)==c["formal"]==p["workload"]["formal"],"reuse_exact":sum(r["base_evidence_reused"] for r in rows)==p["workload"]["reuse_100pct"],"new_exact":sum(not r["base_evidence_reused"] for r in rows)==p["workload"]["new_checkpoints"],"inventory_exact":seen==expected,"duplicates_zero":len(seen)==len(rows),"branch_guards":guards,"manifests":manifests,"100pct_all_stable_success":percheckpoint[100]["stable_success_pairs"]==count,"checkpoint_outcomes_complete":len(grouped)==count*4,"forbidden_zero":not any(p["forbidden"].values())}
 v={"schema_version":"c3g_f7_c_timing_independent_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks,"route":route,"metrics_sha256":fh(OUT/"F7_C_TIMING_METRICS.json")};v["validation_sha256"]=jh(v);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET)
 if not all(checks.values()):raise RuntimeError(f"timing validation failed: {[k for k,v in checks.items() if not v]}")
 print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","route":route,"unstable_ratio":unstable_ratio,"preservation":preservation},sort_keys=True))
if __name__=="__main__":main()
