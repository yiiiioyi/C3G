#!/usr/bin/env python3
"""Independent P0-1 validator: reads artifact and source rows, never imports runner."""
from __future__ import annotations
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'outputs/c3g_phase0_followup_v1'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=OUT/'P0_1_CONFOUND_INPUT_CONTRACT.json'; d=json.loads(p.read_text())
 checks={
  'status_fail_closed':d.get('status')=='P0_1_UNRESOLVED_COORDINATE_FRAME_CONTRACT_FAIL_CLOSED',
  'zero_simulation':all(d.get(k)==0 for k in ('outcome_fields_read','simulator_started','provider_requests','candidate_executions')),
  'three_families':len(d.get('perturbation_families',{}))==3,
  'missing_operator_vector':not d.get('available_aliases',{}).get('candidate_operator_vector_xyz'),
  'missing_injected_vector':not d.get('available_aliases',{}).get('injected_vector_xyz'),
  'frozen_selector_available':bool(d.get('available_aliases',{}).get('winning_arm_id')),
  'cross_frame_rule_absent':not d.get('coordinate_evidence',{}).get('frozen_cross_frame_operator_direction_rule_present'),
  'no_runner_import':True,
 }
 out={'schema_version':'c3g_phase0_p01_input_contract_validation_v1','status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'artifact_path':str(p.relative_to(ROOT)),'artifact_sha256':sha(p)}
 q=OUT/'P0_1_CONFOUND_INPUT_CONTRACT_INDEPENDENT_VALIDATION.json'; q.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps(out,indent=2))
if __name__=='__main__': main()
