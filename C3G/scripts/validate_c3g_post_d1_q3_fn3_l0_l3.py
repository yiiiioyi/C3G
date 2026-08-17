#!/usr/bin/env python3
"""Independent validator for Q3 L0-L3."""

import hashlib,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]; POST=ROOT/'outputs/c3g_post_d1_staged_research_v1'; OUT=POST/'q3_fn3_l0_l3_v1'
P=POST/'fn2_fn3_ablation_protocol_v1/FN2_FN3_FROZEN_ABLATION_PROTOCOL.json'; V1=POST/'b1_g1_executable_contract_v1/B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json'; G1=POST/'g1_eqcrg_runtime_witness_v1/G1_RUNTIME_WITNESS_REPORT.json'; R=OUT/'Q3_FN3_L0_L3_REPORT.json'; ROWS=OUT/'Q3_FN3_LAYER_ROWS.jsonl'; V=OUT/'Q3_FN3_L0_L3_INDEPENDENT_VALIDATION.json'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=json.loads(P.read_text()); old=json.loads(V1.read_text()); new=json.loads(G1.read_text()); r=json.loads(R.read_text()); rows=[json.loads(x) for x in ROWS.read_text().splitlines() if x]
 registry=old['nominal_to_realized_registry']; survivors=[x for x in registry if 'MISMATCH' not in x['historical_contract_status']]
 groups={}
 for x in registry: groups.setdefault(x['realized_class_id'],[]).append(x['nominal_candidate'])
 aliases=[sorted(x) for x in groups.values() if len(x)>1]
 tasks=sorted({x['task_id'] for x in new['rows']})
 checks={
  'protocol_layers_exact':[x['id'] for x in p['fn3_contract_layer_ablation']['layers']][:4]==['L0','L1','L2','L3'],
  'row_count_exact':len(rows)==4+3*4,
  'v1_nested_exact':r['v1_nested_accepted_by_layer']=={'L0':8,'L1':8,'L2':len(survivors),'L3':len({x['realized_class_id'] for x in survivors})},
  'v1_l2_rejections_exact':{x['candidate'] for x in r['v1_l2_rejections']}=={x['nominal_candidate'] for x in registry if x not in survivors},
  'v1_alias_exact':r['v1_full_registry_aliases_detected_diagnostically_at_l3']==aliases==[[2,7]],
  'eq_tasks_exact':set(r['eqcrg_nested_accepted_by_task_layer'])==set(tasks),
  'eq_all_7':all(all(v==7 for v in levels.values()) for levels in r['eqcrg_nested_accepted_by_task_layer'].values()),
  'l4_not_run':r['l4_status'].startswith('NOT_RUN'),
  'row_hash_exact':r['sources']['rows']==sha(ROWS),
  'zero_runtime_outcome':r['b2_partial_outcome_read']==0 and all(v==0 for v in r['counters'].values())}
 value={'schema_version':'c3g_post_d1_q3_fn3_l0_l3_independent_validation_v1','status':'Q3_FN3_L0_L3_INDEPENDENT_VALIDATION_PASS' if all(checks.values()) else 'Q3_FN3_L0_L3_INDEPENDENT_VALIDATION_FAIL','checks':checks,'passed':sum(checks.values()),'total':len(checks),'imports_auditor':False}; V.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n'); print(json.dumps({'status':value['status'],'passed':value['passed'],'total':value['total']},sort_keys=True)); return 0 if all(checks.values()) else 1
if __name__=='__main__': raise SystemExit(main())
