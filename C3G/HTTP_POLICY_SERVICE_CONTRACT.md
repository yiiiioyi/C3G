# Frozen Policy HTTP Service Contract

The C3G repository implements a client only. Codex must not start the service,
load a local pi0.5 checkpoint, use a GPU, or silently fall back to a local policy.

## Endpoints

- `GET /health`: returns service liveness and protocol version; it is not identity proof.
- `GET /identity`: returns the complete immutable policy/service identity.
- `POST /actions`: returns raw, postprocessed, and explicit environment chunks for one deterministic request.

## Identity response

Required fields:

```text
policy_checkpoint_revision
policy_checkpoint_hash
preprocessor_hash
postprocessor_hash
normalization_id
action_space
chunk_size
server_code_commit
server_config_hash
policy_protocol_version
response_schema_version
environment_action_transform_id
environment_action_transform_hash
```

Every field must exactly match the client-side pre-registration. A changed
checkpoint, processor, normalization ID, action space, chunk size, server commit,
or config is a hard rejection; the server may not silently change identity.

## Action request

```json
{
  "schema_version": "c3g_frozen_policy_request_v2",
  "request_id": "unique-id",
  "observation_hash": "lowercase-sha256",
  "deterministic_seed": 0,
  "expected_identity": {"...": "all identity fields"}
}
```

The production service must additionally receive the observation payload through
an authenticated deployment-specific channel whose bytes hash to
`observation_hash`. The endpoint must reject duplicate request IDs with different
payloads.

## Action response

```text
schema_version = c3g_frozen_policy_response_v2
request_id
policy_checkpoint_revision
policy_checkpoint_hash
preprocessor_hash
postprocessor_hash
normalization_id
action_space
chunk_size
raw_action_chunk
postprocessed_action_chunk
environment_action_chunk
raw_action_hash
postprocessed_action_hash
environment_action_hash
environment_action_transform_id
environment_action_transform_hash
environment_action_normalization_applied = false
server_code_commit
server_config_hash
policy_protocol_version
```

Chunks must be finite `[chunk_size, 7]` arrays. `postprocessed_action_chunk` is
the policy postprocessor output and is never executable by implication. Only
`environment_action_chunk` may be executed, after its transform identity/hash,
normalization flag, array hash, shape, finite values, and `[-1,1]` environment
bounds pass. The client preserves all three arrays and hashes.

For `libero_panda_gripper_sign_v1`, pose dimensions are unchanged and fail
closed outside `[-1,1]`; the gripper is mapped explicitly by sign with
negative=open, positive=close, and zero=hold. This exposes robosuite's implicit
Panda direction semantics without relaxing the environment validator or
silently clipping pose actions.

The currently registered v1 identity remains historical deployment evidence,
but it is not executable under this v2 client contract.

## Reliability and errors

- Default timeout: 30 seconds; callers may choose a smaller positive timeout.
- Retry: disabled by default. A retry must reuse the same request ID and
  deterministic seed and must receive byte-equivalent action content.
- Determinism: seed, observation bytes, instruction and registered identity define
  one response.
- HTTP, JSON, timeout, schema, shape, finite-value, or identity errors fail closed.
- The client never starts, restarts, downloads, or mutates the provider.

The in-repository mock transport is a CPU fixture only. It does not open a socket
and its output is marked `MOCK_POLICY`, `DEBUG_ONLY`, and `NOT_FOR_PAPER`.
