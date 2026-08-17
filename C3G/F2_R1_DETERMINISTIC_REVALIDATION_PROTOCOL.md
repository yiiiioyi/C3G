# F2-R1-T5 Deterministic Episode Revalidation Protocol

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: run
- Origin Date: 2026-07-15
- Verification Status: UNVERIFIED
- Version Label: f2_r1_t5_protocol_v1

Two frozen cases are run three times each in a new atomic output directory. The
known success case is Position spatial task0/episode0. The recovered case is
task1/episode0 and must terminate as TIME_LIMIT with no infrastructure failure.

Within each case, terminal outcome, reason, steps, decisions, provider requests,
action sequence, final closure, and final observation must match exactly. All six
runs require zero post-terminal environment actions and zero provider calls after
terminal. A mismatch returns `PIPELINE_BLOCKED_TERMINATION_NONDETERMINISM` and
stops before the 72-episode restart.
