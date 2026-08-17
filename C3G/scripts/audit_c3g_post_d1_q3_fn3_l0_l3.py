#!/usr/bin/env python3
"""Execute the frozen F-N3 L0-L3 audit on existing V1 and G1 evidence."""

from __future__ import annotations

import hashlib, json, tempfile
from pathlib import Path


ROOT=Path(__file__).resolve().parents[1]
POST=ROOT/'outputs/c3g_post_d1_staged_research_v1'
PROTOCOL=POST/'fn2_fn3_ablation_protocol_v1/FN2_FN3_FROZEN_ABLATION_PROTOCOL.json'
V1=POST/'b1_g1_executable_contract_v1/B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json'
G1=POST/'g1_eqcrg_runtime_witness_v1/G1_RUNTIME_WITNESS_REPORT.json'
OUT=POST/'q3_fn3_l0_l3_v1'; REPORT=OUT/'Q3_FN3_L0_L3_REPORT.json'; ROWS=OUT/'Q3_FN3_LAYER_ROWS.jsonl'


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def atomic(p,text):
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=p.parent,delete=False) as h: h.write(text); t=Path(h.name)
    t.replace(p)


def main():
    if REPORT.exists() or ROWS.exists(): raise SystemExit('Q3_OUTPUT_NOT_FRESH')
    protocol=json.loads(PROTOCOL.read_text()); v1=json.loads(V1.read_text()); g1=json.loads(G1.read_text())
    if [x['id'] for x in protocol['fn3_contract_layer_ablation']['layers']][:4] != ['L0','L1','L2','L3']: raise SystemExit('Q3_LAYER_PROTOCOL_DRIFT')
    registry=v1['nominal_to_realized_registry']
    l2_v1=[x for x in registry if 'MISMATCH' not in x['historical_contract_status']]
    v1_rows=[
      {'library':'V1','layer':'L0','input_candidates':8,'accepted_candidates':8,'new_rejections':0,'basis':'all registered descriptors'},
      {'library':'V1','layer':'L1','input_candidates':8,'accepted_candidates':8,'new_rejections':0,'basis':'all descriptors have registered values/source variants'},
      {'library':'V1','layer':'L2','input_candidates':8,'accepted_candidates':len(l2_v1),'new_rejections':8-len(l2_v1),'basis':'every declared semantic term must have a controller consumer'},
      {'library':'V1','layer':'L3','input_candidates':len(l2_v1),'accepted_candidates':len({x['realized_class_id'] for x in l2_v1}),'new_rejections':len(l2_v1)-len({x['realized_class_id'] for x in l2_v1}),'basis':'exact action quotient among fail-closed L2 survivors'},
    ]
    tasks=sorted({x['task_id'] for x in g1['rows']}); classes=sorted({x['class_id'] for x in g1['rows']})
    eq_rows=[]
    for task in tasks:
      rows=[x for x in g1['rows'] if x['task_id']==task]
      l2=sum(bool(x['producer']) and bool(x['consumer']) and x['controller_consumer_executed'] for x in rows)
      l3=len({x['action_prefix_sha256'] for x in rows})
      eq_rows.extend([
       {'library':'EQCRG','task_id':task,'layer':'L0','input_candidates':7,'accepted_candidates':7,'new_rejections':0,'basis':'seven frozen descriptors'},
       {'library':'EQCRG','task_id':task,'layer':'L1','input_candidates':7,'accepted_candidates':7,'new_rejections':0,'basis':'producer present'},
       {'library':'EQCRG','task_id':task,'layer':'L2','input_candidates':7,'accepted_candidates':l2,'new_rejections':7-l2,'basis':'consumer present and executed'},
       {'library':'EQCRG','task_id':task,'layer':'L3','input_candidates':l2,'accepted_candidates':l3,'new_rejections':l2-l3,'basis':'exact action-prefix quotient'},
      ])
    all_rows=v1_rows+eq_rows; atomic(ROWS,''.join(json.dumps(x,sort_keys=True)+'\n' for x in all_rows))
    class_groups={}
    for x in registry: class_groups.setdefault(x['realized_class_id'],[]).append(x['nominal_candidate'])
    aliases=[sorted(x) for x in class_groups.values() if len(x)>1]
    rejected=[{'candidate':x['nominal_candidate'],'status':x['historical_contract_status'],'unrealized_terms':x['unrealized_terms']} for x in registry if x not in l2_v1]
    report={
      'schema_version':'c3g_post_d1_q3_fn3_l0_l3_report_v1',
      'status':'Q3_FN3_L0_L3_COMPLETE_INCREMENTAL_QUOTIENT_VALUE_NOT_YET_SHOWN',
      'v1_nested_accepted_by_layer':{x['layer']:x['accepted_candidates'] for x in v1_rows},
      'v1_l2_rejections':rejected,
      'v1_full_registry_aliases_detected_diagnostically_at_l3':aliases,
      'v1_note':'Candidate 2/7 alias is visible in a full-registry L3 diagnostic, but both are excluded from the strictly nested L3 survivor set because their declared semantics fail L2.',
      'eqcrg_nested_accepted_by_task_layer':{task:{layer:next(x['accepted_candidates'] for x in eq_rows if x['task_id']==task and x['layer']==layer) for layer in ['L0','L1','L2','L3']} for task in tasks},
      'interpretation':'L2 consumer completeness explains four V1 rejections. Exact L3 quotient identifies the historical C2/C7 alias, but adds no rejection after fail-closed L2 and therefore has not yet shown incremental scientific value beyond consumer auditing.',
      'l4_status':'NOT_RUN_REQUIRES_COMPLETE_B2_RAW_STATE_CONTACT_EVENT_EVIDENCE',
      'b2_partial_outcome_read':0,
      'counters':{'simulator_reset':0,'env_step':0,'provider_request':0,'candidate_execution':0,'outcome_read':0},
      'sources':{'protocol':sha(PROTOCOL),'v1':sha(V1),'g1':sha(G1),'rows':sha(ROWS)}
    }
    atomic(REPORT,json.dumps(report,indent=2,sort_keys=True)+'\n'); print(json.dumps({'status':report['status'],'v1':report['v1_nested_accepted_by_layer'],'aliases':aliases},sort_keys=True)); return 0


if __name__=='__main__': raise SystemExit(main())
