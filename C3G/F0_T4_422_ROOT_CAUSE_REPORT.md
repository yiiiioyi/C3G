# F0-T4 HTTP 422 Root-Cause Report

Status: `ENVIRONMENT_ACTION_TRANSFORM_REJECTED`

This is a development infrastructure/service-contract failure. It is not a C3G method
result, not a terminal policy failure, and not evidence for task selection or a paper
claim.

## Reproduction evidence

The frozen task-0/episode-0 protocol was replayed once without changing the service,
task, seed, execution prefix, success definition, or policy seed. The first replay
reproduced the failure, so no request-level retry and no additional episode replay was
performed.

| Field | Value |
|---|---|
| task / episode | `0 / 0` |
| environment seed | `20260720` |
| failure decision index | `2` |
| failure environment step | `20` |
| completed decisions before failure | `2` |
| HTTP status | `422 Unprocessable Entity` |
| request ID | `f0-r1-t3:ed9f3fa39988:attempt-0:task-0:episode-0:decision-2` |
| observation SHA256 | `32f04f759d0f3a66d3ecf01a57e8cddd4c0292b6d9e816e0bfd8f0911172d640` |
| request-body SHA256 | `7eb96fe9f66cef4f07f384140a9de654d71a8cdba8ffb6aa76a87815b9a45e9e` |
| response-body SHA256 | `ee93ecd1626498d4fab5ade6391fa273dab72985e499a536434d020ca9398847` |
| service identity SHA256 | `067ebcf7869a5a3a2af77a84fe182023bef61f090fe6072e117239f0f5ebc945` |
| action executed after failure | `false` |

Raw HTTP body:

```json
{"error":"postprocessed pose exceeds the LIBERO environment range"}
```

Parsed error:

```json
{"error":"postprocessed pose exceeds the LIBERO environment range"}
```

## Unique classification

`inference_started = true`: the service could only emit this error after request
validation, observation decoding, policy inference, and policy postprocessing.

Availability at the failing request:

| Stage | Available inside service | Returned to client |
|---|---:|---:|
| raw policy action | true | false |
| postprocessed action | true | false |
| environment action | false | false |

The exact rejected predicate in the live v2 service is:

```python
np.any(np.abs(postprocessed_action_chunk[:, :6]) > 1.0)
```

Therefore at least one pose component in dimensions `0:6` had absolute value greater
than `1.0`. The v2 error response does not expose the offending index or value, and the
raw/postprocessed tensors are not returned when the transform raises. Consequently,
the exact component index and magnitude are **not recoverable from the preserved
evidence** and are not guessed here.

The request schema, observation bytes/hash, expected identity, raw policy finiteness,
and postprocessor finiteness had already passed. The failure occurred before an
environment action was created. The unique allowed root category is therefore:

```text
ENVIRONMENT_ACTION_TRANSFORM_REJECTED
```

## Official LIBERO / robosuite handling

The installed robosuite controller path deterministically canonicalizes controller
inputs. `Controller.scale_action()` applies `numpy.clip(action, input_min, input_max)`;
the operational-space controller is configured with input bounds `[-1, 1]` and invokes
that scaling path. The Panda gripper path separately maps its scalar direction using
`numpy.sign`.

Audited installed-source SHA256 values:

| File | SHA256 |
|---|---|
| `robosuite/controllers/base_controller.py` | `61f99a2daeb4eb6e39bfb996d94c5a5689ef3bc771d030d070193ea56d6a8332` |
| `robosuite/controllers/parts/arm/osc.py` | `cfa62a0e719bc53ef0c701efa66f7b3e2272d4fca2150ec73c05bb145eba85cb` |
| `robosuite/robots/single_arm.py` | `d233b1b785e8f88ffb5df1357666b02a397ae930ce98181b079e0496ab35fc57` |

The live v2 service instead uses `pose_mapping=identity_fail_closed`, rejecting pose
overshoot before the official deterministic controller canonicalization can occur.
That service transform is not semantically equivalent to the execution environment.

## Recommended fix location

Patch only the policy service environment-action transform in
`/home/yixiuhong/c3g_policy_service/c3g_policy_service.py`:

1. preserve the raw model output unchanged;
2. preserve the exact policy-postprocessor output unchanged;
3. form the environment action by clipping pose dimensions `0:6` to `[-1, 1]` and
   mapping the Panda gripper scalar with `numpy.sign`;
4. retain strict shape and non-finite rejection and the registered gripper source
   sanity bound;
5. issue a new transform ID/hash and new protocol/config/identity;
6. require a user-managed service restart before any replay or scientific screen.

No client-side clipping, validator relaxation, NaN replacement, live-service mutation,
candidate generation, Opportunity Audit, or critic execution is authorized by this
report.
