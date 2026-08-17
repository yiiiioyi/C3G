# S1-D3A Action Contract Root-Cause Report

```text
ACTION_CONTRACT_ROOT_CAUSE = MISSING_ENVIRONMENT_ACTION_TRANSFORM
action_executed = false
artifact_scope = DIAGNOSTIC_ONLY / NOT_FOR_PAPER / NOT_EXECUTED
```

## Exact failure evidence

The one-request capture reused observation `12c931947359467107f3e496460fa10fb1f408a627849f244557bdac4442beae`, request
`a57d3ab11d83ec7a3c4156e578dc6db26685e00fa04c9f2fec9a8373e894c28e`, deterministic seed 0, and the frozen registered service identity.
No environment action was executed.

| stage | array hash | dtype | gripper min | gripper max | out-of-range steps |
|---|---|---|---:|---:|---:|
| raw policy action | `c85746e9eca74df524b54e4a39421fc524c6d1c69dfe4ce1dae31ac382d56c49` | `float64` | -1.0090601444244385 | 1.0988278388977051 | 31 |
| policy postprocessor | `a0b0bf70fb1db13bca6ed71a1aca55ffda8a5a0304a98a6379762e36c5fd2f1c` | `float64` | -1.0086953639984131 | 1.0143258571624756 | 28 |
| trusted runner input immediately before `env.step` | `a0b0bf70fb1db13bca6ed71a1aca55ffda8a5a0304a98a6379762e36c5fd2f1c` | `float32` | -1.0086953639984131 | 1.0143258571624756 | 28 |
| robosuite implicit Panda sign direction (diagnostic projection) | `ac832320905231d19e01028fcf8d9fb6aae1388f554e223e9b6d408a0a1e1747` | `float32` | -1.0 | 1.0 | 0 |

The postprocessed gripper exceeds the lower bound by
`0.008695363998413086` and the upper bound by
`0.014325857162475586`. The first violation is step
`0` with value
`-1.001417875289917`. The 28 offending steps are:

```text
[0, 1, 2, 3, 4, 5, 6, 9, 11, 12, 13, 15, 16, 18, 22, 23, 24, 27, 32, 34, 38, 40, 41, 45, 46, 47, 48, 49]
```

All pose dimensions are within ±1; only dimension 6 violates the public action spec.

## Three semantic layers

1. **Raw policy action.** The service receives `predict_action_chunk` output.
2. **Policy-postprocessed action.** The service applies the frozen policy postprocessor
   (`c3g_policy_service.py:257-264`), which is the registered unnormalization layer. The
   v1 response exposes only raw and postprocessed arrays (`:277-289`); it applies no
   environment transform.
3. **Executable LIBERO action.** The trusted runner appends the postprocessor output
   directly (`ghost_gripper_experiments/libero_runner.py:277-295`) and only casts it to
   float32 immediately before `env._env.step` (`:431-432`). LeRobot's LIBERO environment
   postprocessor is identity (`lerobot/envs/factory.py:42-99`).

The public LIBERO bounds are `[-1,1]` (`lerobot/envs/libero.py:80-87`), and robosuite's
robot action spec also appends `[-1,1]` for the gripper (`single_arm.py:339-358`). Inside
the environment, `PandaGripper.format_action` uses `sign(action)`, documents `-1=open` and
`+1=closed`, increments its internal two-finger command by speed `0.01`, then clips that
internal state to `[-1,1]` (`panda_gripper.py:43-62`). The arm controller separately clips
normalized pose input during scaling (`base_controller.py:104-121`), but the captured pose
already lies within bounds.

Therefore the gripper interface is a continuous scalar input whose magnitude is reduced to
a binary direction, with a stateful relative actuator update. Its convention is `[-1,1]`,
not `[0,1]`, and its polarity is negative/open, positive/close.

## Root cause

The service and current C3G client collapse layers 2 and 3. In particular,
`c3g/policy/http_provider.py:59-101` constructs an `ActionChunk` from
`postprocessed_action_chunk` and asserts `postprocessed_action_is_environment_action=true`.
The C3G `EEFDeltaAdapter` correctly rejects its out-of-range gripper at
`c3g/action/adapter.py:60-68`.

This is **not numerical epsilon**: 28/50 postprocessed values violate the range, the upper
excess is about 1.43e-2, and the trusted semantics are sign mapping, not an epsilon boundary
canonicalizer. It is not a `[0,1]` range or polarity mismatch. It is not evidence of the
wrong frozen postprocessor. It is also not safely classified as genuinely invalid policy
output, because the trusted environment uses the same signs successfully; the missing
piece is an explicit, contract-visible environment-action transform.

## Required repair

The service v2 contract must return raw, postprocessed, and explicit environment action
chunks plus a versioned transform ID/hash. C3G must execute only the explicit environment
array and preserve all three arrays and hashes. Pose values remain fail-closed; the patch
must not clip them. The gripper sign mapping must be deterministic and tested, including
open/close polarity and rejection of non-finite or implausibly large source values.

The validator must not be relaxed: it enforces the actual environment action contract and
protects pose dimensions as well as the gripper. Relaxing it would hide the missing layer.

Re-registration after a user-managed restart must change or prove anew:

- `policy_protocol_version` and response schema;
- `server_code_commit` and `server_config_hash`;
- `environment_action_transform_id`;
- `environment_action_transform_hash`.

The currently running v1 service and frozen identity are not modified by this audit.
