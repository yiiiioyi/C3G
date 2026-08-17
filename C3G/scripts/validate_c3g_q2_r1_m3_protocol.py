#!/usr/bin/env python3
import json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/c3g_q2_r1_v1/m3_generator_v2_pilot';sys.path.insert(0,str(ROOT))
from c3g.utils.hashing import sha256_file,sha256_json
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def main():
 p=load(OUT/'C3G_Q2_R1_M3_PROTOCOL.json');m=lines(OUT/'C3G_Q2_R1_M3_V2_MAPPING.jsonl');w=lines(OUT/'C3G_Q2_R1_M3_NEW_WORKLOAD.jsonl')
 checks={
  'protocol_self_hash':sha256_json({k:v for k,v in p.items() if k!='protocol_sha256'})==p['protocol_sha256'],
  'm2_authority':load(ROOT/'outputs/c3g_q2_r1_v1/m2_base_anchored_selector_feasibility/C3G_Q2_R1_M2_ROUTE.json')['next']=='M3_STAGE_CONDITIONED_GENERATOR_V2_PILOT_AUTHORIZED_NOT_RUN',
  'parents_exact':p['parent_inventory']['parents']==[6,9,26,31,35,49],
  'outcome_blind_selection':p['parent_inventory']['candidate_outcome_fields_read']==0,
  'mapping_48':len(m)==48 and len({(x['canonical_row'],x['candidate_index']) for x in m})==48,
  'slots_exact':all({x['candidate_index'] for x in m if x['canonical_row']==r}==set(range(8)) for r in p['parent_inventory']['parents']),
  'relation_allocation':set(x['relation_type'] for x in m)=={'BASE','EEF_OBJECT','OBJECT_SOURCE','OBJECT_GOAL_PROXY','EEF_GOAL_PROXY','GRAVITY_WORLD','MULTI_RELATION'},
  'precontact_only':all(x['grammar_phase']=='PRE_CONTACT' for x in m),
  'workload_126':len(w)==126 and all(x['candidate_index'] in range(1,8) and x['repeat'] in range(3) for x in w),
  'equal_budget':p['execution']['v2_formal_branches']==p['execution']['oc_baseline_read_only_branches']==144,
  'reuse_exact':p['execution']['v2_base_reuse_branches']==18 and p['execution']['v2_new_branches']==126,
  'thresholds_frozen':p['gates']['threshold_mutation']==0,
  'route_total':len(p['route_precedence'])==4,
  'forbidden_zero':all(v==0 for v in p['forbidden'].values()),
  'no_execution':not (OUT/'execution').exists(),
 }
 result={'schema_version':'c3g_q2_r1_m3_protocol_validation_v1','status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'passed':sum(checks.values()),'total':len(checks)};result['validation_sha256']=sha256_json(result)
 (OUT/'C3G_Q2_R1_M3_PROTOCOL_INDEPENDENT_VALIDATION.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');print(json.dumps(result,sort_keys=True))
 if result['status']!='PASS':raise SystemExit(1)
if __name__=='__main__':main()
