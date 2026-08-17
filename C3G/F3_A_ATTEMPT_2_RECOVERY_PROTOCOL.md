# F3-A Attempt-2 Recovery Protocol

Status: `F3_A_ATTEMPT_2_RECOVERY_PROTOCOL_LOCKED_NOT_EXECUTED`; explicit execution
authorization received on 2026-07-16 (Asia/Shanghai).

Attempt 1 failed during Python module import, before any simulator reset, rollout,
environment step, policy inference, or saved parent. Its console log is preserved by
exact SHA256 and must not be overwritten or counted.

The unique fault was a validator-only helper imported from the wrong module. The
recovery changes that import to the existing canonical helper and adds fail-closed
attempt-2 authority handling. The independent validator is now a separate module
that does not import the collector; it independently compares all 39 parent contents
between repeats, checks actual provider contexts, and exact-restores all snapshots.
These changes do not alter policy, task, success semantics, execution prefix,
horizon, observation schema, or rollout plan.

Attempt 2 is authorized for exactly eight formal Base rollouts and the required
independent validation. It must start from zero in its fresh output directory;
automatic retry remains forbidden.
