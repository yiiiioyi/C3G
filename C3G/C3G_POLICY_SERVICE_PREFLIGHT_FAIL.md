# C3G Policy Service Preflight Failure

Status: `S1_D3_ACTION_CONTRACT_MISMATCH`

Date: 2026-07-13 (Asia/Shanghai)

## Hard-stop finding

The registered user-managed frozen policy service was reachable and returned a
postprocessed action for the first real LIBERO request. Before any action was
executed, C3G validated that postprocessed chunk as the claimed environment
`eef_delta` action. The frozen `EEFDeltaAdapter` rejected it:

```text
c3g.action.adapter.ActionAdapterError: gripper command exceeds configured range
```

This is an action-contract mismatch. C3G did not clip the response, apply a
second normalization pass, weaken the validator, issue the remaining two
determinism requests, or continue to collection readiness.

## Preserved engineering failure

The first renderer attempt used the requested environment variable
`MUJOCO_GL=osmesa`. The host has no discoverable `libOSMesa`; import stopped
before simulation reset or service inference:

```text
AttributeError: 'NoneType' object has no attribute 'glGetError'
```

The one allowed renderer repair reused the already locked CPU-only
REAL_RESTORE_PASS path: software GLX/llvmpipe under foreground `xvfb-run`, with
`CUDA_VISIBLE_DEVICES=""`. It successfully created the real observation and
reached the action validator. No GPU was exposed to C3G.

## Boundaries

- Local policy loaded: `false`
- Service started or modified by C3G: `false`
- Candidate action executed: `false`
- Readiness recheck: `NOT RUN`
- Real Fresh Lineage: `NOT RUN`
- CCD / Opportunity / G1 / G2: `NOT RUN`
- Existing historical `outputs/external_policy_preflight.json` and
  `outputs/external_policy_determinism.json` were not overwritten; they remain
  the earlier `EXTERNAL_POLICY_SERVICE_REQUIRED` failures and are not valid for
  readiness.

