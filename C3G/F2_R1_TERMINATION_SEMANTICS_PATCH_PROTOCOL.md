# F2-R1-T3 Termination Semantics Patch

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: run
- Origin Date: 2026-07-15
- Verification Status: UNVERIFIED
- Version Label: f2_r1_t3_patch_v1

The patch preserves actual legacy 4-tuple and Gymnasium 5-tuple flags, checks the
underlying robosuite horizon after every environment action, and applies the
frozen terminal-reason priority: SUCCESS, TIME_LIMIT, ENV_TERMINATED_FAILURE,
ENV_TRUNCATED_FAILURE, OTHER_TERMINAL_FAILURE.

Once episode_done is true, the current prefix stops immediately. A fail-closed
guard prevents any later `env.step()`. The Base runner hashes only actually
executed actions, does not request another policy chunk, and carries the terminal
observation, closure, raw flags, reason, and zero post-terminal counters into the
episode summary.

Scientific settings and qualification thresholds are unchanged. This patch is
not accepted until R1-T4's dedicated unit/integration matrix passes.
