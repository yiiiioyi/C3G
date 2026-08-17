# External Frozen π0.5 Service Recovery Report

## Result

`EXTERNAL_POLICY_SERVICE_RECOVERY_PASS`

The frozen external π0.5 service was recovered as exactly one process at
`http://127.0.0.1:8765`. The unique root cause was
`SERVICE_PROCESS_ABSENT`; no conflicting listener, matching process, or frozen
tmux session existed before recovery.

## Frozen authority

- Authority SHA256: `d9940a95a40020d59d95653b4076eba6cb639f42a1894057d738eee674816dc1`
- Runtime config SHA256: `7f1cda2d4ee163798e5404d63c3d693a78bb058b9d911326e7ef9fe74302b7a3`
- Checkpoint SHA256: `279e884fbdae0f3b5d26d42b50fd26531d3d2b3b5c4140444d680b9b135d087c`
- Repository HEAD: `4cbb06b51e9969f7b8e847fac03c57c552ea9fc5`
- Service code commit: `88cd89391e001f01e907714f196de9764b0fd28a`
- Required source hashes: exact

## Recovered instance

- PID: `3428507`
- Start time: `2026-07-23T14:40:38+08:00`
- tmux: `c3g_pi05_service_8765`
- Listener: `127.0.0.1:8765`
- GPU: index `2`, UUID `GPU-eb22e795-17aa-d14d-4ed6-dff343fbaaeb`
- Start attempts: `1`
- Automatic retries: `0`
- New log: `/home/yixiuhong/c3g_policy_service/logs/policy_service_v3_recovery_20260723_attempt_1_8765.log`

## Online contract

`GET /health` and `GET /identity` returned HTTP 200. The immutable health
schema expresses health as `status="healthy"` and also returned
`policy_loaded=true`; the schema was not changed. Live identity matched the
frozen contract field-for-field, with no missing, extra, or mismatched fields.

Exactly three action requests used the frozen observation fixture, instruction,
and seed 0. All returned HTTP 200. Raw, postprocessed, environment, byte-level,
and identity hashes were exact across repeats; all actions were `[50,7]`
`float64`, finite, in range, and matched the frozen clip/sign transform.

## Boundary

No M4 branch, simulator, `env.step`, Candidate, Critic, Selector, Calibration,
or Locked execution occurred. C3G remains at 349/624 completed branches
(330 reuse + 19 prefix), with 275 suffix branches remaining from row 8 /
candidate 7 / repeat 1. The M4 scientific route remains unpublished.
