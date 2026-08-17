#!/usr/bin/env python3
"""P0-1 的零仿真输入契约审计；不读取 outcome，也不推断 confound。"""
from __future__ import annotations
import hashlib, json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ROWS=ROOT/'outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl'
PARENTS=ROOT/'outputs/c3g_p1_task_perturbation_feasibility_v1/p1_s3_s6_execution_v1/P1_S3_FROZEN_PARENT_INVENTORY.jsonl'
CONTRACTS=ROOT/'outputs/c3g_p1_task_perturbation_feasibility_v1/p1_s3_s6_execution_v1/P1_S4_CANDIDATE_CONTRACT.jsonl'
OUT=ROOT/'outputs/c3g_phase0_followup_v1'

def sha(p):
 h=hashlib.sha256(); h.update(p.read_bytes()); return h.hexdigest()

def main():
 rows=[json.loads(x) for x in ROWS.read_text().splitlines() if x.strip()]
 parents=[json.loads(x) for x in PARENTS.read_text().splitlines() if x.strip()]
 contracts=[json.loads(x) for x in CONTRACTS.read_text().splitlines() if x.strip()]
 fields=set().union(*(r for r in rows))
 # This audit intentionally excludes terminal_success, termination_reason and
 # all outcome values. P0-1 needs intervention/candidate geometry, not utility.
 required={'injected_vector_xyz','candidate_operator_vector_xyz','winning_arm_id'}
 aliases={
  'injected_vector_xyz': {'translation_xyz_m','perturbation_vector_xyz','injection_vector_xyz'},
  'candidate_operator_vector_xyz': {'candidate_delta_xyz','candidate_direction_xyz','operator_vector_xyz'},
  'winning_arm_id': {'frozen_winning_arm_id','winning_arm_id','selector_v1_candidate'},
 }
 present={k:sorted(fields & v) for k,v in aliases.items()}
 parent_vectors=sum(bool(x.get('translation_xyz_m')) and bool(x.get('perturbation_vector_file')) for x in parents)
 contract_transforms=sum(bool(x.get('frozen_coordinate',{}).get('descriptor',{}).get('geometric_targets')) for x in contracts)
 status='P0_1_UNRESOLVED_COORDINATE_FRAME_CONTRACT_FAIL_CLOSED'
 artifact={
  'schema_version':'c3g_phase0_p01_input_contract_v1','task_id':'C3G-P0-1-CONFOUND-INPUT-CONTRACT-20260807-01',
  'status':status,'classification':'UNRESOLVED_NO_DIRECTION_VECTOR_JOIN',
  'input_path':str(ROWS.relative_to(ROOT)),'input_sha256':sha(ROWS),
  'parent_inventory_path':str(PARENTS.relative_to(ROOT)),'parent_inventory_sha256':sha(PARENTS),
  'candidate_contract_path':str(CONTRACTS.relative_to(ROOT)),'candidate_contract_sha256':sha(CONTRACTS),
  'rows':len(rows),'parents':len({r['s3_parent_id'] for r in rows}),
  'perturbation_families':dict(Counter(r['perturbation_type'] for r in rows)),
  'injection_sign_counts':dict(Counter(str(r['direction_sign']) for r in rows)),
  'semantic_arm_labels':sorted({r['candidate_semantic_id'] for r in rows}),
  'required_join_fields':sorted(required),'available_aliases':present,
  'coordinate_evidence':{
   'parent_rows_with_world_translation_and_vector_file':parent_vectors,
   'candidate_contract_rows_with_T_bowl_eef_targets':contract_transforms,
   'parent_frame':'world/object support perturbation translation',
   'candidate_frame':'object-to-end-effector target transform (T_bowl_eef)',
   'frozen_cross_frame_operator_direction_rule_present':False,
  },
  'outcome_fields_read':0,'simulator_started':0,'provider_requests':0,'candidate_executions':0,'automatic_retry':False,
  'decision':'Do not classify CONFOUNDED, PARTIAL, or CLEAN. Parent vectors and candidate transforms exist, but a frozen coordinate-frame conversion and an arm-direction reduction rule do not. Create and hash this outcome-blind semantic contract, then rerun P0-1 before any new simulation.'
 }
 OUT.mkdir(exist_ok=True); p=OUT/'P0_1_CONFOUND_INPUT_CONTRACT.json'; p.write_text(json.dumps(artifact,indent=2,sort_keys=True)+'\n'); artifact['artifact_sha256']=sha(p); p.write_text(json.dumps(artifact,indent=2,sort_keys=True)+'\n')
 print(json.dumps({'path':str(p),'status':status,'parents':artifact['parents'],'missing':{k:not v for k,v in present.items()}},indent=2))
if __name__=='__main__': main()
