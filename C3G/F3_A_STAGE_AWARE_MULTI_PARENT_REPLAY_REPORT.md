## Material Passport

- Origin Skill: academic-research-suite/experiment-agent
- Origin Mode: run_and_validate
- Origin Date: 2026-07-16T17:17:33Z
- Verification Status: VERIFIED
- Version Label: f3_a_stage_aware_multi_parent_replay_v1

# F3-A Stage-aware Multi-parent Failure Replay

Status: `F3_A_STAGE_AWARE_MULTI_PARENT_REPLAY_COMPLETE`.

Attempt 2 completed exactly eight frozen Base rollouts for
`libero_spatial_swap/task5`: failure init rows `[1,2,3,5]`, two repeats per row.
Every rollout contained 39 policy decisions and 390 environment steps. All 312
pre-terminal decision boundaries were published as atomic, independently
restorable parent bundles containing the 203-field simulator closure, observation,
object/contact/grasp/stage/event evidence, raw/postprocessed/environment Base
actions, remaining horizon, and terminal metadata.

Independent validation passed:

- 8/8 rollouts deterministic; every pair's 39 complete parent contents matched.
- 312/312 snapshots contained the canonical 203 fields and exact-restored both
  state closure and observation hashes.
- Post-terminal steps and provider calls after terminal were zero.
- Privileged fields were absent from all actual provider contexts and from the
  provider and future-Critic schemas.
- Each failure has 39 validated parents per repeat at decision indices `0..38`
  and environment timesteps `10,20,...,390`, with remaining horizon
  `390,380,...,10` (78 rows per failure across repeats).

The original validator's compact by-failure summary omitted the 10 reset settle
steps and displayed `0..380`; the validated rows were correct. The original
artifact is preserved and the reporting-only correction is recorded in
`F3_A_VALIDATION_TIMESERIES_ERRATUM.json`.

The collection made 312 frozen-policy requests. The service identity remained
`ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64`.
Candidate generation, Opportunity, Critic training, and Candidate Pilot were not
run. Frozen policy, task, success semantics, execution prefix, and horizon were
not modified.

The earlier attempt-1 import failure remains preserved and contributes zero
rollouts or scientific observations.
