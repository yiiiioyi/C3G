## Material Passport

- Origin Skill: academic-research-suite/experiment-agent
- Origin Mode: plan
- Origin Date: 2026-07-16T07:29:28+00:00
- Verification Status: UNVERIFIED
- Version Label: f2_r2_t2_recovery_protocol_v1

# F2-R2-T2 Restricted Recovery Protocol

Status: `F2_R2_T2_RECOVERY_PROTOCOL_LOCKED_NOT_EXECUTED`

Execution authorization: `AWAITING_EXPLICIT_USER_AUTHORIZATION`

Attempt 1 remains immutable negative infrastructure evidence. It stopped after one environment reset and before policy inference because the new instrumentation duplicated the canonical Position init-state hash algorithm incorrectly. It completed zero Base rollouts, made zero provider inference requests, and produced no scientific outcome.

The recovery changes only the instrumentation identity check: it imports `c3g.experiments.position_restore_gate.array_identity_hash` directly. Base policy, task identity, success predicate, maximum steps, execution prefix, policy seed, failure rows, stage thresholds, candidate protocol, and service are unchanged.

Before any attempt-2 environment reset, an offline hard gate loads the locked Position task definition and init table, validates the task identity, and recomputes all four failure-row identities with the canonical helper. Any mismatch stops before simulator creation.

If explicitly authorized, attempt 2 starts from zero in `outputs/f2_r2_observability_candidate_truth_v1/instrumented_base_replay_attempt_2`. It executes exactly failure rows `[1,2,3,5]` with two repeats each, for eight Base rollouts total. It never resumes or counts attempt 1. Any original hard-stop condition still terminates the attempt, with no automatic retry.

No simulator, environment reset, policy inference, candidate generation, or Critic training occurred while preparing this recovery protocol.
