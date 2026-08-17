## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: plan/run
- Origin Date: 2026-07-16
- Verification Status: LOCKED_NOT_EXECUTED
- Version Label: f2_r2_observability_candidate_truth_protocol_v1

# F2-R2 Observability Recovery and Candidate Truth Go/No-Go

This protocol keeps `libero_spatial_swap/task5`, failure init rows `[1,2,3,5]`, the frozen v3 HTTP policy, policy seed 0, prefix 10, and horizon 400 unchanged. T0 and T1 execute no simulation and request no policy inference.

The observability layer records numeric object and gripper state at every policy boundary and evaluates object events at every simulator step. Privileged fields are offline-only and are forbidden from provider requests and future Critic feature schemas. A candidate parent must be an exactly restorable decision-boundary snapshot with at least 100 environment steps remaining and no observed irrecoverable event.

T2 is exactly 4 failure rows × 2 repeats. Candidate generation remains disabled until the offline T3 gate has at least 3/4 evidence-complete and assessed failures with recoverable proportion at least 0.60. If that gate passes, the K=8 slots in the JSON protocol are already frozen before any candidate outcome is observed; each candidate receives three repeats from the same parent and remaining horizon.

Any identity drift, restore mismatch, action rejection, infrastructure failure, post-terminal action/request, or deterministic repeat mismatch is a hard stop. Critic training is prohibited throughout F2-R2.
