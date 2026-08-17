#!/usr/bin/env python3
"""Independent structural and numerical validation of Q2."""

from __future__ import annotations

import hashlib, json
from pathlib import Path


ROOT=Path(__file__).resolve().parents[1]
Q2=ROOT/'outputs/c3g_post_d1_staged_research_v1/q2_b3_power_v1'
P=Q2/'Q2_B3_POWER_PROTOCOL.json'; R=Q2/'Q2_B3_POWER_REPORT.json'; ROWS=Q2/'Q2_B3_POWER_ROWS.jsonl'; V=Q2/'Q2_B3_POWER_INDEPENDENT_VALIDATION.json'


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=json.loads(P.read_text()); r=json.loads(R.read_text()); rows=[json.loads(x) for x in ROWS.read_text().splitlines() if x]
    grid={(x['parents_per_task'],x['per_task_effect']) for x in rows}
    expected={(n,e) for n in p['parents_per_task_grid'] for e in p['per_task_effect_grid']}
    monotonic={str(e): all(b+0.035>=a for a,b in zip([x['power_bonferroni_84'] for x in rows if x['per_task_effect']==e],[x['power_bonferroni_84'] for x in rows if x['per_task_effect']==e][1:])) for e in p['per_task_effect_grid']}
    checks={
      'grid_exact':grid==expected and len(rows)==30,
      'probabilities_bounded':all(0<=x['power_bonferroni_84']<=x['power_unadjusted']<=1 for x in rows),
      'multiplicity_exact':p['multiplicity']['family_tests']==84 and r['critical_z_bonferroni_84']>r['critical_z_unadjusted'],
      'n18_complete':set(r['power_at_frozen_n18'])=={str(e) for e in p['per_task_effect_grid']},
      'minimum_n_recomputed':all(r['minimum_n_for_80_percent_power'][str(e)]==next((n for n in p['parents_per_task_grid'] if next(x for x in rows if x['parents_per_task']==n and x['per_task_effect']==e)['power_bonferroni_84']>=.8),None) for e in p['per_task_effect_grid']),
      'power_nearly_monotone_in_n':all(monotonic.values()),
      'rows_hash_exact':r['sources']['rows']==sha(ROWS),
      'fallacy_scan_11':r['fallacy_scan']['coverage']=='11/11 checked' and len(r['fallacy_scan'])==12,
      'zero_runtime_partial_outcome':all(v==0 for v in r['counters'].values()),
      'limits_preserved':r['limitations']==p['interpretation_limits']}
    value={'schema_version':'c3g_post_d1_q2_b3_power_independent_validation_v1','status':'Q2_B3_POWER_INDEPENDENT_VALIDATION_PASS' if all(checks.values()) else 'Q2_B3_POWER_INDEPENDENT_VALIDATION_FAIL','checks':checks,'passed':sum(checks.values()),'total':len(checks),'imports_simulator':False,'imports_power_runner':False}
    V.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n'); print(json.dumps({'status':value['status'],'passed':value['passed'],'total':value['total']},sort_keys=True)); return 0 if all(checks.values()) else 1


if __name__=='__main__': raise SystemExit(main())
