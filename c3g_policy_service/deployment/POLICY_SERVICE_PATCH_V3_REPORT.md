# Frozen PI0.5 Policy Service v3 Patch Report

Final patch disposition:

```text
SERVICE_PATCH_READY_RESTART_REQUIRED
```

The patch is prepared and locally verified. The user-managed live service was not
stopped, restarted, or modified by C3G. No Fresh Lineage, CCD, Opportunity Audit,
critic, or C3G scientific experiment was run.

## Root cause and semantic change

The live v2 service rejects any postprocessed pose component outside `[-1, 1]` before
the action reaches LIBERO. The installed robosuite operational-space controller instead
uses deterministic input canonicalization via `numpy.clip(action, input_min,
input_max)`. The Panda gripper direction is separately canonicalized with
`numpy.sign`.

The v3 transform makes this environment behavior explicit while preserving the three
action layers:

1. `raw_action_chunk`: unchanged model output;
2. `postprocessed_action_chunk`: unchanged policy postprocessor output;
3. `environment_action_chunk`: a new copy with pose dimensions `0:6` clipped to
   `[-1,1]` and the gripper dimension mapped by `numpy.sign`.

Shape errors, empty horizons, NaN/Inf, and postprocessed gripper magnitudes beyond the
registered source sanity limit remain fail-closed. The postprocessed tensor is never
mutated or disguised as the environment action.

## Frozen v3 identity

| Item | Value |
|---|---|
| policy protocol | `c3g_frozen_policy_v3` |
| request schema | `c3g_frozen_policy_request_v3` |
| response schema | `c3g_frozen_policy_response_v3` |
| service code commit | `88cd89391e001f01e907714f196de9764b0fd28a` |
| transform ID | `libero_osc_pose_clip_panda_gripper_sign_v2` |
| transform SHA256 | `0a10b74702f67f8c88664493df820bd78786c763cfe4964a1e624b3350efa883` |
| service config SHA256 | `7f1cda2d4ee163798e5404d63c3d693a78bb058b9d911326e7ef9fe74302b7a3` |
| v3 identity file SHA256 | `d9940a95a40020d59d95653b4076eba6cb639f42a1894057d738eee674816dc1` |
| checkpoint SHA256 | `279e884fbdae0f3b5d26d42b50fd26531d3d2b3b5c4140444d680b9b135d087c` |

The checkpoint hash was recomputed from `model.safetensors` for this freeze and exactly
matches the v2 authority. Preprocessing, postprocessing, normalization, observation
schema, checkpoint, and model parameters are unchanged.

Frozen files:

- `deployment/FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json`
- `deployment/runtime_service_config_v3.json`
- `deployment/POLICY_SERVICE_PATCH_V3_REPORT.md`
- `deployment/SERVICE_PATCH_V3_MANIFEST.json`

## v1/v2 evidence preservation and live-service status

The existing v1 archive and all v2 identity, report, runtime, validation, and log
artifacts remain present and unchanged. At patch completion the live service was still:

```text
PID=3302281
endpoint=http://127.0.0.1:8765
protocol=c3g_frozen_policy_v2
service_code_commit=4520fe787178c47fa8797c76e95c90ce350f56e9
transform_id=libero_panda_gripper_sign_v1
```

Observed process command:

```text
/home/yixiuhong/.conda/envs/lerobotpi0/bin/python -u server.py \
  --config deployment/runtime_service_config.json \
  --identity deployment/FROZEN_POLICY_DEPLOYMENT_IDENTITY.json
```

The live `/health` and `/identity` still return v2, as required until a user-managed
restart. The v3 code and v2 live identity must not be mixed.

## Verification completed before restart

```text
py_compile: PASS
tests/test_contract.py: 13 passed, 3 subtests passed
v3 load_contract_identity: PASS
transform deterministic: PASS
postprocessed input non-mutation: PASS
pose clip exact: PASS
gripper sign exact: PASS
NaN/Inf rejection: PASS
large gripper source rejection: PASS
git diff --check: PASS
```

Installed robosuite source evidence:

| File | SHA256 |
|---|---|
| `controllers/base_controller.py` | `61f99a2daeb4eb6e39bfb996d94c5a5689ef3bc771d030d070193ea56d6a8332` |
| `controllers/parts/arm/osc.py` | `cfa62a0e719bc53ef0c701efa66f7b3e2272d4fca2150ec73c05bb145eba85cb` |
| `robots/single_arm.py` | `d233b1b785e8f88ffb5df1357666b02a397ae930ce98181b079e0496ab35fc57` |

## Required user-managed next action

The user must explicitly stop PID `3302281` and start the service from the v3 code
commit using the v3 config and identity. C3G must then rerun service identity,
preflight, deterministic action, and exact failed-state replay gates. Until that restart
and revalidation complete, no Base screen or scientific gate is authorized.

This report does not authorize an automatic restart.
