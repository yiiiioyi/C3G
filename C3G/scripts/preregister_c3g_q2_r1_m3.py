#!/usr/bin/env python3
"""Outcome-blind freeze of the M3 stage-conditioned relational grammar pilot."""
import copy, hashlib, json, math, os, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'outputs/c3g_q2_r1_v1';OUT=BASE/'m3_generator_v2_pilot';sys.path.insert(0,str(ROOT))
from c3g.utils.hashing import sha256_file,sha256_json
M1=BASE/'m1_fixed_duration_k8';M2=BASE/'m2_base_anchored_selector_feasibility';F6=ROOT/'outputs/f6_r2_task5_geometry_generalization';B=ROOT/'outputs/f7_b_harm_collection_v1'
V2='STAGE_CONDITIONED_RELATIONAL_GRAMMAR_K8'
def load(p):return json.loads(p.read_text())
def lines(p):return [json.loads(x) for x in p.read_text().splitlines() if x]
def canon(v):return json.dumps(v,sort_keys=True,separators=(',',':')).encode()
def select(rows,n=3):
 # First cover each available geometry bin, then fill by immutable fingerprint.
 chosen=[]
 for b in sorted({x['geometry_bin'] for x in rows}):chosen.append(min((x for x in rows if x['geometry_bin']==b),key=lambda x:x['geometry_fingerprint']))
 for x in sorted(rows,key=lambda x:x['geometry_fingerprint']):
  if x not in chosen:chosen.append(x)
 return sorted(chosen[:n],key=lambda x:int(x['canonical_row']))
def shifted(descriptor,dx=0.,dy=0.,dz=0.,nodes=('stable_grasp','initial_lift','handoff')):
 d=copy.deepcopy(descriptor)
 for node in d['geometric_targets']:
  if node['node'] in nodes:
   t=node['target_T_bowl_eef'];t[0][3]+=dx;t[1][3]+=dy;t[2][3]+=dz
 return d
def main():
 if OUT.exists():raise RuntimeError('M3 protocol exists')
 m2=load(M2/'C3G_Q2_R1_M2_ROUTE.json');m2v=load(M2/'C3G_Q2_R1_M2_INDEPENDENT_VALIDATION.json')
 if m2['next']!='M3_STAGE_CONDITIONED_GENERATOR_V2_PILOT_AUTHORIZED_NOT_RUN' or m2v['status']!='PASS':raise RuntimeError('M2 authority invalid')
 f5=load(ROOT/'outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_REPORT.json');f5v=load(ROOT/'outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_INDEPENDENT_VALIDATION.json')
 if f5['status']!='TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED' or f5v['status']!='TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED':raise RuntimeError('strongest baseline evidence invalid')
 fail=load(F6/'selected_parent_inventory.json')['rows'];succ=load(B/'F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json')['rows']
 # Only the six frozen F7 failure parents belong to M1.
 fail=[x for x in fail if int(x['canonical_row']) in {9,18,19,26,28,31}]
 sf,ss=select(fail),select(succ);selected=sorted(sf+ss,key=lambda x:int(x['canonical_row']))
 parents=[int(x['canonical_row']) for x in selected]
 if parents!=[6,9,26,31,35,49]:raise RuntimeError(f'parent selection drift: {parents}')
 side={int(x['canonical_row']):'BASE_FAILURE' for x in sf}|{int(x['canonical_row']):'BASE_SUCCESS' for x in ss}
 m1map={(int(x['canonical_row']),int(x['candidate_index'])):x for x in lines(M1/'C3G_Q2_R1_M1_WORKLOAD.jsonl')}
 relation={0:'BASE',1:'EEF_OBJECT',2:'OBJECT_SOURCE',3:'OBJECT_SOURCE',4:'OBJECT_GOAL_PROXY',5:'EEF_GOAL_PROXY',6:'GRAVITY_WORLD',7:'MULTI_RELATION'}
 source_slot={0:0,1:1,2:2,3:3,4:4,5:5,6:6,7:7}
 mapping=[]
 for parent in parents:
  for slot in range(8):
   src=copy.deepcopy(m1map[(parent,source_slot[slot])]);desc=copy.deepcopy(src['descriptor'])
   if slot==4:desc=shifted(desc,dx=.012)
   elif slot==5:desc=shifted(desc,dy=.012)
   elif slot==6:desc=shifted(desc,dz=.015,nodes=('initial_lift','handoff'))
   elif slot==7:desc=shifted(desc,dx=.008,dy=.008,dz=.012,nodes=('initial_lift','handoff'))
   desc['source_descriptor']=dict(desc['source_descriptor'],grammar_version='V2_PRECONTACT_PILOT',relation_type=relation[slot],source_v1_slot=source_slot[slot],candidate_index=slot)
   row={k:v for k,v in src.items() if k not in {'m1_coordinate_sha256','source_full_coordinate_sha256','descriptor_sha256','coordinate_id','family_id','descriptor','maximum_intervention_duration','full_duration_steps','formal_fraction'}}
   full=int(src['full_duration_steps']);row.update({'schema_version':'c3g_q2_r1_m3_coordinate_v1','coordinate_id':f'row-{parent:02d}-stage-conditioned-relational-k8-candidate-{slot:02d}','family_id':V2,'candidate_index':slot,'grammar_phase':'PRE_CONTACT','relation_type':relation[slot],'descriptor':desc,'descriptor_sha256':sha256_json(desc),'formal_fraction':.5,'full_duration_steps':full,'maximum_intervention_duration':0 if slot==0 else math.ceil(full*.5),'source_v1_slot':source_slot[slot],'source_v1_coordinate_sha256':src['m1_coordinate_sha256'],'candidate_outcome_fields_read':0,'goal_relation_semantics':'fixed signed object-frame support proxy; no claim of goal-direction estimation' if slot in (4,5,7) else 'direct relation allocation'})
   row['m3_coordinate_sha256']=sha256_json(row);mapping.append(row)
 workload=[{'schema_version':'c3g_q2_r1_m3_workload_v1','canonical_row':r,'candidate_index':k,'repeat':q,'m3_coordinate_sha256':next(x['m3_coordinate_sha256'] for x in mapping if x['canonical_row']==r and x['candidate_index']==k)} for r in parents for k in range(1,8) for q in range(3)]
 formal_rel='outputs/c3g_q2_r1_v1/m1_fixed_duration_k8/recovery_attempt_2/execution/C3G_Q2_R1_M1_FORMAL_ROWS.jsonl'
 impl=['scripts/run_c3g_q2_r1_m3.py','scripts/validate_c3g_q2_r1_m3_protocol.py','scripts/validate_and_publish_c3g_q2_r1_m3.py','c3g/experiments/f6_r2_execution.py']
 protocol={'schema_version':'c3g_q2_r1_m3_protocol_v1','status':'C3G_Q2_R1_M3_PREREGISTERED_NOT_RUN','material_passport':{'experiment_id':'C3G-Q2-R1-M3','sample_unit':'parent-arm with 3 deterministic repeats','outcome_blind_freeze':True},
  'authority':{'m2_route_sha256':sha256_file(M2/'C3G_Q2_R1_M2_ROUTE.json'),'m2_validation_sha256':sha256_file(M2/'C3G_Q2_R1_M2_INDEPENDENT_VALIDATION.json')},
  'parent_inventory':{'parents':parents,'base_failure':sorted(k for k,v in side.items() if v=='BASE_FAILURE'),'base_success':sorted(k for k,v in side.items() if v=='BASE_SUCCESS'),'base_side':{str(k):v for k,v in sorted(side.items())},'selection_rule':'within each Base side, cover each available geometry bin by minimum frozen geometry fingerprint, then fill by minimum remaining fingerprint; candidate outcomes absent','candidate_outcome_fields_read':0},
  'phase_scope':{'observed_parent_phase':'PRE_CONTACT','parent_environment_timestep':10,'implemented_grammar_table':{'PRE_CONTACT':['EEF_OBJECT','OBJECT_SOURCE','OBJECT_GOAL_PROXY','EEF_GOAL_PROXY','GRAVITY_WORLD','MULTI_RELATION'],'CONTACT':['OBJECT_SOURCE','EEF_OBJECT','GRAVITY_WORLD'],'POST_GRASP':['OBJECT_GOAL','EEF_GOAL','GRAVITY_WORLD']},'pilot_executes_only':'PRE_CONTACT','contact_postgrasp_claimed':False},
  'k8_allocation':{str(k):relation[k] for k in range(8)},'goal_proxy_boundary':'Slots 4,5,7 use fixed, signed object-frame support perturbations. They audit allocation feasibility only; they are not learned or measured goal-direction estimators.',
  'baseline':{'family_id':'OBJECT_CENTRIC_GEOMETRY_K8','selection':'strongest frozen single-frame family selected from F5 before M3 outcomes','read_only':True,'f5_status':f5['status']},
  'execution':{'fraction':.5,'repeats':3,'parents':6,'arms_per_family':48,'v2_formal_branches':144,'v2_base_reuse_branches':18,'v2_new_branches':126,'oc_baseline_read_only_branches':144,'equal_budget':True,'handoff':'frozen pi0.5','automatic_retry':False},
  'stability':'3/3 identical terminal outcomes; otherwise UNSTABLE',
  'gates':{'threshold_mutation':0,'v2_pass':'all 48 arms stable per family; V2 rescue-parent coverage not lower; V2 success-parent harm count not higher; and either rescue coverage increases or successful non-Base pairs increase by >=2, with gains on >=2 parents','v2_noninferior':'all stable; rescue and harm noninferior; successful non-Base pair count not lower'},
  'route_precedence':['M3_MATRIX_UNSTABLE_FAIL_CLOSED','M3_STAGE_CONDITIONED_GRAMMAR_PASS_V2_M4_AUTHORIZED_NOT_RUN','M3_V2_NONINFERIOR_NO_GAIN_V1_RETAINED_M4_AUTHORIZED_NOT_RUN','M3_V2_REGRESSES_V1_RETAINED_M4_AUTHORIZED_NOT_RUN'],
  'claim_boundary':'Six outcome-blind selected F7 parents, all at timestep-10 PRE_CONTACT, one task, simulation-only. Goal-labeled slots are support proxies. No Contact/Post-grasp, Calibration, Locked, generalization, or causal superiority claim.',
  'sources':{'m1_formal_rows':formal_rel},'sources_sha256':{'m1_formal_rows':sha256_file(ROOT/formal_rel),'m1_workload':sha256_file(M1/'C3G_Q2_R1_M1_WORKLOAD.jsonl'),'f5_report':sha256_file(ROOT/'outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_REPORT.json'),'f5_validation':sha256_file(ROOT/'outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_INDEPENDENT_VALIDATION.json')},
  'implementation_sha256':{x:sha256_file(ROOT/x) for x in impl},
  'forbidden':{'calibration':0,'locked':0,'training':0,'critic':0,'selector':0,'visual_model':0,'generator_v1_mutation':0,'generator_tuning':0,'world_model':0,'online_rl':0,'local_pi05':0,'automatic_retry':0}}
 protocol['protocol_sha256']=sha256_json(protocol)
 stage=Path(tempfile.mkdtemp(prefix='.c3g_q2_m3.',dir=OUT.parent));(stage/'C3G_Q2_R1_M3_PROTOCOL.json').write_text(json.dumps(protocol,indent=2,sort_keys=True)+'\n');(stage/'C3G_Q2_R1_M3_V2_MAPPING.jsonl').write_bytes(b''.join(canon(x)+b'\n' for x in mapping));(stage/'C3G_Q2_R1_M3_NEW_WORKLOAD.jsonl').write_bytes(b''.join(canon(x)+b'\n' for x in workload));os.replace(stage,OUT)
 print(json.dumps({'status':protocol['status'],'parents':parents,'mapping':len(mapping),'v2_new':len(workload),'v2_formal':144,'baseline_reuse':144},sort_keys=True))
if __name__=='__main__':main()
