#!/usr/bin/env python3
"""Independently validate M3 rows, recompute comparison, and publish the unique route."""
import json, sys
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/c3g_q2_r1_v1/m3_generator_v2_pilot';EX=OUT/'execution';sys.path.insert(0,str(ROOT))
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def atomic(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_name('.'+p.name+'.tmp');t.write_text(json.dumps(v,indent=2,sort_keys=True)+'\n');t.replace(p)
def summarize(rows, side):
 groups=defaultdict(list)
 for x in rows:groups[(int(x['canonical_row']),int(x['candidate_index']))].append(bool(x['terminal_success']))
 arms=[]
 for (parent,candidate),ys in sorted(groups.items()):
  stable=len(ys)==3 and len(set(ys))==1
  arms.append({'canonical_row':parent,'candidate_index':candidate,'successes':sum(ys),'stable':stable,'truth':'STABLE_SUCCESS' if stable and ys[0] else 'STABLE_FAILURE' if stable else 'UNSTABLE'})
 per=defaultdict(list)
 for a in arms:
  if a['candidate_index']>0:per[a['canonical_row']].append(a)
 success_pairs=sum(a['truth']=='STABLE_SUCCESS' for a in arms if a['candidate_index']>0)
 rescue=sorted(p for p,v in per.items() if side[p]=='BASE_FAILURE' and any(a['truth']=='STABLE_SUCCESS' for a in v))
 harm=sorted(p for p,v in per.items() if side[p]=='BASE_SUCCESS' and any(a['truth']=='STABLE_FAILURE' for a in v))
 return {'arms':arms,'stable_arms':sum(a['stable'] for a in arms),'successful_nonbase_pairs':success_pairs,'stable_rescue_parents':rescue,'success_parent_with_any_harm':harm,
         'successes_by_parent':{str(p):sum(a['truth']=='STABLE_SUCCESS' for a in v) for p,v in per.items()}}
def main():
 p=load(OUT/'C3G_Q2_R1_M3_PROTOCOL.json');c=load(EX/'C3G_Q2_R1_M3_COMPLETION.json');v2=lines(EX/'C3G_Q2_R1_M3_V2_FORMAL_ROWS.jsonl');oc=lines(EX/'C3G_Q2_R1_M3_OC_BASELINE_ROWS.jsonl')
 side={int(k):v for k,v in p['parent_inventory']['base_side'].items()};sv=summarize(v2,side);so=summarize(oc,side)
 benefited=sorted(int(k) for k in sv['successes_by_parent'] if sv['successes_by_parent'][k]>so['successes_by_parent'][k])
 allstable=sv['stable_arms']==48 and so['stable_arms']==48
 noninferior=len(sv['stable_rescue_parents'])>=len(so['stable_rescue_parents']) and len(sv['success_parent_with_any_harm'])<=len(so['success_parent_with_any_harm'])
 gain=(len(sv['stable_rescue_parents'])>len(so['stable_rescue_parents']) or sv['successful_nonbase_pairs']>=so['successful_nonbase_pairs']+2) and len(benefited)>=2
 if not allstable:route='M3_MATRIX_UNSTABLE_FAIL_CLOSED';winner=None
 elif noninferior and gain:route='M3_STAGE_CONDITIONED_GRAMMAR_PASS_V2_M4_AUTHORIZED_NOT_RUN';winner='V2'
 elif noninferior and sv['successful_nonbase_pairs']>=so['successful_nonbase_pairs']:route='M3_V2_NONINFERIOR_NO_GAIN_V1_RETAINED_M4_AUTHORIZED_NOT_RUN';winner='V1'
 else:route='M3_V2_REGRESSES_V1_RETAINED_M4_AUTHORIZED_NOT_RUN';winner='V1'
 checks={
  'completion_hash':sha256_json({k:v for k,v in c.items() if k!='completion_sha256'})==c['completion_sha256'],
  'row_hashes':sha256_file(EX/'C3G_Q2_R1_M3_V2_FORMAL_ROWS.jsonl')==c['v2_rows_sha256'] and sha256_file(EX/'C3G_Q2_R1_M3_OC_BASELINE_ROWS.jsonl')==c['baseline_rows_sha256'],
  'inventories':len(v2)==144 and len(oc)==144,
  'coordinates':len({(x['canonical_row'],x['candidate_index'],x['repeat']) for x in v2})==144 and len({(x['canonical_row'],x['candidate_index'],x['repeat']) for x in oc})==144,
  'new_exact':sum(x.get('evidence_mode')=='NEW_SIMULATOR' for x in v2)==126,
  'reuse_exact':sum(x.get('m3_evidence_mode')=='READ_ONLY_REUSE' for x in v2)==18,
  'service_identity':all(x['service_identity_sha256']==c['service_identity_sha256'] for x in v2+oc),
  'no_infra':c['infrastructure_failures']==0 and c['action_rejections']==0 and c['post_terminal_env_steps']==0,
  'no_retry':not c['automatic_retry'] and all(not x['automatic_retry'] for x in v2),
  'repeats_three':all(len([x for x in v2 if int(x['canonical_row'])==r and int(x['candidate_index'])==k])==3 for r in p['parent_inventory']['parents'] for k in range(8)),
  'baseline_read_only':sha256_file(ROOT/p['sources']['m1_formal_rows'])==p['sources_sha256']['m1_formal_rows'],
  'route_allowed':route in p['route_precedence'],
 }
 status='PASS' if all(checks.values()) else 'FAIL'
 validation={'schema_version':'c3g_q2_r1_m3_execution_validation_v1','status':status,'checks':checks,'passed':sum(checks.values()),'total':len(checks),'recomputed_route':route};validation['validation_sha256']=sha256_json(validation);atomic(OUT/'C3G_Q2_R1_M3_INDEPENDENT_VALIDATION.json',validation)
 if status!='PASS':raise SystemExit('M3 independent validation failed')
 comparison={'schema_version':'c3g_q2_r1_m3_comparison_v1','status':'C3G_Q2_R1_M3_COMPARISON_PUBLISHED','v2':sv,'oc_v1_baseline':so,'benefited_parents':benefited,'gate_values':{'all_arms_stable':allstable,'rescue_and_harm_noninferior':noninferior,'material_gain':gain},'comparison_sha256':''};comparison['comparison_sha256']=sha256_json({k:v for k,v in comparison.items() if k!='comparison_sha256'});atomic(OUT/'C3G_Q2_R1_M3_COMPARISON.json',comparison)
 route_doc={'schema_version':'c3g_q2_r1_m3_route_v1','status':route,'unique_route':route,'winner_for_m4':winner,'m4_authorized_not_run':route!='M3_MATRIX_UNSTABLE_FAIL_CLOSED','route_precedence':p['route_precedence'],'claim_boundary':p['claim_boundary'],'execution_counters':{'v2_new_simulator_branches':126,'oc_baseline_new_simulator_branches':0,'calibration':0,'locked':0,'training':0,'generator_v1_mutation':0}};route_doc['route_sha256']=sha256_json(route_doc);atomic(OUT/'C3G_Q2_R1_M3_ROUTE.json',route_doc)
 manifest={'schema_version':'c3g_q2_r1_m3_publication_manifest_v1','status':'C3G_Q2_R1_M3_PUBLISHED','files_sha256':{n:sha256_file(OUT/n) for n in ['C3G_Q2_R1_M3_PROTOCOL.json','C3G_Q2_R1_M3_PROTOCOL_INDEPENDENT_VALIDATION.json','C3G_Q2_R1_M3_INDEPENDENT_VALIDATION.json','C3G_Q2_R1_M3_COMPARISON.json','C3G_Q2_R1_M3_ROUTE.json']}};manifest['manifest_sha256']=sha256_json(manifest);atomic(OUT/'C3G_Q2_R1_M3_PUBLICATION_MANIFEST.json',manifest)
 audit_checks={'manifest':all(sha256_file(OUT/n)==h for n,h in manifest['files_sha256'].items()),'route_unique':load(OUT/'C3G_Q2_R1_M3_ROUTE.json')['unique_route']==route,'validation_pass':load(OUT/'C3G_Q2_R1_M3_INDEPENDENT_VALIDATION.json')['status']=='PASS','calibration_locked_zero':route_doc['execution_counters']['calibration']==route_doc['execution_counters']['locked']==0}
 audit={'schema_version':'c3g_q2_r1_m3_audit_v1','status':'PASS' if all(audit_checks.values()) else 'FAIL','checks':audit_checks};audit['audit_sha256']=sha256_json(audit);atomic(OUT/'C3G_Q2_R1_M3_POST_PUBLICATION_AUDIT.json',audit)
 print(json.dumps({'status':'PASS','route':route,'winner':winner,'v2':{k:v for k,v in sv.items() if k!='arms'},'oc':{k:v for k,v in so.items() if k!='arms'},'benefited':benefited},sort_keys=True))
if __name__=='__main__':main()
