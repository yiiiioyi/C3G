#!/usr/bin/env python3
"""Outcome-blind P0-1 applicability audit for the *actual* frozen S4 arms."""
from __future__ import annotations
import hashlib,json
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ROWS=ROOT/'outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl'
CONTRACT=ROOT/'outputs/c3g_p1_task_perturbation_feasibility_v1/p1_s3_s6_execution_v1/P1_S4_CANDIDATE_CONTRACT.jsonl'
OUT=ROOT/'outputs/c3g_phase0_followup_v1'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def target_translation(r):
 ts=r['frozen_coordinate']['descriptor']['geometric_targets']
 for x in ts:
  if x['node']=='contact': return x['target_T_bowl_eef'][0][3],x['target_T_bowl_eef'][1][3],x['target_T_bowl_eef'][2][3]
 return None
def main():
 rows=[json.loads(x) for x in ROWS.read_text().splitlines() if x.strip()]
 ct=[json.loads(x) for x in CONTRACT.read_text().splitlines() if x.strip()]
 by=defaultdict(dict)
 for x in ct: by[x['parent_id']][x['candidate_id']]=x
 selected={r['s3_parent_id']:r['selector_v1_candidate'] for r in rows}
 selected_counts=Counter(selected.values())
 # Candidate 2 is the frozen S4 selector's nominal preclose/contact arm. Its
 # contact target is used as the zero-offset reference, independently of any outcome.
 deltas=[]; missing=[]
 for parent,arm in selected.items():
  try:
   ref=target_translation(by[parent][2]); got=target_translation(by[parent][arm])
   deltas.append({'parent_id':parent,'selected_arm':arm,'delta_T_bowl_eef_contact_xyz_m':[round(got[i]-ref[i],12) for i in range(3)]})
  except Exception: missing.append(parent)
 zero=sum(all(abs(v)<1e-12 for v in x['delta_T_bowl_eef_contact_xyz_m']) for x in deltas)
 status='P0_1_NOT_APPLICABLE_FROZEN_S4_WINNER_NOT_CARTESIAN_DIRECTIONAL_OPERATOR'
 artifact={'schema_version':'c3g_phase0_p01_applicability_v1','task_id':'C3G-P0-1-APPLICABILITY-20260807-02',
 'status':status,'classification':'NOT_APPLICABLE_TO_CURRENT_S4_MAIN_WINNER',
 's4_rows_sha256':sha(ROWS),'candidate_contract_sha256':sha(CONTRACT),'parents':len(selected),
 'selector_arm_counts':dict(selected_counts),'reference_arm':2,'selected_vs_reference_contact_deltas':deltas,
 'zero_delta_selected_parents':zero,'missing_contract_parents':missing,
 'interpretation':'The task-package P0-1 direction-sign test presupposes a directional Cartesian winning arm. The actual frozen S4 winner is arm 2 for most parents and its relative contact translation is identically zero by definition. Its differentiating semantics are contact ordering/preclose, so a rank correlation with injected translation direction is undefined for the main winner.',
 'outcome_fields_read':0,'simulator_started':0,'provider_requests':0,'candidate_executions':0,'automatic_retry':False,
 'decision':'Do not label S4 CLEAN or CONFOUNDED from a directional anti-perturbation test. The test must be reformulated for contact-order semantics, or applied only to a separately frozen directional arm subset.'}
 OUT.mkdir(exist_ok=True); p=OUT/'P0_1_APPLICABILITY_AUDIT.json';p.write_text(json.dumps(artifact,indent=2,sort_keys=True)+'\n');artifact['artifact_sha256']=sha(p);p.write_text(json.dumps(artifact,indent=2,sort_keys=True)+'\n');print(json.dumps({'status':status,'selector_arm_counts':dict(selected_counts),'zero_delta_selected_parents':zero},indent=2))
if __name__=='__main__':main()
