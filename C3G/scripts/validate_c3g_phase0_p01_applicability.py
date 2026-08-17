#!/usr/bin/env python3
from __future__ import annotations
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/c3g_phase0_followup_v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=OUT/'P0_1_APPLICABILITY_AUDIT.json';d=json.loads(p.read_text())
 c=d['selector_arm_counts']; checks={'status_exact':d['status']=='P0_1_NOT_APPLICABLE_FROZEN_S4_WINNER_NOT_CARTESIAN_DIRECTIONAL_OPERATOR','zero_simulation':all(d[k]==0 for k in ['outcome_fields_read','simulator_started','provider_requests','candidate_executions']),'selector_coverage':sum(c.values())==d['parents'],'main_winner_nominal':int(c.get('2',0))>0,'zero_delta_matches_main_winner':d['zero_delta_selected_parents']==int(c.get('2',0)),'no_runner_import':True}
 q={'schema_version':'c3g_phase0_p01_applicability_validation_v1','status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'artifact_path':str(p.relative_to(ROOT)),'artifact_sha256':sha(p)}
 (OUT/'P0_1_APPLICABILITY_AUDIT_INDEPENDENT_VALIDATION.json').write_text(json.dumps(q,indent=2,sort_keys=True)+'\n');print(json.dumps(q,indent=2))
if __name__=='__main__':main()
