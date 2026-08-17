## Material Passport

- Origin Skill: academic-research-suite/experiment-agent
- Origin Mode: validate
- Origin Date: 2026-07-16T09:44:33.083029+00:00
- Verification Status: VERIFIED
- Version Label: f2_r2_t2_independent_validation_attempt_2_v1

## Validation Report

- **Status**: `F2_R2_T2_INDEPENDENT_VALIDATION_PASS`
- **Source**: `instrumented_base_replay_attempt_2`
- **Verdict**: E012 accepted PASS
- **Validation execution**: 0 simulator rollouts, 0 environment resets, 0 policy inference requests, 0 candidate/Opportunity/Selector/Critic runs

### Required Gate Coverage

| # | Requirement | Result |
|---:|---|---|
| 1 | 8/8 episode bundles and exact manifests | PASS |
| 2 | 203 snapshot fields per bundle | PASS |
| 3 | numeric, bool, and canonical zero-length closure validation | PASS |
| 4 | unsupported dtype count equals zero | PASS |
| 5 | non-finite value count equals zero | PASS |
| 6 | rows 1,2,3,5 each have repeats 0 and 1 | PASS |
| 7 | all ten preregistered repeat fields exact | PASS |
| 8 | all terminal reasons are TIME_LIMIT | PASS |
| 9 | rows 1,3,5 are S0/NO_CONTACT | PASS |
| 10 | row 2 is S1/FAILED_GRASP | PASS |
| 11 | provider requests equal 312 | PASS |
| 12 | post-terminal environment steps equal zero | PASS |
| 13 | post-terminal provider requests equal zero | PASS |
| 14 | infrastructure failures equal zero | PASS |
| 15 | candidate generation is false | PASS |
| 16 | critic is false | PASS |
| 17 | privileged fields absent from provider requests | PASS |
| 18 | privileged fields absent from future Critic feature schema | PASS |

### Snapshot Closure Summary

Each of the 8 candidate-parent snapshots contains exactly 203 fields: 166 numeric and 37 boolean fields. The only zero-length closure fields are `sim/data/act`, `sim/data/mocap_pos`, and `sim/data/mocap_quat`. Unsupported dtypes and non-finite values are both zero.

### Route

E012 is accepted PASS. F2-R2-T3 is `AUTHORIZED_NOT_RUN`; this validator does not start T3.
