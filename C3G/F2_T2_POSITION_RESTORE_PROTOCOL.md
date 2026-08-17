# F2-T2 Canonical Position Exact Restore Protocol

Status: `F2_T2_PROTOCOL_LOCKED_NOT_EXECUTED`

The formal gate is frozen to `libero_spatial_swap` task 0, two official init-state parents, two deterministic safe 7D `eef_delta` actions, three repeats, and execution prefix 5.

The runner uses the unchanged canonical `c3g_libero_replay_snapshot_v1` closure with an expected 203 fields. Every restore is compared by exact closure hash, exact observation hash, and complete field-level mismatch inventory. Final closure, observation, action, progress, terminal outcome, failure signals, task-definition identity, and Position init-state identity must also repeat exactly.

The formal gate may run once. An exact mismatch yields `TASK_TRANSPLANT_INCOMPATIBLE`, is not retried, and does not authorize F2-T3. No policy, candidate, Selector, Critic, native isolated worker, approximate equality, or closure modification is allowed.
